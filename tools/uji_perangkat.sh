#!/bin/bash
# A fake PC over real HTTP through the nginx device host to the cloud bench (integrasi-lokasi Phase 2, Task 2.3c):
# activation, a replayed and a raced code, the heartbeat, a renewal (409, then 200), a machine batch, a SPBE PC, a
# crossed certificate, no certificate, a code of the other kind, the revoke. DEV ONLY: writes on the cloud site (PC rows, their
# accounts, two retests that stay) and sets its device config for the run (put back at the end, also on failure).
#
# Usage: tools/uji_perangkat.sh <ca folder> <device ca folder>
#   <ca folder>        a tools/ca_replikasi.sh folder with `init` and `server <folder> localhost` (ca.crt trusts the host)
#   <device ca folder> a tools/ca_perangkat.sh folder with `root` and `turunan` made; its gerbang_mesin is written by
#                      `tools/nginx_lokal.sh naik <ca folder> --perangkat <device ca folder>`, which must be up
# Env: BPT_BENCH (the bench), CLOUD (default cloud.localhost, bpt_mode sumber), U (default https://localhost:8445).
# Every failed code counts against aktivasi's limit (5 per address per 10 minutes; a run spends 3): `_uji_siapkan`
# clears the counters. nginx lets aktivasi through 6 a minute (burst 5), so activations are spaced 11 s apart (about
# 3 minutes in all); leave a minute between runs. One line per check (`ok` or `GAGAL`); last line
# `uji_perangkat: semua lulus`; exit 1 on any failure, 2 on usage. Never prints a token, key, CSR or code.

# SC2015: ok() always succeeds, so `test && ok || gagal` is an if-then-else here; SC2329: called through jalan()
# shellcheck disable=SC2015,SC2329
set -euo pipefail
export LC_ALL=C

pakai() {
	sed -n '7,15p' "$0" | sed 's/^# \{0,1\}//'
	exit 2
}

[ $# -eq 2 ] || pakai
REP=$1
PER=$(cd "$2" 2>/dev/null && pwd -P) || pakai
B=${BPT_BENCH:-/Users/nexiomacbookpro/Desktop/Projects/pertamina/bpt-bench}
SITUS=${CLOUD:-cloud.localhost}
U=${U:-https://localhost:8445}
CA=$REP/ca.crt
REPO=$(cd "$(dirname "$0")/.." && pwd -P)
case "$SITUS" in
	bpt.localhost | *[!a-z0-9.-]*) echo "Ditolak: $SITUS bukan situs uji" >&2; exit 2 ;;
	*.localhost) ;;
	*) echo "Ditolak: $SITUS bukan situs uji *.localhost" >&2; exit 2 ;;
esac
for f in "$CA" "$PER/bpt_ca_perangkat.pem" "$PER/gerbang_mesin"; do
	[ -f "$f" ] || { echo "Berkas tidak ada: $f (lihat petunjuk pemakaian)" >&2; exit 2; }
done

umask 077
S=$(mktemp -d)
GAGAL=0
SELESAI=0
ok() { printf 'ok     %s\n' "$1"; }
gagal() {
	printf 'GAGAL  %s\n' "$1"
	GAGAL=$((GAGAL + 1))
}
# bx <method> [args]: bench execute on the cloud site; the answer's last line, quotes dropped
bx() { (cd "$B" && bench --site "$SITUS" execute "$@") 2>>"$S/bench.log" | tail -1 | tr -d '"' || true; }
pc() { python3.14 "$REPO/tools/pc_tiruan.py" "$@"; }
# nginx allows aktivasi 6 a minute per address (burst 5): one call every 10 s keeps the run under it
aktivasi() {
	sleep 11
	pc aktivasi --url "$U" --ca "$CA" "$@"
}
mesin() { python3.14 "$REPO/tools/mesin_tiruan.py" --url "$U" --ca "$CA" "$@"; }
KELUAR=0 KELUARAN=""
# jalan <cmd...>: runs it, keeps its output and exit code (never aborts the script)
jalan() {
	KELUAR=0
	KELUARAN=$("$@" 2>&1) || KELUAR=$?
}
KODE=000
# minta <curl args...>: one request through the host; sets KODE, the body in $S/badan
minta() {
	: >"$S/badan"
	KODE=$(curl -s -o "$S/badan" -w '%{http_code}' --max-time 30 --cacert "$CA" "$@") || KODE=000
}
# kepala <pc dir> <file>: an Authorization header file (0600) with the PC's token, so it is never on a command line
kepala() { printf 'Authorization: token %s\n' "$(tr -d ' \n' <"$1/token")" >"$2"; }
# mode600 <dir>: the PC's six files are 0600
mode600() {
	local f m
	for f in kunci.pem sertifikat.pem rantai.pem klien.pem token nama; do
		m=$(stat -f %Lp "$1/$f" 2>/dev/null || stat -c %a "$1/$f" 2>/dev/null || echo tidak-ada)
		[ "$m" = 600 ] || { echo "$f $m"; return 1; }
	done
}

# shellcheck disable=SC2329 # called by the EXIT trap
tutup() {
	local h
	h=$(bx bpt.perangkat._uji_bersihkan --args "['$PER']") || true
	case "$h" in
		bersih*) ;;
		*) echo "Peringatan: _uji_bersihkan gagal: $h (lihat $S/bench.log)" >&2 ;;
	esac
	rm -f "$S"/pc_*/* "$S"/kode_* "$S"/hdr_* "$S"/badan "$S"/b1 "$S"/b2 "$S"/sert_lama
	rmdir "$S"/pc_* 2>/dev/null || true
	if [ "$GAGAL" = 0 ] && [ "$SELESAI" = 1 ]; then
		rm -f "$S/bench.log"
		rmdir "$S" 2>/dev/null || true
	fi
}
trap tutup EXIT

LAPOR='{"antrian": 0, "tertua": null, "versi_agen": "1.0.0", "karantina": 0}'
M=$U/api/method

# --- siapkan: the run's device config on the cloud, after a stale run's leftovers are gone ---
bx bpt.perangkat._uji_bersihkan --args "['$PER']" >/dev/null || true
hasil=$(bx bpt.perangkat._uji_siapkan --args "['$PER']") || true
if [ "$hasil" = siap ]; then ok "siapkan"; else gagal "siapkan: $hasil (lihat $S/bench.log)"; exit 1; fi
# the bench caches site config up to 60 s: wait until aktivasi gets past the gate and the CA (417 on an empty body)
jalan pc siap --url "$U" --ca "$CA" --tunggu 90
[ "$KELUAR" = 0 ] && ok "siap: $KELUARAN" || { gagal "siap: $KELUARAN"; exit 1; }

# --- mesin: a Mesin code, aktivasi, the six files ---
PLM=$(bx bpt.perangkat._uji_tambah --args "['SMD', 'Mesin', '$S/kode_m']")
jalan aktivasi --jenis Mesin --kode-file "$S/kode_m" --dir "$S/pc_m"
if [ "$KELUAR" = 0 ] && [ "$KELUARAN" = "aktif $PLM Mesin" ]; then ok "mesin: $KELUARAN"; else gagal "mesin: $KELUAR $KELUARAN"; fi
if salah=$(mode600 "$S/pc_m"); then ok "mesin: enam berkas 0600"; else gagal "mesin: berkas bukan 0600: $salah"; fi

# --- replay: the same code again ---
jalan aktivasi --jenis Mesin --kode-file "$S/kode_m" --dir "$S/pc_m2"
case "$KELUAR $KELUARAN" in
	"1 gagal 403 Kode aktivasi tidak sah"*) ok "replay: $KELUARAN" ;;
	*) gagal "replay: $KELUAR $KELUARAN" ;;
esac

# --- balapan (Review Focus 1): one code, two activations at once: exactly one wins, one account ---
PLB=$(bx bpt.perangkat._uji_tambah --args "['SMD', 'Mesin', '$S/kode_b']")
sleep 22  # two aktivasi tokens of nginx's bucket
pc aktivasi --url "$U" --ca "$CA" --jenis Mesin --kode-file "$S/kode_b" --dir "$S/pc_b1" >"$S/b1" 2>&1 &
p1=$!
pc aktivasi --url "$U" --ca "$CA" --jenis Mesin --kode-file "$S/kode_b" --dir "$S/pc_b2" >"$S/b2" 2>&1 &
p2=$!
r1=0 r2=0
wait "$p1" || r1=$?
wait "$p2" || r2=$?
menang=$(cat "$S/b1" "$S/b2" | grep -c "^aktif $PLB Mesin$") || true
kalah=$(cat "$S/b1" "$S/b2" | grep -c '^gagal 403 ') || true
if [ "$((r1 + r2))" = 1 ] && [ "$menang" = 1 ] && [ "$kalah" = 1 ]; then
	ok "balapan: satu aktif, satu gagal 403"
else
	gagal "balapan: keluar $r1/$r2, aktif $menang, gagal-403 $kalah: $(head -1 "$S/b1") | $(head -1 "$S/b2")"
fi
plb=$(printf '%s' "$PLB" | tr '[:upper:]' '[:lower:]')
n=$(bx frappe.db.count --kwargs "{'dt': 'User', 'filters': {'name': ['like', '%-$plb@mesin.invalid']}}") || true
[ "$n" = 1 ] && ok "balapan: satu akun" || gagal "balapan: $n akun untuk $PLB"

# --- lapor ---
jalan pc lapor --url "$U" --ca "$CA" --dir "$S/pc_m"
case "$KELUAR $KELUARAN" in
	"0 perpanjang false waktu_server "*) ok "lapor: $KELUARAN" ;;
	*) gagal "lapor: $KELUAR $KELUARAN" ;;
esac

# --- perpanjang: 89+ days left, so 409; the new key is dropped and the current files stay ---
jalan pc perpanjang --url "$U" --ca "$CA" --dir "$S/pc_m"
sisa=$(find "$S/pc_m" -name '*.baru' | wc -l | tr -d ' ')
case "$KELUAR $KELUARAN $sisa" in
	"1 gagal 409 Belum waktunya perpanjang. 0") ok "perpanjang: ${KELUARAN}, tanpa *.baru" ;;
	*) gagal "perpanjang: $KELUAR $KELUARAN, $sisa berkas *.baru" ;;
esac

# --- perpanjang 200: the row's sertifikat_sampai moved 10 days ahead (inside the 30-day window); lapor says renew,
# the PC renews, swaps in the new leaf and key, and the next calls (lapor, kirim) present the new leaf ---
DEKAT=$(date -v+10d '+%Y-%m-%d %H:%M:%S' 2>/dev/null || date -d '+10 days' '+%Y-%m-%d %H:%M:%S')
bx frappe.db.set_value --args "['Perangkat Lokasi', '$PLM', 'sertifikat_sampai', '$DEKAT']" >/dev/null
jalan pc lapor --url "$U" --ca "$CA" --dir "$S/pc_m"
case "$KELUAR $KELUARAN" in
	"0 perpanjang true waktu_server "*) ok "perpanjang 200: lapor $KELUARAN" ;;
	*) gagal "perpanjang 200: lapor $KELUAR $KELUARAN" ;;
esac
cp "$S/pc_m/sertifikat.pem" "$S/sert_lama"
jalan pc perpanjang --url "$U" --ca "$CA" --dir "$S/pc_m"
sisa=$(find "$S/pc_m" -name '*.baru' | wc -l | tr -d ' ')
if [ "$KELUAR" = 0 ] && [ "${KELUARAN%% *}" = diperpanjang ] && [ "$sisa" = 0 ] && ! cmp -s "$S/sert_lama" "$S/pc_m/sertifikat.pem"; then
	ok "perpanjang 200: $KELUARAN, sertifikat baru, tanpa *.baru"
else
	gagal "perpanjang 200: $KELUAR $KELUARAN, $sisa berkas *.baru"
fi
if salah=$(mode600 "$S/pc_m"); then ok "perpanjang 200: enam berkas 0600"; else gagal "perpanjang 200: berkas bukan 0600: $salah"; fi
jalan pc lapor --url "$U" --ca "$CA" --dir "$S/pc_m"
case "$KELUAR $KELUARAN" in
	"0 perpanjang false waktu_server "*) ok "perpanjang 200: lapor dengan sertifikat baru" ;;
	*) gagal "perpanjang 200: lapor baru $KELUAR $KELUARAN" ;;
esac

# --- kirim: the machine path with the PC's own token and certificate ---
SEED=$(date +%s)
jalan mesin --kunci "$S/pc_m/token" --klien-cert "$S/pc_m/klien.pem" --klien-key "$S/pc_m/kunci.pem" --n 2 --seed "$SEED"
if [ "$KELUAR" = 0 ] && printf '%s' "$KELUARAN" | grep -q 'baru 2,'; then ok "kirim: baru 2"; else gagal "kirim: $KELUAR $KELUARAN"; fi

# --- spbe: a SPBE PC on a test SPBE (made by _uji_tambah, removed by _uji_bersihkan) stores a batch through
# spbe.kirim (baru, then sudah on the resend), gets 417 for an empty batch, and is refused mesin.kirim ---
PLS=$(bx bpt.perangkat._uji_tambah --args "['UJI-SPBE', 'SPBE', '$S/kode_s']")
jalan aktivasi --jenis SPBE --kode-file "$S/kode_s" --dir "$S/pc_s"
if [ "$KELUAR" = 0 ] && [ "$KELUARAN" = "aktif $PLS SPBE" ]; then ok "spbe: $KELUARAN"; else gagal "spbe: $KELUAR $KELUARAN"; fi
kepala "$S/pc_s" "$S/hdr_s"
kepala "$S/pc_m" "$S/hdr_m"
SERT_S=(--cert "$S/pc_s/klien.pem" --key "$S/pc_s/kunci.pem")
EID=$(uuidgen | tr '[:upper:]' '[:lower:]')
RID=$(uuidgen | tr '[:upper:]' '[:lower:]')
T=$(date -u +%Y-%m-%dT%H:%M:%SZ)
BATCH='{"versi": 1, "kejadian": [{"event_id": "'$EID'", "seq": 1, "jenis": "perusahaan", "data": {"id": "'$RID'",
 "created_at": "'$T'", "updated_at": "'$T'", "code": "TRP-UJI", "name": "PT Uji Perangkat & Co", "kind": "TRANSPORTER"}}]}'
minta -X POST -H @"$S/hdr_s" -H 'Content-Type: application/json' "${SERT_S[@]}" -d "$BATCH" "$M/bpt.spbe.kirim"
if [ "$KODE" = 200 ] && grep -q '"hasil": *"baru"' "$S/badan"; then ok "spbe: spbe.kirim 200 baru"; else gagal "spbe: spbe.kirim $KODE $(head -c 300 "$S/badan")"; fi
minta -X POST -H @"$S/hdr_s" -H 'Content-Type: application/json' "${SERT_S[@]}" -d "$BATCH" "$M/bpt.spbe.kirim"
if [ "$KODE" = 200 ] && grep -q '"hasil": *"sudah"' "$S/badan"; then ok "spbe: kirim ulang sudah"; else gagal "spbe: kirim ulang $KODE"; fi
minta -X POST -H @"$S/hdr_s" -H 'Content-Type: application/json' "${SERT_S[@]}" -d '{"versi": 1, "kejadian": []}' "$M/bpt.spbe.kirim"
if [ "$KODE" = 417 ] && grep -q 'Parameter tidak valid' "$S/badan"; then ok "spbe: kosong 417"; else gagal "spbe: kosong $KODE"; fi
minta -X POST -H @"$S/hdr_s" -H 'Content-Type: application/json' "${SERT_S[@]}" -d '{"versi": 1, "retest": []}' "$M/bpt.mesin.kirim"
[ "$KODE" = 403 ] && ok "spbe: mesin.kirim 403" || gagal "spbe: mesin.kirim $KODE"

# --- silang: the Mesin PC's token with the SPBE PC's certificate ---
minta -X POST -H @"$S/hdr_m" -H 'Content-Type: application/json' "${SERT_S[@]}" -d "$LAPOR" "$M/bpt.perangkat.lapor"
id=$(grep -o 'Ditolak\. ID [0-9a-f]\{16\}' "$S/badan" | head -1 | sed 's/.* //') || true
sebab=""
if [ -n "$id" ]; then
	sebab=$(cat "$B/sites/$SITUS/logs/bpt.replikasi.log"* 2>/dev/null | grep "$id" | grep -o '"hasil":"[^"]*"' | head -1) || true
fi
if [ "$KODE" = 403 ] && [ "$sebab" = '"hasil":"tolak:perangkat:sidik"' ]; then
	ok "silang: 403 perangkat:sidik"
else
	gagal "silang: $KODE ${sebab:-tanpa baris audit}"
fi

# --- tanpa cert: nginx refuses a cert path without a client certificate ---
minta -X POST -H @"$S/hdr_m" -H 'Content-Type: application/json' -d "$LAPOR" "$M/bpt.perangkat.lapor"
[ "$KODE" = 403 ] && ok "tanpa cert: 403" || gagal "tanpa cert: $KODE"

# --- jenis lain: a Mesin code installed as SPBE is refused and stays usable for Mesin ---
PLJ=$(bx bpt.perangkat._uji_tambah --args "['SMD', 'Mesin', '$S/kode_j']")
jalan aktivasi --jenis SPBE --kode-file "$S/kode_j" --dir "$S/pc_j1"
case "$KELUAR $KELUARAN" in
	"1 gagal 403 "*) ok "jenis lain: SPBE $KELUARAN" ;;
	*) gagal "jenis lain: SPBE $KELUAR $KELUARAN" ;;
esac
jalan aktivasi --jenis Mesin --kode-file "$S/kode_j" --dir "$S/pc_j2"
if [ "$KELUAR" = 0 ] && [ "$KELUARAN" = "aktif $PLJ Mesin" ]; then ok "jenis lain: Mesin $KELUARAN"; else gagal "jenis lain: Mesin $KELUAR $KELUARAN"; fi

# --- cabut: our office revokes the Mesin PC; its still-valid certificate and token stop at once ---
bx bpt.perangkat.cabut --kwargs "{'nama': '$PLM'}" >/dev/null
status=$(bx frappe.db.get_value --args "['Perangkat Lokasi', '$PLM', 'status']")
[ "$status" = Dicabut ] && ok "cabut: $PLM Dicabut" || gagal "cabut: status $status"
jalan pc lapor --url "$U" --ca "$CA" --dir "$S/pc_m"
case "$KELUAR $KELUARAN" in
	"1 gagal 401"* | "1 gagal 403"*) ok "cabut: lapor ${KELUARAN%% Ditolak*}" ;;
	*) gagal "cabut: lapor $KELUAR $KELUARAN" ;;
esac
jalan mesin --kunci "$S/pc_m/token" --klien-cert "$S/pc_m/klien.pem" --klien-key "$S/pc_m/kunci.pem" --n 1 --seed "$SEED"
[ "$KELUAR" = 1 ] && ok "cabut: mesin_tiruan keluar 1" || gagal "cabut: mesin_tiruan keluar $KELUAR"

# --- bersihkan ---
hasil=$(bx bpt.perangkat._uji_bersihkan --args "['$PER']") || true
case "$hasil" in
	bersih*) ok "bersihkan: $hasil" ;;
	*) gagal "bersihkan: $hasil" ;;
esac
SELESAI=1

if [ "$GAGAL" = 0 ]; then
	echo "uji_perangkat: semua lulus"
	exit 0
fi
echo "uji_perangkat: $GAGAL gagal"
exit 1
