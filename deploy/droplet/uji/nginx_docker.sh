#!/usr/bin/env bash
# LOCAL TEST ONLY: stands in for `nginx` in deploy/droplet/nginx-bpt.sh's dry run (its NGINX_CMD, honoured only
# without root). nginx-bpt.sh appends `-t`; this runs `nginx -t` in a throwaway container (nginx:1.24.0-alpine, a
# unique name, --rm) with the scratch smagri.conf at /etc/nginx/sites-available/smagri.conf, the scratch bpt folder at
# /etc/nginx/bpt (the path the rendered config names), a minimal nginx.conf (events {} and http { include smagri.conf;
# }) and a dummy Let's Encrypt certificate mounted at every /etc/letsencrypt/live/<name>/ the file mentions.
#
#   NGINX_CMD="bash deploy/droplet/uji/nginx_docker.sh [--rusak-sertifikat] <smagri.conf> <bpt folder>"
#
# --rusak-sertifikat (the failure-path test): when <bpt folder>/replikasi-server.crt exists, nginx sees a corrupt PEM
# in its place (the installer has already validated the real file), so `nginx -t` fails the way a broken certificate
# would, and only once the gate is installed.
set -euo pipefail
umask 077
export LC_ALL=C

GAMBAR=nginx:1.24.0-alpine
OPENSSL=$(command -v /opt/homebrew/bin/openssl || command -v openssl)
rusak=0
if [ "${1:-}" = --rusak-sertifikat ]; then
	rusak=1
	shift
fi
if [ $# != 3 ] || [ "$3" != -t ]; then
	echo "Pemakaian: nginx_docker.sh [--rusak-sertifikat] <smagri.conf> <folder bpt> -t" >&2
	exit 2
fi
conf=$(cd "$(dirname "$1")" && pwd -P)/$(basename "$1")
dir=$2
[ -f "$conf" ] || { echo "Tidak ada: $conf" >&2; exit 2; }
docker info >/dev/null 2>&1 || { echo "Docker tidak berjalan." >&2; exit 2; }

t=$(mktemp -d "$(dirname "$conf")/.nginx-uji.XXXXXX")
nama=bpt-nginx-t-$$-$RANDOM
bersih() {
	docker rm -f "$nama" >/dev/null 2>&1 || true
	rm -f "$t/nginx.conf" "$t/le.crt" "$t/le.key" "$t/dh.pem" "$t/opsi.conf" "$t/rusak.crt"
	rmdir "$t" 2>/dev/null || true
}
trap bersih EXIT

"$OPENSSL" req -x509 -newkey ec -pkeyopt ec_paramgen_curve:P-256 -nodes -subj /CN=uji.invalid -days 2 \
	-keyout "$t/le.key" -out "$t/le.crt" 2>/dev/null
"$OPENSSL" dhparam -dsaparam -out "$t/dh.pem" 2048 2>/dev/null
: >"$t/opsi.conf"
printf -- '-----BEGIN CERTIFICATE-----\nrusak\n-----END CERTIFICATE-----\n' >"$t/rusak.crt"
cat >"$t/nginx.conf" <<'EOF'
worker_processes 1;
error_log /dev/stderr warn;
events {}
http {
    include /etc/nginx/sites-available/smagri.conf;
}
EOF
chmod 644 "$t"/*

mount=(-v "$conf:/etc/nginx/sites-available/smagri.conf:ro" -v "$t/nginx.conf:/etc/nginx/nginx.conf:ro"
	-v "$t/opsi.conf:/etc/letsencrypt/options-ssl-nginx.conf:ro" -v "$t/dh.pem:/etc/letsencrypt/ssl-dhparams.pem:ro")
if [ -d "$dir" ]; then
	dir=$(cd "$dir" && pwd -P)
	mount+=(-v "$dir:/etc/nginx/bpt:ro")
	if [ "$rusak" = 1 ] && [ -f "$dir/replikasi-server.crt" ]; then
		mount+=(-v "$t/rusak.crt:/etc/nginx/bpt/replikasi-server.crt:ro")
	fi
fi
while read -r d; do
	mount+=(-v "$t/le.crt:${d}fullchain.pem:ro" -v "$t/le.key:${d}privkey.pem:ro")
done < <(grep -oE '/etc/letsencrypt/live/[A-Za-z0-9.-]+/' "$conf" | sort -u)

# --entrypoint: the image's entrypoint scripts would rewrite its default.conf and print noise first
docker run --rm --name "$nama" "${mount[@]}" --entrypoint nginx "$GAMBAR" -t
