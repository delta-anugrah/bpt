import random
from datetime import datetime, time, timedelta
from pathlib import Path

import frappe
from frappe.custom.doctype.custom_field.custom_field import create_custom_fields
from frappe.custom.doctype.property_setter.property_setter import make_property_setter
from frappe.permissions import add_permission, update_permission_property
from frappe.utils import add_years, getdate, now_datetime, nowdate

from bpt import alokasi, blokir, pengguna, peran, rbs, stok
from bpt.brand import BRAND, LOGO, MARK
from bpt.replikasi import log, mode, salinan_atau_asing

ROLE = "BPT User"
OPERATOR = "operator@sumedang.test"
PERTAMINA_USER = "pertamina@contoh.test"
MOR_USER = "mor3@contoh.test"
# The sample BPTs (DATA CONTOH): eight base ones, one per Pertamina MOR, plus 25 small ones (4 per MOR, MOR 3 five); one
# company each (stok: one gudang per company). SMD is the original. `bagian`: the BPT's share of seed_demo's daily
# volume, so they don't all show the same totals.
_S = lambda pf, kode, kota, wilayah, mor, lintang, bujur, seed, bagian, pemilik=None, operator=None: {  # noqa: E731
	"pf": pf, "kode": kode, "company": pf, "kota": kota, "wilayah": wilayah, "mor": mor, "lintang": lintang,
	"bujur": bujur, "seed": seed, "bagian": bagian, "pemilik": pemilik, "operator": operator,
}
SITUS = [
	_S("PT Sumedang Indah", "SMD", "Kab. Sumedang", "Jawa Barat", 3, -6.86, 107.92, 26, 1, "pemilik@sumedang.test", OPERATOR),
	_S("PT Mebidangro Gas", "MBD", "Kab. Deli Serdang", "Sumatera Utara", 1, 3.55, 98.87, 31, 0.91,
		"pemilik@mebidangro.test", "operator@mebidangro.test"),
	_S("PT Patungraya Gas", "PTR", "Kab. Ogan Ilir", "Sumatera Selatan", 2, -3.22, 104.65, 32, 0.84),
	_S("PT Kedungsepur Gas", "KDS", "Kab. Semarang", "Jawa Tengah", 4, -7.14, 110.40, 34, 0.95),
	_S("PT Gerbangkertosusila Gas", "GKS", "Kab. Sidoarjo", "Jawa Timur", 5, -7.45, 112.70, 35, 0.97),
	_S("PT Mahakam Gas", "MHK", "Kab. Kutai Kartanegara", "Kalimantan Timur", 6, -0.42, 116.99, 36, 0.82),
	_S("PT Mamminasata Gas", "MMS", "Kab. Maros", "Sulawesi Selatan", 7, -5.00, 119.57, 37, 0.88),
	_S("PT Ambon Manise Gas", "AMB", "Kota Ambon", "Maluku", 8, -3.70, 128.18, 38, 0.80),
	# Three more per MOR (Abel 2026-11-09, the client: "tiap bpt beda", not every MOR 3 pin a copy of Sumedang), small
	# bengkel (`bagian` 0.20-0.30) so the add-on seed stays near an hour. MOR 3's three are registered BPTs, named
	# exactly as in terdaftar.json, so each replaces its map copy and its Alokasi row (names fold alike); the rest are
	# invented. Real names with invented figures, like the map copies (Jesse 2026-10-22, no mark).
	_S("PT Serambi Gas Aceh", "SRB", "Kab. Aceh Besar", "Aceh", 1, 5.45, 95.48, 40, 0.20),
	_S("PT Lancang Kuning Gas", "LKG", "Kab. Kampar", "Riau", 1, 0.33, 101.15, 41, 0.25),
	_S("PT Ranah Minang Gas", "RMG", "Kab. Padang Pariaman", "Sumatera Barat", 1, -0.62, 100.25, 42, 0.30),
	_S("PT Batanghari Gas", "BHG", "Kab. Muaro Jambi", "Jambi", 2, -1.60, 103.70, 43, 0.20),
	_S("PT Sang Bumi Gas", "SBG", "Kab. Lampung Selatan", "Lampung", 2, -5.55, 105.35, 44, 0.25),
	_S("PT Rafflesia Gas", "RFG", "Kab. Bengkulu Tengah", "Bengkulu", 2, -3.75, 102.40, 45, 0.30),
	_S("PT BUDI GAS UTAMA", "BGU", "Kab. Bandung", "Jawa Barat", 3, -7.009956, 107.721371, 46, 0.20),
	_S("PT ADHI PETROGAS SARANA", "APS", "Kab. Bogor", "Jawa Barat", 3, -6.509142, 106.855803, 47, 0.25),
	_S("PT ANDALAS KRISNA UTAMA", "AKU", "Kab. Bekasi", "Jawa Barat", 3, -6.280812, 107.126316, 48, 0.30),
	# a fifth for MOR 3 (Abel 2026-11-12: SenSen presents to this BPT), registered name and location from terdaftar.json
	_S("PT CIAYUMAJAKUNING GAS", "CMG", "Kab. Cirebon", "Jawa Barat", 3, -6.783245, 108.624455, 64, 0.30),
	_S("PT Merapi Gas", "MRP", "Kab. Sleman", "DI Yogyakarta", 4, -7.72, 110.36, 49, 0.20),
	_S("PT Pekalongan Raya Gas", "PKR", "Kab. Pekalongan", "Jawa Tengah", 4, -6.95, 109.65, 50, 0.25),
	_S("PT Banyumas Gas", "BYM", "Kab. Banyumas", "Jawa Tengah", 4, -7.45, 109.20, 51, 0.30),
	_S("PT Brantas Gas", "BRT", "Kab. Malang", "Jawa Timur", 5, -8.05, 112.65, 52, 0.20),
	_S("PT Dewata Gas", "DWT", "Kab. Badung", "Bali", 5, -8.60, 115.18, 53, 0.25),
	_S("PT Rinjani Gas", "RNJ", "Kab. Lombok Barat", "Nusa Tenggara Barat", 5, -8.65, 116.15, 54, 0.30),
	_S("PT Barito Gas", "BRO", "Kab. Banjar", "Kalimantan Selatan", 6, -3.35, 114.80, 55, 0.20),
	_S("PT Kapuas Gas", "KPS", "Kab. Kubu Raya", "Kalimantan Barat", 6, -0.10, 109.40, 56, 0.25),
	_S("PT Kahayan Gas", "KHY", "Kab. Pulang Pisau", "Kalimantan Tengah", 6, -2.75, 114.10, 57, 0.30),
	_S("PT Minahasa Gas", "MNH", "Kab. Minahasa Utara", "Sulawesi Utara", 7, 1.45, 124.95, 58, 0.20),
	_S("PT Palu Lore Gas", "PLG", "Kab. Sigi", "Sulawesi Tengah", 7, -1.00, 119.90, 59, 0.25),
	_S("PT Kendari Bahari Gas", "KDB", "Kab. Konawe Selatan", "Sulawesi Tenggara", 7, -4.10, 122.45, 60, 0.30),
	_S("PT Cenderawasih Gas", "CDW", "Kab. Jayapura", "Papua", 8, -2.58, 140.50, 61, 0.20),
	_S("PT Halmahera Gas", "HLM", "Kota Ternate", "Maluku Utara", 8, 0.80, 127.38, 62, 0.25),
	_S("PT Sorong Raya Gas", "SRG", "Kab. Sorong", "Papua Barat Daya", 8, -0.88, 131.30, 63, 0.30),
]
# The 18 stations of Panduan BPT 2025 §7, in its order (~/Desktop/MotionClone/_library/pertamina/STANDARD.md; the twin's
# layout is MotionClone/bpt-overhaul/research/standard_relayout.md). (number, name as the standard writes it, workstation
# type, fixed operators). Manual = operators run it. No annealing: the standard allows a BPT without it (§2.1).
# Operators per station = the rebuilt twin's ST[k].ops (Ops column of standard_relayout.md), 17 in total; the troli
# operator counts at station 13, so the plant floor's `bpt_operator_keliling` is 0.
STATIONS = [
	(1, "Membongkar dan Memuat Tabung", "Manual", 2),
	(2, "Seleksi Tabung", "Manual", 1),
	(3, "Evakuasi Gas", "Otomatis", 0),
	(4, "Leakage Test", "Otomatis", 0),
	(5, "Pelepasan Valve", "Otomatis", 0),
	(6, "Test Valve Awal", "Manual", 1),
	(7, "Perbaikan Handguard dan Footring", "Otomatis", 0),
	(8, "Functional Test / Uji Tekan Tabung", "Manual", 1),
	(9, "Sandblasting Tabung", "Manual", 1),
	(10, "Pemeriksaan Ketebalan Plat Body Tabung", "Manual", 1),
	(11, "Pemeriksaan Bagian Dalam Tabung", "Manual", 1),
	(12, "Penimbangan Tabung", "Otomatis", 0),
	(13, "Penambahan Plat Balancer", "Manual", 3),
	(14, "Stamping / Pemarkaan", "Manual", 1),
	(15, "Pengecatan dan Penyablonan Tabung", "Manual", 3),
	(16, "Pasangan Valve", "Otomatis", 1),
	(17, "Leakage Test Akhir", "Otomatis", 0),
	(18, "Penimbangan Akhir · Uji Kualitas Cat", "Otomatis", 1),
]
SUMBER = {
	1: "Truk SPBE · troli",
	2: "Pemindai seri · timbangan digital",
	3: "Mesin evakuasi gas · sensor tekanan",
	4: "Bak test · sensor tekanan",
	5: "Mesin buka/pasang valve",
	6: "Valve tester",
	7: "Mesin press · kamera",
	8: "Kit audit S1 · CAM 1",
	9: "Mesin sandblasting",
	10: "Metal thickness gauge (ultrasonik)",
	11: "Kamera inspeksi",
	12: "PERTA PAS · CAM 2 · 0,002 kg",
	13: "Stasiun las · timbang ulang",
	14: "Alat stamping · foto",
	15: "Booth cat · konveyor gantung",
	16: "Mesin pasang valve · torsi meter",
	17: "Bak test · sensor tekanan",
	18: "Timbangan inline · coating thickness tester",
}
# minutes from the weighing (station 12, PERTA PAS) to each station; the troli and the paint chain add the waits
MENIT = {1: -23.8, 2: -22.2, 3: -17.6, 4: -15.4, 5: -14, 6: -12.1, 7: -11.2, 8: -8.1, 9: -3.8, 10: -2.2, 11: -1.3, 12: 0,
	13: 9.3, 14: 11.9, 15: 46.8, 16: 66.4, 17: 69.2, 18: 75.4}
KELAS = (("R1", 0.25), ("R2", 0.10), ("R3", 0.65))  # DATA CONTOH mix; no R4 without an annealing zone
PABRIKAN = ["DLC", "BRP", "RSPK", "WIK", "MKT"]


def ensure_setup():
	"""Custom fields, workstation types and read access for BPT users. Safe to run again (install and migrate)."""
	from bpt import mesin, perangkat
	from bpt.replikasi import akun, cocok, pastikan_mode

	pastikan_mode()  # an unknown bpt_mode stops migrate before anything is written
	akun.pastikan()  # the role Admin Pertamina; on a copy also 2FA for Pertamina's roles (replikasi/akun.py)
	mesin.pastikan()  # the role Mesin BPT (bpt/mesin.py)
	perangkat.pastikan()  # the role Gate SPBE (bpt/perangkat.py)
	cocok.pastikan()  # the SPBE event DocTypes' date indexes for reconciliation (bpt/replikasi/cocok.py)
	create_custom_fields(
		{
			"Plant Floor": [
				dict(fieldname="bpt_sec", fieldtype="Section Break", label="BPT", insert_after="company"),
				dict(fieldname="bpt_kode", fieldtype="Data", label="Kode BPT", insert_after="bpt_sec"),
				dict(fieldname="bpt_kota", fieldtype="Data", label="Kota / Kabupaten", insert_after="bpt_kode"),
				dict(fieldname="bpt_wilayah", fieldtype="Data", label="Wilayah", insert_after="bpt_kota"),
				dict(fieldname="bpt_col", fieldtype="Column Break", insert_after="bpt_wilayah"),
				dict(fieldname="bpt_target_harian", fieldtype="Int", label="Target Harian (tabung)", insert_after="bpt_col"),
				dict(
					fieldname="bpt_operator_keliling",
					fieldtype="Int",
					label="Operator Keliling",
					description="Operator tanpa stasiun tetap (troli, turun gantungan)",
					insert_after="bpt_target_harian",
				),
				dict(fieldname="bpt_data_contoh", fieldtype="Check", label="Data Contoh", insert_after="bpt_operator_keliling"),
				# where the BPT sits on the Pertamina map in BPT Live
				dict(fieldname="bpt_lintang", fieldtype="Float", label="Lintang", precision="6", insert_after="bpt_data_contoh"),
				dict(fieldname="bpt_bujur", fieldtype="Float", label="Bujur", precision="6", insert_after="bpt_lintang"),
				dict(fieldname="bpt_mor", fieldtype="Select", label="MOR Pertamina", options=peran.MOR_OPSI, insert_after="bpt_bujur",
					in_list_view=1, in_standard_filter=1),
				# a deactivated bengkel (Bengkel Baru, Abel 2026-11-06). Permlevel 1 and read only: only the cloud's
				# bengkel methods set it, through the document
				dict(fieldname="bpt_nonaktif", fieldtype="Check", label="Nonaktif", insert_after="bpt_mor", permlevel=1,
					read_only=1, in_list_view=1),
			],
			# mode tunggal's "Pengguna Baru" form on the first tab (bpt/pengguna.py, Abel 2026-11-09). Permlevel 1,
			# like User.roles: everyone may save their own User record, and a self-chosen role or MOR would re-scope
			# the user (peran.ubah). Hidden in the other modes (their Pengguna screens manage accounts)
			"User": [
				# the section stays in every mode: bpt_mor and bpt_mesin_bpt sit in it. It follows a custom field:
				# Frappe moves a custom Section Break inserted after a standard field down to the next Section Break,
				# which for user_image is past the Roles tab (meta.sort_fields)
				dict(fieldname="bpt_peran_sec", fieldtype="Section Break", label="Peran BPT",
					insert_after="bpt_sandi_sementara"),
				dict(fieldname="bpt_peran", fieldtype="Select", label="Peran", options="\n" + "\n".join(pengguna.PERAN),
					insert_after="bpt_peran_sec", permlevel=1, no_copy=1, depends_on='eval:frappe.boot.bpt_mode=="tunggal"'),
				dict(fieldname="bpt_mor", fieldtype="Select", label="MOR Pertamina (peran Pertamina MOR)", options=peran.MOR_OPSI,
					insert_after="bpt_peran", permlevel=1,
					depends_on='eval:doc.bpt_peran=="Pertamina MOR" || frappe.boot.bpt_mode!="tunggal"',
					mandatory_depends_on='eval:doc.bpt_peran=="Pertamina MOR"'),
				dict(fieldname="bpt_perusahaan", fieldtype="Link", label="Perusahaan", options="Company",
					insert_after="bpt_mor", permlevel=1, no_copy=1, ignore_user_permissions=1,
					depends_on='eval:["Pemilik BPT","BPT User"].includes(doc.bpt_peran)',
					mandatory_depends_on='eval:["Pemilik BPT","BPT User"].includes(doc.bpt_peran)'),
				dict(fieldname="bpt_bpt", fieldtype="Link", label="BPT", options="Plant Floor", insert_after="bpt_perusahaan",
					permlevel=1, no_copy=1, ignore_user_permissions=1, depends_on='eval:doc.bpt_peran=="BPT User"',
					mandatory_depends_on='eval:doc.bpt_peran=="BPT User"'),
				dict(fieldname="bpt_peran_col", fieldtype="Column Break", insert_after="bpt_bpt"),
				# never stored: pengguna.sebelum hands it to Frappe's own new_password (strength check included)
				dict(fieldname="bpt_sandi", fieldtype="Password", label="Kata Sandi", insert_after="bpt_peran_col",
					permlevel=1, no_copy=1, print_hide=1, report_hide=1, depends_on='eval:frappe.boot.bpt_mode=="tunggal"'),
				dict(fieldname="bpt_sandi_ulang", fieldtype="Password", label="Konfirmasi Kata Sandi",
					insert_after="bpt_sandi", permlevel=1, no_copy=1, print_hide=1, report_hide=1,
					depends_on='eval:frappe.boot.bpt_mode=="tunggal"'),
				# when an Admin Pertamina issued the account's temporary password (replikasi/akun.py). Permlevel 1 and
				# read only: the user can't clear it by saving its own record; only `akun.ganti_sandi` does
				dict(fieldname="bpt_sandi_sementara", fieldtype="Datetime", label="Sandi Sementara Sejak", insert_after="user_image",
					permlevel=1, read_only=1, hidden=1, no_copy=1, print_hide=1, report_hide=1),
				# the BPT a machine account (role Mesin BPT) posts for; the endpoint takes the BPT from here, never from
				# the payload (bpt/mesin.py). Permlevel 1 and read only: nobody re-points it from User Settings.
				# ignore_user_permissions: Frappe fills an empty Link of a new document from its creator's User
				# Permissions, so every operator an owner made got the owner's Plant Floor here (e2e check 10)
				dict(fieldname="bpt_mesin_bpt", fieldtype="Link", label="BPT Mesin", options="Plant Floor",
					insert_after="bpt_mor", permlevel=1, read_only=1, no_copy=1, print_hide=1, report_hide=1,
					ignore_user_permissions=1),
				# the company whose owner created this account on its Pengguna screen
				# (replikasi/akun_pemilik.py): such an account stays that company's operator for good
				# (akun.cek_user, peran.atur). Set at insert only. ignore_user_permissions: Frappe's new form filled it
				# with the creator's default company, so every account made in Desk was marked (patch
				# tanda_pemilik_salah, demo 2026-11-09)
				dict(fieldname="bpt_dibuat_pemilik", fieldtype="Link", label="Dibuat Pemilik",
					options="Company", insert_after="bpt_mesin_bpt", permlevel=1, read_only=1, hidden=1,
					no_copy=1, print_hide=1, report_hide=1, ignore_user_permissions=1),
				# the account `bengkel.aktifkan(0)` switched off (Bengkel Baru, leak hunt RISK 3, Abel 2026-11-06):
				# reactivation brings back only these, never an owner or machine disabled on purpose before
				dict(fieldname="bpt_nonaktif_bengkel", fieldtype="Check", label="Dinonaktifkan Bersama Bengkel",
					insert_after="bpt_dibuat_pemilik", permlevel=1, read_only=1, hidden=1, no_copy=1, print_hide=1,
					report_hide=1),
			],
			"Workstation": [
				dict(
					fieldname="bpt_stasiun",
					fieldtype="Int",
					label="Stasiun BPT (urutan §7)",
					insert_after="workstation_type",
					in_list_view=1,
				),
				dict(fieldname="bpt_jumlah_operator", fieldtype="Int", label="Jumlah Operator", insert_after="bpt_stasiun"),
				dict(
					fieldname="bpt_mati_sejak",
					fieldtype="Datetime",
					label="Berhenti Sejak",
					description="Diisi otomatis saat status Problem/Maintenance; jadi Downtime Entry saat kembali jalan",
					insert_after="bpt_jumlah_operator",
					read_only=1,
				),
			],
			"Stock Entry": [
				dict(
					fieldname="bpt_tanggal",
					fieldtype="Date",
					label="Tutup Hari BPT",
					insert_after="stock_entry_type",
					read_only=1,
					in_standard_filter=1,
				),
				dict(
					fieldname="bpt_workstation",
					fieldtype="Link",
					options="Workstation",
					label="Stasiun (suku cadang)",
					insert_after="bpt_tanggal",
				),
			],
			"Delivery Note": [
				dict(fieldname="bpt_sec", fieldtype="Section Break", label="Tabung Dikirim", insert_after="items"),
				dict(fieldname="bpt_tabung", fieldtype="Table", options="Tabung Dikirim", label="Tabung", insert_after="bpt_sec"),
			],
			# the package an owner pays for, per company (Jesse 2026-10-22); peran.atur turns it into the Paket Max role
			"Company": [
				dict(fieldname="bpt_paket", fieldtype="Select", label="Paket PERTA PAS", options="\nPro\nMax", default="Max",
					insert_after="abbr", description="Pro: tanpa BPT Live, Asisten BPT, Manufacturing dan Stock."),
			],
		},
		update=True,
	)
	frappe.db.sql("update tabCompany set bpt_paket = 'Max' where ifnull(bpt_paket, '') = ''")  # existing BPTs keep everything
	for wtype in ("Otomatis", "Manual"):
		if not frappe.db.exists("Workstation Type", wtype):
			# a copy refuses writes to replicated DocTypes (replikasi/kunci.py); the cloud's rows replace these by name
			lama = frappe.flags.bpt_replikasi
			frappe.flags.bpt_replikasi = True
			try:
				frappe.get_doc({"doctype": "Workstation Type", "workstation_type": wtype}).insert(ignore_permissions=True)
			finally:
				frappe.flags.bpt_replikasi = lama
	# Read only; Administrator writes. ERPNext grants these doctypes only to its own roles. Owners and operators read
	# stations, downtime, stock and DOs on the Max package (Paket Max), the BPT itself on both; Pertamina reads the BPT
	# (bpt/peran.py). BPT Live and the Asisten read stations through their BPT (api.twin_snapshot, kendali_twin).
	for role in (peran.PEMILIK, peran.PERTAMINA, peran.PERTAMINA_MOR, peran.MAX):
		if not frappe.db.exists("Role", role):
			frappe.get_doc({"doctype": "Role", "role_name": role, "desk_access": 1}).insert(ignore_permissions=True)
	for role, baca, laporan in (
		(ROLE, BACA_PRO, ()), (peran.PEMILIK, BACA_PRO, ()), (peran.MAX, BACA, LAPORAN),
		(peran.PERTAMINA, BACA_PERTAMINA, ()), (peran.PERTAMINA_MOR, BACA_PERTAMINA, ()),
	):
		if not frappe.db.exists("Role", role):
			continue
		# what a role held before (packages, and Pertamina's stations and downtime, 2026-10-22): taken off again
		lepas = sorted(set(BACA) - set(baca))
		if lepas and frappe.db.exists("Custom DocPerm", {"role": role, "parent": ("in", lepas)}):
			frappe.db.delete("Custom DocPerm", {"role": role, "parent": ("in", lepas)})
			for dt in lepas:
				frappe.clear_cache(doctype=dt)
		for report in set(LAPORAN) - set(laporan):
			_cabut_laporan(report, role)
		for dt in baca:
			if not frappe.db.exists("Custom DocPerm", {"parent": dt, "role": role, "permlevel": 0}):
				add_permission(dt, role)
		for dt in ("Item", "Stock Ledger Entry", "Stock Entry", "Delivery Note", "Downtime Entry"):  # the report views
			if dt in baca:
				update_permission_property(dt, role, 0, "report", 1)
		if "Delivery Note" in baca:  # the surat jalan: owners and operators print their own DOs
			update_permission_property("Delivery Note", role, 0, "print", 1)
		for report in laporan:
			_izinkan_laporan(report, role)
	# Items are shared by every BPT company: a company-scoped user must still open one whose defaults name another
	make_property_setter("Item Default", "company", "ignore_user_permissions", 1, "Check", validate_fields_for_doctype=False)
	# no HR: a downtime is a machine's, never a named operator's
	make_property_setter("Downtime Entry", "operator", "reqd", 0, "Check", validate_fields_for_doctype=False)
	make_property_setter("Downtime Entry", "operator", "hidden", 1, "Check", validate_fields_for_doctype=False)
	# "Pengguna Baru" (bpt/pengguna.py): the full form, not quick entry; no welcome e-mail by default (no mail server
	# yet: the admin types the password)
	make_property_setter("User", None, "quick_entry", 0, "Check", for_doctype=True)
	make_property_setter("User", "send_welcome_email", "default", "0", "Text", validate_fields_for_doctype=False)
	# one gudang per BPT: Gudang opens as a list (public/js/warehouse_list.js hides the root folder), not ERPNext's tree
	make_property_setter("Warehouse", None, "default_view", "List", "Select", for_doctype=True)
	for field in ("account", "is_group"):  # accounting, and the root folder the list hides anyway
		make_property_setter("Warehouse", field, "in_list_view", 0, "Check", validate_fields_for_doctype=False)
	# the same for Company: its Tree view is refused (blokir.bundle.js POHON_TOLAK), so /desk/company was "not found" and
	# Administrator had no way from the menu to a company's package (BPT sidebar "Perusahaan (Paket)", tunggal only)
	make_property_setter("Company", None, "default_view", "List", "Select", for_doctype=True)
	make_property_setter("Company", "bpt_paket", "in_list_view", 1, "Check", validate_fields_for_doctype=False)
	for field in ("parent_company", "accounts_frozen_till_date", "role_allowed_for_frozen_entries"):  # accounting
		make_property_setter("Company", field, "in_list_view", 0, "Check", validate_fields_for_doctype=False)
	default = frappe.defaults.get_global_default("company") or frappe.db.get_value("Company", {}, "name")
	for company in _perusahaan_setup(default):  # after the setup wizard
		_tanpa_akuntansi(company)
		stok.ensure_masters(company)
	_cetak()
	_sembunyikan_ikon()
	alokasi.sinkron()   # a row per BPT in Pertamina's network (bpt/alokasi.py)
	alokasi.baca_saja_cloud()  # on the cloud the figures are the copy's, read-only (§6.6)
	blokir.rapikan_form()
	blokir.terapkan()
	_ensure_brand()
	_login_demo()
	peran.sinkron()


def _perusahaan_setup(default) -> list[str]:
	"""The companies `ensure_setup` sets up: every BPT's and the default one. A copy has only the default: the BPT
	companies are not replicated (spec §15 item 2), so setting them up would fail migrate."""
	if mode() == "salinan":
		return [default] if default else []
	bpt_companies = set(frappe.get_all("Plant Floor", filters={"bpt_kode": ("is", "set"), "company": ("is", "set")}, pluck="company"))
	return sorted(bpt_companies | ({default} if default else set()))


CETAK_SEMBUNYI = {
	"Delivery Note Item": (
		"returned_qty", "discount_amount", "distributed_discount_amount", "rate", "amount", "stock_uom_rate",
		"grant_commission", "weight_per_unit", "total_weight", "packed_qty",
	),
	"Delivery Note": (
		"total", "grand_total", "rounded_total", "in_words", "amount_eligible_for_commission",
		"base_grand_total", "currency", "per_billed", "per_installed",  # the report view's default columns
	),
	"Stock Entry": (
		"total_amount", "value_difference", "total_additional_costs", "is_opening", "process_loss_percentage",
		"process_loss_qty",
	),
	"Stock Entry Detail": ("valuation_rate", "amount", "landed_cost_voucher_amount"),
	"Workstation": ("hour_rate",),
	"Downtime Entry": ("naming_series",),
}


SURAT_JALAN = "Surat Jalan BPT"


def _cetak():
	"""Prints (rendered by bpt/cetak.py): a DO prints as a surat jalan, nothing prints "None", a font that loads."""
	# the DO's default print: its cylinders, compact (bpt/templates/surat_jalan.html; edit it there, migrate copies it)
	html = (Path(__file__).parent / "templates" / "surat_jalan.html").read_text()
	if not frappe.db.exists("Print Format", SURAT_JALAN):
		frappe.get_doc({
			"doctype": "Print Format", "name": SURAT_JALAN, "doc_type": "Delivery Note", "module": "BPT", "standard": "No",
			"custom_format": 1, "print_format_type": "Jinja", "html": html,
		}).insert(ignore_permissions=True)
	elif frappe.db.get_value("Print Format", SURAT_JALAN, "html") != html:
		frappe.db.set_value("Print Format", SURAT_JALAN, "html", html)
	make_property_setter("Delivery Note", None, "default_print_format", SURAT_JALAN, "Data", for_doctype=True)
	# the Standard format stays selectable: without ERPNext's money columns, which ran off the page at Rp 0,00. Nor
	# are they a report view's columns (and its print), even those a user's saved settings still list
	for dt, fields in CETAK_SEMBUNYI.items():
		meta = frappe.get_meta(dt)
		for f in fields:
			for prop, nilai in (("print_hide", 1), ("report_hide", 1), ("in_list_view", 0)):  # DO list: Grand Total, % Installed
				if meta.get_field(f) and bool(meta.get_field(f).get(prop)) != bool(nilai):
					make_property_setter(dt, f, prop, nilai, "Check", validate_fields_for_doctype=False)
	# ERPNext's DN formats leave the cylinders out; its sample letterheads print doc.company, which retests don't have
	frappe.db.set_value("Print Format", {"name": ("in", ("Delivery Note Standard", "Delivery Note with Item Image"))}, "disabled", 1)
	frappe.db.set_value("Letter Head", {"name": ("in", ("Company Letterhead", "Company Letterhead - Grey"))}, "disabled", 1)
	# ERPNext's reports name its sample letterheads ("Gadgets International"), which their Print/PDF dialog pre-fills
	frappe.db.set_value("Report", {"letter_head": ("is", "set")}, "letter_head", None, update_modified=False)
	# "Default" is a font stack with a stray quote (frappe/www/printview.py), which drops the whole declaration
	if frappe.db.get_single_value("Print Settings", "font") != "Inter":
		frappe.db.set_single_value("Print Settings", "font", "Inter")


def _tanpa_akuntansi(company: str):
	"""No accounting: stock moves post no GL (only allowed to flip while no stock ledger exists, so do it early)."""
	if frappe.db.get_value("Company", company, "enable_perpetual_inventory") and not frappe.db.exists("Stock Ledger Entry", {"company": company}):
		frappe.db.set_value("Company", company, "enable_perpetual_inventory", 0)


# Read access for owners and operators beyond their own doctypes: BACA_PRO on every package (Retest Tabung links its
# BPT), BACA on Max (role peran.MAX)
BACA_PRO = ("Plant Floor", "Company")
BACA = (
	"Plant Floor", "Workstation", "Workstation Type", "Downtime Entry",
	"Item", "Warehouse", "Stock Entry", "Stock Ledger Entry", "Delivery Note", "Customer", "Company",
	"Stock Settings",  # the Stock Entry form reads it on load (a 403 dialog without)
)
LAPORAN = ("Stock Projected Qty", "Stock Ledger", "Downtime Analysis")  # Stock Balance is a background (prepared) report
# Pertamina: the BPTs, their retests and cylinders (Retest Tabung and Tabung LPG grant it in their own JSON), BPT Live,
# Laporan and the Asisten. No stock, DOs or customers (Jesse 2026-10-20), no station or downtime screens (2026-10-22).
BACA_PERTAMINA = ("Plant Floor",)
# Desktop icons besides bpt's own that stay: label -> (hidden, roles). Every other one is hidden, System Manager only.
# Manufacturing and Stock: owners and operators on Max only (Jesse 2026-10-22), not Pertamina.
ADMIN, MAKS = ("System Manager",), ("System Manager", peran.MAX)
IKON = {
	"Users": (0, ADMIN),
	"System": (0, ADMIN),
	"Manufacturing": (0, MAKS),
	"Stock": (0, MAKS),
	"AutoERP": (1, MAKS),  # the folder of Manufacturing and Stock: a child whose parent isn't permitted is dropped
	"ERPNext": (1, MAKS),  # the same folder on upstream ERPNext, which AutoERP renamed
}
# desktop order after BPT (idx 0), Laporan (1), Alokasi (2) and Pengguna (3) (their desktop_icon/*.json): the work first, the admin
# icons on the right (Jesse 2026-10-18); Data Kendaraan (8, desktop_icon/data_kendaraan.json) last
URUTAN = {"Manufacturing": 4, "Stock": 5, "System": 6, "Users": 7}
# ERPNext sidebars that stay, cut down to what BPT uses, in this order (the icon opens the first item)
SIDEBAR = {
	"Manufacturing": ("Workstation", "Plant Floor", "Downtime Entry", "Downtime Analysis", "Workstation Type"),
	"Stock": ("Stock Entry", "Delivery Note", "Stock Projected Qty", "Stock Ledger", "Item", "Warehouse"),
}
# the names the BPT sidebar uses (bpt/workspace_sidebar/bpt.json), so every sidebar calls a thing the same
LABEL = {
	"Workstation": "Stasiun (Workstation)", "Plant Floor": "BPT (Plant Floor)", "Workstation Type": "Tipe Stasiun",
	"Downtime Entry": "Downtime", "Downtime Analysis": "Analisis Downtime", "Stock Projected Qty": "Stok Gudang",
	"Stock Ledger": "Buku Stok", "Delivery Note": "DO (Delivery Note)", "Item": "Barang", "Warehouse": "Gudang",
}
# sidebar icons (Lucide, frappe/public/icons/lucide/icons.svg); bpt.json uses the same ones
IKON_MENU = {
	"Workstation": "factory", "Plant Floor": "building-2", "Downtime Entry": "timer-off", "Downtime Analysis": "chart-bar",
	"Workstation Type": "layers", "Stock Entry": "arrow-left-right", "Delivery Note": "file-text",
	"Stock Projected Qty": "chart-column", "Stock Ledger": "notebook-text", "Item": "package", "Warehouse": "warehouse",
}


def _izinkan_laporan(report: str, role: str = ROLE):
	"""A Custom Role replaces the report's roles, so it carries them over plus `role`."""
	name = frappe.db.get_value("Custom Role", {"report": report})
	doc = frappe.get_doc("Custom Role", name) if name else frappe.get_doc({"doctype": "Custom Role", "report": report})
	have = {r.role for r in doc.roles}
	if not name:
		have_report = frappe.get_all("Has Role", filters={"parent": report, "parenttype": "Report"}, pluck="role")
		for ada in have_report:  # not `role`: shadowing it skipped the save below on every fresh site
			doc.append("roles", {"role": ada})
			have.add(ada)
	if role not in have:
		doc.append("roles", {"role": role})
		doc.save(ignore_permissions=True)


def _cabut_laporan(report: str, role: str):
	"""Take `role` off a report's Custom Role (see _izinkan_laporan)."""
	name = frappe.db.get_value("Custom Role", {"report": report})
	doc = frappe.get_doc("Custom Role", name) if name else None
	if doc and any(r.role == role for r in doc.roles):
		doc.set("roles", [r for r in doc.roles if r.role != role])
		doc.save(ignore_permissions=True)


def _sembunyikan_ikon():
	"""Only BPT, Manufacturing and Stock on the desktop: no buying, selling, accounting, taxes. Server-side for
	non-admins (roles), visual for Administrator (hidden). Re-applied every migrate because ERPNext's icon and sidebar
	JSON would bring them back."""
	for name in frappe.get_all("Desktop Icon", filters={"standard": 1, "app": ("!=", "bpt")}, pluck="name"):
		icon = frappe.get_doc("Desktop Icon", name)
		hidden, roles = IKON.get(name, (1, ADMIN))
		idx = URUTAN.get(name, icon.idx)
		if icon.hidden == hidden and icon.idx == idx and {r.role for r in icon.roles} == set(roles):
			continue
		icon.hidden, icon.idx = hidden, idx
		icon.set("roles", [{"role": r} for r in roles])
		icon.save(ignore_permissions=True)
	for name, keep in SIDEBAR.items():
		sidebar = frappe.get_doc("Workspace Sidebar", name) if frappe.db.exists("Workspace Sidebar", name) else None
		ada = {i.link_to: i for i in sidebar.items if i.type == "Link"} if sidebar else {}
		items = [
			{**ada[k].as_dict(no_default_fields=True), "child": 0, "indent": 0, "label": LABEL.get(k, ada[k].label), "icon": IKON_MENU[k]}
			for k in keep if k in ada
		]
		if not items or [(i.link_to, i.label, i.icon) for i in sidebar.items] == [(i["link_to"], i["label"], i["icon"]) for i in items]:
			continue
		sidebar.set("items", items)
		sidebar.save(ignore_permissions=True)
	frappe.db.delete("Desktop Layout")  # a saved layout would show the hidden icons again
	frappe.cache.delete_key("desktop_icons")
	_sidebar_sistem()


# The demo switches in Frappe's System sidebar (Abel 2026-11-16: Administrator's tools, not the BPT sidebar): Frappe
# re-syncs system.json on migrate, so they are appended again every time. `peran.boot` drops them outside mode tunggal.
SISTEM_DEMO = (("Mesin Demo", "cpu"), ("SPBE Demo", "truck"))


def _sidebar_sistem():
	if not frappe.db.exists("Workspace Sidebar", "System"):
		return
	sidebar = frappe.get_doc("Workspace Sidebar", "System")
	ada = {i.link_to for i in sidebar.items if i.type == "Link"}
	if all(dt in ada for dt, _ in SISTEM_DEMO):
		return
	if not any(i.type == "Section Break" and i.label == "Demo" for i in sidebar.items):
		sidebar.append("items", {"type": "Section Break", "label": "Demo", "icon": "play", "collapsible": 1})
	for dt, ikon in SISTEM_DEMO:
		if dt not in ada:
			sidebar.append(
				"items", {"type": "Link", "label": dt, "link_to": dt, "link_type": "DocType", "child": 1, "icon": ikon}
			)
	sidebar.save(ignore_permissions=True)


# Labels Frappe/ERPNext pass through __() that still name them; the site language is Indonesian.
TERJEMAHAN = {
	"Frappe Light": "Terang",
	"Timeless Night": "Gelap",
	"Frappe Framework": BRAND,
	"AutoERP": BRAND,
	"AutoERP Settings": "Pengaturan Sistem",
	"ERPNext": BRAND,  # upstream ERPNext's names for the same labels
	"ERPNext Settings": "Pengaturan Sistem",
	"Login to {0}": "Masuk ke {0}",
	"Collapse": "Tutup sidebar",  # the sidebar toggle (Abel 2026-10-28); Frappe's id file says "Jatuh" (fall)
	"Stock": "Persediaan",  # ERPNext's id file has it lowercase: the Stock sidebar header and desktop tile
	"Warehouse": "Gudang",  # the id file leaves it in English: Gudang's list title and "Tambah Gudang"
	"[Important] [AutoERP] Auto Reorder Errors": f"[Penting] [{BRAND}] Galat Pemesanan Ulang Otomatis",
	"[Important] [ERPNext] Auto Reorder Errors": f"[Penting] [{BRAND}] Galat Pemesanan Ulang Otomatis",
}
# Help menu items hidden on every site: Frappe's own, and the four upstream ERPNext adds (AutoERP ships none)
BANTUAN_SEMBUNYI = ("About", "Frappe Support", "Documentation", "User Forum", "Frappe School", "Report an Issue")


def _tanpa_daftar():
	"""A copy takes no sign-up and no account made by SSO (`oauth2_logins` creates Website Users while sign-up is
	on): accounts are Admin Pertamina's. Server-side `blokir.SALINAN_METODE` refuses `sign_up` too."""
	if mode() == "salinan" and not frappe.db.get_single_value("Website Settings", "disable_signup"):
		frappe.db.set_single_value("Website Settings", "disable_signup", 1)


def _ensure_brand():
	"""Whitelabel the site as PERTA PAS: names, logos, Help menu, email footer. Also two security settings: System
	Settings allow_error_traceback and enable_telemetry off, and OAuth Settings dynamic client registration off (a separate doctype, saved on
	its own). Idempotent; runs on every migrate. On a copy also Website Settings disable_signup."""
	_tanpa_daftar()
	for field, value in {
		"app_name": BRAND,
		"app_logo": LOGO,
		"favicon": MARK,
		"splash_image": MARK,
		"brand_html": f'<img src="{LOGO}" alt="{BRAND}" style="height: 28px">',
		"footer_powered": "PT Perta Solusi Energi",
	}.items():
		if frappe.db.get_single_value("Website Settings", field) != value:
			frappe.db.set_single_value("Website Settings", field, value)

	navbar = frappe.get_single("Navbar Settings")
	changed = navbar.app_logo != MARK
	navbar.app_logo = MARK
	for item in navbar.help_dropdown:
		if item.item_label in BANTUAN_SEMBUNYI and not item.hidden:
			item.hidden = changed = 1
	if changed:
		navbar.save(ignore_permissions=True)

	system = frappe.get_single("System Settings")
	wanted = {
		"app_name": BRAND,
		"disable_standard_email_footer": 1,  # drops ERPNext's "Sent via AutoERP"
		"disable_system_update_notification": 1,
		"disable_change_log_notification": 1,
		"disable_product_suggestion": 1,  # "Try the new Print Designer" (frappecloud.com) on every print page
		"login_with_email_link": 0,  # no outgoing Email Account: the link would never arrive
		"allow_error_traceback": 0,  # default 1 shows a full traceback to any Desk user on a 500 (design §15 item 11)
		# no telemetry or Sentry (whitelabelled; with FRAPPE_SENTRY_DSN set, Frappe's capture_exception would send the
		# request body and the X-BPT-* headers: a machine batch, the gate secrets)
		"enable_telemetry": 0,
	}
	if any(system.get(k) != v for k, v in wanted.items()):
		system.update(wanted)
		system.save(ignore_permissions=True)
	# BPT is never an OAuth provider, and Frappe ships dynamic client registration on with allow_guest endpoints: a
	# stranger could self-register an "all" scope client (bpt.replikasi.auth). Turn it off; blokir blocks the endpoints.
	oauth = frappe.get_single("OAuth Settings")
	if oauth.get("enable_dynamic_client_registration"):
		oauth.enable_dynamic_client_registration = 0
		oauth.save(ignore_permissions=True)
	# email and boot read these two as defaults, which save() only writes when the field itself changed
	for key in ("disable_standard_email_footer", "disable_change_log_notification"):
		frappe.db.set_default(key, 1)

	for account in frappe.get_all("Email Account", filters={"brand_logo": ("!=", LOGO)}, pluck="name"):
		frappe.db.set_value("Email Account", account, "brand_logo", LOGO)

	if frappe.db.exists("Desktop Icon", "Framework"):
		icon = frappe.get_doc("Desktop Icon", "Framework")
		if icon.logo_url != MARK or not icon.roles:  # operators shouldn't see Frappe's Build tile
			icon.logo_url = MARK
			if not icon.roles:
				icon.append("roles", {"role": "System Manager"})
			icon.save(ignore_permissions=True)

	for source, target in TERJEMAHAN.items():
		name = frappe.db.get_value("Translation", {"language": "id", "source_text": source})
		if not name:
			frappe.get_doc(
				{"doctype": "Translation", "language": "id", "source_text": source, "translated_text": target}
			).insert(ignore_permissions=True)
		elif frappe.db.get_value("Translation", name, "translated_text") != target:
			frappe.db.set_value("Translation", name, "translated_text", target)

	frappe.clear_cache()


def seed_demo(days: int = 7, per_day: int = 1450) -> str:
	"""Sample BPTs for the demo (DATA CONTOH): every BPT in SITUS, its company, its 18 stations (§7), its users and
	`days` of retests ending today. Run it at the 18-station switch, after wiping the sample data (CLAUDE.md Status):
	on a site with the old 14 stations it would add 18 new ones beside them.

	Explicit only (never on install). Idempotent: companies, plants, stations and users are created once and records
	are only seeded for a plant that has none. Bulk-inserted, so the RBS rules are applied here (same functions as
	validate). Refused on a copy: its data comes from the cloud."""
	if salinan_atau_asing():  # an unknown mode counts as a copy (seed_demo runs without migrate's mode check)
		frappe.throw("seed_demo tidak jalan di mode salinan: datanya dari cloud.", frappe.ValidationError)
	ensure_setup()
	out = [_seed_situs(s, days, per_day) for s in SITUS]
	_pengguna_pertamina()
	_login_demo()  # the new users' logins now, not at the next migrate (only where bpt_demo_sandi opts in)
	alokasi.sinkron()
	if mode() != "sumber":  # on the cloud the figures come from the copy (§6.6)
		out.append(alokasi.contoh())   # Pertamina's sample allocations (bpt/alokasi.py)
	alokasi.otomasi_contoh()  # random automation levels for the map's pin colours, only where unset
	frappe.db.commit()
	return "; ".join(out)


def _seed_situs(s: dict, days: int, per_day: int) -> str:
	pf = pasang_situs(s, contoh=True)
	if not frappe.db.exists("Retest Tabung", {"plant_floor": pf}):
		n0 = _seri_rtb()
		used = set(frappe.get_all("Tabung LPG", pluck="name"))  # another BPT's cylinders keep their codes
		tabung, retest, jejak = _buat_retest(pf, days, round(per_day * s["bagian"]), s["seed"], s["kode"], n0, used)
		_bulk("Tabung LPG", tabung)
		_bulk("Retest Tabung", retest)
		_bulk("Jejak Proses Tabung", jejak)
		_seri_rtb(n0 + len(retest))
		msg = f"{pf}: {len(retest)} retests, {len(tabung)} cylinders, {len(jejak)} trail rows"
	else:
		msg = f"{pf}: retests already seeded"
	msg += "; " + _seed_stok(pf)
	_pengguna_situs(s)
	return msg


def _seri_rtb(naik_ke: int | None = None) -> int:
	"""The RTB- naming series: read it, or raise it to `naik_ke` after a bulk insert."""
	if naik_ke is not None:
		frappe.db.sql(
			"insert into `tabSeries` (name, current) values ('RTB-', %s) on duplicate key update current = greatest(current, %s)",
			(naik_ke, naik_ke),
		)
	cur = frappe.db.sql("select current from `tabSeries` where name = 'RTB-'")
	return cur[0][0] if cur else 0


def pasang_situs(s: dict, contoh: bool = True) -> str:
	"""A BPT's company (no accounting, one gudang), Plant Floor and its 18 Workstations; returns the Plant Floor's name.
	Idempotent. The seed calls it with `contoh` True (DATA CONTOH); the Bengkel Baru screen builds a real bengkel with
	False (`bpt_data_contoh` 0). `s` has `_S`'s keys plus an optional `abbr` (default: `kode`) (Abel 2026-11-06)."""
	pf = s["pf"]
	if not frappe.db.exists("Company", s["company"]):
		frappe.local.lang = "id"  # ERPNext names the company's defaults in the site language ("Semua Gudang - X")
		frappe.get_doc(
			{
				"doctype": "Company", "company_name": s["company"], "abbr": s.get("abbr") or s["kode"], "default_currency": "IDR",
				"country": "Indonesia", "create_chart_of_accounts_based_on": "Standard Template", "chart_of_accounts": "Standard",
			}
		).insert(ignore_permissions=True)
	_tanpa_akuntansi(s["company"])
	stok.ensure_masters(s["company"])
	letak = {"bpt_lintang": s["lintang"], "bpt_bujur": s["bujur"], "bpt_mor": f"MOR {s['mor']}"}
	if not frappe.db.exists("Plant Floor", s["pf"]):
		frappe.get_doc(
			{
				"doctype": "Plant Floor",
				"floor_name": s["pf"],
				"company": s["company"],
				"warehouse": stok.gudang(s["company"]),
				"bpt_kode": s["kode"],
				"bpt_kota": s["kota"],
				"bpt_wilayah": s["wilayah"],
				"bpt_target_harian": 2000,
				"bpt_operator_keliling": 0,
				"bpt_data_contoh": int(contoh),
				**letak,
			}
		).insert(ignore_permissions=True)
	elif frappe.db.get_value("Plant Floor", s["pf"], list(letak), as_dict=True) != letak:
		frappe.db.set_value("Plant Floor", s["pf"], letak)
		log.catat("Plant Floor", s["pf"])
	for no, name, wtype, ops in STATIONS:
		wname = f"{s['kode']}-{no:02d} {name}"
		if not frappe.db.exists("Workstation", wname):
			frappe.get_doc(
				{
					"doctype": "Workstation",
					"workstation_name": wname,
					"plant_floor": pf,
					"workstation_type": wtype,
					"bpt_stasiun": no,
					"bpt_jumlah_operator": ops,
					"production_capacity": 1,
					"status": "Production",
				}
			).insert(ignore_permissions=True)
	return pf


def _pengguna(email: str, first: str, last: str, roles: list[str]):
	"""A demo user; its username and password come from _login_demo (or open BPT Live as it with tools/masuk.sh <email>)."""
	if not frappe.db.exists("User", email):
		frappe.get_doc(
			{"doctype": "User", "email": email, "first_name": first, "last_name": last, "send_welcome_email": 0,
			"roles": [{"role": r} for r in roles]}
		).insert(ignore_permissions=True)
	else:
		frappe.get_doc("User", email).add_roles(*roles)


# Demo logins on /login (Jesse 2026-10-22): a username per demo user and one shared password, set only where a user has
# none, so a changed password stays. Only on a site that opts in with its own password in site config (`bpt_demo_sandi`,
# set by the developer on a dev site): a password in the code reached every site that migrates, the internet-facing demo
# too (audit 2026-10-26), whose logins are deploy/droplet/akun_demo.py's (random, or chosen with atur-sandi.sh).
def _login_demo():
	# the site's own file: frappe.conf also merges common_site_config, where one key would opt in every site on the bench
	sandi = frappe.get_file_json(frappe.get_site_path("site_config.json")).get("bpt_demo_sandi")
	if not sandi:
		return
	nama = {PERTAMINA_USER: "pertamina", MOR_USER: "mor3"} | {
		u: f"{peran_}.{s['kode'].lower()}" for s in SITUS for peran_, u in (("pemilik", s["pemilik"]), ("operator", s["operator"])) if u
	}
	nama = {u: n for u, n in nama.items() if frappe.db.exists("User", u)}
	if mode() == "salinan":
		return  # a copy has no demo users at all
	if mode() == "sumber":  # Pertamina's accounts live on the copy only
		nama = {u: n for u, n in nama.items() if u not in (PERTAMINA_USER, MOR_USER)}
	if not nama:
		return
	from frappe.utils.password import update_password

	berpw = set(frappe.db.sql(
		"select name from `__Auth` where doctype='User' and fieldname='password' and name in %s", [list(nama)], pluck=True
	))
	for u, n in nama.items():
		if frappe.db.get_value("User", u, "username") != n:
			frappe.db.set_value("User", {"username": n, "name": ("!=", u)}, "username", None)  # usernames are unique
			frappe.db.set_value("User", u, "username", n)
		if u not in berpw:
			update_password(u, sandi)
	if not frappe.db.get_single_value("System Settings", "allow_login_using_user_name"):
		frappe.db.set_single_value("System Settings", "allow_login_using_user_name", 1)


def _pengguna_situs(s: dict):
	"""The BPT's owner (Pemilik BPT, its company) and operator (BPT User, this BPT), scoped by peran."""
	if not s["pemilik"]:
		return
	kota = s["kota"].replace("Kab. ", "")
	_pengguna(s["pemilik"], "Pemilik", kota, [peran.PEMILIK])
	_pengguna(s["operator"], "Operator", kota, [ROLE])
	peran.atur(s["pemilik"], s["company"])
	peran.atur(s["operator"], s["company"], s["pf"])


def _pengguna_pertamina():
	"""Pertamina (every BPT) and a Pertamina MOR user (MOR 3), operations only (bpt/peran.py). Not on the cloud:
	Pertamina's accounts live on the copy (replikasi/akun.py)."""
	if mode() == "sumber":
		return
	_pengguna(PERTAMINA_USER, "Pengawas", "Pertamina", [peran.PERTAMINA])
	_pengguna(MOR_USER, "Pengawas", "MOR 3", [peran.PERTAMINA_MOR])
	if frappe.db.get_value("User", MOR_USER, "bpt_mor") != "MOR 3":
		frappe.db.set_value("User", MOR_USER, "bpt_mor", "MOR 3")
	peran.atur_mor(MOR_USER, 3)


def _buat_retest(
	pf: str, days: int, per_day: int, seed: int, kode: str = "SMD", n0: int = 0, used: set | None = None
) -> tuple[list, list, list]:
	"""`days` of sample retests ending today, with their cylinders and §7 trails, as rows for bulk insert. No writes.
	RTB names start after `n0`; cylinder codes avoid `used` (another BPT's)."""
	rng, today, now = random.Random(seed), getdate(nowdate()), now_datetime()
	std = {"creation": now, "modified": now, "owner": "Administrator", "modified_by": "Administrator", "docstatus": 0}
	tabung, retest, jejak, used = [], [], [], set(used or ())
	n = 0
	for back in range(days - 1, -1, -1):
		day = today - timedelta(days=back)
		for secs in sorted(rng.uniform(7 * 3600, 16 * 3600) for _ in range(round(rng.gauss(per_day, 60)))):
			n += 1
			name, waktu = f"RTB-{n0 + n:07d}", datetime.combine(day, time()) + timedelta(seconds=int(secs))
			code = None
			while not code or code in used:
				pabrik, seri = rng.choice(PABRIKAN), str(rng.randrange(10**6, 10**7))
				code = f"{pabrik}-{seri}"
			used.add(code)
			kelas = rng.choices([k for k, _ in KELAS], [w for _, w in KELAS])[0]
			gas = gas_contoh(name)
			uji_tekan = kelas != "R2"  # R2 (repaint only) skips the functional test (§7.9)
			# the checks in §7 order; a cylinder that fails one never reaches the next
			bocor = rng.random() < 0.005
			p1, p2 = (rng.randint(30, 36), rng.randint(0, 2)) if uji_tekan else (None, None)
			if uji_tekan and not bocor and rng.random() < 0.0065:
				p2 = rng.randint(4, 5)
			if bocor:  # afkir at the leak test (4): never reaches uji tekan (8), so no readings (api functional_test)
				p1 = p2 = None
			tebal = round(rng.uniform(1.80, 1.90) if rng.random() < 0.003 else rng.uniform(1.95, 2.30), 3)
			alasan = rbs.alasan_afkir(None, p1, p2, bocor, tebal)
			g = None
			if not alasan:  # weighed at PERTA PAS in 2 g steps (0,002 kg, §5.14)
				g = 2 * round((rng.uniform(4640, 4749) if rng.random() < 0.013 else rng.uniform(4760, 5040)) / 2)
				alasan = rbs.alasan_afkir(g, p1, p2, bocor, tebal)
			plat = rbs.jumlah_plat(g) if g else None
			akhir = rbs.berat_akhir(g) if g and not alasan else None
			lane = rbs.jalur(g, p1, p2)
			cat = rng.randint(48, 85) if kelas != "R1" and not alasan else 0  # R1 is only screen-printed
			valve = not bocor and rng.random() < 0.04
			stempel = f"{add_years(day, rbs.INTERVAL_TAHUN):%m%y}-{kode}" if not alasan and kelas != "R2" else ""
			retest.append(
				{
					**std, "name": name, "tabung": code, "plant_floor": pf, "waktu_baca": waktu, "tanggal": day, "retest_ke": 1,
					"kelas": kelas, "status": "Afkir" if alasan else "Lulus", "alasan_afkir": alasan or "", "jalur_pas": lane,
					"source": "Mesin", "gas_dibuang": gas,
					# numeric columns are NOT NULL DEFAULT 0 and bulk_insert skips the None -> 0 a normal insert does
					"bocor_awal": int(bocor), "valve_diganti": int(valve), "tebal_plat": 0 if alasan in ("Bocor", "Pengembangan") else tebal,
					"berat_tertulis": 5.0, "berat_aktual": g / 1000 if g else 0, "jumlah_plat": plat or 0,
					"berat_akhir": akhir / 1000 if akhir else 0, "p1": p1 or 0, "p2": p2 or 0,
					"persen_pengembangan": rbs.persen_pengembangan(p1, p2), "tebal_cat": cat,
					"torsi_valve": rbs.TORSI if not alasan else 0, "kode_stempel": stempel, "stempel_terbaca": int(bool(stempel)),
				}
			)
			tabung.append(
				{
					**std, "name": code, "tabung_code": code, "kode_pabrikan": pabrik, "no_seri": seri,
					"tahun_pembuatan": rng.randint(2008, 2021), "berat_tertulis": 5.0, "status": "Afkir" if alasan else "Siap Kirim",
					"retest_terakhir": day, "bpt_terakhir": pf, "retest_berikutnya": None if alasan else add_years(day, rbs.INTERVAL_TAHUN),
					"jumlah_retest": 1,
				}
			)
			last = rbs.LANGKAH_AFKIR[alasan] if alasan else len(STATIONS)
			awal = 2 * round(rng.uniform(5100, 5300) / 2)  # at Seleksi: still with its valve and some gas
			r = dict(awal=awal, kelas=kelas, g=g, plat=plat, akhir=akhir, p1=p1, p2=p2, tebal=tebal, cat=cat, valve=valve, stempel=stempel, gas=gas)
			idx = 0
			for k in range(1, last + 1):
				if k in rbs.TANPA[kelas] or (k == 13 and not plat):  # no plates needed: no welding
					continue
				idx += 1
				jam = (waktu + timedelta(minutes=MENIT[k] + rng.uniform(0, 1))).time().replace(microsecond=0)
				gagal = k == last and alasan is not None
				jejak.append(
					{
						**std, "name": f"{name}-{k:02d}", "parent": name, "parenttype": "Retest Tabung", "parentfield": "jejak_proses",
						"idx": idx, "langkah": k, "stasiun": STATIONS[k - 1][1], "waktu": jam, "sumber": SUMBER[k],
						"hasil": _hasil(k, r, gagal), "status": "Gagal" if gagal else "Lulus",
						"bukti": f"IMG-{kode}-{k:02d}-{jam:%H%M%S}.jpg" if k in (8, 12) else "",
					}
				)
	return tabung, retest, jejak


def _check_seed():
	"""Self-check of the sample trails, no writes: `bench --site bpt.localhost execute bpt.setup._check_seed`."""
	from collections import Counter

	from bpt.bengkel import lipat_nama

	# 4 sample BPTs per MOR (Abel 2026-11-09), MOR 3 five (Ciayumajakuning, 2026-11-12), all from Pertamina's registered list
	kode = [s["kode"] for s in SITUS]
	assert len(set(kode)) == len(kode) == 33, "SITUS codes must be 33 and unique"
	assert len({lipat_nama(s["company"]) for s in SITUS}) == 33, "SITUS companies must be unique"
	assert all(sum(s["mor"] == m for s in SITUS) == (5 if m == 3 else 4) for m in range(1, 9)), "4 sample BPTs per MOR, MOR 3 five"
	daftar = {lipat_nama(t["nama"]) for t in alokasi.terdaftar()}
	# all five of MOR 3 are registered BPTs (PT SUMEDANG INDAH is on the list too), so none of them is also a map copy
	assert {s["kode"] for s in SITUS if lipat_nama(s["pf"]) in daftar} == {"SMD", "BGU", "APS", "AKU", "CMG"}, (
		"MOR 3's sample BPTs come from terdaftar.json"
	)
	assert all(0.2 <= s["bagian"] <= 1 and s["pf"] == s["company"] for s in SITUS)
	assert len({s["seed"] for s in SITUS}) == 33, "a seed per BPT, so no two show the same figures"

	tabung, retest, jejak = _buat_retest("PT Sumedang Indah", 2, 1450, 26)
	langkah = {}
	for j in jejak:
		langkah.setdefault(j["parent"], []).append((j["langkah"], j["status"], j["hasil"]))
	for r in retest:
		jalan = langkah[r["name"]]
		nomor = [k for k, _, _ in jalan]
		assert nomor == sorted(nomor) and nomor[0] == 1 and all(h for _, _, h in jalan), r["name"]
		assert not set(nomor) & rbs.TANPA[r["kelas"]], (r["name"], r["kelas"], nomor)
		assert (13 in nomor) == bool(r["jumlah_plat"]) or r["status"] == "Afkir", r["name"]
		assert not (r["alasan_afkir"] == "Bocor" and (r["p1"] or r["p2"])), (r["name"], "a Bocor afkir has uji tekan readings")
		if r["status"] == "Afkir":
			assert nomor[-1] == rbs.LANGKAH_AFKIR[r["alasan_afkir"]] and jalan[-1][1] == "Gagal", (r["name"], nomor)
			assert [s for _, s, _ in jalan].count("Gagal") == 1
		else:
			assert nomor[-1] == len(STATIONS) and {s for _, s, _ in jalan} == {"Lulus"}, r["name"]
			assert rbs.TOL_MIN <= round(r["berat_akhir"] * 1000) <= rbs.TOL_MAX and r["tebal_plat"] >= rbs.TEBAL_MIN
			assert r["kelas"] == "R1" or r["tebal_cat"] >= rbs.CAT_MIN
			assert bool(r["kode_stempel"]) == (r["kelas"] != "R2")
	assert all(r["kode_stempel"].endswith("-SMD") for r in retest if r["kode_stempel"]), "stamp carries the BPT's code"
	assert all(j["bukti"].startswith("IMG-SMD-") for j in jejak if j["bukti"])
	alasan = Counter(r["alasan_afkir"] for r in retest if r["alasan_afkir"])
	assert set(alasan) == set(rbs.LANGKAH_AFKIR), alasan  # every reject reason shows up in the sample
	assert len(tabung) == len(retest) and len(STATIONS) == max(SUMBER) == max(MENIT) == 18
	# Dasbor Proses' purging: about 10 % come in empty, the rest 0.02-0.8 kg, and station 3's trail row says how much
	assert all(0 <= r["gas_dibuang"] <= 0.8 for r in retest) and 0.03 < sum(not r["gas_dibuang"] for r in retest) / len(retest) < 0.2
	assert all(("kg dibuang" in h) == bool(r["gas_dibuang"]) for r in retest for k, _, h in langkah[r["name"]] if k == 3)
	assert sum(s[3] for s in STATIONS) == 17, "the twin's ST.ops total"
	# every sample value must pass the copy's page check, or the on-prem puller stops (tahap Berhenti) at it
	from bpt.replikasi.periksa import _SUDUT

	sudut = [
		(b.get("parent") or b["name"], k)
		for b in tabung + retest + jejak
		for k, v in b.items()
		if isinstance(v, str) and _SUDUT.search(v)
	]
	assert not sudut, f"'<' or '>' in sample values, which the copy refuses: {sudut[:5]}"
	assert any(TEBAL_AFKIR in j["hasil"] for j in jejak), "the Tebal Plat afkir text is in the sample"
	# Bengkel Baru (Abel 2026-11-06): the seed builds a BPT through the shared pasang_situs, and a seeded BPT is sample
	# data and active
	import inspect

	assert callable(globals().get("pasang_situs")) and "pasang_situs" in inspect.getsource(_seed_situs), (
		"_seed_situs must build the BPT through pasang_situs"
	)
	# only the Plant Floors of SITUS: a real bengkel (Bengkel page, `bpt_data_contoh` 0, maybe deactivated) on the
	# same site must not fail the seed's check
	semua = frappe.get_all(
		"Plant Floor",
		filters={"name": ("in", [s["pf"] for s in SITUS])},
		fields=["name", "bpt_data_contoh", "bpt_nonaktif"],
	)
	assert semua, "run bpt.setup.seed_demo first"
	assert all(p.bpt_data_contoh == 1 and p.bpt_nonaktif == 0 for p in semua), (
		"a seeded BPT is sample data and not deactivated", semua
	)
	return f"ok: {len(retest)} retests, afkir {dict(alasan)}, kelas {dict(Counter(r['kelas'] for r in retest))}"


# station 10's afkir trail text; bpt/patches/jejak_tanpa_sudut.py rewrote the old "< 1,905"
TEBAL_AFKIR = "di bawah 1,905"
PELANGGAN = "SPPBE Contoh (DATA CONTOH)"
# DATA CONTOH: opening stock in the gudang -> (item, qty)
STOK_AWAL = [
	("PLAT-50G", 20000), ("CAT", 2000), ("SEAL-TAPE", 5000), ("PASIR-BLAST", 8000), ("KATUP", 500),
	("SC-NOZZLE-BLAST", 10), ("SC-SEAL-HIDRO", 20), ("SC-ELEKTRODA-LAS", 25),
]


def _seed_do(pf: str, company: str, day, kirim):
	"""One DO, the next morning, for every cylinder that passed on `day`."""
	kode = frappe.get_all("Retest Tabung", filters={"plant_floor": pf, "tanggal": day, "status": "Lulus"}, pluck="tabung")
	dn = frappe.get_doc(
		{
			"doctype": "Delivery Note", "customer": PELANGGAN, "company": company, "set_posting_time": 1,
			"posting_date": kirim, "posting_time": "08:00:00",
			"items": [
				{"item_code": stok.TABUNG, "qty": len(kode), "rate": 0, "allow_zero_valuation_rate": 1,
				"warehouse": stok.gudang(company)}
			],
			"bpt_tabung": [{"tabung": k} for k in kode],
		}
	)
	dn.insert(ignore_permissions=True)
	dn.submit()


def _seed_stok(pf: str) -> str:
	"""Stock, DOs and downtime for the seeded days: every day before today is closed (stok.tutup_hari), every closed
	day but the last is shipped on one DO the next morning. Today stays open, as the daily scheduler would leave it.
	Once per plant: skipped when a closed day exists."""
	company = frappe.db.get_value("Plant Floor", pf, "company")
	stok.ensure_masters(company)
	if not frappe.db.exists("Customer", PELANGGAN):
		frappe.get_doc(
			{"doctype": "Customer", "customer_name": PELANGGAN, "customer_type": "Company", "customer_group": "Commercial",
			"territory": "Indonesia"}
		).insert(ignore_permissions=True)
	if frappe.db.exists("Stock Entry", {"company": company, "bpt_tanggal": ("is", "set")}):
		return "stock already seeded"
	today = getdate(nowdate())
	days = frappe.db.sql_list(
		"select distinct tanggal from `tabRetest Tabung` where plant_floor = %s and tanggal < %s order by tanggal", (pf, today)
	)
	if not days:
		return "no closed days to seed"
	# seeds from before the DO flow left passed cylinders Beredar
	beredar = frappe.db.sql_list(
		"select name from `tabTabung LPG` where status = 'Beredar' and do_terakhir is null and bpt_terakhir = %s", pf
	)
	for i in range(0, len(beredar), 5000):
		frappe.db.sql(
			"update `tabTabung LPG` set status = 'Siap Kirim' where name in %s", (tuple(beredar[i : i + 5000]),)
		)
	log.catat_banyak("Tabung LPG", beredar)
	# STOK_AWAL covers about 8,000 retests; scale it to the seeded days so the closing never runs out
	kali = max(1, -(-frappe.db.count("Retest Tabung", {"plant_floor": pf, "tanggal": ("<", today)}) // 8000))
	awal = [(i, q * kali) for i, q in STOK_AWAL]
	stok.entry(company, "Material Receipt", awal, tanggal=days[0] - timedelta(days=1), jam="07:00:00")
	for i, day in enumerate(days):  # in posting order, so nothing is back-dated and reposted
		if i:
			_seed_do(pf, company, days[i - 1], day)
		stok.tutup_hari(pf, day)
	sandblast = frappe.db.get_value("Workstation", {"plant_floor": pf, "bpt_stasiun": 9})
	for ws, day, jam, menit, alasan in (
		(sandblast, days[-1], 10, 45, "Machine malfunction"),
		(frappe.db.get_value("Workstation", {"plant_floor": pf, "bpt_stasiun": 13}), days[0], 13, 30, "Unplanned machine maintenance"),
	):
		mulai = datetime.combine(day, time(jam))
		frappe.get_doc(
			{"doctype": "Downtime Entry", "workstation": ws, "from_time": mulai, "to_time": mulai + timedelta(minutes=menit),
			"stop_reason": alasan, "remarks": "DATA CONTOH"}
		).insert(ignore_permissions=True)
	stok.entry(
		company, "Material Issue", [("SC-NOZZLE-BLAST", 1)], tanggal=days[-1], jam="11:00:00",
		bpt_workstation=sandblast,
	)
	return f"stock: {len(days)} days closed, {len(days) - 1} DOs"


def gas_contoh(name: str) -> float:
	"""Residual LPG evacuated at station 3, kg (DATA CONTOH), fixed per retest: ~10 % come in empty, 70 % with
	0,02-0,25 kg, 20 % with 0,25-0,8 kg."""
	rng = random.Random(name + ":gas")
	u = rng.random()
	return 0.0 if u < 0.10 else round(rng.uniform(0.02, 0.25) if u < 0.80 else rng.uniform(0.25, 0.8), 3)


def isi_proses_contoh() -> str:
	"""Fills the process figures the sample retests seeded before 2026-10-22 lack, for Laporan's Dasbor Proses (Jesse
	2026-10-22): gas dibuang, the job class (R1 ~25 %, else R3; R2 would change uji tekan and stamping), paint thickness
	on passed cylinders (48-85 µm; R1 is only screen-printed) and leak-test afkirs (~40 % of the Pengembangan afkirs
	become Bocor: they never reach uji tekan, their trail ends at the leak test; only records with no job class, the ones seeded
	before). Idempotent and fixed per retest name; only empty values are filled. The afkir totals and the cylinders' statuses don't change.
	`bench --site bpt.localhost execute bpt.setup.isi_proses_contoh`"""
	ubah, r1, bocor = {}, [], []
	for r in frappe.db.sql(
		"select name, status, alasan_afkir, kelas, gas_dibuang, tebal_cat from `tabRetest Tabung`", as_dict=True
	):
		u = {}
		if not r.gas_dibuang and (g := gas_contoh(r.name)):
			u["gas_dibuang"] = g
		kelas = r.kelas
		if not kelas:
			kelas = u["kelas"] = "R1" if random.Random(r.name + ":kelas").random() < 0.25 else "R3"
			if kelas == "R1":
				r1.append(r.name)
		if r.status == "Lulus" and not r.tebal_cat and kelas != "R1":
			u["tebal_cat"] = random.Random(r.name + ":cat").randint(48, 85)
		if r.alasan_afkir == "Pengembangan" and not r.kelas and random.Random(r.name + ":bocor").random() < 0.4:
			u.update(alasan_afkir="Bocor", bocor_awal=1, p1=0, p2=0, persen_pengembangan=0)
			bocor.append(r.name)
		if u:
			ubah[r.name] = u
	frappe.db.bulk_update("Retest Tabung", ubah, chunk_size=1000, update_modified=False)
	J = "Jejak Proses Tabung"
	for i in range(0, len(r1), 1000):   # R1 isn't blasted (rbs.TANPA): its trail loses the sandblast step
		frappe.db.delete(J, {"parenttype": "Retest Tabung", "parent": ("in", r1[i:i + 1000]), "stasiun": ("like", "Sandblast%")})
	for name in bocor:                  # the trail stops at the (first) leak test, which failed
		baris = frappe.get_all(J, filters={"parenttype": "Retest Tabung", "parent": name}, fields=["name", "idx", "stasiun"], order_by="idx")
		uji = next((b for b in baris if b.stasiun in ("Uji Kebocoran", "Leakage Test")), None)
		if not uji:
			continue
		frappe.db.set_value(J, uji.name, {"status": "Gagal", "hasil": f"{rbs.UJI_BOCOR} kg/cm² · bocor body → afkir"}, update_modified=False)
		lewat = [b.name for b in baris if b.idx > uji.idx]
		if lewat:
			frappe.db.delete(J, {"name": ("in", lewat)})
	# bulk_update and the trail edits skip doc_events: log every retest whose figures or trail changed (mode sumber)
	log.catat_banyak("Retest Tabung", list(ubah))
	frappe.db.commit()
	return f"{len(ubah)} retests filled: {len(r1)} set R1, {len(bocor)} Pengembangan afkirs made Bocor"


def _kg(g: int) -> str:
	return f"{g / 1000:.3f}".replace(".", ",")


def _hasil(k: int, r: dict, gagal: bool) -> str:
	"""The trail's result text per station, with the standard's numbers (rbs.py)."""
	if k == 2:
		return f"Kelas {r['kelas']} · seri terbaca · {_kg(r['awal'])} kg"
	if k == 3:
		return "Manometer 0 · " + (f"{_kg(r['gas'] * 1000)} kg dibuang" if r.get("gas") else "kosong")
	if k == 4:
		return f"{rbs.UJI_BOCOR} kg/cm² · " + ("bocor body → afkir" if gagal else "tanpa bocor")
	if k == 6:
		return f"{rbs.UJI_VALVE} kg/cm² · " + ("valve afkir, diganti baru" if r["valve"] else "rapat")
	if k == 8:
		exp = f"{rbs.persen_pengembangan(r['p1'], r['p2']):.1f}".replace(".", ",")
		uji = f"{str(rbs.UJI_TEKAN).replace('.', ',')} kg/cm² · {rbs.TAHAN_DETIK} dtk · P1 {r['p1']} / P2 {r['p2']} ({exp} %)"
		return uji + (" → afkir" if gagal else "")
	if k == 10:
		tebal = f"min {r['tebal']:.3f} mm".replace(".", ",")
		# words, not "<": the copy refuses "<" and ">" in every replicated value (replikasi/periksa.py), so a trail
		# text with one stopped the on-prem puller at the first afkir (Task 13's two-site run)
		return tebal + (f" {TEBAL_AFKIR} → afkir" if gagal else " (≥ 1,905)")
	if k == 12:
		return f"{_kg(r['g'])} kg → " + ("afkir" if gagal else f"jalur {rbs.jalur(r['g'], r['p1'], r['p2'])}")
	if k == 13:
		return f"{r['plat']} plat · {_kg(r['akhir'])} kg"
	if k == 14:
		return f"Masa uji s.d. {r['stempel'][:2]}/{r['stempel'][2:4]}"
	if k == 15:
		return ("Sablon" if r["kelas"] == "R1" else f"{r['cat']} µm · sablon") + " · neck ring merah"
	if k == 16:
		return f"{rbs.TORSI} Nm · seal tape"
	if k == 17:
		return f"{rbs.UJI_BOCOR} kg/cm² · tanpa bocor"
	if k == 18:
		return f"{_kg(r['akhir'])} kg" + (f" · cat {r['cat']} µm" if r["cat"] else "")
	return {1: "Diterima dari SPBE", 5: "Valve dilepas", 7: "Sesuai standar", 9: "Bersih",
		11: "Bersih"}[k]


def _bulk(doctype: str, rows: list[dict]):
	if rows:
		fields = list(rows[0])
		frappe.db.bulk_insert(doctype, fields, [[r[f] for f in fields] for r in rows], chunk_size=5000)
		log.catat_banyak(doctype, [r["name"] for r in rows])  # bulk_insert skips doc_events; children are ignored
