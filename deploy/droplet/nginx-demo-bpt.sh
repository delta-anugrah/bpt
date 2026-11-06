#!/usr/bin/env bash
# HISTORY ONLY: superseded by deploy/droplet/nginx-bpt.sh (P4), which manages bpt's nginx part from now on. Don't run.
# Adds the demo-bpt.smagri.id server block to the droplet's shared nginx file (sawit's rule: one file, every domain),
# after a backup, and reloads nginx only if `nginx -t` passes; otherwise the file is put back. Run with sudo:
#   sudo bash ~/bpt/nginx-demo-bpt.sh
# Then: sudo certbot --nginx -d demo-bpt.smagri.id --redirect   (that domain only)
set -euo pipefail

CONF=/etc/nginx/sites-available/smagri.conf
DOMAIN=demo-bpt.smagri.id

[ "$(id -u)" = 0 ] || { echo "Jalankan pakai sudo."; exit 1; }
if grep -q "server_name $DOMAIN;" "$CONF"; then
	echo "Blok $DOMAIN sudah ada, tidak diubah."
	exit 0
fi

BAK=/root/smagri.conf.bak-$(date +%Y%m%d-%H%M%S)
cp -a "$CONF" "$BAK"

cat >> "$CONF" <<'EOF'
server {
    server_name demo-bpt.smagri.id;
    client_max_body_size 50m;
    # Live update of BPT Live (socket.io).
    location /socket.io {
        proxy_pass http://127.0.0.1:8090;
        proxy_http_version 1.1;
        proxy_set_header Upgrade $http_upgrade;
        proxy_set_header Connection "upgrade";
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
        proxy_read_timeout 300s;
    }
    location / {
        proxy_pass http://127.0.0.1:8090;
        proxy_http_version 1.1;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
        proxy_read_timeout 120s;
    }
    listen 80;
}
EOF

if nginx -t; then
	systemctl reload nginx
	echo "OK: nginx di-reload. Backup: $BAK"
else
	cp -a "$BAK" "$CONF"
	echo "GAGAL: nginx -t menolak. File dikembalikan dari $BAK, nginx tidak di-reload."
	exit 1
fi
