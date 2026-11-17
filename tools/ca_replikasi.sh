#!/bin/bash
# PRIVATE CA for the replication gate (P4): the certificates nginx's mTLS gate trusts on the BPT cloud.
# The folder it writes holds the CA's private key. Keep it off the server and out of git (the tool refuses a folder
# inside a git repository). Unlike tools/ca_dev.sh (a throwaway CA for two local sites) this one keeps an `openssl ca`
# database, so it can revoke and publish a CRL.
#
# Usage: tools/ca_replikasi.sh <subcommand> ...
#   init <folder>                  ca.key, ca.crt (CN `BPT Replikasi CA`, 825 days, pathlen 0), the `openssl ca` database
#                                  (index.txt, serial, crlnumber, newcerts/, openssl.cnf) and an empty crl.pem
#   server <folder> <hostname>     server-<hostname>.{key,crt}: serverAuth, SAN DNS only, 365 days
#   klien <folder> <cn>            klien-<cn>.{key,crt}: clientAuth, 365 days; prints the `sidik`
#   cabut <folder> <cert file>     revokes a certificate and rewrites crl.pem
#   crl <folder>                   re-issues crl.pem (valid 365 days; the runbook renews it before it lapses)
#   uji <folder>                   TEST FIXTURES ONLY: klien-kedaluwarsa.* (expired), klien-dicabut.* (revoked) and a
#                                  second, unrelated CA in <folder>/liar/ with klien-liar.*
#   sidik <cert file>              prints the SHA-256 of the certificate's DER (lowercase hex), the cloud's `sidik`
#   periksa <scratch folder>       self-test: builds a CA in a new folder and checks every rule of this tool
# Keys are 0600 and the folder 0700 from the start (umask 077). EC P-256, and every certificate carries both key
# identifiers: Python 3.13+ verifies strictly (VERIFY_X509_STRICT) and refuses a leaf without an Authority Key
# Identifier. Names (hostname, cn) are limited to [a-z0-9.-] and must start with a letter or digit.
set -euo pipefail
umask 077
export LC_ALL=C

SELF=$(cd "$(dirname "$0")" && pwd -P)/$(basename "$0")
# Homebrew's OpenSSL when present. Needs OpenSSL 1.1.1+ (`verify -no_check_time`): macOS's /usr/bin/openssl
# (LibreSSL 3.3) is not enough, so `brew install openssl` on a Mac without Homebrew's.
OPENSSL=$(command -v /opt/homebrew/bin/openssl || command -v openssl)
HARI_CA=825
# Leaves and the CRL last a year (Abel 2026-11-07: one renewal a year instead of the CRL every 3 weeks). Revocation
# does not wait for the CRL: the cloud's `sidik` list in bpt_replikasi_klien is the primary path and takes effect at once.
HARI_LEAF=365
HARI_CRL=365

pakai() {
	sed -n '2,/^set -euo/p' "$SELF" | sed -e '$d' -e 's/^# \{0,1\}//' >&2
	exit 2
}

ditolak() {
	echo "ditolak: $1" >&2
	exit 2
}

# Runs a command quietly; its output is shown only when it fails.
senyap() {
	local keluaran
	if ! keluaran=$("$@" 2>&1); then
		echo "$keluaran" >&2
		return 1
	fi
}

nama_sah() {
	case $1 in
	'' | [!a-z0-9]* | *[!a-z0-9.-]*) return 1 ;;
	esac
	[ ${#1} -le 64 ]
}

# Refuses a folder inside a git repository, also when the folder does not exist yet (checks its nearest parent).
tolak_git() {
	local induk=$1
	while [ ! -d "$induk" ]; do
		induk=$(dirname "$induk")
	done
	induk=$(cd "$induk" && pwd -P)
	if git -C "$induk" rev-parse --is-inside-work-tree >/dev/null 2>&1; then
		ditolak "$1 ada di dalam repositori git (kunci tidak boleh masuk git)"
	fi
}

# Opens an existing CA folder: sets $dir and moves into it. Every later openssl call uses relative paths from there.
buka_folder() {
	[ -d "$1" ] || ditolak "folder $1 tidak ada; jalankan init lebih dulu"
	tolak_git "$1"
	dir=$(cd "$1" && pwd -P)
	[ -e "$dir/ca.key" ] || ditolak "$dir bukan folder CA (ca.key tidak ada); jalankan init lebih dulu"
	cd "$dir"
}

kunci() {
	"$OPENSSL" ecparam -name prime256v1 -genkey -noout -out "$1"
	chmod 600 "$1"
}

# Prepares a CA in the current folder: openssl.cnf, `openssl ca` database and the key (no certificate yet).
# $1 = the CA's CN, $2 = pathlen of its own certificate (default 0). Sourced by tools/ca_perangkat.sh: keep the names.
siapkan_ca() {
	cat >openssl.cnf <<EOF
[ca]
default_ca = ca_default
[ca_default]
database = index.txt
new_certs_dir = newcerts
serial = serial
crlnumber = crlnumber
certificate = ca.crt
private_key = ca.key
default_md = sha256
default_days = $HARI_LEAF
default_crl_days = $HARI_CRL
unique_subject = no
copy_extensions = none
crl_extensions = crl_ext
policy = politik
[politik]
commonName = supplied
[req]
distinguished_name = dn
prompt = no
[dn]
CN = $1
[ca_ext]
basicConstraints = critical, CA:true, pathlen:${2:-0}
keyUsage = critical, keyCertSign, cRLSign
subjectKeyIdentifier = hash
[crl_ext]
authorityKeyIdentifier = keyid
[sub_ca_ext]
basicConstraints = critical, CA:true, pathlen:0
keyUsage = critical, keyCertSign, cRLSign
subjectKeyIdentifier = hash
authorityKeyIdentifier = keyid
EOF
	mkdir -p newcerts
	: >index.txt
	echo 1000 >serial
	echo 1000 >crlnumber
	kunci ca.key
}

# Builds a self-signed CA in the current folder: siapkan_ca, its certificate and an empty CRL.
buat_ca() {
	siapkan_ca "$@"
	"$OPENSSL" req -new -x509 -key ca.key -days "$HARI_CA" -config openssl.cnf -extensions ca_ext -out ca.crt
	chmod 644 ca.crt
	terbitkan_crl
}

terbitkan_crl() {
	senyap "$OPENSSL" ca -config openssl.cnf -gencrl -crldays "$HARI_CRL" -out crl.pem
	chmod 644 crl.pem
}

# Issues a leaf in the current CA folder. $1 = server|klien, $2 = name (CN; also the SAN for a server),
# optional $3 $4 = startdate and enddate (YYYYMMDDHHMMSSZ) for the expired test fixture.
buat_leaf() {
	local jenis=$1 nama=$2 dasar=$1-$2
	local args=(-batch -config openssl.cnf -extfile "$dasar.ext" -extensions ext -notext -in "$dasar.csr" -out "$dasar.crt")
	if [ -e "$dasar.key" ] || [ -e "$dasar.crt" ]; then
		ditolak "$dasar.key atau $dasar.crt sudah ada (hapus filenya bila memang mau dibuat ulang)"
	fi
	if [ $# -ge 4 ]; then
		args+=(-startdate "$3" -enddate "$4")
	else
		args+=(-days "$HARI_LEAF")
	fi
	# the extensions go in a per-certificate file (not openssl.cnf): the server's SAN is the hostname, and an
	# environment variable in the config is not understood by every OpenSSL
	{
		echo "[ext]"
		echo "basicConstraints = critical, CA:false"
		echo "keyUsage = critical, digitalSignature"
		if [ "$jenis" = server ]; then
			echo "extendedKeyUsage = serverAuth"
		else
			echo "extendedKeyUsage = clientAuth"
		fi
		echo "subjectKeyIdentifier = hash"
		echo "authorityKeyIdentifier = keyid"
		if [ "$jenis" = server ]; then
			echo "subjectAltName = DNS:$nama"
		fi
	} >"$dasar.ext"
	kunci "$dasar.key"
	"$OPENSSL" req -new -key "$dasar.key" -subj "/CN=$nama" -config openssl.cnf -out "$dasar.csr"
	senyap "$OPENSSL" ca "${args[@]}"
	rm -f "$dasar.csr" "$dasar.ext"
	chmod 644 "$dasar.crt"
}

sidik() {
	[ -r "$1" ] || ditolak "file $1 tidak terbaca"
	"$OPENSSL" x509 -in "$1" -outform DER | shasum -a 256 | cut -d' ' -f1
}

# Revokes a certificate (absolute path) of the CA in the current folder, then rewrites the CRL.
cabut_sertifikat() {
	# `openssl ca -revoke` would add an unknown serial to the database instead of refusing it
	# -partial_chain: an intermediate's own certificate is not self-signed (the device CA); the leaf must still be its
	if ! "$OPENSSL" verify -no_check_time -partial_chain -CAfile ca.crt "$1" >/dev/null 2>&1; then
		ditolak "$1 bukan sertifikat yang diterbitkan CA ini"
	fi
	if grep -q "^R.*	$("$OPENSSL" x509 -in "$1" -noout -serial | cut -d= -f2)	" index.txt; then
		ditolak "$1 sudah dicabut"
	fi
	senyap "$OPENSSL" ca -config openssl.cnf -revoke "$1"
	terbitkan_crl
}

cmd_init() {
	local folder=${1:?usage: tools/ca_replikasi.sh init <folder>}
	tolak_git "$folder"
	if [ ! -d "$folder" ]; then
		mkdir -p "$folder"
		chmod 700 "$folder"
	fi
	dir=$(cd "$folder" && pwd -P)
	if [ -e "$dir/ca.key" ]; then
		ditolak "$dir/ca.key sudah ada (CA lama tidak ditimpa; semua sertifikat yang sudah beredar bergantung padanya)"
	fi
	cd "$dir"
	buat_ca "BPT Replikasi CA"
	echo "folder CA: $dir"
	echo "CA dibuat: ca.crt berlaku $HARI_CA hari. Simpan ca.key di luar server."
}

cmd_server() {
	local folder=${1:?usage: tools/ca_replikasi.sh server <folder> <hostname>}
	local host=${2-}
	nama_sah "$host" || ditolak "hostname '$host' tidak sah (hanya a-z, 0-9, titik, strip; maksimal 64 karakter)"
	buka_folder "$folder"
	buat_leaf server "$host"
	echo "sertifikat server: $dir/server-$host.crt (berlaku $HARI_LEAF hari, SAN DNS:$host)"
}

cmd_klien() {
	local folder=${1:?usage: tools/ca_replikasi.sh klien <folder> <cn>}
	local cn=${2-}
	nama_sah "$cn" || ditolak "cn '$cn' tidak sah (hanya a-z, 0-9, titik, strip; maksimal 64 karakter)"
	buka_folder "$folder"
	buat_leaf klien "$cn"
	echo "sertifikat klien: $dir/klien-$cn.crt (berlaku $HARI_LEAF hari)"
	echo "sidik klien-$cn.crt (SHA-256 DER): $(sidik "klien-$cn.crt")"
}

cmd_cabut() {
	local folder=${1:?usage: tools/ca_replikasi.sh cabut <folder> <cert file>}
	local cert=${2:?usage: tools/ca_replikasi.sh cabut <folder> <cert file>}
	[ -r "$cert" ] || ditolak "file $cert tidak terbaca"
	cert=$(cd "$(dirname "$cert")" && pwd -P)/$(basename "$cert")
	buka_folder "$folder"
	cabut_sertifikat "$cert"
	echo "dicabut: $cert; crl.pem diperbarui (berlaku $HARI_CRL hari)"
}

cmd_crl() {
	buka_folder "${1:?usage: tools/ca_replikasi.sh crl <folder>}"
	terbitkan_crl
	echo "crl.pem diterbitkan ulang di $dir (berlaku $HARI_CRL hari)"
}

cmd_uji() {
	buka_folder "${1:?usage: tools/ca_replikasi.sh uji <folder>}"
	[ ! -e liar ] || ditolak "$dir/liar sudah ada"
	buat_leaf klien kedaluwarsa 20250101000000Z 20250201000000Z
	buat_leaf klien dicabut
	cabut_sertifikat "$dir/klien-dicabut.crt"
	mkdir liar
	(
		cd liar
		buat_ca "BPT liar CA (uji, bukan CA kita)"
		buat_leaf klien liar
	)
	echo "fixture uji di $dir: klien-kedaluwarsa, klien-dicabut, liar/klien-liar (CA lain). Hanya untuk tes negatif."
}

GAGAL=0
ok() { echo "  ok: $1"; }
tidak() {
	echo "  GAGAL: $1" >&2
	GAGAL=1
}
# harus_ada <deskripsi> <teks> <pola>
harus_ada() {
	if printf '%s\n' "$2" | grep -q -- "$3"; then ok "$1"; else tidak "$1 (tidak ada: $3)"; fi
}
harus_tidak_ada() {
	if printf '%s\n' "$2" | grep -q -- "$3"; then tidak "$1 (ada: $3)"; else ok "$1"; fi
}
# harus_masa <cert> <min hari> <maks hari> : still valid after <min> days, expired within <maks> days
harus_masa() {
	if ! "$OPENSSL" x509 -in "$1" -noout -checkend $(($2 * 86400)) >/dev/null; then
		tidak "$1 kedaluwarsa sebelum $2 hari"
	elif "$OPENSSL" x509 -in "$1" -noout -checkend $(($3 * 86400)) >/dev/null; then
		tidak "$1 masih berlaku setelah $3 hari"
	else
		ok "$1 berlaku antara $2 dan $3 hari"
	fi
}
mode_file() {
	stat -c %a "$1" 2>/dev/null || stat -f %Lp "$1"
}
# harus_mode <file> : keys must be 600
harus_kunci() {
	local m
	m=$(mode_file "$1")
	if [ "$m" = 600 ]; then ok "$1 mode 600"; else tidak "$1 mode $m (harus 600)"; fi
}
# harus_ditolak <deskripsi> <perintah...> : exit code 2 expected
harus_ditolak() {
	local deskripsi=$1 rc=0
	shift
	"$@" >/dev/null 2>&1 || rc=$?
	if [ "$rc" = 2 ]; then ok "$deskripsi"; else tidak "$deskripsi (exit $rc, harus 2)"; fi
}
verifikasi() {
	"$OPENSSL" verify -crl_check -CAfile ca.crt -CRLfile crl.pem "$@" 2>&1 || true
}

periksa() {
	local folder=${1:?usage: tools/ca_replikasi.sh periksa <scratch folder>}
	local teks hasil akhir sekarang
	"$SELF" init "$folder"
	"$SELF" server "$folder" x.test
	"$SELF" klien "$folder" onprem
	"$SELF" uji "$folder"
	cd "$folder"

	echo "isi folder"
	for f in ca.key ca.crt openssl.cnf index.txt serial crlnumber crl.pem; do
		if [ -e "$f" ]; then ok "$f ada"; else tidak "$f tidak ada"; fi
	done
	teks=$("$OPENSSL" crl -in crl.pem -noout -text)
	harus_ada "crl.pem hasil init terbaca" "$teks" "Certificate Revocation List"

	echo "CA"
	teks=$("$OPENSSL" x509 -in ca.crt -noout -text)
	harus_ada "CN BPT Replikasi CA" "$teks" "CN *= *BPT Replikasi CA"
	harus_ada "pathlen 0" "$teks" "pathlen: *0"
	harus_masa ca.crt 824 826

	echo "sertifikat server dan klien"
	for f in server-x.test.crt klien-onprem.crt; do
		teks=$("$OPENSSL" x509 -in "$f" -noout -text)
		harus_ada "$f: Authority Key Identifier" "$teks" "Authority Key Identifier"
		harus_ada "$f: Subject Key Identifier" "$teks" "Subject Key Identifier"
		harus_ada "$f: prime256v1" "$teks" "prime256v1"
		harus_masa "$f" $((HARI_LEAF - 1)) $((HARI_LEAF + 1))
	done
	teks=$("$OPENSSL" x509 -in server-x.test.crt -noout -text)
	harus_ada "server: serverAuth" "$teks" "TLS Web Server Authentication"
	harus_ada "server: SAN DNS:x.test" "$teks" "DNS:x.test"
	harus_tidak_ada "server: tanpa SAN IP" "$teks" "IP Address"
	harus_tidak_ada "server: bukan clientAuth" "$teks" "TLS Web Client Authentication"
	teks=$("$OPENSSL" x509 -in klien-onprem.crt -noout -text)
	harus_ada "klien: clientAuth" "$teks" "TLS Web Client Authentication"
	harus_tidak_ada "klien: bukan serverAuth" "$teks" "TLS Web Server Authentication"

	echo "kunci 0600"
	for f in ca.key server-x.test.key klien-onprem.key klien-kedaluwarsa.key klien-dicabut.key liar/ca.key liar/klien-liar.key; do
		harus_kunci "$f"
	done
	hasil=$(mode_file .)
	if [ "$hasil" = 700 ]; then ok "folder mode 700"; else tidak "folder mode $hasil (harus 700)"; fi

	echo "verifikasi dengan CRL"
	hasil=$(verifikasi -x509_strict server-x.test.crt)
	harus_ada "server OK (strict)" "$hasil" "server-x.test.crt: OK"
	hasil=$(verifikasi -x509_strict klien-onprem.crt)
	harus_ada "klien OK (strict)" "$hasil" "klien-onprem.crt: OK"
	hasil=$(verifikasi klien-dicabut.crt)
	harus_ada "klien-dicabut ditolak: certificate revoked" "$hasil" "certificate revoked"
	hasil=$(verifikasi klien-kedaluwarsa.crt)
	harus_ada "klien-kedaluwarsa ditolak: certificate has expired" "$hasil" "certificate has expired"
	hasil=$(verifikasi liar/klien-liar.crt)
	harus_ada "klien-liar ditolak: unable to get local issuer" "$hasil" "unable to get local issuer"

	echo "crl"
	"$SELF" crl "$folder" >/dev/null
	teks=$("$OPENSSL" crl -in crl.pem -noout -text)
	harus_ada "crl memuat Revoked Certificates" "$teks" "Revoked Certificates"
	harus_ada "crl memuat Authority Key Identifier" "$teks" "Authority Key Identifier"
	harus_ada "crl memuat CRL Number" "$teks" "CRL Number"
	hasil=$(verifikasi klien-dicabut.crt)
	harus_ada "klien-dicabut tetap ditolak setelah crl diterbitkan ulang" "$hasil" "certificate revoked"
	sekarang=$(date +%s)
	hasil=$("$OPENSSL" verify -crl_check -CAfile ca.crt -CRLfile crl.pem -attime $((sekarang + (HARI_CRL - 1) * 86400)) klien-onprem.crt 2>&1 || true)
	harus_ada "crl masih berlaku di hari ke-$((HARI_CRL - 1))" "$hasil" "klien-onprem.crt: OK"
	# The CRL's end is read from nextUpdate: a leaf lives as long as the CRL, so a verify on day HARI_CRL+1 fails on the
	# leaf's own expiry first, and openssl skips the CRL for the CA's self-signed certificate.
	baris=$("$OPENSSL" crl -in crl.pem -noout -nextupdate)
	hari=$(python3 -c 'import sys
from datetime import datetime, timezone
t = " ".join(sys.argv[1].split("=", 1)[-1].split())
w = datetime.strptime(t, "%b %d %H:%M:%S %Y GMT").replace(tzinfo=timezone.utc)
print(int((w - datetime.now(timezone.utc)).total_seconds() // 86400))' "$baris")
	if [ "$hari" -ge $((HARI_CRL - 1)) ] && [ "$hari" -le "$HARI_CRL" ]; then
		ok "crl kedaluwarsa setelah $HARI_CRL hari (nextUpdate $hari hari lagi)"
	else
		tidak "crl kedaluwarsa setelah $HARI_CRL hari (nextUpdate $hari hari lagi)"
	fi

	echo "cabut"
	"$SELF" klien "$folder" sementara >/dev/null
	"$SELF" cabut "$folder" klien-sementara.crt >/dev/null
	hasil=$(verifikasi klien-sementara.crt)
	harus_ada "klien-sementara dicabut lewat subperintah cabut" "$hasil" "certificate revoked"
	harus_ditolak "cabut dua kali ditolak" "$SELF" cabut "$folder" klien-sementara.crt
	harus_ditolak "cabut sertifikat CA lain ditolak" "$SELF" cabut "$folder" liar/klien-liar.crt

	echo "sidik"
	hasil=$("$SELF" sidik klien-onprem.crt)
	akhir=$("$OPENSSL" x509 -in klien-onprem.crt -outform DER | shasum -a 256 | cut -d' ' -f1)
	if [ "$hasil" = "$akhir" ]; then ok "sidik sama dengan SHA-256 DER ($hasil)"; else tidak "sidik $hasil beda dari $akhir"; fi
	if printf '%s' "$hasil" | grep -Eq '^[0-9a-f]{64}$'; then ok "sidik huruf kecil, 64 karakter"; else tidak "sidik bukan 64 hex huruf kecil"; fi

	echo "penolakan"
	harus_ditolak "init di atas ca.key yang ada" "$SELF" init "$folder"
	harus_ditolak "hostname huruf besar" "$SELF" server "$folder" Besar.test
	harus_ditolak "hostname garis bawah" "$SELF" server "$folder" bad_host
	harus_ditolak "hostname dengan slash" "$SELF" server "$folder" ../x
	harus_ditolak "hostname kosong" "$SELF" server "$folder" ""
	harus_ditolak "cn dengan spasi" "$SELF" klien "$folder" "a b"
	harus_ditolak "sertifikat yang sudah ada tidak ditimpa" "$SELF" klien "$folder" onprem
	harus_ditolak "uji dua kali" "$SELF" uji "$folder"
	harus_ditolak "folder di dalam repo git" "$SELF" init "$(dirname "$SELF")/ca-ditolak"
	if [ -e "$(dirname "$SELF")/ca-ditolak" ]; then tidak "folder di repo git sempat dibuat"; else ok "folder di repo git tidak dibuat"; fi

	if [ "$GAGAL" = 0 ]; then
		echo "periksa: lulus"
	else
		echo "periksa: gagal" >&2
		exit 1
	fi
}

# Sourced by tools/ca_perangkat.sh for its helpers: no dispatch then.
if [ "${BASH_SOURCE[0]}" = "$0" ]; then
	sub=${1:-}
	[ $# -gt 0 ] && shift
	case "$sub" in
	init) cmd_init "$@" ;;
	server) cmd_server "$@" ;;
	klien) cmd_klien "$@" ;;
	cabut) cmd_cabut "$@" ;;
	crl) cmd_crl "$@" ;;
	uji) cmd_uji "$@" ;;
	sidik) sidik "${1:?usage: tools/ca_replikasi.sh sidik <cert file>}" ;;
	periksa) periksa "$@" ;;
	*)
		echo "subperintah tidak dikenal: ${sub:-(kosong)}" >&2
		pakai
		;;
	esac
fi
