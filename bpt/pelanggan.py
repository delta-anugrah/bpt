"""Tambah Pelanggan (Abel 2026-12-27): a BPT's owner and operator on Paket Max register and correct their own company's
customers. Paket Max still has no write right on Customer: these two methods are the only way in, and they decide the
company themselves. A customer is deactivated, never deleted. The record's ID is random (`PLG-…`), the name is only a
field: a typo is corrected in place, and ERPNext's own naming ("… - 1") would tell one PT that another has that name.
Our team keeps using the Customer form. UI: public/js/customer.js."""

import re

import frappe

from bpt import akses, api, peran
from bpt.replikasi import salinan_atau_asing

PER_JAM = 30  # saves an hour per user, new and corrected together
NEGARA = "Indonesia"
HP = re.compile(r"\+?[0-9][0-9 ()\-]{5,18}")
KIRI = ("customer_name", "bpt_perusahaan", "bpt_data_contoh", "disabled", "customer_primary_contact", "customer_primary_address")


def _perusahaan() -> list[str]:
	"""The guard, first line of every method: the companies whose customers the caller may write, each with a BPT."""
	akses.wajib("kirim")
	roles = set(frappe.get_roles())
	pt = peran._pt_saya(frappe.session.user)
	if salinan_atau_asing() or pt is None or peran.MAX not in roles or not roles & {peran.PEMILIK, peran.OPERATOR}:
		frappe.throw(akses.TOLAK, frappe.PermissionError)
	bpt = api.bpt_terlihat()
	punya = frappe.get_all("Plant Floor", filters={"name": ("in", bpt or [""])}, pluck="company", distinct=True)
	hasil = sorted(pt & set(punya))
	if not hasil:
		frappe.throw(peran.TOLAK, frappe.PermissionError)
	return hasil


def _milik(pelanggan, pt: list[str]):
	"""The stored customer, only when it is one of `pt`'s: one answer for missing, foreign and sample."""
	c = frappe.db.get_value("Customer", pelanggan, KIRI, as_dict=True) if isinstance(pelanggan, str) and pelanggan else None
	if not c or c.bpt_data_contoh or c.bpt_perusahaan not in pt:
		frappe.throw(peran.TOLAK, frappe.PermissionError)
	return c


def _sendiri(dt: str, nama: str | None, pelanggan: str):
	"""The customer's own Contact or Address, or None. One our team shares with another record (two companies' customers)
	is never changed from here: this customer only leaves it, or saving its new Address would switch off the shared
	one's primary and shipping marks (Frappe's validate_preferred_address)."""
	saya = {"parenttype": dt, "link_doctype": "Customer", "link_name": pelanggan}
	for n in frappe.get_all("Dynamic Link", saya, pluck="parent"):
		if frappe.db.count("Dynamic Link", {"parenttype": dt, "parent": n}) > 1:
			frappe.db.delete("Dynamic Link", {**saya, "parent": n})
			frappe.clear_document_cache(dt, n)
	return frappe.get_doc(dt, nama) if nama and frappe.db.exists("Dynamic Link", {**saya, "parent": nama}) else None


@frappe.whitelist(methods=["POST"])
def data(pelanggan=None) -> dict:
	"""What the dialog needs: the caller's companies and, for a correction, the customer's present values."""
	pt = _perusahaan()
	if not pelanggan:
		return {"perusahaan": pt}
	c = _milik(pelanggan, pt)
	a = frappe.db.get_value("Address", c.customer_primary_address, ["address_line1", "address_line2", "city"], as_dict=True) or {}
	return {
		"perusahaan": pt, "nama": c.customer_name, "aktif": int(not c.disabled),
		"hp": frappe.db.get_value("Contact", c.customer_primary_contact, "mobile_no") or "",
		"alamat": " ".join(filter(None, (a.get("address_line1"), a.get("address_line2")))), "kota": a.get("city") or "",
	}  # fmt: skip


@frappe.whitelist(methods=["POST"])
def simpan(nama, hp="", alamat="", kota="", aktif=1, perusahaan=None, pelanggan=None) -> dict:
	"""A new customer, or with `pelanggan` a correction of an own one (its company never changes). Old DOs keep the
	name and address they were sent with."""
	from bpt.bengkel import lipat_nama
	from bpt.dokumen_spbe import RUMUS, _teks

	pt = _perusahaan()
	lama = _milik(pelanggan, pt) if pelanggan else None
	if lama:
		perusahaan = lama.bpt_perusahaan
	elif not perusahaan and len(pt) == 1:
		perusahaan = pt[0]
	elif not perusahaan:
		frappe.throw("Pilih perusahaannya dulu.")
	elif perusahaan not in pt:
		frappe.throw(peran.TOLAK, frappe.PermissionError)
	nama = _teks("Nama pelanggan", nama, 3, 100)
	hp = _teks("No. HP", hp or "", 0, 20)
	if hp and not HP.fullmatch(hp):
		frappe.throw("No. HP tidak valid. Contoh: 0812 3456 7890.")
	alamat = _teks("Alamat", alamat or "", 0, 200)
	kota = _teks("Kota/Kabupaten", kota or "", 0, 100)
	if any(x.startswith(RUMUS) for x in (nama, alamat, kota)):  # a formula once the list is exported to Excel
		frappe.throw("Nama, alamat dan kota tidak boleh diawali tanda =, +, - atau @.")
	if bool(alamat) != bool(kota):
		frappe.throw("Alamat dan Kota/Kabupaten diisi dua-duanya, atau kosongkan dua-duanya.")
	if str(aktif) not in ("0", "1"):
		frappe.throw("Status aktif tidak valid.")

	# per user (frappe's rate_limit keys by IP: one office's users would share it)
	hitung = frappe.cache.make_key(f"bpt_pelanggan:{frappe.session.user}")
	n = frappe.cache.incr(hitung)
	if n == 1:
		frappe.cache.expire(hitung, 3600)
	if n > PER_JAM:
		frappe.throw(f"Batas {PER_JAM} penyimpanan pelanggan per jam tercapai, coba lagi nanti.")
	try:
		_tolak_dobel(perusahaan, lipat_nama(nama), pelanggan)
		return {"pelanggan": _tulis(pelanggan, perusahaan, nama, hp, alamat, kota, int(aktif))}
	except (frappe.QueryDeadlockError, frappe.QueryTimeoutError):  # two PTs saving at the same moment: this one is undone whole
		frappe.throw("Belum tersimpan, sedang ramai. Coba simpan sekali lagi.")


def _tolak_dobel(perusahaan: str, kunci: str, kecuali: str | None) -> None:
	"""No two customers of one company with the same folded name. The company's row is locked until the commit, and the
	names are read as committed (`for update`), so a double click makes one."""
	from bpt.bengkel import lipat_nama

	frappe.db.sql("select name from tabCompany where name = %s for update", perusahaan)
	ada = frappe.db.sql(
		"select name, customer_name, disabled from tabCustomer where bpt_perusahaan = %s for update", perusahaan, as_dict=True
	) + frappe.get_all("Customer", {"bpt_data_contoh": 1}, ["name", "customer_name", "disabled"])
	for c in ada:
		if c.name != kecuali and lipat_nama(c.customer_name or "") == kunci:
			frappe.throw("Pelanggan dengan nama ini sudah ada" + (
				", tapi nonaktif. Buka pelanggannya lalu aktifkan lagi." if c.disabled else "."))


def _tulis(pelanggan, perusahaan, nama, hp, alamat, kota, aktif) -> str:
	if pelanggan:
		doc = frappe.get_doc("Customer", pelanggan)
		doc.load_doc_before_save()  # for the version row below
		doc.update({"customer_name": nama, "disabled": int(not aktif)})
	else:
		doc = frappe.get_doc({
			"doctype": "Customer", "customer_name": nama, "customer_type": "Company", "customer_group": "Commercial",
			"territory": NEGARA, "bpt_perusahaan": perusahaan, "disabled": int(not aktif),
		}).insert(ignore_permissions=True, set_name=f"PLG-{frappe.generate_hash(length=10)}")  # fmt: skip
	kontak = _kontak(doc, hp)
	tempat = _alamat(doc, alamat, kota)
	# not doc.save(): ERPNext's on_update saves the Contact and Address again as the caller, who may read neither
	doc.db_set({
		"customer_name": nama, "disabled": int(not aktif), "customer_primary_contact": kontak, "mobile_no": hp,
		"customer_primary_address": tempat and tempat.name, "primary_address": tempat and _tampil(tempat),
	}, notify=True)  # fmt: skip
	if pelanggan:
		doc.save_version()
	return doc.name


def _tampil(alamat) -> str:
	from frappe.contacts.doctype.address.address import render_address

	return render_address(alamat.as_dict(), check_permissions=False)


def _kontak(doc, hp: str) -> str | None:
	k = _sendiri("Contact", doc.customer_primary_contact, doc.name)
	if not hp:
		if k:
			k.phone_nos = [p for p in k.phone_nos if not p.is_primary_mobile_no]
			k.save(ignore_permissions=True)
		return k and k.name
	if not k:
		k = frappe.get_doc({"doctype": "Contact", "company_name": doc.customer_name, "is_primary_contact": 1,
			"links": [{"link_doctype": "Customer", "link_name": doc.name}]})  # fmt: skip
	k.company_name = doc.customer_name
	utama = next((p for p in k.phone_nos if p.is_primary_mobile_no), None) or k.append("phone_nos", {"is_primary_mobile_no": 1})
	utama.phone = hp
	if k.is_new():
		return k.insert(ignore_permissions=True, set_name=f"KTK-{frappe.generate_hash(length=10)}").name
	return k.save(ignore_permissions=True).name


def _alamat(doc, alamat: str, kota: str):
	a = _sendiri("Address", doc.customer_primary_address, doc.name)
	if not alamat:
		if a:  # an old DO may link it: switched off, not deleted
			a.disabled = 1
			a.save(ignore_permissions=True)
		return None
	if not a:
		a = frappe.get_doc({"doctype": "Address", "address_type": "Shipping", "country": NEGARA,
			"links": [{"link_doctype": "Customer", "link_name": doc.name}]})  # fmt: skip
	a.update({"address_title": doc.customer_name, "address_line1": alamat, "address_line2": "", "city": kota,
		"is_primary_address": 1, "is_shipping_address": 1, "disabled": 0})  # fmt: skip
	if a.is_new():
		return a.insert(ignore_permissions=True, set_name=f"ALM-{frappe.generate_hash(length=10)}")
	return a.save(ignore_permissions=True)


def _check():
	"""Who may save, whose customers, duplicates, corrections and the hourly cap. Rolled back; needs migrate and seed_demo."""
	from unittest.mock import patch

	asal = frappe.session.user
	pakai = {}

	def sebagai(user):
		frappe.set_user(user)
		pakai[user] = frappe.cache.make_key(f"bpt_pelanggan:{user}")
		frappe.cache.delete(pakai[user])

	def tolak(kata, f, *a, **k):
		try:
			f(*a, **k)
		except (frappe.ValidationError, frappe.PermissionError) as e:
			assert kata in str(e), f"{kata!r} not in {e}"
			frappe.clear_messages()
			return str(e)
		raise AssertionError(f"not refused: {f.__name__} {a} {k}")

	op, pemilik, lain = "operator@sumedang.test", "pemilik@sumedang.test", "operator@mebidangro.test"
	smd = frappe.db.get_value("Plant Floor", {"bpt_kode": "SMD"}, "company")
	mbd = frappe.db.get_value("Plant Floor", {"bpt_kode": "MBD"}, "company")
	assert smd and mbd and frappe.db.exists("User", op), "run bpt.setup.seed_demo first"
	try:
		sebagai(op)
		assert data() == {"perusahaan": [smd]}, data()
		n = simpan("  Uji   Pangkalan <1>".replace("<1>", "Satu"), "0812 3456 7890", "Jl. Uji 1", "Sumedang")["pelanggan"]
		c = frappe.get_doc("Customer", n)
		assert (c.customer_name, c.bpt_perusahaan, c.disabled, c.owner) == ("Uji Pangkalan Satu", smd, 0, op), c.as_dict()
		assert n.startswith("PLG-") and "Uji" not in n and c.mobile_no == "0812 3456 7890" and "Jl. Uji 1" in c.primary_address
		assert data(n) == {"perusahaan": [smd], "nama": "Uji Pangkalan Satu", "aktif": 1, "hp": "0812 3456 7890",
			"alamat": "Jl. Uji 1", "kota": "Sumedang"}, data(n)  # fmt: skip
		assert n in frappe.get_list("Customer", pluck="name", limit=0)
		# the same name, however typed; another PT's is no obstacle and is never mentioned
		tolak("sudah ada", simpan, "uji pangkalan  SATU")
		sebagai(lain)
		assert n not in frappe.get_list("Customer", pluck="name", limit=0)
		m = simpan("Uji Pangkalan Satu")["pelanggan"]
		assert frappe.db.get_value("Customer", m, ["customer_name", "bpt_perusahaan"]) == ("Uji Pangkalan Satu", mbd)
		assert not frappe.get_message_log(), frappe.get_message_log()
		# another PT's customer, a missing one and a sample: one answer, nothing changed
		contoh = frappe.db.get_value("Customer", {"bpt_data_contoh": 1})
		assert len({tolak(peran.TOLAK, f, *a, pelanggan=x) for x in (n, "tidak-ada", contoh, {"name": n}, ["=", n]) for f, a in ((data, ()), (simpan, ("Rebut",)))}) == 1
		tolak(peran.TOLAK, simpan, "Uji Titipan", perusahaan=smd)
		assert frappe.db.get_value("Customer", n, "customer_name") == "Uji Pangkalan Satu"
		# Desk's own ways in stay shut
		for f in ("write", "create", "delete"):
			assert not frappe.has_permission("Customer", f, m if f != "create" else None), f

		# the owner corrects the operator's customer: the DO's copy of the name is the DO's own
		sebagai(pemilik)
		assert simpan("Uji Pangkalan 1", "0813 1111 2222", "Jl. Uji 2", "Cimalaka", 0, mbd, n) == {"pelanggan": n}
		assert data(n) == {"perusahaan": [smd], "nama": "Uji Pangkalan 1", "aktif": 0, "hp": "0813 1111 2222",
			"alamat": "Jl. Uji 2", "kota": "Cimalaka"}, data(n)  # fmt: skip
		c = frappe.get_doc("Customer", n)
		assert c.bpt_perusahaan == smd and c.modified_by == pemilik
		assert frappe.db.count("Dynamic Link", {"link_doctype": "Customer", "link_name": n}) == 2, "a correction made a second contact or address"
		assert frappe.db.exists("Version", {"ref_doctype": "Customer", "docname": n}), "a correction left no trace"
		tolak("nonaktif", simpan, "UJI PANGKALAN 1")
		simpan("Uji Pangkalan 1", pelanggan=n)  # cleared, active again
		assert data(n) == {"perusahaan": [smd], "nama": "Uji Pangkalan 1", "aktif": 1, "hp": "", "alamat": "", "kota": ""}, data(n)

		# a contact our team shares with another company's customer is left alone
		simpan("Uji Pangkalan 1", "0813 1111 2222", pelanggan=n)
		k = frappe.get_doc("Contact", frappe.db.get_value("Customer", n, "customer_primary_contact"))
		k.append("links", {"link_doctype": "Customer", "link_name": m})
		k.save(ignore_permissions=True)
		simpan("Uji Pangkalan 1", "0899 9999 9999", pelanggan=n)
		assert frappe.db.get_value("Contact", k.name, "mobile_no") == "0813 1111 2222" and data(n)["hp"] == "0899 9999 9999"
		simpan("Uji Pangkalan 1", "", "Jl. Bersama", "Garut", pelanggan=n)
		a = frappe.get_doc("Address", frappe.db.get_value("Customer", n, "customer_primary_address"))
		a.append("links", {"link_doctype": "Customer", "link_name": m})
		a.save(ignore_permissions=True)
		simpan("Uji Pangkalan 1", "", "Jl. Sendiri", "Garut", pelanggan=n)
		a.reload()
		assert (a.address_line1, a.is_primary_address, a.is_shipping_address, a.disabled) == ("Jl. Bersama", 1, 1, 0), a.as_dict()
		assert [r.link_name for r in a.links] == [m] and data(n)["alamat"] == "Jl. Sendiri"

		# Frappe's own rights on an Address or Contact one made: none here, not even to add one
		for dt, f in (("Address", "customer_primary_address"), ("Contact", "customer_primary_contact")):
			simpan("Uji Pangkalan 1", "0813 1111 2222", "Jl. Sendiri", "Garut", pelanggan=n)
			d = frappe.get_doc(dt, frappe.db.get_value("Customer", n, f))
			assert d.owner == pemilik
			d.append("links", {"link_doctype": "Customer", "link_name": m})
			tolak("", d.save)
			tolak("", frappe.delete_doc, dt, d.name)
			tolak("", frappe.copy_doc(d).insert)

		for kata, a in (
			("Nama", ("ab",)), ("Nama", ("x" * 101,)), ("Nama", (None,)), ("Nama", (["a", "b", "c"],)), ("< atau >", ("<b>Uji</b>",)),
			("No. HP", ("Uji Dua", "nol delapan")), ("No. HP", ("Uji Dua", {"a": 1})), ("dua-duanya", ("Uji Dua", "", "Jl. X")),
			("dua-duanya", ("Uji Dua", "", "", "Garut")), ("aktif", ("Uji Dua", "", "", "", "2")),
			("diawali", ("=1+1",)), ("diawali", ("Uji Dua", "", "@SUM(A1)", "Garut")),
		):  # fmt: skip
			tolak(kata, simpan, *a)
		with patch(f"{__name__}._perusahaan", lambda: [mbd, smd]):
			tolak("Pilih perusahaannya", simpan, "Uji Dua")
			assert frappe.db.get_value("Customer", simpan("Uji Dua", perusahaan=smd)["pelanggan"], "bpt_perusahaan") == smd
		frappe.cache.set(pakai[pemilik], PER_JAM)
		tolak("per jam", simpan, "Uji Tiga")
		frappe.cache.delete(pakai[pemilik])

		for x in ("salinan", "Salinan"):  # a typo in bpt_mode too
			with patch("bpt.replikasi.mode", lambda x=x: x):
				tolak(akses.TOLAK, simpan, "Uji Salinan")
		frappe.set_user("Administrator")
		akun = ["pertamina@contoh.test", "mor3@contoh.test", "Guest", "Administrator"]
		akun += [u for u in ("operator@chunur.test",) if frappe.db.exists("User", u)]
		for u in akun:
			sebagai(u)
			for f, a in ((data, ()), (simpan, ("Uji Lain",)), (simpan, ("Uji Lain", "", "", "", 1, None, n))):
				tolak("", f, *a)
		# Paket Pro: the role goes, the methods with it
		frappe.set_user("Administrator")
		pro = frappe.get_doc("Company", smd)
		pro.bpt_paket = "Pro"
		pro.save(ignore_permissions=True)
		sebagai(op)
		tolak("", simpan, "Uji Pro")
	finally:
		frappe.set_user(asal)
		frappe.db.rollback()
		frappe.clear_cache()
		for k in pakai.values():
			frappe.cache.delete(k)
	return "ok"
