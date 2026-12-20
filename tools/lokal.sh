#!/usr/bin/env bash
# bpt on your own computer (README.md "Make commands"); the Makefile's setup, up, akun, down, update and dev call this:
#
#   tools/lokal.sh setup    the first time (Abel 2026-11-05, as erp-internal's first make up): asks whether the setup
#                           wizard is filled automatically or by hand in the browser, its company and abbreviation
#                           (filled in with PT Sumedang Indah / SMD, Abel 2026-11-06), and the accounts of each role
#                           (tools/tanya.sh: typed passwords), then sets bpt up the way the demo runs it, in Docker: the
#                           image of deploy/Containerfile, built from this repo (uncommitted changes included), run with
#                           the demo's deploy/droplet/docker-compose.yml (plus tools/compose.lokal.yml), with the sample data (DATA CONTOH), 30-60 min.
#                           A run that stopped continues (only the accounts are asked again); once done it says so.
#   tools/lokal.sh up       starts the containers of a set-up stack; without one it says to run make setup first.
#   tools/lokal.sh akun     the account questions again on a set-up stack: new accounts or new passwords.
#   tools/lokal.sh api-key  sets a third-party API key in the site config (KUNCI_API; asks which key, NAME=<key>
#                           skips the question), typed at a hidden prompt; no restart needed.
#   tools/lokal.sh api-keys lists those keys: set (last 4 characters) or empty.
#   tools/lokal.sh down     stops the containers; the data stays in the Docker volumes.
#   tools/lokal.sh update   after a git pull: rebuilds the image from this repo and migrates; the data stays.
#   tools/lokal.sh reseed   after an update that changed station layouts (setup.TATA): wipes the sample BPTs'
#                           records and stations and seeds DAYS days (default 7, ~20 min) on the new layouts with
#                           deploy/droplet/reseed-layout.sh; accounts, companies, Plant Floors, Alokasi and SPK stay.
#                           HAPUS_CONTOH=bpt-docker.localhost confirms it.
#   tools/lokal.sh dev      for coding: the bench (BPT_BENCH, default ../bpt-bench beside this repo): its MariaDB
#                           container (when the bench has a docker-compose.yml), what an earlier bench start left
#                           running stopped, then bench start (Ctrl+C stops it); after a new commit it also migrates
#                           bpt.localhost once bench start is up (logs/bpt-migrate.log). Its output also goes to the bench's
#                           logs/bench-start.log (this run only, mode 600, without Werkzeug's debugger PIN), which
#                           tools/desk_crawl.mjs reads.
#   tools/lokal.sh sisa     lists what dev would stop (PID, parent, command line); stops nothing.
#
# The Docker stack keeps its files in .local/ (ignored by git and by the image build):
#   .env            BPT_IMAGE, SITE, MARIADB_ROOT_PASSWORD, ADMIN_PASSWORD: generated once, mode 600, never shown.
#                   ADMIN_PASSWORD only serves new-site: it is removed once Administrator has its typed password.
#   wizard          WIZARD (otomatis or tangan), COMPANY, ABBR (no secret), sourced by a rerun so it does not ask
#                   again; a file with WIZARD only (before 2026-11-06) means PT Sumedang Indah / SMD
#   akun-siap       the typed accounts were made: a rerun of setup asks no more
#   siap            the first setup ran to the end; afterwards up only starts the containers
#   akun-demo.txt   only on a stack set up before make setup (2026-11-05): the random logins of the old first
#                   make up (deploy/droplet/akun_demo.py). Nothing writes it any more; make akun replaces them.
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
# shellcheck source=tools/tanya.sh
. tools/tanya.sh

LOKAL=.local
GAMBAR=bpt:local
SITUS=bpt-docker.localhost
PORT=8090
URL="http://$SITUS:$PORT"
export BPT_PORT=$PORT  # an exported BPT_PORT in the caller's shell must not move the local stack off 8090
COMPOSE=(docker compose -p bpt-local --project-directory "$LOKAL" -f deploy/droplet/docker-compose.yml -f tools/compose.lokal.yml)

gagal() { echo "gagal: $*" >&2; exit 1; }
langkah() { printf '\n== %s\n' "$*"; }

# One bench command in the image's tools container; the caller single-quotes it, so SITE and URL expand inside the
# container (SITE comes from its env_file, .local/.env).
pakai() { "${COMPOSE[@]}" run --rm -T -e URL="$URL" tools bash -c "$1"; }
# The Python on stdin, in the image's env, from sites/
# COMPANY and ABBR (the wizard's company, setup) go in by name: `-e NAME` hands over this shell's value
py() { "${COMPOSE[@]}" run --rm -T -e COMPANY -e ABBR tools bash -c 'cd sites && ../env/bin/python -'; }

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
	if [ -f "$LOKAL/akun-siap" ]; then
		echo "Login: Administrator atau akun yang diketik waktu make setup / make akun. Matikan: make down."
		echo "Asisten PERTA PAS butuh kunci Anthropic: make api-key (cek: make api-keys)."
	elif [ -s "$LOKAL/akun-demo.txt" ]; then
		echo "Login: $LOKAL/akun-demo.txt (stack lama; make akun untuk sandi sendiri). Matikan: make down."
	fi
}

belum_setup() {
	gagal "bpt belum di-setup di komputer ini: jalankan make setup dulu (wizard, akun tiap role, DATA CONTOH)."
}

# The typed accounts (tools/akun_lokal.py on stdin, BPT_AKUN from this shell's environment: `-e NAME` without a
# value hands the container the variable, never the value on a command line). $1: admin or semua.
buat_akun() {
	langkah "akun ($1)"
	BPT_AKUN=$BPT_AKUN "${COMPOSE[@]}" run --rm -T -e BPT_AKUN tools bash -c \
		"cd sites && ../env/bin/python - $1" <tools/akun_lokal.py
}

# Administrator now has its typed password: the generated one would only mislead.
lupakan_admin_env() {
	grep -q '^ADMIN_PASSWORD=' "$LOKAL/.env" || return 0
	sed -i.lama '/^ADMIN_PASSWORD=/d' "$LOKAL/.env"
	rm -f "$LOKAL/.env.lama"
	chmod 600 "$LOKAL/.env"
}

# The values of the setup wizard, the same as the automatic path (seed_demo needs the site in Indonesian).
cetak_wizard() {
	printf '     %-20s %s\n' \
		"Bahasa:" "Indonesia (wajib: DATA CONTOH gagal kalau bukan Bahasa Indonesia)" \
		"Negara:" "Indonesia" \
		"Zona waktu:" "Asia/Jakarta" \
		"Mata uang:" "IDR" \
		"Nama perusahaan:" "$COMPANY" \
		"Singkatan:" "$ABBR" \
		"Bagan akun:" "Indonesia - Chart of Accounts" \
		"Tahun buku:" "1 Januari sampai 31 Desember tahun ini"
}

wizard_selesai() {
	"${COMPOSE[@]}" exec -T backend bench --site "$SITUS" execute frappe.is_setup_complete 2>/dev/null | tail -1 | grep -qx true
}

# The wizard by hand: Indonesian offered, the stack up, the values printed, then wait here until it is done.
wizard_tangan() {
	py <<'PY'
import os
import frappe

frappe.init(site=os.environ["SITE"], sites_path=".")
frappe.connect()
# The wizard only offers enabled languages, and id is off on a new site
frappe.db.set_value("Language", "id", "enabled", 1)
frappe.db.commit()
frappe.destroy()
PY
	"${COMPOSE[@]}" up -d
	tunggu
	if ! wizard_selesai; then
		echo
		echo "Satu langkah manual: isi wizard di browser."
		echo "  1. Buka $URL (Chrome, Edge atau Firefox)"
		echo "  2. Login sebagai Administrator dengan sandi yang tadi diketik."
		echo "  3. Isi wizard dengan nilai ini:"
		cetak_wizard
		echo "     Akun di langkah \"buat akun\" boleh diisi apa saja: jadi akun tambahan dengan semua akses."
		echo
		echo "Menunggu wizard selesai (dicek tiap 10 detik). Ctrl+C untuk berhenti; make setup lagi melanjutkan."
		until wizard_selesai; do sleep 10; done
		echo
		echo "Wizard selesai. Jangan buka browser dulu: web dimatikan sebentar selama app bpt dipasang dan"
		echo "DATA CONTOH diisi (sekitar 20-30 menit). Tunggu sampai muncul \"Siap\" di bawah, baru login."
	fi
	# seed_demo names its companies' roots in Indonesian ("Semua Departemen"); a wizard in English made "All
	# Departments" and the seed fails half way, so check before going on.
	py <<'PY' || gagal "ulang dari nol: make down, docker compose -p bpt-local --project-directory .local -f deploy/droplet/docker-compose.yml -f tools/compose.lokal.yml down -v, hapus .local/, lalu make setup (README.md)."
import os
import sys
import frappe

frappe.init(site=os.environ["SITE"], sites_path=".")
frappe.connect()
salah = []
if frappe.db.get_single_value("System Settings", "language") != "id":
	salah.append("bahasanya bukan Indonesia")
if not frappe.db.exists("Company", os.environ["COMPANY"]):
	salah.append("tidak ada perusahaan " + os.environ["COMPANY"])
frappe.destroy()
if salah:
	print("Wizard diisi beda: " + "; ".join(salah) + ".", file=sys.stderr)
	sys.exit(1)
PY
	langkah "web dimatikan dulu (app bpt dipasang tanpa web jalan)"
	"${COMPOSE[@]}" stop backend queue scheduler websocket frontend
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
import secrets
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
		# Gone from .env once Administrator got its typed password (a stack whose volumes were removed): any
		# password does, the typed one replaces it right after
		admin_password=os.environ.get("ADMIN_PASSWORD") or secrets.token_hex(12),
		install_apps=["erpnext"],
		rollback_callback=batal,
		mariadb_user_host_login_scope="%",
	)
except Exception:
	traceback.print_exc()
	batal.run()
	sys.exit(1)
PY
	if [ ! -f "$LOKAL/akun-siap" ]; then
		# Before the wizard: a wizard filled by hand signs in as Administrator with the typed password
		buat_akun admin
		lupakan_admin_env
	fi
	if [ "$WIZARD" = tangan ]; then
		langkah "wizard di browser ($COMPANY)"
		wizard_tangan
	fi
	[ "$WIZARD" = tangan ] || langkah "wizard otomatis dalam Bahasa Indonesia ($COMPANY)"
	# .claude/skills/setup-bench section 3: in Indonesian, so the roots are "Semua Gudang" and "Semua Departemen",
	# which seed_demo expects. Administrator only, like the demo's site. After a wizard by hand: "sudah selesai".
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
		"company_name": os.environ["COMPANY"], "company_abbr": os.environ["ABBR"],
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
	if [ ! -f "$LOKAL/akun-siap" ]; then
		buat_akun semua
		touch "$LOKAL/akun-siap"
	fi
	BPT_AKUN=""
	pakai 'bench --site "$SITE" clear-cache'
	langkah "semua container"
	"${COMPOSE[@]}" up -d
	tunggu
	touch "$LOKAL/siap"
}

# The first time: the questions (all before the long part), then siapkan.
setup() {
	docker_siap
	if [ -f "$LOKAL/siap" ]; then
		echo "bpt sudah di-setup di komputer ini: make up untuk menyalakan, make akun untuk akun atau sandi baru."
		return 0
	fi
	perlu_terminal
	echo "Setup bpt di Docker dengan DATA CONTOH. Tiap pertanyaan punya saran di [kurung]: tekan Enter untuk memakainya."
	if [ -f "$LOKAL/wizard" ]; then
		# shellcheck source=/dev/null
		. "$LOKAL/wizard"
		# a file from before the company question (2026-11-06) has WIZARD only
		COMPANY=${COMPANY:-$SMD_NAMA}
		ABBR=${ABBR:-$SMD_KODE}
		echo "Wizard: $WIZARD, $COMPANY ($ABBR) (jawaban sebelumnya, $LOKAL/wizard)"
	else
		echo
		pilih_satu "Setup wizard (pengaturan awal perusahaan): diisi otomatis, atau isi sendiri di browser?" \
			"Otomatis" "Manual di browser (setup berhenti dan menunggu sampai wizard selesai)"
		if [ "$PILIHAN" = 1 ]; then WIZARD=otomatis; else WIZARD=tangan; fi
		echo
		tanya_perusahaan
		echo "  Nilai wizard:"
		cetak_wizard
		mkdir -p "$LOKAL"
		printf 'WIZARD=%q\nCOMPANY=%q\nABBR=%q\n' "$WIZARD" "$COMPANY" "$ABBR" >"$LOKAL/wizard"
	fi
	export COMPANY ABBR
	if [ ! -f "$LOKAL/akun-siap" ]; then
		tanya_akun
	fi
	echo
	echo "Mulai setup: pertama kali 30-60 menit (build image dan DATA CONTOH paling lama)."
	siapkan
	selesai
}

up() {
	[ -f "$LOKAL/siap" ] || belum_setup
	docker_siap
	"${COMPOSE[@]}" up -d
	tunggu
	selesai
}

# New accounts or new passwords on a set-up stack (the same questions as setup).
akun() {
	[ -f "$LOKAL/siap" ] || belum_setup
	docker_siap
	perlu_terminal
	tanya_akun
	db
	buat_akun semua
	BPT_AKUN=""
	lupakan_admin_env
	touch "$LOKAL/akun-siap"
	echo "Akun siap. Login di $URL."
}

# The site_config keys that hold a third-party API key (Abel 2026-11-06). Kept in the site's own site_config.json in
# the sites volume, not .local/.env: the app reads it through frappe.conf, which Frappe caches for 60 s per process,
# so a new key takes effect within a minute without a restart. Add a row here for the next one.
KUNCI_API=(anthropic_api_key gemini_api_key bpt_kamera_kunci bpt_openrouter_kunci bpt_telegram_token bpt_telegram_grup bpt_github_rilis_token)
KUNCI_API_KET=("Asisten PERTA PAS (Claude). Workspace key from platform.claude.com, scope Workspace, not Organization"
	"Suara Asisten (Gemini Live). Key from aistudio.google.com > Get API key, on a paid tier (the free tier may train on conversations)"
	"Pembaca kedua kamera (Claude). Kunci terpisah dari Asisten, workspace sendiri dengan batas belanja (bpt/baca_manual.py)"
	"Pembaca kedua kamera lewat OpenRouter (model berawalan vendor/ di Setelan Kamera). Key dari openrouter.ai dengan batas kredit"
	"Bot Telegram pembaca kamera. Token dari @BotFather (/newbot)"
	"ID grup Telegram tim pembaca kamera, angka negatif seperti -1001234567890"
	"Rilis spbe-gate untuk PC SPBE (bpt/rilis.py). Fine-grained token GitHub, Contents: Read, hanya repo rilis (bawaan delta-anugrah/perta-pas-rilis; bpt_rilis_repo menimpanya)")

# The Python on stdin, from sites/, with the environment variables named in $@ (`-e NAME` hands over this shell's
# value, never on a command line). In the running backend when the stack is up (about a second); otherwise a plain
# docker run of the image on the sites volume (about 10 s): site_config.json needs no database, and `compose run
# tools` took about 20 s (dependencies, entrypoint relinking the assets). The absolute python path keeps CPython's
# "Unexpected value in sys.prefix" warning away.
py_situs() {
	local e=(-e SITE) v bench=/home/frappe/frappe-bench
	for v in "$@"; do e+=(-e "$v"); done
	if [ -n "$("${COMPOSE[@]}" ps -q --status running backend 2>/dev/null)" ]; then
		SITE=$SITUS "${COMPOSE[@]}" exec -T "${e[@]}" backend bash -c "cd sites && $bench/env/bin/python -"
	else
		SITE=$SITUS docker run --rm -i "${e[@]}" -v bpt-local_sites:"$bench/sites" -w "$bench/sites" \
			--entrypoint "$bench/env/bin/python" "$GAMBAR" -
	fi
}

# The key's value never reaches a command line, here or in the container: it goes in as BPT_KUNCI and Python writes
# it. Without NAME= it asks which key (Abel 2026-11-06: NAME is optional).
api_key() {
	[ -f "$LOKAL/siap" ] || belum_setup
	docker_siap
	perlu_terminal
	local nama=${NAME:-} i ket=""
	if [ -z "$nama" ]; then
		local opsi=()
		for i in "${!KUNCI_API[@]}"; do opsi+=("${KUNCI_API[$i]}: ${KUNCI_API_KET[$i]}"); done
		pilih_satu "Kunci mana yang diisi atau diganti?" "${opsi[@]}"
		nama=${KUNCI_API[$((PILIHAN - 1))]}
	fi
	for i in "${!KUNCI_API[@]}"; do
		[ "${KUNCI_API[$i]}" = "$nama" ] && ket=${KUNCI_API_KET[$i]}
	done
	[ -n "$ket" ] || gagal "kunci $nama tidak dikenal. Pilihan: ${KUNCI_API[*]}. Kunci baru: tambahkan ke KUNCI_API di tools/lokal.sh (kodenya juga harus membacanya)."
	echo "$nama: $ket"
	local BPT_KUNCI=""
	read -rsp "Tempel kuncinya lalu Enter (tidak tampil di layar; kosong = batal): " BPT_KUNCI
	echo
	[ -n "$BPT_KUNCI" ] || { echo "Batal: tidak ada yang diubah."; return 0; }
	case "$BPT_KUNCI" in
		*[[:space:]]*) gagal "kuncinya berisi spasi: salin ulang dari console." ;;
	esac
	BPT_KUNCI=$BPT_KUNCI NAMA_KUNCI=$nama py_situs BPT_KUNCI NAMA_KUNCI <<'PY'
import os
import frappe
from frappe.installer import update_site_config

frappe.init(site=os.environ["SITE"], sites_path=".")
update_site_config(os.environ["NAMA_KUNCI"], os.environ["BPT_KUNCI"])
frappe.destroy()
PY
	BPT_KUNCI=""
	echo "$nama tersimpan. Dipakai paling lambat 1 menit lagi, tanpa restart. Cek: make api-keys"
}

# Which of KUNCI_API are set, with only the last 4 characters (enough to match the key in the console's list).
api_keys() {
	[ -f "$LOKAL/siap" ] || belum_setup
	docker_siap
	# Plain JSON, no frappe import: the list is all it needs
	NAMA_KUNCI="${KUNCI_API[*]}" py_situs NAMA_KUNCI <<'PY'
import json
import os

with open(os.path.join(os.environ["SITE"], "site_config.json")) as f:
	conf = json.load(f)
for nama in os.environ["NAMA_KUNCI"].split():
	nilai = conf.get(nama) or ""
	print(f"{nama:24} {'terisi (...' + nilai[-4:] + ')' if nilai else 'kosong'}")
PY
	echo "Isi atau ganti: make api-key"
}

down() {
	[ -f "$LOKAL/.env" ] || { echo "Belum pernah make setup: tidak ada yang dimatikan."; return 0; }
	docker info >/dev/null 2>&1 || { echo "Docker tidak jalan: tidak ada yang dimatikan."; return 0; }
	"${COMPOSE[@]}" stop
}

# The new code over the same data: nothing serves or schedules while it migrates.
update() {
	[ -f "$LOKAL/siap" ] || belum_setup
	docker_siap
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

# The sample data moved onto new station layouts (deploy/droplet/reseed-layout.sh, as on the demo droplet): accounts,
# companies, Plant Floors, Alokasi and SPK stay. Run make update first, so the image holds the new layouts.
reseed() {
	[ -f "$LOKAL/siap" ] || belum_setup
	docker_siap
	local akar
	akar=$(pwd -P)
	case "$akar" in *[[:space:]]*) gagal "folder repo berisi spasi: BPT_COMPOSE_ARGS dipisah per spasi." ;; esac
	HAPUS_CONTOH=${HAPUS_CONTOH:-} ENV_FILE="$akar/$LOKAL/.env" PORT=$PORT \
		BPT_COMPOSE_ARGS="-p bpt-local --project-directory $akar/$LOKAL -f $akar/deploy/droplet/docker-compose.yml -f $akar/tools/compose.lokal.yml" \
		deploy/droplet/reseed-layout.sh "${DAYS:-7}"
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

# A git pull changes the code, not the site: new icons, DocTypes and fields reach bpt.localhost only through migrate
# (Abel 2026-11-19: the Developer icon was missing after a pull). So dev migrates once per new commit of the checkout
# the bench serves, in the background once bench start is up (migrate needs its Redis). bench watch rebuilds the assets.
segarkan() {
	local bench=$1 sha lama tanda
	tanda="$bench/logs/bpt-migrate-terakhir"
	sha=$(git -C "$bench/apps/bpt" rev-parse HEAD 2>/dev/null) || return 0
	lama=$(cat "$tanda" 2>/dev/null || true)
	[ "$sha" = "$lama" ] && return 0
	for _ in $(seq 1 90); do
		curl -fsS -H "Host: bpt.localhost" http://127.0.0.1:8001/api/method/ping 2>/dev/null | grep -q pong && break
		sleep 2
	done
	echo "== Kode bpt berubah sejak migrate terakhir: migrate bpt.localhost (log: logs/bpt-migrate.log)"
	if (cd "$bench" && bench --site bpt.localhost migrate >logs/bpt-migrate.log 2>&1); then
		echo "$sha" >"$tanda"
		echo "== Migrate selesai: muat ulang browser."
	else
		echo "== Migrate gagal: lihat $bench/logs/bpt-migrate.log" >&2
	fi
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
	segarkan "$bench" &
	cd "$bench"
	# logs/bench-start.log holds this run only (tools/desk_crawl.mjs reads its tracebacks), mode 600, and never
	# Werkzeug's debugger PIN: with it and network reach to :8001, the dev server's /console runs Python as you
	: >logs/bench-start.log
	chmod 600 logs/bench-start.log
	bench start 2>&1 | tee >(grep --line-buffered -v "Debugger PIN" >>logs/bench-start.log)
}

case "${1:-}" in
	setup) setup ;;
	up) up ;;
	akun) akun ;;
	api-key) api_key ;;
	api-keys) api_keys ;;
	down) down ;;
	update) update ;;
	reseed) reseed ;;
	dev) dev ;;
	sisa) sisa ;;
	*) echo "usage: tools/lokal.sh setup|up|akun|api-key|api-keys|down|update|reseed|dev|sisa (or make setup, make up, make akun, make api-key, make api-keys, make down, make update, make reseed, make dev)" >&2; exit 2 ;;
esac
