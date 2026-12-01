#!/bin/bash
# Read-only checks of role dasar on a host, over SSH as the operator account.
# Usage: deploy/ansible/uji/periksa-dasar.sh <ip> <ssh key> <sudo password file> [user, default deploy]
# One line per check (ok / GAGAL); exit 1 on any failure.
# shellcheck disable=SC2319,SC2181 # `cek <what> $?` reads the [ ] test just before it, by design
set -uo pipefail
export LC_ALL=C
[ $# -ge 3 ] || { sed -n '3p' "$0" | sed 's/^# //'; exit 2; }
IP=$1 KUNCI=$2 SANDI=$3 USR=${4:-deploy}
OPS=(-o BatchMode=yes -o ConnectTimeout=10 -o StrictHostKeyChecking=accept-new -o UserKnownHostsFile="$(dirname "$KUNCI")/known_hosts")
GAGAL=0
ok() { printf 'ok     %s\n' "$1"; }
gagal() { printf 'GAGAL  %s\n' "$1"; GAGAL=$((GAGAL + 1)); }
cek() { if [ "$2" = 0 ]; then ok "$1"; else gagal "$1"; fi; }
jalan() { ssh "${OPS[@]}" -i "$KUNCI" "$USR@$IP" "$@"; }
# sudo with the password on stdin (never on the command line)
sudo_() { jalan "sudo -S -p '' $*" <"$SANDI"; }

jalan true
cek "masuk sebagai $USR dengan kunci" $?

ufw=$(sudo_ ufw status verbose 2>/dev/null)
grep -q '^Status: active' <<<"$ufw"
cek "ufw aktif" $?
grep -q 'Default: deny (incoming)' <<<"$ufw"
cek "ufw default tolak masuk" $?
port=$(awk '/ALLOW IN/ {print $1}' <<<"$ufw" | sed 's/ (v6)//' | sort -u | paste -sd, -)
[ "$port" = "22/tcp,443/tcp,80/tcp" ]
cek "ufw hanya 22, 80, 443 (dapat: $port)" $?

sshd=$(sudo_ sshd -T 2>/dev/null)
for baris in "permitrootlogin no" "passwordauthentication no" "kbdinteractiveauthentication no" "pubkeyauthentication yes"; do
	grep -qx "$baris" <<<"$sshd"
	cek "sshd: $baris" $?
done
ssh -o BatchMode=yes -o ConnectTimeout=10 -o PreferredAuthentications=password -o PubkeyAuthentication=no \
	-o StrictHostKeyChecking=accept-new -o UserKnownHostsFile="$(dirname "$KUNCI")/known_hosts" "$USR@$IP" true 2>/dev/null
[ $? = 255 ]
cek "login sandi ditolak" $?
ssh "${OPS[@]}" -i "$KUNCI" "root@$IP" true 2>/dev/null
[ $? = 255 ]
cek "login root ditolak" $?

sudo_ fail2ban-client status sshd >/dev/null 2>&1
cek "fail2ban jail sshd" $?
! jalan "id -nG" | tr ' ' '\n' | grep -qx docker
cek "$USR tidak di grup docker (grup itu = root tanpa sandi)" $?
sudo_ docker version >/dev/null 2>&1
cek "docker jalan lewat sudo" $?
jalan "swapon --show=NAME --noheadings" | grep -qx /swapfile
cek "swap /swapfile aktif" $?
sudo_ systemctl start bpt-gagal@uji-periksa.service >/dev/null 2>&1 &&
	sudo_ journalctl -t bpt-pantau --since -2min --no-pager 2>/dev/null | grep -q 'Unit uji-periksa gagal'
cek "bpt-gagal@ mengirim peringatan" $?
jalan systemctl is-enabled unattended-upgrades >/dev/null 2>&1
cek "unattended-upgrades aktif" $?
jalan systemctl is-active bpt-pantau.timer >/dev/null 2>&1
cek "timer bpt-pantau aktif" $?
sudo_ /usr/local/bin/bpt-pantau --uji >/dev/null 2>&1
cek "bpt-pantau --uji" $?

# listening on a public address: only 22, 80, 443 (127.0.0.1 / ::1 / 127.0.0.53 are local)
publik=$(jalan "ss -Htln" | awk '{print $4}' | grep -Ev '^(127\.|\[::1\]|\[::ffff:127\.)' | sed 's/.*://' | sort -un | paste -sd, -)
case ",$publik," in
*,22,*) ;;
*) publik="$publik (tanpa 22?)" ;;
esac
grep -Eq '^(22|80|443)(,(22|80|443))*$' <<<"$publik"
cek "port publik hanya 22/80/443 (dapat: $publik)" $?

[ "$GAGAL" = 0 ] && echo "periksa-dasar: lulus" || echo "periksa-dasar: $GAGAL gagal"
[ "$GAGAL" = 0 ]
