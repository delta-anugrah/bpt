#!/bin/bash
# End-to-end test of replication between two real local sites through the dev mTLS gate (P3 Task 13, spec §6.5,
# §6.6, §11 in part) or, with GERBANG=nginx, through the real nginx gate (P4; its negative tests are
# tools/uji_gerbang.sh). DEV SITES ONLY: it writes on both sites.
#
#   tools/e2e_salinan.sh siapkan <folder>   once: prepares both sites (below)
#   tools/e2e_salinan.sh uji <folder>       the checks below; stops at the first that fails (exit 1)
#   tools/e2e_salinan.sh crawl <folder>     Desk on the copy (Pertamina, Pertamina MOR, Administrator) and
#                                           on the cloud (a BPT owner, its operator, a developer), below
#
# <folder> (or env E2E_DIR) holds what tools/ca_dev.sh wrote (CA, server and client certificates, the gate secret)
# plus the replication token and a state file; keep it outside any git repo. With GERBANG=nginx (default dev) it is
# a tools/ca_replikasi.sh folder instead (`init`, `server <folder> localhost`, `klien <folder> onprem`; `siapkan`
# makes the missing `gerbang` secret, and puts the Docker gateway address, not 127.0.0.1, in the client's ip list:
# the peer nginx sees), run as `GERBANG=nginx tools/e2e_salinan.sh siapkan|uji <folder>`; the container is
# bpt-nginx-uji, removed on exit, and Docker Desktop must run. Env: BPT_BENCH (the bench folder,
# default ~/Desktop/bpt-bench), CLOUD (default cloud.localhost, bpt_mode sumber), ONPREM (default onprem.localhost,
# bpt_mode salinan), WEB (default http://127.0.0.1:8001, `bench start`'s web server, which serves every site by
# Host header), PORT (the gate's, default 8443). Both sites must exist with erpnext + bpt and the setup wizard done
# (`bench new-site` needs the MariaDB root password: the developer runs it). `siapkan` disables both schedulers, so
# only this script runs `putaran` (`uji` refuses otherwise). Needs `bench start`, python3.14 and `npm ci` in
# tools/ (Playwright, step 7).
#
# siapkan: cloud `seed_demo(days=1)` (only when it has no retests), `log.isi_awal` (once), the replication client
# `buat_klien` (token in <folder>/token, 0600), site config `bpt_replikasi_gerbang` and `bpt_replikasi_klien` (the
# client certificate's SHA-256, ip 127.0.0.1/32), today's stock closed for SMD (so a DO can ship); on-prem site config
# `bpt_salinan_*` (URL https://localhost:<PORT>).
#
# uji (the script starts the gate itself and stops it on exit: tools/gerbang_dev.py, or with GERBANG=nginx the real
# nginx of tools/nginx_lokal.sh in Docker):
#   1. salinan.muat_awal: Workstation Type, Plant Floor, Workstation, Tabung LPG, Retest Tabung and Jejak counts are
#      equal on both sites; cocok.cocokkan over 35 days repairs 0 and finds no extra names.
#   2. cloud: a Workstation's status, a Workstation Type renamed (and back), a DO submitted then cancelled -> putaran
#      -> the copy follows (Beredar, then Siap Kirim again).
#   3. a Retest Tabung deleted on the cloud -> gone from the copy's table, in Arsip Replikasi.
#   4. the copy changes one BPT's Alokasi -> putaran -> the cloud has the figure, its `modified` unchanged.
#   5. gate down -> putaran -> tahap Gagal, jeda ~60 s (±20 %); gate up, wait out the backoff -> Normal.
#   6. a BPT owner signing in on the copy (role written by SQL: the copy refuses it on save) and a Pertamina user
#      signing in on the cloud (same) are refused; both sites ask for the OTP (a password alone makes no session on
#      the cloud either), so the no-role controls sign in with their OTP; the throwaway users are deleted afterwards.
#   7. BPT Live on the copy as an Admin Pertamina (temporary password, OTP, ganti_sandi; a wrong old password is a
#      417, not a logout): the "Data per" badge shows, the Asisten button does not.
#      The account is removed afterwards (also on failure); its temporary password and OTP secret pass through a
#      0600 file in <folder>, never an environment variable.
#   (8. was the machine path, removed 2026-11-17: BPT takes no retest data from machines. The numbers stay.)
#   9. the cloud's accounts (spec §7.2), with Setelan Akses `otp` off for Pemilik BPT and BPT User (the default
#      since 2026-12-20; AKSES_OTP_MATI, put back by AKSES_KEMBALI): an SMD owner (peran.atur; temporary password
#      from akun.beri_sandi_sementara through a 0600 file in <folder>) signs in by password alone (200, no tmp_id),
#      changes the password in Desk's dialog and opens /desk/pengguna-bengkel with no dialog; through akun_pemilik
#      it makes an SMD operator and its temporary password; the operator signs in the same way (password,
#      ganti_sandi) in its own browser context and get_list Retest Tabung holds SMD only; simpan_user with MBD's
#      Plant Floor is a 403 and makes no user; the owner's changed password signs it in again;
#      /login's forgot-password, for the operator and an unknown address, answers 200 with the Indonesian refusal
#      in the button and no dialog. Then `otp` on for Pemilik BPT: the owner's open password session ends, its
#      password alone answers step 1 (200, tmp_id, no QR) and makes no session, the operator still signs in by
#      password. The three accounts are removed afterwards (also on failure, and before the run).
#  10. Bengkel Baru (bpt/bengkel.py, page `bengkel`, Abel 2026-11-06): a throwaway cloud developer (System Manager,
#      temporary password) signs in by /login's QR + OTP, changes the password and on /desk/bengkel (PT Baru, first site BPT) registers a PT
#      picked from Pertamina's registered list (abbreviation typed, the rest from the pick), types its owner's
#      temporary password and skips the wizard's PC step; the owner signs in by that password alone (`otp` off, AKSES_OTP_MATI), changes
#      it, lands back on the Desk home from /desk/bengkel (and 403 from bengkel.daftar) and makes an operator on pengguna-bengkel.
#      Then "Tambah PC" on its site section of the PT view (/desk/bengkel?pt=; jenis BPT, the default, "Buat kode"): the code is read from the secret dialog (and
#      its QR seen) into a 0600 file and is gone from the DOM, frappe.last_response and last_request after Tutup;
#      tools/pc_tiruan.py activates the PC with it (the section: Aktif, "Lapor terakhir belum pernah") and reports (the section's
#      heartbeat shows); "Cabut" (confirmed): the PC reads Dicabut and its next `lapor` is refused (still
#      e2e_bengkel_pc.png). putaran -> the copy holds the Plant Floor and its Workstations. A second, live PC
#      (_uji_tambah, <folder>/pc10b) activates and reports.
#      The developer signs in again (password + OTP) and clicks Nonaktifkan: owner, operator and both PC accounts
#      disabled, the live PC's next `lapor` refused, the row marked Nonaktif; putaran -> the copy's
#      Plant Floor is bpt_nonaktif and its BPT Live (as a throwaway Admin Pertamina) shows the "Nonaktif" badge on that
#      BPT. Cleanup (also on failure, and before the run): the accounts, the PC row and its account with the device
#      config put back (perangkat._uji_bersihkan), then on the copy (flag bpt_replikasi, deleted not archived: 18
#      Workstations would trip the archive brake) and on the cloud the retests, cylinders, Workstations, Plant Floor,
#      Company with its gudang, and the registered PT's Alokasi row put back unlinked.
#  11. SPBE data (bpt/spbe.py, Phase 4): perangkat._uji_siapkan (the gate secret from <folder>/per/gerbang_perangkat),
#      spbe.siapkan_uji makes the test SPBE UJI-E2E11 (MOR 3), its PC row Aktif and account (<folder>/spbe11.key and
#      .sertifikat, 0600); tools/spbe_tiruan.py posts 3 visits with --perbarui --lama (`baru 18, sudah 3`: company,
#      vehicle, document, visit with its driver_name, a crew of the company, the visit COMPLETED; an old sender's
#      bongkar answered sudah and not stored), --ulang (`sudah 21`), --basi (the first IN_SITE state, higher seq: `sudah 1`, still
#      COMPLETED); putaran -> the copy holds 3 COMPLETED visits with the driver's name and no langkah row, the `&`
#      company name as sent, every seq 0 or empty (never replicated), and cocokkan of today repairs 0. Cleanup (also on failure, and
#      before the run): the SPBE and its rows on the copy (flag bpt_replikasi, deleted not archived), then
#      _uji_bersihkan on the cloud (PC row, account, SPBE and its data, the device config put back), the key files.
#  12. SPK (spec 2026-11-15, Hybrid push): Administrator on the copy uploads a private PDF and saves a Surat Perintah
#      Kerja for SMD; putaran (dorong_spk: the row answers perlu_berkas, then goes with its file) -> the cloud holds
#      the SPK under the same name, its sidik, and one private File attached whose content hashes to it; a
#      throwaway SMD owner (peran.atur, password + OTP through check 6's `login`) downloads the file over HTTP (200,
#      same SHA-256) and Guest gets 403/404. The owner is removed afterwards (also on failure, and before the run);
#      the SPK stays on both sites (each run makes a new one).
#  13. The PC BPT's retest (jalur retest plan E1, 2026-12-03): _uji_siapkan, _uji_tambah SMD BPT, pc_tiruan.py
#      aktivasi (<folder>/pc13); a retest built on the cloud (retest._retest_uji on SMD's layout, a UJI- cylinder,
#      `asal` kamera at the first and last station, a confident read, kamera_cocok 1, two WebP lossless photos
#      announced) goes through `pc_tiruan.py retest` (baru, a resend sudah) and both photos through `pc_tiruan.py
#      unggah` (baru, then sudah); the cloud holds it with the camera fields as sent, two private Files with the sent
#      SHA-256 and foto_kamera the first station's; putaran -> the copy holds it with its camera fields and `asal`, no
#      photo, foto_sidik, foto_kamera or id_mesin, and cocokkan of today repairs 0. Cleanup (also on failure, and
#      before the run): the retest and its cylinder on the copy (flag bpt_replikasi), then _uji_bersihkan on the cloud.
#
# CLOUD and ONPREM must be two different *.localhost sites and never bpt.localhost; `siapkan` checks both modes
# before it writes anything, and writes the gate secret into site config from its file (never on a command line).
set -euo pipefail

aksi=${1:?usage: tools/e2e_salinan.sh siapkan|uji|crawl <folder>}
E=${2:-${E2E_DIR:?usage: tools/e2e_salinan.sh siapkan|uji|crawl <folder>}}
E=$(cd "$E" && pwd -P)
REPO=$(cd "$(dirname "$0")/.." && pwd -P)
BENCH=${BPT_BENCH:-$HOME/Desktop/bpt-bench}
CLOUD=${CLOUD:-cloud.localhost}
ONPREM=${ONPREM:-onprem.localhost}
WEB=${WEB:-http://127.0.0.1:8001}
PORT=${PORT:-8443}
export E2E_DIR=$E E2E_WEB=$WEB E2E_CLOUD=$CLOUD E2E_ONPREM=$ONPREM
# test sites only: it writes on both (DOs, a deleted retest, users, site config). Never the developer's main site.
for s in "$CLOUD" "$ONPREM"; do
	case "$s" in
		bpt.localhost) echo "refused: $s is the developer's main site" >&2; exit 2 ;;
		*.localhost) ;;
		*) echo "refused: $s is not a *.localhost test site" >&2; exit 2 ;;
	esac
done
[ "$CLOUD" != "$ONPREM" ] || { echo "refused: CLOUD and ONPREM are the same site" >&2; exit 2; }

# GERBANG: which gate `uji` puts between the copy and the cloud. `dev` (default) is tools/gerbang_dev.py over a
# tools/ca_dev.sh folder. `nginx` is the real nginx of tools/nginx_lokal.sh (Docker) over a tools/ca_replikasi.sh folder
# (`init`, `server <folder> localhost`, `klien <folder> onprem`).
GERBANG=${GERBANG:-dev}
case "$GERBANG" in
	dev)
		BERKAS_CA=ca.crt BERKAS_SERVER_CRT=server.crt BERKAS_SERVER_KEY=server.key BERKAS_KLIEN_CRT=klien.crt BERKAS_KLIEN_KEY=klien.key
		BANTUAN="tools/ca_dev.sh $E"
		;;
	nginx)
		BERKAS_CA=ca.crt BERKAS_SERVER_CRT=server-localhost.crt BERKAS_SERVER_KEY=server-localhost.key
		BERKAS_KLIEN_CRT=klien-onprem.crt BERKAS_KLIEN_KEY=klien-onprem.key
		BANTUAN="tools/ca_replikasi.sh init|server|klien $E (server localhost, klien onprem)"
		;;
	*) echo "refused: GERBANG must be dev or nginx, is '$GERBANG'" >&2; exit 2 ;;
esac
for f in "$BERKAS_CA" "$BERKAS_SERVER_CRT" "$BERKAS_SERVER_KEY" "$BERKAS_KLIEN_CRT" "$BERKAS_KLIEN_KEY"; do
	[ -f "$E/$f" ] || { echo "missing $E/$f: run $BANTUAN first" >&2; exit 2; }
done
if [ "$GERBANG" = nginx ]; then
	[ -f "$E/crl.pem" ] || { echo "missing $E/crl.pem: run $BANTUAN first" >&2; exit 2; }
	# the gate secret is shared by siapkan (cloud config) and nginx_lokal.sh (its include): made once, here
	if [ ! -f "$E/gerbang" ] && [ "$aksi" = siapkan ]; then
		(umask 077 && python3.14 -c 'import secrets; print(secrets.token_hex(24))' >"$E/gerbang")
		chmod 600 "$E/gerbang"
	fi
fi
[ -f "$E/gerbang" ] || { echo "missing $E/gerbang: run $BANTUAN first" >&2; exit 2; }
export PORT E2E_KLIEN_CRT="$E/$BERKAS_KLIEN_CRT"
# the peer address the cloud sees for the copy: the loopback through the dev gate, the Docker gateway through nginx
if [ "$GERBANG" = nginx ]; then
	IP_KLIEN=$(docker network inspect bridge --format '{{(index .IPAM.Config 0).Gateway}}')/32
else
	IP_KLIEN=127.0.0.1/32
fi
export E2E_IP_KLIEN=$IP_KLIEN

langkah() { printf '\n== %s\n' "$*"; }
MULAI=${MULAI:-1}  # MULAI=6 starts at check 6 (to re-run a later check after a fix; the earlier ones are skipped;
                   # there is no check 8, so MULAI=8 starts at 9)
ikut() { [ "$1" -ge "$MULAI" ]; }

# py <site>: runs the Python on stdin against <site> as Administrator, in the bench's env. Helpers in scope:
# frappe, json, E (the folder), keadaan()/simpan(k, v) (the state file), cek(cond, msg) (fails the step).
PRELUDE='
import json, os, sys
import frappe
frappe.init(site=os.environ["E2E_SITE"], sites_path=".")
frappe.connect()
frappe.set_user("Administrator")
from bpt.utils import relax_snapshot_isolation
relax_snapshot_isolation()
E = os.environ["E2E_DIR"]
BERKAS = os.path.join(E, "e2e.json")
def keadaan():
	try:
		with open(BERKAS) as f:
			return json.load(f)
	except FileNotFoundError:
		return {}
def simpan(k, v):
	d = keadaan()
	d[k] = v
	with open(BERKAS, "w") as f:
		json.dump(d, f, indent=1, default=str)
def cek(syarat, pesan):
	if not syarat:
		print("GAGAL: " + pesan, flush=True)
		raise SystemExit(1)
try:
	exec(compile(sys.stdin.read(), "<e2e " + frappe.local.site + ">", "exec"), globals())
finally:
	frappe.destroy()
'
py() {
	(cd "$BENCH/sites" && E2E_SITE="$1" "$BENCH/env/bin/python" -c "$PRELUDE")
}

# mode_ok [jadwal]: each site's exact bpt_mode; with `jadwal`, also its scheduler off
mode_ok() {
	E2E_HARUS=sumber E2E_JADWAL=${1:-} py "$CLOUD" <<<"$CEK_MODE"
	E2E_HARUS=salinan E2E_JADWAL=${1:-} py "$ONPREM" <<<"$CEK_MODE"
}
CEK_MODE='
from bpt.replikasi import mode
harus = os.environ["E2E_HARUS"]
cek(mode() == harus, f"{frappe.local.site} must be bpt_mode {harus}, is {mode()!r}")
if os.environ.get("E2E_JADWAL"):
	from frappe.utils.scheduler import is_scheduler_disabled
	cek(is_scheduler_disabled(), f"{frappe.local.site}: scheduler on (run siapkan, or bench disable-scheduler)")
'

# HAPUS_CLOUD (py "$CLOUD" with E2E_HAPUS="<email> ..."): removes the throwaway cloud accounts of check 9 and
# crawl with what they leave behind (sessions, scope, Contact, OTP enrolment, the owner's per-hour limits)
HAPUS_CLOUD='
from frappe.sessions import clear_sessions
from frappe.twofactor import clear_default
from bpt.replikasi import akun_pemilik
for EMAIL in os.environ["E2E_HAPUS"].split():
	kontak = frappe.get_all("Contact", or_filters={"email_id": EMAIL, "user": EMAIL}, pluck="name", distinct=True)
	for nama in kontak:
		frappe.delete_doc("Contact", nama, ignore_permissions=True, force=True)
	if frappe.db.exists("User", EMAIL):
		clear_sessions(EMAIL, force=True)
		frappe.db.delete("Has Role", {"parent": EMAIL})
		frappe.db.delete("User Permission", {"user": EMAIL})
		frappe.delete_doc("User", EMAIL, ignore_permissions=True, force=True)
	frappe.db.delete("Sessions", {"user": EMAIL})
	frappe.db.delete("Activity Log", {"user": EMAIL})
	clear_default(f"{EMAIL}_otplogin")
	clear_default(f"{EMAIL}_otpsecret")
	for jenis in akun_pemilik.BATAS:
		frappe.cache.delete(akun_pemilik._kunci_batas(jenis, EMAIL))
	cek(not frappe.db.exists("User", EMAIL), f"{EMAIL} was not removed")
frappe.db.commit()
print("removed on", frappe.local.site + ":", os.environ["E2E_HAPUS"])
'

# AKSES_OTP_MATI / AKSES_KEMBALI (py "$CLOUD"): checks 9 and 10 sign the owner and its operator in by password alone,
# so Setelan Akses `otp` must be off for Pemilik BPT and BPT User (the default since 2026-12-20). The rows found are kept
# in <folder>/akses_otp.json (a crashed run's file is the original: kept) and put back by AKSES_KEMBALI (also on
# failure, and before the next run)
AKSES_OTP_MATI='
from bpt import akses, peran
p = os.path.join(E, "akses_otp.json")
b = akses.baris()
dua = (peran.PEMILIK, peran.OPERATOR)
if not os.path.exists(p):
	with open(p, "w") as f:
		json.dump({r: sorted(b[r]) for r in dua}, f)
akses._tulis({r: (f - {"otp"} if r in dua else f) for r, f in b.items()})
frappe.db.commit()
print("Setelan Akses: otp off for", ", ".join(dua))
'
AKSES_KEMBALI='
p = os.path.join(E, "akses_otp.json")
if os.path.exists(p):
	from bpt import akses
	with open(p) as f:
		lama = json.load(f)
	akses._tulis({**akses.baris(), **{r: frozenset(v) for r, v in lama.items()}})
	frappe.db.commit()
	os.remove(p)
	print("Setelan Akses put back for", ", ".join(sorted(lama)))
'

# checks 10 and 11: the cloud's device config for a real PC (perangkat._uji_siapkan / _uji_bersihkan) from a device CA
# folder <folder>/per (tools/ca_perangkat.sh root + turunan, made when missing) and its gate secret gerbang_perangkat
# (0600, read from the file by the cloud, sent by pc_tiruan.py and spbe_tiruan.py as --gerbang-file)
PER="$E/per"
per_siap() {
	if [ ! -f "$PER/bpt_ca_perangkat.pem" ]; then
		"$REPO/tools/ca_perangkat.sh" root "$PER" >>"$E/per.log"
		"$REPO/tools/ca_perangkat.sh" turunan "$PER" >>"$E/per.log"
	fi
	[ -f "$PER/gerbang_perangkat" ] || (umask 077 && python3.14 -c 'import secrets; print(secrets.token_hex(24))' >"$PER/gerbang_perangkat")
}
UJI_SIAPKAN='
from bpt import perangkat
print(perangkat._uji_siapkan(os.path.join(E, "per")))
'
UJI_BERSIHKAN='
from bpt import perangkat
print(perangkat._uji_bersihkan(os.path.join(E, "per")))
'
# pc <subcommand> [args]: tools/pc_tiruan.py straight to the cloud bench (no nginx: the gate secret from the file)
pc() {
	local sub=$1
	shift
	python3.14 "$REPO/tools/pc_tiruan.py" "$sub" --url "$WEB" --host "$CLOUD" --gerbang-file "$PER/gerbang_perangkat" "$@"
}

if [ "$aksi" = siapkan ]; then
	mode_ok  # before anything is written: both sites are what the script thinks they are
	# only this script runs putaran: a cron round would race it for the lock (`sibuk`) and pull its changes first
	(cd "$BENCH" && bench --site "$CLOUD" disable-scheduler && bench --site "$ONPREM" disable-scheduler)
	langkah "siapkan: cloud data, change log, replication client"
	py "$CLOUD" <<'PY'
from frappe.utils import nowdate
from bpt import setup, stok
from bpt.replikasi import log, sumber
if not frappe.db.count("Retest Tabung"):
	print(setup.seed_demo(days=1))
if not keadaan().get("isi_awal"):
	print("isi_awal", log.isi_awal())
	simpan("isi_awal", nowdate())
KLIEN = "replikasi@onprem.invalid"
if not frappe.db.exists("User", KLIEN) or not os.path.exists(os.path.join(E, "token")):
	if os.path.lexists(os.path.join(E, "token")):
		os.remove(os.path.join(E, "token"))  # buat_klien writes a new file, never over one
	print(sumber.buat_klien(KLIEN, os.path.join(E, "token")))
# today's stock closed for SMD (seed_demo(days=1) closes none): consumables in, the day's cylinders received, so
# its passed cylinders are in the gudang and a DO can ship them (pengiriman.validate)
pf = frappe.db.get_value("Plant Floor", {"bpt_kode": "SMD"})
company = frappe.db.get_value("Plant Floor", pf, "company")
hari = frappe.utils.getdate(nowdate())
if not stok.tutup_terakhir(company) or stok.tutup_terakhir(company) < hari:
	stok.entry(company, "Material Receipt", setup.STOK_AWAL, tanggal=hari, jam="00:00:01")
	n = frappe.db.count("Retest Tabung", {"plant_floor": pf, "tanggal": hari})
	stok.entry(company, "Material Receipt", [(stok.TABUNG, n)], tanggal=hari, jam="00:00:02", bpt_tanggal=hari)
frappe.db.commit()
# site config read from the 0600 files, never on a command line (ps shows arguments)
import hashlib, ssl
from frappe.installer import update_site_config
with open(os.path.join(E, "gerbang")) as f:
	update_site_config("bpt_replikasi_gerbang", f.read().strip())
with open(os.environ["E2E_KLIEN_CRT"]) as f:
	sidik = hashlib.sha256(ssl.PEM_cert_to_DER_cert(f.read())).hexdigest()
update_site_config("bpt_replikasi_klien", {KLIEN: {"sidik": [sidik], "ip": [os.environ["E2E_IP_KLIEN"]]}})
print("bpt_replikasi_klien sidik", sidik)
PY
	cd "$BENCH"
	bench --site "$ONPREM" set-config bpt_salinan_url "https://localhost:$PORT"
	bench --site "$ONPREM" set-config bpt_salinan_token_file "$E/token"
	bench --site "$ONPREM" set-config bpt_salinan_sertifikat "$E/$BERKAS_KLIEN_CRT"
	bench --site "$ONPREM" set-config bpt_salinan_kunci_privat "$E/$BERKAS_KLIEN_KEY"
	bench --site "$ONPREM" set-config bpt_salinan_ca "$E/$BERKAS_CA"
	echo "siap. Next: tools/e2e_salinan.sh uji $E"
	exit 0
fi
if [ "$aksi" = crawl ]; then
	# Desk on the copy, as a real Pertamina user, a Pertamina MOR user (both signed in with password + OTP and the
	# temporary password changed) and Administrator: tools/desk_crawl.mjs with CRAWL_SITE. Read-only on the screens;
	# the three throwaway accounts are made through the copy's own accounts path (akun) and removed afterwards (also on
	# failure); their temporary passwords and OTP secrets pass through a 0600 file, never an env var or argument.
	mode_ok
	CRAWL_RAHASIA="$E/crawl_rahasia.json"
	CRAWL_PERT=pertamina.crawl@pertamina.invalid
	CRAWL_MOR=mor.crawl@pertamina.invalid
	hapus_crawl() {
		rm -f "$CRAWL_RAHASIA"
		py "$ONPREM" <<'PY'
from frappe.sessions import clear_sessions
from frappe.twofactor import clear_default
for EMAIL in ("admin.crawl@pertamina.invalid", "pertamina.crawl@pertamina.invalid", "mor.crawl@pertamina.invalid"):
	if frappe.db.exists("User", EMAIL):
		clear_sessions(EMAIL, force=True)
		frappe.db.delete("Has Role", {"parent": EMAIL})
		frappe.delete_doc("User", EMAIL, ignore_permissions=True, force=True)
	clear_default(f"{EMAIL}_otplogin")
	clear_default(f"{EMAIL}_otpsecret")
	cek(not frappe.db.exists("User", EMAIL), f"{EMAIL} was not removed")
frappe.db.commit()
print("crawl accounts removed")
PY
	}
	trap hapus_crawl EXIT
	langkah "crawl: Desk on $ONPREM as Pertamina, Pertamina MOR and Administrator"
	py "$ONPREM" <<'PY'
from frappe.twofactor import get_otpsecret_for_, set_default
from bpt.replikasi import akun
ADMIN, PERT, MOR = "admin.crawl@pertamina.invalid", "pertamina.crawl@pertamina.invalid", "mor.crawl@pertamina.invalid"
if frappe.db.exists("User", ADMIN):
	akun.sandi_sementara(ADMIN)
else:
	akun.buat_admin(ADMIN)
frappe.set_user(ADMIN)  # the accounts path wants an Admin Pertamina
akun.simpan_user(PERT, "Crawl Pertamina", "Pertamina")
akun.simpan_user(MOR, "Crawl MOR", "Pertamina MOR", mor="MOR 3")
frappe.set_user("Administrator")
rahasia = {}
frappe.set_user(ADMIN)
for EMAIL in (PERT, MOR):
	rahasia[EMAIL] = {"pw": akun.sandi_sementara(EMAIL)}
frappe.set_user("Administrator")
for EMAIL in (PERT, MOR):
	set_default(f"{EMAIL}_otplogin", 1)  # enrolled: /login shows no QR
	rahasia[EMAIL]["otp"] = get_otpsecret_for_(EMAIL)
frappe.db.commit()
with os.fdopen(os.open(os.path.join(E, "crawl_rahasia.json"), os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w") as f:
	os.fchmod(f.fileno(), 0o600)
	json.dump(rahasia, f)
print("accounts:", list(rahasia))
PY
	(cd "$REPO/tools" && BPT_BENCH="$BENCH" CRAWL_SITE="$ONPREM" CRAWL_RAHASIA_FILE="$CRAWL_RAHASIA" node desk_crawl.mjs "$CRAWL_PERT" "$CRAWL_MOR" Administrator)
	# then the cloud as a BPT owner and the operator it made on its own Pengguna screen (akun_pemilik), both
	# signed in for real (password, OTP, ganti_sandi): every account on the cloud needs the OTP
	CRAWL_PEMILIK=pemilik.crawl@contoh.invalid
	CRAWL_OP=operator.crawl@contoh.invalid
	CRAWL_DEV=dev.crawl@contoh.invalid  # our team's developer (System Manager): the Bengkel page is in its sidebar
	hapus_crawl_cloud() {
		rm -f "$CRAWL_RAHASIA"
		E2E_HAPUS="$CRAWL_OP $CRAWL_PEMILIK $CRAWL_DEV" py "$CLOUD" <<<"$HAPUS_CLOUD"
	}
	trap 'hapus_crawl; hapus_crawl_cloud' EXIT
	langkah "crawl: Desk on $CLOUD as a BPT owner, its operator and a developer"
	E2E_PEMILIK=$CRAWL_PEMILIK E2E_OP=$CRAWL_OP E2E_DEV=$CRAWL_DEV py "$CLOUD" <<'PY'
from frappe.twofactor import get_otpsecret_for_, set_default
from bpt import peran
from bpt.replikasi import akun, akun_pemilik
PEMILIK, OP, DEV = os.environ["E2E_PEMILIK"], os.environ["E2E_OP"], os.environ["E2E_DEV"]
pf = frappe.db.get_value("Plant Floor", {"bpt_kode": "SMD"}, ["name", "company"], as_dict=True)
cek(pf, "no SMD Plant Floor on the cloud")
# siapkan turned the scheduler off, so the reposts each check-2 DO queued never ran, and every stock report says
# "Item valuation reposting in progress": run them as the hourly job would
from erpnext.stock.doctype.repost_item_valuation.repost_item_valuation import execute_reposting_entry
for nama in frappe.get_all("Repost Item Valuation", filters={"status": "Queued", "docstatus": 1}, pluck="name"):
	execute_reposting_entry(nama)
frappe.db.commit()
if not frappe.db.exists("User", PEMILIK):
	frappe.get_doc({"doctype": "User", "email": PEMILIK, "first_name": "Crawl Pemilik", "send_welcome_email": 0,
		"user_type": "System User", "roles": [{"role": peran.PEMILIK}]}).insert(ignore_permissions=True)
peran.atur(PEMILIK, pf.company)
frappe.set_user(PEMILIK)  # the operator comes from the owner's own method, as the screen makes it
akun_pemilik.simpan_user(OP, "Crawl Operator", pf.name)
frappe.set_user("Administrator")
if not frappe.db.exists("User", DEV):
	frappe.get_doc({"doctype": "User", "email": DEV, "first_name": "Crawl Developer", "send_welcome_email": 0,
		"user_type": "System User", "roles": [{"role": "System Manager"}]}).insert(ignore_permissions=True)
rahasia = {}
for EMAIL in (PEMILIK, OP, DEV):
	set_default(f"{EMAIL}_otplogin", 1)  # enrolled: /login shows no QR
	rahasia[EMAIL] = {"pw": akun.beri_sandi_sementara(EMAIL), "otp": get_otpsecret_for_(EMAIL)}
frappe.db.commit()
with os.fdopen(os.open(os.path.join(E, "crawl_rahasia.json"), os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w") as f:
	os.fchmod(f.fileno(), 0o600)
	json.dump(rahasia, f)
print("accounts:", list(rahasia))
PY
	(cd "$REPO/tools" && BPT_BENCH="$BENCH" CRAWL_SITE="$CLOUD" CRAWL_RAHASIA_FILE="$CRAWL_RAHASIA" node desk_crawl.mjs "$CRAWL_PEMILIK" "$CRAWL_OP" "$CRAWL_DEV")
	printf '\nCRAWL LULUS\n'
	exit 0
fi
[ "$aksi" = uji ] || { echo "usage: tools/e2e_salinan.sh siapkan|uji|crawl <folder>" >&2; exit 2; }

GPID=""
NGINX_NAIK=0
gerbang_naik() {
	if [ "$GERBANG" = nginx ]; then
		# the real nginx in Docker (the cloud bench behind it, Host $CLOUD): the container is the gate
		# flag first: `naik` can fail after `docker run -d` (nginx never answers), and the EXIT trap must still
		# run `turun` (it tolerates an absent container), or the container stays and blocks the next run's port guard
		NGINX_NAIK=1
		"$REPO/tools/nginx_lokal.sh" naik "$E" >>"$E/gerbang.log" 2>&1 || { echo "nginx_lokal.sh naik failed (see $E/gerbang.log)" >&2; exit 1; }
		for _ in $(seq 50); do
			nc -z 127.0.0.1 "$PORT" 2>/dev/null && return 0
			sleep 0.1
		done
		echo "the nginx gate is not listening on $PORT" >&2
		exit 1
	fi
	python3.14 "$REPO/tools/gerbang_dev.py" --dengar "127.0.0.1:$PORT" --ke "$WEB" --host "$CLOUD" \
		--ca "$E/ca.crt" --cert "$E/server.crt" --key "$E/server.key" --gerbang-file "$E/gerbang" \
		>>"$E/gerbang.log" 2>&1 &
	GPID=$!
	for _ in $(seq 50); do
		nc -z 127.0.0.1 "$PORT" 2>/dev/null && return 0
		kill -0 "$GPID" 2>/dev/null || { echo "gerbang_dev.py did not start (see $E/gerbang.log)" >&2; exit 1; }
		sleep 0.1
	done
	echo "gerbang_dev.py is not listening on $PORT" >&2
	exit 1
}
gerbang_turun() {
	if [ "$NGINX_NAIK" = 1 ]; then
		"$REPO/tools/nginx_lokal.sh" turun >>"$E/gerbang.log" 2>&1 || true
		NGINX_NAIK=0
	fi
	if [ -n "$GPID" ]; then
		kill "$GPID" 2>/dev/null || true
		wait "$GPID" 2>/dev/null || true
		GPID=""
	fi
}
trap gerbang_turun EXIT

if nc -z 127.0.0.1 "$PORT" 2>/dev/null; then
	echo "port $PORT is in use: stop the other gate first (this script runs its own)" >&2
	exit 2
fi
mode_ok jadwal
gerbang_naik

PUTARAN='
from bpt.replikasi import salinan
h = salinan.putaran()
print("putaran:", h, frappe.db.get_single_value("Status Replikasi", "tahap"), frappe.db.get_single_value("Status Replikasi", "alasan") or "")
cek(h == "ok", f"putaran answered {h}")
'
putaran() { echo "$PUTARAN" | py "$ONPREM"; }

# --------------------------------------------------------------------------------------------------------------
if ikut 1; then
langkah "1. muat_awal, equal counts, cocokkan 35 days"
py "$ONPREM" <<'PY'
from bpt.replikasi import salinan
if frappe.db.get_single_value("Status Replikasi", "tahap") == "Berhenti":
	cek(False, f"the copy is stopped ({frappe.db.get_single_value('Status Replikasi', 'alasan')}): fix it, then salinan.lanjutkan")
hasil = salinan.muat_awal()
print("muat_awal:", hasil, "kursor", frappe.db.get_single_value("Status Replikasi", "kursor"))
cek(hasil == "ok", f"muat_awal answered {hasil}")
PY
HITUNG='
DT = ("Workstation Type", "Plant Floor", "Workstation", "Tabung LPG", "Retest Tabung", "Jejak Proses Tabung")
print(json.dumps({dt: frappe.db.count(dt) for dt in DT}))
'
H_CLOUD=$(echo "$HITUNG" | py "$CLOUD" | tail -1)
H_ONPREM=$(echo "$HITUNG" | py "$ONPREM" | tail -1)
echo "cloud:   $H_CLOUD"
echo "on-prem: $H_ONPREM"
[ "$H_CLOUD" = "$H_ONPREM" ] || { echo "GAGAL: counts differ"; exit 1; }
py "$ONPREM" <<'PY'
from frappe.utils import add_days, getdate, nowdate
from bpt.replikasi import cocok, salinan
h = cocok.cocokkan(salinan.Klien(), getdate(add_days(nowdate(), -34)), getdate(nowdate()))
print("cocokkan:", {k: v for k, v in h.items() if k != "lebih"}, "lebih", h["lebih"][:5])
cek(h["hasil"] == "ok" and h["selesai"], f"cocokkan {h['hasil']} {h['alasan']}")
cek(h["diperbaiki"] == 0 and h["lebih"] == [] and not h["ditolak"], "the copy differs from the cloud after muat_awal")
PY
fi

# --------------------------------------------------------------------------------------------------------------
if ikut 2; then
langkah "2. cloud: Workstation status, Workstation Type rename, DO submit and cancel -> putaran"
py "$CLOUD" <<'PY'
ws = frappe.db.get_value("Workstation", {"bpt_stasiun": 9, "plant_floor": ("is", "set")}, ["name", "status"], as_dict=True)
baru = "Maintenance" if ws.status != "Maintenance" else "Production"
d = frappe.get_doc("Workstation", ws.name)
d.status = baru
d.save(ignore_permissions=True)
simpan("ws", [ws.name, baru])
frappe.rename_doc("Workstation Type", "Manual", "Manual E2E", force=True)
frappe.db.commit()
print("cloud:", ws.name, ws.status, "->", baru, "; Workstation Type Manual -> Manual E2E")
PY
putaran
py "$ONPREM" <<'PY'
ws, status = keadaan()["ws"]
cek(frappe.db.get_value("Workstation", ws, "status") == status, f"{ws} status did not follow")
cek(frappe.db.exists("Workstation Type", "Manual E2E") and not frappe.db.exists("Workstation Type", "Manual"), "rename not applied")
n = frappe.db.count("Workstation", {"workstation_type": "Manual E2E"})
cek(n > 0 and not frappe.db.count("Workstation", {"workstation_type": "Manual"}), "Workstation links did not follow the rename")
print("on-prem:", ws, status, "; Manual E2E on", n, "Workstations")
PY
py "$CLOUD" <<'PY'
frappe.rename_doc("Workstation Type", "Manual E2E", "Manual", force=True)
from bpt import peran, stok
pf = frappe.db.get_value("Plant Floor", {"bpt_kode": "SMD"})
company = frappe.db.get_value("Plant Floor", pf, "company")
tutup = stok.tutup_terakhir(company)
cek(tutup, "no closed stock day for SMD: run tools/e2e_salinan.sh siapkan first")
kode = frappe.get_all("Tabung LPG", filters={"bpt_terakhir": pf, "status": "Siap Kirim", "retest_terakhir": ("<=", tutup), "do_terakhir": ("is", "not set")}, pluck="name", limit=2, order_by="name")
cek(len(kode) == 2, "no Siap Kirim cylinders in SMD's gudang")
dn = frappe.get_doc({
	"doctype": "Delivery Note", "customer": frappe.db.get_value("Customer", {}), "company": company,
	"items": [{"item_code": stok.TABUNG, "qty": 2, "rate": 0, "allow_zero_valuation_rate": 1, "warehouse": stok.gudang(company)}],
	"bpt_tabung": [{"tabung": k} for k in kode],
}).insert(ignore_permissions=True)
dn.submit()
frappe.db.commit()
simpan("do", [dn.name, kode])
print("cloud: DO", dn.name, "submitted:", kode, frappe.get_all("Tabung LPG", filters={"name": ("in", kode)}, pluck="status"))
PY
putaran
py "$ONPREM" <<'PY'
dn, kode = keadaan()["do"]
st = frappe.get_all("Tabung LPG", filters={"name": ("in", kode)}, pluck="status")
cek(st == ["Beredar", "Beredar"], f"the copy did not see the DO: {st}")
cek(frappe.db.exists("Workstation Type", "Manual") and not frappe.db.exists("Workstation Type", "Manual E2E"), "rename back not applied")
print("on-prem: shipped", kode, st, "; Workstation Type back to Manual")
PY
py "$CLOUD" <<'PY'
dn, kode = keadaan()["do"]
frappe.get_doc("Delivery Note", dn).cancel()
frappe.db.commit()
print("cloud: DO", dn, "cancelled:", frappe.get_all("Tabung LPG", filters={"name": ("in", kode)}, pluck="status"))
PY
putaran
py "$ONPREM" <<'PY'
dn, kode = keadaan()["do"]
st = frappe.get_all("Tabung LPG", filters={"name": ("in", kode)}, pluck="status")
cek(st == ["Siap Kirim", "Siap Kirim"], f"the copy did not see the cancel: {st}")
print("on-prem: after cancel", kode, st)
PY
fi

# --------------------------------------------------------------------------------------------------------------
if ikut 3; then
langkah "3. a Retest Tabung deleted on the cloud -> archived on the copy"
py "$CLOUD" <<'PY'
nama = frappe.db.sql("""select r.name from `tabRetest Tabung` r where not exists (select 1 from `tabTabung Dikirim` d
	where d.retest = r.name) order by r.creation desc limit 1""", pluck=True)[0]
frappe.delete_doc("Retest Tabung", nama, ignore_permissions=True, force=True)
frappe.db.commit()
simpan("hapus", nama)
print("cloud: deleted", nama)
PY
putaran
py "$ONPREM" <<'PY'
nama = keadaan()["hapus"]
cek(not frappe.db.exists("Retest Tabung", nama), f"{nama} is still in the copy's table")
cek(not frappe.db.count("Jejak Proses Tabung", {"parent": nama}), f"{nama}'s trail rows stayed")
a = frappe.db.get_value("Arsip Replikasi", {"ref_doctype": "Retest Tabung", "nama": nama}, ["name", "status"], as_dict=True)
cek(a and a.status == "Diarsip", f"{nama} is not in Arsip Replikasi")
print("on-prem:", nama, "gone, archived as", a.name, a.status)
PY
fi

# --------------------------------------------------------------------------------------------------------------
if ikut 4; then
langkah "4. the copy changes one BPT's Alokasi -> putaran -> the cloud has it, modified unchanged"
py "$CLOUD" <<'PY'
pf = frappe.db.get_value("Plant Floor", {"bpt_kode": "SMD"})
r = frappe.db.get_value("Alokasi Tabung", {"plant_floor": pf}, ["name", "alokasi_harian", "modified"], as_dict=True)
cek(r, f"no Alokasi Tabung row for {pf} on the cloud")
simpan("alokasi_cloud", [r.name, str(r.modified)])
print("cloud before:", r.name, r.alokasi_harian, r.modified)
PY
py "$ONPREM" <<'PY'
import random
pf = frappe.db.get_value("Plant Floor", {"bpt_kode": "SMD"})
nama = frappe.db.get_value("Alokasi Tabung", {"plant_floor": pf})
cek(nama, f"no Alokasi Tabung row for {pf} on the copy")
d = frappe.get_doc("Alokasi Tabung", nama)
d.alokasi_harian = random.Random().randint(1000, 1999) if d.alokasi_harian != 1500 else 1501
d.save(ignore_permissions=True)
frappe.db.commit()
simpan("alokasi", [pf, d.alokasi_harian])
print("on-prem:", nama, "alokasi_harian ->", d.alokasi_harian)
PY
putaran
py "$CLOUD" <<'PY'
pf, nilai = keadaan()["alokasi"]
nama, modified = keadaan()["alokasi_cloud"]
r = frappe.db.get_value("Alokasi Tabung", nama, ["alokasi_harian", "modified", "diubah_salinan"], as_dict=True)
cek(r.alokasi_harian == nilai, f"the cloud has {r.alokasi_harian}, the copy {nilai}")
cek(str(r.modified) == modified, f"the cloud's modified moved: {modified} -> {r.modified}")
print("cloud after:", nama, r.alokasi_harian, "modified", r.modified, "diubah_salinan", r.diubah_salinan)
PY
fi

# --------------------------------------------------------------------------------------------------------------
if ikut 5; then
langkah "5. gate down -> Gagal with a ~60 s backoff; gate up -> Normal after the backoff"
gerbang_turun
py "$ONPREM" <<'PY'
from bpt.replikasi import salinan
h = salinan.putaran()
s = {k: frappe.db.get_single_value("Status Replikasi", k) for k in ("tahap", "alasan", "jeda_detik", "jalan_lagi", "gagal_berturut")}
print("putaran:", h, s)
cek(h == "gagal" and s["tahap"] == "Gagal", "a dead gate must give tahap Gagal")
cek(48 <= int(s["jeda_detik"]) <= 72 and s["gagal_berturut"] == 1, f"first backoff must be 60 s ±20 %: {s['jeda_detik']}")
cek(salinan.putaran() == "jeda", "a round inside the backoff must wait")
simpan("jalan_lagi", str(s["jalan_lagi"]))
PY
gerbang_naik
TUNGGU=$(py "$ONPREM" <<'PY' | tail -1
from frappe.utils import get_datetime, now_datetime
print(max(0, int((get_datetime(keadaan()["jalan_lagi"]) - now_datetime()).total_seconds()) + 2))
PY
)
echo "waiting ${TUNGGU}s for the backoff"
sleep "$TUNGGU"
py "$ONPREM" <<'PY'
from bpt.replikasi import salinan
h = salinan.putaran()
s = {k: frappe.db.get_single_value("Status Replikasi", k) for k in ("tahap", "alasan", "jeda_detik", "gagal_berturut")}
print("putaran:", h, s)
cek(h == "ok" and s["tahap"] == "Normal" and s["gagal_berturut"] == 0, "the copy did not recover")
PY
fi

# --------------------------------------------------------------------------------------------------------------
# login(site, user, pw[, otp secret]) -> (status, the user the cookie jar is signed in as or None, message). The
# session is judged by asking the server who the jar is (get_logged_user), not by the cookie: the dev server has
# been seen to answer step 1 of a 2FA sign-in with a cookie `sid=Administrator`, which names no session (403).
# `login.sesi` is the last call's requests.Session (check 12 downloads with it). Defined outside check 6: check 12
# uses it too, also with MULAI=12.
LOGIN='
import requests
from frappe.sessions import clear_sessions
def login(site, user, pw, rahasia=None):
	s = requests.Session()
	s.trust_env = False
	r = s.post(os.environ["E2E_WEB"] + "/api/method/login", data={"usr": user, "pwd": pw}, headers={"Host": site})
	j = r.json() if r.headers.get("content-type", "").startswith("application/json") else {}
	if r.status_code == 200 and j.get("tmp_id") and rahasia:
		import time
		import pyotp
		# pyotp verifies the current 30 s window only: a code made in its last seconds can reach the server in
		# the next one ("Incorrect Verification code", check 9 on 2026-11-04), so wait for a fresh window first
		sisa = 30 - time.time() % 30
		if sisa < 3:
			time.sleep(sisa + 0.2)
		r = s.post(os.environ["E2E_WEB"] + "/api/method/login", data={"otp": pyotp.TOTP(rahasia).now(), "tmp_id": j["tmp_id"]}, headers={"Host": site})
		j = r.json() if r.headers.get("content-type", "").startswith("application/json") else {}
	wer = s.get(os.environ["E2E_WEB"] + "/api/method/frappe.auth.get_logged_user", headers={"Host": site})
	siapa = wer.json().get("message") if wer.status_code == 200 else None
	print("  cookie sid:", repr(s.cookies.get("sid")), "-> get_logged_user", wer.status_code, repr(siapa))
	login.sesi = s
	return r.status_code, (siapa if siapa not in (None, "Guest") else None), j.get("message")
def pengguna_uji(email, pw):
	"""A throwaway user with no role (the mode refuses the role on save: peran_sql adds it afterwards)."""
	from frappe.utils.password import update_password
	if frappe.db.exists("User", email):
		hapus_uji(email)
	frappe.get_doc({"doctype": "User", "email": email, "first_name": "E2E", "send_welcome_email": 0, "user_type": "System User"}).insert(ignore_permissions=True)
	update_password(email, pw)
	frappe.db.commit()
def peran_sql(email, role):
	frappe.db.sql("""insert into `tabHas Role` (name, parent, parenttype, parentfield, role, creation, modified, owner, modified_by)
		values (%s, %s, "User", "roles", %s, now(), now(), "Administrator", "Administrator")""", (frappe.generate_hash(length=10), email, role))
	frappe.db.commit()
def hapus_uji(email):
	frappe.db.delete("Has Role", {"parent": email})
	clear_sessions(email, force=True)
	frappe.delete_doc("User", email, ignore_permissions=True, force=True)
	frappe.db.commit()
'
if ikut 6; then
langkah "6. owner on the copy and Pertamina on the cloud are refused at sign-in"
py "$ONPREM" <<PY
$LOGIN
from frappe.twofactor import get_otpsecret_for_, set_default
from bpt import peran
EMAIL, PW = "pemilik.e2e@sumedang.test", frappe.generate_hash(length=20) + "aA1!"
try:
	pengguna_uji(EMAIL, PW)
	set_default(f"{EMAIL}_otplogin", 1)  # enrolled, so step 1 returns no QR and step 2 is a real OTP
	rahasia = get_otpsecret_for_(EMAIL)
	frappe.db.commit()
	# control: the same user without the owner role signs in with its OTP, so the refusal below is the role's
	kode, sid, pesan = login(frappe.local.site, EMAIL, PW, rahasia)
	print("on-prem control (no role) sign-in:", kode, sid)
	cek(kode == 200 and sid == EMAIL, "control: a user with no role and a valid OTP must sign in on the copy")
	clear_sessions(EMAIL, force=True)
	frappe.db.commit()
	peran_sql(EMAIL, peran.PEMILIK)
	kode, sid, pesan = login(frappe.local.site, EMAIL, PW, rahasia)
	frappe.db.rollback()
	print("on-prem owner sign-in:", kode, sid, repr(pesan))
	cek(kode in (401, 403) and not sid and not frappe.db.count("Sessions", {"user": EMAIL}), "an owner signed in on the copy")
finally:
	hapus_uji(EMAIL)
	from frappe.twofactor import clear_default
	clear_default(f"{EMAIL}_otplogin")
	clear_default(f"{EMAIL}_otpsecret")
	frappe.db.commit()
PY
py "$CLOUD" <<PY
$LOGIN
from frappe.twofactor import get_otpsecret_for_, set_default
from bpt import peran
EMAIL, PW = "pertamina.e2e@contoh.invalid", frappe.generate_hash(length=20) + "aA1!"
try:
	pengguna_uji(EMAIL, PW)
	set_default(f"{EMAIL}_otplogin", 1)  # enrolled, so step 1 returns no QR and step 2 is a real OTP
	rahasia = get_otpsecret_for_(EMAIL)
	frappe.db.commit()
	# the cloud asks for the OTP too (spec §7.2 A): a password alone makes no session
	kode, sid, pesan = login(frappe.local.site, EMAIL, PW)
	frappe.db.rollback()
	print("cloud password-only sign-in:", kode, sid)
	cek(not sid and not frappe.db.count("Sessions", {"user": EMAIL}), "a password alone signed in on the cloud")
	frappe.db.rollback()  # a fresh snapshot: the control's session below is written by the web server
	# control: the same user without the Pertamina role signs in with its OTP, so the refusal below is the role's
	kode, sid, pesan = login(frappe.local.site, EMAIL, PW, rahasia)
	print("cloud control (no role) sign-in:", kode, sid)
	cek(kode == 200 and sid == EMAIL, "control: a user with no role and a valid OTP must sign in on the cloud")
	clear_sessions(EMAIL, force=True)
	frappe.db.commit()
	peran_sql(EMAIL, peran.PERTAMINA)
	kode, sid, pesan = login(frappe.local.site, EMAIL, PW, rahasia)
	print("cloud Pertamina sign-in:", kode, sid, repr(pesan))
	frappe.db.rollback()
	cek(kode in (401, 403) and not sid and not frappe.db.count("Sessions", {"user": EMAIL}), "a Pertamina user signed in on the cloud")
finally:
	hapus_uji(EMAIL)
	from frappe.twofactor import clear_default
	clear_default(f"{EMAIL}_otplogin")
	clear_default(f"{EMAIL}_otpsecret")
	frappe.db.commit()
PY
fi

# --------------------------------------------------------------------------------------------------------------
if ikut 7; then
langkah "7. BPT Live on the copy as Admin Pertamina: 'Data per' badge, no Asisten button"
ADMIN=admin.e2e@pertamina.invalid
RAHASIA="$E/admin_e2e.json"  # the temporary password and OTP secret: a 0600 file, never an env var or argument
hapus_admin() {
	rm -f "$RAHASIA"
	py "$ONPREM" <<PY
from frappe.sessions import clear_sessions
from frappe.twofactor import clear_default
EMAIL = "$ADMIN"
if frappe.db.exists("User", EMAIL):
	clear_sessions(EMAIL, force=True)
	frappe.db.delete("Has Role", {"parent": EMAIL})
	frappe.delete_doc("User", EMAIL, ignore_permissions=True, force=True)
clear_default(f"{EMAIL}_otplogin")
clear_default(f"{EMAIL}_otpsecret")
frappe.db.commit()
cek(not frappe.db.exists("User", EMAIL), "the e2e admin was not removed")
print("removed", EMAIL)
PY
}
trap 'gerbang_turun; hapus_admin' EXIT
py "$ONPREM" <<PY
from frappe.twofactor import get_otpsecret_for_, set_default
from bpt.replikasi import akun
EMAIL = "$ADMIN"
pw = akun.sandi_sementara(EMAIL) if frappe.db.exists("User", EMAIL) else akun.buat_admin(EMAIL)
set_default(f"{EMAIL}_otplogin", 1)  # enrolled: /login shows no QR
rahasia = get_otpsecret_for_(EMAIL)
frappe.db.commit()
with os.fdopen(os.open("$RAHASIA", os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w") as f:
	os.fchmod(f.fileno(), 0o600)
	json.dump({"pw": pw, "otp": rahasia}, f)
PY
(cd "$REPO/tools" && E2E_ADMIN=$ADMIN E2E_RAHASIA_FILE="$RAHASIA" node --input-type=module - <<'JS')
import {chromium} from 'playwright-core';
import crypto from 'node:crypto';
import fs from 'node:fs';

const {pw, otp} = JSON.parse(fs.readFileSync(process.env.E2E_RAHASIA_FILE, 'utf8'));
fs.rmSync(process.env.E2E_RAHASIA_FILE);  // read once; the shell removes it again on exit
const base = `http://${process.env.E2E_ONPREM}:8001`.replace(':8001', ':' + new URL(process.env.E2E_WEB).port);
const totp = (rahasia) => {  // RFC 6238, as pyotp: base32 secret, SHA-1, 30 s, 6 digits
  const abc = 'ABCDEFGHIJKLMNOPQRSTUVWXYZ234567';
  let bit = '';
  for (const c of rahasia.replace(/=+$/, '').toUpperCase()) bit += abc.indexOf(c).toString(2).padStart(5, '0');
  const kunci = Buffer.from(bit.match(/.{8}/g).map((b) => parseInt(b, 2)));
  const n = Buffer.alloc(8);
  n.writeBigUInt64BE(BigInt(Math.floor(Date.now() / 30000)));
  const h = crypto.createHmac('sha1', kunci).update(n).digest();
  const o = h[h.length - 1] & 15;
  return String((h.readUInt32BE(o) & 0x7fffffff) % 1e6).padStart(6, '0');
};
// pyotp verifies the current 30 s window only: a code made in its last seconds can reach the server in the next one
// ("Incorrect Verification code", check 9 on 2026-11-04), so wait for a fresh window first
const jendelaBaru = async () => {
  const sisa = 30000 - (Date.now() % 30000);
  if (sisa < 3000) await new Promise((r) => setTimeout(r, sisa + 200));
};
const gagal = (m) => { console.log('GAGAL: ' + m); process.exitCode = 1; };
const exe = process.env.BPT_CHROME || undefined;  // unset: the Chromium build of the pinned playwright-core
const browser = await chromium.launch({executablePath: exe, headless: true, args: ['--use-angle=metal', '--ignore-gpu-blocklist', '--enable-gpu',
  ...(process.env.BPT_HOST_IP ? ['--host-resolver-rules=MAP *.localhost ' + process.env.BPT_HOST_IP] : [])]});
try {
  const page = await (await browser.newContext({viewport: {width: 1440, height: 900}})).newPage();
  const galatJs = [];
  page.on('pageerror', (e) => galatJs.push(`${page.url()}: ${e?.stack || e?.message || JSON.stringify(e)}`));
  page.on('response', (r) => { if (r.status() >= 400) console.log('  HTTP', r.status(), r.request().method(), r.url().replace(base, '').slice(0, 120)); });
  page.on('console', (m) => { if (m.type() === 'error') console.log('  console:', m.text().slice(0, 200)); });
  await page.goto(base + '/login');
  const post = (path, data) => page.evaluate(async ([path, data]) => {
    const r = await fetch(path, {method: 'POST', body: new URLSearchParams(data), headers: {Accept: 'application/json',
      'X-Frappe-CSRF-Token': window.frappe?.csrf_token || ''}});
    return {status: r.status, body: await r.json().catch(() => ({}))};
  }, [path, data]);
  const masuk = async (sandi) => {
    const a = await post('/api/method/login', {usr: process.env.E2E_ADMIN, pwd: sandi});
    if (a.status !== 200 || !a.body.tmp_id) return a;
    await jendelaBaru();
    return post('/api/method/login', {otp: totp(otp), tmp_id: a.body.tmp_id});
  };
  let r = await masuk(pw);
  console.log('sign-in with the temporary password + OTP:', r.status);
  if (r.status !== 200) throw new Error('admin sign-in failed: ' + JSON.stringify(r.body).slice(0, 200));
  // the temporary-password gate: only ganti_sandi works; a wrong old password is a 417, the session stays
  await page.goto(base + '/desk');
  await page.waitForFunction(() => window.frappe?.csrf_token && window.frappe.boot, null, {timeout: 60000});
  const baru = 'E2e-' + crypto.randomBytes(9).toString('base64url') + '9!';
  r = await post('/api/method/bpt.replikasi.akun.ganti_sandi', {pwd_lama: 'salah-' + pw, pwd_baru: baru});
  console.log('ganti_sandi with a wrong old password:', r.status);
  if (r.status !== 417) gagal('a wrong old password must be 417, got ' + r.status);
  r = await post('/api/method/bpt.replikasi.akun.ganti_sandi', {pwd_lama: pw, pwd_baru: baru});
  console.log('ganti_sandi:', r.status);
  if (r.status !== 200) throw new Error('ganti_sandi failed: ' + JSON.stringify(r.body).slice(0, 300));
  // while the temporary password stood, the gate answered Desk's own calls (getpage, events, notifications) with
  // 403 by design (akun._gerbang_sandi) and Desk left an unhandled rejection; only BPT Live's errors count
  galatJs.length = 0;

  await page.goto(base + '/desk/bpt-live');
  const lencana = page.locator('.data-per');
  await lencana.waitFor({state: 'visible', timeout: 60000});
  const teks = await lencana.textContent();
  console.log('badge:', JSON.stringify(teks));
  if (!/^Data per \d\d:\d\d$/.test(teks)) gagal('the badge must read "Data per HH:MM", got ' + teks);
  await page.waitForTimeout(4000);  // the Asisten bundle mounts its button shortly after boot
  const asisten = await page.locator('#bpt-asisten').count();
  console.log('Asisten button:', asisten ? 'present' : 'absent');
  if (asisten) gagal('the Asisten button shows on the copy');
  const dialog = await page.locator('.modal.show .msgprint, .modal.show .modal-title').allTextContents();
  if (dialog.length) gagal('a dialog shows on BPT Live: ' + dialog.join(' | '));
  if (galatJs.length) gagal('JS errors: ' + galatJs.join(' | ').slice(0, 300));
  await page.screenshot({path: process.env.E2E_DIR + '/e2e_bpt_live.png'});
  console.log('still:', process.env.E2E_DIR + '/e2e_bpt_live.png');
} finally {
  await browser.close();
}
JS
trap gerbang_turun EXIT
hapus_admin
fi
# --------------------------------------------------------------------------------------------------------------
if ikut 9; then
langkah "9. cloud: owner signs in by password (otp off), its Pengguna screen, an operator it makes, MBD refused, then otp on"
PEMILIK=pemilik.e2e@contoh.invalid
OP=operator.e2e@contoh.invalid
OP_MBD=operator.mbd.e2e@contoh.invalid
RAHASIA9="$E/pemilik_e2e.json"  # the owner's temporary password: a 0600 file, never an env var or argument
hapus_pemilik() {
	rm -f "$RAHASIA9"
	E2E_HAPUS="$OP $OP_MBD $PEMILIK" py "$CLOUD" <<<"$HAPUS_CLOUD"
	py "$CLOUD" <<<"$AKSES_KEMBALI"
}
trap 'gerbang_turun; hapus_pemilik' EXIT
hapus_pemilik  # a run that died before its cleanup must not leave an enrolled owner (no QR then)
py "$CLOUD" <<<"$AKSES_OTP_MATI"
E2E_PEMILIK=$PEMILIK py "$CLOUD" <<'PY'
from bpt import peran
from bpt.replikasi import akun
PEMILIK = os.environ["E2E_PEMILIK"]
pf = frappe.db.get_value("Plant Floor", {"bpt_kode": "SMD"}, ["name", "company"], as_dict=True)
mbd = frappe.db.get_value("Plant Floor", {"bpt_kode": "MBD"})
cek(pf and mbd, "the cloud needs the SMD and MBD BPTs (seed_demo)")
frappe.get_doc({"doctype": "User", "email": PEMILIK, "first_name": "E2E Pemilik", "send_welcome_email": 0,
	"user_type": "System User", "roles": [{"role": peran.PEMILIK}]}).insert(ignore_permissions=True)
peran.atur(PEMILIK, pf.company)
pw = akun.beri_sandi_sementara(PEMILIK)  # the first sign-in: password alone (its role's `otp` is off), then the dialog
frappe.db.commit()
with os.fdopen(os.open(os.path.join(E, "pemilik_e2e.json"), os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w") as f:
	os.fchmod(f.fileno(), 0o600)
	json.dump({"pw": pw, "pf": pf.name, "mbd": mbd}, f)
print("owner", PEMILIK, "of", pf.company)
PY
[ "$(stat -f %Lp "$RAHASIA9" 2>/dev/null || stat -c %a "$RAHASIA9")" = 600 ] ||
	{ echo "GAGAL: secret file is not 0600"; exit 1; }
(cd "$REPO/tools" && E2E_PEMILIK=$PEMILIK E2E_OP=$OP E2E_OP_MBD=$OP_MBD E2E_RAHASIA_FILE="$RAHASIA9" \
	node --input-type=module - <<'JS')
import {chromium} from 'playwright-core';
import crypto from 'node:crypto';
import fs from 'node:fs';

const {pw, pf, mbd} = JSON.parse(fs.readFileSync(process.env.E2E_RAHASIA_FILE, 'utf8'));
fs.rmSync(process.env.E2E_RAHASIA_FILE);  // read once; the shell removes it again on exit
const {E2E_PEMILIK: PEMILIK, E2E_OP: OP, E2E_OP_MBD: OP_MBD} = process.env;
const base = `http://${process.env.E2E_CLOUD}:${new URL(process.env.E2E_WEB).port}`;
const gagal = (m) => { throw new Error(m); };
const exe = process.env.BPT_CHROME || undefined;  // unset: the Chromium build of the pinned playwright-core
const browser = await chromium.launch({executablePath: exe, headless: true, args: ['--use-angle=metal', '--ignore-gpu-blocklist', '--enable-gpu',
  ...(process.env.BPT_HOST_IP ? ['--host-resolver-rules=MAP *.localhost ' + process.env.BPT_HOST_IP] : [])]});
const halaman = async () => {
  const page = await (await browser.newContext({viewport: {width: 1440, height: 900}})).newPage();
  page.galat = [];
  page.on('pageerror', (e) => page.galat.push(`${page.url()}: ${e?.stack || e?.message || JSON.stringify(e)}`));
  page.on('response', (r) => { if (r.status() >= 400) console.log('  HTTP', r.status(), r.request().method(), r.url().replace(base, '').slice(0, 120)); });
  await page.goto(base + '/login');
  return page;
};
const kirim = (page, path, data, method = 'POST') => page.evaluate(async ([path, data, method]) => {
  const q = new URLSearchParams(data);
  const r = await fetch(method === 'GET' ? `${path}?${q}` : path, {method, body: method === 'GET' ? undefined : q,
    headers: {Accept: 'application/json', 'X-Frappe-CSRF-Token': window.frappe?.csrf_token || ''}});
  return {status: r.status, body: await r.json().catch(() => ({}))};
}, [path, data, method]);
const siapa = async (page) => (await kirim(page, '/api/method/frappe.auth.get_logged_user', {}, 'GET')).body.message;
// an owner or operator with its role's `otp` off (AKSES_OTP_MATI, the default since 2026-12-20): the password alone
// signs in, no OTP step, no QR
const masukSandi = async (page, user, sandi) => {
  const a = await kirim(page, '/api/method/login', {usr: user, pwd: sandi});
  console.log(`${user} sign-in (password only):`, a.status, 'tmp_id', Boolean(a.body.tmp_id));
  if (a.status !== 200 || a.body.tmp_id || a.body.verification) gagal(`${user}: a password alone must sign in: ` + JSON.stringify(a.body).slice(0, 200));
};
// Desk with a temporary password: the gate's dialog (blokir.bundle.js) is the only way on; filled and sent by hand
const gantiSandi = async (page, user, lama) => {
  await page.goto(base + '/desk');
  const d = page.locator('.modal.show').filter({hasText: 'Ganti Sandi'});
  await d.waitFor({state: 'visible', timeout: 60000});
  const baru = 'E2e-' + crypto.randomBytes(9).toString('base64url') + '9!';
  await d.locator('input[data-fieldname="lama"]').fill(lama);
  await d.locator('input[data-fieldname="baru"]').fill(baru);
  await d.locator('input[data-fieldname="ulang"]').fill(baru);
  const [r] = await Promise.all([
    page.waitForResponse((x) => x.url().includes('bpt.replikasi.akun.ganti_sandi'), {timeout: 30000}),
    d.locator('.btn-primary').click(),
  ]);
  console.log(`${user} ganti_sandi from the dialog:`, r.status());
  if (r.status() !== 200) gagal(`${user}: ganti_sandi answered ` + r.status());
  await page.waitForLoadState('load');
  await page.waitForFunction(() => window.frappe?.boot?.user && !window.frappe.boot.bpt_sandi_sementara, null,
    {timeout: 60000});
  page.galat.length = 0;  // the gate answered Desk's startup calls 403 by design while the temporary password stood
  return baru;
};
const tanpaDialog = async (page, layar) => {
  const dialog = await page.locator('.modal.show .modal-title, .modal.show .msgprint').allTextContents();
  if (dialog.length) gagal(`a dialog shows on ${layar}: ` + dialog.join(' | '));
  if (page.galat.length) gagal(`JS errors on ${layar}: ` + page.galat.join(' | ').slice(0, 300));
};
try {
  // 1-2. the owner: the temporary password alone, then changed in the dialog
  const owner = await halaman();
  await masukSandi(owner, PEMILIK, pw);
  const sandiBaru = await gantiSandi(owner, PEMILIK, pw);
  if (await siapa(owner) !== PEMILIK) gagal('the owner is not signed in after ganti_sandi');

  // 3. its Pengguna screen opens with no dialog and draws its table (the seed's SMD operator, or none)
  const bukaLayar = async () => {
    await owner.goto(base + '/desk/pengguna-bengkel');
    const tabel = owner.locator('.bpt-pengguna .tabel');
    await tabel.locator('table, .pesan:not(:has-text("Memuat"))').first().waitFor({state: 'visible', timeout: 60000});
    await owner.waitForTimeout(1500);  // a late refused call would pop its dialog now
    const galat = (await owner.locator('.bpt-pengguna .galat').textContent()).trim();
    if (galat) gagal('the Pengguna screen shows an error: ' + galat);
    await tanpaDialog(owner, 'pengguna-bengkel');
    return tabel;
  };
  let tabel = await bukaLayar();
  console.log('pengguna-bengkel (before):', JSON.stringify((await tabel.textContent()).trim().slice(0, 80)));

  // 4. a new operator at SMD, its temporary password, then the table lists it
  const pemilik = '/api/method/bpt.replikasi.akun_pemilik.';
  let r = await kirim(owner, pemilik + 'simpan_user', {email: OP, nama: 'E2E Operator', plant_floor: pf});
  console.log('simpan_user (SMD):', r.status, JSON.stringify(r.body.message || {}));
  if (r.status !== 200 || !r.body.message?.baru) gagal('simpan_user for SMD: ' + JSON.stringify(r.body).slice(0, 300));
  r = await kirim(owner, pemilik + 'sandi_sementara', {email: OP});
  console.log('sandi_sementara:', r.status);
  const pwOp = r.body.message;
  if (r.status !== 200 || typeof pwOp !== 'string' || !pwOp) gagal('sandi_sementara failed: ' + r.status);
  tabel = await bukaLayar();
  if (!(await tabel.locator('table').count()) || !(await tabel.textContent()).includes(OP))
    gagal('the table does not list the new operator');
  console.log('pengguna-bengkel lists', OP);

  // the operator, in a context of its own: password alone, ganti_sandi, then it reads SMD's retests only
  const op = await halaman();
  await masukSandi(op, OP, pwOp);
  await gantiSandi(op, OP, pwOp);
  r = await kirim(op, '/api/method/frappe.client.get_list', {doctype: 'Retest Tabung', fields: '["plant_floor"]',
    group_by: 'plant_floor', order_by: 'plant_floor asc', limit_page_length: 0}, 'GET');
  const bpt = (r.body.message || []).map((x) => x.plant_floor);
  console.log('operator get_list Retest Tabung:', r.status, JSON.stringify(bpt));
  if (r.status !== 200 || bpt.length !== 1 || bpt[0] !== pf)
    gagal(`the operator must read ${pf}'s retests only, got ${JSON.stringify(bpt)}`);

  // 5. another company's BPT: refused, no account made
  r = await kirim(owner, pemilik + 'simpan_user', {email: OP_MBD, nama: 'E2E MBD', plant_floor: mbd});
  console.log('simpan_user (MBD):', r.status);
  if (r.status !== 403) gagal('simpan_user for MBD must be 403, got ' + r.status);

  // 6. the owner's changed password alone signs it in again (its OTP is switched on and checked after this script)
  const tanpa = await halaman();
  await masukSandi(tanpa, PEMILIK, sandiBaru);
  if (await siapa(tanpa) !== PEMILIK) gagal('the owner is not signed in by its password');

  // 7. Frappe's forgot-password on /login: refused in the button in Indonesian (akun.lupa_sandi,
  // bpt_login.bundle.js), no dialog, the same for an unknown address
  for (const alamat of [OP, 'tidak-ada.e2e@contoh.invalid']) {
    const lupa = await halaman();
    await lupa.goto(base + '/login#forgot');
    await lupa.locator('#forgot_email').fill(alamat);
    const [jawab] = await Promise.all([
      // login.js posts to "/" with cmd=frappe.core.doctype.user.user.reset_password
      lupa.waitForResponse((x) => (x.request().postData() || '').includes('reset_password'), {timeout: 30000}),
      lupa.locator('.btn-forgot').click(),
    ]);
    await lupa.waitForTimeout(500);
    const tombol = (await lupa.locator('.btn-forgot').textContent()).trim();
    console.log(`forgot-password (${alamat}):`, jawab.status(), JSON.stringify(tombol));
    if (jawab.status() !== 200 || !tombol.includes('Hubungi admin akun'))
      gagal(`forgot-password must be refused in the button, got ${jawab.status()} ${tombol}`);
    await tanpaDialog(lupa, '/login#forgot');
  }
} finally {
  await browser.close();
}
JS
E2E_PEMILIK=$PEMILIK E2E_OP=$OP E2E_OP_MBD=$OP_MBD py "$CLOUD" <<'PY'
from bpt.replikasi import akun
PEMILIK, OP, OP_MBD = os.environ["E2E_PEMILIK"], os.environ["E2E_OP"], os.environ["E2E_OP_MBD"]
company = frappe.get_all("User Permission", filters={"user": PEMILIK, "allow": "Company"}, pluck="for_value")
cek(not frappe.db.exists("User", OP_MBD), "simpan_user made the MBD account")
cek(akun.dibuat_pemilik(OP) == company[0], f"{OP} is not marked as {company[0]}'s owner-made account")
roles = akun.peran_user(OP)
cek(roles <= akun.PERAN_OPERATOR and "BPT User" in roles, f"{OP} holds {roles}")
print("operator", OP, "marked", company[0] + "; no", OP_MBD)
PY
# Setelan Akses `otp` switched on for Pemilik BPT (Abel 2026-12-20): the owner's open password session ends at its next
# request, its password alone now answers the OTP step (no session, no QR: no temporary password), the operator keeps
# signing in by password
E2E_PEMILIK=$PEMILIK E2E_OP=$OP py "$CLOUD" <<PY
$LOGIN
from frappe.utils.password import update_password
from bpt import akses, peran
from bpt.replikasi import akun
PEMILIK, OP, SITUS = os.environ["E2E_PEMILIK"], os.environ["E2E_OP"], os.environ["E2E_CLOUD"]
pw, pw_op = (frappe.generate_hash(length=20) + "aA1!" for _ in range(2))
update_password(PEMILIK, pw)
update_password(OP, pw_op)
frappe.db.commit()
code, siapa, _ = login(SITUS, PEMILIK, pw)
cek(code == 200 and siapa == PEMILIK, f"the owner's password session with otp off: {code} {siapa}")
sesi = login.sesi
akses._tulis({r: (f | {"otp"} if r == peran.PEMILIK else f) for r, f in akses.baris().items()})
frappe.db.commit()
cek(akun.perlu_otp(PEMILIK) and not akun.perlu_otp(OP), "otp on for Pemilik BPT only")
wer = sesi.get(os.environ["E2E_WEB"] + "/api/method/frappe.auth.get_logged_user", headers={"Host": SITUS})
print("owner's password session after otp on:", wer.status_code)
cek(wer.status_code != 200 or wer.json().get("message") != PEMILIK, "the owner's password session outlived otp switched on")
r = requests.post(os.environ["E2E_WEB"] + "/api/method/login", data={"usr": PEMILIK, "pwd": pw}, headers={"Host": SITUS})
j = r.json()
print("owner password-only sign-in with otp on:", r.status_code, "tmp_id", bool(j.get("tmp_id")), "qrcode", bool((j.get("verification") or {}).get("qrcode")))
cek(r.status_code == 200 and j.get("tmp_id"), "the owner's password step must answer 200 with a tmp_id")
cek(not (j.get("verification") or {}).get("qrcode"), "an old password was shown the QR")
code, siapa, _ = login(SITUS, PEMILIK, pw)
cek(siapa is None, f"a password alone signed the owner in with otp on: {siapa}")
code, siapa, _ = login(SITUS, OP, pw_op)
cek(code == 200 and siapa == OP, f"the operator lost its password sign-in: {code} {siapa}")
PY
trap gerbang_turun EXIT
hapus_pemilik
fi
# --------------------------------------------------------------------------------------------------------------
if ikut 10; then
langkah "10. Bengkel Baru: a developer registers a bengkel, its owner and a PC on /desk/bengkel; the copy follows; Nonaktifkan"
DEV10=dev.bengkel.e2e@contoh.invalid
PEMILIK10=pemilik.bengkel.e2e@contoh.invalid
OP10=operator.bengkel.e2e@contoh.invalid
ADMIN10=admin.bengkel.e2e@pertamina.invalid
RAHASIA10="$E/bengkel_e2e.json"  # the developer's and the copy admin's passwords and OTP secrets: 0600, never env
PC10="$E/pc10"                   # the PC's state folder (pc_tiruan.py), all 0600
KODE10="$E/kode10"               # the activation code read from the secret dialog: 0600
PC10B="$E/pc10b"                 # a second PC, live (not revoked), for the Nonaktifkan part
KODE10B="$E/kode10b"
SEED10=$(date +%s)
export E2E_DEV10=$DEV10 E2E_PEMILIK10=$PEMILIK10 E2E_OP10=$OP10 E2E_ADMIN10=$ADMIN10
export E2E_PC10=$PC10 E2E_KODE10=$KODE10 E2E_SEED10=$SEED10 E2E_REPO=$REPO E2E_GERBANG="$PER/gerbang_perangkat"
# what the run made, by the names it stored in e2e.json (bengkel10). Only a bengkel this check registered (its
# stored name, company == pf, and not a sample BPT: bpt_data_contoh 0) is touched. The copy first: it is fenced (flag bpt_replikasi) and deletes, not
# archives: 19 Workstations of ~160 would trip the archive brake (arsip.BATAS_PERSEN) and stop the puller; the
# cloud's change log then names rows the copy no longer holds, which the next page skips.
HAPUS_BENGKEL='
from bpt import peran, setup
b = keadaan().get("bengkel10") or {}
pf, company = b.get("pf"), b.get("company")
if pf:
	# not `setup.SITUS`: since 2026-12-09 every registered BPT with a location is a SITUS entry too, so the PT this
	# check registers always is one; a sample site is told by bpt_data_contoh (next line, 0 for a Bengkel page site)
	cek(company == pf, f"refused: {pf} is not a bengkel of check 10")
	cek(not frappe.db.get_value("Plant Floor", pf, "bpt_data_contoh"), f"refused: {pf} is a sample BPT")
	lama_flag = frappe.flags.bpt_replikasi
	frappe.flags.bpt_replikasi = True  # the copy fence (kunci.tolak_tulis); the cloud logs the deletes as usual
	try:
		for n in frappe.get_all("Retest Tabung", filters={"plant_floor": pf}, pluck="name"):
			frappe.delete_doc("Retest Tabung", n, ignore_permissions=True, force=True)
		for n in frappe.get_all("Tabung LPG", filters={"bpt_terakhir": pf}, pluck="name"):
			frappe.delete_doc("Tabung LPG", n, ignore_permissions=True, force=True)
		# the PC added on the page (perangkat.tambah, so not in the _uji_bersihkan list); the cloud only (not replicated)
		frappe.flags.bpt_perangkat = True
		try:
			for n in frappe.get_all("Perangkat Lokasi", filters={"plant_floor": pf}, pluck="name"):
				frappe.delete_doc("Perangkat Lokasi", n, ignore_permissions=True, force=True)
		finally:
			frappe.flags.bpt_perangkat = None
		for n in frappe.get_all("User", filters={"bpt_mesin_bpt": pf}, pluck="name"):
			frappe.db.delete("Has Role", {"parent": n})
			frappe.delete_doc("User", n, ignore_permissions=True, force=True)
		# the registered PT keeps its Alokasi row, unlinked as before the run (not replicated: each side its own)
		a = frappe.db.get_value("Alokasi Tabung", {"plant_floor": pf}, "name")
		if a:
			frappe.db.set_value("Alokasi Tabung", a, {"plant_floor": None, "mor": b["mor_awal"], "nonaktif": 0}, update_modified=False)
		for n in frappe.get_all("Workstation", filters={"plant_floor": pf}, pluck="name"):
			frappe.delete_doc("Workstation", n, ignore_permissions=True, force=True)
		if frappe.db.exists("Plant Floor", pf):
			frappe.delete_doc("Plant Floor", pf, ignore_permissions=True, force=True)
		if frappe.db.exists("Company", company):
			frappe.delete_doc("Company", company, ignore_permissions=True, force=True)
	finally:
		frappe.flags.bpt_replikasi = lama_flag
	peran.sinkron()
	frappe.db.commit()
	sisa = {dt: frappe.db.count(dt, f) for dt, f in (("Plant Floor", {"name": pf}), ("Workstation", {"plant_floor": pf}),
		("Perangkat Lokasi", {"plant_floor": pf}),
		("Retest Tabung", {"plant_floor": pf}), ("Company", {"name": company}), ("Warehouse", {"company": company}),
		("Alokasi Tabung", {"plant_floor": pf}))}
	cek(not any(sisa.values()), f"left behind on {frappe.local.site}: {sisa}")
	print("bengkel removed on", frappe.local.site + ":", pf)
'
hapus_bengkel() {
	rm -f "$RAHASIA10" "$KODE10" "$PC10"/* "$KODE10B" "$PC10B"/*
	rmdir "$PC10" "$PC10B" 2>/dev/null || true
	py "$ONPREM" <<'PY'
from frappe.sessions import clear_sessions
from frappe.twofactor import clear_default
EMAIL = os.environ["E2E_ADMIN10"]
if frappe.db.exists("User", EMAIL):
	clear_sessions(EMAIL, force=True)
	frappe.db.delete("Has Role", {"parent": EMAIL})
	frappe.delete_doc("User", EMAIL, ignore_permissions=True, force=True)
clear_default(f"{EMAIL}_otplogin")
clear_default(f"{EMAIL}_otpsecret")
frappe.db.commit()
cek(not frappe.db.exists("User", EMAIL), f"{EMAIL} was not removed")
PY
	py "$ONPREM" <<<"$HAPUS_BENGKEL"
	E2E_HAPUS="$OP10 $PEMILIK10 $DEV10" py "$CLOUD" <<<"$HAPUS_CLOUD"
	py "$CLOUD" <<<"$AKSES_KEMBALI"
	py "$CLOUD" <<<"$UJI_BERSIHKAN"  # the PC row and its account before its Plant Floor; the device config put back
	py "$CLOUD" <<<"$HAPUS_BENGKEL"
	py "$CLOUD" <<'PY'
simpan("bengkel10", None)
print("bengkel10 forgotten")
PY
}
trap 'gerbang_turun; hapus_bengkel' EXIT
hapus_bengkel  # a run that died before its cleanup must not leave its bengkel or an enrolled account
py "$CLOUD" <<<"$AKSES_OTP_MATI"
py "$CLOUD" <<'PY'
import random, re, string
from bpt import bengkel, setup
from bpt.replikasi import akun
DEV = os.environ["E2E_DEV10"]
# a registered PT that is no bengkel yet, with coordinates and a plain name (any registered one would do)
calon = [t for t in bengkel.daftar()["terdaftar"] if t["lat"] is not None and t["lon"] is not None
	and re.fullmatch(r"[A-Za-z0-9 .,()-]+", t["nama"]) and frappe.db.exists("Alokasi Tabung", t["nama"])]
cek(calon, "no registered PT left to register (bpt/terdaftar.json)")
t = sorted(calon, key=lambda x: x["nama"])[0]
cek(not frappe.db.exists("Company", t["nama"]), f"{t['nama']} is already a Company")
ada = {a.upper() for a in frappe.get_all("Company", pluck="abbr")} | {k.upper() for k in frappe.get_all("Plant Floor", filters={"bpt_kode": ("is", "set")}, pluck="bpt_kode")} | {s["kode"] for s in setup.SITUS}
rng = random.Random(int(os.environ["E2E_SEED10"]))
while True:
	abbr = "Q" + "".join(rng.choice(string.ascii_uppercase) for _ in range(3))
	if abbr not in ada:
		break
simpan("bengkel10", {"pf": t["nama"], "company": t["nama"], "abbr": abbr, "mor": t["mor"],
	"mor_awal": frappe.db.get_value("Alokasi Tabung", t["nama"], "mor")})
frappe.get_doc({"doctype": "User", "email": DEV, "first_name": "E2E Developer", "send_welcome_email": 0,
	"user_type": "System User", "roles": [{"role": "System Manager"}]}).insert(ignore_permissions=True)
pw = akun.beri_sandi_sementara(DEV)  # not enrolled: /login shows the developer its QR
frappe.db.commit()
with os.fdopen(os.open(os.path.join(E, "bengkel_e2e.json"), os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w") as f:
	os.fchmod(f.fileno(), 0o600)
	f.write(json.dumps({"dev": {"pw": pw}}))
print("bengkel:", t["nama"], "MOR", t["mor"], "abbr", abbr, "; developer", DEV)
PY
[ "$(stat -f %Lp "$RAHASIA10" 2>/dev/null || stat -c %a "$RAHASIA10")" = 600 ] || { echo "GAGAL: secret file is not 0600"; exit 1; }
per_siap
py "$CLOUD" <<<"$UJI_SIAPKAN"  # the gate secret and the device CA: the PC activates in step A
# the browser parts: one script, three steps (E2E_LANGKAH), each signing in afresh from the 0600 file
IFS= read -r -d '' SIGN10 <<'JS' || true  # read, not $(cat <<...): macOS's bash 3.2 misparses a heredoc inside $( )
import {chromium} from 'playwright-core';
import {execFileSync} from 'node:child_process';
import crypto from 'node:crypto';
import fs from 'node:fs';

const R = process.env.E2E_RAHASIA_FILE;
// the fake PC, straight to the cloud bench (the gate secret from its 0600 file; the PC's leaf as nginx's
// X-BPT-Sertifikat). pcTiruan throws on a non-zero exit (the error carries status and stdout)
const LANGSUNG = ['--url', process.env.E2E_WEB, '--host', process.env.E2E_CLOUD, '--gerbang-file', process.env.E2E_GERBANG];
const pcTiruan = (sub, ...a) =>
  execFileSync('python3.14', [process.env.E2E_REPO + '/tools/pc_tiruan.py', sub, ...LANGSUNG, ...a], {encoding: 'utf8'}).trim();
const baca = () => JSON.parse(fs.readFileSync(R, 'utf8'));
const tulis = (o) => { fs.writeFileSync(R, JSON.stringify(o), {mode: 0o600}); fs.chmodSync(R, 0o600); };
const keadaan = JSON.parse(fs.readFileSync(process.env.E2E_DIR + '/e2e.json', 'utf8')).bengkel10;
const port = new URL(process.env.E2E_WEB).port;
const totp = (rahasia) => {  // RFC 6238, as pyotp: base32 secret, SHA-1, 30 s, 6 digits
  const abc = 'ABCDEFGHIJKLMNOPQRSTUVWXYZ234567';
  let bit = '';
  for (const c of rahasia.replace(/=+$/, '').toUpperCase()) bit += abc.indexOf(c).toString(2).padStart(5, '0');
  const kunci = Buffer.from(bit.match(/.{8}/g).map((b) => parseInt(b, 2)));
  const n = Buffer.alloc(8);
  n.writeBigUInt64BE(BigInt(Math.floor(Date.now() / 30000)));
  const h = crypto.createHmac('sha1', kunci).update(n).digest();
  const o = h[h.length - 1] & 15;
  return String((h.readUInt32BE(o) & 0x7fffffff) % 1e6).padStart(6, '0');
};
// pyotp verifies the current 30 s window only: wait for a fresh one when less than 3 s are left (check 9, 2026-11-04)
const jendelaBaru = async () => {
  const sisa = 30000 - (Date.now() % 30000);
  if (sisa < 3000) await new Promise((r) => setTimeout(r, sisa + 200));
};
const gagal = (m) => { throw new Error(m); };
const sandiAcak = () => 'E2e-' + crypto.randomBytes(9).toString('base64url') + '9!';
const exe = process.env.BPT_CHROME || undefined;  // unset: the Chromium build of the pinned playwright-core
const browser = await chromium.launch({executablePath: exe, headless: true, args: ['--use-angle=metal', '--ignore-gpu-blocklist', '--enable-gpu',
  ...(process.env.BPT_HOST_IP ? ['--host-resolver-rules=MAP *.localhost ' + process.env.BPT_HOST_IP] : [])]});
const SEMUA = [];  // every page, for a still of each when a step fails (gambarGagal)
const gambarGagal = async (e) => {
  for (const [i, p] of SEMUA.entries()) await p.screenshot({path: `${process.env.E2E_DIR}/e2e10_gagal_${i}.png`}).catch(() => {});
  console.log('stills:', process.env.E2E_DIR + '/e2e10_gagal_*.png');
  throw e;
};
const halaman = async (site) => {
  const base = `http://${site}:${port}`;
  const page = await (await browser.newContext({viewport: {width: 1440, height: 900}})).newPage();
  SEMUA.push(page);
  page.base = base;
  page.galat = [];
  page.on('pageerror', (e) => page.galat.push(`${page.url()}: ${e?.stack || e?.message || JSON.stringify(e)}`));
  page.on('response', (r) => { if (r.status() >= 400) console.log('  HTTP', r.status(), r.request().method(), r.url().replace(base, '').slice(0, 120)); });
  await page.goto(base + '/login');
  return page;
};
const kirim = (page, path, data, method = 'POST') => page.evaluate(async ([path, data, method]) => {
  const q = new URLSearchParams(data);
  const r = await fetch(method === 'GET' ? `${path}?${q}` : path, {method, body: method === 'GET' ? undefined : q,
    headers: {Accept: 'application/json', 'X-Frappe-CSRF-Token': window.frappe?.csrf_token || ''}});
  return {status: r.status, body: await r.json().catch(() => ({}))};
}, [path, data, method]);
// first sign-in: step 1 carries the enrolment key (akun._qr_login), step 2 the OTP made from it; returns the key
const daftarMasuk = async (page, user, sandi) => {
  const a = await kirim(page, '/api/method/login', {usr: user, pwd: sandi});
  const kunci = a.body?.verification?.qrcode?.kunci;
  console.log(`${user} step 1:`, a.status, 'qrcode.kunci', Boolean(kunci));
  if (a.status !== 200 || !a.body.tmp_id || !kunci) gagal(`${user}: step 1 must answer a tmp_id and qrcode.kunci`);
  await jendelaBaru();
  const b = await kirim(page, '/api/method/login', {otp: totp(kunci), tmp_id: a.body.tmp_id});
  console.log(`${user} step 2 (OTP):`, b.status);
  if (b.status !== 200) gagal(`${user}: the OTP sign-in failed: ` + JSON.stringify(b.body).slice(0, 200));
  return kunci;
};
// an enrolled account: password, then the OTP from its stored secret
const masuk = async (page, user, sandi, rahasia) => {
  const a = await kirim(page, '/api/method/login', {usr: user, pwd: sandi});
  if (a.status !== 200 || !a.body.tmp_id || a.body?.verification?.qrcode) gagal(`${user}: step 1 answered ${a.status}`);
  await jendelaBaru();
  const b = await kirim(page, '/api/method/login', {otp: totp(rahasia), tmp_id: a.body.tmp_id});
  console.log(`${user} sign-in (password + OTP):`, b.status);
  if (b.status !== 200) gagal(`${user}: the OTP sign-in failed: ` + JSON.stringify(b.body).slice(0, 200));
};
// an owner or operator: the cloud lets it in by password alone (Setelan Akses `otp` off, AKSES_OTP_MATI)
const masukSandi = async (page, user, sandi) => {
  const a = await kirim(page, '/api/method/login', {usr: user, pwd: sandi});
  console.log(`${user} sign-in (password only):`, a.status, 'tmp_id', Boolean(a.body.tmp_id));
  if (a.status !== 200 || a.body.tmp_id || a.body.verification) gagal(`${user}: a password alone must sign in: ` + JSON.stringify(a.body).slice(0, 200));
};
// Desk with a temporary password: the gate's dialog is the only way on; filled and sent by hand
const gantiSandi = async (page, user, lama) => {
  await page.goto(page.base + '/desk');
  const d = page.locator('.modal.show').filter({hasText: 'Ganti Sandi'});
  await d.waitFor({state: 'visible', timeout: 60000});
  const baru = sandiAcak();
  await d.locator('input[data-fieldname="lama"]').fill(lama);
  await d.locator('input[data-fieldname="baru"]').fill(baru);
  await d.locator('input[data-fieldname="ulang"]').fill(baru);
  const [r] = await Promise.all([
    page.waitForResponse((x) => x.url().includes('bpt.replikasi.akun.ganti_sandi'), {timeout: 30000}),
    d.locator('.btn-primary').click(),
  ]);
  console.log(`${user} ganti_sandi from the dialog:`, r.status());
  if (r.status() !== 200) gagal(`${user}: ganti_sandi answered ` + r.status());
  await page.waitForLoadState('load');
  await page.waitForFunction(() => window.frappe?.boot?.user && !window.frappe.boot.bpt_sandi_sementara, null, {timeout: 60000});
  page.galat.length = 0;  // the gate answered Desk's startup calls 403 by design while the temporary password stood
  return baru;
};
const tanpaDialog = async (page, layar, boleh = []) => {
  const dialog = (await page.locator('.modal.show .modal-title, .modal.show .msgprint').allTextContents())
    .map((t) => t.trim()).filter((t) => t && !boleh.includes(t));
  if (dialog.length) gagal(`a dialog shows on ${layar}: ` + dialog.join(' | '));
  if (page.galat.length) gagal(`JS errors on ${layar}: ` + page.galat.join(' | ').slice(0, 300));
};
const modal = (page, judul) => page.locator('.modal.show').filter({has: page.locator('.modal-title', {hasText: judul})});
// the Lokasi page as the developer: its PT list, then this check's PT view; resolves to the bengkel's site section
// (or null when the list has no row for the PT)
const ptDetail = (page) => page.locator(`.bpt-bengkel .pt-detail[data-pt=${JSON.stringify(keadaan.company)}]`);
const bukaBengkel = async (page) => {
  await page.goto(page.base + '/desk/bengkel');
  await page.locator('.bpt-bengkel .pt-baris, .bpt-bengkel .pesan:not(:has-text("Memuat"))').first().waitFor({state: 'visible', timeout: 60000});
  await page.waitForTimeout(1000);
  const galat = (await page.locator('.bpt-bengkel .galat').textContent()).trim();
  if (galat) gagal('the Bengkel page shows an error: ' + galat);
  await tanpaDialog(page, '/desk/bengkel');
  const baris = page.locator(`.bpt-bengkel .pt-baris[data-pt=${JSON.stringify(keadaan.company)}]`);
  if (!(await baris.count())) return null;
  await baris.first().click();
  await ptDetail(page).locator('.situs-bagian').first().waitFor({state: 'visible', timeout: 30000});  // "Memuat" first
  await tanpaDialog(page, '/desk/bengkel?pt=');
  return ptDetail(page).locator(`.situs-bagian[data-plant-floor=${JSON.stringify(keadaan.pf)}]`).first();
};
// a site section's button by its label (the contract names them by text)
const tombol = (bagian, label) => bagian.locator('button', {hasText: label}).first();
JS
# step A: the developer registers the bengkel and its owner (typed temporary password); the owner signs in and makes
# an operator; the developer adds a PC BPT, which activates, reports and is revoked
(cd "$REPO/tools" && { printf '%s\n' "$SIGN10"; cat; } <<'JS' | E2E_RAHASIA_FILE="$RAHASIA10" node --input-type=module -)
try {
  const {E2E_DEV10: DEV, E2E_PEMILIK10: PEMILIK, E2E_OP10: OP} = process.env;
  const s = baca();
  const dev = await halaman(process.env.E2E_CLOUD);
  const kunciDev = await daftarMasuk(dev, DEV, s.dev.pw);
  s.dev = {pw: await gantiSandi(dev, DEV, s.dev.pw), otp: kunciDev};
  tulis(s);  // the next step signs the developer in with these

  if (await bukaBengkel(dev)) gagal(keadaan.company + ' is a bengkel before the run');
  // PT Baru, first site BPT, then Bengkel Baru: the PT from the registered list, the abbreviation typed (the code follows it)
  await dev.locator('.page-actions .primary-action, .bpt-bengkel button', {hasText: 'PT Baru'}).first().click();
  const jenis = modal(dev, /^\s*PT Baru\s*$/);
  await jenis.waitFor({state: 'visible', timeout: 30000});
  if (await jenis.locator('select').count()) {
    await jenis.locator('select').first().selectOption('BPT');
    await jenis.locator('.modal-footer .btn-primary').click();
  } else await jenis.locator('button', {hasText: /^\s*BPT\s*$/}).first().click();
  const d = modal(dev, 'BPT Baru');
  await d.waitFor({state: 'visible', timeout: 30000});
  const pilih = d.locator('input[data-fieldname="pilih"]');
  await pilih.click();
  await pilih.fill(keadaan.company);
  await d.locator('.awesomplete li', {hasText: keadaan.company}).first().click();
  await dev.waitForTimeout(500);
  const nilai = await dev.evaluate(() => cur_dialog.get_values(true));
  console.log('picked:', JSON.stringify({nama_pt: nilai.nama_pt, mor: nilai.mor, koordinat: nilai.koordinat}));
  if (nilai.nama_pt !== keadaan.company || String(nilai.mor) !== String(keadaan.mor) || !/^-?\d+(\.\d+)?, -?\d+(\.\d+)?$/.test(nilai.koordinat || ''))
    gagal('the pick did not fill the form from the registered list');
  await d.locator('input[data-fieldname="singkatan"]').fill(keadaan.abbr);
  if ((await d.locator('input[data-fieldname="kode"]').inputValue()) !== keadaan.abbr) gagal('Kode BPT did not follow Singkatan');
  let [r] = await Promise.all([
    dev.waitForResponse((x) => x.url().includes('bpt.bengkel.buat_bengkel'), {timeout: 120000}),
    d.locator('.modal-footer .btn-primary').click(),
  ]);
  console.log('buat_bengkel:', r.status());
  if (r.status() !== 200) gagal('buat_bengkel answered ' + r.status());

  // the wizard's Pemilik step: a typed temporary password, shown back once
  const p = modal(dev, 'Pemilik:');
  await p.waitFor({state: 'visible', timeout: 30000});
  const pwPemilik = sandiAcak();
  // the password choice first: its depends_on refresh re-renders the form, which once lost an e-mail typed before it
  await p.locator('select[data-fieldname="cara_sandi"]').selectOption('Ketik sendiri');
  const sandiInput = p.locator('input[data-fieldname="pwd_sementara"]');
  await sandiInput.waitFor({state: 'visible', timeout: 10000});
  await dev.waitForTimeout(500);
  for (const [f, v] of [['nama', 'E2E Pemilik Bengkel'], ['email', PEMILIK], ['pwd_sementara', pwPemilik]]) {
    const el = p.locator(`input[data-fieldname="${f}"]`);
    await el.fill(v);
    await el.press('Tab');
  }
  await dev.waitForTimeout(800);  // the controls' debounced change
  const isian = await dev.evaluate(() => cur_dialog.get_values(true));
  if (isian.email !== PEMILIK || isian.nama !== 'E2E Pemilik Bengkel' || !isian.pwd_sementara)
    gagal('the Pemilik form did not keep its values: ' + JSON.stringify({email: isian.email, nama: isian.nama}));
  [r] = await Promise.all([
    dev.waitForResponse((x) => x.url().includes('bpt.bengkel.buat_pemilik'), {timeout: 60000}),
    p.locator('.modal-footer .btn-primary').click(),
  ]);
  console.log('buat_pemilik:', r.status());
  if (r.status() !== 200) gagal('buat_pemilik answered ' + r.status());
  let rahasia = modal(dev, 'Sandi Sementara Pemilik');
  await rahasia.waitFor({state: 'visible', timeout: 30000});
  if (!(await rahasia.textContent()).includes('SIMPAN SEKARANG')) gagal('the secret dialog has no SIMPAN SEKARANG header');
  if ((await rahasia.locator('.bpt-rahasia input').inputValue()) !== pwPemilik) gagal('the dialog does not show the typed password');
  await dev.keyboard.press('Escape');  // only its own button closes it
  await dev.waitForTimeout(300);
  if (!(await rahasia.isVisible())) gagal('Esc closed the secret dialog');
  await rahasia.locator('.modal-footer .btn-primary').click();

  // the wizard's PC step: skipped here, the PC is added from the row below
  const lewati = modal(dev, 'PC:');
  await lewati.waitFor({state: 'visible', timeout: 30000});
  await lewati.locator('.modal-footer .btn-secondary').click();
  await dev.waitForTimeout(500);

  const baris = await bukaBengkel(dev);
  if (!baris) gagal('the PT list does not list the new bengkel');
  if (!(await baris.count())) gagal('the PT view has no section for ' + keadaan.pf);
  // the owner is the PT's, in the PT view's header
  const teks = (await ptDetail(dev).locator('.pemilik').textContent()).replace(/\s+/g, ' ');
  console.log('owner:', JSON.stringify(teks.slice(0, 200)));
  if (!teks.includes(PEMILIK) || !teks.includes('belum login')) gagal('the PT view lacks the owner');

  // the owner: the typed password alone (no OTP for its role), its own change; the Bengkel page is not its; an
  // operator on its screen
  const owner = await halaman(process.env.E2E_CLOUD);
  await masukSandi(owner, PEMILIK, pwPemilik);
  await gantiSandi(owner, PEMILIK, pwPemilik);
  await owner.goto(owner.base + '/desk/bengkel');
  await owner.waitForTimeout(3000);
  const tidakAda = await owner.locator('.page-content:visible, .layout-main:visible').first().textContent().catch(() => '');
  if (await owner.locator('.bpt-bengkel').count()) gagal('the owner opened the Bengkel page');
  console.log('owner on /desk/bengkel:', JSON.stringify(tidakAda.replace(/\s+/g, ' ').trim().slice(0, 60)));
  await tanpaDialog(owner, '/desk/bengkel (owner)');
  r = await kirim(owner, '/api/method/bpt.bengkel.daftar', {}, 'GET');
  console.log('owner bengkel.daftar:', r.status);
  if (r.status !== 403) gagal('bengkel.daftar must refuse the owner (403), got ' + r.status);
  await owner.goto(owner.base + '/desk/pengguna-bengkel');
  await owner.locator('.bpt-pengguna .tabel').locator('table, .pesan:not(:has-text("Memuat"))').first().waitFor({state: 'visible', timeout: 60000});
  r = await kirim(owner, '/api/method/bpt.replikasi.akun_pemilik.simpan_user', {email: OP, nama: 'E2E Operator Bengkel', plant_floor: keadaan.pf});
  console.log('owner simpan_user (operator):', r.status);
  if (r.status !== 200 || !r.body.message?.baru) gagal('simpan_user: ' + JSON.stringify(r.body).slice(0, 300));
  await owner.reload();
  const tabel = owner.locator('.bpt-pengguna .tabel');
  await tabel.locator('table').waitFor({state: 'visible', timeout: 60000});
  if (!(await tabel.textContent()).includes(OP)) gagal('pengguna-bengkel does not list the operator');
  await tanpaDialog(owner, 'pengguna-bengkel');
  await tanpaDialog(dev, '/desk/bengkel');

  // Tambah PC on the bengkel's section: jenis BPT (the default), "Buat kode"; the code shows once, as text and QR
  await tombol(await bukaBengkel(dev), 'Tambah PC').click();
  const f = modal(dev, 'PC:');
  await f.waitFor({state: 'visible', timeout: 30000});
  if ((await f.locator('select[data-fieldname="jenis"]').inputValue()) !== 'BPT') gagal('Jenis PC is not BPT by default');
  [r] = await Promise.all([
    dev.waitForResponse((x) => x.url().includes('bpt.perangkat.tambah'), {timeout: 60000}),
    f.locator('.modal-footer .btn-primary').click(),
  ]);
  console.log('perangkat.tambah:', r.status());
  if (r.status() !== 200) gagal('perangkat.tambah answered ' + r.status());
  const rahasiaPc = modal(dev, 'Kode aktivasi PC');
  await rahasiaPc.waitFor({state: 'visible', timeout: 30000});
  const kode = await rahasiaPc.locator('.bpt-rahasia input').inputValue();
  if (!/^[0-9A-Z]{4}-[0-9A-Z]{4}-[0-9A-Z]{4}$/.test(kode)) gagal('the PC dialog shows no XXXX-XXXX-XXXX code');
  if (!(await rahasiaPc.locator('.bpt-rahasia img.qr').isVisible())) gagal('the PC dialog shows no QR');
  fs.writeFileSync(process.env.E2E_KODE10, kode + '\n', {mode: 0o600, flag: 'wx'});
  fs.chmodSync(process.env.E2E_KODE10, 0o600);
  await rahasiaPc.locator('.modal-footer .btn-primary').click();  // Tutup
  await dev.waitForTimeout(800);
  if (await dev.locator('.bpt-rahasia').count()) gagal('the code stayed in the DOM after Tutup');
  const sisa = await dev.evaluate(([a, b]) => {
    const s = JSON.stringify([frappe.last_response, frappe.last_request]) + document.documentElement.outerHTML;
    return s.includes(a) || s.includes(b);
  }, [kode, kode.replace(/-/g, '')]);
  if (sisa) gagal('the code is left in the DOM, frappe.last_response or frappe.last_request');

  // the PC activates with it (pc_tiruan.py, straight to the bench) and reports
  console.log('pc_tiruan siap:', pcTiruan('siap'));
  const aktif = pcTiruan('aktivasi', '--jenis', 'BPT', '--kode-file', process.env.E2E_KODE10, '--dir', process.env.E2E_PC10);
  console.log('pc_tiruan aktivasi:', aktif);
  const nama = (aktif.match(/^aktif (PL-[0-9]+) BPT$/) || gagal('aktivasi answered ' + aktif))[1];
  const pcTeks = async () => {
    const b = await bukaBengkel(dev);
    const p = b.locator('.pc').filter({hasText: nama});
    if (!(await p.count())) gagal(`the section lists no ${nama}`);
    return (await p.first().textContent()).replace(/\s+/g, ' ').trim();
  };
  let t = await pcTeks();
  console.log('PC after aktivasi:', JSON.stringify(t));
  if (!t.includes('Aktif') || !t.includes('Lapor terakhir belum pernah')) gagal('the PC is not Aktif with "Lapor terakhir belum pernah"');
  console.log('pc_tiruan lapor:', pcTiruan('lapor', '--dir', process.env.E2E_PC10));
  t = await pcTeks();
  console.log('PC after lapor:', JSON.stringify(t));
  if (!t.includes('Antrian 0') || t.includes('Lapor terakhir belum pernah')) gagal('the PC shows no heartbeat');

  // Cabut from the section: confirmed, the PC reads Dicabut, its next heartbeat is refused
  await (await bukaBengkel(dev)).locator(`button[data-a="cabut"][data-pc="${nama}"]`).click();
  const ya = dev.locator('.modal.show').filter({hasText: 'Cabut PC'}).locator('.modal-footer .btn-primary');
  await ya.waitFor({state: 'visible', timeout: 30000});
  [r] = await Promise.all([
    dev.waitForResponse((x) => x.url().includes('bpt.perangkat.cabut'), {timeout: 60000}),
    ya.click(),
  ]);
  console.log('perangkat.cabut:', r.status());
  if (r.status() !== 200) gagal('perangkat.cabut answered ' + r.status());
  await dev.waitForTimeout(1500);
  t = await pcTeks();
  console.log('PC after Cabut:', JSON.stringify(t));
  if (!t.includes('Dicabut') || (await dev.locator(`button[data-a="cabut"][data-pc="${nama}"]`).count()))
    gagal('the PC is not Dicabut');
  await dev.screenshot({path: process.env.E2E_DIR + '/e2e_bengkel_pc.png'});
  console.log('still:', process.env.E2E_DIR + '/e2e_bengkel_pc.png');
  let k = null;
  try {
    pcTiruan('lapor', '--dir', process.env.E2E_PC10);
  } catch (e) {
    k = e;
  }
  console.log('pc_tiruan lapor after Cabut: exit', k?.status ?? 0, String(k?.stdout ?? '').trim());
  if (k?.status !== 1) gagal('a revoked PC still reports (exit ' + (k?.status ?? 0) + ')');
  await tanpaDialog(dev, '/desk/bengkel after Cabut');
} catch (e) {
  await gambarGagal(e);
} finally {
  await browser.close();
}
JS
for f in "$KODE10" "$PC10/token" "$PC10/kunci.pem"; do
	[ "$(stat -f %Lp "$f" 2>/dev/null || stat -c %a "$f")" = 600 ] || { echo "GAGAL: $f is not 0600"; exit 1; }
done
py "$CLOUD" <<'PY'
b = keadaan()["bengkel10"]
pf = frappe.db.get_value("Plant Floor", b["pf"], ["name", "company", "bpt_kode", "bpt_data_contoh", "bpt_mor"], as_dict=True)
cek(pf and pf.company == b["company"] and pf.bpt_kode == b["abbr"] and not pf.bpt_data_contoh and pf.bpt_mor == f"MOR {b['mor']}", f"the Plant Floor is wrong: {pf}")
cek(frappe.db.get_value("Company", b["company"], "abbr") == b["abbr"], "the Company's abbreviation")
cek(frappe.db.count("Workstation", {"plant_floor": pf.name}) == 19, "the bengkel has not the default layout's 19 Workstations (setup.STATIONS)")
cek(frappe.db.get_value("Alokasi Tabung", b["pf"], "plant_floor") == pf.name, "the registered PT's Alokasi row is not linked")
cek(not frappe.db.count("Retest Tabung", {"plant_floor": pf.name}), "the bengkel got sample retests")
print("cloud:", pf.name, pf.bpt_kode, "19 Workstations")
PY
putaran
py "$ONPREM" <<'PY'
b = keadaan()["bengkel10"]
cek(frappe.db.exists("Plant Floor", b["pf"]), "the copy has no Plant Floor of the new bengkel")
n = frappe.db.count("Workstation", {"plant_floor": b["pf"]})
cek(n == 19, f"the copy holds {n} of its 19 Workstations (setup.STATIONS)")
cek(not frappe.db.get_value("Plant Floor", b["pf"], "bpt_nonaktif"), "the copy marks the bengkel Nonaktif already")
print("on-prem:", b["pf"], n, "Workstations")
PY

# a second PC on the bengkel, live (the first one is revoked): it reports now, so the Nonaktifkan below has something
# to cut. Its code comes from _uji_tambah (listed for _uji_bersihkan)
E2E_KODE=$KODE10B py "$CLOUD" <<'PY'
from bpt import perangkat
nama = perangkat._uji_tambah(keadaan()["bengkel10"]["abbr"], "BPT", os.environ["E2E_KODE"])
simpan("pc10b", nama)
print("second PC:", nama)
PY
AKTIF10B=$(pc aktivasi --jenis BPT --kode-file "$KODE10B" --dir "$PC10B") || { echo "GAGAL: second PC aktivasi: $AKTIF10B"; exit 1; }
echo "$AKTIF10B"
LAPOR10B=$(pc lapor --dir "$PC10B") || { echo "GAGAL: the live second PC's lapor: $LAPOR10B"; exit 1; }
echo "second PC lapor: $LAPOR10B"
py "$CLOUD" <<'PY'
u = frappe.db.get_value("Perangkat Lokasi", keadaan()["pc10b"], "user")
cek(u and frappe.db.get_value("User", u, "enabled") == 1, f"the second PC's account {u} is not enabled before Nonaktifkan")
print("second PC account enabled:", u)
PY

# step B: the developer signs in again (password + OTP) and deactivates the bengkel from its row
(cd "$REPO/tools" && { printf '%s\n' "$SIGN10"; cat; } <<'JS' | E2E_RAHASIA_FILE="$RAHASIA10" node --input-type=module -)
try {
  const s = baca();
  const dev = await halaman(process.env.E2E_CLOUD);
  await masuk(dev, process.env.E2E_DEV10, s.dev.pw, s.dev.otp);
  let baris = await bukaBengkel(dev);
  if (!baris) gagal('the PT list does not list the bengkel');
  await tombol(baris, 'Nonaktifkan').click();
  const ya = dev.locator('.modal.show').filter({hasText: 'Nonaktifkan'}).locator('.modal-footer .btn-primary');
  await ya.waitFor({state: 'visible', timeout: 30000});
  const [r] = await Promise.all([
    dev.waitForResponse((x) => x.url().includes('bpt.bengkel.aktifkan'), {timeout: 60000}),
    ya.click(),
  ]);
  console.log('aktifkan(0):', r.status());
  if (r.status() !== 200) gagal('aktifkan answered ' + r.status());
  await dev.waitForTimeout(1500);
  baris = ptDetail(dev).locator(`.situs-bagian[data-plant-floor=${JSON.stringify(keadaan.pf)}]`).first();
  const lencana = (await baris.locator('.chip.mati').textContent().catch(() => '')).trim();
  const aktifkan = await baris.locator('button', {hasText: 'Aktifkan lagi'}).count();
  console.log('section badge:', JSON.stringify(lencana), 'Aktifkan lagi button:', aktifkan);
  if (lencana !== 'Nonaktif' || !aktifkan) gagal('the section is not marked Nonaktif');
  await tanpaDialog(dev, '/desk/bengkel after Nonaktifkan');
} catch (e) {
  await gambarGagal(e);
} finally {
  await browser.close();
}
JS
# the live second PC, which reported before: its next heartbeat is refused now
if pc lapor --dir "$PC10B"; then
	echo "GAGAL: a deactivated bengkel's PC still reports"; exit 1
fi
echo "the deactivated bengkel's live PC was refused (above)"
py "$CLOUD" <<'PY'
b = keadaan()["bengkel10"]
cek(frappe.db.get_value("Plant Floor", b["pf"], "bpt_nonaktif") == 1, "Plant Floor.bpt_nonaktif is not set")
cek(frappe.db.get_value("Alokasi Tabung", {"plant_floor": b["pf"]}, "nonaktif") == 1, "the Alokasi row is not nonaktif")
pc_hidup = frappe.db.get_value("Perangkat Lokasi", keadaan()["pc10b"], "user")
cek(frappe.db.get_value("User", pc_hidup, "bpt_nonaktif_bengkel") == 1, f"Nonaktifkan did not mark the live PC's account {pc_hidup}")
akun = [os.environ["E2E_PEMILIK10"], os.environ["E2E_OP10"]] + frappe.get_all("User", filters={"bpt_mesin_bpt": b["pf"]}, pluck="name")
aktif = {u: frappe.db.get_value("User", u, "enabled") for u in akun}
cek(len(akun) == 4, f"want the owner, the operator and two PC accounts: {akun}")
cek(not any(aktif.values()), f"accounts still enabled: {aktif}")
sesi = frappe.db.sql("select user, status, lastupdate from `tabSessions` where user in %s", [tuple(akun)], as_dict=True)
cek(not sesi, f"a session of the bengkel survived: {sesi}")
print("cloud: Nonaktif;", aktif)
PY
putaran
py "$ONPREM" <<'PY'
from frappe.twofactor import get_otpsecret_for_, set_default
from bpt.replikasi import akun
b = keadaan()["bengkel10"]
cek(frappe.db.get_value("Plant Floor", b["pf"], "bpt_nonaktif") == 1, "the copy's Plant Floor is not bpt_nonaktif")
cek(frappe.db.count("Workstation", {"plant_floor": b["pf"]}) == 19, "the copy lost Workstations on Nonaktifkan")
EMAIL = os.environ["E2E_ADMIN10"]
pw = akun.buat_admin(EMAIL)
set_default(f"{EMAIL}_otplogin", 1)  # enrolled: /login shows no QR
rahasia = get_otpsecret_for_(EMAIL)
frappe.db.commit()
with open(os.path.join(E, "bengkel_e2e.json")) as f:
	s = json.load(f)
s["admin"] = {"pw": pw, "otp": rahasia}
with os.fdopen(os.open(os.path.join(E, "bengkel_e2e.json"), os.O_WRONLY | os.O_TRUNC, 0o600), "w") as f:
	os.fchmod(f.fileno(), 0o600)
	json.dump(s, f)
print("on-prem:", b["pf"], "bpt_nonaktif 1; admin", EMAIL)
PY

# step C: BPT Live on the copy, as an Admin Pertamina, on that BPT: the "Nonaktif" badge
(cd "$REPO/tools" && { printf '%s\n' "$SIGN10"; cat; } <<'JS' | E2E_RAHASIA_FILE="$RAHASIA10" node --input-type=module -)
try {
  const s = baca();
  const page = await halaman(process.env.E2E_ONPREM);
  await masuk(page, process.env.E2E_ADMIN10, s.admin.pw, s.admin.otp);
  await gantiSandi(page, process.env.E2E_ADMIN10, s.admin.pw);
  // by URL: a set_route right after the password dialog's reload loses to Desk's own first route (the home)
  await page.goto(page.base + '/desk/bpt-live?plant_floor=' + encodeURIComponent(keadaan.pf));
  const lencana = page.locator('.nonaktif', {hasText: 'Nonaktif'});
  await lencana.waitFor({state: 'visible', timeout: 90000});
  console.log('BPT Live (copy) on', keadaan.pf + ':', JSON.stringify(await lencana.textContent()));
  await page.waitForTimeout(2000);
  await tanpaDialog(page, 'BPT Live (copy)');
  await page.screenshot({path: process.env.E2E_DIR + '/e2e_bengkel_nonaktif.png'});
  console.log('still:', process.env.E2E_DIR + '/e2e_bengkel_nonaktif.png');
} catch (e) {
  await gambarGagal(e);
} finally {
  await browser.close();
}
JS
trap gerbang_turun EXIT
hapus_bengkel
fi
# --------------------------------------------------------------------------------------------------------------
if ikut 11; then
langkah "11. SPBE: a fake PC SPBE posts to the cloud -> putaran -> the copy holds the visits"
SPBE11=UJI-E2E11                 # spbe.siapkan_uji takes only a test code (UJI-...), which _uji_bersihkan removes
KUNCI11="$E/spbe11.key"          # key:secret (0600) and <key>.sertifikat from siapkan_uji; spbe_tiruan.py's state beside
SEED11=$(date +%s)
export E2E_SPBE11=$SPBE11 E2E_KUNCI11=$KUNCI11
# the copy first (flag bpt_replikasi, deleted not archived), then the cloud: the PC row, its account, the SPBE and its
# data (siapkan_uji lists them for _uji_bersihkan) and the device config put back; the cloud's later `hapus` lines
# then name rows the copy no longer holds, which a page skips
hapus_spbe() {
	rm -f "$KUNCI11" "$KUNCI11.sertifikat" "$KUNCI11.keadaan.json"
	py "$ONPREM" <<'PY'
from bpt import peran
s = os.environ["E2E_SPBE11"]
lama = frappe.flags.bpt_replikasi
frappe.flags.bpt_replikasi = True  # the copy's fence (kunci.tolak_tulis)
try:
	for dt in peran.SPBE_DATA:
		for n in frappe.get_all(dt, filters={"spbe": s}, pluck="name"):
			frappe.delete_doc(dt, n, ignore_permissions=True, force=True)
	if frappe.db.exists("SPBE", s):
		frappe.delete_doc("SPBE", s, ignore_permissions=True, force=True)
finally:
	frappe.flags.bpt_replikasi = lama
frappe.db.commit()
cek(not frappe.db.exists("SPBE", s) and not frappe.db.count("Kunjungan SPBE", {"spbe": s}), f"{s} left on the copy")
print("SPBE removed on", frappe.local.site + ":", s)
PY
	py "$CLOUD" <<<"$UJI_BERSIHKAN"
}
trap 'gerbang_turun; hapus_spbe' EXIT
hapus_spbe  # a run that died before its cleanup
per_siap
py "$CLOUD" <<<"$UJI_SIAPKAN"  # the gate secret bpt_perangkat_gerbang from <folder>/per/gerbang_perangkat, old config kept
py "$CLOUD" <<'PY'
from bpt import spbe
print("PC SPBE:", spbe.siapkan_uji(kode=os.environ["E2E_SPBE11"], mor="MOR 3", keluar=os.environ["E2E_KUNCI11"]))
PY
tiruan11() { python3.14 "$REPO/tools/spbe_tiruan.py" --url "$WEB" --host "$CLOUD" --kunci "$KUNCI11" --gerbang-file "$PER/gerbang_perangkat" --seed "$SEED11" "$@"; }
# the bench caches site config up to 60 s: the first batch waits for the new gate secret
for coba in $(seq 1 10); do
	KIRIM11=$(tiruan11 --n 3 --perbarui --lama) && break
	echo "$KIRIM11 (retry $coba)"
	[ "$coba" -lt 10 ] || { echo "GAGAL: the first SPBE batch never passed"; exit 1; }
	sleep 10
done
echo "$KIRIM11"
# 3 x (company, vehicle, document, visit, crew) + 3 visits COMPLETED; an old sender's bongkar per visit: sudah 3
[ "$KIRIM11" = "baru 18, sudah 3, tolak 0" ] || { echo "GAGAL: the first batch did not answer baru 18, sudah 3"; exit 1; }
ULANG11=$(tiruan11 --ulang) || true
echo "$ULANG11"
[ "$ULANG11" = "baru 0, sudah 21, tolak 0" ] || { echo "GAGAL: the resend did not answer sudah 21"; exit 1; }
# an older visit state (IN_SITE, its first updated_at) with a higher seq: sudah, the visit stays COMPLETED
BASI11=$(tiruan11 --basi) || true
echo "$BASI11"
[ "$BASI11" = "baru 0, sudah 1, tolak 0" ] || { echo "GAGAL: the stale visit did not answer sudah 1"; exit 1; }
py "$CLOUD" <<'PY'
s = os.environ["E2E_SPBE11"]
k = frappe.get_all("Kunjungan SPBE", filters={"spbe": s}, fields=["name", "state"])
cek(len(k) == 3 and all(x.state == "COMPLETED" for x in k), f"the cloud's visits of {s}: {k}")
# a crew is stored again (contract 4.9, 2026-12-22); the retired bongkar (contract 11): answered sudah, nothing stored
cek(frappe.db.count("Awak SPBE", {"spbe": s}) == 3, f"the cloud's crews of {s}")
cek(not frappe.db.count("Langkah Kunjungan", {"parent": ("in", [x.name for x in k])}), "the cloud stored a bongkar")
print("cloud:", len(k), "visits COMPLETED, 3 crews, no bongkar stored")
PY
putaran
py "$ONPREM" <<'PY'
from frappe.utils import add_days, getdate, nowdate
from bpt import spbe
from bpt.replikasi import cocok, salinan
s = os.environ["E2E_SPBE11"]
cek(frappe.db.exists("SPBE", s), f"the copy has no SPBE {s}")
k = frappe.get_all("Kunjungan SPBE", filters={"spbe": s}, fields=["name", "state"])
cek(len(k) == 3 and all(x.state == "COMPLETED" for x in k), f"the copy's visits of {s}: {k}")
supir = set(frappe.get_all("Kunjungan SPBE", filters={"spbe": s}, pluck="driver_name"))
cek(supir == {"Ujang Ma'ruf"}, f"Kunjungan SPBE.driver_name on the copy: {supir}")
cek(frappe.db.count("Dokumen SPBE", {"spbe": s}) == 3, f"the copy's documents of {s}")
cek(not frappe.db.count("Langkah Kunjungan", {"parent": ("in", [x.name for x in k])}), "a langkah row on the copy")
nama = set(frappe.get_all("Perusahaan SPBE", filters={"spbe": s}, pluck="nama"))
cek(nama == {"PT Tiruan & Angkut 'Gas'"}, f"Perusahaan SPBE.nama on the copy: {nama}")
# seq is the PC's sync bookkeeping, never replicated (skema "tidak"): the copy's column keeps its default (a Long Int
# column has none, so NULL; never the cloud's value)
for dt in sorted(spbe.JENIS.values()):
	seq = set(frappe.get_all(dt, filters={"spbe": s}, pluck="seq"))
	cek(seq <= {0, None}, f"{dt}.seq on the copy is {seq}, want 0 or empty")
h = cocok.cocokkan(salinan.Klien(), getdate(add_days(nowdate(), -1)), getdate(nowdate()))
print("cocokkan:", {a: b for a, b in h.items() if a != "lebih"}, "lebih", h["lebih"][:5])
cek(h["hasil"] == "ok" and h["selesai"], f"cocokkan {h['hasil']} {h['alasan']}")
cek(h["diperbaiki"] == 0 and h["lebih"] == [] and not h["ditolak"], "the copy's SPBE data differs from the cloud's")
print("on-prem:", len(k), "visits COMPLETED with their driver, the & name as sent, seq not replicated, cocokkan 0")
PY
trap gerbang_turun EXIT
hapus_spbe
fi

# --------------------------------------------------------------------------------------------------------------
if ikut 12; then
langkah "12. an SPK with its PDF on the copy -> putaran -> the cloud has it and its file; the owner downloads it there"
PEMILIK12=pemilik.spk.e2e@contoh.invalid
hapus_spk() {
	E2E_HAPUS="$PEMILIK12" py "$CLOUD" <<<"$HAPUS_CLOUD"
}
trap 'gerbang_turun; hapus_spk' EXIT
hapus_spk  # a run that died before its cleanup leaves no owner behind
py "$ONPREM" <<'PY'
from frappe.utils import add_days, nowdate
from bpt import spk
pf = frappe.db.get_value("Plant Floor", {"bpt_kode": "SMD"})
al = frappe.db.get_value("Alokasi Tabung", {"plant_floor": pf})
cek(al, f"no Alokasi Tabung row for {pf} on the copy")
isi = spk.pdf_contoh("e2e-" + frappe.generate_hash())
f = frappe.get_doc({"doctype": "File", "file_name": "spk-e2e.pdf", "content": isi, "is_private": 1})
f.insert(ignore_permissions=True)
d = frappe.get_doc({
	"doctype": spk.DT, "alokasi": al, "nomor": "E2E/SPK/" + frappe.generate_hash(length=6), "tanggal": nowdate(),
	"berlaku_dari": nowdate(), "berlaku_sampai": add_days(nowdate(), 364), "berkas": f.file_url,
}).insert(ignore_permissions=True)
frappe.db.commit()
simpan("spk", [d.name, d.sidik, pf])
print("on-prem: SPK", d.name, "for", pf, "sidik", d.sidik[:12])
PY
putaran
py "$ONPREM" <<'PY'
from bpt import spk
nama = keadaan()["spk"][0]
s = frappe.db.get_singles_dict("Status Replikasi")
cek(s.alasan != "spk-gagal", "the SPK push failed (alasan spk-gagal, see bpt.replikasi.log)")
cek(s.spk_terkirim and frappe.utils.get_datetime(s.spk_terkirim) >= frappe.db.get_value(spk.DT, nama, "modified"), f"spk_terkirim {s.spk_terkirim} is before {nama}")
print("on-prem: spk_terkirim", s.spk_terkirim)
PY
E2E_PEMILIK=$PEMILIK12 py "$CLOUD" <<PY
$LOGIN
import hashlib
import requests
from frappe.twofactor import get_otpsecret_for_, set_default
from frappe.utils.password import update_password
from bpt import peran, spk
nama, sidik, pf = keadaan()["spk"]
r = frappe.db.get_value(spk.DT, nama, ["sidik", "plant_floor", "berkas", "diubah_salinan"], as_dict=True)
cek(r and r.sidik == sidik and r.plant_floor == pf and r.diubah_salinan, f"the cloud lacks {nama} or has it wrong: {r}")
f = frappe.get_all("File", filters={"attached_to_doctype": spk.DT, "attached_to_name": nama}, fields=["name", "file_url", "is_private"])
cek(len(f) == 1 and f[0].is_private and f[0].file_url == r.berkas, f"{nama}'s File on the cloud: {f}")
isi = frappe.get_doc("File", f[0].name).get_content()
isi = isi.encode() if isinstance(isi, str) else isi
cek(hashlib.sha256(isi).hexdigest() == sidik, "the cloud's file is not the copy's PDF")
print("cloud:", nama, "with its private file", r.berkas)
# the owner of that BPT signs in (password + OTP) and downloads it; Guest gets nothing
EMAIL, PW = os.environ["E2E_PEMILIK"], frappe.generate_hash(length=20) + "aA1!"
frappe.get_doc({"doctype": "User", "email": EMAIL, "first_name": "E2E SPK", "send_welcome_email": 0,
	"user_type": "System User", "roles": [{"role": peran.PEMILIK}]}).insert(ignore_permissions=True)
peran.atur(EMAIL, frappe.db.get_value("Plant Floor", pf, "company"))
update_password(EMAIL, PW)
set_default(f"{EMAIL}_otplogin", 1)  # enrolled, so step 1 returns no QR and step 2 is a real OTP
rahasia = get_otpsecret_for_(EMAIL)
frappe.db.commit()
kode, siapa, pesan = login(frappe.local.site, EMAIL, PW, rahasia)
cek(kode == 200 and siapa == EMAIL, f"the owner did not sign in on the cloud: {kode} {siapa} {pesan!r}")
u = login.sesi.get(os.environ["E2E_WEB"] + r.berkas, headers={"Host": frappe.local.site})
cek(u.status_code == 200 and hashlib.sha256(u.content).hexdigest() == sidik, f"the owner's download: {u.status_code}")
tamu = requests.Session()
tamu.trust_env = False
g = tamu.get(os.environ["E2E_WEB"] + r.berkas, headers={"Host": frappe.local.site})
cek(g.status_code in (403, 404) and hashlib.sha256(g.content).hexdigest() != sidik, f"Guest's download: {g.status_code}")
print("cloud: the owner downloaded it (200), Guest", g.status_code)
PY
trap gerbang_turun EXIT
hapus_spk
fi

# --------------------------------------------------------------------------------------------------------------
if ikut 13; then
langkah "13. a PC BPT posts a retest and its two photos -> putaran -> the copy holds the retest, the photos stay"
PC13="$E/pc13"        # the PC's state folder (pc_tiruan.py), all 0600
KODE13="$E/kode13"    # its activation code from _uji_tambah: 0600
ITEM13="$E/retest13.json"
FOTO13A="$E/foto13_awal.webp"
FOTO13B="$E/foto13_akhir.webp"
export E2E_KODE13=$KODE13 E2E_ITEM13=$ITEM13 E2E_FOTO13A=$FOTO13A E2E_FOTO13B=$FOTO13B
# the copy first (flag bpt_replikasi, deleted not archived), then the cloud: _uji_bersihkan deletes the test PC's
# retests (key <pc account>:...), their photos and its UJI- cylinders, the PC row and account, and puts the device
# config back; the cloud's later `hapus` lines then name rows the copy no longer holds, which a page skips
hapus_pc13() {
	py "$ONPREM" <<'PY'
r = keadaan().get("retest13") or {}
lama = frappe.flags.bpt_replikasi
frappe.flags.bpt_replikasi = True  # the copy's fence (kunci.tolak_tulis)
try:
	if r.get("nama") and frappe.db.exists("Retest Tabung", r["nama"]):
		frappe.delete_doc("Retest Tabung", r["nama"], ignore_permissions=True, force=True)
	t = r.get("tabung")
	if t and t.startswith("UJI-") and frappe.db.exists("Tabung LPG", t) and not frappe.db.exists("Retest Tabung", {"tabung": t}):
		frappe.delete_doc("Tabung LPG", t, ignore_permissions=True, force=True)
finally:
	frappe.flags.bpt_replikasi = lama
frappe.db.commit()
print("PC BPT retest removed on", frappe.local.site + ":", r.get("nama"))
PY
	py "$CLOUD" <<<"$UJI_BERSIHKAN"
	rm -f "$KODE13" "$ITEM13" "$FOTO13A" "$FOTO13B" "$PC13"/*
	rmdir "$PC13" 2>/dev/null || true
}
trap 'gerbang_turun; hapus_pc13' EXIT
hapus_pc13  # a run that died before its cleanup
per_siap
py "$CLOUD" <<<"$UJI_SIAPKAN"  # the gate secret bpt_perangkat_gerbang from <folder>/per/gerbang_perangkat, old config kept
py "$CLOUD" <<'PY'
from bpt import perangkat
print("PC BPT row:", perangkat._uji_tambah("SMD", "BPT", os.environ["E2E_KODE13"]))
PY
pc siap  # the bench caches site config up to 60 s: wait for the new gate secret and CA
pc aktivasi --jenis BPT --kode-file "$KODE13" --dir "$PC13"
# one cylinder through the first and the last camera, as agen-lokasi assembles it (kontrak-retest-v1 1.1): the trail on
# SMD's own layout with `asal`, the first camera's read, the PC's own session match, two WebP lossless photos announced
py "$CLOUD" <<'PY'
import hashlib, io, secrets, uuid
from datetime import datetime
from PIL import Image
from bpt import retest, tiruan
pf = frappe.db.get_value("Plant Floor", {"bpt_kode": "SMD"})
tata = retest.tata_pc(pf)
awal, akhir = tata[0]["stasiun"], tata[-1]["stasiun"]
foto = {}
for no, jalur in ((awal, os.environ["E2E_FOTO13A"]), (akhir, os.environ["E2E_FOTO13B"])):
	buf = io.BytesIO()
	Image.frombytes("RGB", (320, 60), os.urandom(320 * 60 * 3)).save(buf, "WEBP", lossless=True)
	fd = os.open(jalur, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
	with os.fdopen(fd, "wb") as f:
		f.write(buf.getvalue())
	foto[no] = hashlib.sha256(buf.getvalue()).hexdigest()
id_mesin = str(uuid.uuid7())
r = retest._retest_uji(
	pf, id_mesin, f"UJI-E2E13-{secrets.token_hex(3).upper()}", datetime.now(tiruan.ZONA).isoformat(timespec="seconds"),
	kamera_status="OK", kamera_no_seri="106-002-170315", kamera_produksi="PROD 10-2017", kamera_yakin=97.5,
	kamera_cocok=1, foto=[{"stasiun": no, "sha256": s} for no, s in foto.items()],
)
for j in r["jejak"]:
	j["asal"] = "kamera" if j["langkah"] in (awal, akhir) else "mesin"
fd = os.open(os.environ["E2E_ITEM13"], os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
with os.fdopen(fd, "w") as f:
	json.dump([r], f)
simpan("retest13", {"id_mesin": id_mesin, "kode": r["kode"], "awal": awal, "akhir": akhir, "foto": {str(k): v for k, v in foto.items()}})
print("retest13:", id_mesin, "stations", awal, akhir, "jejak", len(r["jejak"]))
PY
ID13=$(py "$CLOUD" <<<'print(keadaan()["retest13"]["id_mesin"])' | tail -1)
AWAL13=$(py "$CLOUD" <<<'print(keadaan()["retest13"]["awal"])' | tail -1)
AKHIR13=$(py "$CLOUD" <<<'print(keadaan()["retest13"]["akhir"])' | tail -1)
KIRIM13=$(pc retest --dir "$PC13" --json "$ITEM13") || { echo "$KIRIM13"; echo "GAGAL: retest.kirim refused the retest"; exit 1; }
echo "$KIRIM13"
case "$KIRIM13" in "baru $ID13 RTB-"*) ;; *) echo "GAGAL: retest.kirim did not answer baru"; exit 1 ;; esac
ULANG13=$(pc retest --dir "$PC13" --json "$ITEM13") || true
case "$ULANG13" in "sudah $ID13 RTB-"*) ;; *) echo "$ULANG13"; echo "GAGAL: the resend did not answer sudah"; exit 1 ;; esac
for st in "$AWAL13:$FOTO13A" "$AKHIR13:$FOTO13B"; do
	U13=$(pc unggah --dir "$PC13" --id-mesin "$ID13" --stasiun "${st%%:*}" --berkas "${st#*:}") || { echo "$U13"; echo "GAGAL: photo of station ${st%%:*} refused"; exit 1; }
	[ "$U13" = baru ] || { echo "GAGAL: photo of station ${st%%:*} answered $U13, want baru"; exit 1; }
	U13=$(pc unggah --dir "$PC13" --id-mesin "$ID13" --stasiun "${st%%:*}" --berkas "${st#*:}") || true
	[ "$U13" = sudah ] || { echo "GAGAL: the photo's resend answered $U13, want sudah"; exit 1; }
done
echo "photos: baru, then sudah, for stations $AWAL13 and $AKHIR13"
py "$CLOUD" <<'PY'
import hashlib
k = keadaan()["retest13"]
akun = frappe.get_all("Perangkat Lokasi", filters={"user": ("like", "pc-%@pc-bpt.invalid"), "status": "Aktif"}, pluck="user")
r = frappe.get_all("Retest Tabung", filters={"id_mesin": ("in", [f"{u}:{k['id_mesin']}" for u in akun] or [""])},
	fields=["name", "tabung", "plant_floor", "kamera_status", "kamera_no_seri", "kamera_cocok", "foto_kamera"])
cek(len(r) == 1, f"the cloud's retest of {k['id_mesin']}: {r}")
r = r[0]
cek(frappe.db.get_value("Plant Floor", r.plant_floor, "bpt_kode") == "SMD", f"{r.name} is not SMD's")
cek((r.kamera_status, r.kamera_no_seri, r.kamera_cocok) == ("OK", "106-002-170315", 1), f"{r.name}'s camera fields: {r}")
asal = {j.langkah: j.asal for j in frappe.get_doc("Retest Tabung", r.name).jejak_proses}
cek(asal.get(k["awal"]) == "kamera" and asal.get(k["akhir"]) == "kamera" and "mesin" in asal.values(), f"Jejak asal: {asal}")
f = frappe.get_all("File", filters={"attached_to_doctype": "Retest Tabung", "attached_to_name": r.name}, fields=["name", "file_url", "is_private", "attached_to_field"])
cek(len(f) == 2 and all(x.is_private for x in f), f"{r.name}'s photos on the cloud: {f}")
sha = {}
for x in f:
	isi = frappe.get_doc("File", x.name).get_content()
	sha[x.file_url] = hashlib.sha256(isi if isinstance(isi, bytes) else isi.encode()).hexdigest()
cek(sorted(sha.values()) == sorted(k["foto"].values()), "the stored photos are not the sent bytes")
pertama = next(x.file_url for x in f if x.file_url.startswith(f"/private/files/foto-{r.name}-st{k['awal']:02d}-"))
cek(r.foto_kamera == pertama, f"foto_kamera {r.foto_kamera} is not the first station's photo {pertama}")
simpan("retest13", {**k, "nama": r.name, "tabung": r.tabung})
print("cloud:", r.name, "SMD, camera fields as sent, kamera_cocok 1, two photos with their SHA-256, foto_kamera the first")
PY
putaran
py "$ONPREM" <<'PY'
from frappe.utils import add_days, getdate, nowdate
from bpt.replikasi import cocok, salinan
k = keadaan()["retest13"]
r = frappe.db.get_value("Retest Tabung", k["nama"], ["name", "tabung", "kamera_status", "kamera_no_seri", "kamera_cocok", "foto_kamera", "foto_sidik", "id_mesin"], as_dict=True)
cek(r, f"the copy has no {k['nama']}")
cek((r.kamera_status, r.kamera_no_seri, r.kamera_cocok) == ("OK", "106-002-170315", 1), f"the copy's camera fields: {r}")
# never replicated (skema `tidak`): the photo, the announced hashes, the PC's key
cek(not r.foto_kamera and not r.foto_sidik and not r.id_mesin, f"a field kept on the cloud reached the copy: {r}")
cek(frappe.db.exists("Tabung LPG", r.tabung), f"the copy has no cylinder {r.tabung}")
asal = {j.langkah: j.asal for j in frappe.get_doc("Retest Tabung", r.name).jejak_proses}
cek(asal.get(k["awal"]) == "kamera" and asal.get(k["akhir"]) == "kamera", f"the copy's Jejak asal: {asal}")
cek(not frappe.db.count("File", {"attached_to_doctype": "Retest Tabung", "attached_to_name": r.name}), "a photo reached the copy")
h = cocok.cocokkan(salinan.Klien(), getdate(add_days(nowdate(), -1)), getdate(nowdate()))
print("cocokkan:", {a: b for a, b in h.items() if a != "lebih"}, "lebih", h["lebih"][:5])
cek(h["hasil"] == "ok" and h["selesai"], f"cocokkan {h['hasil']} {h['alasan']}")
cek(h["diperbaiki"] == 0 and h["lebih"] == [] and not h["ditolak"], "the copy's retests differ from the cloud's")
print("on-prem:", r.name, "with its camera fields and trail sources; no photo, foto_sidik or id_mesin; cocokkan 0")
PY
trap gerbang_turun EXIT
hapus_pc13
fi
printf '\nE2E LULUS: checks %s-13 passed\n' "$MULAI"
