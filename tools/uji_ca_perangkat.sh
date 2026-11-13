#!/bin/bash
# Self-test of tools/ca_perangkat.sh (the device CA: an offline root and a pathlen 0 intermediate), in a scratch folder.
# Usage: tools/uji_ca_perangkat.sh <new scratch folder>
# It builds <folder>/ca with `root`, `turunan` and `uji`, checks every rule of the tool and ends with
# `uji_ca_perangkat: lulus` (exit 1 on any failure). Reuses the test helpers of ca_replikasi.sh (sourced).
set -euo pipefail
umask 077
export LC_ALL=C

SINI=$(cd "$(dirname "$0")" && pwd -P)
# shellcheck source=ca_replikasi.sh
source "$SINI/ca_replikasi.sh"
PERANGKAT=$SINI/ca_perangkat.sh

folder=${1:?usage: tools/uji_ca_perangkat.sh <new scratch folder>}
mkdir -p "$folder"
folder=$(cd "$folder" && pwd -P)
C=$folder/ca

# whole days until the CRL's nextUpdate
hari_crl() {
	python3 -c 'import sys
from datetime import datetime, timezone
t = " ".join(sys.argv[1].split("=", 1)[-1].split())
w = datetime.strptime(t, "%b %d %H:%M:%S %Y GMT").replace(tzinfo=timezone.utc)
print(int((w - datetime.now(timezone.utc)).total_seconds() // 86400))' "$("$OPENSSL" crl -in "$1" -noout -nextupdate)"
}
# harus_antara <deskripsi> <nilai> <min> <maks>
harus_antara() {
	if [ "$2" -ge "$3" ] && [ "$2" -le "$4" ]; then ok "$1 ($2)"; else tidak "$1 ($2, harus $3-$4)"; fi
}
sama() {
	if [ "$2" = "$3" ]; then ok "$1"; else tidak "$1 (beda)"; fi
}
nginx_lihat() {
	"$OPENSSL" verify -crl_check_all -CAfile perangkat-rantai.crt -CRLfile perangkat-crl.pem "$@" 2>&1 || true
}

"$PERANGKAT" root "$C"
"$PERANGKAT" turunan "$C"
"$PERANGKAT" uji "$C"
cd "$C"

echo "root"
teks=$("$OPENSSL" x509 -in root/ca.crt -noout -text)
harus_ada "root CN" "$teks" "CN *= *PERTA PAS Perangkat Root CA"
harus_ada "root pathlen 1" "$teks" "pathlen: *1"
harus_masa root/ca.crt 3649 3651

echo "turunan"
teks=$("$OPENSSL" x509 -in turunan/ca.crt -noout -text)
harus_ada "turunan CN" "$teks" "Subject:.*PERTA PAS Perangkat CA 1"
harus_ada "turunan diterbitkan root" "$teks" "Issuer:.*PERTA PAS Perangkat Root CA"
harus_ada "turunan CA pathlen 0" "$teks" "CA:TRUE, pathlen: *0"
harus_ada "turunan keyUsage" "$teks" "Certificate Sign, CRL Sign"
harus_ada "turunan Authority Key Identifier" "$teks" "Authority Key Identifier"
harus_masa turunan/ca.crt 729 731

echo "rantai dan CRL"
hasil=$("$OPENSSL" verify -x509_strict -CAfile root/ca.crt -untrusted turunan/ca.crt turunan/klien-uji.crt 2>&1 || true)
harus_ada "rantai terverifikasi (strict)" "$hasil" "turunan/klien-uji.crt: OK"
harus_masa turunan/klien-uji.crt 89 91
hasil=$(nginx_lihat turunan/klien-uji.crt)
harus_ada "pandangan nginx: OK" "$hasil" ": OK"
hasil=$(nginx_lihat turunan/klien-dicabut.crt)
harus_ada "klien dicabut ditolak" "$hasil" "certificate revoked"
hasil=$(nginx_lihat turunan/klien-kedaluwarsa.crt)
harus_ada "klien kedaluwarsa ditolak" "$hasil" "certificate has expired"
hasil=$(nginx_lihat turunan/liar/klien-liar.crt)
harus_ada "klien CA lain ditolak" "$hasil" "unable to get local issuer"

echo "pathlen 0 ditegakkan"
P=$folder/pl
mkdir "$P"
"$OPENSSL" ecparam -name prime256v1 -genkey -noout -out "$P/sub.key"
"$OPENSSL" req -new -key "$P/sub.key" -subj "/CN=sub" -out "$P/sub.csr"
(cd turunan && "$OPENSSL" ca -batch -config openssl.cnf -extensions sub_ca_ext -days 30 -notext -in "$P/sub.csr" -out "$P/sub.crt" 2>/dev/null)
"$OPENSSL" ecparam -name prime256v1 -genkey -noout -out "$P/leaf.key"
"$OPENSSL" req -new -key "$P/leaf.key" -subj "/CN=leaf" -out "$P/leaf.csr"
cat >"$P/leaf.ext" <<EOF
basicConstraints = critical, CA:false
keyUsage = critical, digitalSignature
extendedKeyUsage = clientAuth
subjectKeyIdentifier = hash
authorityKeyIdentifier = keyid
EOF
"$OPENSSL" x509 -req -in "$P/leaf.csr" -CA "$P/sub.crt" -CAkey "$P/sub.key" -CAcreateserial -days 30 -extfile "$P/leaf.ext" -out "$P/leaf.crt" 2>/dev/null
cat turunan/ca.crt "$P/sub.crt" >"$P/tidak-dipercaya.pem"
hasil=$("$OPENSSL" verify -CAfile root/ca.crt -untrusted "$P/tidak-dipercaya.pem" "$P/leaf.crt" 2>&1 || true)
harus_ada "CA di bawah turunan ditolak" "$hasil" "path length constraint exceeded"

echo "file yang keluar dari folder"
sama "rantai = turunan + root" "$(cat perangkat-rantai.crt)" "$(cat turunan/ca.crt root/ca.crt)"
harus_ada "rantai berisi 2 sertifikat" "$(grep -c 'BEGIN CERTIFICATE' perangkat-rantai.crt)" "^2$"
harus_ada "crl berisi 2 CRL" "$(grep -c 'BEGIN X509 CRL' perangkat-crl.pem)" "^2$"
harus_kunci bpt_ca_perangkat.pem
sama "bundel: kunci, sertifikat, sertifikat" "$(grep -- '-----BEGIN' bpt_ca_perangkat.pem)" "-----BEGIN PRIVATE KEY-----
-----BEGIN CERTIFICATE-----
-----BEGIN CERTIFICATE-----"
kunci_bundel=$("$OPENSSL" pkey -in bpt_ca_perangkat.pem -pubout)
sama "kunci bundel = kunci turunan" "$kunci_bundel" "$("$OPENSSL" x509 -in turunan/ca.crt -noout -pubkey)"
if [ "$kunci_bundel" != "$("$OPENSSL" pkey -in root/ca.key -pubout)" ]; then ok "bundel tanpa kunci root"; else tidak "bundel memuat kunci root"; fi
sama "bundel: sertifikat ke-2 = turunan" "$(sed -n '/BEGIN CERTIFICATE/,/END CERTIFICATE/p' bpt_ca_perangkat.pem | sed -n '1,/END CERTIFICATE/p')" "$(cat turunan/ca.crt)"

echo "kunci dan folder"
for f in root/ca.key turunan/ca.key turunan/klien-uji.key; do
	harus_kunci "$f"
done
sama "folder mode 700" "$(mode_file .)" 700

echo "crl diterbitkan ulang"
"$PERANGKAT" crl "$C" >/dev/null
harus_antara "crl turunan" "$(hari_crl turunan/crl.pem)" 364 365
harus_antara "crl root" "$(hari_crl root/crl.pem)" 364 365
hasil=$(nginx_lihat turunan/klien-dicabut.crt)
harus_ada "klien dicabut tetap ditolak" "$hasil" "certificate revoked"
hasil=$(nginx_lihat turunan/klien-uji.crt)
harus_ada "klien uji tetap OK" "$hasil" ": OK"

echo "sidik"
hasil=$("$PERANGKAT" sidik turunan/klien-uji.crt)
sama "sidik = SHA-256 DER" "$hasil" "$("$OPENSSL" x509 -in turunan/klien-uji.crt -outform DER | shasum -a 256 | cut -d' ' -f1)"
if printf '%s' "$hasil" | grep -Eq '^[0-9a-f]{64}$'; then ok "sidik huruf kecil, 64 karakter"; else tidak "sidik bukan 64 hex huruf kecil"; fi

echo "penolakan"
harus_ditolak "root dua kali" "$PERANGKAT" root "$C"
harus_ditolak "turunan dua kali" "$PERANGKAT" turunan "$C"
harus_ditolak "turunan tanpa root" "$PERANGKAT" turunan "$folder/tanpa-root"
harus_ditolak "root di dalam repo git" "$PERANGKAT" root "$SINI/ca-ditolak"
if [ -e "$SINI/ca-ditolak" ]; then tidak "folder di repo git sempat dibuat"; else ok "folder di repo git tidak dibuat"; fi
harus_ditolak "uji dua kali" "$PERANGKAT" uji "$C"

if [ "$GAGAL" = 0 ]; then
	echo "uji_ca_perangkat: lulus"
else
	echo "uji_ca_perangkat: gagal" >&2
	exit 1
fi
