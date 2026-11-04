#!/usr/bin/env bash
# bpt on your own computer (README.md "Make commands"); the Makefile's up, down, update and dev call this:
#
#   tools/lokal.sh up       bpt the way the demo runs it, in Docker: the image of deploy/Containerfile, built from this
#                           repo (uncommitted changes included), run with the demo's deploy/droplet/docker-compose.yml,
#                           with the sample data (DATA CONTOH) and the demo logins. The first run sets everything up
#                           (30-60 min, most of it the image build and seed_demo); later runs only start the containers
#                           (and make the demo logins again when .local/akun-demo.txt is gone).
#   tools/lokal.sh down     stops the containers; the data stays in the Docker volumes.
#   tools/lokal.sh update   after a git pull: rebuilds the image from this repo and migrates; the data stays.
#   tools/lokal.sh dev      for coding: the bench (BPT_BENCH, default ../bpt-bench beside this repo): its MariaDB
#                           container (when the bench has a docker-compose.yml), what an earlier bench start left
#                           running stopped, then bench start (Ctrl+C stops it). Its output also goes to the bench's
#                           logs/bench-start.log (this run only, mode 600, without Werkzeug's debugger PIN), which
#                           tools/desk_crawl.mjs reads.
#   tools/lokal.sh sisa     lists what dev would stop (PID, parent, command line); stops nothing.
#
# The Docker stack keeps its files in .local/ (ignored by git and by the image build):
#   .env            BPT_IMAGE, SITE, MARIADB_ROOT_PASSWORD, ADMIN_PASSWORD: generated once, mode 600, never shown
#   akun-demo.txt   the logins, mode 600: Administrator (its password is ADMIN_PASSWORD) and the demo's three
#                   @example.test users (deploy/droplet/akun_demo.py). Delete it and run make up again for new
#                   passwords of the three; Administrator keeps its own.
#   siap            the first setup ran to the end; afterwards up only starts the containers
#
# The passwords never reach a command line, here or in the container (on a Linux host `ps` shows a container's
# arguments): the steps that need them read them from the tools container's environment (env_file .local/.env) in
# Python.
#
# The site is bpt-docker.localhost on http://bpt-docker.localhost:8090 (the demo compose's port; its frontend takes
# the site from the Host header). Not localhost: a browser keeps cookies per host, not per port, so localhost:8090
# would share its sign-in with erp-internal's localhost:8080 (the bench's bpt.localhost:8001 keeps its own). Compose
# project bpt-local, never the droplet's `bpt`. Mode tunggal, like the demo: never make setup-cloud/setup-onprem on it.
#
# SC2016: the bench scripts are single-quoted on purpose (pakai, below)
# shellcheck disable=SC2016
set -euo pipefail
cd "$(dirname "$0")/.."

LOKAL=.local
GAMBAR=bpt:local
SITUS=bpt-docker.localhost
PORT=8090
URL="http://$SITUS:$PORT"
COMPOSE=(docker compose -p bpt-local --project-directory "$LOKAL" -f deploy/droplet/docker-compose.yml)

gagal() { echo "gagal: $*" >&2; exit 1; }
langkah() { printf '\n== %s\n' "$*"; }

# One bench command in the image's tools container; the caller single-quotes it, so SITE and URL expand inside the
# container (SITE comes from its env_file, .local/.env).
pakai() { "${COMPOSE[@]}" run --rm -T -e URL="$URL" tools bash -c "$1"; }
# The Python on stdin, in the image's env, from sites/
py() { "${COMPOSE[@]}" run --rm -T tools bash -c 'cd sites && ../env/bin/python -'; }

docker_siap() {
	command -v docker >/dev/null || gagal "docker tidak ada: pasang Docker Desktop dulu."
	docker compose version >/dev/null 2>&1 || gagal "docker compose tidak ada: perbarui Docker Desktop."
	docker info >/dev/null 2>&1 && return 0
	if [ "$(uname)" = Darwin ]; then
		echo "Membuka Docker Desktop..."
		open -a Docker
		for _ in $(seq 1 90); do
			docker info >/dev/null 2>&1 && return 0
			sleep 2
		done
	fi
	gagal "Docker tidak menjawab: nyalakan Docker Desktop, lalu coba lagi."
}

# Written once: the passwords in it belong to the database in the Docker volume.
env_lokal() {
	[ -f "$LOKAL/.env" ] && return 0
	command -v openssl >/dev/null || gagal "openssl tidak ada."
	mkdir -p "$LOKAL"
	(
		umask 077
		printf 'BPT_IMAGE=%s\nSITE=%s\nMARIADB_ROOT_PASSWORD=%s\nADMIN_PASSWORD=%s\n' \
			"$GAMBAR" "$SITUS" "$(openssl rand -hex 24)" "$(openssl rand -hex 12)" >"$LOKAL/.env"
	)
	echo "$LOKAL/.env dibuat (sandi acak, tidak ditampilkan)."
}

# The image from this repo as it is on disk; BUILD_INFO names the commit, +ubah when files differ from it.
bangun() {
	local sha
	sha=$(git rev-parse --short HEAD 2>/dev/null || echo lokal)
	[ -z "$(git status --porcelain 2>/dev/null)" ] || sha="$sha+ubah"
	langkah "image $GAMBAR dari repo ini ($sha; pertama kali 15-30 menit)"
	docker build -f deploy/Containerfile --build-arg BPT_SHA="$sha" -t "$GAMBAR" .
	deploy/check_image.sh "$GAMBAR"
}

# MariaDB and Redis, then common_site_config.json (the configurator runs once and exits; the bench commands need it)
db() {
	"${COMPOSE[@]}" up -d --wait mariadb redis-cache redis-queue
	"${COMPOSE[@]}" run --rm -T configurator >/dev/null
}

tunggu() {
	for _ in $(seq 1 60); do
		curl -fsS -H "Host: $SITUS" "http://127.0.0.1:$PORT/api/method/ping" 2>/dev/null | grep -q pong && return 0
		sleep 2
	done
	gagal "tidak ada jawaban di $URL dalam 2 menit: ${COMPOSE[*]} logs frontend backend"
}

selesai() {
	echo
	echo "Siap: buka $URL (Chrome, Edge atau Firefox: Safari tidak kenal *.localhost)."
	echo "Login: $LOKAL/akun-demo.txt (Administrator dan 3 akun demo). Matikan: make down."
}

# The demo logins (deploy/droplet/akun_demo.py on stdin), only when .local/akun-demo.txt is missing: written inside the
# container, then copied out through the pipe into a file that is 0600 from the start. Without the image's entrypoint,
# whose "Linking fresh assets" line would land in the file (it only relinks sites/assets, which this needs not).
akun_demo() {
	[ -s "$LOKAL/akun-demo.txt" ] && return 0
	langkah "login demo (deploy/droplet/akun_demo.py)"
	(
		umask 077
		"${COMPOSE[@]}" run --rm -T --entrypoint bash tools -c \
			'cd sites && ../env/bin/python - /tmp/akun-demo.txt >&2 && cat /tmp/akun-demo.txt' \
			<deploy/droplet/akun_demo.py >"$LOKAL/akun-demo.tmp"
	)
	mv "$LOKAL/akun-demo.tmp" "$LOKAL/akun-demo.txt"
}

# Every step skips what is done, so a run that stopped half way continues where it stopped.
siapkan() {
	env_lokal
	docker image inspect "$GAMBAR" >/dev/null 2>&1 || bangun
	langkah "database dan redis"
	db
	langkah "site $SITUS (new-site, erpnext)"
	# frappe.commands.site.new_site's own steps, from Python, so the root and Administrator passwords come from the
	# environment. A failed run is rolled back: the next one starts clean instead of skipping a half-made site.
	py <<'PY'
import os
import sys
import traceback

import frappe
from frappe.installer import _new_site
from frappe.utils import CallbackManager

site = os.environ["SITE"]
if os.path.exists(os.path.join(site, "site_config.json")):
	print("site sudah ada")
	sys.exit(0)
frappe.init(site, new_site=True)
batal = CallbackManager()
try:
	_new_site(
		None,
		site,
		db_root_username="root",
		db_root_password=os.environ["MARIADB_ROOT_PASSWORD"],
		admin_password=os.environ["ADMIN_PASSWORD"],
		install_apps=["erpnext"],
		rollback_callback=batal,
		mariadb_user_host_login_scope="%",
	)
except Exception:
	traceback.print_exc()
	batal.run()
	sys.exit(1)
PY
	langkah "wizard dalam Bahasa Indonesia (PT Sumedang Indah)"
	# .claude/skills/setup-bench section 3: in Indonesian, so the roots are "Semua Gudang" and "Semua Departemen",
	# which seed_demo expects. Administrator only, like the demo's site.
	py <<'PY'
import os
import frappe
from frappe.utils import nowdate

frappe.init(site=os.environ["SITE"], sites_path=".")
frappe.connect()
if frappe.is_setup_complete():
	print("wizard sudah selesai")
else:
	frappe.db.set_value("Language", "id", "enabled", 1)
	frappe.db.commit()
	frappe.local.lang = "id"
	from frappe.desk.page.setup_wizard.setup_wizard import setup_complete

	tahun = nowdate()[:4]
	setup_complete({
		"language": "Indonesia", "country": "Indonesia", "timezone": "Asia/Jakarta", "currency": "IDR",
		"company_name": "PT Sumedang Indah", "company_abbr": "SMD",
		"chart_of_accounts": "Indonesia - Chart of Accounts",
		"fy_start_date": f"{tahun}-01-01", "fy_end_date": f"{tahun}-12-31", "setup_demo": 0,
	})
	frappe.db.commit()
	print("wizard selesai")
frappe.destroy()
PY
	langkah "app bpt, migrate, host_name, penjadwal"
	pakai 'set -euo pipefail
		bench --site "$SITE" list-apps | grep "^bpt" >/dev/null || bench --site "$SITE" install-app bpt
		bench --site "$SITE" migrate
		bench --site "$SITE" set-config host_name "$URL"
		bench --site "$SITE" enable-scheduler'
	langkah "DATA CONTOH: seed_demo, 7 hari (sekitar 20 menit; BPT yang sudah berisi dilewati)"
	pakai 'bench --site "$SITE" execute bpt.setup.seed_demo'
	akun_demo
	pakai 'bench --site "$SITE" clear-cache'
	langkah "semua container"
	"${COMPOSE[@]}" up -d
	tunggu
	touch "$LOKAL/siap"
}

up() {
	docker_siap
	if [ -f "$LOKAL/siap" ]; then
		"${COMPOSE[@]}" up -d
		tunggu
		akun_demo
	else
		echo "Pertama kali: bpt dipasang di Docker dengan DATA CONTOH (30-60 menit)."
		siapkan
	fi
	selesai
}

down() {
	[ -f "$LOKAL/.env" ] || { echo "Belum pernah make up: tidak ada yang dimatikan."; return 0; }
	docker info >/dev/null 2>&1 || { echo "Docker tidak jalan: tidak ada yang dimatikan."; return 0; }
	"${COMPOSE[@]}" stop
}

# The new code over the same data: nothing serves or schedules while it migrates.
update() {
	docker_siap
	[ -f "$LOKAL/siap" ] || { up; return 0; }
	bangun
	langkah "migrate dengan image baru"
	"${COMPOSE[@]}" stop backend queue scheduler websocket frontend
	db
	pakai 'set -euo pipefail; bench --site "$SITE" migrate; bench --site "$SITE" clear-cache'
	langkah "semua container"
	"${COMPOSE[@]}" up -d
	tunggu
	selesai
}

folder_bench() {
	local bench=${BPT_BENCH:-}
	[ -n "$bench" ] || bench="$(cd .. && pwd -P)/bpt-bench"
	[ -d "$bench/sites" ] && [ -e "$bench/apps/bpt" ] ||
		gagal "tidak ada bench di $bench: buat dulu (.claude/skills/setup-bench), atau make dev BPT_BENCH=<folder bench>."
	(cd "$bench" && pwd -P)
}

# What an earlier bench start of this bench left running (a closed terminal, a crash), judged by working folder (inside
# the bench; their command lines don't name it) and by command: the Procfile's processes (honcho, Redis, bench serve,
# socketio, bench watch, bench schedule, the workers), and esbuild only once orphaned (bench watch gone). Never a bench
# command someone runs meanwhile (migrate, execute, console, build, a check), another bench's processes or a shell.
POLA_SISA='honcho start|redis-server|frappe\.utils\.bench_helper frappe (serve|watch|schedule|worker)( |$)|apps/frappe/socketio\.js|bench (worker|schedule)( |$)'
di_bench() { # pid bench: its working folder is in the bench
	local cwd
	cwd=$(lsof -a -p "$1" -d cwd -Fn 2>/dev/null | sed -n 's/^n//p')
	case "$cwd" in
		"$2" | "$2"/*) return 0 ;;
	esac
	return 1
}
sisa_bench() {
	local pid
	command -v lsof >/dev/null || return 0
	for pid in $(pgrep -f "$POLA_SISA" || true); do
		di_bench "$pid" "$1" && echo "$pid"
	done
	for pid in $(pgrep -f esbuild || true); do
		[ "$(ps -o ppid= -p "$pid" | tr -d ' ')" = 1 ] && di_bench "$pid" "$1" && echo "$pid"
	done
	return 0
}

sisa() {
	local bench pid
	bench=$(folder_bench)
	for pid in $(sisa_bench "$bench"); do
		ps -o pid=,ppid=,command= -p "$pid" || true
	done
}

dev() {
	local bench sisa
	bench=$(folder_bench)
	if [ -f "$bench/docker-compose.yml" ]; then
		docker_siap
		(cd "$bench" && docker compose up -d --wait)
	fi
	sisa=$(sisa_bench "$bench")
	if [ -n "$sisa" ]; then
		echo "Bench start sebelumnya masih jalan, dihentikan dulu (PID ${sisa//$'\n'/ })."
		# again each half second: an orphaned esbuild shows up once bench watch is gone
		for _ in $(seq 1 20); do
			# shellcheck disable=SC2086
			kill $sisa 2>/dev/null || true
			sleep 0.5
			sisa=$(sisa_bench "$bench")
			[ -z "$sisa" ] && break
		done
		# shellcheck disable=SC2086
		[ -z "$sisa" ] || kill -9 $sisa 2>/dev/null || true
	fi
	echo "bench start di $bench (http://bpt.localhost:8001; Ctrl+C untuk berhenti)"
	cd "$bench"
	# logs/bench-start.log holds this run only (tools/desk_crawl.mjs reads its tracebacks), mode 600, and never
	# Werkzeug's debugger PIN: with it and network reach to :8001, the dev server's /console runs Python as you
	: >logs/bench-start.log
	chmod 600 logs/bench-start.log
	bench start 2>&1 | tee >(grep --line-buffered -v "Debugger PIN" >>logs/bench-start.log)
}

case "${1:-}" in
	up) up ;;
	down) down ;;
	update) update ;;
	dev) dev ;;
	sisa) sisa ;;
	*) echo "usage: tools/lokal.sh up|down|update|dev|sisa (or make up, make down, make update, make dev)" >&2; exit 2 ;;
esac
