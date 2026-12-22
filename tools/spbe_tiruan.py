#!/usr/bin/env python3
r"""Fake PC SPBE: posts sample SPBE Gate events to `bpt.spbe.kirim` (contract
docs/superpowers/specs/2026-11-14-kontrak-spbe-v1.md), proving the SPBE path end to end on the cloud (mode sumber;
`kirim` has no tunggal path, so on bpt.localhost use `bench execute bpt.spbe.isi_uji` instead).

Python standard library only; Python 3.14 (`python3.14`).
Per visit one batch item each: a `perusahaan` (its name holds `&` and a quote, Review Focus 4), a `kendaraan`, a
`dokumen` and a `visit` IN_SITE with `driver_name` (a quote); with `--perbarui` also the same visit COMPLETED (newer
`updated_at`, higher `seq`). `--lama` adds one `awak` of the visit's company (stored, `baru`, since 2026-12-22) and
one `bongkar` per visit, as a sender from before 2026-11-17 would (answered `sudah`, nothing stored; contract 11).
The state file (`<kunci>.keadaan.json`) keeps the next `seq` and the last run's items: `--ulang` resends them
(answered `sudah`); `--basi` resends the last run's first visit as IN_SITE with its first `updated_at` and a new,
higher `seq` (Review Focus 1: after a `--perbarui` run it must answer `sudah` and leave COMPLETED).

    python3.14 tools/spbe_tiruan.py --url http://127.0.0.1:8001 --host cloud.localhost --kunci token \
        --gerbang-file gerbang_perangkat [--n 3] [--perbarui] [--ulang] [--basi] [--seed 1] [--ca ca.pem]

The key file is `key:secret` (an activated PC's `token` from `tools/pc_tiruan.py`, or `bench execute
bpt.spbe.siapkan_uji`'s file); `<kunci>.sertifikat` (the PC's PEM, escaped or not) goes as `X-BPT-Sertifikat`, as
nginx's device host block sends it. `--gerbang-file` sends `X-BPT-Gerbang-Perangkat` for a bench reached without
nginx.
Prints `baru/sudah/tolak`; exit 0 when HTTP 200 with no `tolak`, 1 on any `tolak`, HTTP other than 200 or a
malformed answer, 2 on bad arguments or an unreadable file. Never prints the key. TLS is always verified.
Rows it stores stay: remove them with the SPBE (`perangkat._uji_bersihkan` for a `UJI-` SPBE)."""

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
import uuid
from datetime import UTC, datetime, timedelta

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


def iso(t: datetime) -> str:
	return t.astimezone(UTC).isoformat(timespec="microseconds").replace("+00:00", "Z")


PENGEMUDI = "Ujang Ma'ruf"  # the visits' driver_name (a quote, like the company's `&`)


def kunjungan(acak: random.Random, t: datetime) -> list[tuple[str, dict]]:
	"""(jenis, data) of one visit: its company, vehicle, document and the visit IN_SITE with its driver's name (the
	five jenis the cloud keeps since 2026-11-17)."""
	uid = lambda: str(uuid.UUID(int=acak.getrandbits(128), version=4))  # noqa: E731
	p, k, d, v = uid(), uid(), uid(), uid()
	plat = f"B {acak.randint(1000, 9999)} T{chr(65 + acak.randrange(26))}"
	nomor = f"SPA/{acak.randint(10000, 99999)}"
	pt = {"company_code": "TRP-TIRU", "company_name": "PT Tiruan & Angkut 'Gas'"}
	umum = {"created_at": iso(t), "updated_at": iso(t)}
	return [
		("perusahaan", {"id": p, **umum, "code": "TRP-TIRU", "name": pt["company_name"], "kind": "TRANSPORTER"}),
		("kendaraan", {
			"id": k, **umum, "plate_display": plat, "plate_key": plat.replace(" ", ""), "type": "SKID_TANK",
			"company_id": p, "status": "ACTIVE", "kir_valid_until": "2027-06-30", **pt,
		}),
		("dokumen", {
			"id": d, **umum, "type": "SPA", "number": nomor, "company_id": p, "vehicle_id": k, "qty": "15000.000",
			"uom": "KG", "product": "LPG_BULK", "valid_from": iso(t - timedelta(days=1)),
			"valid_to": iso(t + timedelta(days=1)), "status": "IN_USE", "plate": plat, **pt,
		}),
		("visit", {
			"id": v, **umum, "flow": "RECEIVING", "vehicle_id": k, "document_id": d, "in_attempt_id": uid(),
			"gate_in_at": iso(t), "state": "IN_SITE", "flags": [], "plate": plat, "vehicle_type": "SKID_TANK",
			"document_type": "SPA", "document_number": nomor, "driver_name": PENGEMUDI, **pt,
		}),
	]


def lama(acak: random.Random, t: datetime, satu: list[dict]) -> list[tuple[str, dict]]:
	"""A crew of the visit's company (stored again since 2026-12-22, contract 4.9) and an old sender's bongkar row
	(`--lama`)."""
	uid = lambda: str(uuid.UUID(int=acak.getrandbits(128), version=4))  # noqa: E731
	umum = {"created_at": iso(t), "updated_at": iso(t)}
	v = next(k["data"] for k in satu if k["jenis"] == "visit")
	pt = next(k["data"]["id"] for k in satu if k["jenis"] == "perusahaan")
	return [
		("awak", {"id": uid(), **umum, "code": "AMT-TIRU", "role": "AMT", "company_id": pt, "status": "ACTIVE",
			"company_code": v["company_code"], "company_name": v["company_name"], "name": PENGEMUDI}),
		("bongkar", {"id": uid(), **umum, "visit_id": v["id"], "phase": "START", "level_pct": 80.0,
			"pressure_kgcm2": 7.0, "temp_c": 30.0, "source": "MANUAL", "ts": iso(t)}),
	]


def kirim(url, auth, host, konteks, kejadian, gerbang, sertifikat) -> tuple:
	"""POST one batch: (HTTP status, answer dict or None)."""
	req = urllib.request.Request(
		url.rstrip("/") + "/api/method/bpt.spbe.kirim",
		data=json.dumps({"versi": VERSI, "kejadian": kejadian}).encode(),
		method="POST",
	)
	req.add_header("Authorization", auth)
	req.add_header("Content-Type", "application/json")
	req.add_header("Accept", "application/json")
	if host:
		req.add_header("Host", host)
	if gerbang:
		req.add_header("X-BPT-Gerbang-Perangkat", gerbang)
	if sertifikat:
		req.add_header("X-BPT-Sertifikat", sertifikat)
	try:
		opener = urllib.request.build_opener(_TanpaAlih, urllib.request.HTTPSHandler(context=konteks))
		with opener.open(req, timeout=60) as resp:
			status, teks = resp.status, resp.read().decode("utf-8", "replace")
	except urllib.error.HTTPError as e:
		status, teks = e.code, e.read().decode("utf-8", "replace")
	except (urllib.error.URLError, OSError) as e:
		print(f"gagal sambung: {getattr(e, 'reason', e)}")
		return 0, None
	try:
		jawab = json.loads(teks)
	except ValueError:
		return status, None
	return status, jawab if isinstance(jawab, dict) else None


def baca(path: str, apa: str) -> str:
	try:
		with open(path) as f:
			return f.read().strip()
	except (OSError, ValueError) as e:
		gagal_pakai(f"{apa} tidak terbaca ({path}): {getattr(e, 'strerror', None) or 'bukan teks'}")


def main(argv=None) -> int:
	p = argparse.ArgumentParser(description="Fake PC SPBE posting sample events to bpt.spbe.kirim.")
	p.add_argument("--url", required=True, help="site URL, e.g. http://127.0.0.1:8001")
	p.add_argument("--kunci", required=True, help="file with key:secret; <kunci>.sertifikat holds the PC's PEM")
	p.add_argument("--host", help="Host header, for a bench reached by 127.0.0.1")
	p.add_argument("--gerbang-file", help="file with bpt_perangkat_gerbang, sent as X-BPT-Gerbang-Perangkat (bench without nginx)")
	p.add_argument("--ca", help="PEM file of a private CA to trust (verification is always on)")
	p.add_argument("--n", type=int, default=3, help="visits per run (1-100, default 3)")
	p.add_argument("--perbarui", action="store_true", help="also send each visit COMPLETED")
	p.add_argument("--ulang", action="store_true", help="resend the last run's items (expects sudah)")
	p.add_argument("--basi", action="store_true", help="resend the last run's first visit as IN_SITE, higher seq")
	p.add_argument("--lama", action="store_true", help="also send a crew (expects baru) and an old sender's bongkar (expects sudah)")
	p.add_argument("--seed", type=int, default=1)
	a = p.parse_args(argv)
	if not 1 <= a.n <= 100 or a.ulang and a.basi:
		p.error("--n 1-100; --ulang and --basi not together")
	bagian = urllib.parse.urlsplit(a.url)
	if bagian.scheme not in ("http", "https") or not bagian.hostname:
		p.error("--url must be http(s)://host")
	auth = muat_kunci(a.kunci)
	sertifikat = baca(a.kunci + ".sertifikat", "Berkas sertifikat")
	if "BEGIN" not in urllib.parse.unquote(sertifikat):
		gagal_pakai("Berkas sertifikat bukan PEM.")
	if "%" not in sertifikat:
		sertifikat = urllib.parse.quote(sertifikat + "\n", safe="")  # nginx's $ssl_client_escaped_cert
	gerbang = baca(a.gerbang_file, "--gerbang-file") if a.gerbang_file else None
	try:
		konteks = ssl.create_default_context(cafile=a.ca) if a.ca else ssl.create_default_context()
	except (OSError, ssl.SSLError) as e:
		gagal_pakai(f"--ca tidak terbaca: {e}")
	berkas = a.kunci + ".keadaan.json"
	try:
		with open(berkas) as f:
			keadaan = json.load(f)
	except (OSError, ValueError):
		keadaan = {}
	# rising across runs, like an outbox (epoch seconds; the cloud's `seq` is a Long Int)
	seq = max(int(keadaan.get("seq") or 0), int(time.time()))

	def item(jenis: str, data: dict) -> dict:
		nonlocal seq
		seq += 1
		return {"event_id": str(uuid.uuid4()), "seq": seq, "jenis": jenis, "data": data}

	if a.ulang or a.basi:
		lalu = keadaan.get("terakhir") or []
		if not lalu:
			gagal_pakai(f"Belum ada kiriman sebelumnya di {berkas}.")
		if a.ulang:
			kejadian = lalu
		else:
			visit = next((k for k in lalu if k.get("jenis") == "visit" and k["data"].get("state") == "IN_SITE"), None)
			if not visit:
				gagal_pakai("Kiriman sebelumnya tanpa visit IN_SITE.")
			kejadian = [item("visit", visit["data"])]
	else:
		acak = random.Random(f"{a.seed}:{seq}")
		t = datetime.now(UTC) - timedelta(seconds=2)  # a hair in the past, never ahead of the cloud
		kejadian = []
		for _ in range(a.n):
			satu = [item(j, d) for j, d in kunjungan(acak, t)]
			kejadian += satu
			if a.lama:
				kejadian += [item(j, d) for j, d in lama(acak, t, satu)]
			if a.perbarui:
				v = dict(next(k for k in satu if k["jenis"] == "visit")["data"])
				selesai = iso(t + timedelta(seconds=1))
				v.update(state="COMPLETED", updated_at=selesai, gate_out_at=selesai, out_attempt_id=str(uuid.uuid4()))
				kejadian.append(item("visit", v))
	status, jawab = kirim(a.url, auth, a.host, konteks, kejadian, gerbang, sertifikat)
	pesan = (jawab or {}).get("message")
	hasil = pesan.get("hasil") if isinstance(pesan, dict) else None  # a malformed answer is exit 1, never a crash
	if status != 200 or not isinstance(hasil, list) or len(hasil) != len(kejadian):
		print(f"HTTP {status}, jawaban tidak dipakai {_bersih((jawab or {}).get('exc_type') or '')}")
		return 1
	cacah = {"baru": 0, "sudah": 0, "tolak": 0}
	alasan = {}
	for h in hasil:
		j = h.get("hasil") if isinstance(h, dict) else None
		cacah[j if j in cacah else "tolak"] += 1
		if j not in ("baru", "sudah"):
			x = _bersih(h.get("alasan", "?")) if isinstance(h, dict) else "?"
			alasan[x] = alasan.get(x, 0) + 1
	teks = ", ".join(f"{x} x{n}" for x, n in sorted(alasan.items()))
	print(f"baru {cacah['baru']}, sudah {cacah['sudah']}, tolak {cacah['tolak']}" + (f" ({teks})" if teks else ""))
	simpan_keadaan(berkas, {"seq": seq, "terakhir": keadaan.get("terakhir") if a.ulang or a.basi else kejadian})
	return 0 if cacah["tolak"] == 0 else 1


if __name__ == "__main__":
	try:
		sys.exit(main())
	except KeyboardInterrupt:
		sys.exit(130)
