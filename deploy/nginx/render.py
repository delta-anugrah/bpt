#!/usr/bin/env python3
"""Renders BPT's nginx config (P4, spec §6.2) from the two templates beside this file and prints it on stdout.

	render.py replikasi --host H --port P --situs S --hulu URL --dir D [--gema]
	render.py utama --situs S --hulu URL --dir D (--sertifikat-le DIR [--tls13] [--klien-ca FILE] | --lokal) [--gema]
	render.py perangkat --host H --port P --situs S --hulu URL --dir D
	render.py periksa

`perangkat` is the device host perangkat.<domain> (bpt-perangkat.conf.in, integrasi-lokasi Task 1.2): `limit_req_zone`s, a
`log_format`, an `upstream` and one `server` on port P (443 is fine: SNI beside other vhosts) with TLS 1.3 and an
optional client certificate from the device CA, one `location =` per `bpt.perangkat_gerbang.METODE` (POST only, a
fixed upstream path, a verified certificate except on `TANPA_SERTIFIKAT`). Its include files in --dir:
perangkat-server.crt, perangkat-server.key, perangkat-rantai.crt, perangkat-crl.pem and perangkat-gerbang.conf (exactly
`set $bpt_gerbang_perangkat "<48 hex>";`). For a local test pass `--hulu http://127.0.0.1:8099` to reuse the
replication render's echo block.
`replikasi` is the replication gate (bpt-replikasi.conf.in): `limit_req_zone`, `log_format`, an `upstream` and one
`server` on port P with TLS 1.3 and client certificates, one `location =` per `bpt.replikasi.sumber.METODE`, each
limited to the HTTP method of its `@frappe.whitelist(methods=[...])` line in sumber.py and refusing a `cmd` or `sid`
query field.
`utama` is the hardened main vhost (bpt-utama.conf.in): certbot's shape (a port-80 redirect block and a 443 block with
the Let's Encrypt lines from --sertifikat-le), or with --lokal one plain-HTTP `listen 8080` block standing in for
Cloudflare-terminated traffic (the local Docker test). `--tls13` replaces certbot's options (TLS 1.2 and 1.3) with
TLS 1.3 only: the bptauto server (deploy/ansible) puts the device host on the same 443, and nginx takes the TLS
versions from this default server before SNI picks a block; the demo droplet keeps certbot's options. `--klien-ca`
(with --tls13) requires a client certificate from that CA on Desk's 443 block: Cloudflare's Authenticated Origin Pulls,
so a request that skips Cloudflare (the origin IP is public through the DNS-only device name) gets no Desk. The output is a plain sequence of directives valid inside
nginx's `http {}`, no wrapper: the droplet appends it to smagri.conf (deploy/droplet/nginx_bpt.py), the local test
wraps it (tools/nginx_lokal.sh).

--dir is where the include files live (`/etc/nginx/bpt` on the droplet): replikasi-ca.crt, replikasi-crl.pem,
replikasi-server.crt, replikasi-server.key, replikasi-gerbang.conf (exactly `set $bpt_gerbang "<48 hex>";`: a missing
or empty one leaves the variable undefined and fails `nginx -t`),
replikasi-izin.conf (`allow <cidr>;` lines) and cloudflare.conf (`set_real_ip_from` lines). Secrets, keys and
addresses stay in those files, never in the rendered text.

--gema (TEST ONLY) adds an internal echo server on 127.0.0.1:8099 and points --hulu at it: it answers
`X-BPT-Gerbang|X-BPT-IP|X-Forwarded-For|Authorization|request_uri|certificate present 0/1|X-BPT-Gerbang-Perangkat`, so
tools/uji_gerbang.sh can see what the gate sends upstream. Render it once per nginx: for a second block pass
`--hulu http://127.0.0.1:8099` instead.

METODE is read from bpt/replikasi/sumber.py (the source of truth); the renderer exits 2 when it is not exactly the
six names below or when tools/gerbang_dev.py's copy differs. Each `location =` carries its own
`client_max_body_size` (UKURAN_BADAN: `spk` 12m for its PDF, the rest the server's 2m). `periksa` renders everything with dummy values and
asserts the pinned decisions. Standard library only; Python 3.9+ (it runs on the droplet)."""

import argparse
import re
import sys
import urllib.parse
from pathlib import Path

DI_SINI = Path(__file__).resolve().parent
REPO = DI_SINI.parent.parent
SUMBER_PY = REPO / "bpt" / "replikasi" / "sumber.py"
GERBANG_DEV_PY = REPO / "tools" / "gerbang_dev.py"
AWALAN = "bpt.replikasi.sumber."
METODE_SAH = ("tarik", "ringkasan", "daftar", "ambil", "alokasi", "spk")
UKURAN_SERVER = "2m"  # the server block's client_max_body_size
UKURAN_BADAN = {"spk": "12m"}  # per location; every other method keeps UKURAN_SERVER
GEMA = "127.0.0.1:8099"
PERANGKAT_PY = REPO / "bpt" / "perangkat_gerbang.py"
METODE_PERANGKAT_SAH = (
	"bpt.spbe.kirim",
	"bpt.spbe.tarik_dokumen",
	"bpt.spbe.cek_dokumen",
	"bpt.spbe.tarik_master",
	"bpt.spbe.cari",
	"bpt.spbe.daftar_tag",
	"bpt.spbe.gi",
	"bpt.spbe.unggah_foto",
	"bpt.kejadian.terima",
	"bpt.wajah_gagal.terima",
	"bpt.retest.kirim",
	"bpt.kamera.unggah",
	"bpt.perangkat.lapor",
	"bpt.perangkat.perpanjang",
	"bpt.perangkat.unduh",
	"bpt.perangkat.aktivasi",
)
TANPA_SERTIFIKAT_SAH = ("bpt.perangkat.aktivasi",)
# the public path of each device method (Abel 2026-12-24). It lives in nginx only: both this and the old
# /api/method/<method> (PCs with an older agen-lokasi) go to the same fixed upstream path, so the app sees no new path.
JALUR_V1 = {
	"bpt.spbe.kirim": "/api/v1/spbe/events",
	"bpt.spbe.tarik_dokumen": "/api/v1/spbe/documents/sync",
	"bpt.spbe.cek_dokumen": "/api/v1/spbe/documents/lookup",
	"bpt.spbe.tarik_master": "/api/v1/spbe/master-data/sync",
	"bpt.spbe.cari": "/api/v1/spbe/master-data/lookup",
	"bpt.spbe.daftar_tag": "/api/v1/spbe/rfid-tags",
	"bpt.spbe.gi": "/api/v1/spbe/goods-issues",
	"bpt.spbe.unggah_foto": "/api/v1/spbe/visit-photos",
	"bpt.kejadian.terima": "/api/v1/spbe/site-events",
	"bpt.wajah_gagal.terima": "/api/v1/spbe/face-failures",
	"bpt.retest.kirim": "/api/v1/bpt/retests",
	"bpt.kamera.unggah": "/api/v1/bpt/retest-photos",
	"bpt.perangkat.lapor": "/api/v1/devices/heartbeats",
	"bpt.perangkat.perpanjang": "/api/v1/devices/certificates",
	"bpt.perangkat.unduh": "/api/v1/devices/releases/download",
	"bpt.perangkat.aktivasi": "/api/v1/devices/activations",
}
UKURAN_PERANGKAT = "1m"  # the device server block's client_max_body_size (device contract 1.1)
# per device location: the photo door takes one WebP lossless panorama, at most 10 MB (kamera.UNGGAH_FOTO_MAKS), plus
# the multipart envelope (kamera.UNGGAH_BADAN_MAKS 12 MB)
UKURAN_BADAN_PERANGKAT = {"bpt.kamera.unggah": "12m"}
# per device location, after the proxy lines: the release door answers a bundle of up to 1 GiB (update contract 4),
# streamed to the PC as it comes instead of spooled into a temp file on the host
TAMBAHAN_PERANGKAT = {"bpt.perangkat.unduh": "        proxy_buffering off;"}
EMPAT_KOSONG = tuple(
	f'proxy_set_header {h} "";'
	for h in ("X-BPT-Gerbang", "X-BPT-Sertifikat", "X-BPT-IP", "X-BPT-Gerbang-Perangkat")
)

BLOK_GEMA = """
# TEST ONLY (render.py --gema): echoes what the gate sends upstream; never rendered for a server
server {
    listen 127.0.0.1:8099;
    server_tokens off;
    access_log off;
    default_type text/plain;
    set $bpt_gema_sertifikat 0;
    if ($http_x_bpt_sertifikat) {
        set $bpt_gema_sertifikat 1;
    }
    return 200 "$http_x_bpt_gerbang|$http_x_bpt_ip|$http_x_forwarded_for|$http_authorization|$request_uri|$bpt_gema_sertifikat|$http_x_bpt_gerbang_perangkat";
}
"""

DENGAR_LE = """    listen 443 ssl;
    ssl_certificate @LE@/fullchain.pem;
    ssl_certificate_key @LE@/privkey.pem;
    include /etc/letsencrypt/options-ssl-nginx.conf;
    ssl_dhparam /etc/letsencrypt/ssl-dhparams.pem;"""
# --tls13 (the bptauto server, deploy/ansible): the device host shares this 443 and nginx 1.24 takes the TLS versions
# from the address's default server (this one) before SNI picks a block, so certbot's TLSv1.2 let a PC handshake 1.2
# there (Ansible VM test, 2026-12-01). Desk sits behind Cloudflare, which reaches the origin over TLS 1.3
DENGAR_LE_13 = """    listen 443 ssl;
    ssl_certificate @LE@/fullchain.pem;
    ssl_certificate_key @LE@/privkey.pem;
    ssl_protocols TLSv1.3;
    ssl_session_tickets off;"""
DENGAR_LOKAL = "    listen 8080;"
ALIH_LE = """server {
    listen 80;
    server_name @SITUS@;
    return 301 https://$host$request_uri;
}
"""

NAMA_SAH = re.compile(r"^[a-z0-9]([a-z0-9.-]{0,251}[a-z0-9])?$")
DIR_SAH = re.compile(r"^/[A-Za-z0-9._/-]*$")


class Tolak(Exception):
	"""A refused input: exit 2 with the message."""


def _metode_dari(berkas: Path, awalan: str, nama_tabel: str = "METODE") -> tuple:
	try:
		teks = berkas.read_text(encoding="utf-8")
	except OSError as e:
		raise Tolak(f"tidak bisa membaca {berkas}: {e}") from None
	m = re.search(rf"^{nama_tabel} = \((.*?)\)", teks, re.M | re.S)
	if not m:
		raise Tolak(f"baris `{nama_tabel} = (...)` tidak ditemukan di {berkas}")
	nama = re.findall(r"\"([^\"]*)\"", m.group(1))
	if any(not n.startswith(awalan) for n in nama):
		raise Tolak(f"METODE di {berkas} memuat nama tanpa awalan {awalan!r}: {nama}")
	return tuple(n[len(awalan) :] for n in nama)


def http_metode() -> dict:
	"""name -> the one HTTP method of each METODE endpoint, read from its `@frappe.whitelist(methods=["…"])` line in
	sumber.py (the source of truth); refused unless every name has exactly one GET or POST."""
	try:
		teks = SUMBER_PY.read_text(encoding="utf-8")
	except OSError as e:
		raise Tolak(f"tidak bisa membaca {SUMBER_PY}: {e}") from None
	hasil = {}
	for nama in metode():
		m = re.findall(r'^@frappe\.whitelist\(methods=\["(GET|POST)"\]\)\ndef ' + nama + r"\(", teks, re.M)
		if len(m) != 1:
			raise Tolak(
				f'{SUMBER_PY}: `def {nama}` tanpa tepat satu @frappe.whitelist(methods=["GET"|"POST"])'
			)
		hasil[nama] = m[0]
	return hasil


def metode() -> tuple:
	"""The six method names from sumber.py, checked against the pinned list and gerbang_dev.py's copy."""
	dari_sumber = _metode_dari(SUMBER_PY, AWALAN)
	if sorted(dari_sumber) != sorted(METODE_SAH) or len(set(dari_sumber)) != len(dari_sumber):
		raise Tolak(f"METODE di {SUMBER_PY} bukan tepat {METODE_SAH}: {dari_sumber}")
	dari_dev = _metode_dari(GERBANG_DEV_PY, "")
	if sorted(dari_dev) != sorted(dari_sumber) or len(dari_dev) != len(dari_sumber):
		raise Tolak(f"METODE di {GERBANG_DEV_PY} {dari_dev} berbeda dari {SUMBER_PY} {dari_sumber}")
	return dari_sumber


def metode_perangkat() -> tuple:
	"""The sixteen dotted device method names from perangkat_gerbang.py, refused unless exactly METODE_PERANGKAT_SAH."""
	nama = tuple("bpt." + n for n in _metode_dari(PERANGKAT_PY, "bpt."))
	if sorted(nama) != sorted(METODE_PERANGKAT_SAH) or len(set(nama)) != len(nama):
		raise Tolak(f"METODE di {PERANGKAT_PY} bukan tepat {METODE_PERANGKAT_SAH}: {nama}")
	return nama


def tanpa_sertifikat() -> tuple:
	"""The methods open without a client certificate: exactly TANPA_SERTIFIKAT_SAH, all inside METODE."""
	nama = tuple("bpt." + n for n in _metode_dari(PERANGKAT_PY, "bpt.", "TANPA_SERTIFIKAT"))
	if nama != TANPA_SERTIFIKAT_SAH or not set(nama) <= set(metode_perangkat()):
		raise Tolak(f"TANPA_SERTIFIKAT di {PERANGKAT_PY} bukan tepat {TANPA_SERTIFIKAT_SAH}: {nama}")
	return nama


def whitelist_perangkat() -> dict:
	"""name -> (the one HTTP method, allow_guest) of each device method, read from its `@frappe.whitelist(...)` line
	(a comment line above the decorator is fine); refused unless every one has exactly one such line."""
	hasil = {}
	for nama in metode_perangkat():
		bagian = nama.split(".")
		berkas = REPO.joinpath(*bagian[:-2], bagian[-2] + ".py")
		try:
			teks = berkas.read_text(encoding="utf-8")
		except OSError as e:
			raise Tolak(f"tidak bisa membaca {berkas}: {e}") from None
		m = re.findall(
			r'^@frappe\.whitelist\((allow_guest=True, )?methods=\["(GET|POST)"\]\)\ndef ' + bagian[-1] + r"\(",
			teks,
			re.M,
		)
		if len(m) != 1:
			raise Tolak(
				f'{berkas}: `def {bagian[-1]}` tanpa tepat satu @frappe.whitelist(methods=["GET"|"POST"])'
			)
		hasil[nama] = (m[0][1], bool(m[0][0]))
	return hasil


def _nama(nilai: str, apa: str) -> str:
	if not NAMA_SAH.match(nilai):
		raise Tolak(f"{apa} tidak sah (huruf kecil, angka, titik, tanda hubung): {nilai!r}")
	return nilai


def _dir(nilai: str, apa: str = "--dir") -> str:
	nilai = nilai.rstrip("/") or "/"
	if not DIR_SAH.match(nilai) or "/../" in nilai + "/" or nilai == "/":
		raise Tolak(f"{apa} harus jalur absolut sederhana: {nilai!r}")
	return nilai


def _hulu(url: str) -> tuple:
	"""(scheme, host:port) of an upstream URL with no path, query or credentials."""
	u = urllib.parse.urlsplit(url)
	if u.scheme not in ("http", "https") or not u.hostname or u.username or u.password:
		raise Tolak(f"--hulu harus URL http(s)://host:port: {url!r}")
	if u.path not in ("", "/") or u.query or u.fragment:
		raise Tolak(f"--hulu tanpa jalur atau query: {url!r}")
	host = u.hostname
	if not re.match(r"^[A-Za-z0-9.-]+$", host):
		raise Tolak(f"--hulu: host tidak sah: {host!r}")
	try:
		port = u.port or (443 if u.scheme == "https" else 80)
	except ValueError:
		raise Tolak(f"--hulu: port tidak sah: {url!r}") from None
	return u.scheme, f"{host}:{port}"


def _isi(teks: str, nilai: dict) -> str:
	for k, v in nilai.items():
		teks = teks.replace(f"@{k}@", v)
	sisa = re.findall(r"@[A-Z_]+@", teks)
	if sisa:
		raise Tolak(f"placeholder tidak terisi: {sorted(set(sisa))}")
	return teks


def replikasi(host: str, port: int, situs: str, hulu: str, dir_: str, gema: bool = False) -> str:
	daftar = metode()
	if not 1 <= port <= 65535:
		raise Tolak(f"--port tidak sah: {port}")
	if port in (80, 443):
		raise Tolak(
			f"--port {port} dipakai bersama vhost lain (sawit): pilih port khusus replikasi, mis. 8443"
		)
	if gema:
		hulu = f"http://{GEMA}"
	skema, alamat = _hulu(hulu)
	teks = (DI_SINI / "bpt-replikasi.conf.in").read_text(encoding="utf-8")
	m = re.search(r"^@ULANG@\n(.*?)^@ULANG_SELESAI@\n", teks, re.M | re.S)
	if not m:
		raise Tolak("bpt-replikasi.conf.in: bagian @ULANG@ ... @ULANG_SELESAI@ tidak ditemukan")
	http = http_metode()
	lokasi = "".join(
		m.group(1)
		.replace("@METODE@", nama)
		.replace("@HTTP@", http[nama])
		.replace("@BADAN@", UKURAN_BADAN.get(nama, UKURAN_SERVER))
		for nama in daftar
	)
	teks = teks[: m.start()] + lokasi + teks[m.end() :]
	teks = _isi(
		teks,
		{
			"HOST": _nama(host, "--host"),
			"PORT": str(port),
			"SITUS": _nama(situs, "--situs"),
			"SKEMA": skema,
			"HULU": alamat,
			"DIR": _dir(dir_),
		},
	)
	return teks + (BLOK_GEMA if gema else "")


# one copy of the proxy lines of a device location (the aktivasi one and the three others cannot drift apart)
KEPALA_PERANGKAT = """        proxy_pass @SKEMA@://bpt_perangkat_hulu/api/method/@METODE@$is_args$args;
        proxy_http_version 1.1;
        proxy_read_timeout 60s;
        proxy_set_header Host @SITUS@;
        proxy_set_header X-Frappe-Site-Name @SITUS@;
        proxy_set_header Connection "";
        proxy_set_header X-BPT-Gerbang-Perangkat $bpt_gerbang_perangkat;
        proxy_set_header X-BPT-Sertifikat $ssl_client_escaped_cert;
        proxy_set_header X-BPT-IP $remote_addr;
        proxy_set_header X-BPT-Gerbang "";
        proxy_set_header X-Forwarded-For "";
        proxy_set_header X-Real-IP "";
        proxy_set_header X-Forwarded-Host "";
        proxy_set_header X-Forwarded-Proto "";
        proxy_set_header Forwarded "";
        proxy_set_header Cookie "";"""


def jalur_perangkat(nama: str) -> tuple[str, str]:
	"""Both public paths of a device method: the /api/v1 one first, then the old one."""
	return JALUR_V1[nama], f"/api/method/{nama}"


def perangkat(host: str, port: int, situs: str, hulu: str, dir_: str) -> str:
	"""The device host block (bpt-perangkat.conf.in): two `location =` (jalur_perangkat) per perangkat_gerbang.METODE."""
	daftar = metode_perangkat()
	sertifikat = tanpa_sertifikat()
	http = whitelist_perangkat()
	if not 1 <= port <= 65535:
		raise Tolak(f"--port tidak sah: {port}")
	if port == 80:
		raise Tolak("--port 80 tidak sah untuk host perangkat (TLS wajib; 443 boleh: SNI bersama vhost lain)")
	skema, alamat = _hulu(hulu)
	teks = (DI_SINI / "bpt-perangkat.conf.in").read_text(encoding="utf-8")
	m = re.search(r"^@ULANG@\n(.*?)^@ULANG_SELESAI@\n", teks, re.M | re.S)
	if not m:
		raise Tolak("bpt-perangkat.conf.in: bagian @ULANG@ ... @ULANG_SELESAI@ tidak ditemukan")
	lokasi = "".join(
		m.group(1)
		.replace("@KEPALA@", KEPALA_PERANGKAT + ("\n" + TAMBAHAN_PERANGKAT[nama] if nama in TAMBAHAN_PERANGKAT else ""))
		.replace("@METODE@", nama)
		.replace("@JALUR@", jalur)
		.replace("@HTTP@", http[nama][0])
		.replace("@BADAN@", UKURAN_BADAN_PERANGKAT.get(nama, UKURAN_PERANGKAT))
		for nama in daftar
		if nama not in sertifikat
		for jalur in jalur_perangkat(nama)
	)
	teks = teks[: m.start()] + lokasi + teks[m.end() :]
	akt = sertifikat[0]
	m = re.search(r"^@ULANG_AKTIVASI@\n(.*?)^@ULANG_AKTIVASI_SELESAI@\n", teks, re.M | re.S)
	if not m:
		raise Tolak("bpt-perangkat.conf.in: bagian @ULANG_AKTIVASI@ ... @ULANG_AKTIVASI_SELESAI@ tidak ditemukan")
	lokasi = "".join(
		m.group(1)
		.replace("@KEPALA_AKTIVASI@", KEPALA_PERANGKAT.replace("@METODE@", akt))
		.replace("@HTTP_AKTIVASI@", http[akt][0])
		.replace("@JALUR@", jalur)
		for jalur in jalur_perangkat(akt)
	)
	teks = teks[: m.start()] + lokasi + teks[m.end() :]
	return _isi(
		teks,
		{
			"HOST": _nama(host, "--host"),
			"PORT": str(port),
			"SITUS": _nama(situs, "--situs"),
			"SKEMA": skema,
			"HULU": alamat,
			"DIR": _dir(dir_),
		},
	)


def utama(
	situs: str, hulu: str, dir_: str, sertifikat_le: str = "", lokal: bool = False, gema: bool = False,
	tls13: bool = False, klien_ca: str = "",
) -> str:
	if gema:
		hulu = f"http://{GEMA}"
	skema, alamat = _hulu(hulu)
	if lokal:
		if tls13 or klien_ca:
			raise Tolak("--tls13 dan --klien-ca hanya dengan --sertifikat-le")
		dengar, alih = DENGAR_LOKAL, ""
	else:
		if not sertifikat_le:
			raise Tolak("utama butuh --sertifikat-le (atau --lokal untuk uji lokal)")
		dengar = (DENGAR_LE_13 if tls13 else DENGAR_LE).replace("@LE@", _dir(sertifikat_le, "--sertifikat-le"))
		if klien_ca:
			if not tls13:
				raise Tolak("--klien-ca hanya dengan --tls13")
			dengar += f"\n    ssl_client_certificate {_dir(klien_ca, '--klien-ca')};\n    ssl_verify_client on;"
		alih = ALIH_LE
	teks = (DI_SINI / "bpt-utama.conf.in").read_text(encoding="utf-8")
	teks = teks.replace("@ALIH@", alih).replace("@DENGAR@", dengar)
	teks = _isi(teks, {"SITUS": _nama(situs, "--situs"), "HULU": f"{skema}://{alamat}", "DIR": _dir(dir_)})
	return teks + (BLOK_GEMA if gema else "")


# --- periksa ---


def _blok(teks: str, kepala: str) -> list:
	"""(head, body) of every block whose head starts with `kepala`, braces matched; comments skipped."""
	bersih = re.sub(r"#[^\n]*", "", teks)
	hasil = []
	for m in re.finditer(r"(?m)^\s*(" + re.escape(kepala) + r"[^{;]*)\{", bersih):
		dalam, i = 1, m.end()
		while dalam and i < len(bersih):
			dalam += {"{": 1, "}": -1}.get(bersih[i], 0)
			i += 1
		if dalam:
			raise AssertionError(f"kurung tidak seimbang setelah {m.group(1)!r}")
		hasil.append((" ".join(m.group(1).split()), bersih[m.end() : i - 1]))
	return hasil


def _baris(isi: str) -> list:
	return [" ".join(b.split()) for b in isi.splitlines() if b.strip()]


def periksa() -> int:
	gagal = []

	def cek(syarat: bool, apa: str) -> None:
		print(("  ok: " if syarat else "  GAGAL: ") + apa)
		if not syarat:
			gagal.append(apa)

	daftar = metode()
	cek(tuple(sorted(daftar)) == tuple(sorted(METODE_SAH)), "METODE sumber.py = gerbang_dev.py = enam nama")

	d = "/etc/nginx/bpt"
	r = replikasi("replikasi.contoh.test", 8443, "situs.contoh.test", "http://127.0.0.1:8090", d)
	u = utama("situs.contoh.test", "http://127.0.0.1:8090", d, "/etc/letsencrypt/live/situs.contoh.test")
	ul = utama("situs.contoh.test", "http://127.0.0.1:8090", d, lokal=True)
	rg = replikasi("localhost", 8443, "cloud.localhost", "http://host.docker.internal:8001", d, gema=True)
	ug = utama("cloud.localhost", "http://host.docker.internal:8001", d, lokal=True, gema=True)
	mz = perangkat("perangkat.contoh.test", 443, "situs.contoh.test", "http://127.0.0.1:8090", d)
	mg = perangkat("localhost", 8445, "cloud.localhost", "http://127.0.0.1:8099", d)

	for nama, t in (
		("replikasi", r),
		("utama", u),
		("utama --lokal", ul),
		("replikasi --gema", rg),
		("perangkat", mz),
		("perangkat lokal", mg),
	):
		cek("$proxy_add_x_forwarded_for" not in t, f"{nama}: tanpa $proxy_add_x_forwarded_for")
		if not nama.startswith("utama"):
			# a PC and the copy read the app's own answers (503 `sibuk` JSON): never the maintenance page
			cek("error_page" not in t and "proxy_intercept_errors" not in t, f"{nama}: tanpa halaman pemeliharaan")
		cek(not re.search(r"@[A-Z_]+@", t), f"{nama}: tanpa placeholder tersisa")
		cek(not re.search(r"(?m)^\s*http\s*\{", t), f"{nama}: tanpa pembungkus http {{}}")
		for kepala, isi in _blok(t, "server"):
			cek(isi.count("{") == isi.count("}"), f"{nama}: kurung seimbang di {kepala}")

	# replication block
	lok = _blok(r, "location")
	persis = sorted(k for k, _ in lok if k.startswith("location ="))
	harap = sorted(f"location = /api/method/{AWALAN}{n}" for n in METODE_SAH)
	cek(persis == harap, "replikasi: tepat enam `location =` (tarik, ringkasan, daftar, ambil, alokasi, spk)")
	cek(
		sorted(k for k, _ in lok) == sorted([*harap, "location /"]),
		"replikasi: selain itu hanya `location /`",
	)
	http = http_metode()
	cek(
		http
		== {"tarik": "GET", "ringkasan": "GET", "daftar": "GET", "ambil": "GET", "alokasi": "POST", "spk": "POST"},
		"sumber.py: tarik/ringkasan/daftar/ambil GET, alokasi/spk POST",
	)
	pola_kueri = 'if ($args ~* "(^|[&;])((c|%63)(m|%6d)|(s|%73)(i|%69))(d|%64)(=|[&;]|$)") {'
	cocok_kueri = re.compile(pola_kueri[pola_kueri.index('"') + 1 : pola_kueri.rindex('"')], re.I)
	for kueri, tolak in (
		("cmd=ping", True),
		("versi=1&CMD=x", True),
		("versi=1&%63md=x", True),
		("c%6Dd=x", True),
		("sid=abc", True),
		("x=1;sid", True),
		("%73%69%64=1", True),
		("versi=1&kursor=0&tanda=a", False),
		("doctype=Plant%20Floor&partisi=", False),
		("nama=%5B%22cmd%3D1%22%5D", False),
		("xcmd=1&sidik=2", False),
	):
		cek(
			bool(cocok_kueri.search(kueri)) == tolak,
			f"pola cmd/sid: {kueri!r} {'ditolak' if tolak else 'lolos'}",
		)
	for k, isi in lok:
		b = _baris(isi)
		if k == "location /":
			cek(
				b == ["root /nonexistent-bpt-replikasi;", "try_files /.tidak-ada =404;"],
				"replikasi: `location /` 404 lewat try_files (sesudah allow/deny)",
			)
			continue
		n = k.rsplit(".", 1)[1]
		cek(
			f"limit_except {http[n]} {{" in b and "deny all;" in b,
			f"replikasi {n}: limit_except {http[n]} saja",
		)
		ukuran = "12m" if n == "spk" else "2m"
		cek(
			[x for x in b if x.startswith("client_max_body_size")] == [f"client_max_body_size {ukuran};"],
			f"replikasi {n}: client_max_body_size {ukuran}",
		)
		cek(
			pola_kueri in b and "rewrite ^ /.tolak last;" in b,
			f"replikasi {n}: kueri cmd/sid ke 404",
		)
		cek(
			f"proxy_pass http://bpt_replikasi_hulu/api/method/{AWALAN}{n}$is_args$args;" in b,
			f"replikasi {n}: proxy_pass ke jalur tetap",
		)
		for wajib in (
			"proxy_set_header Host situs.contoh.test;",
			"proxy_set_header X-Frappe-Site-Name situs.contoh.test;",
			"proxy_set_header X-BPT-Gerbang $bpt_gerbang;",
			"proxy_set_header X-BPT-Sertifikat $ssl_client_escaped_cert;",
			"proxy_set_header X-BPT-IP $remote_addr;",
			'proxy_set_header X-BPT-Gerbang-Perangkat "";',
			'proxy_set_header X-Forwarded-For "";',
			'proxy_set_header X-Real-IP "";',
			'proxy_set_header Cookie "";',
			"proxy_read_timeout 120s;",
		):
			cek(wajib in b, f"replikasi {n}: {wajib}")
	(_, srv), *lain = _blok(r, "server")
	cek(not lain, "replikasi: satu blok server")
	b = _baris(re.sub(r"(?s)location[^{]*\{.*", "", srv))
	cek(
		[x for x in b if x.startswith("ssl_protocols")] == ["ssl_protocols TLSv1.3;"],
		"replikasi: TLSv1.3 saja",
	)
	for wajib in (
		"listen 8443 ssl;",
		"ssl_verify_client on;",
		"ssl_verify_depth 1;",
		f"ssl_crl {d}/replikasi-crl.pem;",
		f"ssl_client_certificate {d}/replikasi-ca.crt;",
		"limit_req zone=bpt_replikasi burst=20 nodelay;",
		"limit_req_status 429;",
		"client_max_body_size 2m;",
		f"include {d}/replikasi-izin.conf;",
		"deny all;",
		f"include {d}/replikasi-gerbang.conf;",
		"underscores_in_headers off;",
		"ssl_session_tickets off;",
		"ssl_session_cache off;",
		"set_real_ip_from 192.0.2.255/32;",
		"add_header Content-Security-Policy \"default-src 'none'\" always;",
		"access_log /var/log/nginx/bpt-replikasi.access.log bpt_replikasi;",
	):
		cek(wajib in b, f"replikasi server: {wajib}")
	cek(
		b.index(f"include {d}/replikasi-izin.conf;") + 1 == b.index("deny all;"),
		"replikasi: deny all tepat setelah daftar izin",
	)
	# the secret only through $bpt_gerbang (set by the include): never a literal, never a second X-BPT-Gerbang line
	gerbang = [x for x in _baris(r) if x.lower().startswith("proxy_set_header x-bpt-gerbang ")]
	cek(
		gerbang == ["proxy_set_header X-BPT-Gerbang $bpt_gerbang;"] * len(METODE_SAH),
		"replikasi: X-BPT-Gerbang hanya dari $bpt_gerbang, satu per location",
	)
	cek(
		not re.search(r"(?m)^\s*set\s+\$bpt_gerbang", r),
		"replikasi: $bpt_gerbang tidak di-set di teks render (hanya di include)",
	)
	cek(
		[x for x in _baris(r) if x.startswith("set_real_ip_from")] == ["set_real_ip_from 192.0.2.255/32;"],
		"replikasi: satu set_real_ip_from lokal (alamat dokumentasi)",
	)
	cek(
		"limit_req_zone $binary_remote_addr zone=bpt_replikasi:1m rate=5r/s;" in _baris(r),
		"replikasi: zona 5r/s",
	)
	cek("$request " not in r and '"$request"' not in r, "replikasi: log tanpa query string")
	cek(GEMA not in r, "replikasi tanpa --gema: tanpa blok gema")

	# main vhost
	for nama, t in (("utama", u), ("utama --lokal", ul)):
		lok = _blok(t, "location")
		cek(len(lok) == 22, f"{nama}: dua puluh dua location")
		for k, isi in lok:
			b = _baris(isi)
			if k == "location = /__bpt_pemeliharaan.html":
				cek(
					b == [
						"internal;",
						f"alias {d}/pemeliharaan.html;",
						'add_header Cache-Control "no-store" always;',
						'add_header Retry-After "30" always;',
					],
					f"{nama}: halaman pemeliharaan internal, dari folder include",
				)
			elif any(x.startswith("proxy_pass") for x in b):
				for wajib in (
					*EMPAT_KOSONG,
					"proxy_set_header X-Forwarded-For $remote_addr;",
					"proxy_set_header X-Real-IP $remote_addr;",
					# Frappe picks the site from this header before Host: the client must not name another site
					"proxy_set_header X-Frappe-Site-Name $host;",
				):
					cek(wajib in b, f"{nama} {k}: {wajib}")
			else:
				cek(b == ["return 404;"], f"{nama} {k}: tanpa proxy, hanya return 404")
		for wajib in (
			"location ^~ /api/method/bpt.replikasi.sumber.",
			"location = /api/method/bpt.mesin.kirim",
			"location = /api/method/bpt.spbe.kirim",
			"location = /api/method/bpt.spbe.tarik_dokumen",
			"location = /api/method/bpt.spbe.cek_dokumen",
			"location = /api/method/bpt.spbe.tarik_master",
			"location = /api/method/bpt.spbe.cari",
			"location = /api/method/bpt.spbe.daftar_tag",
			"location = /api/method/bpt.spbe.gi",
			"location = /api/method/bpt.spbe.unggah_foto",
			"location = /api/method/bpt.kejadian.terima",
			"location = /api/method/bpt.wajah_gagal.terima",
			"location = /api/method/bpt.retest.kirim",
			"location = /api/method/bpt.kamera.unggah",
			"location ^~ /api/method/bpt.perangkat.aktivasi",
			"location ^~ /api/method/bpt.perangkat.lapor",
			"location ^~ /api/method/bpt.perangkat.perpanjang",
			"location ^~ /api/method/bpt.perangkat.unduh",
			"location ~* ^/api/(v[0-9]+/)?method/bpt\\.(replikasi\\.sumber\\.|mesin\\.kirim|spbe\\.(kirim|tarik_dokumen|cek_dokumen|tarik_master|cari|daftar_tag|gi|unggah_foto)|kejadian\\.terima|wajah_gagal\\.terima|retest\\.kirim|kamera\\.unggah|perangkat\\.(aktivasi|lapor|perpanjang|unduh))",
			"location /socket.io",
			"location /",
			"location = /__bpt_pemeliharaan.html",
		):
			cek(wajib in [k for k, _ in lok], f"{nama}: {wajib}")
		cek(
			"proxy_intercept_errors on;" in _baris(t) and "error_page 502 503 504 /__bpt_pemeliharaan.html;" in _baris(t),
			f"{nama}: 502/503/504 ke halaman pemeliharaan",
		)
		cek(not any(x.startswith("error_page") and "404" in x for x in _baris(t)), f"{nama}: 4xx tidak dicegat")
		# Desk's own replikasi methods stay reachable: the temporary-password change, the Pengguna screens (2026-12-02)
		for desk in ("bpt.replikasi.akun.ganti_sandi", "bpt.replikasi.akun_pemilik.daftar"):
			for k, isi in lok:
				if _baris(isi) == ["return 404;"]:
					cek(
						not (k.startswith("location ^~ ") and f"/api/method/{desk}".startswith(k.split(" ", 2)[2]))
						and not (k.startswith("location ~* ") and re.search(k.split(" ", 2)[2], f"/api/method/{desk}", re.I)),
						f"{nama}: {desk} tidak diblok ({k})",
					)
		cek(
			"if ($http_authorization) {" in _baris(t) and "return 403;" in _baris(t),
			f"{nama}: Authorization 403",
		)
		cek(
			'if ($args ~* "(^|[&;])(c|%63)(m|%6d)(d|%64)=[^&;]*bpt(\\.|%2e)(replikasi(\\.|%2e)(?!akun(\\.|%2e|_pemilik(\\.|%2e)))|mesin|spbe|perangkat|retest(\\.|%2e)kirim|kamera(\\.|%2e)unggah|(kejadian|wajah_gagal)(\\.|%2e)terima)") {'
			in _baris(t),
			f"{nama}: kueri cmd=bpt.replikasi (kecuali akun, akun_pemilik)/mesin/spbe/perangkat 404",
		)
		cek(f"include {d}/cloudflare.conf;" in _baris(t), f"{nama}: include cloudflare.conf")
		cek("real_ip_header CF-Connecting-IP;" in _baris(t), f"{nama}: real_ip_header CF-Connecting-IP")
	srv = _blok(u, "server")
	cek(len(srv) == 2, "utama: dua blok server (alih 80 dan 443)")
	cek(
		all(_baris(isi).count("server_name situs.contoh.test;") == 1 for _, isi in srv),
		"utama: server_name persis di kedua blok",
	)
	b = _baris(u)
	for wajib in (
		"listen 80;",
		"return 301 https://$host$request_uri;",
		"listen 443 ssl;",
		"ssl_certificate /etc/letsencrypt/live/situs.contoh.test/fullchain.pem;",
		"ssl_certificate_key /etc/letsencrypt/live/situs.contoh.test/privkey.pem;",
		"include /etc/letsencrypt/options-ssl-nginx.conf;",
		"ssl_dhparam /etc/letsencrypt/ssl-dhparams.pem;",
	):
		cek(wajib in b, f"utama: {wajib}")
	cek(
		len(_blok(ul, "server")) == 1 and "listen 8080;" in _baris(ul),
		"utama --lokal: satu blok, listen 8080",
	)
	cek("ssl" not in ul.replace("ssl_client", ""), "utama --lokal: tanpa TLS")
	u13 = _baris(utama("situs.contoh.test", "http://127.0.0.1:8090", d, "/etc/letsencrypt/live/situs.contoh.test", tls13=True))
	cek(
		[x for x in u13 if x.startswith("ssl_protocols")] == ["ssl_protocols TLSv1.3;"]
		and not any("options-ssl-nginx" in x for x in u13),
		"utama --tls13: TLSv1.3 saja, tanpa opsi certbot (TLSv1.2)",
	)
	cek(not any(x.startswith("ssl_protocols") for x in b), "utama tanpa --tls13: opsi certbot seperti di droplet demo")
	cek(not any(x.startswith("ssl_verify_client") for x in u13 + b), "utama tanpa --klien-ca: tanpa sertifikat klien")
	ua = utama(
		"situs.contoh.test", "http://127.0.0.1:8090", d, "/etc/letsencrypt/live/situs.contoh.test", tls13=True,
		klien_ca=f"{d}/cloudflare-origin-pull-ca.pem",
	)
	blok443 = [isi for kepala, isi in _blok(ua, "server") if "listen 443 ssl;" in _baris(isi)]
	cek(
		len(blok443) == 1
		and f"ssl_client_certificate {d}/cloudflare-origin-pull-ca.pem;" in _baris(blok443[0])
		and "ssl_verify_client on;" in _baris(blok443[0]),
		"utama --klien-ca: blok 443 Desk minta sertifikat klien (Authenticated Origin Pulls)",
	)
	for salah in (
		lambda: utama("situs.contoh.test", "http://127.0.0.1:8090", d, "/etc/x", klien_ca="/etc/ca.pem"),
		lambda: utama("situs.contoh.test", "http://127.0.0.1:8090", d, lokal=True, klien_ca="/etc/ca.pem"),
		lambda: utama("situs.contoh.test", "http://127.0.0.1:8090", d, "/etc/x", tls13=True, klien_ca="ca.pem"),
	):
		try:
			salah()
			cek(False, "utama --klien-ca: ditolak tanpa --tls13, dengan --lokal, atau jalur relatif")
		except Tolak:
			pass

	# device host
	mp = metode_perangkat()
	cek(
		sorted(mp) == sorted(METODE_PERANGKAT_SAH) and len(set(mp)) == len(mp),
		"perangkat_gerbang.METODE = enam belas nama yang disematkan",
	)
	v1 = list(JALUR_V1.values())
	cek(sorted(JALUR_V1) == sorted(METODE_PERANGKAT_SAH), "JALUR_V1: satu jalur per METODE")
	cek(
		len(set(v1)) == len(v1) and all(re.fullmatch(r"/api/v1/(spbe|bpt|devices)(/[a-z]+(-[a-z]+)*)+", j) for j in v1),
		"JALUR_V1: unik, huruf kecil, kebab-case",
	)
	cek(tanpa_sertifikat() == TANPA_SERTIFIKAT_SAH, "perangkat_gerbang.TANPA_SERTIFIKAT = aktivasi saja")
	wl = whitelist_perangkat()
	cek(
		wl == {m: ("POST", m in TANPA_SERTIFIKAT_SAH) for m in METODE_PERANGKAT_SAH},
		"whitelist: semua POST, allow_guest hanya aktivasi",
	)
	zona = ("limit_req_zone $binary_remote_addr zone=bpt_perangkat:10m rate=10r/s;",) + (
		"limit_req_zone $binary_remote_addr zone=bpt_perangkat_aktivasi:1m rate=6r/m;",
	)
	for nama, t, port, alamat in (("perangkat", mz, 443, None), ("perangkat lokal", mg, 8445, "127.0.0.1:8099")):
		lok = _blok(t, "location")
		persis = sorted(k for k, _ in lok if k.startswith("location ="))
		harap = sorted(f"location = {j}" for m in METODE_PERANGKAT_SAH for j in jalur_perangkat(m))
		cek(persis == harap, f"{nama}: tepat 30 `location =` (jalur v1 dan lama per METODE)")
		cek(
			sorted(k for k, _ in lok) == sorted([*harap, "location /"]),
			f"{nama}: selain itu hanya `location /`",
		)
		for k, isi in lok:
			b = _baris(isi)
			if k == "location /":
				cek(b == ["return 404;"], f"{nama}: `location /` hanya return 404")
				continue
			jalur = k.rsplit(" ", 1)[1]
			n = next(m for m in METODE_PERANGKAT_SAH if jalur in jalur_perangkat(m))
			kepala = f"{nama} {jalur}"
			cek("limit_except POST {" in b and "deny all;" in b, f"{kepala}: limit_except POST saja")
			i = b.index(pola_kueri) if pola_kueri in b else -1
			cek(i >= 0 and b[i + 1 : i + 2] == ["return 404;"], f"{kepala}: kueri cmd/sid ke 404")
			for wajib in (
				f"proxy_pass http://bpt_perangkat_hulu/api/method/{n}$is_args$args;",
				"proxy_read_timeout 60s;",
				"proxy_set_header Host situs.contoh.test;" if t is mz else "proxy_set_header Host cloud.localhost;",
				"proxy_set_header X-Frappe-Site-Name situs.contoh.test;"
				if t is mz
				else "proxy_set_header X-Frappe-Site-Name cloud.localhost;",
				"proxy_set_header X-BPT-Gerbang-Perangkat $bpt_gerbang_perangkat;",
				"proxy_set_header X-BPT-Sertifikat $ssl_client_escaped_cert;",
				"proxy_set_header X-BPT-IP $remote_addr;",
				'proxy_set_header X-BPT-Gerbang "";',
				'proxy_set_header X-Forwarded-For "";',
				'proxy_set_header X-Real-IP "";',
				'proxy_set_header X-Forwarded-Host "";',
				'proxy_set_header X-Forwarded-Proto "";',
				'proxy_set_header Forwarded "";',
				'proxy_set_header Cookie "";',
				'proxy_set_header Connection "";',
			):
				cek(wajib in b, f"{kepala}: {wajib}")
			cek(
				not any(x.lower().startswith("proxy_set_header authorization") for x in b),
				f"{kepala}: Authorization lewat (tanpa proxy_set_header Authorization)",
			)
			lengkap = ["if ($ssl_client_verify != SUCCESS) {", "return 403;"]
			if n in TANPA_SERTIFIKAT_SAH:
				cek(
					not any(x in b for x in lengkap)
					and "limit_req zone=bpt_perangkat_aktivasi burst=5 nodelay;" in b
					and "limit_req zone=bpt_perangkat burst=40 nodelay;" in b,
					f"{kepala}: tanpa sertifikat, dua batas laju",
				)
			else:
				j = b.index(lengkap[0]) if lengkap[0] in b else -1
				cek(
					j >= 0 and b[j + 1 : j + 2] == [lengkap[1]] and "limit_req" not in " ".join(b),
					f"{kepala}: sertifikat wajib (403), batas laju dari server",
				)
				cek(
					("proxy_buffering off;" in b) == (n in TAMBAHAN_PERANGKAT),
					f"{kepala}: proxy_buffering off hanya di pintu unduh",
				)
				ukuran = UKURAN_BADAN_PERANGKAT.get(n, UKURAN_PERANGKAT)
				cek(
					[x for x in b if x.startswith("client_max_body_size")] == [f"client_max_body_size {ukuran};"],
					f"{kepala}: client_max_body_size {ukuran}",
				)
		(_, srv), *lain = _blok(t, "server")
		cek(not lain, f"{nama}: satu blok server")
		b = _baris(re.sub(r"(?s)location[^{]*\{.*", "", srv))
		cek(
			[x for x in b if x.startswith("ssl_protocols")] == ["ssl_protocols TLSv1.3;"],
			f"{nama}: TLSv1.3 saja",
		)
		for wajib in (
			f"listen {port} ssl;",
			"ssl_session_tickets off;",
			"ssl_session_cache off;",
			f"ssl_certificate {d}/perangkat-server.crt;",
			f"ssl_certificate_key {d}/perangkat-server.key;",
			f"ssl_client_certificate {d}/perangkat-rantai.crt;",
			"ssl_verify_client optional;",
			"ssl_verify_depth 2;",
			f"ssl_crl {d}/perangkat-crl.pem;",
			"client_max_body_size 1m;",
			"limit_req zone=bpt_perangkat burst=40 nodelay;",
			"limit_req_status 429;",
			f"include {d}/perangkat-gerbang.conf;",
			"underscores_in_headers off;",
			"set_real_ip_from 192.0.2.255/32;",
			"add_header Content-Security-Policy \"default-src 'none'\" always;",
			"access_log /var/log/nginx/bpt-perangkat.access.log bpt_perangkat;",
		):
			cek(wajib in b, f"{nama} server: {wajib}")
		cek("ssl_verify_client on;" not in b, f"{nama} server: bukan ssl_verify_client on")
		cek(
			not any(x.startswith(("allow ", "deny ")) for x in b),
			f"{nama} server: tanpa allow/deny (alamat situs berubah)",
		)
		cek(all(z in _baris(t) for z in zona), f"{nama}: dua zona limit_req")
		gm = [x for x in _baris(t) if x.lower().startswith("proxy_set_header x-bpt-gerbang-perangkat ")]
		cek(
			gm == ["proxy_set_header X-BPT-Gerbang-Perangkat $bpt_gerbang_perangkat;"] * (2 * len(METODE_PERANGKAT_SAH)),
			f"{nama}: X-BPT-Gerbang-Perangkat hanya dari $bpt_gerbang_perangkat, satu per location",
		)
		cek(
			not re.search(r"(?m)^\s*set\s+\$bpt_gerbang_perangkat", t),
			f"{nama}: $bpt_gerbang_perangkat tidak di-set di teks render",
		)
		cek("$request " not in t and '"$request"' not in t, f"{nama}: log tanpa query string")
		if alamat:
			cek(f"server {alamat};" in _baris(t), f"{nama}: hulu {alamat}")

	# echo
	cek(rg.count("listen 127.0.0.1:8099;") == 1, "replikasi --gema: satu blok gema")
	cek("server 127.0.0.1:8099;" in _baris(rg), "replikasi --gema: hulu ke gema")
	cek("proxy_pass http://127.0.0.1:8099;" in _baris(ug), "utama --gema: hulu ke gema")

	# refusals
	for apa, fn in (
		("hulu dengan jalur", lambda: utama("a.test", "http://127.0.0.1:8090/x", d, lokal=True)),
		("hulu ftp", lambda: utama("a.test", "ftp://127.0.0.1", d, lokal=True)),
		("situs dengan ;", lambda: utama("a.test; }", "http://127.0.0.1:8090", d, lokal=True)),
		("dir relatif", lambda: utama("a.test", "http://127.0.0.1:8090", "etc/bpt", lokal=True)),
		("dir dengan ..", lambda: utama("a.test", "http://127.0.0.1:8090", "/etc/../x", lokal=True)),
		("utama tanpa sertifikat", lambda: utama("a.test", "http://127.0.0.1:8090", d)),
		("utama --tls13 dengan --lokal", lambda: utama("a.test", "http://127.0.0.1:8090", d, lokal=True, tls13=True)),
		("port 0", lambda: replikasi("a.test", 0, "b.test", "http://127.0.0.1:1", d)),
		("port 80", lambda: replikasi("a.test", 80, "b.test", "http://127.0.0.1:1", d)),
		("port 443", lambda: replikasi("a.test", 443, "b.test", "http://127.0.0.1:1", d)),
		("host huruf besar", lambda: replikasi("A.test", 8443, "b.test", "http://127.0.0.1:1", d)),
		("perangkat port 80", lambda: perangkat("a.test", 80, "b.test", "http://127.0.0.1:1", d)),
		("perangkat port 0", lambda: perangkat("a.test", 0, "b.test", "http://127.0.0.1:1", d)),
		("perangkat port 70000", lambda: perangkat("a.test", 70000, "b.test", "http://127.0.0.1:1", d)),
		("perangkat host huruf besar", lambda: perangkat("A.test", 443, "b.test", "http://127.0.0.1:1", d)),
		("perangkat situs dengan ;", lambda: perangkat("a.test", 443, "a.test; }", "http://127.0.0.1:1", d)),
		("perangkat hulu dengan jalur", lambda: perangkat("a.test", 443, "b.test", "http://127.0.0.1:1/x", d)),
	):
		try:
			fn()
			cek(False, f"ditolak: {apa}")
		except Tolak:
			cek(True, f"ditolak: {apa}")

	if gagal:
		print(f"periksa: {len(gagal)} gagal")
		return 1
	print("periksa: lulus")
	return 0


def main(argv=None) -> int:
	p = argparse.ArgumentParser(
		description="Render konfigurasi nginx BPT (gerbang replikasi dan vhost utama)."
	)
	sub = p.add_subparsers(dest="perintah", required=True)
	pr = sub.add_parser("replikasi", help="blok gerbang replikasi")
	pr.add_argument("--host", required=True, help="server_name port replikasi")
	pr.add_argument("--port", required=True, type=int)
	pr.add_argument("--situs", required=True, help="Host ke hulu (situs cloud)")
	pr.add_argument("--hulu", required=True, help="http(s)://host:port bench cloud")
	pr.add_argument("--dir", required=True, help="folder berkas include, mis. /etc/nginx/bpt")
	pr.add_argument("--gema", action="store_true", help="UJI SAJA: blok gema internal sebagai hulu")
	pu = sub.add_parser("utama", help="vhost utama")
	pu.add_argument("--situs", required=True, help="server_name vhost utama")
	pu.add_argument("--hulu", required=True)
	pu.add_argument("--dir", required=True)
	pu.add_argument(
		"--sertifikat-le", default="", help="folder Let's Encrypt, mis. /etc/letsencrypt/live/<domain>"
	)
	pu.add_argument("--lokal", action="store_true", help="UJI LOKAL: HTTP polos di 8080, tanpa blok 80/443")
	pu.add_argument("--gema", action="store_true", help="UJI SAJA: blok gema internal sebagai hulu")
	pu.add_argument(
		"--tls13", action="store_true", help="TLSv1.3 saja (host perangkat di 443 yang sama), ganti opsi certbot"
	)
	pu.add_argument(
		"--klien-ca", default="", help="CA sertifikat klien wajib di 443 Desk (Cloudflare Authenticated Origin Pulls)"
	)
	pm = sub.add_parser("perangkat", help="blok host perangkat perangkat.<domain>")
	pm.add_argument("--host", required=True, help="server_name host perangkat")
	pm.add_argument("--port", required=True, type=int)
	pm.add_argument("--situs", required=True, help="Host ke hulu (situs cloud)")
	pm.add_argument("--hulu", required=True, help="http(s)://host:port bench cloud")
	pm.add_argument("--dir", required=True, help="folder berkas include, mis. /etc/nginx/bpt")
	sub.add_parser("periksa", help="uji mandiri")
	a = p.parse_args(argv)
	try:
		if a.perintah == "periksa":
			return periksa()
		if a.perintah == "perangkat":
			sys.stdout.write(perangkat(a.host, a.port, a.situs, a.hulu, a.dir))
		elif a.perintah == "replikasi":
			sys.stdout.write(replikasi(a.host, a.port, a.situs, a.hulu, a.dir, a.gema))
		else:
			sys.stdout.write(utama(a.situs, a.hulu, a.dir, a.sertifikat_le, a.lokal, a.gema, a.tls13, a.klien_ca))
	except Tolak as e:
		print(f"render: {e}", file=sys.stderr)
		return 2
	return 0


if __name__ == "__main__":
	sys.exit(main())
