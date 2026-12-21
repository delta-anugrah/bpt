#!/usr/bin/env bash
# tanya/buat assign by name (printf -v), which shellcheck cannot follow.
# shellcheck disable=SC2154
# Fills inventories/<server>/group_vars/all/rahasia.vault.yml and encrypts it with ansible-vault. Run it in your own
# terminal (macOS: it uses pbcopy).
# VPN server copy of the template's script: no role cadangan or web here, so it asks only for the Telegram token.
# Typed secrets come from hidden prompts (never argv, the screen or a log). The generated vault password goes only to
# the clipboard, once, for the team password manager.
# Keeps dasar_sandi_hash (a single string or a per-account map) from the plain file; refuses a file that is already encrypted (use ansible-vault edit).
#
# Usage:  ./isi-vault.sh inventories/<server> "[Password manager label]"
set -euo pipefail
umask 077

inv=${1:?"Pemakaian: ./isi-vault.sh inventories/<server> \"[Label password manager]\""}
label=${2:?"Label item password manager wajib diisi, misalnya \"[Server X]\""}
target="$inv/group_vars/all/rahasia.vault.yml"

[[ -f $target ]] || { echo "Berkas tidak ditemukan: $target" >&2; exit 1; }
if head -n1 "$target" | grep -q '^\$ANSIBLE_VAULT'; then
  echo "Berkas sudah terenkripsi. Ubah dengan: ansible-vault edit $target" >&2
  exit 1
fi
# dasar_sandi_hash: the key line plus its indented lines (a single string, or one hash per account), kept verbatim
# (comment lines inside the block are dropped; a flow map `{a: ...}` is not supported)
blok=$(awk '/^dasar_sandi_hash:/ {ada=1; print; next} ada && /^[ \t]*#/ {next} ada && /^[ \t]/ {print; next} {ada=0}' "$target")
# every value (the key line's own, or each account's) must be a SHA-512 crypt hash; an empty one is refused
printf '%s\n' "$blok" | awk '
  { v = $0; sub(/^[^:]*:[ \t]*/, "", v); sub(/[ \t]+#.*$/, "", v); gsub(/"/, "", v) }
  NR == 1 && v == "" { next }
  { n++; if (v !~ /^\$6\$[^ ]+$/) salah = 1 }
  END { exit (n == 0 || salah) }' ||
  { echo "dasar_sandi_hash tidak ada atau bukan SHA-512 (openssl passwd -6), satu string atau per akun." >&2; exit 1; }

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
  read -r -p "Rahasia baru ada di clipboard. Simpan di password manager sebagai '$label $2', lalu tekan Enter. " _
  pbcopy </dev/null
  printf -v "$1" '%s' "$nilai"
}

echo "Tempel tiap nilai dari password manager. Ketikan tidak ditampilkan."
tanya tg "Token bot Telegram monitor (kosongkan: alert hanya di journal)" '^$|^[0-9]{6,12}:[A-Za-z0-9_-]{30,}$'

echo
buat vaultpw  "Ansible vault password"

kerja=$(mktemp -d)
trap 'rm -rf "$kerja"' EXIT
printf '%s\n' "$vaultpw" >"$kerja/sandi"
{
  printf '%s\n' "$blok"
  printf 'pantau_telegram_token: "%s"\n' "$tg"
} >"$kerja/rahasia.yml"

ansible-vault encrypt "$kerja/rahasia.yml" --vault-password-file "$kerja/sandi" --output "$target"
echo
echo "Terenkripsi: $target. Kunci di dalamnya:"
ansible-vault view "$target" --vault-password-file "$kerja/sandi" | grep -o '^[a-z_]*:'
echo "Selanjutnya playbook dijalankan dengan --ask-vault-pass (sandi: '$label Ansible vault password')."
