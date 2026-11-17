#!/bin/bash
# DEV ONLY: a throwaway test CA for the replication gate between two local sites (tools/gerbang_dev.py,
# tools/e2e_salinan.sh). Never use these files on a server: the real gate is nginx with Pertamina's CA (P4).
#
# Usage: tools/ca_dev.sh <folder>      (a folder outside any git repo; created when missing)
#
# Writes into <folder>:
#   ca.crt ca.key                 the test CA (ca.key is only needed to sign the two below)
#   server.crt server.key         the gate's TLS certificate for `localhost` (and 127.0.0.1), signed by the CA
#   klien.crt klien.key           the on-prem client certificate, CN `onprem`, clientAuth, signed by the CA
#   gerbang                       the gate secret (48 hex characters) that gerbang_dev.py sends as X-BPT-Gerbang
# Keys and the gate secret are 0600 from the start (umask 077). It prints the SHA-256 of the client certificate's
# DER, the `sidik` that goes into the cloud's site config `bpt_replikasi_klien`. It refuses to overwrite an existing
# CA (delete the folder to start over: the cloud's `sidik` must then be updated too).
# Python 3.13+ verifies strictly (VERIFY_X509_STRICT): a leaf without an Authority Key Identifier is refused, so
# every certificate carries both key identifiers.
set -euo pipefail
umask 077
dir=${1:?usage: tools/ca_dev.sh <folder>}
mkdir -p "$dir"
dir=$(cd "$dir" && pwd -P)
if git -C "$dir" rev-parse --is-inside-work-tree >/dev/null 2>&1; then
	echo "refused: $dir is inside a git repository (keys must never be committed)" >&2
	exit 2
fi
if [ -e "$dir/ca.key" ]; then
	echo "refused: $dir/ca.key exists (delete the folder to make a new CA)" >&2
	exit 2
fi
# Homebrew's OpenSSL when present (macOS's /usr/bin/openssl is LibreSSL; both work with the config files below)
OPENSSL=$(command -v /opt/homebrew/bin/openssl || command -v openssl)
DAYS=30

cd "$dir"
cat >ca.cnf <<'EOF'
[req]
distinguished_name = dn
prompt = no
[dn]
CN = BPT dev CA (uji, bukan untuk server)
[ext]
basicConstraints = critical, CA:true, pathlen:0
keyUsage = critical, keyCertSign, cRLSign
subjectKeyIdentifier = hash
EOF
cat >server.cnf <<'EOF'
[req]
distinguished_name = dn
prompt = no
[dn]
CN = localhost
[ext]
basicConstraints = critical, CA:false
keyUsage = critical, digitalSignature
extendedKeyUsage = serverAuth
subjectKeyIdentifier = hash
authorityKeyIdentifier = keyid
subjectAltName = DNS:localhost, IP:127.0.0.1
EOF
cat >klien.cnf <<'EOF'
[req]
distinguished_name = dn
prompt = no
[dn]
CN = onprem
[ext]
basicConstraints = critical, CA:false
keyUsage = critical, digitalSignature
extendedKeyUsage = clientAuth
subjectKeyIdentifier = hash
authorityKeyIdentifier = keyid
EOF

kunci() { "$OPENSSL" ecparam -name prime256v1 -genkey -noout -out "$1" && chmod 600 "$1"; }

kunci ca.key
"$OPENSSL" req -new -x509 -key ca.key -days "$DAYS" -config ca.cnf -extensions ext -out ca.crt
for nama in server klien; do
	kunci "$nama.key"
	"$OPENSSL" req -new -key "$nama.key" -config "$nama.cnf" -out "$nama.csr"
	"$OPENSSL" x509 -req -in "$nama.csr" -CA ca.crt -CAkey ca.key -CAcreateserial -days "$DAYS" \
		-extfile "$nama.cnf" -extensions ext -out "$nama.crt"
	"$OPENSSL" verify -CAfile ca.crt "$nama.crt" >/dev/null
	rm -f "$nama.csr"
done
rm -f ca.cnf server.cnf klien.cnf ca.srl
chmod 644 ca.crt server.crt klien.crt
if [ ! -e gerbang ]; then
	"$OPENSSL" rand -hex 24 >gerbang
	chmod 600 gerbang
fi

sidik=$("$OPENSSL" x509 -in klien.crt -outform DER | shasum -a 256 | cut -d' ' -f1)
echo "folder: $dir"
echo "sidik klien.crt (SHA-256 DER): $sidik"
