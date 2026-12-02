#!/usr/bin/env bash
# Fills inventories/<server>/group_vars/all/rahasia.vault.yml and encrypts it with ansible-vault.
# Typed secrets come from hidden prompts (never argv, the screen or a log). Generated ones (restic password, device
# gate secret, vault password) go only to the clipboard, once each, for the team password manager.
# Keeps dasar_sandi_hash from the plain file; refuses a file that is already encrypted (use ansible-vault edit).
#
# Usage, from deploy/ansible:  ./isi-vault.sh inventories/<server> "[BPT Cloud]"
set -euo pipefail
umask 077

inv=${1:?"Pemakaian: ./isi-vault.sh inventories/<server> \"[Label Bitwarden]\""}
label=${2:?"Label item Bitwarden wajib diisi, misalnya \"[BPT Cloud]\""}
target="$inv/group_vars/all/rahasia.vault.yml"

[[ -f $target ]] || { echo "Berkas tidak ditemukan: $target" >&2; exit 1; }
if head -n1 "$target" | grep -q '^\$ANSIBLE_VAULT'; then
  echo "Berkas sudah terenkripsi. Ubah dengan: ansible-vault edit $target" >&2
  exit 1
fi
hash=$(sed -n 's/^dasar_sandi_hash: *"\{0,1\}\([^" #]*\)"\{0,1\} *\(#.*\)\{0,1\}$/\1/p' "$target")
[[ $hash == \$6\$* ]] || { echo "dasar_sandi_hash tidak ada atau bukan SHA-512 (openssl passwd -6)." >&2; exit 1; }

# tanya VAR "prompt" REGEX: hidden prompt, repeated until the value matches the expected shape.
tanya() {
  local nilai
  while :; do
    IFS= read -rs -p "$2: " nilai
    echo
    [[ $nilai =~ $3 ]] && break
    echo "  Format tidak sesuai, silakan ulangi." >&2
  done
  printf -v "$1" '%s' "$nilai"
}

# buat VAR "item": generates a secret, puts it on the clipboard until Enter, then clears the clipboard.
buat() {
  local nilai
  nilai=$(openssl rand -hex 24)
  printf '%s' "$nilai" | pbcopy
  read -r -p "Rahasia baru ada di clipboard. Simpan di Bitwarden sebagai '$label $2', lalu tekan Enter. " _
  pbcopy </dev/null
  printf -v "$1" '%s' "$nilai"
}

echo "Tempel tiap nilai dari Bitwarden. Ketikan tidak ditampilkan."
tanya cf     "Cloudflare DNS token" '^[A-Za-z0-9_-]{30,100}$'
# a local restic repository (cadangan_repo: /path, the demo) needs no R2 keys
if grep -q '^cadangan_repo: */' "$inv/group_vars/all/vars.yml" 2>/dev/null; then
  r2id="" r2key=""
else
  tanya r2id   "R2 Access Key ID" '^[0-9a-f]{32}$'
  tanya r2key  "R2 Secret Access Key" '^[0-9a-f]{64}$'
fi
tanya tg     "Token bot Telegram monitor" '^[0-9]{6,12}:[A-Za-z0-9_-]{30,}$'
tanya ghcr   "Token GHCR (classic, read:packages)" '^ghp_[A-Za-z0-9]{36}$'

echo
buat restic   "restic password"
echo "  Catat juga sandi restic di satu salinan offline: tanpa sandi ini semua cadangan tidak bisa dibuka."
buat gerbang  "Device gate secret"
buat vaultpw  "Ansible vault password"

kerja=$(mktemp -d)
trap 'rm -rf "$kerja"' EXIT
printf '%s\n' "$vaultpw" >"$kerja/sandi"
{
  printf 'dasar_sandi_hash: "%s"\n' "$hash"
  printf 'vault_perangkat_gerbang: "%s"\n' "$gerbang"
  printf 'vault_restic_password: "%s"\n' "$restic"
  if [[ -n $r2id ]]; then
    printf 'vault_cadangan_env:\n  AWS_ACCESS_KEY_ID: "%s"\n  AWS_SECRET_ACCESS_KEY: "%s"\n  AWS_DEFAULT_REGION: auto\n' "$r2id" "$r2key"
  else
    printf 'vault_cadangan_env: {}\n'
  fi
  printf 'vault_cloudflare_dns_token: "%s"\n' "$cf"
  printf 'vault_ghcr_token: "%s"\n' "$ghcr"
  printf 'pantau_telegram_token: "%s"\n' "$tg"
} >"$kerja/rahasia.yml"

ansible-vault encrypt "$kerja/rahasia.yml" --vault-password-file "$kerja/sandi" --output "$target"
echo
echo "Terenkripsi: $target. Kunci di dalamnya:"
ansible-vault view "$target" --vault-password-file "$kerja/sandi" | grep -o '^[a-z_]*:'
echo "Selanjutnya playbook dijalankan dengan --ask-vault-pass (sandi: '$label Ansible vault password')."
