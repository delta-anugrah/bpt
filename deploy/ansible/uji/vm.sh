#!/bin/bash
# Local test target for the playbook: one Multipass VM (Ubuntu 24.04) plus everything a run needs, all throwaway and
# outside the repo in $UJI_DIR (default ~/.cache/bpt-infra-uji): an SSH key, the inventory, a plaintext test vault,
# a device CA (tools/ca_perangkat.sh root, turunan, uji) and the bpt image as a tar.
#
# Usage: deploy/ansible/uji/vm.sh naik     create the VM (or start it) and write $UJI_DIR
#        deploy/ansible/uji/vm.sh turun    delete the VM and $UJI_DIR
#        deploy/ansible/uji/vm.sh ip       print the VM's IPv4
# Env: UJI_DIR, UJI_CPU and UJI_RAM (default 2 and 4G, the cloud droplet), UJI_IMAGE (a local arm64 image, default bpt:local: the published image is amd64-only, this Mac's VM
# is arm64). Only the VM named bpt-infra-uji is ever touched.
set -euo pipefail
umask 077
export LC_ALL=C

VM=bpt-infra-uji
UJI_DIR=${UJI_DIR:-$HOME/.cache/bpt-infra-uji}
UJI_IMAGE=${UJI_IMAGE:-bpt:local}
# the cloud droplet's size by default; the 2 GB demo test: UJI_CPU=1 UJI_RAM=2G
UJI_CPU=${UJI_CPU:-2} UJI_RAM=${UJI_RAM:-4G}
REPO=$(cd "$(dirname "$0")/../../.." && pwd -P)

ip() { multipass info "$VM" --format csv | awk -F, 'NR==2 {print $3}'; }

naik() {
	mkdir -p "$UJI_DIR"
	[ -f "$UJI_DIR/kunci" ] || ssh-keygen -q -t ed25519 -N "" -C bpt-infra-uji -f "$UJI_DIR/kunci"
	if ! multipass info "$VM" >/dev/null 2>&1; then
		printf '#cloud-config\nssh_authorized_keys:\n  - %s\n' "$(cat "$UJI_DIR/kunci.pub")" >"$UJI_DIR/cloud-init.yml"
		echo "Membuat VM $VM (Ubuntu 24.04, $UJI_CPU CPU, $UJI_RAM, 40 GB)."
		multipass launch 24.04 --name "$VM" --cpus "$UJI_CPU" --memory "$UJI_RAM" --disk 40G --cloud-init "$UJI_DIR/cloud-init.yml"
	else
		multipass start "$VM"
	fi
	local alamat
	alamat=$(ip)
	ssh-keygen -R "$alamat" >/dev/null 2>&1 || true

	if [ ! -f "$UJI_DIR/ca-perangkat/perangkat-rantai.crt" ]; then
		"$REPO/tools/ca_perangkat.sh" root "$UJI_DIR/ca-perangkat"
		"$REPO/tools/ca_perangkat.sh" turunan "$UJI_DIR/ca-perangkat"
		"$REPO/tools/ca_perangkat.sh" uji "$UJI_DIR/ca-perangkat"
	fi
	# Desk's client CA, standing in for Cloudflare's origin-pull CA (Authenticated Origin Pulls), and its client. OpenSSL,
	# not macOS's LibreSSL: that one makes a v1 CA without basicConstraints, which nginx refuses to verify against
	if [ ! -f "$UJI_DIR/klien-desk/klien.crt" ]; then
		local o=${OPENSSL:-/opt/homebrew/bin/openssl} d="$UJI_DIR/klien-desk"
		mkdir -p "$d"
		"$o" req -x509 -newkey ec -pkeyopt ec_paramgen_curve:P-256 -nodes -days 365 -subj "/CN=uji origin pull CA" \
			-addext "basicConstraints=critical,CA:TRUE" -addext "keyUsage=critical,keyCertSign,cRLSign" \
			-keyout "$d/ca.key" -out "$d/ca.pem" 2>/dev/null
		"$o" req -x509 -newkey ec -pkeyopt ec_paramgen_curve:P-256 -nodes -days 365 -subj "/CN=uji origin pull" \
			-CA "$d/ca.pem" -CAkey "$d/ca.key" -addext "basicConstraints=critical,CA:FALSE" \
			-addext "extendedKeyUsage=clientAuth" -keyout "$d/klien.key" -out "$d/klien.crt" 2>/dev/null
	fi
	if [ ! -f "$UJI_DIR/bpt-image.tar" ]; then
		echo "Menyimpan image $UJI_IMAGE ke $UJI_DIR/bpt-image.tar."
		docker save -o "$UJI_DIR/bpt-image.tar" "$UJI_IMAGE"
	fi
	if [ ! -f "$UJI_DIR/rahasia.yml" ]; then
		local sandi
		sandi=$(openssl rand -hex 12)
		# the VM's OpenSSL 3 (macOS's LibreSSL has no `passwd -6`)
		printf '%s\n' "$sandi" >"$UJI_DIR/sandi-deploy"
		cat >"$UJI_DIR/rahasia.yml" <<EOF
# THROWAWAY test values for the local VM only (deploy/ansible/uji/vm.sh). A real server uses an ansible-vault file.
dasar_sandi_hash: "$(printf '%s\n' "$sandi" | multipass exec "$VM" -- openssl passwd -6 -stdin)"
vault_perangkat_gerbang: "$(openssl rand -hex 24)"
vault_restic_password: "$(openssl rand -hex 24)"
vault_cadangan_env: {}
vault_cloudflare_dns_token: ""
vault_ghcr_token: ""
pantau_telegram_token: ""
EOF
	fi
	cat >"$UJI_DIR/hosts.yml" <<EOF
# Local test VM (deploy/ansible/uji/vm.sh); regenerated on every naik. Like a real server: the inventory names the
# operator, and only the first run passes the cloud image's account (-e ansible_user=ubuntu; root on a droplet)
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
    bpt_image: $UJI_IMAGE
    app_image_arsip: $UJI_DIR/bpt-image.tar
    bpt_situs: bpt.uji.test
    bpt_perangkat_host: perangkat.uji.test
    app_company: PT Uji Cloud
    app_abbr: UJC
    app_sertifikat: sendiri
    app_ca_perangkat_bundle: $UJI_DIR/ca-perangkat/bpt_ca_perangkat.pem
    app_perangkat_rantai: $UJI_DIR/ca-perangkat/perangkat-rantai.crt
    app_perangkat_crl: $UJI_DIR/ca-perangkat/perangkat-crl.pem
    app_klien_ca: $UJI_DIR/klien-desk/ca.pem
    cadangan_repo: /var/backups/bpt-restic
EOF
	echo "VM $VM siap di $alamat. Inventori: $UJI_DIR/hosts.yml, rahasia uji: $UJI_DIR/rahasia.yml"
}

turun() {
	if multipass info "$VM" >/dev/null 2>&1; then
		multipass delete --purge "$VM"
	fi
	case $UJI_DIR in
	"$HOME"/.cache/bpt-infra-uji*) rm -r "${UJI_DIR:?}" 2>/dev/null || true ;;
	*) echo "Folder $UJI_DIR tidak dihapus otomatis (di luar ~/.cache/bpt-infra-uji)." ;;
	esac
	echo "VM $VM dihapus."
}

case ${1:-} in
naik) naik ;;
turun) turun ;;
ip) ip ;;
*)
	sed -n '6,10p' "$0" | sed 's/^# \{0,1\}//'
	exit 2
	;;
esac
