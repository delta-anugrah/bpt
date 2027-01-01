"""Read-only fence of the on-prem copy (design: docs/superpowers/specs/2026-10-23-bpt-onprem-cloud-design.md, §7).
Why this module exists:

On a copy (`bpt_mode = salinan`) the cloud owns every replicated record. `tolak_tulis` refuses a write to a
`skema.REPLIKA` or `skema.ANAK` DocType from any user, Administrator included, unless the writer sets
`frappe.flags.bpt_replikasi` (the page applier's renames do). The fence is the last one: Desk prevents the same
writes on the client first (`blokir.bundle.js`, `frappe.boot.bpt_hanya_baca`), so nobody sees this error on a kept
screen. `simpan` and `arsip` write with SQL and never reach it.
"""

import os
import re
from unittest.mock import patch

import frappe
from frappe.core.doctype.file.file import File

from bpt.replikasi import salinan_atau_asing, skema

TOLAK = "Data ini salinan dari BPT Auto dan tidak bisa diubah di sini."
# `on_update` beside the four of the spec: `doc.flags.ignore_validate` skips `validate`, and `on_update` still runs
# (the exception rolls the request back). `before_validate` runs before File's controller `validate`, whose
# `handle_is_private_changed` does `db.set_value` on the attached-to row
EVENT = ("before_insert", "before_validate", "validate", "on_update", "on_trash", "before_rename")
HOOK = "bpt.replikasi.kunci.tolak_tulis"


def tolak_tulis(doc, method=None, *args, **kwargs):
	"""doc_events `*`: refuse a write to a replicated DocType (or its child) on a copy, unless the replication sets
	`frappe.flags.bpt_replikasi`."""
	if not salinan_atau_asing() or frappe.flags.bpt_replikasi:  # an unknown mode counts as a copy
		return
	dt = doc.doctype
	if dt == "File":
		# an attachment is a write to the row it hangs on (is_private toggles it with SQL): refuse a File that is
		# attached to a replicated row now, or was before (a retarget moves it off that row)
		lama = None if doc.is_new() else frappe.db.get_value("File", doc.name, "attached_to_doctype")
		if any(x in skema.REPLIKA or x in skema.ANAK for x in (doc.get("attached_to_doctype"), lama)):
			frappe.throw(TOLAK, frappe.PermissionError)
		return
	if dt in skema.REPLIKA or dt in skema.ANAK:
		frappe.throw(TOLAK, frappe.PermissionError)


TOLAK_URL = "Berkas tidak ditemukan atau Anda tidak berhak membukanya."
TOLAK_PUBLIK = "Berkas ini dipakai bersama berkas lain dan tidak bisa dijadikan publik."


def jaga_url(doc) -> None:
	"""A File row is a download key: Frappe serves a private file to whoever may read any row on its URL (owner ==
	user, or the document it hangs on). So a caller may point a row at a local file (`file_url` on insert, or a
	changed one) only when it can already download that URL, and may make a row public only when no other row shares
	its file (`handle_is_private_changed` moves the file on disk for every row with its content). Before Frappe's
	own `before_insert`, whose content dedupe and disk read would hide the URL the caller sent. Administrator,
	System Managers and `frappe.flags.bpt_replikasi` pass; a Frappe flow copying a row the caller can read
	(library file, amend, Communication, `attach_files_to_document` on a readable file) passes the check itself."""
	from urllib.parse import unquote

	from frappe.core.doctype.file.utils import find_file_by_url

	user = frappe.session.user
	if frappe.flags.bpt_replikasi or user == "Administrator" or "System Manager" in frappe.get_roles(user):
		return
	lama = None if doc.is_new() else frappe.db.get_value("File", doc.name, ["file_url", "is_private"], as_dict=True)
	url = unquote(doc.file_url or "")
	situs = frappe.utils.get_url()
	if situs and url.startswith(situs):  # File.validate_remote_file turns these into local URLs
		url = url[len(situs) :]
	lokal = url and not url.startswith(("http://", "https://"))
	if lokal and (lama is None or url != unquote(lama.file_url or "")):
		# `/files/../../private/files/x` with is_private 1 passes Frappe's own path check: only plain URLs
		tersembunyi = url.startswith("/private/") or frappe.utils.cint(doc.is_private)
		# Frappe never makes subfolders, and `handle_is_private_changed` moves the file named by the URL's last part:
		# `/files/x/<another's file>` with is_private 1 -> 0 would move that private file to public (re-hunt 2026-11-15)
		datar = os.path.dirname(url) in ("/files", "/private/files")
		if os.path.normpath(url) != url or not datar or (tersembunyi and not find_file_by_url(url)):
			frappe.throw(TOLAK_URL, frappe.PermissionError)
		# a gate photo or a failed face scan: a second row on it would outlive the `cctv` switch and the age limit that
		# deletes it. The app stores them by `content` or `db_insert`, never by URL (leak hunt 2027-01-01)
		if frappe.db.exists("File", {"file_url": url, "attached_to_doctype": ("in", _foto_gate())}):
			frappe.throw(TOLAK_URL, frappe.PermissionError)
	if (
		lama
		and frappe.utils.cint(lama.is_private) != frappe.utils.cint(doc.is_private)
		and (doc.file_url or "") != (lama.file_url or "")
	):
		frappe.throw(TOLAK_URL, frappe.PermissionError)  # a new URL and a move on disk in one save: never
	if lama and frappe.utils.cint(lama.is_private) and not frappe.utils.cint(doc.is_private):
		hash_ = doc.content_hash or ""
		if frappe.db.sql(
			"select 1 from `tabFile` where name != %s and (file_url = %s or (%s != '' and content_hash = %s)) limit 1",
			(doc.name, lama.file_url or "", hash_, hash_),
		):
			frappe.throw(TOLAK_PUBLIK, frappe.PermissionError)


def _foto_gate() -> tuple:
	from bpt import cctv, wajah_gagal

	return (*cctv.FOTO_DT, wajah_gagal.DT)


class BerkasKunci(File):
	"""`override_doctype_class` of File: Frappe has no `before_delete` event, and File's own `on_trash` removes the
	file from disk before any `doc_events` hook runs (a rollback does not bring it back). Refuse first. Also the
	download-key guard `jaga_url`, before Frappe's own `before_insert` and `validate`."""

	def before_insert(self):
		jaga_url(self)
		super().before_insert()

	def validate(self):
		if not self.is_new():
			jaga_url(self)
		super().validate()

	def is_downloadable(self):
		# Frappe's private-file download calls the controller's own has_permission, never the hooks: the gate CCTV
		# photos' rule (bpt/cctv.py) must be asked here too
		from bpt import cctv

		return super().is_downloadable() and cctv.boleh_foto(self, "read")

	def create_attachment_record(self):
		# Frappe's "Attachment" comment carries the file URL and goes out by realtime to the visit's doc room, which
		# an SPBE owner or operator may join: a gate photo's URL must not reach one without `cctv` (leak hunt 2026-12-21)
		if self.attached_to_doctype in _foto_gate():
			return
		super().create_attachment_record()

	def on_trash(self):
		from bpt import spk

		tolak_tulis(self, "on_trash")
		spk.jaga_berkas(self, "on_trash")  # an SPK's PDF (bpt/spk.py)
		# a gate photo leaves the disk only once the delete is committed: a refusal later in the same request rolls the
		# visits back, never the files (leak hunt 2026-12-24)
		self.flags.bpt_nanti = self.attached_to_doctype in _foto_gate()
		super().on_trash()

	def _delete_file_on_disk(self):
		if self.flags.pop("bpt_nanti", None):
			frappe.db.after_commit.add(self._delete_file_on_disk)
		else:
			super()._delete_file_on_disk()


def hanya_baca() -> list[str]:
	"""The DocTypes Desk must lock (boot `bpt_hanya_baca`): the replicated ones on a copy (or an unknown mode), none
	elsewhere."""
	return list(skema.REPLIKA) if salinan_atau_asing() else []


def _check():
	"""Rolled back; compares row counts before and after. `bench --site bpt.localhost execute
	bpt.replikasi.kunci._check`. Run `clear-cache` after editing hooks.py: a stale hooks cache fails the first assert."""
	from werkzeug.test import EnvironBuilder
	from werkzeug.wrappers import Request

	from bpt import api, asisten, blokir, peran, setup, stok
	from bpt.replikasi import arsip, konfig_uji, salinan, simpan

	SALINAN_TUTUP_UJI = (
		"Delivery Note",
		"Stock Entry",
		"Warehouse",
		"Customer",
		"Item",
		"Bin",
		"Stock Ledger Entry",
	)

	tabel = (
		"Workstation Type",
		"Alokasi Tabung",
		"Stock Entry",
		"Arsip Replikasi",
		"Plant Floor",
		"Workstation",
	)
	sebelum = {t: frappe.db.count(t) for t in tabel}
	hooks = frappe.get_hooks("doc_events").get("*", {})
	for ev in EVENT:
		assert HOOK in (hooks.get(ev) or []), (
			f"doc_events * {ev} lacks {HOOK}: edit hooks.py, restart bench start, then clear-cache"
		)
	berkas_jalur = []
	lama_user, lama_flag = frappe.session.user, frappe.flags.bpt_replikasi
	lama_req, lama_form = getattr(frappe.local, "request", None), getattr(frappe.local, "form_dict", None)

	def ditolak(fn, galat=frappe.PermissionError):
		try:
			fn()
		except galat:
			frappe.clear_messages()
			return True
		return False

	def wt(nama="Cek Kunci"):
		return frappe.get_doc({"doctype": "Workstation Type", "workstation_type": nama})

	def tolak_jalan(path, **form):
		frappe.local.request = Request(EnvironBuilder(path=path, method="POST").get_environ())
		frappe.local.form_dict = frappe._dict(form)
		return ditolak(blokir.tolak)

	try:
		frappe.set_user("Administrator")
		frappe.flags.bpt_replikasi = False
		with konfig_uji(bpt_mode=None):  # standalone: nothing changes
			frappe.db.set_single_value("Website Settings", "disable_signup", 0)
			setup._tanpa_daftar()
			assert not frappe.db.get_single_value("Website Settings", "disable_signup"), (
				"tunggal lost its sign-up"
			)
			wt().insert().delete()
			b = frappe._dict()
			peran.boot(b)
			assert b.bpt_mode == "tunggal" and b.bpt_hanya_baca == [] and b.bpt_asisten is True, b
			assert asisten.aktif() and hanya_baca() == []
			assert api.status_salinan() is None, "status_salinan answered outside a copy"
			assert "Delivery Note" not in blokir.blokir()["doctype"]
			assert not tolak_jalan("/api/method/frappe.core.doctype.user.user.sign_up")
		with konfig_uji(bpt_mode="salinan"):
			# every write path refuses, Administrator included
			with_flag = wt()
			frappe.flags.bpt_replikasi = True
			with_flag.insert()  # the replication's own writes pass
			frappe.flags.bpt_replikasi = False
			assert ditolak(wt("Cek Kunci 2").insert), "insert passed"
			doc = frappe.get_doc("Workstation Type", "Cek Kunci")
			doc.description = "x"
			assert ditolak(doc.save), "save passed"
			doc = frappe.get_doc("Workstation Type", "Cek Kunci")
			doc.description = "y"
			doc.flags.ignore_validate = True  # skips validate: on_update still refuses
			frappe.db.savepoint("cek_kunci")
			assert ditolak(doc.save), "save with ignore_validate passed"
			frappe.db.rollback(
				save_point="cek_kunci"
			)  # on_update refuses after the row is written: a request rolls back
			assert ditolak(lambda: frappe.delete_doc("Workstation Type", "Cek Kunci")), "delete_doc passed"
			assert ditolak(lambda: frappe.rename_doc("Workstation Type", "Cek Kunci", "Cek Kunci 3")), (
				"rename passed"
			)
			assert ditolak(lambda: frappe.client.rename_doc("Workstation Type", "Cek Kunci", "Cek Kunci 3"))
			assert ditolak(
				lambda: frappe.client.set_value("Workstation Type", "Cek Kunci", "description", "z")
			)
			assert ditolak(lambda: frappe.client.delete("Workstation Type", "Cek Kunci"))
			assert frappe.db.get_value("Workstation Type", "Cek Kunci", "description") in (None, ""), (
				"a write landed"
			)
			assert ditolak(lambda: tolak_tulis(frappe._dict(doctype="Jejak Proses Tabung"), "validate")), (
				"child passed"
			)
			for dt in skema.REPLIKA:
				assert ditolak(lambda dt=dt: tolak_tulis(frappe._dict(doctype=dt), "validate")), dt
			tolak_tulis(frappe._dict(doctype="Alokasi Tabung"), "validate")  # not replicated
			# an attachment to a replicated row: refused, and the is_private toggle can't touch the row
			frappe.flags.bpt_replikasi = True
			frappe.get_doc("Workstation Type", "Cek Kunci").db_set(
				"description", "asli", update_modified=False
			)
			berkas = frappe.get_doc(
				{
					"doctype": "File",
					"file_name": "cek.txt",
					"content": "x",
					"attached_to_doctype": "Workstation Type",
					"attached_to_name": "Cek Kunci",
					"attached_to_field": "description",
					"is_private": 0,
				}
			).insert(
				ignore_permissions=True
			)  # made under the flag (a copy's own import); then the flag is off
			berkas_jalur.append(berkas.get_full_path())
			frappe.flags.bpt_replikasi = False
			assert ditolak(
				lambda: frappe.get_doc(
					{
						"doctype": "File",
						"file_name": "cek2.txt",
						"content": "x",
						"attached_to_doctype": "Workstation Type",
						"attached_to_name": "Cek Kunci",
						"attached_to_field": "description",
					}
				).insert(ignore_permissions=True)
			), "File insert on a replicated row passed"
			frappe.db.savepoint("cek_berkas")
			assert ditolak(lambda: frappe.client.set_value("File", berkas.name, "is_private", 1)), (
				"is_private passed"
			)
			frappe.db.rollback(save_point="cek_berkas")
			# a File moved OFF a replicated row (retarget) is refused too, and so is deleting one: its file stays
			berkas.reload()
			berkas.attached_to_doctype = "Alokasi Tabung"
			berkas.attached_to_name = "x"
			assert ditolak(berkas.save), "retarget off a replicated row passed"
			berkas.reload()
			assert berkas.attached_to_doctype == "Workstation Type"
			assert ditolak(lambda: frappe.delete_doc("File", berkas.name, ignore_permissions=True)), (
				"File delete passed"
			)
			assert os.path.exists(berkas.get_full_path()), "the refused delete removed the file"
			assert frappe.db.get_value("Workstation Type", "Cek Kunci", "description") == "asli", (
				"File changed the row"
			)
			# sign-up and SSO account creation off in the Website Settings (client-first; oauth2_logins makes Website Users)
			frappe.db.set_single_value("Website Settings", "disable_signup", 0)
			setup._tanpa_daftar()
			assert frappe.db.get_single_value("Website Settings", "disable_signup") == 1, (
				"sign-up left on a copy"
			)
			# with the flag the same operations pass (the applier's renames)
			frappe.flags.bpt_replikasi = True
			doc = frappe.get_doc("Workstation Type", "Cek Kunci")
			doc.description = "ok"
			doc.save()
			frappe.rename_doc("Workstation Type", "Cek Kunci", "Cek Kunci 3", force=True)
			frappe.delete_doc("Workstation Type", "Cek Kunci 3", force=True)
			frappe.flags.bpt_replikasi = False
			# the real replication paths run without the fence tripping: simpan (SQL), a rename of the puller, the archive
			ts = frappe.utils.now_datetime()
			simpan.simpan(
				"Workstation Type",
				[
					{
						"name": "Cek Salinan",
						"workstation_type": "Cek Salinan",
						"description": "d",
						"creation": ts,
						"modified": ts,
						"docstatus": 0,
						"idx": 0,
					}
				],
				"Administrator",
			)
			assert frappe.db.exists("Workstation Type", "Cek Salinan"), "simpan did not write on a copy"
			assert salinan._ganti_nama(
				{"doctype": "Workstation Type", "lama": "Cek Salinan", "baru": "Cek Salinan 2"}, 1
			) == ("Cek Salinan", [])
			assert frappe.db.exists("Workstation Type", "Cek Salinan 2") and not frappe.flags.bpt_replikasi
			assert arsip.arsipkan("Workstation Type", ["Cek Salinan 2"], 1) == 1
			assert not frappe.db.exists("Workstation Type", "Cek Salinan 2")
			# what is not replicated still saves: Alokasi Tabung
			baris = frappe.get_all("Alokasi Tabung", limit=1, pluck="name")
			assert baris, "no Alokasi Tabung row: run bpt.setup.seed_demo first"
			al = frappe.get_doc("Alokasi Tabung", baris[0])
			al.save(ignore_permissions=True)
			# boot: every user, administrator too
			b = frappe._dict()
			peran.boot(b)
			assert b.bpt_mode == "salinan" and b.bpt_hanya_baca == list(skema.REPLIKA), b
			assert b.bpt_asisten is False, b
			demo = "pertamina@contoh.test"
			if frappe.db.exists("User", demo):
				frappe.set_user(demo)
				b = frappe._dict()
				peran.boot(b)
				assert b.bpt_hanya_baca == list(skema.REPLIKA) and b.bpt_asisten is False, b
				frappe.set_user("Administrator")
			# BPT Live's badge: three derived values only, for who may open the page, nothing for the rest
			dulu = {k: frappe.db.get_single_value(salinan.STATUS, k) for k in ("data_per", "tahap", "alasan")}
			salinan.tulis_status(
				{
					"data_per": frappe.utils.add_to_date(frappe.utils.now_datetime(), minutes=-15),
					"tahap": "Gagal",
					"alasan": "jaringan",
				}
			)
			st = api.status_salinan()
			assert set(st) == {"data_per", "jeda_menit", "tahap"}, st
			assert st["jeda_menit"] == 15 and st["tahap"] == "Gagal", st
			assert re.fullmatch(r"\d\d:\d\d", st["data_per"]), st
			assert "jaringan" not in str(st), st
			salinan.tulis_status({"data_per": None})
			assert api.status_salinan() == {"data_per": "", "jeda_menit": 0, "tahap": "Gagal"}, (
				api.status_salinan()
			)
			frappe.set_user("Guest")
			assert ditolak(api.status_salinan), "Guest got the badge"
			frappe.set_user("Administrator")
			biasa = frappe.get_doc(
				{
					"doctype": "User",
					"email": "cek-badge@contoh.test",
					"first_name": "Cek",
					"send_welcome_email": 0,
				}
			).insert(ignore_permissions=True)  # a Desk user with no page role; rolled back below
			frappe.set_user(biasa.name)
			assert api.status_salinan() is None, "a user outside the page's roles got the badge"
			# a Pro owner or operator (no Paket Max) is outside the page's roles too
			for peran_pro in (peran.PEMILIK, peran.OPERATOR):
				with patch("frappe.get_roles", return_value=[peran_pro, "All", "Desk User"]):
					assert api.status_salinan() is None, f"a Pro {peran_pro} got the badge"
			# a failed read (a copy not yet migrated) is silence, not a 500
			frappe.set_user("Administrator")
			with patch("frappe.db.get_single_value", side_effect=Exception("tabel hilang")):
				assert api.status_salinan() is None, "a failed read raised or answered"
			frappe.set_user(biasa.name)
			assert frappe.db.exists("User", demo), f"{demo} is missing: run seed_demo first"
			frappe.set_user(demo)
			assert set(api.status_salinan()) == {"data_per", "jeda_menit", "tahap"}
			frappe.set_user("Administrator")
			salinan.tulis_status({k: v for k, v in dulu.items() if k != "alasan"})
			# the Asisten refuses before it reads or calls anything
			assert not asisten.aktif()
			assert ditolak(lambda: asisten.tanya("[]")), "tanya answered on a copy"
			assert ditolak(lambda: asisten.unduh("{}", "xlsx")), "unduh answered on a copy"
			# no demo seed, no stock closing
			assert ditolak(setup.seed_demo, frappe.ValidationError), "seed_demo ran on a copy"
			asli = stok.hari_terbuka

			def jangan(*_):
				raise AssertionError("tutup_kemarin looked at the days on a copy")

			stok.hari_terbuka = jangan
			try:
				stok.tutup_kemarin()
			finally:
				stok.hari_terbuka = asli
			# stock, DO and sign-up are shut
			tutup = set(blokir.blokir()["doctype"])
			for dt in (
				"Delivery Note",
				"Stock Entry",
				"Warehouse",
				"Customer",
				"Item",
				"Bin",
				"Stock Ledger Entry",
			):
				assert dt in tutup, f"{dt} is open on a copy"
			assert tolak_jalan("/api/method/frappe.core.doctype.user.user.sign_up", email="a@b.id"), (
				"sign_up open"
			)
			assert tolak_jalan("/api/method/frappe.desk.form.load.getdoc", doctype="Delivery Note", name="x")
			# ensure_setup's company loop: the default company at most (the BPT companies are not copied)
			disiapkan = []
			with patch.object(setup, "_tanpa_akuntansi", disiapkan.append), patch.object(stok, "ensure_masters", disiapkan.append):
				setup._siapkan_perusahaan()
			default = frappe.defaults.get_global_default("company") or frappe.db.get_value("Company", {}, "name")
			assert set(disiapkan) <= {default}, f"a copy set up companies besides the default: {set(disiapkan)}"
		with konfig_uji(bpt_mode="sumber"):
			wt("Cek Sumber").insert().delete()  # the cloud writes as always
			assert asisten.aktif() and hanya_baca() == [] and not salinan_atau_asing()
		# a mistyped mode on a copy that has not run migrate yet fails closed: every copy fence stays up, and the
		# source's own paths stay off (they compare `mode() == "sumber"` exactly)
		from bpt.replikasi import akun
		from bpt.replikasi import log as log_replikasi

		for m in ("Salinan", "salinan "):
			with konfig_uji(bpt_mode=m):
				assert salinan_atau_asing(), m
				assert ditolak(wt("Cek Kunci 4").insert), f"insert passed in mode {m!r}"
				b = frappe._dict()
				peran.boot(b)
				assert b.bpt_hanya_baca == list(skema.REPLIKA) and b.bpt_asisten is False, (m, b)
				assert not asisten.aktif() and ditolak(lambda: asisten.tanya("[]")), f"Asisten on in {m!r}"
				tutup = blokir.blokir()
				assert set(SALINAN_TUTUP_UJI) <= set(tutup["doctype"]), f"stock open in mode {m!r}"
				assert {"pengguna-pertamina", "pengguna-bengkel"} <= set(tutup["page"]), (
					f"a Pengguna screen opened in mode {m!r}"
				)
				assert tolak_jalan("/api/method/frappe.core.doctype.user.user.sign_up", email="a@b.id"), m
				assert ditolak(setup.seed_demo, frappe.ValidationError), f"seed_demo ran in mode {m!r}"
				stok.hari_terbuka = jangan
				try:
					stok.tutup_kemarin()
				finally:
					stok.hari_terbuka = asli
				assert not log_replikasi._aktif("Retest Tabung"), f"the change log ran in mode {m!r}"
				# the temporary-password gate and its dialog are up; the sign-in and the change get through
				with patch.object(akun, "_tanda", return_value=frappe.utils.now_datetime()):
					assert akun.perlu_ganti(biasa.name), f"no change-password dialog in mode {m!r}"
					frappe.set_user(biasa.name)
					try:
						for jalan, boleh in (
							("/api/method/frappe.client.get_list", False),
							("/api/method/login", True),
							(f"/api/method/{akun.GANTI}", True),
						):
							frappe.local.request = Request(
								EnvironBuilder(path=jalan, method="POST").get_environ()
							)
							frappe.local.form_dict = frappe._dict()
							assert ditolak(akun.tolak_sesi) is not boleh, f"gate {jalan} in mode {m!r}"
					finally:
						frappe.set_user("Administrator")
	finally:
		for j in berkas_jalur:  # a rollback does not remove files
			if os.path.exists(j):
				os.remove(j)
		frappe.flags.bpt_replikasi = lama_flag
		frappe.local.request, frappe.local.form_dict = lama_req, lama_form
		frappe.db.rollback()
		frappe.set_user(lama_user)
	assert not any(os.path.exists(j) for j in berkas_jalur), "the check left its file on disk"
	sesudah = {t: frappe.db.count(t) for t in tabel}
	assert sebelum == sesudah, (sebelum, sesudah)
	return f"ok, rows before == after: {sesudah}"
