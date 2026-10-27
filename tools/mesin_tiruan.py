#!/usr/bin/env python3
r"""Fake BPT machine: posts sample retests to `bpt.mesin.kirim`, proving the machine path end to end.

Python standard library only and no `bpt` import, because a real machine (or its vendor's box) has neither. It needs
Python 3.14 (`python3.14`; macOS's own `python3` is 3.9).
Each run sends one batch of `--n` new retests (`id_mesin` `TIRUAN-<seed>-<nomor>`, flat payload of spec 6.7) and,
with `--ulang 0.5`, resends that fraction of the previous run's new retests unchanged, which the cloud must answer
`sudah`. The next number and the last batch live in a state file (`<kunci>.keadaan.json`, flag `--keadaan`), so every
run continues where the last stopped: run 1 `baru 20`, run 2 `baru 20, sudah 10`. A stored batch older than 30 days
is refused by the cloud (`waktu_baca-rentang`), so do not `--ulang` after a long pause.

    python3.14 tools/mesin_tiruan.py --url https://bpt.example --kunci mesin.key [--n 20] [--ulang 0.2] [--seed 1]
        [--terus --jeda 30] [--ca ca.pem] [--host bpt.localhost] [--keadaan file.json] [--gerbang-file file]

The key file is `key:secret` as written by `bench --site <site> execute bpt.mesin.buat_mesin --kwargs
"{'plant_floor': ..., 'nama': ..., 'keluar': ...}"` (keep it 0600; the script warns otherwise); the secret is never
printed. TLS is always verified (`--ca` adds a private CA; there is no switch to turn it off), plain http only for
127.0.0.1 or localhost without a warning, and a redirect is never followed (the key would go with it): a 3xx counts
as HTTP other than 200. `--host` sets the Host header, for a bench that serves its site by name on 127.0.0.1. Exit 0
when every kiriman answered HTTP 200 with no `tolak`; exit 1 on any `tolak`, HTTP other than 200 or a malformed
answer; exit 2 on bad arguments or an unreadable key file.

`--gerbang-file` sends the gate secret (site config `bpt_mesin_gerbang`) as `X-BPT-Gerbang-Mesin`, which nginx adds in
production: the site requires it whenever `bpt_mesin` is on (tunggal and sumber alike, no opt-out), so a bench reached
directly needs it. Keep the file 0600.
The site needs `bench --site <site> set-config bpt_mesin 1` and a `bpt_mesin_gerbang` (a random 32+ character secret,
the same one as in the file) while it runs; set bpt_mesin back to 0 afterwards.

Clean up a test run, DEV SITES ONLY: never on a site in mode `sumber` or `salinan`, because raw SQL skips the
replication change log (the copy would keep the rows). Do it the same day (the stock closing books yesterday's
cylinders; Version and Activity Log rows are not removed). It touches only the rows of the test machine's own
`id_mesin` (`<e-mail>:TIRUAN-...`) and the cylinders whose only retests are those. Run it from the bench folder as a
script file (`bash cleanup.sh`); it stops unless `bpt_mode` is unset or exactly `tunggal`:

    set -euo pipefail
    S=bpt.localhost
    K=mesin-smd-tiruan@mesin.invalid:TIRUAN-    # the machine's e-mail, then :TIRUAN-
    # fail closed: a failing bench call aborts (pipefail + set -e), and only the exact answers UNSET (the default
    # we pass for an unset bpt_mode) or tunggal go on; anything else, empty or an error text included, is refused
    MODE=$(bench --site $S execute frappe.conf.get --args "['bpt_mode', 'UNSET']" | tail -1 | tr -d "'\" ")
    case "$MODE" in UNSET|tunggal) ;; *) echo "refused: bpt_mode is '$MODE'"; exit 1;; esac
    Q() { bench --site $S execute frappe.db.sql --kwargs "{'query': \"$1\"}"; }
    Q "delete t from \`tabTabung LPG\` t where exists (select 1 from \`tabRetest Tabung\` r where r.tabung = t.name and locate('$K', r.id_mesin) = 1) and not exists (select 1 from \`tabRetest Tabung\` r where r.tabung = t.name and (r.id_mesin is null or locate('$K', r.id_mesin) <> 1))"
    Q "delete j from \`tabJejak Proses Tabung\` j join \`tabRetest Tabung\` r on j.parent = r.name where locate('$K', r.id_mesin) = 1"
    Q "delete from \`tabRetest Tabung\` where locate('$K', id_mesin) = 1"
    bench --site $S execute frappe.delete_doc --kwargs "{'doctype': 'User', 'name': '${K%:TIRUAN-}', 'force': 1}"
    bench --site $S set-config bpt_mesin 0
    rm <key file> <key file>.keadaan.json
    # the Redis key bpt_mesin_batas:<e-mail> (cache port) expires by itself within a minute
"""

import argparse
import json
import os
import random
import ssl
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone

VERSI = 1
ZONA = timezone(timedelta(hours=7))  # +07:00, WIB
KELAS = (("R1", 0.25), ("R2", 0.10), ("R3", 0.65))  # same mix as setup.KELAS (no R4: needs an annealing zone)
PABRIKAN = ["DLC", "BRP", "RSPK", "WIK", "MKT"]
# stations a job class skips (rbs.TANPA): R1 isn't blasted, R2 skips uji tekan and stamping
TANPA = {"R1": {9}, "R2": {8, 14}, "R3": set()}
# minutes from the weighing (station 12) to each station (setup.MENIT)
MENIT = {
	1: -23.8,
	2: -22.2,
	3: -17.6,
	4: -15.4,
	5: -14,
	6: -12.1,
	7: -11.2,
	8: -8.1,
	9: -3.8,
	10: -2.2,
	11: -1.3,
}
MENIT.update({12: 0, 13: 9.3, 14: 11.9, 15: 46.8, 16: 66.4, 17: 69.2, 18: 75.4})
LANGKAH_AFKIR = {"Bocor": 4, "Pengembangan": 8, "Tebal Plat": 10, "Berat": 12}  # rbs.LANGKAH_AFKIR
TEBAL_MIN, BATAS_PENGEMBANGAN, PLAT_MAKS = 1.905, 10.0, 4  # mm, %, plates (rbs)


def _plat(g: int) -> int:
	return 0 if g >= 4950 else (5000 - g) // 50


def bangkit(seed: int, nomor: int, sekarang: datetime) -> dict:
	"""One retest, flat as spec 6.7 wants it, with the spread of `setup._buat_retest`: leak about 0.5 %, expansion
	about 0.65 %, weights 4.64-5.04 kg, a trail of steps 1-18 cut by the class and the first failed check."""
	rng = random.Random(f"{seed}:{nomor}")  # a retest is the same whenever it is rebuilt
	waktu = sekarang
	kelas = rng.choices([k for k, _ in KELAS], [w for _, w in KELAS])[0]
	uji_tekan = kelas != "R2"
	bocor = rng.random() < 0.005
	p1, p2 = (rng.randint(30, 36), rng.randint(0, 2)) if uji_tekan else (None, None)
	if uji_tekan and not bocor and rng.random() < 0.0065:
		p2 = rng.randint(4, 5)
	if bocor:  # afkir at the leak test: it never reaches uji tekan
		p1 = p2 = None
	tebal = round(rng.uniform(1.80, 1.90) if rng.random() < 0.003 else rng.uniform(1.95, 2.30), 3)
	alasan = None
	if bocor:
		alasan = "Bocor"
	elif p1 and 100 * p2 / p1 > BATAS_PENGEMBANGAN:
		alasan = "Pengembangan"
	elif tebal < TEBAL_MIN:
		alasan = "Tebal Plat"
	g = None
	if alasan not in ("Bocor", "Pengembangan", "Tebal Plat"):
		g = 2 * round((rng.uniform(4640, 4749) if rng.random() < 0.013 else rng.uniform(4760, 5040)) / 2)
		if not alasan and _plat(g) > PLAT_MAKS:
			alasan = "Berat"
	plat = _plat(g) if g else 0
	akhir = g + plat * 50 if g and not alasan else None
	gas = 0.0 if rng.random() < 0.1 else round(rng.uniform(0.02, 0.8), 3)
	cat = (rng.randint(48, 85) if kelas != "R1" else 0) if not alasan else None
	stempel = f"{waktu:%m}{(waktu.year + 5) % 100:02d}-TRN" if not alasan and kelas != "R2" else None
	valve = not bocor and rng.random() < 0.04
	pabrik, seri = rng.choice(PABRIKAN), str(rng.randrange(10**6, 10**7))
	r = dict(
		awal=2 * round(rng.uniform(5100, 5300) / 2), g=g, p1=p1, p2=p2, tebal=tebal, cat=cat, akhir=akhir
	)
	last = LANGKAH_AFKIR[alasan] if alasan else 18
	jejak = []
	for k in range(1, last + 1):
		if k in TANPA[kelas] or (k == 13 and not plat):  # no plates needed: no welding
			continue
		jam = (waktu + timedelta(minutes=MENIT[k] + rng.uniform(0, 1))).strftime("%H:%M:%S")
		gagal = k == last and alasan is not None
		baris = {"langkah": k, "waktu": jam, "hasil": _hasil(k, kelas, r, gas, valve, bocor, gagal)}
		baris["status"] = "Gagal" if gagal else "Lulus"
		if k in (8, 12):
			baris["bukti"] = f"IMG-TRN-{k:02d}-{jam.replace(':', '')}.jpg"
		jejak.append(baris)
	retest = {
		"id_mesin": f"TIRUAN-{seed}-{nomor}",
		"waktu_baca": waktu.isoformat(timespec="seconds"),
		"kelas": kelas,
		"kode": f"TRN{seed}-{nomor:06d}",
		"kode_pabrikan": pabrik,
		"no_seri": seri,
		"tahun_pembuatan": rng.randint(2008, 2021),
		"berat_tertulis": 5.0,
		"gas_dibuang": gas,
		"bocor_awal": int(bocor),
		"valve_diganti": int(valve),
		"p1": p1,
		"p2": p2,
		"tebal_plat": None if alasan in ("Bocor", "Pengembangan") else tebal,
		"berat_aktual": g / 1000 if g else None,
		"tebal_cat": cat,
		"torsi_valve": 11.0 if not alasan else None,
		"kode_stempel": stempel,
		"stempel_terbaca": int(bool(stempel)),
		"jejak": jejak,
	}
	return {k: v for k, v in retest.items() if v is not None}


def _kg(g) -> str:
	return f"{g / 1000:.3f}".replace(".", ",")


def _hasil(k: int, kelas: str, r: dict, gas: float, valve: bool, bocor: bool, gagal: bool) -> str:
	"""The trail's result text per station. Plain text: the cloud refuses < > " ' & in text."""
	if k == 2:
		return f"Kelas {kelas}, seri terbaca, {_kg(r['awal'])} kg"
	if k == 3:
		return f"Manometer 0, {str(gas).replace('.', ',')} kg dibuang" if gas else "Manometer 0, kosong"
	if k == 4:
		return "8 kg/cm2, " + ("bocor body, afkir" if gagal else "tanpa bocor")
	if k == 6:
		return "12 kg/cm2, " + ("valve diganti baru" if valve else "rapat")
	if k == 8:
		return f"18,6 kg/cm2, 30 dtk, P1 {r['p1']} P2 {r['p2']}" + (", afkir" if gagal else "")
	if k == 10:
		return f"min {r['tebal']:.3f} mm".replace(".", ",") + (", afkir" if gagal else ", lulus")
	if k == 12:
		return f"{_kg(r['g'])} kg, " + ("afkir" if gagal else "lulus")
	if k == 13:
		return f"{(r['akhir'] - r['g']) // 50} plat, {_kg(r['akhir'])} kg"
	if k == 15:
		return "Sablon, neck ring merah" if kelas == "R1" else f"{r['cat']} um, sablon, neck ring merah"
	if k == 16:
		return "11 Nm, seal tape"
	if k == 17:
		return "8 kg/cm2, tanpa bocor"
	if k == 18:
		return f"{_kg(r['akhir'])} kg" + (f", cat {r['cat']} um" if r["cat"] else "")
	return "OK"


def gagal_pakai(pesan: str):
	print(pesan, file=sys.stderr)
	sys.exit(2)


def muat_kunci(path: str) -> str:
	"""`key:secret` from the file as an Authorization value. Never echoed."""
	try:
		with open(path) as f:
			isi = f.read().strip()
	except OSError as e:
		gagal_pakai(f"Berkas kunci tidak terbaca ({path}): {e.strerror}")
	if isi.count(":") != 1 or not all(isi.split(":")):
		gagal_pakai(f"Isi berkas kunci harus key:secret ({path}).")
	try:
		if os.stat(path).st_mode & 0o077:
			print(f"Peringatan: {path} bisa dibaca grup/orang lain, ubah ke chmod 600.", file=sys.stderr)
	except OSError:
		pass
	return f"token {isi}"


def muat_keadaan(path: str, seed: int) -> dict:
	try:
		with open(path) as f:
			k = json.load(f)
		if k.get("seed") == seed and type(k.get("berikut")) is int and type(k.get("terakhir")) is list:
			return k
	except Exception:  # unreadable or malformed state: start over
		pass
	return {"seed": seed, "berikut": 1, "terakhir": []}  # no state, or another seed: start over


def simpan_keadaan(path: str, keadaan: dict) -> bool:
	tmp = path + ".tmp"
	try:
		with open(tmp, "w") as f:
			json.dump(keadaan, f)
		os.replace(tmp, path)
	except OSError as e:
		print(f"Peringatan: keadaan tidak tersimpan ({path}): {e.strerror}", file=sys.stderr)
		return False
	return True


class _TanpaAlih(urllib.request.HTTPRedirectHandler):
	"""Never follow a redirect: urllib would resend the Authorization header (and a POST as a GET) to wherever it
	points. Returning None makes the 3xx an HTTPError, so it counts as HTTP other than 200."""

	def redirect_request(self, req, fp, code, msg, headers, newurl):
		return None


def _bersih(x, maks=60) -> str:
	"""A server-controlled string made safe for the terminal: printable characters only."""
	return "".join(c for c in str(x) if c.isprintable())[:maks]


def kirim(url: str, auth: str, host: str, konteks, retest: list, gerbang: str | None = None) -> tuple:
	"""POST one batch. Returns (HTTP status, answer dict or None, ms). Never prints the credentials."""
	badan = json.dumps({"versi": VERSI, "retest": retest}).encode()
	req = urllib.request.Request(url.rstrip("/") + "/api/method/bpt.mesin.kirim", data=badan, method="POST")
	req.add_header("Authorization", auth)
	req.add_header("Content-Type", "application/json")
	req.add_header("Accept", "application/json")
	if host:
		req.add_header("Host", host)
	if gerbang:
		req.add_header("X-BPT-Gerbang-Mesin", gerbang)  # what nginx's mesin block adds in production
	mulai = time.monotonic()
	try:
		opener = urllib.request.build_opener(_TanpaAlih, urllib.request.HTTPSHandler(context=konteks))
		with opener.open(req, timeout=60) as resp:
			status, teks = resp.status, resp.read().decode("utf-8", "replace")
	except urllib.error.HTTPError as e:
		status, teks = e.code, e.read().decode("utf-8", "replace")
	except (urllib.error.URLError, OSError) as e:
		print(f"  gagal sambung: {getattr(e, 'reason', e)}")
		return 0, None, round((time.monotonic() - mulai) * 1000)
	ms = round((time.monotonic() - mulai) * 1000)
	try:
		jawab = json.loads(teks)
	except ValueError:
		return status, None, ms
	return status, jawab if isinstance(jawab, dict) else None, ms


def ringkas(no: int, status: int, jawab, ms: int, kirim_n: int) -> bool:
	"""Print one kiriman's summary. True when it is clean: HTTP 200 and no `tolak`."""
	hasil = (jawab or {}).get("message", {}).get("hasil") if jawab else None
	if status != 200 or not isinstance(hasil, list):
		sisa = "" if not jawab else " " + _bersih(jawab.get("exc_type") or "")  # never the traceback
		print(f"kiriman {no}: dikirim {kirim_n}, HTTP {status}, jawaban tidak dipakai{sisa} ({ms} ms)")
		return False
	cacah = {"baru": 0, "sudah": 0, "tolak": 0}
	alasan = {}
	for h in hasil:
		jenis = h.get("hasil") if isinstance(h, dict) else None
		cacah[jenis if jenis in cacah else "tolak"] += 1
		if jenis not in ("baru", "sudah"):
			a = _bersih(h.get("alasan", "?")) if isinstance(h, dict) else "?"
			alasan[a] = alasan.get(a, 0) + 1
	teks = ", ".join(f"{a} x{n}" for a, n in sorted(alasan.items()))
	print(
		f"kiriman {no}: dikirim {kirim_n}, baru {cacah['baru']}, sudah {cacah['sudah']}, tolak {cacah['tolak']}"
		+ (f" ({teks})" if teks else "")
		+ f", HTTP {status}, {ms} ms"
	)
	return cacah["tolak"] == 0 and len(hasil) == kirim_n


def main(argv=None) -> int:
	p = argparse.ArgumentParser(description="Fake BPT machine posting sample retests to bpt.mesin.kirim.")
	p.add_argument("--url", required=True, help="site URL, e.g. https://bpt.example or http://127.0.0.1:8001")
	p.add_argument("--kunci", required=True, help="file with key:secret (bench execute bpt.mesin.buat_mesin)")
	p.add_argument("--n", type=int, default=20, help="new retests per kiriman (1-200, default 20)")
	p.add_argument("--terus", action="store_true", help="keep sending every --jeda seconds until Ctrl-C")
	p.add_argument("--jeda", type=float, default=30, help="seconds between kiriman with --terus (default 30)")
	p.add_argument("--ulang", type=float, default=0.0, help="fraction (0-1) of the last kiriman resent")
	p.add_argument("--seed", type=int, default=1, help="seed, also in id_mesin TIRUAN-<seed>-<nomor>")
	p.add_argument("--ca", help="PEM file of a private CA to trust (verification is always on)")
	p.add_argument("--host", help="Host header, for a bench reached by 127.0.0.1")
	p.add_argument(
		"--gerbang-file",
		help="file with the gate secret (bpt_mesin_gerbang), sent as X-BPT-Gerbang-Mesin: only for a bench reached "
		"without nginx; the cloud requires it while bpt_mesin is on",
	)
	p.add_argument("--keadaan", help="state file (default <kunci>.keadaan.json)")
	a = p.parse_args(argv)
	if not 1 <= a.n <= 200 or not 0 <= a.ulang <= 1 or a.jeda < 0:
		p.error("--n 1-200, --ulang 0-1, --jeda >= 0")
	auth = muat_kunci(a.kunci)
	bagian = urllib.parse.urlsplit(a.url)
	if bagian.scheme not in ("http", "https") or not bagian.hostname:
		p.error("--url must be http(s)://host")
	if bagian.scheme == "http" and bagian.hostname not in ("127.0.0.1", "localhost"):
		print("Peringatan: http polos, kunci dikirim tanpa enkripsi. Pakai https.", file=sys.stderr)
	try:
		konteks = ssl.create_default_context(cafile=a.ca) if a.ca else ssl.create_default_context()
	except (OSError, ssl.SSLError) as e:
		gagal_pakai(f"--ca tidak terbaca: {e}")
	gerbang = None
	if a.gerbang_file:
		try:
			with open(a.gerbang_file) as f:
				gerbang = f.read().strip() or None
		except OSError as e:
			gagal_pakai(f"--gerbang-file tidak terbaca: {e.strerror}")
	berkas = a.keadaan or a.kunci + ".keadaan.json"
	keadaan = muat_keadaan(berkas, a.seed)
	bersih, no = True, 0
	while True:
		no += 1
		sekarang = datetime.now(ZONA) - timedelta(
			seconds=a.n + 1
		)  # a hair in the past, never ahead of the cloud
		nomor = keadaan["berikut"]
		baru = [bangkit(a.seed, nomor + i, sekarang + timedelta(seconds=i)) for i in range(a.n)]
		ulang = keadaan["terakhir"][: int(len(keadaan["terakhir"]) * a.ulang)]
		status, jawab, ms = kirim(a.url, auth, a.host, konteks, ulang + baru, gerbang)
		bersih = ringkas(no, status, jawab, ms, len(ulang) + len(baru)) and bersih
		if status == 200 and isinstance((jawab.get("message") or {}).get("hasil") if jawab else None, list):
			# the answer arrived: those numbers are used, even if some were refused
			keadaan = {"seed": a.seed, "berikut": nomor + a.n, "terakhir": baru}
			simpan_keadaan(berkas, keadaan)
		if not a.terus:
			return 0 if bersih else 1
		try:
			time.sleep(a.jeda)
		except KeyboardInterrupt:
			return 0 if bersih else 1


if __name__ == "__main__":
	try:
		sys.exit(main())
	except KeyboardInterrupt:
		sys.exit(130)
