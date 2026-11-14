"""Site PCs (PC Mesin, PC SPBE): a PC at a bengkel or a SPBE plant that reports to the cloud, integrasi-lokasi plan
Phase 2. A PC is one row of the DocType Perangkat Lokasi: its kind, its BPT, its machine account, its certificate
fingerprint and what it last reported. Identity is made in the cloud, never on the PC: our team adds a row on the
Bengkel page, the cloud makes the one-time activation code and, when the PC sends a key request (CSR), signs its
certificate (master plan, Architecture); the PC's private key never leaves it. Contract:
`docs/superpowers/specs/2026-11-14-kontrak-perangkat-v1.md`. The rows are not replicated (`skema` lists neither the
DocType nor a field of it): the on-prem copy never sees a PC, and a row changes only through this module, which sets
`frappe.flags.bpt_perangkat` (the DocType's controller refuses every other save or delete).

Phase 1 shipped the three entry points as stubs so the device host's method table (`perangkat_gerbang.METODE`,
nginx's `location =` list, `render.py periksa`) names real functions; each refuses until Phase 2 fills it in. Reached
only through `mesin.<domain>`: layer 0 (`perangkat_gerbang.saring`) refuses every other door."""

import frappe

BELUM = "Belum tersedia."
PERAN_SPBE = "Gate SPBE"  # the role of a SPBE PC's account (token only, no Desk), like Mesin BPT for a machine PC
JENIS = {"Mesin": "Mesin BPT", "SPBE": "Gate SPBE"}  # PC kind -> the role of its account
STATUS = ("Menunggu aktivasi", "Aktif", "Dicabut")
DOCTYPE = "Perangkat Lokasi"

# fieldname -> (fieldtype, attributes the check asserts); layout fields (Section/Column Break) are not listed
_BIDANG = {
	"jenis": ("Select", {"options": "\nSPBE\nMesin", "reqd": 1}),
	"plant_floor": ("Link", {"options": "Plant Floor", "reqd": 1}),
	"user": ("Link", {"options": "User", "read_only": 1}),
	"status": ("Select", {"options": "\nMenunggu aktivasi\nAktif\nDicabut"}),
	"kode_hash": ("Data", {"length": 64, "hidden": 1, "read_only": 1}),
	"kode_berlaku_sampai": ("Datetime", {"read_only": 1}),
	"sidik": ("Data", {"length": 64, "read_only": 1}),
	"sidik_lama": ("Data", {"length": 64, "read_only": 1}),
	"sidik_lama_sampai": ("Datetime", {"read_only": 1}),
	"sertifikat_sampai": ("Datetime", {"read_only": 1}),
	"terakhir_lapor": ("Datetime", {"read_only": 1}),
	"antrian": ("Int", {"read_only": 1}),
	"tertua": ("Datetime", {"read_only": 1}),
	"karantina": ("Int", {"read_only": 1}),
	"karantina_dialarm": ("Int", {"hidden": 1, "read_only": 1}),
	"versi_agen": ("Data", {"length": 20, "read_only": 1}),
}
_HAK = (
	*("create", "write", "delete", "submit", "cancel", "amend"),
	*("report", "export", "import", "share", "print", "email"),
)


def pastikan() -> None:
	"""Called by `setup.ensure_setup`: create the role Gate SPBE (no Desk). Idempotent; never grants a permission."""
	if not frappe.db.exists("Role", PERAN_SPBE):
		frappe.get_doc({"doctype": "Role", "role_name": PERAN_SPBE, "desk_access": 0}).insert(
			ignore_permissions=True
		)


@frappe.whitelist(allow_guest=True, methods=["POST"])
def aktivasi(kode=None, csr=None, versi_agen=None, **kwargs):
	frappe.throw(BELUM)


@frappe.whitelist(methods=["POST"])
def lapor(antrian=None, tertua=None, versi_agen=None, **kwargs):
	frappe.throw(BELUM)


@frappe.whitelist(methods=["POST"])
def perpanjang(csr=None, **kwargs):
	frappe.throw(BELUM)


def _check() -> str:
	"""The DocType, its role and its fence, as the code expects them. Read only, except the fence part, which
	inserts one row and rolls back. Run: bench --site bpt.localhost execute bpt.perangkat._check"""
	from frappe.utils import cint

	from bpt.replikasi import skema

	perbaiki = "run bench --site bpt.localhost migrate"
	assert (JENIS, STATUS, PERAN_SPBE) == (
		{"Mesin": "Mesin BPT", "SPBE": "Gate SPBE"},
		("Menunggu aktivasi", "Aktif", "Dicabut"),
		"Gate SPBE",
	), "perangkat.JENIS, STATUS or PERAN_SPBE changed: the contract and the agent mirror them"

	# meta
	assert frappe.db.exists("DocType", DOCTYPE), f"no DocType {DOCTYPE}: {perbaiki}"
	meta = frappe.get_meta(DOCTYPE)
	assert meta.autoname == "PL-.#####", f"autoname {meta.autoname!r}: {perbaiki}"
	assert not cint(meta.issingle) and not cint(meta.istable), f"{DOCTYPE} is single or a table"
	assert cint(meta.in_create) == 1, f"{DOCTYPE} must be in_create (no New button): {perbaiki}"

	# fields: exactly these, in this order, every data field no_copy
	data = [f for f in meta.fields if f.fieldtype not in ("Section Break", "Column Break")]
	assert [f.fieldname for f in data] == list(_BIDANG), (
		f"fields {[f.fieldname for f in data]}: {perbaiki}"
	)
	for f in data:
		jenis, atribut = _BIDANG[f.fieldname]
		assert f.fieldtype == jenis, f"{f.fieldname} is {f.fieldtype}, want {jenis}: {perbaiki}"
		assert cint(f.no_copy) == 1, f"{f.fieldname} must be no_copy: {perbaiki}"
		for kunci, nilai in atribut.items():
			sekarang = cint(f.get(kunci)) if isinstance(nilai, int) else f.get(kunci)
			assert sekarang == nilai, f"{f.fieldname}.{kunci} is {sekarang!r}, want {nilai!r}: {perbaiki}"

	# permissions: one row, System Manager reads, nothing else
	izin = frappe.get_all("DocPerm", filters={"parent": DOCTYPE}, fields=["*"])
	assert len(izin) == 1 and izin[0].role == "System Manager" and cint(izin[0].read) == 1, (
		f"DocPerm rows {[(i.role, i.read) for i in izin]}: {perbaiki}"
	)
	assert all(cint(izin[0].get(h)) == 0 for h in _HAK), f"System Manager has more than read: {perbaiki}"
	assert not frappe.get_all("Custom DocPerm", filters={"parent": DOCTYPE}), f"a Custom DocPerm on {DOCTYPE}"

	# not sent: skema is the only fence between a record and the wire
	assert DOCTYPE not in skema.REPLIKA and DOCTYPE not in skema.ANAK, f"{DOCTYPE} is in skema"
	try:
		skema.kolom(DOCTYPE)
	except frappe.ValidationError:
		pass
	else:
		raise AssertionError(f"skema.kolom({DOCTYPE!r}) must refuse an unlisted DocType")

	# the role
	peran = frappe.db.get_value("Role", PERAN_SPBE, ["desk_access", "two_factor_auth"], as_dict=True)
	assert peran, f"no Role {PERAN_SPBE}: {perbaiki}"
	assert cint(peran.desk_access) == 0 and cint(peran.two_factor_auth) == 0, f"Role {PERAN_SPBE}: {peran}"

	# the fence: nothing saves or deletes a row without the flag, Administrator included
	pf = frappe.db.get_value("Plant Floor", {}, "name")
	assert pf, "no Plant Floor: run bpt.setup.seed_demo first"
	asal = frappe.flags.bpt_perangkat
	try:
		frappe.flags.bpt_perangkat = None
		doc = frappe.get_doc({"doctype": DOCTYPE, "jenis": "Mesin", "plant_floor": pf})
		_harus_ditolak(lambda: doc.insert(ignore_permissions=True), "insert")
		frappe.flags.bpt_perangkat = True
		doc = frappe.get_doc({"doctype": DOCTYPE, "jenis": "Mesin", "plant_floor": pf}).insert(
			ignore_permissions=True
		)
		frappe.flags.bpt_perangkat = None
		doc.status = "Aktif"
		_harus_ditolak(doc.save, "save")
		_harus_ditolak(lambda: frappe.delete_doc(DOCTYPE, doc.name, ignore_permissions=True), "delete")
		assert frappe.db.exists(DOCTYPE, doc.name), "a refused delete removed the row"
	finally:
		frappe.flags.bpt_perangkat = asal
		frappe.db.rollback()
	return "ok"


def _harus_ditolak(fungsi, apa: str) -> None:
	try:
		fungsi()
	except frappe.PermissionError as e:
		assert "hanya diubah oleh sistem" in str(e), f"{apa}: another refusal text: {e}"
	else:
		raise AssertionError(f"{apa} of a Perangkat Lokasi without the flag must be refused: run migrate")
