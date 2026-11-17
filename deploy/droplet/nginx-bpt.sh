#!/usr/bin/env bash
# bpt's part of the droplet's nginx (P4): the replication gate and the hardened demo-bpt vhost, in ONE managed region
# at the end of /etc/nginx/sites-available/smagri.conf (deploy/droplet/nginx_bpt.py proves every other byte, sawit's,
# stays identical), plus the include files in /etc/nginx/bpt/. Replaces nginx-demo-bpt.sh for every later change.
# Runbook: deploy/droplet/README.md, "Gerbang replikasi (P4)". Abel runs it with sudo; nobody else runs root there.
#
# Usage (as root, from the code bundle unpacked by root into /opt/bpt-nginx, the repo's layout; as root it refuses a
# bundle that is not root's or is group/other writable):
#   sudo bash nginx-bpt.sh pasang <folder>      install the gate: <folder> holds replikasi-ca.crt, replikasi-crl.pem,
#                                               replikasi-server.crt, replikasi-server.key, gerbang (48 lowercase hex)
#                                               and izin (one address per line, each a single /32 or /128)
#   sudo bash nginx-bpt.sh ganti-ip <cidr>...   replace the replication allowlist (replikasi-izin.conf) only
#   sudo bash nginx-bpt.sh ganti-crl <file>     replace the CRL only (checked against the installed CA)
#   sudo bash nginx-bpt.sh cloudflare           rewrite cloudflare.conf from deploy/nginx/cloudflare-ips.txt only
#   sudo bash nginx-bpt.sh cabut-replikasi      region with the main vhost only: the replication port closes in nginx
#   sudo bash nginx-bpt.sh balik <cadangan>     go back to a backup folder an earlier run printed (/root/bpt-nginx.bak-*)
# Parameters (env, defaults): HOST=sinkron-bpt.smagri.id PORT=8443 SITUS=demo-bpt.smagri.id HULU=http://127.0.0.1:8090
# (sudo drops env: pass them as `sudo PORT=... bash nginx-bpt.sh ...`).
#
# Fail closed, in this order: the lock; each input copied ONCE (no symlink, no FIFO, <= 64 KB) into a root-only folder
# and only that copy validated and installed (no TOCTOU on the deploy-writable source); every input is validated before
# anything is touched; `nginx -t` must pass BEFORE any
# change (a config that is already broken is not ours to touch); then the run's backup folder
# /root/bpt-nginx.bak-<time>.<x> (0700) takes smagri.conf and the previous /etc/nginx/bpt (or a marker that there was
# none), the new files are swapped in, `nginx -t` runs again, and only then `systemctl reload nginx` (never restart).
# Any failure after the first change (a refused test, an error, Ctrl-C, the port not listening after the reload) puts
# back smagri.conf and /etc/nginx/bpt from that folder, tests again, reloads only if an earlier reload had happened,
# and exits 1 with "GAGAL: ... dikembalikan". Installed files: root, directory 0700, keys, the secret and the allowlist
# 0600, certificates, the CRL and cloudflare.conf 0644.
#
# DRY RUN (local test only, never on the droplet): without root the script refuses unless ALL of CONF (a scratch copy
# of smagri.conf), DIR_BPT (a scratch folder standing in for /etc/nginx/bpt), DIR_CADANGAN (scratch, for /root) and
# NGINX_CMD are set; OPENSSL may name another openssl. These overrides are refused as root. The rendered text still
# says /etc/nginx/bpt, so NGINX_CMD is deploy/droplet/uji/nginx_docker.sh: it runs `nginx -t` in a throwaway container
# (nginx:1.24.0-alpine, unique name, --rm) with CONF mounted at /etc/nginx/sites-available/smagri.conf, DIR_BPT at
# /etc/nginx/bpt, a minimal nginx.conf (events {} and http { include smagri.conf; }) and dummy Let's Encrypt files:
#   CONF=$S/smagri.conf DIR_BPT=$S/bpt DIR_CADANGAN=$S/cadangan OPENSSL=/opt/homebrew/bin/openssl \
#     NGINX_CMD="bash deploy/droplet/uji/nginx_docker.sh $S/smagri.conf $S/bpt" \
#     bash deploy/droplet/nginx-bpt.sh pasang $S/masuk
# A dry run skips the reload, the port checks and the Let's Encrypt check (those exist only on the droplet).
set -Eeuo pipefail
umask 077
export LC_ALL=C

SINI=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd -P)
RENDER=$SINI/../nginx/render.py
DAFTAR_CF=$SINI/../nginx/cloudflare-ips.txt
EDITOR_PY=$SINI/nginx_bpt.py

HOST=${HOST:-sinkron-bpt.smagri.id}
PORT=${PORT:-8443}
SITUS=${SITUS:-demo-bpt.smagri.id}
HULU=${HULU:-http://127.0.0.1:8090}
# what the rendered config names: always the droplet's path, also in a dry run (the container mounts DIR_BPT there)
DIR_RENDER=/etc/nginx/bpt
DIR_LE=/etc/letsencrypt/live

UJI=0
BERUBAH=0
DIMUAT=0
ALASAN=""
RUN=""
KUNCI=""
MASUK=""
SELESAI_OK=0

pesan() { printf '%s\n' "$*"; }
tolak() {
	printf 'Ditolak: %s\nTidak ada yang diubah.\n' "$*" >&2
	exit 1
}
# a failure after the first change: the EXIT trap restores and prints the GAGAL line
gagal() {
	ALASAN=$*
	exit 1
}

pakai() {
	sed -n '7,18p' "$0" | sed 's/^# \{0,1\}//' >&2
	exit 2
}

# Small checks in Python 3.9 stdlib (the droplet's python3); argv only, never the secret.
# shellcheck disable=SC2016 # Python source, not shell
PY_BANTU='
import ipaddress, re, sys
from datetime import datetime, timezone

def tolak(pesan):
    print(pesan, file=sys.stderr)
    sys.exit(1)

def tunggal(teks):
    """One address as /32 (IPv4) or /128 (IPv6), written with its prefix; nothing wider, no special address."""
    if not re.fullmatch(r"[0-9A-Fa-f:.]+/(32|128)", teks):
        tolak("alamat izin harus satu alamat dengan /32 (IPv4) atau /128 (IPv6): " + repr(teks))
    try:
        n = ipaddress.ip_network(teks, strict=True)
    except ValueError:
        tolak("alamat izin tidak sah: " + repr(teks))
    if n.prefixlen != n.max_prefixlen:
        tolak("alamat izin harus /32 (IPv4) atau /128 (IPv6): " + repr(teks))
    a = n.network_address
    if a.is_unspecified or a.is_multicast or a.is_loopback:
        tolak("alamat izin khusus tidak diterima: " + repr(teks))
    return n.compressed

def izin(daftar):
    hasil = []
    for satu in daftar:
        n = tunggal(satu)
        if n not in hasil:
            hasil.append(n)
    if not 1 <= len(hasil) <= 32:
        tolak("daftar izin harus berisi 1 sampai 32 alamat")
    for n in hasil:
        print("allow " + n + ";")

def cloudflare(berkas):
    v4 = v6 = 0
    keluar = []
    with open(berkas, encoding="ascii") as f:
        for nomor, baris in enumerate(f, 1):
            baris = baris.strip()
            if not baris or baris.startswith("#"):
                continue
            if not re.fullmatch(r"[0-9A-Fa-f:.]+/[0-9]{1,3}", baris):
                tolak("cloudflare-ips.txt baris %d tidak sah: %r" % (nomor, baris))
            try:
                n = ipaddress.ip_network(baris, strict=True)
            except ValueError:
                tolak("cloudflare-ips.txt baris %d tidak sah: %r" % (nomor, baris))
            if n.version == 4 and not 8 <= n.prefixlen <= 32 or n.version == 6 and not 16 <= n.prefixlen <= 128:
                tolak("cloudflare-ips.txt baris %d terlalu lebar: %r" % (nomor, baris))
            v4 += n.version == 4
            v6 += n.version == 6
            keluar.append("set_real_ip_from " + n.compressed + ";")
    if not v4 or not v6:
        tolak("cloudflare-ips.txt harus memuat rentang IPv4 dan IPv6")
    print("\n".join(keluar))

def crl_hari(baris):
    teks = " ".join(baris.split("=", 1)[-1].split())
    try:
        waktu = datetime.strptime(teks, "%b %d %H:%M:%S %Y GMT").replace(tzinfo=timezone.utc)
    except ValueError:
        tolak("nextUpdate CRL tidak terbaca: " + repr(baris))
    print(int((waktu - datetime.now(timezone.utc)).total_seconds() // 86400))

def editor(folder):
    sys.path.insert(0, folder)
    import nginx_bpt
    return nginx_bpt

def baca(berkas):
    with open(berkas, "rb") as f:
        return f.read().decode("utf-8")

perintah, argumen = sys.argv[1], sys.argv[2:]
if perintah == "izin-berkas":
    with open(argumen[0], encoding="ascii") as f:
        izin([b.strip() for b in f if b.strip()])
elif perintah == "izin":
    izin(argumen)
elif perintah == "cloudflare":
    cloudflare(argumen[0])
elif perintah == "crl-hari":
    crl_hari(argumen[0])
elif perintah == "domain":
    print(editor(argumen[0]).DOMAIN)
elif perintah == "sisa-sama":
    e = editor(argumen[0])
    try:
        sama = e.sisa(baca(argumen[1])) == e.sisa(baca(argumen[2]))
    except ValueError as galat:
        tolak("bentuk file tidak dikenali: %s" % galat)
    sys.exit(0 if sama else 1)
elif perintah == "salin":
    # one read of an input, never through a symlink, never blocking on a FIFO, at most 64 KB; the copy is what gets
    # validated and installed, so a file swapped in the source folder afterwards changes nothing
    import os, stat
    sumber, tujuan = argumen
    try:
        fd = os.open(sumber, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    except OSError as galat:
        tolak("berkas tidak ada, symlink, atau tidak bisa dibuka: %s (%s)" % (sumber, galat.strerror))
    try:
        if not stat.S_ISREG(os.fstat(fd).st_mode):
            tolak("bukan file biasa: " + sumber)
        data = b""
        while len(data) <= 65536:
            potong = os.read(fd, 65537 - len(data))
            if not potong:
                break
            data += potong
    finally:
        os.close(fd)
    if not data:
        tolak("berkas kosong: " + sumber)
    if len(data) > 65536:
        tolak("berkas terlalu besar: " + sumber)
    keluar = os.open(tujuan, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    with os.fdopen(keluar, "wb") as f:
        f.write(data)
elif perintah == "cek-wilayah":
    # nginx_bpt.ganti on the text only, nothing written: the shape is refused before any change
    e = editor(argumen[0])
    try:
        e.ganti(baca(argumen[1]), baca(argumen[2]))
    except ValueError as galat:
        tolak("smagri.conf atau wilayah ditolak oleh nginx_bpt.py: %s" % galat)
elif perintah == "port-di-luar":
    # a listen on PORT outside bpt part of the file (sawit already uses it): exit 1 and print the line
    e = editor(argumen[0])
    try:
        sisa = e.sisa(baca(argumen[1]))
    except ValueError as galat:
        tolak("bentuk file tidak dikenali: %s" % galat)
    pola = re.compile(r"^\s*listen\s+(\S*:)?" + re.escape(argumen[2]) + r"[\s;]")
    kena = [b.strip() for b in sisa.splitlines() if pola.match(b)]
    if kena:
        print(kena[0])
        sys.exit(1)
elif perintah == "port-di-wilayah":
    # exit 0 when the managed region already listens on PORT (then nginx itself holds the port)
    e = editor(argumen[0])
    teks = baca(argumen[1])
    rentang = e._rentang_terkelola(teks)
    wilayah = teks[rentang[0]:rentang[1]] if rentang else ""
    pola = re.compile(r"^\s*listen\s+" + re.escape(argumen[2]) + r"\s+ssl;")
    sys.exit(0 if any(pola.match(b) for b in wilayah.splitlines()) else 1)
else:
    tolak("perintah bantu tidak dikenal: " + perintah)
'
bantu() { python3 -I -c "$PY_BANTU" "$@"; }

# --- mode and parameters ---

siapkan_mode() {
	if [ "$(id -u)" = 0 ]; then
		local v
		for v in CONF DIR_BPT DIR_CADANGAN NGINX_CMD OPENSSL; do
			[ -z "${!v:-}" ] || tolak "variabel $v hanya untuk uji lokal tanpa root; jalankan tanpa variabel itu."
		done
		# root never runs code another user can change: the bundle and every folder above it must be root's and not
		# group or other writable (install it to /opt/bpt-nginx, README), else editing ~deploy's copy would mean root
		local bundel p salah
		bundel=$(cd "$SINI/../.." && pwd -P)
		salah=$(find "$bundel" \( ! -user root -o -perm -0020 -o -perm -0002 \) -print -quit)
		p=$bundel
		while [ -z "$salah" ] && [ "$p" != / ]; do
			p=$(dirname "$p")
			salah=$(find "$p" -maxdepth 0 \( ! -user root -o -perm -0020 -o -perm -0002 \) -print)
		done
		[ -z "$salah" ] || tolak "paket kode harus milik root dan tidak bisa ditulis grup atau orang lain ($salah). Pasang dulu ke /opt/bpt-nginx (README, Gerbang replikasi)."
		CONF=/etc/nginx/sites-available/smagri.conf
		DIR_BPT=$DIR_RENDER
		DIR_CADANGAN=/root
		NGINX=(nginx)
		OPENSSL=openssl
	else
		if [ -z "${CONF:-}" ] || [ -z "${DIR_BPT:-}" ] || [ -z "${DIR_CADANGAN:-}" ] || [ -z "${NGINX_CMD:-}" ]; then
			pesan "Jalankan pakai sudo: sudo bash $0 $*" >&2
			exit 1
		fi
		UJI=1
		read -r -a NGINX <<<"$NGINX_CMD"
		OPENSSL=${OPENSSL:-openssl}
		case $DIR_BPT in /*) ;; *) tolak "DIR_BPT harus jalur absolut." ;; esac
		[ "$DIR_BPT" != "$DIR_RENDER" ] || tolak "uji lokal tidak boleh memakai $DIR_RENDER."
		pesan "UJI LOKAL (bukan root): CONF=$CONF DIR_BPT=$DIR_BPT; reload dan cek port dilewati."
	fi
	[ -f "$CONF" ] && [ ! -L "$CONF" ] || tolak "$CONF harus file biasa (bukan symlink)."
	[ -d "$DIR_CADANGAN" ] || tolak "folder cadangan $DIR_CADANGAN tidak ada."
	[ -d "$(dirname "$DIR_BPT")" ] || tolak "folder induk $(dirname "$DIR_BPT") tidak ada."
	[ ! -L "$DIR_BPT" ] || tolak "$DIR_BPT tidak boleh symlink."
	command -v python3 >/dev/null || tolak "python3 tidak ada."
	command -v "$OPENSSL" >/dev/null || tolak "openssl tidak ada."
	local f
	for f in "$RENDER" "$DAFTAR_CF" "$EDITOR_PY" "$SINI/../nginx/bpt-replikasi.conf.in" \
		"$SINI/../nginx/bpt-utama.conf.in" "$SINI/../../bpt/replikasi/sumber.py" "$SINI/../../tools/gerbang_dev.py"; do
		[ -f "$f" ] || tolak "berkas paket tidak lengkap: $f (unggah ulang paket kode, lihat README)."
	done
}

periksa_parameter() {
	local nama='^[a-z0-9]([a-z0-9.-]{0,251}[a-z0-9])?$' domain
	[[ $HOST =~ $nama ]] || tolak "HOST tidak sah: $HOST"
	[[ $SITUS =~ $nama ]] || tolak "SITUS tidak sah: $SITUS"
	[[ $PORT =~ ^[1-9][0-9]{0,4}$ ]] && [ "$PORT" -le 65535 ] || tolak "PORT tidak sah: $PORT"
	[ "$PORT" != 80 ] && [ "$PORT" != 443 ] || tolak "PORT $PORT dipakai vhost lain (sawit); pakai port khusus, mis. 8443."
	# the bench stack listens on loopback only; an IP literal also keeps DNS out of every reload
	[[ $HULU =~ ^http://127\.0\.0\.1:[1-9][0-9]{0,4}$ ]] || tolak "HULU harus http://127.0.0.1:<port>: $HULU"
	domain=$(bantu domain "$SINI")
	# the region replaces nginx_bpt.py's DOMAIN blocks: any other SITUS would drop the demo vhost
	[ "$SITUS" = "$domain" ] || tolak "SITUS harus $domain (nama yang dikelola nginx_bpt.py)."
}

kunci() {
	local k=$DIR_CADANGAN/bpt-nginx.kunci
	mkdir "$k" 2>/dev/null ||
		tolak "ada proses nginx-bpt.sh lain (atau sisa proses yang terputus): $k. Jika yakin tidak ada, hapus dengan rmdir."
	# set only once it is ours: the EXIT trap removes it
	KUNCI=$k
}

# --- nginx ---

uji_nginx() {
	local keluaran
	if keluaran=$("${NGINX[@]}" -t 2>&1); then
		return 0
	fi
	printf '%s\n' "$keluaran" | grep -E 'nginx:|emerg|error' | sed 's/^/  /' >&2 || true
	return 1
}

muat_ulang() {
	if [ "$UJI" = 1 ]; then
		pesan "UJI: systemctl reload nginx dilewati."
		return 0
	fi
	# set before the attempt: a reload that half-failed still makes the restore reload the tested old config back
	# (harmless when nothing changed). Often called in a `||` list, where errexit is off: returns explicitly.
	DIMUAT=1
	systemctl reload nginx || return 1
}

port_mendengar() {
	[ -n "$(ss -Hltn "( sport = :$PORT )" 2>/dev/null)" ]
}

# refuse a port someone else uses: in sawit's part of the file, or (root) any listener not from our own region
periksa_port() {
	local baris
	if ! baris=$(bantu port-di-luar "$SINI" "$CONF" "$PORT"); then
		[ -n "$baris" ] || tolak "smagri.conf tidak bisa dibaca dengan aman."
		tolak "port $PORT sudah dipakai di luar bagian bpt smagri.conf: $baris"
	fi
	[ "$UJI" = 0 ] || return 0
	if port_mendengar && ! bantu port-di-wilayah "$SINI" "$CONF" "$PORT"; then
		tolak "port $PORT sudah dipakai proses lain (ss -ltn)."
	fi
}

# --- inputs ---

berkas_masuk() {
	local f=$1
	[ -f "$f" ] && [ ! -L "$f" ] || tolak "berkas tidak ada atau bukan file biasa: $f"
	[ -s "$f" ] || tolak "berkas kosong: $f"
	[ "$(wc -c <"$f")" -le 65536 ] || tolak "berkas terlalu besar: $f"
}

sertifikat_sah() {
	"$OPENSSL" x509 -in "$1" -noout 2>/dev/null || tolak "bukan sertifikat PEM: $1"
	"$OPENSSL" x509 -in "$1" -noout -checkend 0 >/dev/null || tolak "sertifikat sudah kedaluwarsa: $1"
}

periksa_crl() {
	local crl=$1 ca=$2 baris hari
	"$OPENSSL" crl -in "$crl" -noout -CAfile "$ca" >/dev/null 2>&1 || tolak "CRL tidak sah atau bukan dari CA ini: $crl"
	baris=$("$OPENSSL" crl -in "$crl" -noout -nextupdate) || tolak "CRL tanpa nextUpdate: $crl"
	hari=$(bantu crl-hari "$baris") || tolak "nextUpdate CRL tidak terbaca: $crl"
	[ "$hari" -ge 1 ] || tolak "CRL sudah atau hampir kedaluwarsa ($baris); terbitkan ulang: tools/ca_replikasi.sh crl."
	if [ "$hari" -lt 30 ]; then
		pesan "PERINGATAN: CRL berlaku $hari hari lagi; perbarui sebelum habis (README, Renew the CRL)."
	fi
	CRL_HARI=$hari
}

# Copies each input ONCE into a fresh root-only folder (MASUK, under DIR_CADANGAN, after the lock): every later check
# and the install read only these copies, so swapping a file in the deploy-writable source folder between the check
# and the install (TOCTOU) cannot put an unvalidated file into /etc/nginx/bpt. Removed by the EXIT trap.
salin_masuk() { # <folder> <name>...
	local d=$1 f
	shift
	[ -d "$d" ] && [ ! -L "$d" ] || tolak "folder tidak ada: $d"
	MASUK=$(mktemp -d "$DIR_CADANGAN/bpt-nginx.masuk.XXXX")
	chmod 700 "$MASUK"
	for f in "$@"; do
		bantu salin "$d/$f" "$MASUK/$f" || tolak "berkas masukan ditolak: $d/$f"
		berkas_masuk "$MASUK/$f"
	done
}

# validates the copied folder and leaves the derived include lines in IZIN_BARIS, GERBANG_BARIS
periksa_folder() {
	local d=$1 f ca crt key rahasia
	for f in replikasi-ca.crt replikasi-crl.pem replikasi-server.crt replikasi-server.key gerbang izin; do
		berkas_masuk "$d/$f"
	done
	ca=$d/replikasi-ca.crt crt=$d/replikasi-server.crt key=$d/replikasi-server.key
	sertifikat_sah "$ca"
	"$OPENSSL" x509 -in "$ca" -noout -ext basicConstraints 2>/dev/null | grep -q 'CA:TRUE' ||
		tolak "replikasi-ca.crt bukan sertifikat CA."
	sertifikat_sah "$crt"
	"$OPENSSL" verify -CAfile "$ca" -purpose sslserver "$crt" >/dev/null 2>&1 ||
		tolak "replikasi-server.crt tidak ditandatangani replikasi-ca.crt (atau bukan sertifikat server)."
	"$OPENSSL" x509 -in "$crt" -noout -checkhost "$HOST" 2>/dev/null | grep -qF 'does match certificate' ||
		tolak "replikasi-server.crt bukan untuk $HOST."
	if ! "$OPENSSL" x509 -in "$crt" -noout -checkend 2592000 >/dev/null; then
		pesan "PERINGATAN: replikasi-server.crt berakhir dalam 30 hari; terbitkan yang baru."
	fi
	"$OPENSSL" pkey -in "$key" -noout -passin pass: 2>/dev/null ||
		tolak "replikasi-server.key bukan kunci privat tanpa sandi."
	[ "$("$OPENSSL" pkey -in "$key" -pubout -passin pass: 2>/dev/null)" = "$("$OPENSSL" x509 -in "$crt" -noout -pubkey)" ] ||
		tolak "replikasi-server.key bukan pasangan replikasi-server.crt."
	periksa_crl "$d/replikasi-crl.pem" "$ca"
	rahasia=$(cat "$d/gerbang")
	[[ $rahasia =~ ^[0-9a-f]{48}$ ]] || tolak "isi gerbang harus tepat 48 karakter hex huruf kecil (openssl rand -hex 24)."
	# shellcheck disable=SC2016 # $bpt_gerbang is an nginx variable, written literally
	GERBANG_BARIS=$(printf 'set $bpt_gerbang "%s";' "$rahasia")
	IZIN_BARIS=$(bantu izin-berkas "$d/izin") || tolak "berkas izin ditolak (lihat pesan di atas)."
}

cf_baris() {
	CF_BARIS=$(bantu cloudflare "$DAFTAR_CF") || tolak "cloudflare-ips.txt ditolak (lihat pesan di atas)."
}

le_ada() {
	[ "$UJI" = 0 ] || return 0
	local f
	for f in fullchain.pem privkey.pem; do
		[ -s "$DIR_LE/$SITUS/$f" ] || tolak "sertifikat Let's Encrypt $DIR_LE/$SITUS/$f tidak ada."
	done
}

# --- run folder, staging, swap, restore ---

buka_run() {
	local cap
	cap=$(date +%Y%m%d-%H%M%S)
	RUN=$(mktemp -d "$DIR_CADANGAN/bpt-nginx.bak-$cap.XXXX")
	chmod 700 "$RUN"
	cp -p "$CONF" "$RUN/smagri.conf"
	mkdir "$RUN/baru"
	chmod 700 "$RUN/baru"
}

# staging starts as a copy of the live folder (ganti-*), or empty (pasang)
salin_hidup() {
	if [ -d "$DIR_BPT" ]; then
		cp -pR "$DIR_BPT/." "$RUN/baru/"
	fi
}

tulis_baru() { # <name> <mode> <content>
	local f=$RUN/baru/$1
	printf '%s\n' "$3" >"$f.tmp"
	chmod "$2" "$f.tmp"
	mv -f "$f.tmp" "$f"
}

salin_baru() { # <source> <name> <mode>
	cp "$1" "$RUN/baru/$2.tmp"
	chmod "$3" "$RUN/baru/$2.tmp"
	mv -f "$RUN/baru/$2.tmp" "$RUN/baru/$2"
}

milik_root() {
	[ "$UJI" = 0 ] || return 0
	chown -R root:root "$RUN/baru"
}

# the first change: the live folder moves into the run folder (the backup), the staged one takes its place
tukar_dir() {
	milik_root
	chmod 700 "$RUN/baru"
	BERUBAH=1
	if [ -d "$DIR_BPT" ]; then
		mv "$DIR_BPT" "$RUN/bpt"
	else
		: >"$RUN/bpt.tidak-ada"
	fi
	mv "$RUN/baru" "$DIR_BPT"
}

tulis_wilayah() { # <region file>
	local cadangan
	BERUBAH=1
	cadangan=$(python3 -I "$EDITOR_PY" tulis --conf "$CONF" --wilayah "$1" --cadangan-dir "$RUN") ||
		gagal "nginx_bpt.py menolak menulis smagri.conf"
	pesan "Cadangan smagri.conf dari nginx_bpt.py: $cadangan"
	bantu sisa-sama "$SINI" "$RUN/smagri.conf" "$CONF" || gagal "bagian di luar bpt berubah"
}

# Both run with errexit off (inside the trap): every step returns explicitly.
pulihkan_conf() {
	cmp -s "$RUN/smagri.conf" "$CONF" && return 0
	cp -p "$RUN/smagri.conf" "$CONF.bpt-pulih.tmp" || return 1
	mv -f "$CONF.bpt-pulih.tmp" "$CONF" || return 1
}

pulihkan_dir() {
	# neither marker: the swap never started, the live folder is untouched
	[ -d "$RUN/bpt" ] || [ -e "$RUN/bpt.tidak-ada" ] || return 0
	if [ -e "$DIR_BPT" ]; then
		mv "$DIR_BPT" "$RUN/bpt.gagal" || return 1
	fi
	if [ -d "$RUN/bpt" ]; then
		cp -pR "$RUN/bpt" "$DIR_BPT" || return 1
	fi
}

pulihkan() {
	local ok=1
	pulihkan_conf || ok=0
	pulihkan_dir || ok=0
	if [ "$ok" = 0 ]; then
		pesan "GAGAL: ${ALASAN:-galat tak terduga}. PENGEMBALIAN TIDAK LENGKAP: salin manual dari $RUN (smagri.conf, bpt/) lalu nginx -t." >&2
		return
	fi
	if ! uji_nginx; then
		pesan "GAGAL: ${ALASAN:-galat tak terduga}. smagri.conf dan $DIR_BPT dikembalikan dari $RUN, tetapi nginx -t tetap menolak: periksa manual, jangan reload." >&2
		return
	fi
	local muat="nginx tidak di-reload"
	if [ "$DIMUAT" = 1 ]; then
		if muat_ulang; then
			muat="nginx di-reload ke konfigurasi lama"
		else
			muat="RELOAD KE KONFIGURASI LAMA GAGAL: jalankan sudo systemctl reload nginx, lalu periksa journalctl -u nginx"
		fi
	fi
	pesan "GAGAL: ${ALASAN:-galat tak terduga}. smagri.conf dan $DIR_BPT dikembalikan dari $RUN; nginx -t lulus, $muat." >&2
}

akhir() {
	local kode=$?
	set +e
	# a second Ctrl-C or TERM must not cut the restore short: ignored until the script exits (children inherit it)
	trap '' INT TERM HUP
	trap - EXIT ERR
	if [ "$kode" != 0 ] && [ "$BERUBAH" = 1 ] && [ "$SELESAI_OK" = 0 ]; then
		pulihkan
		kode=1
	fi
	if [ -n "$RUN" ] && [ -d "$RUN/baru" ]; then mv "$RUN/baru" "$RUN/baru.tidak-dipakai"; fi
	# the input copies: what got installed now lives in /etc/nginx/bpt (and the run folder keeps the old set)
	if [ -n "$MASUK" ] && [ -d "$MASUK" ]; then
		rm -f "$MASUK"/*
		rmdir "$MASUK"
	fi
	if [ -n "$KUNCI" ]; then rmdir "$KUNCI" 2>/dev/null; fi
	exit "$kode"
}

# test, reload, (pasang) check the port, then report
terapkan() { # <what> [cek-port]
	uji_nginx || gagal "nginx -t menolak konfigurasi baru"
	muat_ulang || gagal "systemctl reload nginx gagal"
	if [ "${2:-}" = cek-port ] && [ "$UJI" = 0 ]; then
		local i
		for i in 1 2 3 4 5; do
			port_mendengar && break
			[ "$i" = 5 ] && gagal "nginx tidak mendengar di port $PORT setelah reload (lihat journalctl -u nginx)"
			sleep 1
		done
	fi
	SELESAI_OK=1
	pesan "OK: $1. nginx -t lulus$([ "$UJI" = 1 ] && printf ' (uji lokal, tanpa reload)' || printf ', nginx di-reload')."
	pesan "Cadangan: $RUN (untuk kembali: sudo bash $0 balik $RUN)"
}

prapemeriksaan() {
	uji_nginx || tolak "nginx -t sudah gagal sebelum perubahan apa pun; perbaiki dulu (bukan bagian bpt)."
}

render_wilayah() { # <output> <with replication 0|1>
	{
		if [ "$2" = 1 ]; then
			python3 -I "$RENDER" replikasi --host "$HOST" --port "$PORT" --situs "$SITUS" --hulu "$HULU" --dir "$DIR_RENDER"
		fi
		python3 -I "$RENDER" utama --situs "$SITUS" --hulu "$HULU" --dir "$DIR_RENDER" --sertifikat-le "$DIR_LE/$SITUS"
	} >"$1" || tolak "render.py menolak (lihat pesan di atas)."
	bantu cek-wilayah "$SINI" "$CONF" "$1" || tolak "bentuk smagri.conf tidak dikenali (lihat pesan di atas)."
}

# --- subcommands ---

pasang() {
	[ $# = 1 ] || pakai
	kunci
	salin_masuk "$1" replikasi-ca.crt replikasi-crl.pem replikasi-server.crt replikasi-server.key gerbang izin
	local d=$MASUK
	periksa_folder "$d"
	cf_baris
	le_ada
	periksa_port
	prapemeriksaan
	buka_run
	render_wilayah "$RUN/wilayah.conf" 1
	salin_baru "$d/replikasi-ca.crt" replikasi-ca.crt 644
	salin_baru "$d/replikasi-crl.pem" replikasi-crl.pem 644
	salin_baru "$d/replikasi-server.crt" replikasi-server.crt 644
	salin_baru "$d/replikasi-server.key" replikasi-server.key 600
	tulis_baru replikasi-gerbang.conf 600 "$GERBANG_BARIS"
	# shellcheck disable=SC2016 # a literal regex for the nginx variable
	grep -Exq 'set \$bpt_gerbang "[0-9a-f]{48}";' "$RUN/baru/replikasi-gerbang.conf" &&
		[ "$(wc -l <"$RUN/baru/replikasi-gerbang.conf")" -eq 1 ] || tolak "replikasi-gerbang.conf tidak berbentuk benar."
	tulis_baru replikasi-izin.conf 600 "$IZIN_BARIS"
	tulis_baru cloudflare.conf 644 "$CF_BARIS"
	tukar_dir
	tulis_wilayah "$RUN/wilayah.conf"
	terapkan "gerbang replikasi $HOST:$PORT dan vhost $SITUS terpasang (CRL berlaku $CRL_HARI hari)" cek-port
}

butuh_terpasang() {
	[ -f "$DIR_BPT/$1" ] || tolak "$DIR_BPT/$1 tidak ada: jalankan pasang dulu."
}

ganti_ip() {
	[ $# -ge 1 ] || pakai
	butuh_terpasang replikasi-izin.conf
	IZIN_BARIS=$(bantu izin "$@") || tolak "alamat izin ditolak (lihat pesan di atas)."
	kunci
	prapemeriksaan
	buka_run
	salin_hidup
	tulis_baru replikasi-izin.conf 600 "$IZIN_BARIS"
	tukar_dir
	# the count only: the addresses stay out of the terminal output that may be pasted elsewhere
	terapkan "daftar izin replikasi diganti ($# alamat)"
}

ganti_crl() {
	[ $# = 1 ] || pakai
	butuh_terpasang replikasi-ca.crt
	kunci
	# the file name is free (e.g. ~/bpt/crl.pem); copied once like pasang's inputs, then only the copy is used
	salin_masuk "$(dirname "$1")" "$(basename "$1")"
	local crl
	crl=$MASUK/$(basename "$1")
	periksa_crl "$crl" "$DIR_BPT/replikasi-ca.crt"
	prapemeriksaan
	buka_run
	salin_hidup
	salin_baru "$crl" replikasi-crl.pem 644
	tukar_dir
	terapkan "CRL diganti (berlaku $CRL_HARI hari)"
}

cloudflare() {
	[ $# = 0 ] || pakai
	butuh_terpasang cloudflare.conf
	cf_baris
	kunci
	prapemeriksaan
	buka_run
	salin_hidup
	tulis_baru cloudflare.conf 644 "$CF_BARIS"
	tukar_dir
	terapkan "cloudflare.conf ditulis ulang dari cloudflare-ips.txt"
}

cabut_replikasi() {
	[ $# = 0 ] || pakai
	cf_baris
	le_ada
	kunci
	prapemeriksaan
	buka_run
	render_wilayah "$RUN/wilayah.conf" 0
	# only what the main vhost includes stays; the keys, the secret and the allowlist go to the backup folder
	tulis_baru cloudflare.conf 644 "$CF_BARIS"
	tukar_dir
	tulis_wilayah "$RUN/wilayah.conf"
	terapkan "gerbang replikasi dicabut (port $PORT ditutup di nginx); vhost $SITUS tetap"
}

balik() {
	[ $# = 1 ] || pakai
	local lama
	[ -d "$1" ] && [ ! -L "$1" ] || tolak "folder cadangan tidak ada: $1"
	lama=$(cd "$1" && pwd -P)
	case $lama in
	"$(cd "$DIR_CADANGAN" && pwd -P)"/bpt-nginx.bak-*) ;;
	*) tolak "bukan folder cadangan nginx-bpt.sh ($DIR_CADANGAN/bpt-nginx.bak-*): $1" ;;
	esac
	[ -f "$lama/smagri.conf" ] || tolak "$lama/smagri.conf tidak ada."
	[ -d "$lama/bpt" ] || [ -e "$lama/bpt.tidak-ada" ] || tolak "$lama tidak memuat bpt/ atau bpt.tidak-ada."
	# whole-file restore only when sawit's part is unchanged since that backup, else their later edits would be undone
	bantu sisa-sama "$SINI" "$lama/smagri.conf" "$CONF" ||
		tolak "bagian di luar bpt smagri.conf berubah sejak cadangan itu; tidak dikembalikan (pakai pasang atau cabut-replikasi)."
	kunci
	prapemeriksaan
	buka_run
	if [ -d "$lama/bpt" ]; then
		cp -pR "$lama/bpt/." "$RUN/baru/"
		tukar_dir
	else
		BERUBAH=1
		if [ -d "$DIR_BPT" ]; then mv "$DIR_BPT" "$RUN/bpt"; else : >"$RUN/bpt.tidak-ada"; fi
	fi
	BERUBAH=1
	cp -p "$lama/smagri.conf" "$CONF.bpt-balik.tmp"
	mv -f "$CONF.bpt-balik.tmp" "$CONF"
	bantu sisa-sama "$SINI" "$RUN/smagri.conf" "$CONF" || gagal "bagian di luar bpt berubah"
	terapkan "dikembalikan ke cadangan $lama"
}

[ $# -ge 1 ] || pakai
perintah=$1
shift
case $perintah in
pasang | ganti-ip | ganti-crl | cloudflare | cabut-replikasi | balik) ;;
*) pakai ;;
esac
siapkan_mode "$perintah" "$@"
periksa_parameter
trap akhir EXIT
# the handler ignores further signals at once, so a second Ctrl-C cannot interrupt the restore in the EXIT trap
trap 'trap "" INT TERM HUP; exit 130' INT TERM HUP
# an unexpected failing command names itself in the GAGAL line (an explicit gagal sets ALASAN first)
trap '[ -n "$ALASAN" ] || ALASAN="perintah gagal di baris $LINENO: $BASH_COMMAND"' ERR
case $perintah in
pasang) pasang "$@" ;;
ganti-ip) ganti_ip "$@" ;;
ganti-crl) ganti_crl "$@" ;;
cloudflare) cloudflare "$@" ;;
cabut-replikasi) cabut_replikasi "$@" ;;
balik) balik "$@" ;;
esac
