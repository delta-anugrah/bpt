#!/usr/bin/env bash
# Fresh sample data for the demo day, run as `deploy` in ~/bpt (unattended, e.g. at 04:30 the morning of the demo):
# the base backup (dasar/, before any sample data) is restored and migrated, seed_demo's steps run for DAYS days ending today (seed_panjang.py, committed per site), the demo
# logins are recreated (akun_demo.py → akun-demo.txt), and bpt comes back up. If the long seed fails, it falls back
# to 7 days, so the demo never starts empty. Sawit's apps are not touched; a RAM guard stops the seed below 300 MB.
#   ./refresh-demo.sh 30 > refresh.log 2>&1
set -uo pipefail
cd "$(dirname "$0")"
DAYS="${1:-30}"
# retests a day for a full-size sample BPT: 1450 (seed_demo's); a 2 GB demo droplet takes 500 (VM test 2026-12-02)
PER_HARI="${PER_HARI:-1450}"
# The seed ends each BPT's data on the day it seeds that BPT: a run crossing midnight (~2.5 h for 33 BPTs; about 5 h for 121 since 2026-12-09) left the
# first BPTs a day behind the rest (SMD, 2026-11-09). JAM fakes the hour for a test; PAKSA=1 overrides.
JAM="${JAM:-$(date +%H)}"
if [ "${PAKSA:-0}" != 1 ] && [ "$((10#$JAM))" -ge 15 ]; then
	echo "Mulai sebelum 15:00 (atau lewat tengah malam) supaya semua BPT berakhir di hari yang sama (atau PAKSA=1)." >&2
	exit 2
fi
DUMP="$(ls -1t dasar/*-database.sql.gz | head -1)"
log() { echo "$(date +%T) $*"; }
tools() { docker compose run --rm -T -v "$PWD/dasar:/dasar:ro" -v "$PWD:/out" "$@"; }

seed() {
	log "restore $DUMP"
	# then migrate: dasar/ predates the image's newer versions (a new DocType, field or role), which the seed needs
	tools tools bash -c "bench --site \"\$SITE\" restore /dasar/$(basename "$DUMP") --db-root-password \"\$MARIADB_ROOT_PASSWORD\" --force && bench --site \"\$SITE\" migrate" || return 1
	log "seed_demo days=$1"
	tools --name bpt-seed tools bash -c "cd sites && ../env/bin/python /out/seed_panjang.py $1 $PER_HARI" &
	local pid=$!
	while kill -0 "$pid" 2>/dev/null; do
		a=$(free -m | awk '/Mem/{print $7}')
		echo "$(date +%T) avail=${a}MB $(docker stats --no-stream --format '{{.Name}}={{.MemUsage}}' bpt-seed bpt-mariadb-1 2>/dev/null | cut -d/ -f1 | tr '\n' ' ')" >> ram-refresh.log
		if [ "$a" -lt 300 ]; then log "RAM < 300 MB: seed stopped"; docker stop bpt-seed >/dev/null; fi
		sleep 15
	done
	wait "$pid"
}

log "start, days=$DAYS"
docker compose rm -sf backend queue scheduler websocket frontend >/dev/null 2>&1

if ! seed "$DAYS"; then
	log "seed $DAYS days failed, falling back to 7"
	seed 7 || log "seed 7 days failed too"
fi

log "demo logins"
tools tools bash -c "cd sites && ../env/bin/python /out/akun_demo.py /out/akun-demo.txt" && chmod 600 akun-demo.txt
tools tools bash -c 'bench --site "$SITE" clear-cache'

docker compose up -d >/dev/null 2>&1
sleep 30
# only where sawit's monitor alerts on an Exited container (smagri); elsewhere `docker compose start` needs it
[ ! -d /opt/monitor ] || docker compose rm -f configurator >/dev/null 2>&1
log "ping: $(curl -s --max-time 15 -H 'Host: demo-bpt.smagri.id' http://127.0.0.1:8090/api/method/ping)"
log "done"
