#!/usr/bin/env bash
# Chosen passwords for the demo logins (as `deploy`, in ~/bpt): asks each one with a hidden prompt, keeps them in
# akun-demo.txt (0600) and applies them now through akun_demo.py. refresh-demo.sh keeps them from then on.
# An empty answer keeps the account's current password (a random one if it has none).
#   ./atur-sandi.sh
set -euo pipefail
cd "$(dirname "$0")"
umask 077
F=akun-demo.txt

if docker ps --format '{{.Names}}' | grep -qx bpt-seed; then
	echo "refresh-demo.sh sedang berjalan. Jalankan lagi setelah selesai (lihat refresh.log)." >&2
	exit 1
fi

declare -A sandi=()
if [ -f "$F" ]; then
	while IFS=$'\t' read -r akun s; do [ -n "$akun" ] && sandi[$akun]=$s; done < "$F"
fi

for akun in Administrator pertamina@example.test mor3@example.test operator@example.test; do
	while :; do
		read -rsp "Sandi $akun (kosong = tidak diubah): " p; echo
		[ -z "$p" ] && break
		if [ ${#p} -lt 8 ] || [[ $p == *$'\t'* ]]; then echo "Minimal 8 karakter, tanpa tab. Ulangi." >&2; continue; fi
		read -rsp "Ulangi sandi $akun: " q; echo
		[ "$p" = "$q" ] && { sandi[$akun]=$p; break; }
		echo "Tidak sama. Ulangi." >&2
	done
done

tmp=$(mktemp ./.akun-demo.XXXXXX)
for akun in "${!sandi[@]}"; do printf '%s\t%s\n' "$akun" "${sandi[$akun]}"; done > "$tmp"
mv "$tmp" "$F"
# Under sudo (an Ansible-built server: deploy is not in the docker group) the file would be root's, and the tools
# container reads it as the stack folder's owner: give it to that owner, still 0600.
chown --reference=. "$F"

if ! out=$(docker compose run --rm -T -v "$PWD:/out" tools bash -c 'cd sites && ../env/bin/python /out/akun_demo.py /out/akun-demo.txt' 2>&1); then
	echo "$out" | tail -20 >&2
	echo "Gagal menerapkan sandi. Sandi sudah tersimpan di $F; jalankan lagi setelah masalahnya beres." >&2
	exit 1
fi
echo "$out" | grep '^akun:'
echo "Selesai. Sandi tersimpan di $PWD/$F (hanya untuk user ini)."
