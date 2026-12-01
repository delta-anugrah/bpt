#!/bin/bash
# Checks of the backups and the restore test on a host, over SSH as deploy (sudo with the password on stdin).
# Usage: deploy/ansible/uji/periksa-cadangan.sh <ip> <ssh key> <sudo password file> <situs>
# It runs bpt-cadangan twice and bpt-uji-pulih once, and adds a file under private/files. TEST HOSTS ONLY: the
# retention check makes 40 fake old snapshots in the repository and then forgets them by the real policy.
# One line per check; exit 1 on any failure.
# shellcheck disable=SC2319,SC2181 # `cek <what> $?` reads the [ ] test just before it, by design
set -uo pipefail
export LC_ALL=C
[ $# -ge 4 ] || { sed -n '3p' "$0" | sed 's/^# //'; exit 2; }
IP=$1 KUNCI=$2 SANDI=$3 SITUS=$4
OPS=(-o BatchMode=yes -o ConnectTimeout=10 -o StrictHostKeyChecking=accept-new -o UserKnownHostsFile="$(dirname "$KUNCI")/known_hosts")
GAGAL=0
ok() { printf 'ok     %s\n' "$1"; }
gagal() { printf 'GAGAL  %s\n' "$1"; GAGAL=$((GAGAL + 1)); }
cek() { if [ "$2" = 0 ]; then ok "$1"; else gagal "$1"; fi; }
# root shell on the host: the script on stdin after the sudo password line
akar() { { cat "$SANDI"; cat; } | ssh "${OPS[@]}" -i "$KUNCI" "deploy@$IP" "sudo -S -p '' bash -s"; }

akar <<<"systemctl start bpt-cadangan"
cek "bpt-cadangan pertama" $?

isi=$(akar <<EOF
set -e
S=\$(docker volume inspect bpt_sites --format json | jq -r '.[0].Mountpoint')/$SITUS
bpt-restic ls latest --tag bpt | grep -E 'database\.sql\.gz$|/site_config\.json$|/private/files$|/public/files$' | sed 's/.*\///' | sed 's/.*-database\.sql\.gz/DUMP/' | sort -u | paste -sd, -
EOF
)
[ "$isi" = "DUMP,files,site_config.json" ]
cek "snapshot berisi dump, site_config.json, private/public files ($isi)" $?

akar <<EOF
set -e
S=\$(docker volume inspect bpt_sites --format json | jq -r '.[0].Mountpoint')/$SITUS
echo "uji \$(date +%s)" > "\$S/private/files/uji-cadangan.txt"
chown 1000:1000 "\$S/private/files/uji-cadangan.txt"
sleep 1
systemctl start bpt-cadangan
bpt-restic ls latest --tag bpt | grep -q '/private/files/uji-cadangan.txt$'
EOF
cek "berkas baru di private/files ikut snapshot berikutnya" $?

akar <<<'test -n "$(find /var/lib/bpt-cadangan/terakhir -mmin -10)"'
cek "cadangan yang lulus memperbarui cap waktunya" $?

volume_sebelum=$(akar <<<"docker volume ls -q | wc -l")
akar <<<"systemctl start bpt-uji-pulih && journalctl -u bpt-uji-pulih -n 20 --no-pager | grep -q 'uji pulih: lulus'"
cek "bpt-uji-pulih lulus" $?
volume_sesudah=$(akar <<<"docker volume ls -q | wc -l")
[ -n "$volume_sebelum" ] && [ "$volume_sebelum" = "$volume_sesudah" ]
cek "bpt-uji-pulih tidak meninggalkan volume database ($volume_sebelum -> $volume_sesudah)" $?

# a backup that stops (hang, kill, timer off) alerts by the stamp's age
akar <<'SKRIP'
set -e
touch -d '-30 hours' /var/lib/bpt-cadangan/terakhir
rm -f /var/lib/bpt-pantau/cadangan
mulai=$(date '+%Y-%m-%d %H:%M:%S')
sleep 1
bpt-pantau
journalctl -t bpt-pantau --since "$mulai" --no-pager -o cat | grep -q 'cadangan: terakhir berhasil 30 jam lalu'
touch /var/lib/bpt-cadangan/terakhir
rm -f /var/lib/bpt-pantau/cadangan
SKRIP
cek "cadangan terakhir lebih dari 26 jam: bpt-pantau memperingatkan" $?
unit=$(akar <<<"systemctl show bpt-cadangan.service -p OnFailure -p TimeoutStartUSec" | sort | paste -sd' ' -)
[ "$unit" = "OnFailure=bpt-gagal@bpt-cadangan.service TimeoutStartUSec=3h" ]
cek "bpt-cadangan.service: batas 3 jam, OnFailure ke bpt-gagal@ ($unit)" $?

# retention: 30 fake daily snapshots back to 40 days ago, then the policy the script uses
sisa=$(akar <<'EOF'
set -e
D=$(mktemp -d)
echo x > "$D/x"
for i in $(seq 1 40); do
	bpt-restic backup --quiet --tag bpt --host bpt --time "$(date -d "-$i days" '+%Y-%m-%d 01:30:00')" "$D" >/dev/null
done
rm -rf "$D"
RET=$(sed -n 's/.*forget --quiet --tag bpt --group-by host,tags \(.*\) --prune/\1/p' /usr/local/bin/bpt-cadangan)
# shellcheck disable=SC2086
bpt-restic forget --quiet --tag bpt --group-by host,tags $RET --prune >/dev/null
bpt-restic snapshots --tag bpt --json | jq length
EOF
)
# 40 days back + 2 today: 14 daily (today + 13), weekly and monthly add the older ones; expect 14 < n <= 28
[ -n "$sisa" ] && [ "$sisa" -gt 14 ] && [ "$sisa" -le 28 ]
cek "retensi 14/8/6 memangkas (sisa $sisa snapshot dari 42)" $?

akar <<<"set -a; . /etc/bpt/restic.env; set +a; unset RESTIC_PASSWORD_FILE; restic snapshots --no-cache </dev/null >/dev/null 2>&1"
[ $? != 0 ]
cek "tanpa kata sandi restic, repositori tidak terbaca" $?

[ "$GAGAL" = 0 ] && echo "periksa-cadangan: lulus" || echo "periksa-cadangan: $GAGAL gagal"
[ "$GAGAL" = 0 ]
