#!/usr/bin/env python3
r"""Fake site PC (PC BPT or PC SPBE): activation, heartbeat and renewal against the device host, as `agen-lokasi`
will do them (contract `docs/superpowers/specs/2026-11-14-kontrak-perangkat-v1.md`, sections 2-4).

Python standard library plus the `openssl` binary (env `OPENSSL`, default /opt/homebrew/bin/openssl) for the key and
the CSR; needs Python 3.14 (`python3.14`). DEV AND TEST ONLY.

    python3.14 tools/pc_tiruan.py aktivasi --url U --jenis BPT|SPBE --kode-file F --dir D [--ca PEM]
        [--gerbang-file G --host H]
    python3.14 tools/pc_tiruan.py lapor --url U --dir D [...]
    python3.14 tools/pc_tiruan.py perpanjang --url U --dir D [...]
    python3.14 tools/pc_tiruan.py siap --url U [--tunggu 90] [...]
    python3.14 tools/pc_tiruan.py retest --url U --dir D --json F [...]
    python3.14 tools/pc_tiruan.py unggah --url U --dir D --id-mesin X --stasiun N --berkas F [...]
    python3.14 tools/pc_tiruan.py unduh --url U --dir D --versi X.Y.Z --keluar F [--lanjut] [...]

Two modes. Through nginx (`--url https://localhost:8445 --ca <replication ca.crt>`): TLS verified against `--ca`, and
after activation the PC presents `klien.pem` (leaf + intermediate) with `kunci.pem`. Straight to the bench (`--url
http://127.0.0.1:8001 --host cloud.localhost --gerbang-file <file>`): it sends the gate secret as `X-BPT-Gerbang-Perangkat`
and, after activation, its own leaf URL-escaped as `X-BPT-Sertifikat`, as nginx would.

`aktivasi` makes an EC P-256 key (`openssl ecparam`) and a CSR (`openssl req -subj /CN=pc`), posts the code read from
`--kode-file` and writes into `--dir` (created 0700; a non-empty one is refused) six files, each 0600 and created new
(O_CREAT|O_EXCL|O_NOFOLLOW): `kunci.pem`, `sertifikat.pem`, `rantai.pem`, `klien.pem`, `token` (`key:secret`), `nama`.
Prints `aktif <nama> <jenis>`; a refused call drops the key again, so the folder can be reused. `lapor` prints
`perpanjang <true|false> waktu_server <iso>`. `perpanjang` makes a new key and CSR as `*.baru`, and only after a 200
renames the new key, leaf, chain and klien.pem over the old ones; prints `diperpanjang <sertifikat_sampai>`. `siap`
posts an empty activation until the cloud answers 417 (past the gate and the CA: site config is cached up to 60 s per
process), at most `--tunggu` seconds; prints `siap`. A PC BPT's data doors (jalur retest, kontrak-retest-v1): `retest`
posts the JSON list in `--json` to `bpt.retest.kirim` and prints `<hasil> <id_mesin> <nama or alasan>` per item;
`unggah` posts one photo to `bpt.kamera.unggah` (multipart) and prints `<hasil> [alasan]`.

Exit 0 on success; 1 on an HTTP error (prints `gagal <status> <first _server_messages text>`, status 0 when the
connection failed); 2 on a usage error. Never prints the token, a key, a CSR or the code. A redirect is never followed.
"""

import argparse
import json
import os
import re
import ssl
import stat
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

VERSI_AGEN = "1.0.0"
OPENSSL = os.environ.get("OPENSSL") or "/opt/homebrew/bin/openssl"
JENIS = ("BPT", "SPBE")
BERKAS = ("kunci.pem", "sertifikat.pem", "rantai.pem", "klien.pem", "token", "nama")
POLA_JAWAB = {"api_key": r"[0-9a-f]{32}", "api_secret": r"[0-9a-f]{64}", "nama": r"PL-[0-9]{5,9}"}
PEM_SERT = "-----BEGIN CERTIFICATE-----"


def gagal_pakai(pesan: str):
	print(pesan, file=sys.stderr)
	sys.exit(2)


def _bersih(x, maks=160) -> str:
	"""A server-controlled string made safe for the terminal: printable characters only."""
	return "".join(c for c in str(x) if c.isprintable())[:maks]


def tulis_baru(jalur: str, isi: str) -> None:
	"""A new file, 0600, never over an existing one or through a symlink."""
	fd = os.open(jalur, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
	with os.fdopen(fd, "w") as f:
		f.write(isi)
		f.flush()
		os.fsync(f.fileno())


def buat_kunci_csr(kunci: str) -> str:
	"""A fresh EC P-256 key written by openssl into `kunci` (created empty 0600 first, so the key is never readable by
	others), and its CSR as PEM text from openssl's stdout (never on argv, never printed)."""
	tulis_baru(kunci, "")
	try:
		subprocess.run(
			[OPENSSL, "ecparam", "-genkey", "-name", "prime256v1", "-noout", "-out", kunci],
			check=True,
			capture_output=True,
		)
		r = subprocess.run(
			[OPENSSL, "req", "-new", "-key", kunci, "-subj", "/CN=pc"], check=True, capture_output=True, text=True
		)
	except (OSError, subprocess.CalledProcessError) as e:
		os.remove(kunci)
		gagal_pakai(f"openssl gagal ({OPENSSL}): {type(e).__name__}")
	if stat.S_IMODE(os.stat(kunci).st_mode) != 0o600:
		os.remove(kunci)
		gagal_pakai(f"{kunci} bukan 0600")
	return r.stdout


def baca(jalur: str) -> str:
	try:
		with open(jalur) as f:
			return f.read()
	except OSError as e:
		gagal_pakai(f"Berkas tidak terbaca ({jalur}): {e.strerror}")


class _TanpaAlih(urllib.request.HTTPRedirectHandler):
	"""Never follow a redirect: the token would go with it."""

	def redirect_request(self, req, fp, code, msg, headers, newurl):
		return None


def multipart(medan: dict, nama: str, isi: bytes) -> tuple[bytes, str]:
	"""A multipart/form-data body: the text fields `medan`, then one file part `nama` (as agen-lokasi posts a photo)."""
	batas = "bpt" + os.urandom(12).hex()
	bagian = [
		f'--{batas}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode() for k, v in medan.items()
	]
	bagian.append(
		f'--{batas}\r\nContent-Disposition: form-data; name="{nama}"; filename="foto.webp"\r\n'
		"Content-Type: image/webp\r\n\r\n".encode() + isi + b"\r\n"
	)
	return b"".join(bagian) + f"--{batas}--\r\n".encode(), f"multipart/form-data; boundary={batas}"


def kirim(
	a, metode: str, badan: dict, d: str | None = None, berkas: tuple | None = None, kepala: dict | None = None,
	keluar: str | None = None,
) -> tuple:
	"""POST JSON to a device method, or with `berkas` ((part name, bytes)) `badan` as form fields plus that file part.
	`d`: an activated PC's folder (its token, and its certificate: presented over TLS, or as `X-BPT-Sertifikat` in the
	bench mode). `kepala`: extra request headers. `keluar`: a 200/206 body is streamed into that file (appended on 206)
	and the text is `<status> <Content-Range>`. Returns (HTTP status or 0, parsed JSON or None, text)."""
	if berkas:
		data, jenis = multipart(badan, *berkas)
	else:
		data, jenis = json.dumps(badan).encode(), "application/json"
	req = urllib.request.Request(a.url.rstrip("/") + "/api/method/" + metode, data=data, method="POST")
	req.add_header("Content-Type", jenis)
	req.add_header("Accept", "application/json")
	if a.host:
		req.add_header("Host", a.host)
	if a.gerbang:
		req.add_header("X-BPT-Gerbang-Perangkat", a.gerbang)
	konteks = ssl.create_default_context(cafile=a.ca) if a.ca else ssl.create_default_context()
	if d:
		req.add_header("Authorization", "token " + baca(os.path.join(d, "token")).strip())
		if a.gerbang:
			sert = baca(os.path.join(d, "sertifikat.pem"))
			req.add_header("X-BPT-Sertifikat", urllib.parse.quote(sert, safe=""))
		if a.url.startswith("https://"):
			try:
				konteks.load_cert_chain(os.path.join(d, "klien.pem"), os.path.join(d, "kunci.pem"))
			except (OSError, ssl.SSLError) as e:
				gagal_pakai(f"klien.pem/kunci.pem tidak terbaca: {type(e).__name__}")
	for k, v in (kepala or {}).items():
		req.add_header(k, v)
	opener = urllib.request.build_opener(_TanpaAlih, urllib.request.HTTPSHandler(context=konteks))
	try:
		with opener.open(req, timeout=60) as r:
			if keluar and r.status in (200, 206):
				with open(keluar, "ab" if r.status == 206 else "wb") as f:
					while potong := r.read(1 << 20):
						f.write(potong)
				return r.status, None, r.headers.get("Content-Range") or ""
			status, teks = r.status, r.read().decode("utf-8", "replace")
	except urllib.error.HTTPError as e:
		status, teks = e.code, e.read().decode("utf-8", "replace")
	except (urllib.error.URLError, OSError) as e:
		return 0, None, str(getattr(e, "reason", e))
	try:
		jawab = json.loads(teks)
	except ValueError:
		jawab = None
	return status, jawab if isinstance(jawab, dict) else None, teks


def pesan(jawab, teks: str = "") -> str:
	"""The first `_server_messages` text (Frappe's envelope, contract 1.5), else nothing usable."""
	try:
		return json.loads(json.loads(jawab["_server_messages"])[0])["message"]
	except Exception:
		return "" if jawab else teks[:60]


def gagal(status: int, jawab, teks: str) -> int:
	print(f"gagal {status} {_bersih(pesan(jawab, teks))}".rstrip())
	return 1


def pesan_ok(jawab) -> dict | None:
	m = (jawab or {}).get("message")
	return m if isinstance(m, dict) else None


def aktivasi(a) -> int:
	d = a.dir
	if os.path.lexists(d):
		if os.path.islink(d) or not os.path.isdir(d) or os.listdir(d):
			gagal_pakai(f"--dir harus folder kosong atau belum ada: {d}")
	else:
		os.mkdir(d, 0o700)
	os.chmod(d, 0o700)
	kode = baca(a.kode_file).strip()
	kunci = os.path.join(d, "kunci.pem")
	csr = buat_kunci_csr(kunci)
	status, jawab, teks = kirim(
		a, "bpt.perangkat.aktivasi", {"kode": kode, "jenis": a.jenis, "csr": csr, "versi_agen": VERSI_AGEN}
	)
	m = pesan_ok(jawab)
	baik = (
		status == 200
		and m is not None
		and all(isinstance(m.get(k), str) and re.fullmatch(p, m[k]) for k, p in POLA_JAWAB.items())
		and all(isinstance(m.get(k), str) and m[k].startswith(PEM_SERT) for k in ("sertifikat", "rantai"))
		and m.get("jenis") == a.jenis
	)
	if not baik:
		os.remove(kunci)  # the code may be retried with this folder
		if status == 200:
			print("gagal 200 jawaban aktivasi tidak sah")
			return 1
		return gagal(status, jawab, teks)
	tulis_baru(os.path.join(d, "sertifikat.pem"), m["sertifikat"])
	tulis_baru(os.path.join(d, "rantai.pem"), m["rantai"])
	tulis_baru(os.path.join(d, "klien.pem"), m["sertifikat"] + m["rantai"])
	tulis_baru(os.path.join(d, "token"), f"{m['api_key']}:{m['api_secret']}\n")
	tulis_baru(os.path.join(d, "nama"), m["nama"] + "\n")
	print(f"aktif {m['nama']} {m['jenis']}")
	return 0


def _siap_dir(d: str) -> None:
	for b in BERKAS:
		if not os.path.isfile(os.path.join(d, b)):
			gagal_pakai(f"PC belum diaktivasi: {os.path.join(d, b)} tidak ada")


def lapor(a) -> int:
	_siap_dir(a.dir)
	status, jawab, teks = kirim(
		a,
		"bpt.perangkat.lapor",
		{"antrian": 0, "tertua": None, "versi_agen": VERSI_AGEN, "karantina": 0},
		a.dir,
	)
	m = pesan_ok(jawab)
	if status != 200 or m is None or not isinstance(m.get("perpanjang"), bool):
		return gagal(status, jawab, teks)
	print(f"perpanjang {'true' if m['perpanjang'] else 'false'} waktu_server {_bersih(m.get('waktu_server'))}")
	return 0


def perpanjang(a) -> int:
	d = a.dir
	_siap_dir(d)
	baru = {b: os.path.join(d, b + ".baru") for b in ("kunci.pem", "sertifikat.pem", "rantai.pem", "klien.pem")}
	for jalur in baru.values():
		if os.path.lexists(jalur):
			os.remove(jalur)  # an earlier run's leftover; the current files stay untouched
	csr = buat_kunci_csr(baru["kunci.pem"])
	status, jawab, teks = kirim(a, "bpt.perangkat.perpanjang", {"csr": csr}, d)
	m = pesan_ok(jawab)
	if (
		status != 200
		or m is None
		or not all(isinstance(m.get(k), str) and m[k].startswith(PEM_SERT) for k in ("sertifikat", "rantai"))
	):
		os.remove(baru["kunci.pem"])
		return gagal(status, jawab, teks)
	tulis_baru(baru["sertifikat.pem"], m["sertifikat"])
	tulis_baru(baru["rantai.pem"], m["rantai"])
	tulis_baru(baru["klien.pem"], m["sertifikat"] + m["rantai"])
	# the key last: a crash mid-way never pairs a new key with an old certificate
	for b in ("sertifikat.pem", "rantai.pem", "klien.pem", "kunci.pem"):
		os.replace(baru[b], os.path.join(d, b))
	print(f"diperpanjang {_bersih(m.get('sertifikat_sampai'))}")
	return 0


def retest(a) -> int:
	"""One `bpt.retest.kirim` batch (kontrak-retest-v1): the items are the JSON list in `--json`. Prints one line per
	item, `<hasil> <id_mesin> <nama or alasan>`; exit 1 on a refused item or a non-200."""
	_siap_dir(a.dir)
	try:
		item = json.loads(baca(a.json))
	except ValueError:
		gagal_pakai(f"{a.json} bukan JSON")
	if not isinstance(item, list) or not item:
		gagal_pakai(f"{a.json} harus daftar retest yang tidak kosong")
	status, jawab, teks = kirim(a, "bpt.retest.kirim", {"versi": 1, "retest": item}, a.dir)
	m = pesan_ok(jawab)
	if status != 200 or m is None or not isinstance(m.get("hasil"), list):
		return gagal(status, jawab, teks)
	tolak = 0
	for h in m["hasil"]:
		h = h if isinstance(h, dict) else {}
		tolak += h.get("hasil") not in ("baru", "sudah")
		print(_bersih(f"{h.get('hasil')} {h.get('id_mesin')} {h.get('nama') or h.get('alasan') or ''}").rstrip())
	return 1 if tolak else 0


def unggah(a) -> int:
	"""One photo to `bpt.kamera.unggah` (kontrak-retest-v1 section 6): multipart, `id_mesin`, `stasiun`, the file part
	`berkas` read from `--berkas`. Prints `<hasil> [alasan]`; exit 1 on `tolak` or a non-200."""
	_siap_dir(a.dir)
	try:
		with open(a.berkas, "rb") as f:
			isi = f.read()
	except OSError as e:
		gagal_pakai(f"Berkas tidak terbaca ({a.berkas}): {e.strerror}")
	status, jawab, teks = kirim(
		a, "bpt.kamera.unggah", {"id_mesin": a.id_mesin, "stasiun": str(a.stasiun)}, a.dir, ("berkas", isi)
	)
	m = pesan_ok(jawab)
	if status != 200 or m is None or not isinstance(m.get("hasil"), str):
		return gagal(status, jawab, teks)
	print(_bersih(f"{m['hasil']} {m.get('alasan') or ''}").rstrip())
	return 1 if m["hasil"] == "tolak" else 0


def unduh(a) -> int:
	"""This PC's release bundle from `bpt.perangkat.unduh` (kontrak-pembaruan-v1 section 4) into `--keluar`: the whole
	file, or with `--lanjut` the rest after the bytes already there (`Range: bytes=<size>-`, appended on a 206). Prints
	`unduh <status> <size> <sha256>`; exit 1 on a non-2xx."""
	import hashlib

	_siap_dir(a.dir)
	kepala = {}
	if a.lanjut and os.path.isfile(a.keluar):
		kepala["Range"] = f"bytes={os.path.getsize(a.keluar)}-"
	status, jawab, teks = kirim(a, "bpt.perangkat.unduh", {"versi": a.versi}, a.dir, kepala=kepala, keluar=a.keluar)
	if status not in (200, 206):
		return gagal(status, jawab, teks)
	h = hashlib.sha256()
	with open(a.keluar, "rb") as f:
		while potong := f.read(1 << 20):
			h.update(potong)
	print(f"unduh {status} {os.path.getsize(a.keluar)} {h.hexdigest()}")
	return 0


def siap(a) -> int:
	batas = time.monotonic() + a.tunggu
	while True:
		status, jawab, teks = kirim(a, "bpt.perangkat.aktivasi", {})
		if status == 417:
			print("siap")
			return 0
		if time.monotonic() >= batas:
			return gagal(status, jawab, teks)
		time.sleep(10)  # nginx lets aktivasi through 6 a minute per address


def main(argv=None) -> int:
	p = argparse.ArgumentParser(description="Fake site PC: aktivasi, lapor, perpanjang, siap.")
	sub = p.add_subparsers(dest="perintah", required=True)
	umum = argparse.ArgumentParser(add_help=False)
	umum.add_argument("--url", required=True, help="device host (https://...) or the bench (http://127.0.0.1:8001)")
	umum.add_argument("--ca", help="PEM of the CA that signed the server certificate (verification is always on)")
	umum.add_argument("--gerbang-file", help="bench mode: file with the gate secret, sent as X-BPT-Gerbang-Perangkat")
	umum.add_argument("--host", help="Host header, for a bench reached by 127.0.0.1")
	s = sub.add_parser("aktivasi", parents=[umum])
	s.add_argument("--jenis", required=True, choices=JENIS)
	s.add_argument("--kode-file", required=True, help="file holding the one-time code")
	s.add_argument("--dir", required=True, help="the PC's state folder (new or empty)")
	for nama in ("lapor", "perpanjang"):
		sub.add_parser(nama, parents=[umum]).add_argument("--dir", required=True)
	sub.add_parser("siap", parents=[umum]).add_argument("--tunggu", type=float, default=90)
	s = sub.add_parser("retest", parents=[umum])
	s.add_argument("--dir", required=True)
	s.add_argument("--json", required=True, help="file holding the JSON list of retest items")
	s = sub.add_parser("unggah", parents=[umum])
	s.add_argument("--dir", required=True)
	s.add_argument("--id-mesin", required=True)
	s.add_argument("--stasiun", required=True, type=int)
	s.add_argument("--berkas", required=True, help="the WebP lossless photo")
	s = sub.add_parser("unduh", parents=[umum])
	s.add_argument("--dir", required=True)
	s.add_argument("--versi", required=True, help="the release, X.Y.Z (the PC's target)")
	s.add_argument("--keluar", required=True, help="file the bundle is written to")
	s.add_argument("--lanjut", action="store_true", help="resume: Range from the size already in --keluar")
	a = p.parse_args(argv)
	bagian = urllib.parse.urlsplit(a.url)
	if bagian.scheme not in ("http", "https") or not bagian.hostname or bagian.path not in ("", "/"):
		gagal_pakai("--url harus http(s)://host[:port] tanpa jalur")
	# BPT_HOST_IP: the dev bench's LAN address, opted in when another stack holds 127.0.0.1:8001 (tools.md)
	lokal = ("127.0.0.1", "localhost", *filter(None, [os.environ.get("BPT_HOST_IP")]))
	if bagian.scheme == "http" and bagian.hostname not in lokal:
		gagal_pakai("http polos hanya untuk 127.0.0.1, localhost atau BPT_HOST_IP")
	a.gerbang = baca(a.gerbang_file).strip() if a.gerbang_file else None
	return {
		"aktivasi": aktivasi, "lapor": lapor, "perpanjang": perpanjang, "siap": siap, "retest": retest, "unggah": unggah,
		"unduh": unduh,
	}[a.perintah](a)


if __name__ == "__main__":
	try:
		sys.exit(main())
	except KeyboardInterrupt:
		sys.exit(130)
