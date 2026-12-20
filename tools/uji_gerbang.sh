#!/bin/bash
# Negative and header checks for the replication gate (nginx, P4; spec §6.2 layers 1-3) and the hardened main vhost.
# Works against any base URL: the local Docker nginx (tools/nginx_lokal.sh) or the droplet.
#
# Usage: tools/uji_gerbang.sh <base-url> <ca folder> [options]
#   <base-url>       the replication port, e.g. https://127.0.0.1:8443 or https://<host>:8443
#   <ca folder>      a tools/ca_replikasi.sh folder: ca.crt, klien-<cn>.*, and the `uji` fixtures
#                    (klien-kedaluwarsa.*, klien-dicabut.*, liar/klien-liar.*); with --gema also `gerbang`
#   --gema           the upstream is nginx's internal echo (render.py --gema): checks what the gate sends upstream
#   --utama <url>    also check the main vhost (http://127.0.0.1:8444 locally, https://demo-bpt.smagri.id remote)
#   --host <name>    send to https://<name>:<port> and map <name> to 127.0.0.1 (curl --resolve); with a base URL
#                    on 127.0.0.1 and no --host, `localhost` is used (the local server certificate's name)
#   --klien <cn>     the valid client certificate klien-<cn>.{crt,key} (default onprem)
#   --tanpa-batas    skip the rate-limit check (40 parallel requests)
#   --ip <address>   with --gema: the address the gate must report in X-BPT-IP (default: any but the forged one)
#   --izin           only the IP allowlist check: a valid certificate must get 403 (run after
#                    `tools/nginx_lokal.sh naik <folder> --izin 192.0.2.1/32`)
# One line per check (`ok` or `GAGAL` and what); exit 1 on any failure, 2 on a usage error.
set -euo pipefail
export LC_ALL=C

pakai() {
	sed -n '4,18p' "$0" | sed 's/^# \{0,1\}//'
	exit 2
}

[ $# -ge 2 ] || pakai
BASE=${1%/}
CA=$2
shift 2
GEMA=0
UTAMA=""
NAMA=""
KLIEN=onprem
TANPA_BATAS=0
IP_HARAP=""
HANYA_IZIN=0
while [ $# -gt 0 ]; do
	case $1 in
	--gema) GEMA=1 ;;
	--utama) [ $# -ge 2 ] || pakai; UTAMA=${2%/}; shift ;;
	--host) [ $# -ge 2 ] || pakai; NAMA=$2; shift ;;
	--klien) [ $# -ge 2 ] || pakai; KLIEN=$2; shift ;;
	--tanpa-batas) TANPA_BATAS=1 ;;
	--ip) [ $# -ge 2 ] || pakai; IP_HARAP=$2; shift ;;
	--izin) HANYA_IZIN=1 ;;
	*) pakai ;;
	esac
	shift
done

if [[ ! $BASE =~ ^https://([A-Za-z0-9.-]+)(:([0-9]+))?$ ]]; then
	echo "URL dasar harus https://<host>[:<port>], tanpa jalur: $BASE" >&2
	exit 2
fi
HOST_URL=${BASH_REMATCH[1]}
PORT=${BASH_REMATCH[3]:-443}
if [ -z "$NAMA" ] && [ "$HOST_URL" = 127.0.0.1 ]; then
	NAMA=localhost
fi
RESOLVE=()
if [ -n "$NAMA" ]; then
	BASE=https://$NAMA:$PORT
	RESOLVE=(--resolve "$NAMA:$PORT:127.0.0.1")
fi

for f in ca.crt "klien-$KLIEN.crt" "klien-$KLIEN.key" klien-kedaluwarsa.crt klien-dicabut.crt liar/klien-liar.crt; do
	[ -f "$CA/$f" ] || { echo "Berkas tidak ada: $CA/$f (jalankan tools/ca_replikasi.sh klien/uji dulu)" >&2; exit 2; }
done
RAHASIA=""
if [ "$GEMA" = 1 ]; then
	[ -f "$CA/gerbang" ] || { echo "Berkas tidak ada: $CA/gerbang (dibuat oleh tools/nginx_lokal.sh naik)" >&2; exit 2; }
	RAHASIA=$(tr -d ' \n' <"$CA/gerbang")
fi

TMP=$(mktemp -d)
BADAN=$TMP/badan
BESAR=$TMP/besar
# shellcheck disable=SC2329 # called by the EXIT trap
bersih() {
	rm -f "$BADAN" "$BESAR"
	rmdir "$TMP" 2>/dev/null || true
}
trap bersih EXIT

SUMBER=/api/method/bpt.replikasi.sumber.
SERT=(--cert "$CA/klien-$KLIEN.crt" --key "$CA/klien-$KLIEN.key")
GAGAL=0
KODE=000
KELUAR=0

ok() { printf 'ok     %s\n' "$1"; }
gagal() {
	printf 'GAGAL  %s\n' "$1"
	GAGAL=$((GAGAL + 1))
}

# minta <curl args...>: one request to the replication port; sets KODE (HTTP status) and KELUAR (curl's exit)
minta() {
	KELUAR=0
	: >"$BADAN"
	KODE=$(curl -s -o "$BADAN" -w '%{http_code}' --max-time 30 --cacert "$CA/ca.crt" \
		${RESOLVE[@]+"${RESOLVE[@]}"} "$@") || KELUAR=$?
}

# minta_utama <curl args...>: one request to the main vhost (public certificate, no --cacert/--resolve)
minta_utama() {
	KELUAR=0
	: >"$BADAN"
	KODE=$(curl -s -o "$BADAN" -w '%{http_code}' --max-time 30 "$@") || KELUAR=$?
}

# harap <check> <expected status>
harap() {
	if [ "$KODE" = "$2" ]; then
		ok "$1: $KODE"
	else
		gagal "$1: harap $2, dapat $KODE (curl $KELUAR)"
	fi
}

# sama <check> <expected> <actual> <text when ok>: never prints the expected value (it can be the gate secret)
sama() {
	if [ "$3" = "$2" ]; then
		ok "$1: $4"
	elif [ "$1" = "gema-timpa X-BPT-Gerbang" ]; then
		gagal "$1: bukan rahasia gerbang"
	else
		gagal "$1: harap '$2', dapat '$3'"
	fi
}

if [ "$HANYA_IZIN" = 1 ]; then
	# off the allowlist every answer is 403, the 404s of unknown paths and of a cmd/sid query included
	for jalur in "${SUMBER}tarik" /login "${SUMBER}tarik?cmd=ping"; do
		minta "${SERT[@]}" "$BASE$jalur"
		harap "izin $jalur (alamat di luar daftar izin)" 403
	done
	[ "$GAGAL" = 0 ] || exit 1
	exit 0
fi

# --- replication port ---
minta "$BASE${SUMBER}tarik"
if [ "$KELUAR" = 6 ] || [ "$KELUAR" = 7 ] || [ "$KELUAR" = 28 ]; then
	gagal "tanpa-sertifikat: tidak bisa tersambung ke $BASE (curl $KELUAR)"
	exit 1
fi
harap "tanpa-sertifikat" 400

minta --cert "$CA/liar/klien-liar.crt" --key "$CA/liar/klien-liar.key" "$BASE${SUMBER}tarik"
harap "ca-liar" 400
minta --cert "$CA/klien-kedaluwarsa.crt" --key "$CA/klien-kedaluwarsa.key" "$BASE${SUMBER}tarik"
harap "kedaluwarsa" 400
minta --cert "$CA/klien-dicabut.crt" --key "$CA/klien-dicabut.key" "$BASE${SUMBER}tarik"
harap "dicabut" 400

minta "${SERT[@]}" --tls-max 1.2 "$BASE${SUMBER}tarik"
if [ "$KELUAR" = 35 ]; then
	ok "tls12: jabat tangan ditolak (curl 35)"
else
	gagal "tls12: harap jabat tangan gagal (curl 35), dapat curl $KELUAR status $KODE"
fi

for jalur in /api/method/ping /login /api/method/frappe.integrations.oauth2.authorize \
	"${SUMBER}tarikx" "${SUMBER}tarik;x" "${SUMBER}tarik/../../ping" \
	/api/method/bpt.replikasi.sumber.%74arik%2f..%2fping /api/v2/method/bpt.replikasi.sumber.tarik; do
	minta "${SERT[@]}" --path-as-is "$BASE$jalur"
	harap "jalur $jalur" 404
done

# a `cmd` or `sid` query field (Frappe runs or resumes it whatever the path), in any case or percent-encoding
for kueri in "cmd=ping" "versi=1&sid=x" "%63md=ping" "versi=1&C%6DD=ping" "x=1;sid=x" "%73%69%64=x"; do
	minta "${SERT[@]}" "$BASE${SUMBER}tarik?$kueri"
	harap "kueri tarik?$kueri" 404
done
minta "${SERT[@]}" -d "versi=1" "$BASE${SUMBER}alokasi?cmd=ping"
harap "kueri POST alokasi?cmd=ping" 404

# each endpoint takes its one HTTP method only (sumber.py's @frappe.whitelist(methods=...))
for metode in PUT DELETE POST; do
	minta "${SERT[@]}" -X "$metode" "$BASE${SUMBER}tarik"
	harap "metode $metode tarik" 403
done
minta "${SERT[@]}" "$BASE${SUMBER}alokasi"
harap "metode GET alokasi" 403
minta "${SERT[@]}" "$BASE${SUMBER}spk"
harap "metode GET spk" 403

head -c 3145728 /dev/zero >"$BESAR"
minta "${SERT[@]}" -H 'Content-Type: application/octet-stream' --data-binary "@$BESAR" "$BASE${SUMBER}alokasi"
harap "badan 3 MB" 413
if [ "$GEMA" = 1 ]; then
	# spk's own limit is 12m (one PDF of at most 10 MB): 3 MB reaches the upstream there
	minta "${SERT[@]}" -H 'Content-Type: application/octet-stream' --data-binary "@$BESAR" "$BASE${SUMBER}spk"
	harap "badan 3 MB spk" 200
fi
head -c 13631488 /dev/zero >"$BESAR"
minta "${SERT[@]}" -H 'Content-Type: application/octet-stream' --data-binary "@$BESAR" "$BASE${SUMBER}spk"
harap "badan 13 MB spk" 413

# limit_req (5r/s, burst 20) counts every request above: let the bucket refill so the calls that must pass get no 429
sleep 4

if [ "$GEMA" = 1 ]; then
	# %74arik is `tarik`: the upstream must still see the fixed path, and none of the forged headers
	minta "${SERT[@]}" -H 'X-BPT-Gerbang: palsu' -H 'X-BPT-IP: 1.2.3.4' -H 'X-Forwarded-For: 1.2.3.4' \
		-H 'X-BPT-Sertifikat: palsu' -H 'X-BPT-Gerbang-Perangkat: palsu' -H 'Authorization: token a:b' \
		"$BASE${SUMBER}%74arik"
	IFS='|' read -r g_gerbang g_ip g_xff g_auth g_uri g_sert g_perangkat <"$BADAN" || true
	if [ "$KODE" != 200 ]; then
		gagal "gema-timpa: harap 200 dari gema, dapat $KODE (curl $KELUAR)"
	else
		sama "gema-timpa X-BPT-Gerbang" "$RAHASIA" "$g_gerbang" "rahasia gerbang"
		if [ -n "$IP_HARAP" ]; then
			sama "gema-timpa X-BPT-IP" "$IP_HARAP" "$g_ip" "$g_ip"
		elif [ -n "$g_ip" ] && [ "$g_ip" != 1.2.3.4 ]; then
			ok "gema-timpa X-BPT-IP: $g_ip (alamat peer)"
		else
			gagal "gema-timpa X-BPT-IP: dapat '$g_ip'"
		fi
		sama "gema-timpa X-Forwarded-For" "" "$g_xff" "kosong"
		sama "gema-timpa X-BPT-Sertifikat" 1 "$g_sert" "ada"
		sama "gema-timpa X-BPT-Gerbang-Perangkat" "" "$g_perangkat" "kosong"
		sama "gema-timpa Authorization" "token a:b" "$g_auth" "diteruskan"
		sama "gema-timpa request_uri" "${SUMBER}tarik" "$g_uri" "$g_uri"
	fi
	# the copy's own calls still pass with their query and body (names like sidik or doctype are no cmd/sid)
	q="versi=1&kursor=0&batas=500&tanda=a%3A1&sidik=x&xcmd=y"
	minta "${SERT[@]}" "$BASE${SUMBER}tarik?$q"
	IFS='|' read -r _ _ _ _ g_uri _ _ <"$BADAN" || true
	sama "gema-lolos GET tarik" "200 ${SUMBER}tarik?$q" "$KODE $g_uri" "200, kueri diteruskan"
	minta "${SERT[@]}" -d 'versi=1&baris=%5B%5D' "$BASE${SUMBER}alokasi"
	IFS='|' read -r _ _ _ _ g_uri _ _ <"$BADAN" || true
	sama "gema-lolos POST alokasi" "200 ${SUMBER}alokasi" "$KODE $g_uri" "200"
fi

if [ "$TANPA_BATAS" = 0 ]; then
	ARGS=()
	for _ in $(seq 40); do
		ARGS+=(-o /dev/null "$BASE${SUMBER}ringkasan")
	done
	KELUAR=0
	curl -s -Z --parallel-max 40 --parallel-immediate -w '%{http_code}\n' --max-time 30 --cacert "$CA/ca.crt" \
		${RESOLVE[@]+"${RESOLVE[@]}"} "${SERT[@]}" "${ARGS[@]}" >"$BADAN" || KELUAR=$?
	n429=$(grep -c '^429$' "$BADAN" || true)
	if [ "$n429" -ge 1 ]; then
		ok "batas: $n429 dari 40 permintaan paralel dapat 429"
	else
		gagal "batas: tidak ada 429 dari 40 permintaan paralel (curl $KELUAR)"
	fi
fi

# --- main vhost ---
if [ -n "$UTAMA" ]; then
	for jalur in "${SUMBER}tarik" /api/method/bpt.perangkat.lapor /api/method/bpt.perangkat.lapor/ \
		/api/v2/method/bpt.replikasi.sumber.tarik /api/v1/method/bpt.perangkat.perpanjang \
		/api/method/bpt.spbe.kirim /api/method/bpt.perangkat.aktivasi /api/v2/method/bpt.perangkat.lapor; do
		minta_utama "$UTAMA$jalur"
		harap "utama-jalur $jalur" 404
	done
	# Frappe runs a `cmd` field whatever the path: the replication and device methods by that spelling
	for kueri in "cmd=bpt.replikasi.sumber.tarik" "%63md=bpt.perangkat.lapor" "x=1&CMD=bpt%2Ereplikasi.sumber.ambil" \
		"cmd=bpt.perangkat.aktivasi" "%63md=bpt.spbe.kirim" "cmd=bpt.replikasi.%73umber.tarik" \
		"cmd=bpt.replikasi.sumbe%72.ambil"; do
		minta_utama "$UTAMA/?$kueri"
		harap "utama-kueri /?$kueri" 404
	done
	minta_utama -H 'Authorization: token a:b' "$UTAMA/"
	harap "utama-auth" 403
	# Desk's own replikasi methods are not the gate's: the temporary-password change, the Pengguna screens (2026-12-02);
	# nor are the Bengkel page's perangkat.tambah and cabut (only the PC's doors are: aktivasi, lapor, perpanjang, unduh)
	for jalur in /api/method/bpt.replikasi.akun.ganti_sandi /api/method/bpt.replikasi.akun_pemilik.daftar \
		/api/method/bpt.perangkat.tambah /api/method/bpt.perangkat.cabut; do
		minta_utama -X POST "$UTAMA$jalur"
		if [ "$KODE" != 404 ] && [ "$KODE" != 000 ]; then ok "utama-desk $jalur: $KODE"; else gagal "utama-desk $jalur: $KODE (diblok)"; fi
	done

	if [ "$GEMA" = 1 ]; then
		for jalur in / /socket.io/; do
			minta_utama -H 'X-BPT-Gerbang: palsu' -H 'X-BPT-Sertifikat: palsu' -H 'X-BPT-IP: 1.2.3.4' \
				-H 'X-BPT-Gerbang-Perangkat: palsu' -H 'X-Forwarded-For: 1.2.3.4' -H 'CF-Connecting-IP: 203.0.113.7' \
				"$UTAMA$jalur"
			IFS='|' read -r g_gerbang g_ip g_xff g_auth g_uri g_sert g_perangkat <"$BADAN" || true
			if [ "$KODE" != 200 ]; then
				gagal "utama-gema $jalur: harap 200 dari gema, dapat $KODE (curl $KELUAR)"
			elif [ -z "$g_gerbang" ] && [ -z "$g_ip" ] && [ "$g_sert" = 0 ] && [ -z "$g_perangkat" ] \
				&& [ "$g_xff" = 203.0.113.7 ]; then
				ok "utama-gema $jalur: X-BPT-* kosong, X-Forwarded-For 203.0.113.7"
			else
				gagal "utama-gema $jalur: gerbang '$g_gerbang' ip '$g_ip' sertifikat '$g_sert' perangkat '$g_perangkat' xff '$g_xff'"
			fi
		done
	fi
fi

if [ "$GAGAL" = 0 ]; then
	echo "uji_gerbang: semua lulus"
	exit 0
fi
echo "uji_gerbang: $GAGAL gagal"
exit 1
