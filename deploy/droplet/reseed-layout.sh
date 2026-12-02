#!/usr/bin/env bash
# Move the sample data onto new station layouts (a release that changes setup.TATA), keeping users, companies,
# Plant Floors, Alokasi and SPK (refresh-demo.sh would restore the base backup of 2026-11-08 and lose them):
# hapus_contoh.py wipes the sample BPTs' records and stations, seed_panjang.py seeds DAYS days on the new layouts,
# then the scope (peran.sinkron), the camera samples (kamera.isi_contoh), clear-cache and setup._check_seed.
#
# The demo droplet, as `deploy` in ~/bpt (unattended; HAPUS_CONTOH must be the site name, from .env):
#   HAPUS_CONTOH=<site> nohup setsid ./reseed-layout.sh 30 > reseed.log 2>&1 &
# This laptop's Docker stack: make reseed (tools/lokal.sh reseed sets BPT_COMPOSE_ARGS, ENV_FILE and PORT).
#
# The web stays up meanwhile (BPT Live is empty until the seed reaches each BPT); the scheduler and the queue are
# stopped during the run (MariaDB 11.8's snapshot isolation failed the seed with error 1020 when their jobs wrote
# meanwhile, 2026-11-18) and started again on any exit. Exit 0 only when every step passed. Environment:
#   HAPUS_CONTOH       required, equal to SITE: the confirmation (hapus_contoh.py checks it again)
#   PAKSA=1            start from 20:00 anyway (JAM fakes the hour for a test)
#   TANPA_HAPUS=1      skip the wipe: continue after a failed seed (seeded BPTs are skipped, the rest seeded)
#   PER_HARI           retests a day for a full-size sample BPT, passed to seed_panjang.py; default 1450 (a 2 GB droplet: 500)
#   BPT_COMPOSE_ARGS   extra `docker compose` arguments (project, files), split on spaces; default none
#   ENV_FILE           the compose .env holding SITE; default .env beside this script
#   PORT               the frontend's port on 127.0.0.1 for the final ping; default 8090
set -euo pipefail
HIER="$(cd "$(dirname "$0")" && pwd)"
cd "$HIER"
DAYS="${1:-30}"
ENV_FILE="${ENV_FILE:-$HIER/.env}"
PORT="${PORT:-8090}"
read -ra ARGS <<<"${BPT_COMPOSE_ARGS:-}"

log() { echo "$(date +%T) $*"; }
gagal() { log "GAGAL: $*" >&2; exit 1; }
# ${ARGS[@]+...}: an empty array is "unbound" under set -u in bash before 4.4 (macOS's 3.2)
dc() { docker compose ${ARGS[@]+"${ARGS[@]}"} "$@"; }
tools() { dc run --rm -T -e HAPUS_CONTOH -v "$HIER:/out:ro" "$@"; }

case "$DAYS" in '' | *[!0-9]*) echo "Jumlah hari harus angka, contoh: ./reseed-layout.sh 30" >&2; exit 2 ;; esac
[ -f "$ENV_FILE" ] || { echo "Berkas $ENV_FILE tidak ada." >&2; exit 2; }
SITE="$(sed -n 's/^SITE=//p' "$ENV_FILE")"
[ -n "$SITE" ] || { echo "SITE tidak ada di $ENV_FILE." >&2; exit 2; }
if [ "${HAPUS_CONTOH:-}" != "$SITE" ]; then
	echo "Skrip ini menghapus semua data contoh (retest, tabung, stok, DO, stasiun) di $SITE lalu mengisinya lagi." >&2
	echo "Untuk melanjutkan, jalankan lagi dengan HAPUS_CONTOH=$SITE." >&2
	exit 2
fi
export HAPUS_CONTOH
# Each BPT's data ends on the day the seed reaches it: a run crossing midnight leaves the first BPTs a day behind.
JAM="${JAM:-$(date +%H)}"
if [ "${PAKSA:-0}" != 1 ] && [ "$((10#$JAM))" -ge 20 ]; then
	echo "Mulai sebelum 20:00 supaya semua BPT berakhir di hari yang sama (atau PAKSA=1)." >&2
	exit 2
fi

log "mulai: $SITE, $DAYS hari"
# On every exit, failures included. Not `start`: it refuses once the one-shot configurator was removed (smagri's README:
# rm -f configurator after every up), which left them Exited for 8 hours on the droplet (2026-11-18). --no-deps creates
# no configurator. It is removed only where sawit's monitor alerts on any Exited container (smagri, /opt/monitor).
nyalakan() {
	local kode=$? jalan
	dc up -d --no-deps scheduler queue >/dev/null 2>&1 || true
	[ ! -d /opt/monitor ] || dc rm -f configurator >/dev/null 2>&1 || true
	jalan="$(dc ps --status running --services 2>/dev/null || true)"
	if grep -qx scheduler <<<"$jalan" && grep -qx queue <<<"$jalan"; then
		log "scheduler dan queue berjalan lagi"
	else
		log "GAGAL: scheduler atau queue tidak berjalan. Jalankan: docker compose up -d --no-deps scheduler queue" >&2
		[ "$kode" != 0 ] || kode=1
	fi
	exit "$kode"
}
trap nyalakan EXIT
log "scheduler dan queue dihentikan selama proses"
dc stop scheduler queue >/dev/null

if [ "${TANPA_HAPUS:-0}" = 1 ]; then
	# after a failed seed: the BPTs already seeded are skipped (_seed_situs), the rest continue
	log "TANPA_HAPUS=1: data contoh tidak dihapus, seed melanjutkan BPT yang belum terisi"
else
	log "hapus data contoh"
	tools tools bash -c "cd sites && ../env/bin/python /out/hapus_contoh.py" || gagal "hapus_contoh gagal: tidak ada yang dihapus (satu transaksi)"
fi

# A MariaDB that has run a while keeps its memory near the 400 MB cap, and the seed's bulk inserts then got mariadbd
# killed: twice on the laptop, from 320 MB, while a seed on a freshly started one (180 MB) peaked at 320 MB and passed
# (2026-11-18). Restart it first; the web loses the database for a few seconds.
log "MariaDB dimulai ulang supaya memorinya segar untuk seed"
dc restart mariadb >/dev/null || gagal "MariaDB gagal dimulai ulang"
dc up -d --no-deps --wait mariadb >/dev/null || gagal "MariaDB tidak sehat setelah dimulai ulang"

log "isi data contoh $DAYS hari (seed_panjang.py)"
tools --name bpt-seed tools bash -c "cd sites && ../env/bin/python /out/seed_panjang.py $DAYS ${PER_HARI:-1450}" &
pid=$!
if command -v free >/dev/null; then
	# the droplet shares its RAM with other stacks: stop the seed before the kernel kills something else
	while kill -0 "$pid" 2>/dev/null; do
		a="$(free -m | awk '/Mem/{print $7}')"
		echo "$(date +%T) avail=${a}MB" >>"$HIER/ram-reseed.log"
		if [ "$a" -lt 300 ]; then
			log "RAM tersedia di bawah 300 MB: seed dihentikan"
			docker stop bpt-seed >/dev/null || true
		fi
		sleep 15
	done
fi
seed=0
wait "$pid" || seed=$?
# SC2016 below: single-quoted on purpose, SITE expands inside the container
if [ "$seed" != 0 ]; then
	# the scope and the cache still, for the stations made so far; not the camera samples: their 5 retests on a BPT
	# not seeded yet would make the TANPA_HAPUS rerun skip that BPT as "retests already seeded" (2026-11-18)
	log "seed gagal (exit $seed): izin akses dan cache tetap dirapikan"
	# shellcheck disable=SC2016
	tools tools bash -c 'set -euo pipefail
		bench --site "$SITE" execute bpt.peran.sinkron
		bench --site "$SITE" clear-cache' || log "peran.sinkron atau clear-cache gagal juga"
	gagal "seed gagal (exit $seed): data contoh belum lengkap, lanjutkan dengan TANPA_HAPUS=1"
fi
log "izin akses (peran.sinkron), foto kamera contoh, clear-cache, cek data contoh"
# no pipe after _check_seed: a failure must reach the exit code
# shellcheck disable=SC2016
tools tools bash -c 'set -euo pipefail
	bench --site "$SITE" execute bpt.peran.sinkron
	bench --site "$SITE" execute bpt.kamera.isi_contoh >/dev/null
	bench --site "$SITE" clear-cache
	bench --site "$SITE" execute bpt.setup._check_seed' || gagal "langkah penutup atau _check_seed gagal"

jawab="$(curl -s --max-time 15 -H "Host: $SITE" "http://127.0.0.1:$PORT/api/method/ping" || true)"
log "ping: $jawab"
case "$jawab" in *pong*) ;; *) gagal "situs tidak menjawab ping di 127.0.0.1:$PORT" ;; esac
log "selesai"
