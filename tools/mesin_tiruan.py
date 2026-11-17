#!/usr/bin/env python3
r"""Fake BPT machine: posts sample retests to `bpt.mesin.kirim`, proving the machine path end to end.

Python standard library only; from `bpt` it imports only `bpt/tiruan.py` (the retest builder, standard library too,
shared with the demo switch `bpt/mesin_demo.py`), never frappe, as a real machine has neither. It needs
Python 3.14 (`python3.14`; macOS's own `python3` is 3.9).
Each run sends one batch of `--n` new retests (`id_mesin` `TIRUAN-<seed>-<nomor>`, flat payload of spec 6.7) and,
with `--ulang 0.5`, resends that fraction of the previous run's new retests unchanged, which the cloud must answer
`sudah`. The next number and the last batch live in a state file (`<kunci>.keadaan.json`, flag `--keadaan`), so every
run continues where the last stopped: run 1 `baru 20`, run 2 `baru 20, sudah 10`. A stored batch older than 30 days
is refused by the cloud (`waktu_baca-rentang`, permanent), so do not `--ulang` after a long pause; a retest more than
5 minutes ahead of the cloud's clock gets the temporary `waktu-depan` (a fast local clock).

    python3.14 tools/mesin_tiruan.py --url https://bpt.example --kunci mesin.key [--n 20] [--ulang 0.2] [--seed 1]
        [--terus --jeda 30] [--ca ca.pem] [--host bpt.localhost] [--keadaan file.json] [--gerbang-file file]
        [--tata tata.json]

A step's `langkah` is the machine's BPT's own station number (Jesse 2026-10-29: each BPT numbers its own layout).
Without `--tata` the trails follow the default 19 stations; for a BPT with its own layout (SMD, CMG, UJB) pass its
layout as JSON, `{"kunci": {"1": "evak", ...}, "menit": {"evak": -6, ...}}`, e.g. from the bench:
`bench --site <site> execute bpt.setup._tata --args "['SMD']"` (its `kunci` and `menit`).
        [--sertifikat-file cert.pem] [--klien-cert klien.pem --klien-key kunci.pem]

The key file is `key:secret` as written by `bench --site <site> execute bpt.mesin.buat_mesin --kwargs
"{'plant_floor': ..., 'nama': ..., 'keluar': ...}"` (keep it 0600; the script warns otherwise); the secret is never
printed. TLS is always verified (`--ca` adds a private CA; there is no switch to turn it off), plain http only for
127.0.0.1 or localhost without a warning, and a redirect is never followed (the key would go with it): a 3xx counts
as HTTP other than 200. `--host` sets the Host header, for a bench that serves its site by name on 127.0.0.1. Exit 0
when every kiriman answered HTTP 200 with no `tolak`; exit 1 on any `tolak`, HTTP other than 200 or a malformed
answer; exit 2 on bad arguments or an unreadable key file.

`--gerbang-file` sends the gate secret (site config `bpt_mesin_gerbang`) as `X-BPT-Gerbang-Mesin`, which nginx adds in
production: the site requires it whenever `bpt_mesin` is on (tunggal and sumber alike, no opt-out), so a bench reached
directly needs it. Keep the file 0600. `--sertifikat-file` (only with `--gerbang-file`) sends a PEM certificate
URL-escaped as `X-BPT-Sertifikat`, as nginx's mesin block does: the app's layer 0 (`bpt/perangkat_gerbang.py`) wants a
PEM-shaped one on `kirim`. Through the device host (nginx, mTLS) instead: `--klien-cert` and `--klien-key` (both or
neither) present a PC's certificate chain and key (`tools/pc_tiruan.py`'s `klien.pem` and `kunci.pem`), with that PC's
`token` as `--kunci` and the server's CA as `--ca`.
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
import ssl
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta
from pathlib import Path

# the retest builder is shared with the demo switch (bpt/mesin_demo.py); bpt/tiruan.py is standard library only
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from bpt.tiruan import ZONA, bangkit

VERSI = 1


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


def kirim(
	url: str,
	auth: str,
	host: str,
	konteks,
	retest: list,
	gerbang: str | None = None,
	sertifikat: str | None = None,
) -> tuple:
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
	if sertifikat:
		# nginx's $ssl_client_escaped_cert; the app's layer 0 (perangkat_gerbang) wants one on kirim
		req.add_header("X-BPT-Sertifikat", urllib.parse.quote(sertifikat, safe=""))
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
	p.add_argument(
		"--sertifikat-file",
		help="PEM certificate sent URL-escaped as X-BPT-Sertifikat, as nginx's mesin block does: only with "
		"--gerbang-file, for a bench reached without nginx",
	)
	p.add_argument("--klien-cert", help="client certificate chain (PEM, a PC's klien.pem) for the device host's mTLS")
	p.add_argument("--klien-key", help="its private key (a PC's kunci.pem); only together with --klien-cert")
	p.add_argument("--keadaan", help="state file (default <kunci>.keadaan.json)")
	p.add_argument(
		"--tata", help="JSON file with the BPT's layout {kunci, menit} (default: the 19-station default)"
	)
	a = p.parse_args(argv)
	if not 1 <= a.n <= 200 or not 0 <= a.ulang <= 1 or a.jeda < 0:
		p.error("--n 1-200, --ulang 0-1, --jeda >= 0")
	sertifikat = None
	if a.sertifikat_file:
		if not a.gerbang_file:
			gagal_pakai("--sertifikat-file hanya bersama --gerbang-file.")
		try:
			with open(a.sertifikat_file) as f:
				sertifikat = f.read()
		except (OSError, ValueError) as e:  # ValueError covers UnicodeDecodeError
			gagal_pakai(f"--sertifikat-file tidak terbaca: {getattr(e, 'strerror', None) or 'bukan teks'}")
		if "-----BEGIN CERTIFICATE-----" not in sertifikat:
			gagal_pakai("--sertifikat-file bukan sertifikat PEM.")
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
	if bool(a.klien_cert) != bool(a.klien_key):
		gagal_pakai("--klien-cert dan --klien-key harus dipakai bersama.")
	if a.klien_cert:
		try:
			konteks.load_cert_chain(a.klien_cert, a.klien_key)
		except (OSError, ssl.SSLError) as e:
			gagal_pakai(f"--klien-cert/--klien-key tidak terbaca: {type(e).__name__}")
	gerbang = None
	if a.gerbang_file:
		try:
			with open(a.gerbang_file) as f:
				gerbang = f.read().strip() or None
		except OSError as e:
			gagal_pakai(f"--gerbang-file tidak terbaca: {e.strerror}")
	kunci_tata = menit_tata = None
	if a.tata:
		try:
			with open(a.tata) as f:
				tata = json.load(f)
			kunci_tata = {int(k): v for k, v in tata["kunci"].items()}
			menit_tata = tata["menit"]
		except (OSError, ValueError, KeyError, TypeError, AttributeError) as e:
			gagal_pakai(f"--tata tidak terbaca: {e}")
	berkas = a.keadaan or a.kunci + ".keadaan.json"
	keadaan = muat_keadaan(berkas, a.seed)
	bersih, no = True, 0
	while True:
		no += 1
		sekarang = datetime.now(ZONA) - timedelta(
			seconds=a.n + 1
		)  # a hair in the past, never ahead of the cloud
		nomor = keadaan["berikut"]
		baru = [
			bangkit(a.seed, nomor + i, sekarang + timedelta(seconds=i), kunci_tata, menit_tata)
			for i in range(a.n)
		]
		ulang = keadaan["terakhir"][: int(len(keadaan["terakhir"]) * a.ulang)]
		status, jawab, ms = kirim(a.url, auth, a.host, konteks, ulang + baru, gerbang, sertifikat)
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
