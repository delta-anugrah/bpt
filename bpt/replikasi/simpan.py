"""On-prem writer of the hybrid replication (design: docs/superpowers/specs/2026-10-23-bpt-onprem-cloud-design.md,
§6.3). Why this module exists:

The on-prem copy must hold the cloud's records exactly as they are, so `simpan` writes rows with parameterised SQL
and never builds a document. A controller or doc_event would double the side effects the cloud already ran:
`RetestTabung.after_insert` would bump `Tabung LPG.jumlah_retest` and the status a second time, and a Workstation
`on_update` would run `utils.workstation_changed` -> `catat_downtime` (a Downtime Entry the copy must not have)
and `peran.ubah`.
Only the tables and columns in `skema.REPLIKA`/`ANAK` are touched; `creation` and `modified` of the source are kept,
`owner` and `modified_by` become the local replication user. It does not commit (the caller owns the transaction, so
the cursor can move atomically with the rows) and does not validate (the puller does, P3).
"""

import frappe

from bpt.replikasi import log, skema

# Numeric columns are NOT NULL DEFAULT 0; a bare INSERT of None would fail (see setup._buat_retest).
ANGKA = ("Int", "Long Int", "Float", "Currency", "Percent", "Check")
POTONGAN = 500


def _tipe_angka(doctype: str) -> set[str]:
	return {f.fieldname for f in frappe.get_meta(doctype).fields if f.fieldtype in ANGKA}


def _nilai(baris: dict, k: str, angka: set[str]):
	v = baris.get(k)
	if k in ("docstatus", "idx"):
		return int(v or 0)
	if v is None and k in angka:
		return 0
	return v


def _upsert(
	doctype: str,
	baris: list[dict],
	tambahan: list[str],
	oleh: str,
	ekstra: dict | None = None,
	ganti_dulu=True,
):
	"""Insert-or-update `baris` into `tab<doctype>`. Columns come only from skema.kolom (backticked); values are
	always %s parameters. `ekstra` supplies the child link columns (parent, parenttype, parentfield)."""
	angka = _tipe_angka(doctype)
	kolom = list(skema.kolom(doctype)) + tambahan + ["owner", "modified_by"]
	daftar = ", ".join(f"`{k}`" for k in kolom)
	# Children use a plain INSERT: they were just deleted for their parent, so a name collision means the name
	# belongs to another parent and must fail rather than re-parent that row.
	ganti = ""
	if ganti_dulu:
		ganti = " on duplicate key update " + ", ".join(
			f"`{k}` = values(`{k}`)" for k in kolom if k != "name"
		)
	one = "(" + ", ".join(["%s"] * len(kolom)) + ")"
	for i in range(0, len(baris), POTONGAN):
		bagian = baris[i : i + POTONGAN]
		nilai = []
		for b in bagian:
			sumber = {**b, **(ekstra or {}), "owner": oleh, "modified_by": oleh}
			nilai.extend(_nilai(sumber, k, angka) for k in kolom)
		frappe.db.sql(
			f"insert into `tab{doctype}` ({daftar}) values {', '.join([one] * len(bagian))} {ganti}",
			nilai,
		)


def simpan(doctype: str, rekaman: list[dict], oleh: str) -> list[str]:
	"""Upsert parent rows (the shape `skema.baca` returns after JSON) and replace their children whole. Returns the
	names written. Keys outside `skema.kolom` are ignored."""
	if doctype not in skema.REPLIKA:
		frappe.throw(f"DocType {doctype} tidak direplikasi.", frappe.ValidationError)
	anak = skema.REPLIKA[doctype].get("anak", {})
	for r in rekaman:
		if not isinstance(r, dict) or not r.get("name") or not isinstance(r["name"], str):
			frappe.throw("Rekaman tanpa name.", frappe.ValidationError)
		for fieldname in anak:
			if not isinstance(r.get(fieldname), list):
				frappe.throw(f"Rekaman {r['name']} tanpa {fieldname}.", frappe.ValidationError)
			for a in r[fieldname]:
				if not isinstance(a, dict) or not a.get("name") or not isinstance(a["name"], str):
					frappe.throw("Baris anak tanpa name.", frappe.ValidationError)
	nama = [r["name"] for r in rekaman]
	if len(set(nama)) != len(nama):
		frappe.throw("Nama ganda dalam satu simpan.", frappe.ValidationError)
	# A field:<x> DocType also has a unique key on <x>; ON DUPLICATE KEY would overwrite another record's row.
	autoname = frappe.get_meta(doctype).autoname or ""
	if autoname.startswith("field:"):
		kunci = autoname[6:]
		for r in rekaman:
			if r["name"] != r.get(kunci):
				frappe.throw(f"Rekaman {r['name']}: name harus sama dengan {kunci}.", frappe.ValidationError)
	if not rekaman:
		return []

	_upsert(doctype, rekaman, [], oleh)
	for fieldname, dt_anak in anak.items():
		ada = rekaman
		# Whole replacement per parent: rows the cloud no longer has must go.
		frappe.db.sql(
			f"delete from `tab{dt_anak}` where parenttype = %s and parentfield = %s and parent in %s",
			(doctype, fieldname, [r["name"] for r in ada]),
		)
		baris = []
		for r in ada:
			for a in r[fieldname]:
				baris.append({**a, "parent": r["name"], "parenttype": doctype, "parentfield": fieldname})
		_upsert(dt_anak, baris, ["parent", "parenttype", "parentfield"], oleh, ganti_dulu=False)
	log.catat_banyak(doctype, nama)  # a no-op on a copy; on a source, imported old data is recorded too
	return nama


def _json(x):
	return frappe.parse_json(frappe.as_json(x))


def _check():
	"""Rolled back. Round trip, no side effects of controllers, whole child replacement, extra keys ignored."""
	OLEH = "cek-simpan@contoh.invalid"
	NAMA = "RTB-9999990"
	try:
		src = frappe.db.get_value("Retest Tabung", {"status": "Lulus"}, "name", order_by="name")
		assert src, "run bpt.setup.seed_demo first"
		asli = _json(skema.baca("Retest Tabung", [src]))[0]
		assert len(asli["jejak_proses"]) >= 2, f"{src} needs at least 2 Jejak Proses rows"
		assert not frappe.db.exists("Retest Tabung", NAMA), f"{NAMA} exists; remove it first"
		kirim = {**asli, "name": NAMA}
		kirim["jejak_proses"] = [{**a, "name": f"{NAMA}-{a['idx']:02d}"} for a in asli["jejak_proses"]]
		tabung = frappe.db.get_value(
			"Tabung LPG", asli["tabung"], ["jumlah_retest", "status", "modified"], as_dict=True
		)
		assert simpan("Retest Tabung", [kirim], OLEH) == [NAMA]

		# 1. round trip
		assert _json(skema.baca("Retest Tabung", [NAMA])) == [kirim], "round trip differs from what was sent"
		for dt, w in (("Retest Tabung", "name = %s"), ("Jejak Proses Tabung", "parent = %s")):
			for o, m in frappe.db.sql(f"select owner, modified_by from `tab{dt}` where {w}", (NAMA,)):
				assert o == OLEH and m == OLEH, f"{dt}: owner/modified_by must be {OLEH}"
		# 2. no retest side effects
		assert (
			frappe.db.get_value(
				"Tabung LPG", asli["tabung"], ["jumlah_retest", "status", "modified"], as_dict=True
			)
			== tabung
		), "simpan changed the Tabung LPG (a controller ran)"

		# 3. no workstation side effects (Downtime Entry is not replicated; its count only proves the hook did not run)
		ws = frappe.db.get_value(
			"Workstation", {"status": "Production", "plant_floor": ["is", "set"]}, "name", order_by="name"
		)
		assert ws, "run bpt.setup.seed_demo first (a Production Workstation)"
		w = _json(skema.baca("Workstation", [ws]))[0]
		hitung = lambda: (  # noqa: E731
			frappe.db.count("Downtime Entry"),
			frappe.db.count("User Permission"),
		)
		sebelum = hitung()
		w.update(status="Problem", bpt_mati_sejak=None)
		simpan("Workstation", [w], OLEH)
		row = frappe.db.get_value("Workstation", ws, ["status", "bpt_mati_sejak", "modified"], as_dict=True)
		assert row.status == "Problem" and row.bpt_mati_sejak is None, "Workstation was not saved as sent"
		assert _json(row.modified) == w["modified"], "modified must stay as sent"
		assert hitung() == sebelum, "simpan ran workstation hooks (Downtime Entry/User Permission changed)"

		# 4. whole child replacement
		kirim["jejak_proses"] = kirim["jejak_proses"][:2]
		simpan("Retest Tabung", [kirim], OLEH)
		n = frappe.db.count("Jejak Proses Tabung", {"parent": NAMA})
		assert n == 2, f"expected 2 child rows, got {n}"

		# 5. extra keys are ignored, owner is forced
		t = _json(skema.baca("Tabung LPG", [asli["tabung"]]))[0]
		do_lama = frappe.db.get_value("Tabung LPG", t["name"], "do_terakhir")
		simpan("Tabung LPG", [{**t, "do_terakhir": "DN-PALSU", "owner": "orang@luar.invalid"}], OLEH)
		assert frappe.db.get_value("Tabung LPG", t["name"], "do_terakhir") == do_lama, (
			"do_terakhir was written"
		)
		assert frappe.db.get_value("Tabung LPG", t["name"], "owner") == OLEH, "owner must be forced to oleh"

		# 6. None in a numeric column becomes 0
		simpan("Retest Tabung", [{**kirim, "jumlah_plat": None}], OLEH)
		v = frappe.db.get_value("Retest Tabung", NAMA, "jumlah_plat")
		assert v == 0, f"jumlah_plat None must be stored as 0, got {v!r}"

		# 8. a child name of another parent is never taken over
		lain = frappe.db.get_value(
			"Retest Tabung", {"name": ["!=", NAMA], "status": "Lulus"}, "name", order_by="name"
		)
		milik = frappe.db.get_value(
			"Jejak Proses Tabung", {"parent": lain}, ["name", "modified"], as_dict=True
		)
		assert milik, f"{lain} needs a Jejak Proses row"
		curi = {**kirim, "jejak_proses": [{**kirim["jejak_proses"][0], "name": milik.name}]}
		try:
			simpan("Retest Tabung", [curi], OLEH)
		except frappe.ValidationError:
			raise AssertionError("a stolen child name must fail at the DB, not as ValidationError") from None
		except Exception:
			pass
		else:
			raise AssertionError("a child name owned by another parent must be refused")
		frappe.db.rollback()
		assert frappe.db.get_value("Jejak Proses Tabung", milik.name, "parent") == lain, (
			"child was re-parented"
		)

		# 9. field:<x> DocTypes: name must equal the key field
		t1 = _json(skema.baca("Tabung LPG", [asli["tabung"]]))[0]
		t2 = frappe.db.get_value("Tabung LPG", {"name": ["!=", t1["name"]]}, "name", order_by="name")
		kode2 = frappe.db.get_value("Tabung LPG", t2, "tabung_code")
		for bad in ({**t1, "tabung_code": kode2}, {**t1, "name": "TBG-BARU-X"}):
			try:
				simpan("Tabung LPG", [bad], OLEH)
			except frappe.ValidationError:
				continue
			raise AssertionError("name != tabung_code must raise frappe.ValidationError")
		assert frappe.db.get_value("Tabung LPG", t2, "tabung_code") == kode2, (
			"another cylinder was overwritten"
		)

		# 7. refusals
		for dt, rek in (
			("User", [{"name": "Administrator"}]),
			("Jejak Proses Tabung", [{"name": "x"}]),
			("Retest Tabung", [{**kirim, "name": ""}]),
			("Retest Tabung", [{k: v for k, v in kirim.items() if k != "name"}]),
			("Retest Tabung", [kirim, kirim]),
			("Retest Tabung", [{k: v for k, v in kirim.items() if k != "jejak_proses"}]),
		):
			try:
				simpan(dt, rek, OLEH)
			except frappe.ValidationError:
				continue
			raise AssertionError(f"simpan({dt!r}, {rek!r:.60}) must raise frappe.ValidationError")
		print("ok")
	finally:
		frappe.db.rollback()
