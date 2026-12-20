#!/bin/bash
# Checks of role live (the gate CCTV relay) on a host: MediaMTX's listeners and unit over SSH, the live vhost from
# outside (curl --resolve, so no DNS is needed), and that nginx's logs keep neither the session nor the token. Not
# read-only: it stops MediaMTX for one request (the 502 path), and ends with a burst that leaves the caller's address
# throttled for a few seconds.
# Usage: deploy/ansible/uji/periksa-live.sh <ip> <ssh key> <live domain> <desk origin> [sudo password file, - for none] [user, default deploy]
# Certificates are not verified (-k): the test VM's are self-signed. One line per check (ok / GAGAL); exit 1 on any failure.
# shellcheck disable=SC2319,SC2181 # `cek <what> $?` reads the [ ] test just before it, by design
set -uo pipefail
export LC_ALL=C
[ $# -ge 4 ] || { sed -n '6p' "$0" | sed 's/^# //'; exit 2; }
IP=$1 KUNCI=$2 LIVE=$3 ASAL=$4 SANDI=${5:--} USR=${6:-deploy}
OPS=(-o BatchMode=yes -o ConnectTimeout=10 -o StrictHostKeyChecking=accept-new -o UserKnownHostsFile="$(dirname "$KUNCI")/known_hosts")
GAGAL=0
ok() { printf 'ok     %s\n' "$1"; }
gagal() { printf 'GAGAL  %s\n' "$1"; GAGAL=$((GAGAL + 1)); }
cek() { if [ "$2" = 0 ]; then ok "$1"; else gagal "$1"; fi; }
jalan() { ssh "${OPS[@]}" -i "$KUNCI" "$USR@$IP" "$@"; }
# sudo with the password on stdin (never on the command line); "-": passwordless sudo (the test VM's ubuntu)
sudo_() { if [ "$SANDI" = - ]; then jalan "sudo -n $*" </dev/null; else jalan "sudo -S -p '' $*" <"$SANDI"; fi; }
# the vhost speaks TLS 1.3 only: macOS's /usr/bin/curl (SecureTransport) can't, so a curl built on OpenSSL
CURL=${CURL:-$(command -v /opt/homebrew/opt/curl/bin/curl || command -v curl)}
"$CURL" --version | head -1 | grep -q OpenSSL || { echo "periksa-live: butuh curl dengan OpenSSL (brew install curl, atau CURL=...)" >&2; exit 2; }
TMP=$(mktemp -d)
trap 'rm -rf "$TMP"' EXIT
URL="https://$LIVE/spbe/UJBS/gate/index.m3u8"
c() { "$CURL" -sk --max-time 20 --resolve "$LIVE:443:$IP" "$@"; }

# MediaMTX listens on 127.0.0.1:8888 and nowhere else
dengar=$(sudo_ ss -Htlnup | grep '"mediamtx"' | awk '{print $5}' | sort -u | paste -sd, -)
[ "$dengar" = "127.0.0.1:8888" ]
cek "mediamtx hanya di 127.0.0.1:8888 (dapat: ${dengar:-tidak ada})" $?

jalan systemctl is-active mediamtx >/dev/null 2>&1
cek "mediamtx jalan" $?
unit=$(jalan systemctl show mediamtx -p User -p Restart -p NoNewPrivileges -p ProtectSystem -p ProtectHome -p PrivateTmp)
for baris in User=mediamtx Restart=always NoNewPrivileges=yes ProtectSystem=strict ProtectHome=yes PrivateTmp=yes; do
	grep -qx "$baris" <<<"$unit"
	cek "unit: $baris" $?
done
jalan getent passwd mediamtx | grep -q ':/usr/sbin/nologin$'
cek "user mediamtx tanpa shell" $?
mode=$(sudo_ stat -c %a:%U /etc/mediamtx/relay.yml)
[ "$mode" = 600:mediamtx ]
cek "relay.yml 0600 milik mediamtx (dapat: $mode)" $?

kode=$(c -o /dev/null -w '%{http_code}' "https://$LIVE/x")
[ "$kode" = 404 ]
cek "path lain 404 (dapat: $kode)" $?
kode=$(c -o /dev/null -w '%{http_code}' "https://$LIVE/spbe/ujbs/gate/index.m3u8")
[ "$kode" = 404 ]
cek "kode huruf kecil 404 di nginx (dapat: $kode)" $?
kode=$(c -o /dev/null -w '%{http_code}' -X POST "$URL")
[ "$kode" = 403 ]
cek "POST ditolak (dapat: $kode)" $?
# MediaMTX first sets a cookieCheck cookie and redirects once, then asks for the token
kode=$(c -o /dev/null -w '%{http_code}' -L -c "$TMP/jar" -b "$TMP/jar" "$URL")
[ "$kode" = 401 ]
cek "playlist tanpa token 401 (dapat: $kode)" $?
kode=$(c -o /dev/null -w '%{http_code}' -L -c "$TMP/jar" -b "$TMP/jar" -H 'Authorization: Bearer bukan.token.sah' "$URL")
[ "$kode" = 401 ]
cek "token palsu 401 (dapat: $kode)" $?

c -D "$TMP/pre" -o /dev/null -X OPTIONS -H "Origin: $ASAL" -H 'Access-Control-Request-Method: GET' \
	-H 'Access-Control-Request-Headers: authorization' "$URL"
grep -Eq '^HTTP/[0-9.]+ (200|204)' "$TMP/pre"
cek "preflight dari $ASAL 200/204" $?
[ "$(grep -ic '^access-control-allow-origin:' "$TMP/pre")" = 1 ] && grep -iq "^access-control-allow-origin: $ASAL"$'\r'"\$" "$TMP/pre"
cek "tepat satu Access-Control-Allow-Origin, $ASAL" $?
grep -i '^access-control-allow-headers:' "$TMP/pre" | grep -iq authorization
cek "preflight mengizinkan Authorization" $?
c -D "$TMP/asing" -o /dev/null -X OPTIONS -H 'Origin: https://asing.example' -H 'Access-Control-Request-Method: GET' "$URL"
! grep -iq '^access-control-allow-origin:' "$TMP/asing"
cek "origin lain tanpa Access-Control-Allow-Origin" $?

c -D "$TMP/kepala" -o /dev/null "https://$LIVE/x"
grep -iq '^server: nginx'$'\r''$' "$TMP/kepala"
cek "server_tokens off (tanpa versi)" $?
grep -iq '^strict-transport-security:' "$TMP/kepala"
cek "HSTS" $?
c -D "$TMP/pl" -o /dev/null "$URL"
[ "$(grep -ic '^cache-control:' "$TMP/pl")" = 1 ] && grep -iq '^cache-control: no-store' "$TMP/pl"
cek "playlist: satu Cache-Control no-store" $?

# a marked request, then the access log: the path yes, the session and the token never
tanda=$(openssl rand -hex 8)
c -o /dev/null -H "Authorization: Bearer rahasia$tanda" "$URL?session=sesi$tanda"
sleep 1
log=$(sudo_ tail -n 50 /var/log/nginx/bpt-live.access.log)
grep -q '/spbe/UJBS/gate/index.m3u8' <<<"$log"
cek "access log mencatat path" $?
! grep -q "$tanda" <<<"$log"
cek "access log tanpa session dan Authorization" $?

# the vhost's error log at crit: an upstream failure (MediaMTX stopped for a moment) logs no request line
conf=$(jalan cat /etc/nginx/sites-available/live.conf)
grep -Eq '^ *error_log /var/log/nginx/bpt-live\.error\.log crit;' <<<"$conf"
cek "error_log live di level crit" $?
sudo_ systemctl stop mediamtx
kode=$(c -o /dev/null -w '%{http_code}' -H "Authorization: Bearer rahasia$tanda" "$URL?session=sesi$tanda")
sudo_ systemctl start mediamtx
[ "$kode" = 502 ]
cek "MediaMTX mati: 502 (dapat: $kode)" $?
! sudo_ grep -rqs "$tanda" /var/log/nginx/
cek "log nginx (access dan error) tanpa session dan Authorization, juga saat 502" $?

# bpt-pantau (role dasar) watches the live certificate; one run on a host that has it raises no alert
grep -Eq '^sertifikat sertifikat-live /.+/fullchain\.pem 21$' <<<"$(sudo_ cat /etc/bpt/pantau.d/live.conf)"
cek "pantau.d/live.conf: sertifikat-live, batas 21 hari" $?
if jalan test -x /usr/local/bin/bpt-pantau; then
	mulai=$(jalan date +%s)
	sudo_ rm -f /var/lib/bpt-pantau/sertifikat-live
	sudo_ /usr/local/bin/bpt-pantau
	! sudo_ journalctl -t bpt-pantau --since "@$mulai" --no-pager -o cat | grep -q sertifikat-live
	cek "bpt-pantau: sertifikat live terbaca, jauh dari kedaluwarsa" $?
else
	echo "lewat  bpt-pantau tidak terpasang (role dasar belum jalan di host ini)"
fi

# last, it leaves this address throttled for a few seconds: a burst past limit_req, from the Desk origin; nginx's own
# 429 must carry exactly one Access-Control-Allow-Origin, the Desk origin
# one line per answer: status, then the header's values (curl joins repeated headers with ", ")
# CORS preflights are not counted (each LL-HLS request of a Bearer player has one): 400 at once, none refused
c --parallel --parallel-max 60 -o /dev/null -w '%{http_code}\n' -X OPTIONS -H "Origin: $ASAL" \
	-H "Access-Control-Request-Method: GET" -H "Access-Control-Request-Headers: authorization" "$URL?n=[1-400]" >"$TMP/pra"
n=$(grep -c '^429' "$TMP/pra")
[ "$n" = 0 ]
cek "preflight tidak dihitung limit_req (429: $n dari 400)" $?
c --parallel --parallel-max 60 -o /dev/null -w '%{http_code} %header{access-control-allow-origin}\n' \
	-H "Origin: $ASAL" "$URL?n=[1-400]" >"$TMP/banjir"
grep -q '^429 ' "$TMP/banjir"
cek "limit_req menjawab 429 setelah burst ($(grep -c '^429 ' "$TMP/banjir") dari 400)" $?
grep -q '^429 ' "$TMP/banjir" && ! grep '^429 ' "$TMP/banjir" | grep -vqx "429 $ASAL"
cek "429: tepat satu Access-Control-Allow-Origin, $ASAL" $?

[ "$GAGAL" = 0 ] && echo "periksa-live: lulus" || echo "periksa-live: $GAGAL gagal"
[ "$GAGAL" = 0 ]
