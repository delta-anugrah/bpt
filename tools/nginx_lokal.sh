#!/bin/bash
# LOCAL TEST ONLY: the real nginx replication gate (P4) in Docker, with the config rendered by deploy/nginx/render.py,
# for tools/uji_gerbang.sh and the two-site test (tools/e2e_salinan.sh, GERBANG=nginx).
#
# Usage:
#   tools/nginx_lokal.sh naik <ca folder> [--gema] [--izin <cidr>] [--perangkat <device ca folder>]
#   tools/nginx_lokal.sh uji-kosong <ca folder> [--gema] [--perangkat <device ca folder>]
#   tools/nginx_lokal.sh turun
#
# naik: starts container bpt-nginx-uji (nginx:$NGINX_VERSI-alpine) with
#   127.0.0.1:${PORT:-8443}       the replication gate (TLS 1.3, client certificate, server name `localhost`)
#   127.0.0.1:${PORT_UTAMA:-8444} the main vhost on plain HTTP, standing in for Cloudflare-terminated traffic
#   127.0.0.1:${PORT_PERANGKAT:-8445} with --perangkat: the device host (server name `localhost`, the same server
#                                 certificate, client certificates of the device CA, tools/uji_gerbang_perangkat.sh)
# upstream http://host.docker.internal:8001 (the cloud bench), Host cloud.localhost; with --gema nginx's internal echo
# instead (no bench needed). <ca folder> is a tools/ca_replikasi.sh folder; a missing server certificate
# `server-localhost.*` is issued with `ca_replikasi.sh server <folder> localhost`, a missing gate secret `gerbang`
# (48 hex characters, 0600) is generated. The include files go into <folder>/nginx/ (mounted at /etc/nginx/bpt).
# <device ca folder> is a tools/ca_perangkat.sh folder with `turunan` made (perangkat-rantai.crt, perangkat-crl.pem);
# its device host secret `gerbang_perangkat` (48 hex characters, 0600) is generated when missing.
# --izin is the replication allowlist (default: the Docker gateway address the container sees, i.e. this Mac);
# cloudflare.conf trusts that same gateway, so a local CF-Connecting-IP counts as Cloudflare's.
# `nginx -t` runs in a throwaway container first; an invalid config leaves nothing running.
# uji-kosong: writes the same files, then proves `nginx -t` REFUSES them with an empty replikasi-gerbang.conf (and with
#   --perangkat an empty perangkat-gerbang.conf) (scratch copies; the running container, if any, is left alone).
#   turun: removes the container.
set -euo pipefail
umask 077
export LC_ALL=C

NGINX_VERSI=1.24.0
WADAH=bpt-nginx-uji
GAMBAR=nginx:$NGINX_VERSI-alpine
PORT=${PORT:-8443}
PORT_UTAMA=${PORT_UTAMA:-8444}
PORT_PERANGKAT=${PORT_PERANGKAT:-8445}
HULU=${HULU:-http://host.docker.internal:8001}  # another bench: HULU=http://host.docker.internal:<its port>
SITUS=${SITUS:-cloud.localhost}
DIR_WADAH=/etc/nginx/bpt
GEMA=http://127.0.0.1:8099
GERBANG_KOSONG=0
SINI=$(cd "$(dirname "$0")" && pwd -P)
REPO=$(dirname "$SINI")
OPENSSL=$(command -v /opt/homebrew/bin/openssl || command -v openssl)

pakai() {
	sed -n '5,8p' "$0" | sed 's/^# \{0,1\}//'
	exit 2
}

perlu_docker() {
	if ! docker info >/dev/null 2>&1; then
		echo "Docker tidak berjalan (docker info gagal). Nyalakan Docker Desktop, lalu ulangi." >&2
		exit 1
	fi
}

turun() {
	perlu_docker
	if docker container inspect "$WADAH" >/dev/null 2>&1; then
		docker rm -f "$WADAH" >/dev/null
		echo "Kontainer $WADAH dihapus."
	else
		echo "Kontainer $WADAH tidak ada."
	fi
}

# uji_kosong <include dir> <secret file> <variable>: the same config in a scratch copy with that secret include EMPTY
# must fail `nginx -t` with an unknown $<variable> (a gate fails closed when its secret file is lost); no container
# is started
uji_kosong() {
	local n=$1 berkas=$2 peubah=$3 s keluaran kode
	s=$(mktemp -d "$n.kosong.XXXXXX")
	cp "$n"/* "$s"/
	: >"$s/$berkas"
	chmod 755 "$s"
	keluaran=$(docker run --rm -v "$s:$DIR_WADAH:ro" -v "$s/nginx.conf:/etc/nginx/nginx.conf:ro" \
		--add-host host.docker.internal:host-gateway "$GAMBAR" nginx -t 2>&1) && kode=0 || kode=$?
	rm -f "$s"/*
	rmdir "$s"
	if [ "$kode" != 0 ] && printf '%s\n' "$keluaran" | grep -q "unknown \"$peubah\" variable"; then
		echo "ok     gerbang-kosong: nginx -t menolak $berkas kosong (unknown \"$peubah\" variable)"
		return 0
	fi
	echo "GAGAL  gerbang-kosong: nginx -t harus menolak $berkas kosong (exit $kode)" >&2
	printf '%s\n' "$keluaran" | grep 'nginx:' >&2 || true
	exit 1
}

naik() {
	[ $# -ge 1 ] || pakai
	[ -d "$1" ] || { echo "Folder CA tidak ada: $1" >&2; exit 2; }
	local f
	f=$(cd "$1" && pwd -P)
	shift
	local gema=0 izin="" per=""
	while [ $# -gt 0 ]; do
		case $1 in
		--gema) gema=1 ;;
		--izin) [ $# -ge 2 ] || pakai; izin=$2; shift ;;
		--perangkat)
			[ $# -ge 2 ] || pakai
			[ -d "$2" ] || { echo "Folder CA perangkat tidak ada: $2" >&2; exit 2; }
			per=$(cd "$2" && pwd -P)
			shift
			;;
		*) pakai ;;
		esac
		shift
	done
	perlu_docker
	for b in ca.crt crl.pem; do
		[ -f "$f/$b" ] || { echo "Berkas tidak ada: $f/$b (jalankan tools/ca_replikasi.sh init dulu)" >&2; exit 2; }
	done
	if [ ! -f "$f/server-localhost.crt" ]; then
		echo "Sertifikat server-localhost belum ada; dibuat dengan tools/ca_replikasi.sh server."
		"$SINI/ca_replikasi.sh" server "$f" localhost
	fi
	if [ ! -f "$f/gerbang" ]; then
		"$OPENSSL" rand -hex 24 >"$f/gerbang"
		chmod 600 "$f/gerbang"
		echo "Rahasia gerbang dibuat: $f/gerbang"
	fi
	local rahasia
	rahasia=$(tr -d ' \n' <"$f/gerbang")
	if [[ ! $rahasia =~ ^[0-9a-f]{48}$ ]]; then
		echo "Isi $f/gerbang harus 48 karakter hex." >&2
		exit 2
	fi

	local rahasia_perangkat=""
	if [ -n "$per" ]; then
		for b in perangkat-rantai.crt perangkat-crl.pem; do
			[ -f "$per/$b" ] || { echo "Berkas tidak ada: $per/$b (jalankan tools/ca_perangkat.sh turunan dulu)" >&2; exit 2; }
		done
		if [ ! -f "$per/gerbang_perangkat" ]; then
			"$OPENSSL" rand -hex 24 >"$per/gerbang_perangkat"
			chmod 600 "$per/gerbang_perangkat"
			echo "Rahasia gerbang perangkat dibuat: $per/gerbang_perangkat"
		fi
		rahasia_perangkat=$(tr -d ' \n' <"$per/gerbang_perangkat")
		if [[ ! $rahasia_perangkat =~ ^[0-9a-f]{48}$ ]]; then
			echo "Isi $per/gerbang_perangkat harus 48 karakter hex." >&2
			exit 2
		fi
	fi

	local gw
	gw=$(docker network inspect bridge --format '{{(index .IPAM.Config 0).Gateway}}')
	if [[ ! $gw =~ ^[0-9]{1,3}(\.[0-9]{1,3}){3}$ ]]; then
		echo "Alamat gateway Docker tidak terbaca: '$gw'" >&2
		exit 1
	fi
	izin=${izin:-$gw/32}
	if [[ ! $izin =~ ^[0-9]{1,3}(\.[0-9]{1,3}){3}(/[0-9]{1,2})?$ ]]; then
		echo "--izin harus alamat IPv4 atau CIDR: $izin" >&2
		exit 2
	fi

	local n=$f/nginx
	mkdir -p "$n"
	chmod 700 "$n"
	cp -f "$f/ca.crt" "$n/replikasi-ca.crt"
	cp -f "$f/crl.pem" "$n/replikasi-crl.pem"
	cp -f "$f/server-localhost.crt" "$n/replikasi-server.crt"
	cp -f "$f/server-localhost.key" "$n/replikasi-server.key"
	# shellcheck disable=SC2016 # $bpt_gerbang is an nginx variable, written literally
	printf 'set $bpt_gerbang "%s";\n' "$rahasia" >"$n/replikasi-gerbang.conf"
	printf 'allow %s;\n' "$izin" >"$n/replikasi-izin.conf"
	printf 'set_real_ip_from %s;\n' "$gw" >"$n/cloudflare.conf"
	cp -f "$REPO/deploy/nginx/pemeliharaan.html" "$n/pemeliharaan.html"

	local opsi_gema=() hulu_utama=$HULU
	if [ "$gema" = 1 ]; then
		opsi_gema=(--gema)
		hulu_utama=$GEMA # one echo block per nginx: the replication render already adds it
	fi
	python3 "$REPO/deploy/nginx/render.py" replikasi --host localhost --port 8443 --situs "$SITUS" --hulu "$HULU" \
		--dir "$DIR_WADAH" ${opsi_gema[@]+"${opsi_gema[@]}"} >"$n/bpt.conf"
	python3 "$REPO/deploy/nginx/render.py" utama --situs "$SITUS" --hulu "$hulu_utama" --dir "$DIR_WADAH" --lokal \
		>>"$n/bpt.conf"
	if [ -n "$per" ]; then
		cp -f "$per/perangkat-rantai.crt" "$n/perangkat-rantai.crt"
		cp -f "$per/perangkat-crl.pem" "$n/perangkat-crl.pem"
		cp -f "$f/server-localhost.crt" "$n/perangkat-server.crt"
		cp -f "$f/server-localhost.key" "$n/perangkat-server.key"
		# shellcheck disable=SC2016 # $bpt_gerbang_perangkat is an nginx variable, written literally
		printf 'set $bpt_gerbang_perangkat "%s";\n' "$rahasia_perangkat" >"$n/perangkat-gerbang.conf"
		python3 "$REPO/deploy/nginx/render.py" perangkat --host localhost --port 8445 --situs "$SITUS" \
			--hulu "$hulu_utama" --dir "$DIR_WADAH" >>"$n/bpt.conf"
	fi
	cat >"$n/nginx.conf" <<EOF
# tools/nginx_lokal.sh: minimal wrapper around the rendered config (deploy/nginx/render.py)
worker_processes 1;
error_log /dev/stderr warn;
events {}
http {
    access_log /dev/stdout;
    include $DIR_WADAH/bpt.conf;
}
EOF
	chmod 644 "$n/nginx.conf" "$n/bpt.conf"

	if [ "$GERBANG_KOSONG" = 1 ]; then
		uji_kosong "$n" replikasi-gerbang.conf bpt_gerbang
		[ -z "$per" ] || uji_kosong "$n" perangkat-gerbang.conf bpt_gerbang_perangkat
		return
	fi
	if docker container inspect "$WADAH" >/dev/null 2>&1; then
		docker rm -f "$WADAH" >/dev/null
	fi
	local mount=(-v "$n:$DIR_WADAH:ro" -v "$n/nginx.conf:/etc/nginx/nginx.conf:ro")
	if ! docker run --rm "${mount[@]}" --add-host host.docker.internal:host-gateway "$GAMBAR" nginx -t; then
		echo "nginx -t menolak konfigurasi ($n/bpt.conf); kontainer tidak dijalankan." >&2
		exit 1
	fi
	local porta=(-p "127.0.0.1:$PORT:8443" -p "127.0.0.1:$PORT_UTAMA:8080")
	[ -z "$per" ] || porta+=(-p "127.0.0.1:$PORT_PERANGKAT:8445")
	docker run -d --name "$WADAH" "${mount[@]}" --add-host host.docker.internal:host-gateway \
		"${porta[@]}" "$GAMBAR" >/dev/null

	local kode=000
	for _ in 1 2 3 4 5 6 7 8 9 10; do
		kode=$(curl -s -o /dev/null -w '%{http_code}' --max-time 2 "http://127.0.0.1:$PORT_UTAMA/") || true
		[ "$kode" != 000 ] && break
		sleep 1
	done
	if [ "$kode" = 000 ]; then
		echo "nginx tidak menjawab di 127.0.0.1:$PORT_UTAMA. Log kontainer:" >&2
		docker logs "$WADAH" >&2 || true
		exit 1
	fi
	echo "Kontainer $WADAH berjalan ($GAMBAR)."
	echo "  replikasi: https://localhost:$PORT (sertifikat server-localhost, klien dari CA $f)"
	echo "  utama:     http://127.0.0.1:$PORT_UTAMA"
	[ -z "$per" ] || echo "  perangkat: https://localhost:$PORT_PERANGKAT (sertifikat server-localhost, klien dari CA perangkat $per)"
	if [ "$gema" = 1 ]; then
		echo "  hulu:      gema internal ($GEMA)"
	else
		echo "  hulu:      $HULU (Host $SITUS)"
	fi
	echo "  gateway Docker (alamat peer yang dilihat nginx): $gw"
	echo "  daftar izin replikasi: $izin"
}

[ $# -ge 1 ] || pakai
case $1 in
naik) shift; naik "$@" ;;
uji-kosong) shift; GERBANG_KOSONG=1; naik "$@" ;;
turun) turun ;;
*) pakai ;;
esac
