"""DO per tabung: a Delivery Note lists the cylinders it ships (`bpt_tabung`, child Tabung Dikirim).

Only a cylinder that is Siap Kirim (passed its latest retest, not yet shipped) and in the warehouse (its day closed,
stok.tutup_hari) can go on a DO. Submit -> Beredar and `do_terakhir`; cancel -> back to Siap Kirim. A return DO takes
them back to Siap Kirim. Trail: Tabung LPG -> Retest Tabung -> Delivery Note."""

from collections import Counter

import frappe

from bpt import peran, stok
from bpt.replikasi import log
from bpt.stok import TABUNG


TANPA_ACUAN = ("against_sales_order", "so_detail", "against_sales_invoice", "si_detail", "against_pick_list")


def sebelum(doc, method=None):
	"""before_validate, ahead of ERPNext's validate: a return or an amendment only of a DO of the same company that the
	user reads. ERPNext's return checks named the other DO's customer and items in their errors, and Frappe checks no
	`amend` right on the server (leak hunt 2026-12-09)."""
	for f in ("return_against", "amended_from"):
		asal = doc.get(f)
		if asal and (
			frappe.db.get_value("Delivery Note", asal, "company") != doc.company
			or not peran.boleh("Delivery Note", "read", doc=asal)
		):
			frappe.throw(peran.TOLAK, frappe.PermissionError)
	# a BPT sells nothing: a row against a Sales Order, Invoice or Pick List pulls in a document of any company, whose
	# checks and messages name it
	if any(r.get(f) for r in doc.get("items") for f in TANPA_ACUAN):
		frappe.throw(peran.TOLAK, frappe.PermissionError)
	# stock is valued at zero (stok.py); a row made in the form lacked the flag, so every save showed ERPNext's
	# English "has zero rate but 'Allow Zero Valuation Rate' is not enabled" (demo 2026-12-09)
	for r in doc.get("items"):
		r.allow_zero_valuation_rate = 1
		if r.item_code == TABUNG and not r.warehouse and doc.company:  # its only gudang (`validate`); a row the
			r.warehouse = stok.gudang(doc.company)  # button added without Gudang Asal failed "Gudang diperlukan"
	_alamat(doc)


ALAMAT = (("customer_address", "Customer"), ("shipping_address_name", "Customer"), ("company_address", "Company"),
	("dispatch_address_name", "Company"))  # fmt: skip


def cek_pelanggan(doc, method=None):
	"""Customer validate: every customer but a sample names its company, or no BPT user would ever see it."""
	# a migrate from before v0.0.80: patch do_pelanggan_beragam makes customers before ensure_setup adds these fields,
	# and the old sample customers are marked afterwards (setup's backfill); local Docker stack 2026-12-10
	if not doc.meta.has_field("bpt_perusahaan"):
		return
	if not doc.bpt_perusahaan and not doc.bpt_data_contoh:
		frappe.throw("Isi Perusahaan (BPT) pelanggan ini.")


@frappe.whitelist()
def detail_pihak(**kwargs):
	"""Override of ERPNext's get_party_details (hooks.py). Its render_address checks Address read, which no BPT role
	has (Frappe's own Address rule would then show every address), so picking a customer with an address on a DO was
	refused (demo 2026-12-09). `peran.saring` marks the request once `_cek_do` passed its arguments (the party one the
	user reads, no address argument); only then is the check skipped. Called by its own name it is ERPNext's."""
	from erpnext.accounts.party import get_party_details

	args = frappe.get_newargs(get_party_details, kwargs)  # drops what Desk sends beside it and `ignore_permissions`
	if frappe.flags.pop("bpt_pihak_dicek", None):
		args["ignore_permissions"] = True
	return get_party_details(**args)


@frappe.whitelist(methods=["GET", "POST"])
def cek_tautan(doctype, docname, fields_to_fetch=None, query=None, filters=None, **kwargs):
	"""Override of Frappe's validate_link_and_fetch (hooks.py): the DO form checks the address `detail_pihak` set, and
	no BPT role reads Address. `peran.saring` marks the request once `_cek_alamat` passed that address (linked to a
	Customer or Company the user reads); then the answer is its name, nothing fetched. Anything else is Frappe's."""
	from frappe.client import validate_link_and_fetch

	if doctype == "Address" and docname and frappe.flags.pop("bpt_alamat_dicek", None) == docname:
		return {"name": docname}
	return validate_link_and_fetch(doctype, docname, fields_to_fetch, query, filters, **kwargs)


def _alamat(doc) -> None:
	"""ERPNext's validate renders the customer's addresses with an Address read check, and no BPT role reads Address
	(Frappe's own Address rule would then show every address), so a DO to a customer with an address never saved (demo
	2026-12-09). Each address on the DO must be linked to its own customer or company, the customer one the user
	reads; then ERPNext's validate runs without permission checks, and `validate` puts the flag back."""
	if doc.flags.ignore_permissions or doc.flags.ignore_validate:  # no ERPNext validate: nothing to lift, nothing to reset
		return
	if doc.customer and not peran.boleh("Customer", "read", doc=doc.customer):
		frappe.throw(peran.TOLAK, frappe.PermissionError)
	for f, dt in ALAMAT:
		nama = doc.get(f)
		if nama and not frappe.db.exists("Dynamic Link", {"parenttype": "Address", "parent": nama, "link_doctype": dt,
			"link_name": doc.customer if dt == "Customer" else doc.company}):  # fmt: skip
			frappe.throw(peran.TOLAK, frappe.PermissionError)
	doc.flags.ignore_permissions = doc.flags.bpt_alamat = True


def validate(doc, method=None):
	if doc.flags.pop("bpt_alamat", None):  # after ERPNext's validate (controller first, then doc_events)
		doc.flags.ignore_permissions = False
	kode = [r.tabung for r in doc.get("bpt_tabung")]
	baris = [i for i in doc.items if i.item_code == TABUNG]
	if not baris and not kode:
		return
	qty = abs(sum(i.qty for i in baris))  # a return has negative qty
	if qty != len(kode):
		frappe.throw(f"Jumlah {TABUNG} ({qty:g}) harus sama dengan jumlah tabung di daftar ({len(kode)}).")
	wh = stok.gudang(doc.company)
	if any(i.warehouse != wh for i in baris):
		frappe.throw(f"{TABUNG} dikirim dari (dan diretur ke) {wh}.")
	dobel = [k for k, n in Counter(kode).items() if n > 1]
	if dobel:
		frappe.throw(f"Tabung tercantum dua kali: {', '.join(sorted(dobel)[:10])}")
	tab = {
		t.name: t
		for t in frappe.get_all(
			"Tabung LPG", filters={"name": ("in", kode)}, fields=["name", "status", "do_terakhir", "retest_terakhir", "bpt_terakhir"]
		)
	}
	# a company ships only the cylinders its own BPTs retested (several BPT companies on one site, bpt/peran.py)
	milik = set(peran.bpt_dari(doc.company))
	# one message for a cylinder that doesn't exist and one of another company's BPT: no oracle of other BPTs' serials
	asing = [k for k in kode if k not in tab or tab[k].bpt_terakhir not in milik]
	if asing:
		frappe.throw(f"Tabung tidak ditemukan di BPT {doc.company}: {', '.join(asing[:10])}" + (" …" if len(asing) > 10 else ""))
	if doc.is_return:
		salah = [k for k in kode if not _di(tab.get(k), "Beredar", doc.return_against)]
		pesan = f"Tabung tidak dikirim dengan {doc.return_against}"
	else:
		tutup = stok.tutup_terakhir(doc.company)
		salah = [k for k in kode if not _di(tab.get(k), "Siap Kirim") or not tutup or tab[k].retest_terakhir > tutup]
		pesan = "Tabung belum Siap Kirim (atau harinya belum ditutup, jadi belum ada di gudang)"
	if salah:
		frappe.throw(f"{pesan}: {', '.join(salah[:10])}" + (" …" if len(salah) > 10 else ""))
	# latest retest per cylinder, one query
	retest = {}
	for name, tabung, berat in frappe.db.sql(
		"""select name, tabung, berat_akhir from `tabRetest Tabung` where tabung in %s order by waktu_baca""",
		(tuple(kode),),
	):
		retest[tabung] = (name, berat)
	for r in doc.bpt_tabung:
		r.retest, r.berat_akhir = retest.get(r.tabung, (None, 0))


def _di(t, status, do=None) -> bool:
	return bool(t) and t.status == status and (t.do_terakhir or None) == do


def on_submit(doc, method=None):
	if doc.is_return:  # back from the customer: shippable again
		_pindah(doc, ("Beredar", doc.return_against), ("Siap Kirim", None), wajib=True)
	elif doc.get("bpt_tabung"):
		_pindah(doc, ("Siap Kirim", None), ("Beredar", doc.name), wajib=True)
		doc.db_set({"per_billed": 100, "status": "Completed"})  # nothing to invoice: Pertamina's own cylinders
		# ERPNext's submit already put "To Bill" on the timeline (a Label comment, in the submitter's language)
		frappe.db.delete("Comment", {"reference_doctype": doc.doctype, "reference_name": doc.name,
			"comment_type": "Label", "content": ("in", ["To Bill", frappe._("To Bill")])})


def on_cancel(doc, method=None):
	# only the cylinders still in the state this DO left them; a newer retest or DO wins
	if doc.is_return:
		_pindah(doc, ("Siap Kirim", None), ("Beredar", doc.return_against))
	else:
		_pindah(doc, ("Beredar", doc.name), ("Siap Kirim", None))


def _pindah(doc, dari, ke, wajib=False):
	"""Move the DO's cylinders from state `dari` to `ke` (status, do_terakhir). Locked, so two DOs can't ship one."""
	kode = tuple(r.tabung for r in doc.get("bpt_tabung"))
	if not kode:
		return
	# only cylinders still at this company's BPTs, both directions: a return DO's cancel matches (Siap Kirim, no DO),
	# which a cylinder another company has since retested also is (retest._tulis takes Beredar cylinders)
	milik = tuple(peran.bpt_dari(doc.company))
	ada = (
		frappe.db.sql_list(
			"""select name from `tabTabung LPG` where name in %s and status = %s and ifnull(do_terakhir, '') = %s
			and bpt_terakhir in %s for update""",
			(kode, dari[0], dari[1] or "", milik),
		)
		if milik
		else []
	)
	if wajib and len(ada) != len(kode):
		frappe.throw(f"Status tabung berubah sejak DO dibuat: {', '.join(sorted(set(kode) - set(ada))[:10])}")
	if ada:
		# Bump modified/modified_by too: without it, replication sync and matching never see a DO's shipping or
		# its cancellation (design §15 item 1).
		frappe.db.sql(
			"""update `tabTabung LPG` set status = %s, do_terakhir = %s, modified = %s, modified_by = %s
			where name in %s""",
			(ke[0], ke[1], frappe.utils.now(), frappe.session.user, tuple(ada)),
		)
		log.catat_banyak("Tabung LPG", ada)


@frappe.whitelist()
def isi(qty: int, company: str) -> list[dict]:
	"""The `qty` oldest Siap Kirim cylinders of `company`'s BPTs whose day is closed (so they are in the warehouse),
	for the DO button."""
	frappe.has_permission("Tabung LPG", throw=True)
	if not frappe.db.exists("Company", company) or not peran.boleh("Company", "read", doc=company):
		frappe.throw("Perusahaan tidak bisa Anda lihat.", frappe.PermissionError)  # one answer: missing or another's
	tutup = stok.tutup_terakhir(company)
	pfs = peran.bpt_dari(company)
	if not tutup or not pfs:
		return []
	return frappe.get_all(
		"Tabung LPG",
		filters={"status": "Siap Kirim", "retest_terakhir": ("<=", tutup), "bpt_terakhir": ("in", pfs)},
		fields=["name as tabung"],
		order_by="retest_terakhir asc, name asc",
		limit=min(int(qty), 5000),
	)


def _cek_tanpa_contoh():
	"""A real bengkel (`bpt_data_contoh` 0) is not in the daily stock closing (Bengkel Baru, Abel 2026-11-06). Writes
	inside the caller's transaction; `_check` rolls it back."""
	pf = frappe.db.get_value("Plant Floor", peran.BPT | {"bpt_data_contoh": 1})
	assert pf, "run bpt.setup.seed_demo first"
	assert pf in stok.bpt_tutup(), "a sample BPT is closed daily"
	# a document save, not db.set_value: the change-log write scanner (log.tulis_tak_tercatat) flags the latter
	doc = frappe.get_doc("Plant Floor", pf)
	doc.bpt_data_contoh = 0
	doc.save(ignore_permissions=True)
	assert pf not in stok.bpt_tutup(), "a real bengkel must not be in the daily stock closing"


def _check():
	"""Self-check, rolled back: `bench --site bpt.localhost execute bpt.pengiriman._check` (after seed_demo)."""
	from frappe.utils import getdate, nowdate

	pf = frappe.db.get_value("Plant Floor", {"bpt_kode": "SMD"})
	company = frappe.db.get_value("Plant Floor", pf, "company")
	tutup = stok.tutup_terakhir(company)  # the last closed day: its passed cylinders are in the warehouse
	try:
		siap = frappe.get_all(
			"Tabung LPG", filters={"bpt_terakhir": pf, "retest_terakhir": tutup, "status": "Siap Kirim"}, pluck="name", limit=3
		)
		afkir = frappe.db.get_value("Tabung LPG", {"status": "Afkir", "bpt_terakhir": pf})
		assert len(siap) == 3 and afkir, "run bpt.setup.seed_demo first"

		hari_ini = frappe.db.get_value("Tabung LPG", {"status": "Siap Kirim", "retest_terakhir": nowdate(), "bpt_terakhir": pf})
		# another company's cylinder, in its warehouse and Siap Kirim: never on this company's DO
		asing = frappe.db.get_value(
			"Tabung LPG", {"status": "Siap Kirim", "retest_terakhir": ("<=", tutup), "bpt_terakhir": ("not in", peran.bpt_dari(company))}
		)
		def do(kode, qty=None, wh=stok.gudang(company)):
			return frappe.get_doc(
				{
					"doctype": "Delivery Note", "customer": frappe.db.get_value("Customer", {}), "company": company,
					"items": [{"item_code": TABUNG, "qty": len(kode) if qty is None else qty, "rate": 0,
						"warehouse": wh}],  # no allow_zero_valuation_rate: `sebelum` sets it, as for a form's row
					"bpt_tabung": [{"tabung": k} for k in kode],
				}
			)

		bad = [do(siap[:2] + siap[:1]), do([*siap[:2], afkir]), do(siap, qty=4), do([], qty=3),
			do(siap, wh=frappe.db.get_value("Warehouse", {"company": company, "is_group": 1}))]
		if hari_ini:
			bad.append(do([hari_ini]))  # passed today: not in the warehouse until the day is closed
		if asing:
			bad.append(do([asing]))
			assert asing not in [r["tabung"] for r in isi(5000, company)]
		for b in bad:
			try:
				b.insert(ignore_permissions=True)
				raise AssertionError(f"a bad DO was accepted: {[r.tabung for r in b.bpt_tabung]} qty {b.items[0].qty}")
			except frappe.ValidationError:
				frappe.clear_messages()
		assert hari_ini not in [r["tabung"] for r in isi(5000, company)]
		dn = do(siap, wh=None).insert(ignore_permissions=True)  # no warehouse: `sebelum` puts the gudang in
		assert dn.items[0].warehouse == stok.gudang(company) and dn.items[0].allow_zero_valuation_rate, dn.items[0]
		assert dn.bpt_tabung[0].retest and dn.bpt_tabung[0].berat_akhir, "retest and weight are filled in"
		sebelum = dict(
			frappe.get_all("Tabung LPG", filters={"name": ("in", siap)}, fields=["name", "modified"], as_list=True)
		)
		dn.submit()
		for name, modified, oleh in frappe.get_all(
			"Tabung LPG", filters={"name": ("in", siap)}, fields=["name", "modified", "modified_by"], as_list=True
		):
			assert modified > sebelum[name] and oleh == "Administrator", (
				"shipping must touch modified (design §15 item 1)"
			)
		assert frappe.db.get_value("Delivery Note", dn.name, "status") == "Completed"
		assert set(frappe.get_all("Tabung LPG", filters={"name": ("in", siap)}, pluck="do_terakhir")) == {dn.name}
		assert set(frappe.get_all("Tabung LPG", filters={"name": ("in", siap)}, pluck="status")) == {"Beredar"}
		try:  # a second DO for the same cylinders
			do(siap).insert(ignore_permissions=True)
			raise AssertionError("a shipped cylinder went on a second DO")
		except frappe.ValidationError:
			frappe.clear_messages()

		# return one cylinder: back to Siap Kirim; cancelling the return ships it again
		from erpnext.stock.doctype.delivery_note.delivery_note import make_sales_return

		ret = make_sales_return(dn.name)
		ret.items[0].qty = -2
		ret.bpt_tabung = ret.bpt_tabung[:2]
		ret.insert(ignore_permissions=True)
		ret.submit()
		assert frappe.db.get_value("Tabung LPG", siap[0], ["status", "do_terakhir"]) == ("Siap Kirim", None)
		# siap[1] leaves: shipped again and retested by another company (retest._tulis takes a Beredar
		# cylinder), so it is (Siap Kirim, no DO) at that BPT. Cancelling the return must not pull it back
		lain = frappe.db.get_value(
			"Plant Floor", peran.BPT | {"company": ("!=", company)}, "name"
		)
		assert lain, "a second company's BPT is needed: run bpt.setup.seed_demo"
		t = frappe.get_doc("Tabung LPG", siap[1])
		t.bpt_terakhir = lain
		t.save(ignore_permissions=True)
		ret.cancel()
		assert frappe.db.get_value("Tabung LPG", siap[0], ["status", "do_terakhir"]) == ("Beredar", dn.name)
		assert frappe.db.get_value("Tabung LPG", siap[1], ["status", "do_terakhir", "bpt_terakhir"]) == (
			"Siap Kirim",
			None,
			lain,
		), "a return DO's cancel took back another company's cylinder"

		# a cylinder retested after shipping keeps its new state when the old DO is cancelled
		frappe.db.set_value("Tabung LPG", siap[2], {"status": "Afkir"}, update_modified=False)
		dn.reload()
		dn.cancel()
		assert set(frappe.get_all("Tabung LPG", filters={"name": ("in", siap[:2])}, pluck="status")) == {"Siap Kirim"}
		assert frappe.db.get_value("Tabung LPG", siap[1], "bpt_terakhir") == lain
		assert not any(frappe.get_all("Tabung LPG", filters={"name": ("in", siap[:2])}, pluck="do_terakhir"))
		assert frappe.db.get_value("Tabung LPG", siap[2], "status") == "Afkir"
		frappe.db.set_value("Tabung LPG", siap[2], {"status": "Siap Kirim", "do_terakhir": None}, update_modified=False)

		# downtime writes itself from the station status
		ws = frappe.get_doc("Workstation", {"plant_floor": pf, "bpt_stasiun": 6})
		n = frappe.db.count("Downtime Entry", {"workstation": ws.name})
		ws.status = "Problem"
		ws.save(ignore_permissions=True)
		assert frappe.db.get_value("Workstation", ws.name, "bpt_mati_sejak")
		ws = frappe.get_doc("Workstation", ws.name)
		ws.status = "Production"
		ws.save(ignore_permissions=True)
		assert frappe.db.count("Downtime Entry", {"workstation": ws.name}) == n + 1
		assert not frappe.db.get_value("Workstation", ws.name, "bpt_mati_sejak")

		# a closed day stays closed; stock equals the retests minus the DOs; no GL anywhere
		jumlah = frappe.db.count("Stock Entry", {"bpt_tanggal": ("is", "set")})
		assert stok.tutup_hari(pf, tutup).endswith("sudah ditutup")
		assert getdate(tutup) not in stok.hari_terbuka(pf)  # the scheduler's catch-up skips closed days
		assert frappe.db.count("Stock Entry", {"bpt_tanggal": ("is", "set")}) == jumlah
		closed = "tanggal <= %s and plant_floor = %s"
		lulus = frappe.db.sql(f"select count(*) from `tabRetest Tabung` where {closed} and status = 'Lulus'", (tutup, pf))[0][0]
		afk = frappe.db.sql(f"select count(*) from `tabRetest Tabung` where {closed} and status = 'Afkir'", (tutup, pf))[0][0]
		dikirim = frappe.db.sql(
			"select coalesce(sum(total_qty), 0) from `tabDelivery Note` where docstatus = 1 and company = %s", company
		)[0][0]
		di_gudang = frappe.db.get_value("Bin", {"item_code": TABUNG, "warehouse": stok.gudang(company)}, "actual_qty")
		assert di_gudang == lulus + afk - dikirim, (di_gudang, lulus, afk, dikirim)  # afkir stays on site
		assert frappe.db.count("Warehouse", {"company": company, "is_group": 0}) == 1, "one BPT, one gudang"
		assert not frappe.db.count("GL Entry"), "stock and DOs post no GL"
		_cek_tanpa_contoh()
	finally:
		frappe.db.rollback()
	return "ok"
