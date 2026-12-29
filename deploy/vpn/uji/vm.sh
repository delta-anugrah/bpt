#!/bin/bash
# Local test target for the playbook: one Multipass VM (Ubuntu 24.04) plus everything a run needs, all throwaway and
# outside the repo in $UJI_DIR (default ~/.cache/ansible-uji-vpn): an SSH key, the inventory and a plaintext test vault.
#
# Usage: uji/vm.sh naik     create the VM (or start it) and write $UJI_DIR
#        uji/vm.sh turun    delete the VM and $UJI_DIR
#        uji/vm.sh ip       print the VM's IPv4
# Env: UJI_VM (default vpn-uji; only that VM is ever touched), UJI_DIR, UJI_CPU and UJI_RAM (default 1 and 1G, like the droplet).
# Extra inventory vars for the project's own role: put them in $UJI_DIR/ekstra.yml (pass with -e @$UJI_DIR/ekstra.yml).
set -euo pipefail
umask 077
export LC_ALL=C

VM=${UJI_VM:-vpn-uji}
UJI_DIR=${UJI_DIR:-$HOME/.cache/ansible-uji-vpn}
UJI_CPU=${UJI_CPU:-1} UJI_RAM=${UJI_RAM:-1G}

ip() { multipass info "$VM" --format csv | awk -F, 'NR==2 {print $3}'; }

naik() {
	mkdir -p "$UJI_DIR"
	[ -f "$UJI_DIR/kunci" ] || ssh-keygen -q -t ed25519 -N "" -C "$VM" -f "$UJI_DIR/kunci"
	if ! multipass info "$VM" >/dev/null 2>&1; then
		printf '#cloud-config\nssh_authorized_keys:\n  - %s\n' "$(cat "$UJI_DIR/kunci.pub")" >"$UJI_DIR/cloud-init.yml"
		echo "Membuat VM $VM (Ubuntu 24.04, $UJI_CPU CPU, $UJI_RAM, 20 GB)."
		multipass launch 24.04 --name "$VM" --cpus "$UJI_CPU" --memory "$UJI_RAM" --disk 20G --cloud-init "$UJI_DIR/cloud-init.yml"
	else
		multipass start "$VM"
	fi
	local alamat
	alamat=$(ip)
	ssh-keygen -R "$alamat" >/dev/null 2>&1 || true

	# a second person's account (own key, own sudo password), for the per-person checks
	[ -f "$UJI_DIR/kunci-cadang" ] || ssh-keygen -q -t ed25519 -N "" -C "$VM-cadang" -f "$UJI_DIR/kunci-cadang"
	# the address this machine reaches the VM from: allowed to 80/443 like an uptime monitor would be
	local asal="" u _
	for _ in $(seq 30); do
		for u in ubuntu deploy; do
			asal=$(ssh -i "$UJI_DIR/kunci" -o BatchMode=yes -o ConnectTimeout=5 -o StrictHostKeyChecking=accept-new \
				-o UserKnownHostsFile="$UJI_DIR/known_hosts" "$u@$alamat" 'echo "${SSH_CLIENT%% *}"' 2>/dev/null) && break 2
		done
		sleep 2
	done
	[[ $asal =~ ^[0-9.]+$ ]] || { echo "Tidak bisa SSH ke VM $alamat untuk membaca alamat mesin ini." >&2; exit 1; }

	if [ ! -f "$UJI_DIR/rahasia.yml" ]; then
		local sandi sandi2
		sandi=$(openssl rand -hex 12) sandi2=$(openssl rand -hex 12)
		printf '%s\n' "$sandi" >"$UJI_DIR/sandi-deploy"
		printf '%s\n' "$sandi2" >"$UJI_DIR/sandi-cadang"
		# the VM's OpenSSL 3 (macOS's LibreSSL has no `passwd -6`)
		cat >"$UJI_DIR/rahasia.yml" <<EOF
# THROWAWAY test values for the local VM only (uji/vm.sh). A real server uses an ansible-vault file.
dasar_sandi_hash:
  deploy: "$(printf '%s\n' "$sandi" | multipass exec "$VM" -- openssl passwd -6 -stdin)"
  cadang: "$(printf '%s\n' "$sandi2" | multipass exec "$VM" -- openssl passwd -6 -stdin)"
pantau_telegram_token: ""
EOF
	fi
	cat >"$UJI_DIR/hosts.yml" <<EOF
# Local test VM (uji/vm.sh); regenerated on every naik. Like a real server: the inventory names the operator, and
# only the first run passes the cloud image's account (-e ansible_user=ubuntu; root on a droplet)
all:
  hosts:
    $VM:
      ansible_host: $alamat
      ansible_user: deploy
      ansible_ssh_private_key_file: $UJI_DIR/kunci
      ansible_ssh_common_args: "-o StrictHostKeyChecking=accept-new -o UserKnownHostsFile=$UJI_DIR/known_hosts"
  vars:
    dasar_users:
      - nama: deploy
        kunci: ["$(cat "$UJI_DIR/kunci.pub")"]
      - nama: cadang
        kunci: ["$(cat "$UJI_DIR/kunci-cadang.pub")"]
    dasar_swap_mb: 1024
    headscale_sertifikat: sendiri
    headscale_domain: vpn.uji.test
    headscale_ipv4: $alamat
    headscale_developer: [deploy]
    headscale_teknisi: [teknisi]
EOF
	echo "VM $VM siap di $alamat (mesin ini dilihat sebagai $asal). Inventori: $UJI_DIR/hosts.yml, rahasia uji: $UJI_DIR/rahasia.yml"
}

turun() {
	# by the list, not `multipass info`: info needs SSH into the VM, which a broken test VM may refuse
	if multipass list --format csv | cut -d, -f1 | grep -qx "$VM"; then
		multipass delete --purge "$VM"
	fi
	case $UJI_DIR in
	"$HOME"/.cache/ansible-uji*) rm -r "${UJI_DIR:?}" 2>/dev/null || true ;;
	*) echo "Folder $UJI_DIR tidak dihapus otomatis (di luar ~/.cache/ansible-uji)." ;;
	esac
	echo "VM $VM dihapus."
}

case ${1:-} in
naik) naik ;;
turun) turun ;;
ip) ip ;;
*)
	sed -n '5,7p' "$0" | sed 's/^# \{0,1\}//'
	exit 2
	;;
esac
