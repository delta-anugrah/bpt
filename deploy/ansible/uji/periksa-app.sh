#!/bin/bash
# Checks of role app on a host: the stack, the main vhost and the Pintu Device host from outside (curl --resolve, so
# no DNS is needed), the installed nginx file against a fresh local render, and file modes over SSH.
# Usage: deploy/ansible/uji/periksa-app.sh <ip> <ssh key> <sudo password file> <situs> <perangkat host> <device ca folder>
#   <device ca folder>  a tools/ca_perangkat.sh folder with `turunan` and `uji` made (klien-uji, liar/klien-liar)
# Certificates are not verified (-k): the test VM's are self-signed. One line per check; exit 1 on any failure.
# shellcheck disable=SC2319,SC2181 # `cek <what> $?` reads the [ ] test just before it, by design
set -uo pipefail
export LC_ALL=C
[ $# -ge 6 ] || { sed -n '3,4p' "$0" | sed 's/^# //'; exit 2; }
IP=$1 KUNCI=$2 SANDI=$3 SITUS=$4 PER=$5 CA=$6
REPO=$(cd "$(dirname "$0")/../../.." && pwd -P)
VERSI=$(sed -n 's/^__version__ = "\(.*\)"/\1/p' "$REPO/bpt/__init__.py")
OPS=(-o BatchMode=yes -o ConnectTimeout=10 -o StrictHostKeyChecking=accept-new -o UserKnownHostsFile="$(dirname "$KUNCI")/known_hosts")
GAGAL=0
ok() { printf 'ok     %s\n' "$1"; }
gagal() { printf 'GAGAL  %s\n' "$1"; GAGAL=$((GAGAL + 1)); }
cek() { if [ "$2" = 0 ]; then ok "$1"; else gagal "$1"; fi; }
jalan() { ssh "${OPS[@]}" -i "$KUNCI" "deploy@$IP" "$@"; }
sudo_() { jalan "sudo -S -p '' $*" <"$SANDI"; }
TMP=$(mktemp -d)
trap 'rm -rf "$TMP"' EXIT

# minta <host> <curl args...>: sets KODE and JENIS (content type); the body in $TMP/badan
minta() {
	local host=$1
	shift
	read -r KODE JENIS < <(curl -sk -o "$TMP/badan" -w '%{http_code} %{content_type}\n' --max-time 30 \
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
ps=$(jalan "cd /opt/bpt && docker compose ps -a --format '{{.Service}} {{.State}}'")
harus=$(jalan "cd /opt/bpt && docker compose config --services" | grep -vx configurator | sort | paste -sd, -)
jalan_=$(awk '$2 == "running" {print $1}' <<<"$ps" | sort | paste -sd, -)
[ -n "$harus" ] && [ "$harus" = "$jalan_" ]
cek "semua layanan jalan ($jalan_)" $?
! grep -q '^configurator ' <<<"$ps"
cek "configurator sudah dihapus" $?

# main vhost
minta "$SITUS" "https://$SITUS/login"
harap "utama /login" 200
grep -q "v$VERSI" "$TMP/badan"
cek "utama /login menampilkan v$VERSI" $?
minta "$SITUS" -X POST "https://$SITUS/api/method/bpt.perangkat.lapor"
harap "utama: metode perangkat ditutup" 404
minta "$SITUS" -H 'Authorization: Basic eDp4' "https://$SITUS/api/method/frappe.auth.get_logged_user"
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
minta "$PER" -X POST -H 'Content-Type: application/json' -d '{}' "$U/bpt.perangkat.aktivasi"
[[ $JENIS == application/json* ]]
cek "perangkat: aktivasi tanpa sertifikat sampai ke aplikasi (dapat $KODE $JENIS)" $?

# nginx file = a fresh local render (blank lines and the header line aside)
sudo_ nginx -t >/dev/null 2>&1
cek "nginx -t" $?
{
	python3 "$REPO/deploy/nginx/render.py" utama --situs "$SITUS" --hulu http://127.0.0.1:8090 --dir /etc/nginx/bpt \
		--sertifikat-le "$(jalan "test -d /etc/letsencrypt/live/$SITUS && echo /etc/letsencrypt/live || echo /etc/ssl/bpt")/$SITUS"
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

[ "$GAGAL" = 0 ] && echo "periksa-app: lulus" || echo "periksa-app: $GAGAL gagal"
[ "$GAGAL" = 0 ]
