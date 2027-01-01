app_name = "bpt"
app_title = "PERTA PAS"
app_publisher = "Jesse Samuel"
app_description = "Bengkel Pemeliharaan Tabung: LPG cylinder retest records and the BPT Live digital twin"
app_email = "jessewidjaja@gmail.com"
app_license = "unlicensed"

required_apps = ["erpnext"]

# Asisten PERTA PAS: the floating read-only AI assistant on every Desk page (bpt/asisten.py).
# brand: the PERTA PAS whitelabel (bpt/brand.py, setup._ensure_brand) and the shadcn/ui theme on Desk and /login.
# blokir: what BPT doesn't use is unreachable (bpt/blokir.py)
# fiori_spbe: the SPBE screens in the look of SAP Fiori Horizon, as in Pertamina's mySAP (body.bpt-fiori only)
app_include_js = ["warna.bundle.js", "asisten.bundle.js", "brand.bundle.js", "blokir.bundle.js", "fiori_spbe.bundle.js", "unduh.bundle.js", "ikon_tombol.bundle.js", "panduan.bundle.js", "tanggal.bundle.js"]
app_include_css = ["bpt_theme.bundle.css", "panduan.bundle.css", "tanggal.bundle.css"] + [
	f"fiori_{b}.bundle.css" for b in ("dasar", "shell", "dokumen", "master", "kendaraan", "laporan", "cctv", "developer", "kejadian", "pantau")
]
web_include_css = "bpt_theme.bundle.css"
# /login: the OTP step in Indonesian and the first sign-in's QR on the copy (replikasi.akun._qr_login)
web_include_js = "bpt_login.bundle.js"
# /login: the app version under the card (bpt/versi.py); Desk's user menus get it from boot (brand.bundle.js)
update_website_context = "bpt.versi.di_login"
extend_bootinfo = ["bpt.brand.extend_bootinfo", "bpt.blokir.boot", "bpt.peran.boot"]
welcome_email = "bpt.brand.welcome_email"

# Custom fields on Plant Floor / Workstation, workstation types and read access for BPT users.
# Runs on install and on every migrate, so a site where bpt was installed earlier picks up changes.
after_install = "bpt.setup.ensure_setup"
after_migrate = "bpt.setup.ensure_setup"

# MariaDB 11.6+ snapshot isolation makes Frappe's read-then-update patterns fail as "Deadlock Occurred".
# utils.assets_segar: a rebuild's new bundle names reach Desk at once, not after 10 minutes of unstyled pages
# brand.bahasa_tamu: guests get Indonesian, not their browser's language
# peran.saring: no request parameter switches a user's BPT scope off (bpt/peran.py)
# tembolok.pasang: Frappe redis_cache answered None when another request stored the key mid-call (bpt/tembolok.py)
# replikasi.sumber.saring_gerbang: layer 0 of the replication gate, before the user is known: a gate request runs
# exactly its path's method with no session (no `cmd` or `sid` field; nginx can't see a body)
# perangkat_gerbang.saring: layer 0 of the device host perangkat.<domain>: exactly its four paths, the gate secret, no cmd/sid, a certificate except for aktivasi
before_request = [
	"bpt.tembolok.pasang",
	"bpt.replikasi.sumber.saring_gerbang",
	"bpt.perangkat_gerbang.saring",
	"bpt.utils.relax_snapshot_isolation",
	"bpt.utils.assets_segar",
	"bpt.brand.bahasa_tamu",
	"bpt.blokir.tolak",
	"bpt.replikasi.akun.tolak_sesi",
	"bpt.peran.saring",
]
# A sign-in of a user holding a role this server's mode forbids makes no session (bpt/replikasi/akun.py, §7.1)
on_session_creation = ["bpt.replikasi.akun.cek_login"]
# first line of LoginManager.login(), before should_run_2fa: installs Administrator's OTP on a copy in a fresh worker
# (.claude/rules/replikasi.md). relax_snapshot_isolation: Frappe signs in inside init_request, before before_request,
# so two sign-ins of one account at once (a shared demo login) failed the second with "Deadlock Occurred" (MariaDB
# 11.6+ error 1020 on tabUser's last_login; load test 2026-11-19)
before_login = ["bpt.utils.relax_snapshot_isolation", "bpt.replikasi.akun.pasang_2fa"]
# Alokasi Tabung's scope (bpt/alokasi.py): Frappe's User Permission filter lets rows with no plant_floor through.
# Downtime Entry's by its site (bpt/peran.py): through its Workstation alone, a user with no station yet read every one
# Surat Perintah Kerja follows the same scope, minus operators (bpt/spk.py); its `boleh` is also the PDF's download fence
# File: Frappe lists every File attached to a readable DocType; an SPK's only for who may read that SPK (spk.kondisi_berkas)
# SPBE gate data (bpt/peran.py, SPBE_DATA; DocType "SPBE", not the SPBE Plant Floor): Pertamina every SPBE, a
# Pertamina MOR user its MOR's; keep the list in step
_SPBE_DATA = (
	*("Perusahaan SPBE", "Kendaraan SPBE", "Awak SPBE", "Dokumen SPBE"),
	*("Kunjungan SPBE", "Transaksi SPBE", "Override SPBE", "Ketidaksesuaian SPBE", "Event Palang SPBE"),
	# SPBE_LAIN: scoped by its own `spbe`, read under Data Kendaraan
	*("Mutasi Stok SPBE", "Kejadian Gate SPBE"),
)
# Setelan Akses (bpt/akses.py): every DocType a feature reads (akses._FITUR_DT; keep in step, akses._check asserts it)
# gets "1=0" / a refusal when the user's switch is off: Paket Max's own DocPerms are never projected from the switches.
# ANDed with the scope hooks below (Frappe joins a list's conditions with "and"; any falsy has_permission answer
# refuses)
_AKSES = (
	"Retest Tabung", "Tabung LPG", "Workstation", "Workstation Type", "Downtime Entry",
	"Stock Entry", "Item", "Warehouse", "Bin", "Stock Ledger Entry", "Stock Settings", "Delivery Note", "Customer",
	"Alokasi Tabung", "Surat Perintah Kerja", "SPBE", *_SPBE_DATA,
)  # fmt: skip
_KONDISI = {
	"Alokasi Tabung": "bpt.alokasi.kondisi",
	"Surat Perintah Kerja": "bpt.spk.kondisi",
	"Downtime Entry": "bpt.peran.kondisi_downtime",
	"Customer": "bpt.peran.kondisi_pelanggan",
	# AND the user's own BPTs, so MariaDB uses the BPT index (Frappe's OR on an empty link kept it off; peran.kondisi_situs)
	"Retest Tabung": "bpt.peran.kondisi_situs",
	"Tabung LPG": "bpt.peran.kondisi_situs",
	"SPBE": "bpt.peran.kondisi_spbe",
	**{dt: "bpt.peran.kondisi_data_spbe" for dt in _SPBE_DATA},
}
permission_query_conditions = {
	**{dt: [*([_KONDISI[dt]] if dt in _KONDISI else []), "bpt.akses.kondisi"] for dt in _AKSES},
	# both ANDed with Frappe's own: an SPK's file only for who reads that SPK, a Retest Tabung's (the station 12 camera's
	# photo) only for who reads that retest (leak hunt 2026-11-15: Frappe checks the attached doctype only)
	# and a gate CCTV photo (Kunjungan SPBE's foto_masuk/foto_keluar,
	# Kejadian Gate SPBE's foto_cctv/foto_plat) only under the CCTV Gate rule (bpt/cctv.py)
	"File": ["bpt.spk.kondisi_berkas", "bpt.kamera.kondisi_file", "bpt.cctv.kondisi_foto"],
	# a child list (parent_doctype given) is gated by the parent's read only, with no row condition of its own
	"Langkah Kunjungan": "bpt.peran.kondisi_langkah",
	# RFID tags by MOR (peran.MASTER_MOR): System Manager's DocPerm only, the scope a second layer
	"Tag RFID SPBE": "bpt.peran.kondisi_data_spbe",
}
_BOLEH = {
	# a write judged on the stored record, not the values sent (peran.tersimpan; leak hunt 2026-12-09)
	"Workstation": "bpt.peran.tersimpan",
	"Delivery Note": "bpt.peran.tersimpan",
	"Alokasi Tabung": "bpt.alokasi.boleh",
	"Surat Perintah Kerja": "bpt.spk.boleh",
	"Downtime Entry": "bpt.peran.boleh_downtime",
	"Customer": "bpt.peran.boleh_pelanggan",
	**{dt: "bpt.peran.boleh_spbe" for dt in ("SPBE", *_SPBE_DATA)},
}
# Langkah Kunjungan's entry is a second layer Frappe does not call today: a child row is judged by its parent visit
# (has_child_permission; a row loaded on its own gets its parent from utils.muat_induk)
has_permission = {
	**{dt: [*([_BOLEH[dt]] if dt in _BOLEH else []), "bpt.akses.boleh_doc"] for dt in _AKSES},
	"Langkah Kunjungan": "bpt.peran.boleh_spbe",
	"Tag RFID SPBE": "bpt.peran.boleh_spbe",
	# a gate CCTV photo: the CCTV Gate rule, not the visit's read (an SPBE's owner reads its visits, their photos only with `cctv` on)
	"File": "bpt.cctv.boleh_foto",
	**{dt: "bpt.peran.boleh_alamat" for dt in ("Address", "Contact")},
	# the menus: Frappe's DocPerm lets any Desk user rewrite them for everyone (leak hunt 2026-12-25)
	**{dt: "bpt.blokir.boleh_menu" for dt in ("Workspace", "Workspace Sidebar", "Desktop Icon")},
}
override_whitelisted_methods = {
	# "Show Links" without the records of blocked modules (bpt/blokir.py)
	"frappe.desk.form.linked_with.get": "bpt.blokir.terhubung",
	# a Link field or filter on a doctype the user may not read gets no options instead of a 403 dialog
	"frappe.desk.search.search_link": "bpt.blokir.cari_tautan",
	# Beranda without the shortcuts to the doctypes a copy shuts (stock, DOs): their count call is refused by the gate
	"frappe.desk.desktop.get_desktop_page": "bpt.blokir.beranda",
	# a gate visit's form without its CCTV photos' File rows for who may not see them (cctv.boleh_lihat)
	"frappe.desk.form.load.getdoc": "bpt.spbe.form_muat",
	"frappe.desk.form.load.get_docinfo": "bpt.spbe.form_info",
	# the DO form's customer details: its addresses without ERPNext's Address read check, once saring checked the call
	"erpnext.accounts.party.get_party_details": "bpt.pengiriman.detail_pihak",
	"frappe.client.validate_link_and_fetch": "bpt.pengiriman.cek_tautan",
	# the scope (bpt/peran.py): a report chart from the user's own rows; ERPNext endpoints with no permission check
	"frappe.desk.query_report.run": "bpt.peran.laporan",
	"erpnext.manufacturing.doctype.plant_floor.plant_floor.get_stock_summary": "bpt.peran.stok_lantai",
	"erpnext.stock.get_item_details.get_bin_details": "bpt.peran.stok_bin",
	"erpnext.manufacturing.doctype.workstation.workstation.get_workstations": "bpt.peran.stasiun_lantai",
	# the global search bar finds only records the user may read (Frappe checks the doctype, not the record)
	"frappe.utils.global_search.search": "bpt.peran.cari_global",
	# every PDF through WeasyPrint (bpt/cetak.py): wkhtmltopdf isn't installed and Frappe's Chrome gets stuck
	"frappe.utils.print_format.download_pdf": "bpt.cetak.pdf",
	"frappe.utils.print_format.download_multi_pdf": "bpt.cetak.pdf_banyak",
	"frappe.utils.print_format.download_multi_pdf_async": "bpt.cetak.pdf_banyak_latar",
	"frappe.utils.print_format.report_to_pdf": "bpt.cetak.laporan",
	"frappe.utils.pdf.is_wkhtmltopdf_valid": "bpt.cetak.pdf_siap",
	# Frappe's forgot-password and reset-key/old-password change, refused wherever 2FA is required (cloud,
	# copy, unknown mode: leak-hunt N1); standalone calls Frappe's own (bpt/replikasi/akun.py)
	"frappe.core.doctype.user.user.reset_password": "bpt.replikasi.akun.lupa_sandi",
	"frappe.core.doctype.user.user.update_password": "bpt.replikasi.akun.perbarui_sandi",
}
# print views and other non-Desk pages ask for /favicon.ico
website_redirects = [{"source": "/favicon.ico", "target": "/assets/bpt/images/perta-pas-mark.svg"}]
# a DO's print and portal page follow Desk permissions, not ERPNext's "any DO of a customer you can read"
has_website_permission = {"Delivery Note": "bpt.peran.dn_web"}
before_job = ["bpt.tembolok.pasang", "bpt.utils.relax_snapshot_isolation"]

# A before_request hook runs before validate_auth sets the user, so peran.saring sees an API-key/bearer request as
# Guest and skips the scope. auth_hooks run inside validate_auth, after the user is known: refuse token auth for
# anyone but admins (bpt.replikasi.auth, design §15 items 9-10).
auth_hooks = ["bpt.replikasi.auth.saring_token"]

# File.on_trash removes the file on disk before any doc_events hook runs, and a rollback does not bring it back:
# the copy's read-only fence (replikasi/kunci.py) goes first
override_doctype_class = {"File": "bpt.replikasi.kunci.BerkasKunci"}

# The twin listens on its Plant Floor's realtime room; ERPNext's own event only fires on a status change.
# peran.ubah keeps owners' and operators' User Permissions in step with new or moved stations and BPTs.
doc_events = {
	# the change log of the hybrid split (bpt/replikasi/log.py): REPLIKA doctypes only, mode sumber only.
	# on_change also fires on insert and doc.db_set; after_delete also when on_trash is skipped
	# the copy's read-only fence (bpt/replikasi/kunci.py): refuses a write to a replicated DocType in mode salinan.
	# before_rename also refuses a merge of a replicated record outside mode tunggal (log.tolak_gabung)
	"*": {
		"before_insert": "bpt.replikasi.kunci.tolak_tulis",
		"before_validate": "bpt.replikasi.kunci.tolak_tulis",
		"validate": "bpt.replikasi.kunci.tolak_tulis",
		"on_update": "bpt.replikasi.kunci.tolak_tulis",
		"on_trash": "bpt.replikasi.kunci.tolak_tulis",
		"before_rename": ["bpt.replikasi.kunci.tolak_tulis", "bpt.replikasi.log.tolak_gabung"],
		"on_change": "bpt.replikasi.log.catat_doc",
		"after_delete": "bpt.replikasi.log.catat_doc",
		"after_rename": "bpt.replikasi.log.catat_doc",
	},
	"Workstation": {
		# no HTML in the name: BPT Live draws it into innerHTML (§15 item 7). Both paths: validate (save) and
		# before_rename (rename skips validate, and Frappe's validate_name blocks only < and >)
		"validate": "bpt.utils.nama_aman",
		"before_rename": "bpt.utils.nama_aman",
		"on_update": ["bpt.utils.workstation_changed", "bpt.peran.ubah"],
		"after_rename": "bpt.utils.workstation_changed",
		"on_trash": "bpt.utils.workstation_changed",
	},
	"Plant Floor": {
		# jaga_mor_spbe: an SPBE site with a gate row keeps its MOR (the gate row's `mor` is required)
		"validate": ["bpt.utils.nama_aman", "bpt.peran.jaga_mor_spbe"],
		# jaga_gabung_spbe: no merge of an SPBE site with a gate row (the merge moves the gate row by SQL)
		"before_rename": ["bpt.utils.nama_aman", "bpt.peran.jaga_gabung_spbe"],
		"on_update": ["bpt.utils.plant_floor_changed", "bpt.peran.ubah"],
		# a BPT deleted, or renamed onto a freed name, must not inherit the cached figures of the old one (bpt/ingatan.py)
		"after_rename": "bpt.utils.plant_floor_changed",
		"on_trash": "bpt.utils.plant_floor_changed",
	},
	"Workstation Type": {"validate": "bpt.utils.nama_aman", "before_rename": "bpt.utils.nama_aman"},
	# validate: an owner-created account keeps every scope permission inside its company (peran.jaga_izin)
	# (on_update too: `ignore_validate` skips validate)
	"User Permission": {
		"validate": "bpt.peran.jaga_izin",
		# ubah on on_update (insert and every save, K2), after jaga_izin's refusal
		"on_update": ["bpt.peran.jaga_izin", "bpt.peran.ubah"],
		# a Company permission removed in Desk re-scopes its user, once the row is gone
		"after_delete": "bpt.peran.ubah",
	},
	# a Pertamina MOR user's region (User.bpt_mor); validate: no role of the other mode (replikasi/akun.py)
	# (on_update too: `ignore_validate` skips validate)
	# onload/before_validate/on_update (pengguna): mode tunggal's "Pengguna Baru" form, one BPT role and its scope
	"User": {
		"onload": "bpt.pengguna.isi",
		"before_validate": "bpt.pengguna.sebelum",
		"validate": "bpt.replikasi.akun.cek_user",
		"on_update": ["bpt.replikasi.akun.cek_user", "bpt.peran.ubah", "bpt.pengguna.sesudah"],
	},
	"Has Role": {
		"before_insert": "bpt.replikasi.akun.cek_peran_baru",
		"validate": "bpt.replikasi.akun.cek_peran_baru",
	},
	"Company": {
		"on_update": "bpt.peran.ubah"
	},  # its package (bpt_paket): owners and operators gain or lose Paket Max
	# on the cloud the copy owns the figures (§6.6): only the replication push changes them (on_update too:
	# `ignore_validate` skips validate)
	# spk.ikut_alokasi: an SPK's plant_floor and mor follow its row (a System Manager may change them on the form)
	"Alokasi Tabung": {
		"validate": "bpt.alokasi.cek_tulis",
		"on_update": ["bpt.alokasi.cek_tulis", "bpt.spk.ikut_alokasi"],
	},
	# the copy owns SPKs: on the cloud only the push writes one; outside tunggal nobody deletes one (bpt/spk.py)
	"Surat Perintah Kerja": {
		"validate": "bpt.spk.cek_tulis",
		"on_update": "bpt.spk.cek_tulis",
		"on_trash": "bpt.spk.cek_tulis",
	},
	# a File attached to an SPK: refused on the cloud, and a saved SPK's PDF stays (on_trash: kunci.BerkasKunci)
	"File": {
		"before_insert": "bpt.spk.jaga_berkas",
		"before_validate": "bpt.spk.jaga_berkas",
		"validate": "bpt.spk.jaga_berkas",
		"on_update": "bpt.spk.jaga_berkas",
	},
	# a customer belongs to one company (peran.kondisi_pelanggan), or is a sample
	"Customer": {"validate": "bpt.pengiriman.cek_pelanggan"},
	# DO per tabung (bpt/pengiriman.py)
	"Delivery Note": {
		# before ERPNext's validate, whose return checks name another company's DO's customer and items
		"before_validate": "bpt.pengiriman.sebelum",
		"validate": "bpt.pengiriman.validate",
		"on_submit": "bpt.pengiriman.on_submit",
		"on_cancel": "bpt.pengiriman.on_cancel",
	},
}
doctype_js = {
	"Delivery Note": "public/js/delivery_note.js",
	"Customer": "public/js/customer.js",
	"Plant Floor": "public/js/plant_floor.js",
	"Alokasi Tabung": "public/js/alokasi_tabung.js",
	"Stock Entry": "public/js/stock_entry.js",
	"User": "public/js/user.js",
	"Surat Perintah Kerja": "public/js/surat_perintah_kerja.js",
	"SPBE": "public/js/spbe.js",
	"Event Palang SPBE": "public/js/event_palang.js",
}
doctype_list_js = {
	"Warehouse": "public/js/warehouse_list.js",
	"Customer": "public/js/customer.js",
	"Surat Perintah Kerja": "public/js/surat_perintah_kerja_list.js",
	"User": "public/js/user_list.js",
	"Retest Tabung": "public/js/retest_tabung_list.js",
	"Tabung LPG": "public/js/tabung_lpg_list.js",
	"Perangkat Lokasi": "public/js/perangkat_lokasi_list.js",
	"Baca Kamera": "public/js/baca_kamera_list.js",
	"Event Palang SPBE": "public/js/event_palang.js",
}

# Close yesterday's stock: cylinders in, lulus/afkir, consumables used (bpt/stok.py). Every minute the on-prem
# copy pulls from the cloud (bpt/replikasi/salinan.py); daily and weekly it reconciles with it on
# the long queue (bpt/replikasi/cocok.py). Both are no-ops unless bpt_mode is salinan
scheduler_events = {
	"daily": ["bpt.stok.tutup_kemarin", "bpt.replikasi.log.bersihkan"],
	"daily_long": ["bpt.replikasi.cocok.malam", "bpt.kejadian.bersihkan", "bpt.wajah_gagal.bersihkan"],
	"weekly_long": ["bpt.replikasi.cocok.penuh"],
	"cron": {
		"* * * * *": [
			"bpt.replikasi.salinan.putaran_terjadwal",
			"bpt.retest_demo.jalan",
			"bpt.spbe_demo.jalan",
			"bpt.spbe_live.tutup_simulasi",
			# the camera's second reader: enqueues `jaga` (reminders, BATAS) (bpt/baca_manual.py; no-op unless configured)
			"bpt.baca_manual.tutup",
		],
		# its spot checks (a few an hour) and the daily recap to the team's Telegram group
		"0 * * * *": ["bpt.baca_manual.acak"],
		"0 7 * * *": ["bpt.baca_manual.rekap"],
		# site PCs that went quiet or pile up: a bell alarm for the System Managers, cloud only (bpt/perangkat.py)
		"*/5 * * * *": ["bpt.perangkat.alarm"],
	},
}
