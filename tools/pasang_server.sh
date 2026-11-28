#!/bin/bash
# First-time setup of a server, from the bench only: `make setup-cloud` / `make setup-onprem` call this (see the
# Makefile and docs/deploy-prep.md). The Python side is bpt/pasang.py; this script is only the plumbing around it.
#
#   tools/pasang_server.sh cloud|onprem        all input is in environment variables (the Makefile exports them)
#
# From a terminal a bare `make setup-cloud` / `make setup-onprem` asks for each missing one (site, developer, Admin
# Pertamina or the owners CSV, replication later, scheduler, the bench folder if the default is missing), shows a
# summary and waits for "y". Without a terminal nothing is asked: a missing required one is refused (exit 2).
#
# Variables:
#   SITE            the site (required; bpt.localhost is refused)
#   DEV_EMAIL       the developer's System Manager account (required)
#   PEMILIK         cloud: CSV of owners, header `company,bpt,email[,nama]`, `#` lines skipped (deploy/pemilik.contoh.csv).
#                   Optional: a fresh cloud has no BPT yet, so the first run may skip it and say so. Read on the host.
#   REPLIKASI_EMAIL cloud: the replication user's address (default replikasi@<site>)
#   TOKEN_KE        cloud: where its API token is written (default <site>/private/bpt_replikasi.token, 0600)
#   ADMIN_EMAIL     on-prem: the first Admin Pertamina (required). Cloud: optional (never asked); when given, the
#                   cloud's first Admin Pertamina, its Setelan Akses `login` switched on (Pertamina's and MOR's stay off
#                   until a System Manager switches them); its temporary password goes where the other secrets go
#   SALINAN_URL SALINAN_TOKEN SALINAN_SERTIFIKAT SALINAN_KUNCI SALINAN_CA SALINAN_PROXY
#                   on-prem: the replication client's site config (bpt_salinan_url, _token_file, _sertifikat,
#                   _kunci_privat, _ca, _proxy). One not given keeps its value.
#   SALINAN_NANTI=1 on-prem: the client config may be incomplete (P4 not ready); reported as "belum", not a failure
#   SANDI_KE        a file for the secrets (temporary passwords, OTP keys), created 0600 and appended to.
#                   Without it the secrets go to the terminal, and only when stdout is one (a piped run is refused
#                   before anything is written). The terminal is judged on the HOST (`[ -t 1 ]`, passed as `layar`):
#                   `docker compose exec` makes its own pty, so inside the container a piped run would look like a
#                   terminal. In Docker with no host terminal (a pipe, `exec -T`, CI) SANDI_KE is therefore required.
#                   A relative SANDI_KE or TOKEN_KE becomes absolute from your current folder (bench would resolve it
#                   from sites/); with a BENCH_CMD other than `bench` it is refused: give a path inside the container.
#   JADWAL          0 = leave the scheduler alone (the local test sites keep it off); default: bench enable-scheduler
#   BENCH_CMD       default `bench`, run inside BPT_BENCH (through make: the bench beside the repo, ../bpt-bench;
#                   run directly: ~/Desktop/bpt-bench). Any other value runs from
#                   your CURRENT folder (BPT_BENCH is ignored), so run it from the folder a relative -f path is
#                   relative to (the repo root for deploy/droplet/docker-compose.yml). Docker, for example:
#                   BENCH_CMD="docker compose -f <yml> exec backend bench". Then SANDI_KE, TOKEN_KE and the SALINAN_*
#                   paths are paths INSIDE the container (SANDI_KE: pick a file on a mounted volume to read it).
#
# Steps, each printed as `== <n>. <name>`, stop at the first failure: refuse bad input (exit 2), the mode guard
# (`pasang.awal`), set bpt_mode, migrate, [on-prem: client config], scheduler, the accounts (`pasang.cloud|onprem`),
# the self-checks (below), the final state check (`pasang.periksa`), the typed passwords (`pasang.sandi_akhir`).
# Safe to rerun: a finished step says "sudah".
#
# Passwords of Administrator and the developer (Abel 2026-10-31) are no variable: the last step asks for them with a
# hidden prompt, each once. Never on a command line, in the environment, in .env or in a log. ADMIN_PASSWORD in this
# script's environment or in the compose .env (beside the yml of `-f`, else the current folder) is refused (exit 2).
# An account left without one (no terminal, `exec -T`, CI, skipped, Ctrl-C) is printed as BELUM and the run exits 3:
# everything else is done, the developer cannot sign in, and a rerun from a terminal asks only for what is missing.
#
# Self-checks (run on the real site; all roll back; skema, blokir and alokasi get kosong=True, so an empty
# server skips only the parts that need sample data):
#   both: bpt.replikasi._check, bpt.replikasi.skema._check, bpt.utils._check
#   cloud: bpt.blokir._check, bpt.alokasi._check_mode
#   on-prem: none of its own. bpt.blokir._check asserts the standalone mode's open Delivery Note screens, and
#            bpt.replikasi.kunci._check needs the demo users, which seed_demo never makes on a copy (it refuses there).
set -euo pipefail

peran=${1:-}
case "$peran" in
	cloud|onprem) ;;
	*) echo "usage: tools/pasang_server.sh cloud|onprem (env: SITE, DEV_EMAIL, ...)" >&2; exit 2 ;;
esac
SITE=$(printf '%s' "${SITE:-}" | tr 'A-Z' 'a-z')
SITE=${SITE%.}
DEV_EMAIL=${DEV_EMAIL:-}
ADMIN_EMAIL=${ADMIN_EMAIL:-}
PEMILIK=${PEMILIK:-}
SANDI_KE=${SANDI_KE:-}
TOKEN_KE=${TOKEN_KE:-}
[ -t 1 ] && LAYAR=1 || LAYAR=0
[ -t 0 ] && [ -t 1 ] && KETIK=1 || KETIK=0
JADWAL_DIBERI=${JADWAL:-}
SALINAN_NANTI_DIBERI=${SALINAN_NANTI:-}
JADWAL=${JADWAL:-1}
SALINAN_NANTI=${SALINAN_NANTI:-0}
BENCH_CMD=${BENCH_CMD:-bench}
BENCH=${BPT_BENCH:-$HOME/Desktop/bpt-bench}

tolak() { echo "ditolak: $*" >&2; exit 2; }

# From a terminal a bare `make setup-onprem` asks for what is missing, one at a time (Abel 2026-10-31); a variable
# given on the command line is never asked. Without a terminal nothing is asked and the checks below refuse.
# tanya <VAR> <question> [default]
tanya() {
	local jawab
	read -rp "$2${3:+ [$3]}: " jawab || tolak "dibatalkan."
	printf -v "$1" '%s' "${jawab:-${3:-}}"
}
# wajib <VAR> <question>: asked again until not empty
wajib() { while [ -z "${!1}" ]; do tanya "$@"; done; }
# ya_tidak <VAR> <question> <default 0|1>: 1 for yes, 0 for no
ya_tidak() {
	local jawab def=$3
	read -rp "$2 [$([ "$def" = 1 ] && echo Y/n || echo y/N)]: " jawab || tolak "dibatalkan."
	case "$jawab" in [yY]*) printf -v "$1" 1 ;; [nN]*) printf -v "$1" 0 ;; *) printf -v "$1" '%s' "$def" ;; esac
}
# info <text...>: one line of explanation before a question, each argument on its own line
info() { echo; local baris; for baris in "$@"; do echo "  $baris"; done; }
email_sah() { [[ "$1" =~ ^[^@[:space:]]+@[^@[:space:]]+\.[^@[:space:]]+$ ]]; }
ditanya=0
if [ "$KETIK" = 1 ]; then
	if [ "$BENCH_CMD" = bench ] && [ ! -d "$BENCH" ]; then
		info "Folder bench: folder Frappe yang menjalankan site ini (berisi apps/ dan sites/)." \
			"Tidak ketemu di $BENCH."
		BENCH=""
		while [ ! -d "$BENCH/sites" ]; do
			[ -z "$BENCH" ] || echo "  Bukan folder bench (tidak ada sites/ di dalamnya)."
			BENCH=""; wajib BENCH "Folder bench"; BENCH=${BENCH/#\~/$HOME}
		done
		ditanya=1
	fi
	if [ -z "$SITE" ]; then
		info "Site: site Frappe yang dipasang sebagai $([ "$peran" = cloud ] && echo cloud || echo on-prem Pertamina)." \
			"Harus sudah dibuat (bench new-site), wizard selesai, dan app bpt terpasang."
		if [ "$BENCH_CMD" = bench ]; then
			ada=$(cd "$BENCH/sites" && for d in */site_config.json; do d=${d%/site_config.json}; [ "$d" = bpt.localhost ] || printf '%s ' "$d"; done)
			echo "  Site di bench ini: ${ada:-(belum ada)}"
		fi
		while :; do
			SITE=""; wajib SITE "Nama site"; SITE=$(printf '%s' "$SITE" | tr 'A-Z' 'a-z'); SITE=${SITE%.}
			[ "$BENCH_CMD" != bench ] || [ -f "$BENCH/sites/$SITE/site_config.json" ] && break
			echo "  Site $SITE tidak ada di bench ini. Pilih salah satu di atas."
		done
		ditanya=1
	fi
	if [ -z "$DEV_EMAIL" ]; then
		info "Email developer: akun System Manager tim kita untuk merawat server." \
			"Sandinya diketik di akhir, OTP-nya ditampilkan sekali."
		until email_sah "$DEV_EMAIL"; do DEV_EMAIL=""; wajib DEV_EMAIL "Email developer"; email_sah "$DEV_EMAIL" || echo "  Bukan alamat email."; done
		ditanya=1
	fi
	if [ "$peran" = onprem ]; then
		if [ -z "$ADMIN_EMAIL" ]; then
			info "Email Admin Pertamina: akun pertama di pihak Pertamina, yang nanti membuat akun Pertamina lainnya." \
				"Dapat sandi sementara (ditampilkan sekali) dan wajib ganti saat masuk pertama."
			until email_sah "$ADMIN_EMAIL"; do ADMIN_EMAIL=""; wajib ADMIN_EMAIL "Email Admin Pertamina"; email_sah "$ADMIN_EMAIL" || echo "  Bukan alamat email."; done
			ditanya=1
		fi
		if [ -z "${SALINAN_URL:-}" ] && [ -z "$SALINAN_NANTI_DIBERI" ]; then
			info "Koneksi replikasi: alamat cloud, token, dan sertifikat supaya server ini bisa menarik data." \
				"Saran: Y (isi nanti) selama cloud dan sertifikatnya belum siap (tahap P4)." \
				"Pilih n hanya kalau mau mengisinya sekarang lewat variabel SALINAN_URL dkk (make help)."
			ya_tidak SALINAN_NANTI "Koneksi replikasi diisi nanti?" 1; ditanya=1
			[ "$SALINAN_NANTI" = 1 ] || tolak "isi koneksinya lewat variabel SALINAN_URL dan kawan-kawan (lihat make help)."
		fi
	elif [ -z "$PEMILIK" ]; then
		info "Berkas pemilik: CSV berisi pemilik bengkel (company,bpt,email[,nama]), contoh deploy/pemilik.contoh.csv." \
			"Saran: kosongkan (Enter) di pemasangan pertama; cloud baru belum punya BPT." \
			"Jalankan lagi dengan berkasnya setelah company dan Plant Floor dibuat."
		while :; do
			tanya PEMILIK "Berkas CSV pemilik (Enter = lewati)"; PEMILIK=${PEMILIK/#\~/$HOME}
			[ -z "$PEMILIK" ] || [ -r "$PEMILIK" ] && break
			echo "  Berkas tidak terbaca: $PEMILIK"
		done
		ditanya=1
	fi
	if [ -z "$JADWAL_DIBERI" ]; then
		info "Penjadwal: tugas otomatis (replikasi tiap menit, rekonsiliasi malam, tutup stok harian)." \
			"Saran: Y di server sungguhan. n hanya di site tes lokal di laptop."
		ya_tidak JADWAL "Nyalakan penjadwal?" 1; ditanya=1
	fi
	if [ "$ditanya" = 1 ]; then
		echo
		echo "Ringkasan"
		echo "  Jenis server     : $([ "$peran" = cloud ] && echo cloud || echo on-prem)"
		echo "  Site             : $SITE"
		echo "  Developer        : $DEV_EMAIL"
		if [ "$peran" = onprem ]; then
			echo "  Admin Pertamina  : $ADMIN_EMAIL"
			echo "  Replikasi        : $([ "$SALINAN_NANTI" = 1 ] && echo "diisi nanti" || echo "dari variabel SALINAN_*")"
		else
			echo "  Berkas pemilik   : ${PEMILIK:-dilewati}"
			echo "  Admin Pertamina  : ${ADMIN_EMAIL:-dilewati}"
		fi
		echo "  Penjadwal        : $([ "$JADWAL" = 1 ] && echo nyala || echo "tidak diubah")"
		echo
		ya_tidak lanjut "Lanjut?" 0
		[ "$lanjut" = 1 ] || tolak "dibatalkan."
	fi
fi
[ -n "$SITE" ] || tolak "SITE kosong."
[ "$SITE" != "bpt.localhost" ] || tolak "bpt.localhost adalah site developer, bukan server."
# a site name only: bench's --site takes "all" (every site, bpt.localhost included), and "./bpt.localhost" or
# "bpt.localhost/" would pass the literal guard above
[[ "$SITE" =~ ^[a-z0-9][a-z0-9.-]*[a-z0-9]$ ]] && [[ "$SITE" != *..* ]] || tolak "SITE harus berupa nama site (huruf kecil, angka, titik, strip): $SITE"
[ "$SITE" != "all" ] || tolak "SITE=all ditolak: satu site saja."
[ -n "$DEV_EMAIL" ] || tolak "DEV_EMAIL kosong."
if [ "$peran" = onprem ]; then
	[ -n "$ADMIN_EMAIL" ] || tolak "ADMIN_EMAIL kosong."
elif [ -n "$PEMILIK" ] && [ ! -r "$PEMILIK" ]; then
	tolak "berkas PEMILIK tidak terbaca: $PEMILIK"
fi
[ -z "${ADMIN_PASSWORD+x}" ] || tolak "ADMIN_PASSWORD ada di environment. Hapus (unset): sandi Administrator diketik di akhir setup."
if [ "$BENCH_CMD" != bench ]; then
	berkas_env=.env
	read -ra kata <<<"$BENCH_CMD"
	# only the documented form: any other way to name the compose file would make this look at the wrong .env
	[ -z "${COMPOSE_FILE:-}" ] || tolak "COMPOSE_FILE diset: pakai satu -f <yml> di BENCH_CMD."
	jumlah_f=0
	for ((i = 0; i < ${#kata[@]}; i++)); do
		case "${kata[i]}" in
			--file|--file=*|-f=*|--env-file|--env-file=*|--project-directory|--project-directory=*)
				tolak "BENCH_CMD: pakai satu -f <yml> saja, bukan ${kata[i]%%=*}." ;;
			-f) jumlah_f=$((jumlah_f + 1)); berkas_env=$(dirname "${kata[i + 1]:-.}")/.env ;;
		esac
	done
	[ "$jumlah_f" -le 1 ] || tolak "BENCH_CMD: pakai satu -f <yml> saja."
	if [ -f "$berkas_env" ] && grep -Eq '^[[:space:]]*(export[[:space:]]+)?ADMIN_PASSWORD=.' "$berkas_env"; then
		tolak "ADMIN_PASSWORD berisi nilai di $berkas_env. Hapus barisnya: sandi Administrator diketik di akhir setup."
	fi
fi
case "$JADWAL" in 0|1) ;; *) tolak "JADWAL harus 0 atau 1." ;; esac
case "$SALINAN_NANTI" in 0|1) ;; *) tolak "SALINAN_NANTI harus 0 atau 1." ;; esac
# a relative path would resolve from bench's sites/ folder: absolute from here (default bench), else refuse
for v in SANDI_KE TOKEN_KE; do
	case "${!v}" in
		""|/*) ;;
		*) if [ "$BENCH_CMD" = bench ]; then printf -v "$v" '%s' "$PWD/${!v}"; else tolak "$v harus berupa path absolut (di dalam kontainer) bila BENCH_CMD bukan bench."; fi ;;
	esac
done
if [ "$BENCH_CMD" = bench ]; then
	[ -d "$BENCH" ] || tolak "folder bench tidak ada: $BENCH (set BPT_BENCH)."
fi
# with the default BENCH_CMD the site must exist on this bench (with Docker the folder is in the container)
if [ "$BENCH_CMD" = bench ]; then
	[ -f "$BENCH/sites/$SITE/site_config.json" ] || tolak "site $SITE tidak ada di $BENCH/sites."
fi

# jalan <bench args>: BENCH_CMD is split on purpose (it may be a docker compose command line).
# With the default BENCH_CMD it runs inside $BENCH; with any other it runs from the caller's folder, so a relative
# `docker compose -f deploy/droplet/docker-compose.yml` resolves from where the operator stands.
jalan() { if [ "$BENCH_CMD" = bench ]; then (cd "$BENCH" && $BENCH_CMD "$@"); else $BENCH_CMD "$@"; fi; }
# kwargs <python>: prints a Python literal built with repr() of every value, never by pasting strings.
kwargs() { python3 -c "$1"; }

n=0
langkah() { n=$((n + 1)); echo; echo "== $n. $*"; }

langkah "Kunci masukan dan pemeriksaan awal ($peran, $SITE)"
awal=$(jalan --site "$SITE" execute bpt.pasang.awal --kwargs "{'peran': '$peran'}" | tail -n 1)
ubah=$(printf '%s' "$awal" | python3 -c 'import json,sys; d=json.load(sys.stdin); print(d["target"] + " " + ("ubah" if d["ubah"] else "sudah"))')
target=${ubah%% *}
echo "bpt_mode: $awal"

langkah "Mode $target"
if [ "${ubah##* }" = ubah ]; then
	jalan --site "$SITE" set-config bpt_mode "$target"
	echo "bpt_mode diset ke $target"
else
	echo "sudah $target"
fi

langkah "Migrate"
jalan --site "$SITE" migrate

if [ "$peran" = onprem ]; then
	langkah "Konfigurasi klien replikasi"
	diset=0
	for pasangan in SALINAN_URL:bpt_salinan_url SALINAN_TOKEN:bpt_salinan_token_file \
		SALINAN_SERTIFIKAT:bpt_salinan_sertifikat SALINAN_KUNCI:bpt_salinan_kunci_privat \
		SALINAN_CA:bpt_salinan_ca SALINAN_PROXY:bpt_salinan_proxy; do
		var=${pasangan%%:*}
		nilai=${!var:-}
		if [ -n "$nilai" ]; then
			jalan --site "$SITE" set-config "${pasangan#*:}" "$nilai"
			diset=$((diset + 1))
		fi
	done
	echo "$diset kunci diset (yang tidak diberikan dibiarkan)"
fi

langkah "Penjadwal"
if [ "$JADWAL" = 0 ]; then
	echo "dilewati (JADWAL=0)"
else
	jalan --site "$SITE" enable-scheduler
fi

langkah "Akun ($peran)"
export PASANG_PEMILIK=$PEMILIK PASANG_DEV=$DEV_EMAIL PASANG_ADMIN=$ADMIN_EMAIL PASANG_SANDI=$SANDI_KE \
	PASANG_REPL=${REPLIKASI_EMAIL:-} PASANG_TOKEN=$TOKEN_KE PASANG_NANTI=$SALINAN_NANTI PASANG_LAYAR=$LAYAR
if [ "$peran" = cloud ]; then
	kw=$(kwargs '
import csv, os, sys
e = os.environ
kw = {"developer": e["PASANG_DEV"]}
if e["PASANG_PEMILIK"]:
	with open(e["PASANG_PEMILIK"], newline="", encoding="utf-8-sig") as f:
		baris = [l for l in f if not l.lstrip().startswith("#") and l.strip()]
	rows = []
	for r in csv.DictReader(baris):
		if None in r or None in r.values() or not {"company", "bpt", "email"} <= set(r) or set(r) - {"company", "bpt", "email", "nama"}:
			sys.exit("ditolak: CSV pemilik harus berkepala company,bpt,email[,nama] dan tiap baris lengkap.")
		rows.append({k: v for k, v in r.items() if k != "nama" or v})
	kw["pemilik"] = rows
else:
	print("Tidak ada daftar pemilik (PEMILIK kosong): dilewati. Isi PEMILIK lalu ulangi setelah BPT ada.", file=sys.stderr)
for k, v in (("replikasi_email", "PASANG_REPL"), ("token_ke", "PASANG_TOKEN"), ("sandi_ke", "PASANG_SANDI"), ("admin", "PASANG_ADMIN")):
	if e[v]:
		kw[k] = e[v]
kw["layar"] = int(e["PASANG_LAYAR"])
print(repr(kw))
')
	jalan --site "$SITE" execute bpt.pasang.cloud --kwargs "$kw"
else
	kw=$(kwargs '
import os
e = os.environ
kw = {"developer": e["PASANG_DEV"], "admin": e["PASANG_ADMIN"], "salinan_nanti": int(e["PASANG_NANTI"]), "layar": int(e["PASANG_LAYAR"])}
if e["PASANG_SANDI"]:
	kw["sandi_ke"] = e["PASANG_SANDI"]
print(repr(kw))
')
	jalan --site "$SITE" execute bpt.pasang.onprem --kwargs "$kw"
fi

langkah "Pemeriksaan mandiri"
if [ "$peran" = cloud ]; then
	cek="bpt.replikasi._check bpt.replikasi.skema._check bpt.utils._check bpt.blokir._check bpt.alokasi._check_mode"
else
	cek="bpt.replikasi._check bpt.replikasi.skema._check bpt.utils._check"
fi
for c in $cek; do
	echo "-- $c"
	case "$c" in
	# a new server has no records yet: these skip the parts that need sample data (kosong)
	*skema._check|*blokir._check|*alokasi._check_mode) jalan --site "$SITE" execute "$c" --kwargs "{'kosong': True}" ;;
	*) jalan --site "$SITE" execute "$c" ;;
	esac
done

langkah "Pemeriksaan akhir"
jalan --site "$SITE" execute bpt.pasang.periksa --kwargs "{'peran': '$peran', 'salinan_nanti': $SALINAN_NANTI}"

langkah "Sandi Administrator dan developer"
[ "$KETIK" = 1 ] || echo "Tidak ada terminal: sandi tidak ditanya."
export PASANG_KETIK=$KETIK
kw=$(kwargs '
import os
e = os.environ
kw = {"developer": e["PASANG_DEV"], "layar": int(e["PASANG_KETIK"])}
if e["PASANG_SANDI"]:
	kw["sandi_ke"] = e["PASANG_SANDI"]
print(repr(kw))
')
jalan --site "$SITE" execute bpt.pasang.sandi_akhir --kwargs "$kw"
belum=$(jalan --site "$SITE" execute bpt.pasang.sandi_belum --kwargs "{'developer': '$(printf '%s' "$DEV_EMAIL" | tr -d "'\\")'}" | tail -n 1)
# bench execute prints nothing for an empty list (a falsy return), so "" means none left too
if [ -n "$belum" ] && [ "$belum" != "[]" ]; then
	echo
	echo "BELUM ada sandi: $belum"
	echo "Developer tanpa sandi tidak bisa masuk. Administrator masih memakai sandi dari new-site; di on-prem sandi itu membuka QR OTP-nya. Jalankan ulang dari terminal."
	exit 3
fi
echo
echo "Selesai. Yang masih di tahap berikutnya (nginx, sertifikat, bpt_replikasi_gerbang, bpt_replikasi_klien) tertulis di atas sebagai 'belum'."
