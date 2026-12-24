#!/bin/bash
# Checks of role app on a host: the stack, the main vhost and the Pintu Device host from outside (curl --resolve, so
# no DNS is needed; both on port 443, chosen by SNI), the installed nginx file against a fresh local render, file modes
# over SSH, and last the rate limits (they leave the caller's address throttled for a while: wait a minute to rerun).
# Usage: deploy/ansible/uji/periksa-app.sh <ip> <ssh key> <sudo password file> <situs> <perangkat host> <device ca folder> [desk client folder]
#   <device ca folder>  a tools/ca_perangkat.sh folder with `turunan` and `uji` made (klien-uji, liar/klien-liar)
#   [desk client folder]  klien.crt and klien.key (uji/vm.sh's klien-desk): Desk requires that client certificate, as it
#                         requires Cloudflare's on a real server (Authenticated Origin Pulls); omit it when app_klien_ca is empty
# Certificates are not verified (-k): the test VM's are self-signed. One line per check; exit 1 on any failure.
# shellcheck disable=SC2319,SC2181 # `cek <what> $?` reads the [ ] test just before it, by design
set -uo pipefail
export LC_ALL=C
[ $# -ge 6 ] || { sed -n '3,4p' "$0" | sed 's/^# //'; exit 2; }
IP=$1 KUNCI=$2 SANDI=$3 SITUS=$4 PER=$5 CA=$6 DESK=${7:-}
DK=()
[ -z "$DESK" ] || DK=(--cert "$DESK/klien.crt" --key "$DESK/klien.key")
REPO=$(cd "$(dirname "$0")/../../.." && pwd -P)
VERSI=$(sed -n 's/^__version__ = "\(.*\)"/\1/p' "$REPO/bpt/__init__.py")
OPS=(-o BatchMode=yes -o ConnectTimeout=10 -o StrictHostKeyChecking=accept-new -o UserKnownHostsFile="$(dirname "$KUNCI")/known_hosts")
GAGAL=0
ok() { printf 'ok     %s\n' "$1"; }
gagal() { printf 'GAGAL  %s\n' "$1"; GAGAL=$((GAGAL + 1)); }
cek() { if [ "$2" = 0 ]; then ok "$1"; else gagal "$1"; fi; }
jalan() { ssh "${OPS[@]}" -i "$KUNCI" "deploy@$IP" "$@"; }
sudo_() { jalan "sudo -S -p '' $*" <"$SANDI"; }
# the server speaks TLS 1.3 only (render.py utama --tls13): macOS's /usr/bin/curl (SecureTransport) can't, so a curl
# built on OpenSSL (`brew install curl`, keg-only); CURL overrides it
CURL=${CURL:-$(command -v /opt/homebrew/opt/curl/bin/curl || command -v curl)}
"$CURL" --version | head -1 | grep -q OpenSSL || { echo "periksa-app: butuh curl dengan OpenSSL (brew install curl, atau CURL=...)" >&2; exit 2; }
TMP=$(mktemp -d)
trap 'rm -rf "$TMP"' EXIT

# minta <host> <curl args...>: sets KODE and JENIS (content type); the body in $TMP/badan
minta() {
	local host=$1
	shift
	read -r KODE JENIS < <("$CURL" -sk -o "$TMP/badan" -w '%{http_code} %{content_type}\n' --max-time 30 \
		--resolve "$host:443:$IP" "$@" || echo "000 -")
}
harap() { # harap <check> <status> [json|html]
	local hasil=0
	[ "$KODE" = "$2" ] || hasil=1
	case ${3:-} in
	json) [[ $JENIS == application/json* ]] || hasil=1 ;;
	html) [[ $JENIS == text/html* ]] || hasil=1 ;;
	esac
	cek "$1: harap $2${3:+ $3}, dapat $KODE $JENIS" $hasil
}

# stack
# deploy is not in the docker group (role dasar): docker through sudo
ps=$(sudo_ "docker compose --project-directory /opt/bpt ps -a --format '{{.Service}} {{.State}} {{.ExitCode}}'")
harus=$(sudo_ "docker compose --project-directory /opt/bpt config --services" | grep -vx configurator | sort | paste -sd, -)
jalan_=$(awk '$2 == "running" {print $1}' <<<"$ps" | sort | paste -sd, -)
[ -n "$harus" ] && [ "$harus" = "$jalan_" ]
cek "semua layanan jalan ($jalan_)" $?
grep -q '^configurator exited 0$' <<<"$ps"
cek "configurator selesai (exit 0), tidak dihapus" $?

# main vhost (with Desk's client certificate when given: Cloudflare's, on a real server)
minta "$SITUS" "${DK[@]}" "https://$SITUS/login"
harap "utama /login" 200
grep -q "v$VERSI" "$TMP/badan"
cek "utama /login menampilkan v$VERSI" $?
if [ -n "$DESK" ]; then
	minta "$SITUS" "https://$SITUS/login"
	harap "utama: tanpa sertifikat klien (melewati Cloudflare) ditolak" 400 html
	minta "$SITUS" --cert "$CA/turunan/klien-uji.crt" --key "$CA/turunan/klien-uji.key" "https://$SITUS/login"
	harap "utama: sertifikat perangkat (CA lain) ditolak" 400 html
fi
minta "$SITUS" "${DK[@]}" -X POST "https://$SITUS/api/method/bpt.perangkat.lapor"
harap "utama: metode perangkat ditutup" 404
# the Bengkel page's own perangkat methods must reach the app (it refuses a Guest): a blanket block broke Tambah PC
minta "$SITUS" "${DK[@]}" -X POST "https://$SITUS/api/method/bpt.perangkat.tambah"
harap "utama: perangkat.tambah (halaman Bengkel) sampai ke app" 403 json
minta "$SITUS" "${DK[@]}" -H 'Authorization: Basic eDp4' "https://$SITUS/api/method/frappe.auth.get_logged_user"
harap "utama: header Authorization ditolak" 403
minta "$SITUS" "http://$SITUS/login" --resolve "$SITUS:80:$IP"
harap "utama: http dialihkan ke https" 301

# Pintu Device host
U=https://$PER/api/method
T=$CA/turunan
minta "$PER" "https://$PER/"
harap "perangkat: jalur lain" 404 html
minta "$PER" "$U/bpt.perangkat.aktivasi"
harap "perangkat: GET aktivasi" 403 html
minta "$PER" -X POST "$U/bpt.perangkat.lapor"
harap "perangkat: lapor tanpa sertifikat ditolak nginx" 403 html
minta "$PER" -X POST --cert "$T/liar/klien-liar.crt" --key "$T/liar/klien-liar.key" "$U/bpt.perangkat.lapor"
harap "perangkat: sertifikat CA lain ditolak nginx" 400 html
minta "$PER" -X POST --cert "$T/klien-dicabut.crt" --key "$T/klien-dicabut.key" "$U/bpt.perangkat.lapor"
harap "perangkat: sertifikat dicabut ditolak nginx" 400 html
minta "$PER" -X POST --cert "$T/klien-uji.crt" --key "$T/klien-uji.key" "$U/bpt.perangkat.lapor"
[[ $JENIS == application/json* ]]
cek "perangkat: lapor bersertifikat sampai ke aplikasi (dapat $KODE $JENIS)" $?
V1=https://$PER/api/v1 # the public names (deploy/nginx/render.py JALUR_V1)
minta "$PER" -X POST "$V1/devices/heartbeats"
harap "perangkat: v1 lapor tanpa sertifikat ditolak nginx" 403 html
minta "$PER" -X POST --cert "$T/klien-uji.crt" --key "$T/klien-uji.key" "$V1/devices/heartbeats"
[[ $JENIS == application/json* ]]
cek "perangkat: v1 lapor bersertifikat sampai ke aplikasi (dapat $KODE $JENIS)" $?
minta "$PER" -X POST -H 'Content-Type: application/json' -d '{}' "$U/bpt.perangkat.aktivasi"
[[ $JENIS == application/json* ]]
cek "perangkat: aktivasi tanpa sertifikat sampai ke aplikasi (dapat $KODE $JENIS)" $?

# The Pintu Device host shares port 443 with Desk here; tools/uji_gerbang_perangkat.sh ran it on a port of its own
# (2026-12-01). nginx picks the server block by SNI, so each name must get its own certificate and TLS rules.
# sertifikat <host>: the subject CN the server presents for that SNI name
sertifikat() {
	echo | openssl s_client -connect "$IP:443" -servername "$1" 2>/dev/null | openssl x509 -noout -subject 2>/dev/null |
		sed -n 's/.*CN *= *//p'
}
[ "$(sertifikat "$PER")" = "$PER" ]
cek "port 443 berdua: $PER dapat sertifikatnya sendiri ($(sertifikat "$PER"))" $?
[ "$(sertifikat "$SITUS")" = "$SITUS" ]
cek "port 443 berdua: $SITUS dapat sertifikatnya sendiri ($(sertifikat "$SITUS"))" $?
SAH=(--cert "$T/klien-uji.crt" --key "$T/klien-uji.key")
# tls <host> <curl TLS options>: curl's exit code of a handshake to that name (35: refused). Not openssl s_client: it
# prints "Protocol: TLSv1.2" even when the handshake failed
tls() {
	local host=$1 k=0
	shift
	"$CURL" -sk -o /dev/null --max-time 15 --resolve "$host:443:$IP" "$@" "https://$host/" || k=$?
	echo "$k"
}
for host in "$PER" "$SITUS"; do
	k=$(tls "$host" --tls-max 1.2)
	[ "$k" = 35 ]
	cek "port 443 berdua: TLS 1.2 ke $host ditolak saat jabat tangan (curl $k, harap 35)" $?
	k=$(tls "$host" --tlsv1.3)
	[ "$k" = 0 ]
	cek "port 443 berdua: TLS 1.3 ke $host lewat (curl $k)" $?
done

# The rest of uji_gerbang_perangkat.sh's nginx checks, on the real stack (its header checks need nginx's echo
# upstream; here they are covered by bpt.conf equalling the local render, which that script tested with the echo)
minta "$PER" -X POST --cert "$T/klien-kedaluwarsa.crt" --key "$T/klien-kedaluwarsa.key" "$U/bpt.perangkat.aktivasi"
harap "perangkat: sertifikat kedaluwarsa ditolak nginx" 400 html
M=/api/method/
for jalur in /api/method/ping /login "${M}bpt.perangkat.laporx" "${M}bpt.perangkat.lapor/" \
	"${M}bpt.perangkat.%6capor%2f..%2fping" /api/v2/method/bpt.perangkat.lapor "${M}bpt.replikasi.sumber.tarik" \
	"${M}bpt.perangkat.aktivasi/../../ping" "${M}bpt.mesin.kirim"; do
	minta "$PER" -X POST "${SAH[@]}" --path-as-is "https://$PER$jalur"
	harap "perangkat: jalur $jalur" 404
done
for kueri in "cmd=ping" "versi=1&sid=x" "%63md=x"; do
	minta "$PER" -X POST "${SAH[@]}" "$U/bpt.perangkat.lapor?$kueri"
	harap "perangkat: kueri lapor?$kueri" 404
done
minta "$PER" -X POST "$U/bpt.perangkat.aktivasi?C%6DD=ping"
harap "perangkat: kueri aktivasi?C%6DD=ping" 404
for metode in GET PUT; do
	minta "$PER" -X "$metode" "${SAH[@]}" "$U/bpt.perangkat.lapor"
	harap "perangkat: metode $metode lapor" 403
done
head -c 2097152 /dev/zero >"$TMP/besar"
minta "$PER" -X POST "${SAH[@]}" -H 'Content-Type: application/octet-stream' --data-binary "@$TMP/besar" "$U/bpt.perangkat.lapor"
harap "perangkat: badan 2 MB" 413

# nginx file = a fresh local render (blank lines and the header line aside)
sudo_ nginx -t >/dev/null 2>&1
cek "nginx -t" $?
{
	python3 "$REPO/deploy/nginx/render.py" utama --situs "$SITUS" --hulu http://127.0.0.1:8090 --dir /etc/nginx/bpt \
		--sertifikat-le "$(jalan "test -d /etc/letsencrypt/live/$SITUS && echo /etc/letsencrypt/live || echo /etc/ssl/bpt")/$SITUS" --tls13 \
		${DESK:+--klien-ca /etc/nginx/bpt/klien-ca.pem}
	python3 "$REPO/deploy/nginx/render.py" perangkat --host "$PER" --port 443 --situs "$SITUS" \
		--hulu http://127.0.0.1:8090 --dir /etc/nginx/bpt
} | grep -v '^$' >"$TMP/harap"
jalan "cat /etc/nginx/sites-available/bpt.conf" | grep -v '^$' | grep -v '^# Managed by Ansible' >"$TMP/ada"
cmp -s "$TMP/harap" "$TMP/ada"
cek "bpt.conf sama dengan render lokal" $?

# modes
mode() { sudo_ stat -c "'%a %U:%G'" "$1" 2>/dev/null; }
[ "$(mode /opt/bpt)" = "750 deploy:deploy" ]
cek "/opt/bpt 750 deploy:deploy ($(mode /opt/bpt))" $?
[ "$(mode /opt/bpt/.env)" = "600 deploy:deploy" ]
cek "/opt/bpt/.env 600 ($(mode /opt/bpt/.env))" $?
[ "$(mode /etc/nginx/bpt/perangkat-gerbang.conf)" = "600 root:root" ]
cek "perangkat-gerbang.conf 600 root" $?

# bpt-pantau's app checks (pantau.d/app.conf): every certificate and the CRL read and far from expiry, no alert
akar() { { cat "$SANDI"; cat; } | ssh "${OPS[@]}" -i "$KUNCI" "deploy@$IP" "sudo -S -p '' bash -s"; }
peringatan=$(akar <<'SKRIP'
rm -f /var/lib/bpt-pantau/sertifikat-* /var/lib/bpt-pantau/crl-* /var/lib/bpt-pantau/ca-*
mulai=$(date '+%Y-%m-%d %H:%M:%S')
sleep 1
bpt-pantau
journalctl -t bpt-pantau --since "$mulai" --no-pager -o cat | grep -E 'sertifikat|CRL|pantau' || true
SKRIP
)
[ -z "$peringatan" ]
cek "bpt-pantau: sertifikat dan CRL terbaca, jauh dari kedaluwarsa (${peringatan:-tanpa peringatan})" $?
n=$(sudo_ "grep -cE '^(segar|sertifikat|crl) ' /etc/bpt/pantau.d/app.conf")
[ "${n:-0}" -ge 6 ]
cek "pantau.d/app.conf: cek cadangan, sertifikat dan CRL ($n baris)" $?

# maintenance page (Abel 2026-12-02): with the backend stopped Desk answers 502 with deploy/nginx/pemeliharaan.html,
# the device host never does; then the backend comes back. The first request may wait up to 60 s on the frontend
# container (its nginx keeps the dead backend's address), hence the longer time limit
sudo_ "docker compose --project-directory /opt/bpt stop backend" >/dev/null 2>&1
minta "$SITUS" "${DK[@]}" --max-time 90 "https://$SITUS/login"
# 502 when the frontend fails fast, 504 when it gave up waiting on the dead backend address: both get the page
[[ $KODE == 502 || $KODE == 504 ]] && grep -q 'PERTA PAS sedang diperbarui' "$TMP/badan"
cek "utama, backend mati: $KODE dengan halaman pemeliharaan" $?
minta "$PER" -X POST "https://$PER/api/method/bpt.perangkat.aktivasi"
! grep -q 'sedang diperbarui' "$TMP/badan"
cek "perangkat, backend mati: tanpa halaman pemeliharaan ($KODE)" $?
akar <<'SKRIP'
cd /opt/bpt
docker compose start backend >/dev/null 2>&1
for _ in $(seq 60); do
	docker compose exec -T backend curl -fs -o /dev/null http://127.0.0.1:8000/api/method/ping && break
	sleep 2
done
docker compose restart frontend >/dev/null 2>&1
SKRIP
sleep 3
minta "$SITUS" "${DK[@]}" "https://$SITUS/login"
harap "utama, backend kembali" 200

# frontend guard (2026-12-03): its timer is on, and on a healthy stack it leaves the frontend alone
mulai=$(sudo_ "docker inspect -f '{{.State.StartedAt}}' bpt-frontend-1")
sudo_ "systemctl is-enabled bpt-frontend-pulih.timer" >/dev/null 2>&1 && sudo_ "systemctl start bpt-frontend-pulih.service" >/dev/null 2>&1 &&
	[ "$(sudo_ "docker inspect -f '{{.State.StartedAt}}' bpt-frontend-1")" = "$mulai" ]
cek "penjaga frontend: timer aktif, frontend sehat tidak di-restart" $?

# rate limits, last: they leave this address throttled for a while. paralel <n> <url> [curl args]: n parallel POSTs,
# prints how many answered 429
paralel() {
	local n=$1 url=$2 args=() i
	shift 2
	for ((i = 0; i < n; i++)); do args+=(-o /dev/null "$url"); done
	"$CURL" -sk -Z --parallel-max "$n" --parallel-immediate -X POST -d "" -w '%{http_code}\n' --max-time 30 \
		--resolve "$PER:443:$IP" "$@" "${args[@]}" | grep -c '^429$'
}
n=$(paralel 12 "$U/bpt.perangkat.aktivasi")
[ "${n:-0}" -ge 1 ]
cek "perangkat: batas aktivasi ($n dari 12 paralel dapat 429)" $?
n=$(paralel 60 "$U/bpt.perangkat.lapor" "${SAH[@]}")
[ "${n:-0}" -ge 1 ]
cek "perangkat: batas lapor ($n dari 60 paralel dapat 429)" $?

[ "$GAGAL" = 0 ] && echo "periksa-app: lulus" || echo "periksa-app: $GAGAL gagal"
[ "$GAGAL" = 0 ]
