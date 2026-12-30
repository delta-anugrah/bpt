#!/bin/bash
# Negative and header checks for the device host perangkat.<domain> (nginx, integrasi-lokasi Phase 1, Task 1.2c).
# Phase 1 runs against nginx's internal echo upstream only (`tools/nginx_lokal.sh naik <ca folder> --gema --perangkat
# <device ca folder>`); Phase 2 extends it for the real flow.
#
# Usage: tools/uji_gerbang_perangkat.sh <base-url> <ca folder> <device ca folder> [--tanpa-batas]
#   <base-url>        the device host, e.g. https://127.0.0.1:8445 (sent as `localhost`, the server certificate's name)
#   <ca folder>       a tools/ca_replikasi.sh folder: ca.crt (trusts the server certificate) and klien-onprem.* (a
#                     certificate of ANOTHER CA, which the device host must refuse)
#   <device ca folder> a tools/ca_perangkat.sh folder with `turunan` and `uji` made, and gerbang_perangkat
#   --tanpa-batas     skip the two rate-limit checks (12 and 60 parallel requests)
# Run it at most once a minute: `aktivasi` allows 6 requests a minute and the functional checks spend 5 of them.
# One line per check (`ok` or `GAGAL` and what); exit 1 on any failure, 2 on a usage error. Never prints the secret.
set -euo pipefail
export LC_ALL=C

pakai() {
	sed -n '6,13p' "$0" | sed 's/^# \{0,1\}//'
	exit 2
}

[ $# -ge 3 ] || pakai
BASE=${1%/}
CA=$2
PER=$3
shift 3
TANPA_BATAS=0
while [ $# -gt 0 ]; do
	case $1 in
	--tanpa-batas) TANPA_BATAS=1 ;;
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
RESOLVE=()
if [ "$HOST_URL" = 127.0.0.1 ]; then
	BASE=https://localhost:$PORT
	RESOLVE=(--resolve "localhost:$PORT:127.0.0.1")
fi

P=$PER/turunan
for f in "$CA/ca.crt" "$CA/klien-onprem.crt" "$CA/klien-onprem.key" "$P/klien-uji.crt" "$P/klien-uji.key" \
	"$P/klien-kedaluwarsa.crt" "$P/klien-dicabut.crt" "$P/liar/klien-liar.crt"; do
	[ -f "$f" ] || { echo "Berkas tidak ada: $f (jalankan tools/ca_replikasi.sh klien, tools/ca_perangkat.sh turunan dan uji)" >&2; exit 2; }
done

TMP=$(mktemp -d)
BADAN=$TMP/badan
BESAR=$TMP/besar
# shellcheck disable=SC2329 # called by the EXIT trap
bersih() {
	rm -f "$BADAN" "$BESAR"
	rmdir "$TMP" 2>/dev/null || true
}
trap bersih EXIT

M=/api/method/
# the methods behind a client certificate (all but aktivasi) this script probes
BERSERTIFIKAT=(bpt.spbe.kirim bpt.spbe.tarik_dokumen bpt.spbe.cek_dokumen bpt.spbe.tarik_master bpt.spbe.cari bpt.spbe.daftar_tag bpt.spbe.gi bpt.spbe.unggah_foto bpt.kejadian.terima bpt.wajah_gagal.terima bpt.perangkat.lapor bpt.perangkat.perpanjang bpt.perangkat.unduh)
AKTIVASI=${M}bpt.perangkat.aktivasi
# "<public path> <upstream path>" of every device method under /api/v1 (deploy/nginx/render.py JALUR_V1)
V1=$(PYTHONDONTWRITEBYTECODE=1 PYTHONPATH="$(dirname "$0")/../deploy/nginx" python3 -c '
import render
for m, j in render.JALUR_V1.items(): print(j, "/api/method/" + m)')
SAH=(--cert "$P/klien-uji.crt" --key "$P/klien-uji.key")
GAGAL=0
KODE=000
KELUAR=0
g_gerbang="" g_ip="" g_xff="" g_auth="" g_uri="" g_sert="" g_perangkat=""

ok() { printf 'ok     %s\n' "$1"; }
gagal() {
	printf 'GAGAL  %s\n' "$1"
	GAGAL=$((GAGAL + 1))
}

# minta <curl args...>: one request; sets KODE (HTTP status) and KELUAR (curl's exit)
minta() {
	KELUAR=0
	: >"$BADAN"
	KODE=$(curl -s -o "$BADAN" -w '%{http_code}' --max-time 30 --cacert "$CA/ca.crt" \
		${RESOLVE[@]+"${RESOLVE[@]}"} "$@") || KELUAR=$?
}

# harap <check> <expected status>
harap() {
	if [ "$KODE" = "$2" ]; then
		ok "$1: $KODE"
	else
		gagal "$1: harap $2, dapat $KODE (curl $KELUAR)"
	fi
}

# sama <check> <expected> <actual> <text when ok>: a failure on a secret field never prints either value
sama() {
	if [ "$3" = "$2" ]; then
		ok "$1: $4"
	elif [ "${5:-}" = rahasia ]; then
		gagal "$1: bukan rahasia gerbang perangkat"
	else
		gagal "$1: harap '$2', dapat '$3'"
	fi
}

# baca_gema: the echo's seven fields of the last answer
baca_gema() {
	g_gerbang="" g_ip="" g_xff="" g_auth="" g_uri="" g_sert="" g_perangkat=""
	# seven fields = six separators; any other body is not the echo, so no field is read from it
	if [ "$(tr -cd '|' <"$BADAN" | wc -c | tr -d ' ')" != 6 ]; then
		gagal "gema: badan jawaban bukan tujuh kolom (curl $KELUAR, status $KODE)"
		return 0
	fi
	IFS='|' read -r g_gerbang g_ip g_xff g_auth g_uri g_sert g_perangkat <"$BADAN" || true
}

# ip_bukan_palsu <check>: X-BPT-IP is the TCP peer, never the forged address
ip_bukan_palsu() {
	if [ -n "$g_ip" ] && [ "$g_ip" != 1.2.3.4 ]; then
		ok "$1 X-BPT-IP: $g_ip (alamat peer)"
	else
		gagal "$1 X-BPT-IP: dapat '$g_ip'"
	fi
}

# --- connect ---
minta -X POST -d "" "$BASE$AKTIVASI"
if [ "$KELUAR" = 6 ] || [ "$KELUAR" = 7 ] || [ "$KELUAR" = 28 ]; then
	gagal "connect: tidak bisa tersambung ke $BASE (curl $KELUAR)"
	exit 1
fi
# made by `nginx_lokal.sh naik --perangkat`, so only a running host proves it exists
[ -f "$PER/gerbang_perangkat" ] || { echo "Berkas tidak ada: $PER/gerbang_perangkat (dibuat oleh tools/nginx_lokal.sh naik --perangkat)" >&2; exit 2; }
RAHASIA=$(tr -d ' \n' <"$PER/gerbang_perangkat")
[[ $RAHASIA =~ ^[0-9a-f]{48}$ ]] || { echo "$PER/gerbang_perangkat harus berisi 48 hex huruf kecil" >&2; exit 2; }

# --- aktivasi-lolos: the one method open without a certificate ---
baca_gema
if [ "$KODE" != 200 ]; then
	gagal "aktivasi-lolos: harap 200, dapat $KODE (curl $KELUAR)"
else
	sama "aktivasi-lolos request_uri" "$AKTIVASI" "$g_uri" "$g_uri"
	sama "aktivasi-lolos sertifikat" 0 "$g_sert" "tidak ada"
	sama "aktivasi-lolos X-BPT-Gerbang-Perangkat" "$RAHASIA" "$g_perangkat" "rahasia gerbang perangkat" rahasia
	sama "aktivasi-lolos X-BPT-Gerbang" "" "$g_gerbang" "kosong"
	sama "aktivasi-lolos X-Forwarded-For" "" "$g_xff" "kosong"
fi

# --- tanpa-sertifikat: every device method but aktivasi needs one ---
for m in "${BERSERTIFIKAT[@]}"; do
	minta -X POST -d "" "$BASE$M$m"
	harap "tanpa-sertifikat $m" 403
done

# --- sertifikat-lolos ---
for m in "${BERSERTIFIKAT[@]}"; do
	minta -X POST -d "" "${SAH[@]}" -H 'Authorization: token a:b' "$BASE$M$m"
	baca_gema
	if [ "$KODE" != 200 ]; then
		gagal "sertifikat-lolos $m: harap 200, dapat $KODE (curl $KELUAR)"
	else
		sama "sertifikat-lolos $m request_uri" "$M$m" "$g_uri" "$g_uri"
		sama "sertifikat-lolos $m sertifikat" 1 "$g_sert" "ada"
		sama "sertifikat-lolos $m Authorization" "token a:b" "$g_auth" "diteruskan"
		sama "sertifikat-lolos $m X-BPT-Gerbang-Perangkat" "$RAHASIA" "$g_perangkat" "rahasia gerbang perangkat" rahasia
	fi
done

# --- v1: every /api/v1 path reaches its own method, with the same certificate rule ---
while read -r jalur hulu; do
	minta -X POST -d "" "$BASE$jalur"
	if [ "$hulu" = "$AKTIVASI" ]; then harap "v1 tanpa-sertifikat $jalur" 200; else harap "v1 tanpa-sertifikat $jalur" 403; fi
	minta -X POST -d "" "${SAH[@]}" "$BASE$jalur"
	baca_gema
	sama "v1 $jalur" "200 $hulu 1" "$KODE $g_uri $g_sert" "diteruskan ke $hulu"
	sama "v1 $jalur X-BPT-Gerbang-Perangkat" "$RAHASIA" "$g_perangkat" "rahasia gerbang perangkat" rahasia
	minta -X POST -d "" "${SAH[@]}" "$BASE$jalur?cmd=ping"
	harap "v1 kueri $jalur?cmd" 404
	minta -X GET "${SAH[@]}" "$BASE$jalur"
	harap "v1 metode GET $jalur" 403
done <<<"$V1"

# --- timpa: forged headers are overwritten or emptied ---
minta -X POST -d "" -H 'X-BPT-Sertifikat: palsu' -H 'X-BPT-Gerbang-Perangkat: palsu' -H 'X-BPT-IP: 1.2.3.4' \
	-H 'X-BPT-Gerbang: palsu' -H 'X-Forwarded-For: 1.2.3.4' "$BASE$AKTIVASI"
baca_gema
if [ "$KODE" != 200 ]; then
	gagal "timpa aktivasi: harap 200, dapat $KODE (curl $KELUAR)"
else
	sama "timpa aktivasi sertifikat" 0 "$g_sert" "dikosongkan (tanpa sertifikat)"
	sama "timpa aktivasi X-BPT-Gerbang-Perangkat" "$RAHASIA" "$g_perangkat" "rahasia gerbang perangkat" rahasia
	ip_bukan_palsu "timpa aktivasi"
	sama "timpa aktivasi X-BPT-Gerbang" "" "$g_gerbang" "kosong"
	sama "timpa aktivasi X-Forwarded-For" "" "$g_xff" "kosong"
fi
minta -X POST -d "" "${SAH[@]}" -H 'X-BPT-Sertifikat: palsu' -H 'X-BPT-Gerbang-Perangkat: palsu' \
	-H 'X-BPT-IP: 1.2.3.4' -H 'X-BPT-Gerbang: palsu' -H 'X-Forwarded-For: 1.2.3.4' "$BASE${M}bpt.spbe.kirim"
baca_gema
if [ "$KODE" != 200 ]; then
	gagal "timpa spbe.kirim: harap 200, dapat $KODE (curl $KELUAR)"
else
	sama "timpa spbe.kirim sertifikat" 1 "$g_sert" "sertifikat asli"
	sama "timpa spbe.kirim X-BPT-Gerbang-Perangkat" "$RAHASIA" "$g_perangkat" "rahasia gerbang perangkat" rahasia
	ip_bukan_palsu "timpa spbe.kirim"
	sama "timpa spbe.kirim X-BPT-Gerbang" "" "$g_gerbang" "kosong"
	sama "timpa spbe.kirim X-Forwarded-For" "" "$g_xff" "kosong"
fi

# --- a presented certificate that fails: 400 on every path, aktivasi included ---
minta -X POST -d "" --cert "$P/liar/klien-liar.crt" --key "$P/liar/klien-liar.key" "$BASE$AKTIVASI"
harap "ca-liar aktivasi" 400
minta -X POST -d "" --cert "$P/liar/klien-liar.crt" --key "$P/liar/klien-liar.key" "$BASE${M}bpt.perangkat.lapor"
harap "ca-liar lapor" 400
minta -X POST -d "" --cert "$P/klien-kedaluwarsa.crt" --key "$P/klien-kedaluwarsa.key" "$BASE$AKTIVASI"
harap "kedaluwarsa aktivasi" 400
minta -X POST -d "" --cert "$P/klien-dicabut.crt" --key "$P/klien-dicabut.key" "$BASE${M}bpt.perangkat.lapor"
harap "dicabut lapor" 400
minta -X POST -d "" --cert "$CA/klien-onprem.crt" --key "$CA/klien-onprem.key" "$BASE${M}bpt.perangkat.lapor"
harap "replikasi-ca lapor (sertifikat CA replikasi)" 400

# --- tls12 ---
minta -X POST -d "" "${SAH[@]}" --tls-max 1.2 "$BASE${M}bpt.perangkat.lapor"
if [ "$KELUAR" = 35 ]; then
	ok "tls12: jabat tangan ditolak (curl 35)"
else
	gagal "tls12: harap jabat tangan gagal (curl 35), dapat curl $KELUAR status $KODE"
fi

# --- jalur: anything but the exact paths is 404 ---
for jalur in /api/method/ping /login "${M}bpt.perangkat.laporx" "${M}bpt.perangkat.lapor/" \
	"${M}bpt.perangkat.%6capor%2f..%2fping" /api/v2/method/bpt.perangkat.lapor "${M}bpt.replikasi.sumber.tarik" \
	"${M}bpt.perangkat.aktivasi/../../ping" /api/v1/method/bpt.perangkat.lapor /api/v1/devices/heartbeats/ /api/v1/spbe \
	/api/v2/devices/heartbeats "${M}bpt.mesin.kirim"; do  # the last: the removed retest path
	minta -X POST -d "" "${SAH[@]}" --path-as-is "$BASE$jalur"
	harap "jalur $jalur" 404
done

# --- encoded: nginx matches the decoded path and proxies the fixed one ---
minta -X POST -d "" "${SAH[@]}" "$BASE${M}bpt.perangkat.%6capor"
baca_gema
sama "encoded %6capor" "200 ${M}bpt.perangkat.lapor" "$KODE $g_uri" "200, jalur tetap diteruskan"

# --- kueri: a cmd or sid field in any case or percent-encoding ---
for kueri in "cmd=ping" "versi=1&sid=x" "%63md=x"; do
	minta -X POST -d "" "${SAH[@]}" "$BASE${M}bpt.perangkat.lapor?$kueri"
	harap "kueri lapor?$kueri" 404
done
minta -X POST -d "" "$BASE$AKTIVASI?C%6DD=ping"
harap "kueri aktivasi?C%6DD=ping" 404

# --- metode: POST only ---
for metode in GET PUT; do
	minta -X "$metode" "${SAH[@]}" "$BASE${M}bpt.perangkat.lapor"
	harap "metode $metode lapor" 403
done

# --- badan ---
head -c 2097152 /dev/zero >"$BESAR"
minta -X POST "${SAH[@]}" -H 'Content-Type: application/octet-stream' --data-binary "@$BESAR" "$BASE${M}bpt.perangkat.lapor"
harap "badan 2 MB" 413

# --- rate limits, last: they leave the IP throttled for a while ---
# paralel <n> <url> [curl args]: n parallel POSTs; counts the 429s in BADAN
paralel() {
	local n=$1 url=$2
	shift 2
	local args=() i
	for ((i = 0; i < n; i++)); do
		args+=(-o /dev/null "$url")
	done
	KELUAR=0
	curl -s -Z --parallel-max "$n" --parallel-immediate -X POST -d "" -w '%{http_code}\n' --max-time 30 \
		--cacert "$CA/ca.crt" ${RESOLVE[@]+"${RESOLVE[@]}"} "$@" "${args[@]}" >"$BADAN" || KELUAR=$?
	n429=$(grep -c '^429$' "$BADAN" || true)
}
if [ "$TANPA_BATAS" = 0 ]; then
	paralel 12 "$BASE$AKTIVASI"
	if [ "$n429" -ge 1 ]; then
		ok "batas-aktivasi: $n429 dari 12 permintaan paralel dapat 429"
	else
		gagal "batas-aktivasi: tidak ada 429 dari 12 permintaan paralel (curl $KELUAR)"
	fi
	paralel 60 "$BASE${M}bpt.perangkat.lapor" "${SAH[@]}"
	if [ "$n429" -ge 1 ]; then
		ok "batas: $n429 dari 60 permintaan paralel dapat 429"
	else
		gagal "batas: tidak ada 429 dari 60 permintaan paralel (curl $KELUAR)"
	fi
fi

if [ "$GAGAL" = 0 ]; then
	echo "uji_gerbang_perangkat: semua lulus"
	exit 0
fi
echo "uji_gerbang_perangkat: $GAGAL gagal"
exit 1
