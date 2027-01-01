"""The allowlist of what the cloud site may copy to an on-prem site (design: docs/superpowers/specs/
2026-10-23-bpt-onprem-cloud-design.md, §5). Why this module exists:

`REPLIKA` is the single source of truth for both sides of the replication: the cloud `tarik` endpoint builds its SQL
from it and the on-prem writer (`simpan.py`) accepts only the columns it lists. Frappe's permlevel does not apply to
raw SQL, so this table is the ONLY fence between a record and the wire. Whatever is not listed is not sent. Queries
name their columns from `kolom()` (backticked) and pass values as `%s` parameters; there is no `select *`.

Adding a field to a replicated DocType (or an ERPNext/custom field appearing on the site) makes `_check` fail until
the field is classified here: `field` (sent) or `tidak` (deliberately not sent). When unsure, choose `tidak`.
"""

import frappe

# Sent for every DocType, parent and child.
STANDAR = ("name", "creation", "modified", "docstatus", "idx")

# Ordered by dependency (a record's links exist before the record). "tidak" lists the meta fields deliberately not sent.
REPLIKA = {
	"Workstation Type": {
		"field": ("workstation_type", "description"),
		"tidak": ("hour_rate", "workstation_costs"),
	},
	"Plant Floor": {
		"field": (
			"floor_name",
			"company",
			"bpt_kode",
			"bpt_jenis",  # BPT or SPBE (Jesse 2026-10-30): the copy's BPT screens (peran.BPT) must not take an SPBE for a BPT
			"bpt_kota",
			"bpt_wilayah",
			"bpt_target_harian",
			"bpt_operator_keliling",
			"bpt_data_contoh",
			"bpt_lintang",
			"bpt_bujur",
			"bpt_mor",
			"bpt_nonaktif",
		),
		"tidak": ("warehouse",),
	},
	"Workstation": {
		"field": (
			"workstation_name",
			"workstation_type",
			"plant_floor",
			"status",
			"production_capacity",
			"bpt_stasiun",
			"bpt_kunci",  # the station's role: the copy's twin places records by it (Jesse 2026-10-29)
			"bpt_jumlah_operator",
			"bpt_mati_sejak",
		),
		# description is free text and total_working_hours is working time; BPT Live uses neither.
		"tidak": (
			"description",
			"hour_rate",
			"working_hours",
			"holiday_list",
			"on_status_image",
			"off_status_image",
			"warehouse",
			"total_working_hours",
			"disabled",
			"workstation_costs",
		),
	},
	"Tabung LPG": {
		"field": (
			"tabung_code",
			"kode_pabrikan",
			"no_seri",
			"tahun_pembuatan",
			"berat_tertulis",
			"status",
			"retest_terakhir",
			"bpt_terakhir",
			"retest_berikutnya",
			"jumlah_retest",
		),
		"tidak": ("do_terakhir",),
	},
	"Retest Tabung": {
		"field": (
			"tabung",
			"plant_floor",
			"waktu_baca",
			"tanggal",
			"retest_ke",
			"kelas",
			"status",
			"alasan_afkir",
			"jalur_pas",
			"source",
			"gas_dibuang",
			"bocor_awal",
			"valve_diganti",
			"p1",
			"p2",
			"persen_pengembangan",
			"tebal_plat",
			"berat_tertulis",
			"berat_aktual",
			"jumlah_plat",
			"berat_akhir",
			"kode_stempel",
			"stempel_terbaca",
			"tebal_cat",
			"torsi_valve",
			"kamera_status",
			"kamera_no_seri",
			"kamera_produksi",
			"kamera_cocok",
		),
		"anak": {"jejak_proses": "Jejak Proses Tabung"},
		# the machine's idempotency key is cloud-side bookkeeping; the copy gets the retests, not the key.
		# shortcut: foto_kamera stays on the cloud (the copy would get a URL to a file it lacks) until photo
		# replication (plan kamera-stasiun-12 task D) is built. kamera_yakin is nexio's own confidence: internal, never
		# shown to Pertamina (Abel 2026-11-17, docs/superpowers/specs/2026-11-17-baca-manual-kamera-design.md)
		# foto_sidik (the PC's announced photo hashes, kontrak-retest-v1) is the photo door's bookkeeping: the photos
		# themselves stay on the cloud for now (plan C4)
		"tidak": ("id_mesin", "foto_kamera", "kamera_yakin", "foto_sidik"),
	},
	# SPBE Gate data (Phase 4; contract kontrak-spbe-v1.md): the SPBE, then its data. `seq` is the PC's sync
	# bookkeeping, not data: never sent
	# daftar_tablet (design 2026-12-22): the cloud's switch for its PC, not data the copy shows
	"SPBE": {"field": ("kode", "nama_spbe", "mor", "kota", "plant_floor"), "tidak": ("daftar_tablet",)},
	"Perusahaan SPBE": {
		"field": ("spbe", "mor", "created_at", "updated_at", "deleted_at", "code", "nama", "kind", "status"),
		"tidak": ("seq", "dibagi_mor"),  # dibagi_mor: the PCs' sharing mark (design 2026-12-22), not data
	},
	"Kendaraan SPBE": {
		"field": (
			*("spbe", "created_at", "updated_at", "deleted_at", "plate_display", "plate_key", "type", "company_id"),
			*("capacity_kg", "capacity_cylinders", "kir_valid_until", "status", "company_code", "company_name"),
			"mor",
		),
		"tidak": ("seq", "dibagi_mor"),
	},
	"Awak SPBE": {
		"field": (
			*("spbe", "created_at", "updated_at", "deleted_at", "code", "role", "company_id"),
			*("license_valid_until", "status", "consent_at", "company_code", "company_name"),
			*("mor", "nama", "vehicle_id", "plate"),
		),
		"tidak": ("seq", "dibagi_mor", "wajah_di"),
	},
	"Dokumen SPBE": {
		"field": (
			*("spbe", "created_at", "updated_at", "deleted_at", "type", "number", "company_id", "vehicle_id"),
			*("qty", "uom", "product", "valid_from", "valid_to", "status", "erp_ref"),
			*("company_code", "company_name", "plate"),
			*("sumber", "dibuat_oleh", "alasan", "cek_cloud", "bentrok_dengan", "alasan_batal", "diubah_di_gate"),
		),
		"tidak": ("seq", "nomor_kunci", "belum_lengkap", "baris_excel"),
	},
	"Kunjungan SPBE": {
		"field": (
			*("spbe", "created_at", "updated_at", "deleted_at", "flow", "vehicle_id", "crew_id", "document_id"),
			*("in_attempt_id", "out_attempt_id", "gate_in_at", "gate_out_at", "state", "penanda", "plate"),
			*("vehicle_type", "company_code", "company_name", "document_type", "document_number", "crew_code"),
			"driver_name",
			# the SOP gate flow (2026-12-17 design): BAST, Kepala Regu, counts, GI, the Manager's approval
			*("bast_number", "bast_at", "bast_kg", "bast_manual", "bast_by_name", "verified_by_name", "verified_at"),
			*("cylinders_in", "cylinders_out", "gi_number", "approver_code", "approver_name", "substitute"),
			*("substitute_reason", "other_mor", "manual"),
			"simulasi",  # SPBE Live's "Simulasi truk" (bpt/spbe_live.py): the copy must tell it from a real visit
		),
		"anak": {"langkah": "Langkah Kunjungan"},
		# the gate CCTV photos stay on the cloud, like the weighing camera's (spec 2026-12-21-spbe-foto-gate-twin)
		"tidak": ("seq", "foto_masuk", "foto_keluar"),
	},
	"Transaksi SPBE": {
		"field": (
			*("spbe", "created_at", "updated_at", "deleted_at", "visit_id", "kind", "document_id"),
			*("qty", "qty_document", "variance", "uom", "posted_to_erp_at", "erp_ref", "plate", "document_number"),
		),
		"tidak": ("seq",),
	},
	"Override SPBE": {
		"field": (
			*("spbe", "created_at", "updated_at", "deleted_at", "attempt_id", "user_id", "hold_code"),
			*("action", "reason", "lane_code", "plate", "user_code"),
		),
		"tidak": ("seq",),
	},
	"Ketidaksesuaian SPBE": {
		"field": (
			*("spbe", "created_at", "updated_at", "deleted_at", "visit_id", "check_code", "gate", "reported_to"),
			*("decision", "decided_by_code", "decided_by_name", "decided_at", "reason"),
		),
		"tidak": ("seq",),
	},
	"Event Palang SPBE": {
		"field": (
			*("spbe", "created_at", "updated_at", "deleted_at", "gate", "action", "basis", "at", "visit_id"),
			*("user_code", "user_name"),
		),
		"tidak": ("seq",),
	},
}
ANAK = {
	"Jejak Proses Tabung": {
		# asal and alasan_manual (jalur retest spec 9): who gave a station's values, sent to the copy
		"field": ("langkah", "stasiun", "waktu", "sumber", "hasil", "status", "bukti", "asal", "alasan_manual"),
		"tidak": (),
	},
	"Langkah Kunjungan": {
		"field": (
			*("jenis", "id_sumber", "created_at", "updated_at", "deleted_at", "user_id", "user_code", "phase"),
			*("level_pct", "pressure_kgcm2", "temp_c", "source", "ts", "samples"),
		),
		"tidak": ("seq",),
	},
}
# Keys that must never appear in any kolom(): personal data (owner, modified_by), Frappe's social columns, stock links, costs.
TERLARANG = (
	"owner",
	"modified_by",
	"_comments",
	"_assign",
	"_liked_by",
	"_user_tags",
	"_seen",
	"do_terakhir",
	"warehouse",
	"hour_rate",
	"workstation_costs",
	"operator",
)


def kolom(doctype: str) -> tuple[str, ...]:
	"""STANDAR plus the sent fields of a parent or child DocType."""
	spek = REPLIKA.get(doctype) or ANAK.get(doctype)
	if not spek:
		frappe.throw(f"DocType {doctype} tidak direplikasi.", frappe.ValidationError)
	return STANDAR + tuple(spek["field"])


def tautan(doctype: str) -> list[tuple[str, str]]:
	"""(fieldname, target DocType) of the sent Link fields of `doctype` that point at a replicated DocType: the links
	the copy checks after a page (`salinan._cek_link`) and the cloud closes a page over (`sumber._lengkapi`). Company
	is not replicated, so a link to it is never one."""
	meta = frappe.get_meta(doctype)
	hasil = []
	for fn in kolom(doctype):
		f = meta.get_field(fn)
		if f and f.fieldtype == "Link" and f.options in REPLIKA:
			hasil.append((fn, f.options))
	return hasil


def _pilih(doctype: str, where: str) -> str:
	# Column names come only from the REPLIKA/ANAK tables (backticked); values always go through %s.
	return f"select {', '.join(f'`{k}`' for k in kolom(doctype))} from `tab{doctype}` where {where}"


def baca(doctype: str, nama: list[str]) -> list[dict]:
	"""Current state of the named parent documents, ordered by name, children nested under their fieldname ordered by
	idx. Missing names are skipped. Values are raw DB values; JSON serialisation is the caller's job."""
	if doctype not in REPLIKA:
		frappe.throw(f"DocType {doctype} tidak direplikasi.", frappe.ValidationError)
	nama = list(nama)
	if not nama:
		return []
	induk = frappe.db.sql(_pilih(doctype, "name in %s order by name"), (nama,), as_dict=True)
	for fieldname, dt_anak in REPLIKA[doctype].get("anak", {}).items():
		anak = frappe.db.sql(
			_pilih(dt_anak, "parenttype = %s and parentfield = %s and parent in %s").replace(
				" from ", ", `parent` from ", 1
			)
			+ " order by parent, idx",
			(doctype, fieldname, [d["name"] for d in induk] or [""]),
			as_dict=True,
		)
		per_induk: dict[str, list[dict]] = {}
		for baris in anak:
			per_induk.setdefault(baris.pop("parent"), []).append(baris)
		for d in induk:
			d[fieldname] = per_induk.get(d["name"], [])
	return induk


TIPE_TEKS = ("Data", "Link", "Select", "Small Text", "Text", "Long Text", "Text Editor", "Code")


def sudut_tersimpan() -> list[tuple[str, str, int]]:
	"""Read only: (DocType, field, rows) for every sent text column (name included) of REPLIKA/ANAK whose stored
	values hold "<" or ">". The copy's `periksa` refuses such a value and stops pulling, so a site that will become
	(or is) the cloud must have none (Task 13: the seed's old "< 1,905" trail text)."""
	hasil = []
	for dt in (*REPLIKA, *ANAK):
		tipe = {f.fieldname: f.fieldtype for f in frappe.get_meta(dt).fields}
		for k in kolom(dt):
			if k == "name" or tipe.get(k) in TIPE_TEKS:
				n = frappe.db.sql(f"select count(*) from `tab{dt}` where `{k}` regexp '[<>]'")[0][0]
				if n:
					hasil.append((dt, k, n))
	return hasil


def _check(kosong=False):
	"""Read-only. Every meta field is classified, nothing forbidden is exposed, and `baca` returns exactly `kolom`.
	`kosong` (first-time server setup, `tools/pasang_server.sh`): a site with no Retest Tabung yet skips the `baca`
	round trip instead of failing; everything else still runs."""
	from frappe.model import display_fieldtypes

	for dt, spek in {**REPLIKA, **ANAK}.items():
		meta = frappe.get_meta(dt)
		kolom_meta = {f.fieldname: f for f in meta.fields}
		anak = spek.get("anak", {})
		for f in spek["field"]:
			assert f in kolom_meta, f"{dt}.{f} in skema.REPLIKA is not a field of the DocType"
		assert not set(spek["field"]) & set(spek["tidak"]), f"{dt}: field and tidak overlap"
		for f in meta.fields:
			if f.fieldtype in display_fieldtypes:
				continue
			assert f.fieldname in spek["field"] or f.fieldname in anak or f.fieldname in spek["tidak"], (
				f"classify {dt}.{f.fieldname} in skema.REPLIKA (field or tidak)"
			)
		for nama, dt_anak in anak.items():
			assert nama in kolom_meta and kolom_meta[nama].fieldtype == "Table", (
				f"{dt}.{nama} is not a Table field"
			)
			assert kolom_meta[nama].options == dt_anak and dt_anak in ANAK, (
				f"{dt}.{nama} must point at an ANAK DocType"
			)
		assert not set(TERLARANG) & set(kolom(dt)), f"{dt}: kolom() exposes a forbidden key"

	# Downtime Entry is not replicated (design rev 3 §5): the on-prem copy has no downtime screen.
	assert "Downtime Entry" not in REPLIKA, "Downtime Entry must not be in REPLIKA"
	# the cloud's tablet switch never reaches the copy: an older copy needs no upgrade with it (design 2026-12-22)
	assert "daftar_tablet" in REPLIKA["SPBE"]["tidak"] and "daftar_tablet" not in kolom("SPBE"), "SPBE.daftar_tablet must be tidak"
	for dt in ("Perusahaan SPBE", "Kendaraan SPBE", "Awak SPBE"):
		assert "dibagi_mor" in REPLIKA[dt]["tidak"] and "dibagi_mor" not in kolom(dt), f"{dt}.dibagi_mor must be tidak"
	from bpt.replikasi import konfig_uji, log

	with konfig_uji(bpt_mode="sumber"):
		assert not log._aktif("Downtime Entry"), "the change log must not log Downtime Entry"

	nama = frappe.db.get_value("Retest Tabung", {}, "name", order_by="name")
	assert nama or kosong, "run bpt.setup.seed_demo first"
	if nama:
		hasil = baca("Retest Tabung", [nama])
		assert len(hasil) == 1, "baca returned the wrong number of documents"
		r = hasil[0]
		assert set(r) == set(kolom("Retest Tabung")) | {"jejak_proses"}, (
			f"keys differ: {set(r) ^ set(kolom('Retest Tabung'))}"
		)
		assert r["jejak_proses"], f"{nama} has no Jejak Proses rows to check"
		for baris in r["jejak_proses"]:
			assert set(baris) == set(kolom("Jejak Proses Tabung")), "child keys differ from kolom()"
		idx = [b["idx"] for b in r["jejak_proses"]]
		assert idx == sorted(idx), "child rows are not in idx order"
		assert r["tanggal"] == frappe.db.get_value("Retest Tabung", nama, "tanggal"), (
			"tanggal differs from the DB"
		)
	else:
		print("baca: dilewati, belum ada Retest Tabung")
	assert baca("Retest Tabung", ["RTB-TIDAK-ADA"]) == [], "a missing name must be skipped"
	sudut = sudut_tersimpan()
	assert not sudut, (
		f"stored replicated values with '<' or '>' (the copy refuses them): {sudut}; "
		"migrate runs bpt.patches.jejak_tanpa_sudut for the old seed text, fix any other value by hand on the cloud"
	)
	for dt in ("User", "Jejak Proses Tabung"):
		try:
			baca(dt, [nama or "RTB-TIDAK-ADA"])
		except frappe.ValidationError:
			continue
		raise AssertionError(f"baca({dt!r}) must raise frappe.ValidationError")
	print("ok")
