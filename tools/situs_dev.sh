#!/usr/bin/env bash
# Local development only (Abel 2026-11-29): make or drop a *.localhost site on the bench's pinned MariaDB container
# without typing its root password. The password comes from the bench folder's chmod 600 .env (MARIADB_ROOT_PASSWORD,
# written by /setup-bench) and goes to bench as --db-root-password, so `ps` shows it while the command runs: a dev
# machine only. Never on a server: a server's sites are real domains and its bench has no such .env.
#
#   tools/situs_dev.sh buat  <name>.localhost   new site with erpnext (bench asks Administrator's password); then the
#                                               wizard, bpt and bpt_mode as in /setup-bench section 6
#   tools/situs_dev.sh hapus <name>.localhost   drop-site after typing the name again (Frappe backs it up first and
#                                               moves it under the bench's archived/sites)
#
# Refused: a name not ending in .localhost, bpt.localhost for hapus (the main dev site), a bench .env without the
# password or readable by group or others, a site whose database is not 127.0.0.1:3307. Env: BPT_BENCH (the bench,
# default the folder beside this repo, as make dev). Claude never runs it (CLAUDE.md Rules; .claude/settings.json
# denies the bench commands it wraps).
set -euo pipefail

gagal() { echo "situs_dev: $*" >&2; exit 1; }

aksi=${1:-}
situs=${2:-}
[[ $aksi == buat || $aksi == hapus ]] && [[ -n $situs ]] || gagal "pemakaian: tools/situs_dev.sh buat|hapus <nama>.localhost"
[[ $situs =~ ^[a-z0-9][a-z0-9-]*\.localhost$ ]] || gagal "hanya situs lokal *.localhost (huruf kecil, angka, tanda minus): $situs"
[[ $aksi == hapus && $situs == bpt.localhost ]] && gagal "bpt.localhost adalah situs dev utama dan tidak dihapus lewat skrip ini."

repo=$(cd "$(dirname "$0")/.." && pwd)
bench=${BPT_BENCH:-$(dirname "$repo")/bpt-bench}
[[ -d $bench/sites ]] || gagal "folder bench tidak ditemukan: $bench (atur BPT_BENCH)"

env_file=$bench/.env
[[ -f $env_file ]] || gagal "$env_file tidak ada: skrip ini hanya untuk bench lokal dengan MariaDB terpasang lewat /setup-bench."
# GNU first: on Linux `stat -f` is filesystem status and would succeed with junk
izin=$(stat -c %a "$env_file" 2>/dev/null || stat -f %Lp "$env_file")
[[ $izin == 600 || $izin == 400 ]] || gagal "$env_file harus chmod 600 (sekarang $izin)."
sandi=$(grep -E '^MARIADB_ROOT_PASSWORD=' "$env_file" | head -1 | cut -d= -f2-)
[[ -n $sandi ]] || gagal "MARIADB_ROOT_PASSWORD kosong di $env_file."

cd "$bench"
if [[ $aksi == buat ]]; then
	[[ -e sites/$situs ]] && gagal "situs $situs sudah ada."
	bench new-site "$situs" --db-host 127.0.0.1 --db-port 3307 --db-root-username root \
		--db-root-password "$sandi" --mariadb-user-host-login-scope='%' --install-app erpnext
	echo "Situs $situs selesai dibuat. Langkah berikutnya: wizard, install bpt dan bpt_mode (/setup-bench bagian 6)."
	exit 0
fi

[[ -d sites/$situs ]] || gagal "situs $situs tidak ada."
host=$(grep -o '"db_host": *"[^"]*"' "sites/$situs/site_config.json" | cut -d'"' -f4 || true)
port=$(grep -o '"db_port": *[0-9]*' "sites/$situs/site_config.json" | grep -o '[0-9]*$' || true)
[[ -z $host || $host == 127.0.0.1 ]] && [[ -z $port || $port == 3307 ]] ||
	gagal "database $situs bukan 127.0.0.1:3307 (${host:-?}:${port:-?}): tidak dihapus."
read -r -p "Ketik ulang nama situs untuk menghapus $situs: " ulang
[[ $ulang == "$situs" ]] || gagal "nama tidak cocok, tidak ada yang dihapus."
bench drop-site "$situs" --db-root-username root --db-root-password "$sandi"
echo "Situs $situs dihapus (cadangan di archived/sites)."
