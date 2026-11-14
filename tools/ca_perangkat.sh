#!/bin/bash
# PRIVATE CA for the site PCs' device certificates (integrasi lokasi, Fase 1): an OFFLINE root and an intermediate the
# cloud signs with. The folder it writes holds both private keys. Keep the whole folder offline (a laptop that is not
# on the server) and out of git (the tool refuses a folder inside a git repository). Only three files leave it: the
# intermediate's signer bundle for the cloud, and the chain and the CRL file for nginx. The root key never leaves.
# Built on tools/ca_replikasi.sh (sourced for its helpers).
#
# Usage: tools/ca_perangkat.sh <subcommand> ...
#   root <folder>      root/: CN `PERTA PAS Perangkat Root CA`, EC P-256, pathlen 1, 3650 days, CRL 365 days
#   turunan <folder>   turunan/: CN `PERTA PAS Perangkat CA 1`, CA pathlen 0, 730 days, signed by the root's `openssl ca`
#                      (so the root can revoke it); then writes the three files below
#   crl <folder>       re-issues the root's and the intermediate's CRL (365 days) and perangkat-crl.pem
#   uji <folder>       TEST FIXTURES ONLY: turunan/klien-uji.* (valid, 90 days), klien-kedaluwarsa.*, klien-dicabut.*
#                      (revoked, in perangkat-crl.pem) and a second, unrelated CA in turunan/liar/ with klien-liar.*
#   sidik <cert file>  prints the SHA-256 of the certificate's DER (lowercase hex)
# Files that leave the folder: bpt_ca_perangkat.pem (0600: the intermediate's key as unencrypted PKCS#8, its
# certificate, the root certificate; for the cloud's private site file), perangkat-rantai.crt (intermediate + root) and
# perangkat-crl.pem (root CRL + intermediate CRL; nginx's ssl_crl checks every level) for nginx (0644).
# Keys are 0600 and the folder 0700 from the start (umask 077). The self-test is tools/uji_ca_perangkat.sh.
set -euo pipefail
umask 077
export LC_ALL=C

SINI=$(cd "$(dirname "$0")" && pwd -P)
# shellcheck source=ca_replikasi.sh
source "$SINI/ca_replikasi.sh"
# after the source, so these override its defaults (the lifetimes of the replication CA)
HARI_CA=3650
HARI_TURUNAN=730
HARI_LEAF=90
HARI_CRL=365

# Resolves a folder that may not exist yet, after the git check: sets $base.
pilih_folder() {
	tolak_git "$1"
	if [ ! -d "$1" ]; then
		mkdir -p "$1"
		chmod 700 "$1"
	fi
	base=$(cd "$1" && pwd -P)
}

# perangkat-rantai.crt and perangkat-crl.pem, from the two CA folders.
gabung() {
	cd "$base"
	cat turunan/ca.crt root/ca.crt >perangkat-rantai.crt
	cat root/crl.pem turunan/crl.pem >perangkat-crl.pem
	chmod 644 perangkat-rantai.crt perangkat-crl.pem
}

# bpt_ca_perangkat.pem: exactly the intermediate's key (PKCS#8), its certificate and the root's, in this order.
bundel() {
	cd "$base"
	"$OPENSSL" pkcs8 -topk8 -nocrypt -in turunan/ca.key >bpt_ca_perangkat.pem
	cat turunan/ca.crt root/ca.crt >>bpt_ca_perangkat.pem
	chmod 600 bpt_ca_perangkat.pem
}

cmd_root() {
	pilih_folder "${1:?usage: tools/ca_perangkat.sh root <folder>}"
	if [ -e "$base/root/ca.key" ]; then
		ditolak "$base/root/ca.key sudah ada (root lama tidak ditimpa; semua sertifikat perangkat bergantung padanya)"
	fi
	mkdir -p "$base/root"
	cd "$base/root"
	buat_ca "PERTA PAS Perangkat Root CA" 1
	echo "folder CA: $base"
	echo "root dibuat: $base/root/ca.key (berlaku $HARI_CA hari). Simpan folder ini offline, kunci root tidak pernah ke server."
}

cmd_turunan() {
	local folder=${1:?usage: tools/ca_perangkat.sh turunan <folder>}
	tolak_git "$folder"
	[ -e "$folder/root/ca.key" ] || ditolak "$folder/root/ca.key tidak ada; jalankan root dulu"
	base=$(cd "$folder" && pwd -P)
	if [ -e "$base/turunan/ca.key" ]; then
		ditolak "$base/turunan/ca.key sudah ada (CA turunan lama tidak ditimpa; perangkat yang sudah ada bergantung padanya)"
	fi
	mkdir -p "$base/turunan"
	cd "$base/turunan"
	siapkan_ca "PERTA PAS Perangkat CA 1"
	"$OPENSSL" req -new -key ca.key -subj "/CN=PERTA PAS Perangkat CA 1" -config openssl.cnf -out ca.csr
	cd "$base/root"
	senyap "$OPENSSL" ca -batch -config openssl.cnf -extensions sub_ca_ext -days "$HARI_TURUNAN" -notext \
		-in ../turunan/ca.csr -out ../turunan/ca.crt
	rm -f ../turunan/ca.csr
	chmod 644 ../turunan/ca.crt
	cd "$base/turunan"
	terbitkan_crl
	gabung
	bundel
	echo "turunan dibuat: $base/turunan/ca.crt (berlaku $HARI_TURUNAN hari; pembaruannya belum dibuat)"
	echo "ke server: salin $base/bpt_ca_perangkat.pem ke sites/<situs>/private/bpt_ca_perangkat.pem (mode 0600), lalu"
	echo "  bench --site <situs> set-config bpt_ca_perangkat <path file itu>"
	echo "ke nginx (/etc/nginx/bpt/): $base/perangkat-rantai.crt dan $base/perangkat-crl.pem"
}

cmd_crl() {
	local folder=${1:?usage: tools/ca_perangkat.sh crl <folder>}
	tolak_git "$folder"
	[ -e "$folder/root/ca.key" ] && [ -e "$folder/turunan/ca.key" ] || ditolak "$folder belum punya root dan turunan"
	base=$(cd "$folder" && pwd -P)
	(cd "$base/root" && terbitkan_crl)
	(cd "$base/turunan" && terbitkan_crl)
	gabung
	echo "crl diterbitkan ulang di $base (berlaku $HARI_CRL hari). Salin perangkat-crl.pem ke nginx sebelum yang lama lewat."
}

cmd_uji_perangkat() {
	local folder=${1:?usage: tools/ca_perangkat.sh uji <folder>}
	# resolved first: ca_replikasi.sh's cmd_uji (kedaluwarsa, dicabut and liar/ in turunan/) moves into that folder,
	# which breaks a relative path
	base=$(cd "$folder" && pwd -P)
	cmd_uji "$base/turunan"
	buat_leaf klien uji
	gabung
	echo "klien-uji ada di $base/turunan (berlaku $HARI_LEAF hari)"
}

sub=${1:-}
[ $# -gt 0 ] && shift
case "$sub" in
root) cmd_root "$@" ;;
turunan) cmd_turunan "$@" ;;
crl) cmd_crl "$@" ;;
uji) cmd_uji_perangkat "$@" ;;
sidik) sidik "${1:?usage: tools/ca_perangkat.sh sidik <cert file>}" ;;
*)
	echo "subperintah tidak dikenal: ${sub:-(kosong)}" >&2
	pakai
	;;
esac
