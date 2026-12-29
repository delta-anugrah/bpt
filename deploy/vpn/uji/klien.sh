#!/bin/bash
# End-to-end test of the VPN on the local test VM (uji/vm.sh naik + site.yml first): four throwaway client VMs run the
# official Tailscale client against Headscale, as a developer, a site PC, the Gate CCTV relay and a technician, and the policy is
# checked: the developer reaches the PC, the PC reaches neither the developer nor the relay, the relay reaches the PC's
# video port 8554 and nothing else, the technician the PC's SSH and nothing else.
#
# Usage: uji/klien.sh naik    create the clients, join them, run the checks
#        uji/klien.sh turun   delete the clients
# Env: UJI_VM (the Headscale VM, default vpn-uji).
set -uo pipefail
export LC_ALL=C

VM=${UJI_VM:-vpn-uji}
DEV=vpn-klien-dev PC=vpn-klien-pc RELAY=vpn-klien-relay TEKNISI=vpn-klien-teknisi DOMAIN=vpn.uji.test
gagal=0
cek() { if [ "$2" -eq 0 ]; then echo "ok     $1"; else echo "GAGAL  $1"; gagal=$((gagal + 1)); fi; }
# multipass exec hangs on a stdin it never closes and on an stdout or stderr sent to /dev/null (nc -z writes its
# answer to stderr): empty stdin, both outputs through cat
mx() { timeout 300 multipass exec "$@" </dev/null 2>&1 | cat; }
srv() { mx "$VM" -- sudo "$@"; }

ip() { multipass info "$1" --format csv | awk -F, 'NR==2 {print $3}'; }

kunci() { # kunci <headscale user>: a single-use pre-auth key valid 10 minutes
	local id
	id=$(srv headscale users list -o json | jq -r --arg u "$1" '.[] | select(.name == $u) | .id')
	srv headscale preauthkeys create --user "$id" --expiration 10m -o json | jq -r .key
}

gabung() { # gabung <vm> <headscale user>
	local vm=$1
	multipass info "$vm" >/dev/null 2>&1 || multipass launch 24.04 --name "$vm" --cpus 1 --memory 512M --disk 5G </dev/null >/dev/null
	# as an argument: `multipass exec` never closes a piped stdin, so `tee` would wait forever
	mx "$vm" -- sudo sh -c "echo '$(srv base64 -w0 /etc/headscale/sendiri.crt)' | base64 -d > /usr/local/share/ca-certificates/vpn-uji.crt"
	mx "$vm" -- sudo update-ca-certificates >/dev/null 2>&1
	mx "$vm" -- sudo sh -c "grep -q '$DOMAIN' /etc/hosts || echo '$(ip "$VM") $DOMAIN' >> /etc/hosts"
	mx "$vm" -- sh -c 'command -v tailscale >/dev/null || curl -fsSL https://tailscale.com/install.sh | sudo sh >/dev/null 2>&1'
	mx "$vm" -- sudo tailscale up --reset --login-server "https://$DOMAIN" --authkey "$(kunci "$2")" --hostname "$vm" --accept-dns=false >/dev/null
}

vpnip() { mx "$1" -- tailscale ip -4 | head -n1; }

naik() {
	command -v jq >/dev/null || { echo "jq wajib ada di mesin ini." >&2; exit 1; }
	gabung "$DEV" "$(srv headscale users list -o json | jq -r '.[0].name')"
	gabung "$PC" pc
	gabung "$RELAY" relay
	gabung "$TEKNISI" teknisi
	local a b c d
	a=$(vpnip "$DEV") b=$(vpnip "$PC") c=$(vpnip "$RELAY") d=$(vpnip "$TEKNISI")
	[[ $a =~ ^100\. && $b =~ ^100\. && $c =~ ^100\. && $d =~ ^100\. ]]
	cek "empat klien dapat alamat VPN ($DEV $a, $PC $b, $RELAY $c, $TEKNISI $d)" $?
	srv headscale nodes list -o json | jq -e 'length == 4 and all(.[]; .online)' >/dev/null
	cek "Headscale melihat 4 perangkat online" $?
	mx "$DEV" -- tailscale ping --c 5 --timeout 5s "$b" >/dev/null 2>&1
	cek "developer menjangkau PC (tailscale ping)" $?
	mx "$DEV" -- ping -c 3 -W 3 "$b" >/dev/null 2>&1
	cek "developer ping PC lewat VPN" $?
	! mx "$PC" -- ping -c 3 -W 3 "$a" >/dev/null 2>&1
	cek "PC TIDAK bisa ping developer (policy)" $?
	! mx "$PC" -- timeout 5 bash -c "echo > /dev/tcp/$a/22" 2>/dev/null
	cek "PC TIDAK bisa membuka SSH developer (policy)" $?
	# the relay: the PC's video port (a listener there; SSH on 22 is already up) and nothing else
	mx "$PC" -- sudo sh -c 'nohup python3 -m http.server -d /tmp 8554 >/dev/null 2>&1 &'
	sleep 2
	mx "$PC" -- nc -z -w 3 127.0.0.1 8554 >/dev/null 2>&1
	cek "pendengar port 8554 hidup di PC" $?
	mx "$DEV" -- nc -z -w 5 "$b" 8554 >/dev/null 2>&1
	cek "developer membuka port 8554 PC" $?
	mx "$DEV" -- nc -z -w 5 "$b" 22 >/dev/null 2>&1
	cek "developer membuka SSH PC" $?
	mx "$RELAY" -- nc -z -w 5 "$b" 8554 >/dev/null 2>&1
	cek "relay membuka port 8554 PC (policy)" $?
	! mx "$RELAY" -- nc -z -w 5 "$b" 22 >/dev/null 2>&1
	cek "relay TIDAK bisa membuka SSH PC (policy)" $?
	# another port with no listener: a closed port and a policy block both fail, so this pins the single-port syntax
	! mx "$RELAY" -- nc -z -w 5 "$b" 8555 >/dev/null 2>&1
	cek "relay TIDAK bisa membuka port 8555 PC (policy: hanya 8554)" $?
	# no ping check here: Tailscale answers an echo from any peer that may open some port on the target, by design
	! mx "$RELAY" -- nc -z -w 5 "$a" 22 >/dev/null 2>&1
	cek "relay TIDAK bisa membuka SSH developer (policy)" $?
	! mx "$PC" -- nc -z -w 5 "$c" 22 >/dev/null 2>&1
	cek "PC TIDAK bisa membuka SSH relay (policy)" $?
	! mx "$PC" -- ping -c 3 -W 3 "$c" >/dev/null 2>&1
	cek "PC TIDAK bisa ping relay (policy)" $?
	mx "$TEKNISI" -- nc -z -w 5 "$b" 22 >/dev/null 2>&1
	cek "teknisi membuka SSH PC (policy)" $?
	! mx "$TEKNISI" -- nc -z -w 5 "$b" 8554 >/dev/null 2>&1
	cek "teknisi TIDAK bisa membuka port 8554 PC (policy: hanya 22)" $?
	! mx "$TEKNISI" -- nc -z -w 5 "$a" 22 >/dev/null 2>&1
	cek "teknisi TIDAK bisa membuka SSH developer (policy)" $?
	! mx "$TEKNISI" -- nc -z -w 5 "$c" 22 >/dev/null 2>&1
	cek "teknisi TIDAK bisa membuka SSH relay (policy)" $?
	! mx "$PC" -- nc -z -w 5 "$d" 22 >/dev/null 2>&1
	cek "PC TIDAK bisa membuka SSH teknisi (policy)" $?
	local derp
	derp=$(mx "$DEV" -- tailscale netcheck 2>/dev/null | sed -n '/DERP latency/,$p')
	grep -q 'bptauto' <<<"$derp"
	cek "relay DERP kita sendiri (bptauto) terlihat di netcheck" $?
	[ "$(grep -Ec '^[[:space:]]*- ' <<<"$derp")" -eq 1 ]
	cek "hanya satu relay, tidak ada milik Tailscale (dapat: $(grep -E '^[[:space:]]*- ' <<<"$derp" | awk '{print $2}' | paste -sd, -))" $?
	if [ "$gagal" -eq 0 ]; then echo "klien: lulus"; else echo "klien: $gagal gagal"; exit 1; fi
}

turun() {
	local vm
	for vm in "$DEV" "$PC" "$RELAY" "$TEKNISI"; do
		multipass list --format csv | cut -d, -f1 | grep -qx "$vm" && multipass delete --purge "$vm"
	done
	srv sh -c 'headscale nodes list -o json | jq -r ".[].id" | xargs -r -n1 headscale nodes delete --force -i' >/dev/null 2>&1 || true
	echo "Klien uji dihapus."
}

case ${1:-} in
naik) naik ;;
turun) turun ;;
*) sed -n '6,7p' "$0" | sed 's/^# \{0,1\}//'; exit 2 ;;
esac
