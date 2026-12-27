# shellcheck shell=bash
# The terminal questions of `make setup` and `make akun` (tools/lokal.sh), after erp-internal's deploy/server/tanya.sh
# and akun.sh. Sourced, never run. Every question is one plain line with a suggestion that Enter accepts; passwords
# are typed blind, one * per character, and never reach a file or a command line. macOS bash 3.2 and Linux.

PANJANG_MIN=8 # the shortest password

# Stop unless both ends are a terminal; restore the echo and the cursor whatever happens.
perlu_terminal() {
	if [ ! -t 0 ] || [ ! -t 1 ]; then
		echo "Ini menanyakan beberapa hal: jalankan di terminal." >&2
		exit 1
	fi
	trap 'stty echo icanon 2>/dev/null || true; printf "\033[?25h"' EXIT
}

# tanya LABEL SARAN → JAWAB. Enter keeps SARAN; without SARAN an answer is required.
tanya() {
	local label=$1 saran=$2
	while true; do
		if [ -n "$saran" ]; then
			read -rp "  $label [$saran]: " JAWAB
			JAWAB=${JAWAB:-$saran}
		else
			read -rp "  $label: " JAWAB
		fi
		JAWAB=$(printf '%s' "$JAWAB" | sed 's/^[[:space:]]*//; s/[[:space:]]*$//')
		[ -n "$JAWAB" ] && return
		echo "  Harus diisi."
	done
}

# tanya_isi LABEL ISI → JAWAB. The answer starts filled in with ISI, as if typed: Enter keeps it, Backspace changes
# it from the end, Ctrl+U clears it (macOS bash 3.2 has no `read -i`). Arrow keys are ignored. Empty is asked again.
tanya_isi() {
	local label=$1 isi=$2 c simpan
	while true; do
		JAWAB=$isi
		# Key by key, outside the terminal's line editing: the terminal's own Backspace can only erase what was
		# typed, never the filled-in text. Switched before the prompt shows, so keys typed as soon as it appears
		# never reach the line editing (it ate a Ctrl+U and kept the filled-in name, 2026-11-06).
		simpan=$(stty -g)
		stty -echo -icanon min 1 time 0
		printf '  %s: %s' "$label" "$JAWAB"
		while IFS= read -rsn1 c; do
			if [ -z "$c" ]; then
				break # Enter
			elif [ "$c" = $'\177' ] || [ "$c" = $'\b' ]; then
				if [ -n "$JAWAB" ]; then
					JAWAB=${JAWAB%?}
					printf '\b \b'
				fi
			elif [ "$c" = $'\025' ]; then
				while [ -n "$JAWAB" ]; do
					JAWAB=${JAWAB%?}
					printf '\b \b'
				done
			elif [ "$c" = $'\e' ]; then
				read -rsn2 -t 1 c || true # an arrow key: ignored
			else
				JAWAB+=$c
				printf '%s' "$c"
			fi
		done
		stty "$simpan"
		printf '\n'
		JAWAB=$(printf '%s' "$JAWAB" | sed 's/^[[:space:]]*//; s/[[:space:]]*$//')
		[ -n "$JAWAB" ] && return
		echo "  Harus diisi."
	done
}

# The sample BPTs' companies and codes (bpt/setup.py SITUS): seed_demo makes them, so the wizard's company may be
# PT Sumedang Indah with SMD, or another name with a code none of them uses (ERPNext's abbreviations are unique).
SMD_NAMA="PT Sumedang Indah"
SMD_KODE=SMD
# every code of setup.SITUS, the 87 registered BPTs included (setup._check_seed asserts it matches)
KODE_CONTOH=" SMD MBD PTR KDS GKS MHK MMS AMB SRB LKG RMG BHG SBG RFG BGU APS AKU CMG MRP PKR BYM BRT DWT RNJ BRO KPS KHY MNH PLG KDB CDW HLM SRG UJB CNR UJBS CML DSR HPI ICA KPG KPN LLI LAS MEM MSM MPS MCK PDE PRT PMA PMP RJB RDP RRE SJR SGJ TET TIJ WPA AEI CPK CP2 DTE DAS HTG KPK LPG MIS MNI MSP ME2 MMA PPP PTP PM2 PM3 PDP RMP SGN SEB AMP ASG ASA BAW BTJ BMT CGG CLA KGJ LUB LPL PSP PSS PM4 PTS PJG PEP RSA TAR BSM CMR DRP DUN GSK GTI MS2 MUM PM5 RAJ SIT SSS STP TRU AJA ASM BZB NST PM6 PGU RES SKA GIG "

# tanya_perusahaan → COMPANY, ABBR, filled in with PT Sumedang Indah / SMD (Abel 2026-11-06, as erp-internal).
tanya_perusahaan() {
	COMPANY=${COMPANY:-$SMD_NAMA}
	ABBR=${ABBR:-$SMD_KODE}
	echo "  Nama dan singkatan sudah terisi: Enter memakainya, Backspace mengubah."
	echo "  Nama lain = perusahaan tambahan tanpa BPT; DATA CONTOH tetap di $SMD_NAMA dan 7 BPT lain."
	while true; do
		tanya_isi "Nama perusahaan" "$COMPANY"
		COMPANY=$JAWAB
		tanya_isi "Singkatan" "$ABBR"
		ABBR=$(printf '%s' "$JAWAB" | tr '[:lower:]' '[:upper:]')
		# return 0, never a bare return: it would hand back the last test's 1 and stop the caller (set -e)
		if [ "$COMPANY" = "$SMD_NAMA" ]; then
			[ "$ABBR" = "$SMD_KODE" ] && return 0
			echo "  $SMD_NAMA harus pakai singkatan $SMD_KODE (DATA CONTOH memakainya). Ulangi."
			ABBR=$SMD_KODE
		elif [[ $KODE_CONTOH == *" $ABBR "* ]]; then
			echo "  Singkatan $ABBR dipakai DATA CONTOH. Pilih yang lain."
		elif [[ $COMPANY =~ [\<\>\"\'\&\`] ]] || [ ${#ABBR} -gt 10 ]; then
			echo "  Nama tanpa < > \" ' & \`, singkatan paling panjang 10 huruf. Ulangi."
		else
			return 0
		fi
	done
}

# pilih_satu JUDUL OPSI... → PILIHAN (1-based). The first option is the suggestion: Enter takes it.
pilih_satu() {
	local judul=$1 i=1 n
	shift
	n=$#
	echo "$judul"
	for opsi in "$@"; do
		if [ $i = 1 ]; then
			echo "  $i) $opsi (saran: tekan Enter)"
		else
			echo "  $i) $opsi"
		fi
		i=$((i + 1))
	done
	while true; do
		read -rp "  Pilihan [1]: " PILIHAN
		PILIHAN=${PILIHAN:-1}
		if [[ $PILIHAN =~ ^[0-9]+$ ]] && [ "$PILIHAN" -ge 1 ] && [ "$PILIHAN" -le "$n" ]; then
			return
		fi
		echo "  Ketik angka 1 sampai $n."
	done
}

# ya_tidak PERTANYAAN → 0 for yes (the default), 1 for no.
ya_tidak() {
	local j
	read -rp "  $1 [Y/n]: " j
	case "$j" in
		[nN]*) return 1 ;;
	esac
	return 0
}

# One JSON string literal.
json() {
	local s=$1
	s=${s//\\/\\\\}
	s=${s//\"/\\\"}
	printf '"%s"' "$s"
}

# A password typed blind, a * per character, Backspace works. Into SANDI.
baca_sandi() {
	local c
	SANDI=""
	# Echo off for the whole answer, and before the prompt shows: keys typed or pasted faster than the loop, or
	# as soon as the prompt appears, would otherwise show in clear (a driven run did, 2026-11-06).
	stty -echo
	printf '%s' "$1"
	while IFS= read -rsn1 c; do
		if [ -z "$c" ]; then
			break # Enter
		elif [ "$c" = $'\177' ] || [ "$c" = $'\b' ]; then
			if [ -n "$SANDI" ]; then
				SANDI=${SANDI%?}
				printf '\b \b'
			fi
		elif [ "$c" = $'\e' ]; then
			read -rsn2 -t 1 c || true # an arrow key: ignored
		else
			SANDI+=$c
			printf '*'
		fi
	done
	stty echo
	printf '\n'
}

# A password with its confirmation, at least PANJANG_MIN characters. Into SANDI.
sandi_baru() {
	local label=$1 pertama
	while true; do
		baca_sandi "  Sandi $label: "
		if [ ${#SANDI} -lt $PANJANG_MIN ]; then
			echo "  Minimal $PANJANG_MIN karakter, ulangi."
			continue
		fi
		pertama=$SANDI
		baca_sandi "  Ulangi sandi: "
		[ "$SANDI" = "$pertama" ] && return
		echo "  Kedua sandi beda, ulangi."
	done
}

email_benar() { [[ $1 =~ ^[^@[:space:]]+@[^@[:space:]]+\.[^@[:space:]]+$ ]]; }

# The accounts, one per role a standalone site has (mode tunggal: Admin Pertamina lives on the on-prem copy only,
# PC BPT is a site PC's token). Keys match tools/akun_lokal.py's PERAN.
PROFIL=(administrator pertamina mor pemilik operator)
LABEL=("Administrator" "Pertamina Pusat" "Pertamina MOR" "Pemilik BPT" "Operator BPT")
KETERANGAN=(
	"selalu dibuat; super user bawaan"
	"lihat semua BPT: BPT Live, Laporan, Alokasi, Asisten"
	"sama, tapi satu wilayah MOR saja"
	"pemilik PT Sumedang Indah (paket Max)"
	"operator satu BPT, PT Sumedang Indah"
)
EMAIL_SARAN=("" pertamina@example.test mor3@example.test pemilik@example.test operator@example.test)

# The checklist: arrow keys (or j/k) move, Space ticks, Enter goes on. Administrator stays ticked. Into DIPILIH.
pilih_akun() {
	local i k sisa n=${#PROFIL[@]} di=1 pertama=1
	DIPILIH=(1 1 1 1 1)
	echo "Akun mana yang dibuat?  (Atas/Bawah pindah, Spasi centang, Enter lanjut)"
	printf '\033[?25l'
	stty -echo
	while true; do
		[ $pertama = 1 ] || printf '\033[%dA' "$n"
		pertama=0
		for ((i = 0; i < n; i++)); do
			local tanda="[ ]" kursor="  "
			[ "${DIPILIH[$i]}" = 1 ] && tanda="[x]"
			[ $i = $di ] && kursor="> "
			printf '\033[2K %s%s %-15s %s\n' "$kursor" "$tanda" "${LABEL[$i]}" "${KETERANGAN[$i]}"
		done
		IFS= read -rsn1 k
		if [ "$k" = $'\e' ]; then
			read -rsn2 -t 1 sisa || true
			case "$sisa" in
				"[A") k=k ;;
				"[B") k=j ;;
			esac
		fi
		case "$k" in
			k) ((di > 0)) && di=$((di - 1)) || true ;;
			j) ((di < n - 1)) && di=$((di + 1)) || true ;;
			" ") [ $di = 0 ] || DIPILIH[di]=$((1 - DIPILIH[di])) ;;
			"") break ;;
		esac
	done
	stty echo
	printf '\033[?25h'
}

# tanya_akun → BPT_AKUN (not exported): Administrator's password and, per ticked account, e-mail and password
# (one shared password for the demo accounts when wanted), as JSON for tools/akun_lokal.py.
tanya_akun() {
	local i email mor akun="" dipakai=" " bersama=""
	echo
	pilih_akun
	echo
	echo "Administrator (login dengan nama Administrator)"
	sandi_baru "Administrator"
	BPT_AKUN="{\"Administrator\": $(json "$SANDI")"
	if [ "${DIPILIH[*]:1}" != "0 0 0 0" ]; then
		echo
		if ya_tidak "Satu sandi yang sama buat semua akun demo?"; then
			sandi_baru "semua akun demo"
			bersama=$SANDI
		fi
	fi
	for ((i = 1; i < ${#PROFIL[@]}; i++)); do
		[ "${DIPILIH[$i]}" = 1 ] || continue
		echo
		echo "${LABEL[$i]} (${KETERANGAN[$i]})"
		while true; do
			tanya "Email" "${EMAIL_SARAN[$i]}"
			email=$(printf '%s' "$JAWAB" | tr '[:upper:]' '[:lower:]')
			if ! email_benar "$email"; then
				echo "  Itu bukan alamat email, ulangi."
			elif [[ $dipakai == *" $email "* ]]; then
				echo "  Sudah dipakai akun lain, ulangi."
			else
				break
			fi
		done
		dipakai+="$email "
		mor=""
		if [ "${PROFIL[$i]}" = mor ]; then
			while true; do
				tanya "MOR (1-8)" 3
				[[ $JAWAB =~ ^[1-8]$ ]] && break
				echo "  Ketik angka 1 sampai 8."
			done
			mor=", \"mor\": $JAWAB"
		fi
		if [ -n "$bersama" ]; then
			SANDI=$bersama
		else
			sandi_baru "$email"
		fi
		akun+="${akun:+, }{\"peran\": \"${PROFIL[$i]}\", \"email\": $(json "$email"), \"sandi\": $(json "$SANDI")$mor}"
	done
	BPT_AKUN+=", \"akun\": [$akun]}"
	SANDI=""
	bersama=""
}
