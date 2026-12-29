"""Wipe one SPBE's gate test data on the cloud and keep its setup (Abel 2026-12-21: SPBE Ujung Berung after its trial).

Bench only, never whitelisted; the skill `/bersihkan-spbe` runs it together with the PC's own wipe. Deleted: the SPBE's
documents (with their edit history), visits (with their steps), transactions, overrides, nonconformities, barrier
events, its gate events (with their photos) and its stock book. Kept: the SPBE gate row, its Plant Floor, accounts, PCs and their update history, the MOR's
masters (companies, vehicles, crews) and RFID tags. Every delete goes through the document API, so mode sumber logs it
for the on-prem copy and Frappe keeps a Deleted Document row (`spbe._tulis` answers a late copy of a deleted row `sudah`).

    bench --site <site> execute bpt.bersihkan_spbe.rencana --kwargs "{'kode': 'UJBS'}"
    bench --site <site> execute bpt.bersihkan_spbe.jalankan --kwargs "{'kode': 'UJBS', 'yakin': 'UJBS'}"
"""

import frappe

from bpt.replikasi import mode

# deletion order: Riwayat Dokumen SPBE links its Dokumen SPBE, nothing else links across these
DATA = (
	"Kejadian Gate SPBE",
	"Mutasi Stok SPBE",
	"Event Palang SPBE",
	"Ketidaksesuaian SPBE",
	"Override SPBE",
	"Transaksi SPBE",
	"Kunjungan SPBE",
	"Dokumen SPBE",
)


def _nama(dt: str, kode: str) -> list[str]:
	return frappe.get_all(dt, filters={"spbe": kode}, pluck="name", order_by="name")


def _riwayat(kode: str) -> list[str]:
	dok = _nama("Dokumen SPBE", kode)
	return frappe.get_all("Riwayat Dokumen SPBE", filters={"dokumen": ["in", dok]}, pluck="name") if dok else []


def _jaga(kode: str) -> None:
	if mode() not in ("tunggal", "sumber"):
		frappe.throw("Pembersihan data SPBE hanya di BPT Auto atau situs tunggal.")
	if not isinstance(kode, str) or not kode or not frappe.db.exists("SPBE", kode):  # a list would be a filter
		frappe.throw(f"SPBE {kode!r} tidak ditemukan.")


def rencana(kode: str) -> dict:
	"""Dry run: what `jalankan` would delete, per DocType. Writes nothing."""
	_jaga(kode)
	hasil = {"Riwayat Dokumen SPBE": len(_riwayat(kode))}
	hasil.update({dt: len(_nama(dt, kode)) for dt in DATA})
	return hasil


def _hapus(kode: str) -> dict:
	hasil = {}
	for dt, nama in (("Riwayat Dokumen SPBE", _riwayat(kode)), *((dt, _nama(dt, kode)) for dt in DATA)):
		for n in nama:
			doc = frappe.get_doc(dt, n)
			doc.flags.bpt_riwayat = doc.flags.bpt_stok = doc.flags.bpt_kejadian = True  # system-only DocTypes' delete flags
			doc.delete(ignore_permissions=True)
		hasil[dt] = len(nama)
	from bpt import spbe

	for n in nama:  # the last loop's names, the documents: another SPBE's row may still be marked against one
		spbe.tandai_bentrok(n)
	return hasil


def jalankan(kode: str, yakin: str = "") -> dict:
	"""Delete it, in one transaction. `yakin` must repeat `kode`, so a pasted command cannot hit another SPBE."""
	_jaga(kode)
	if yakin != kode:
		frappe.throw("Ketik ulang kode SPBE di 'yakin' untuk memastikan.")
	hasil = _hapus(kode)
	frappe.db.commit()
	frappe.logger("bpt.spbe", max_size=10_000_000, file_count=10).info(
		{"aksi": "bersihkan-spbe", "spbe": kode, "oleh": frappe.session.user, "hapus": hasil}
	)
	return hasil


def _check() -> str:
	"""Rolled back: `bench --site bpt.localhost execute bpt.bersihkan_spbe._check`. A throwaway SPBE's rows of every
	DocType go, another SPBE's and the masters stay, the refusals hold."""
	from unittest.mock import patch

	kode, lain = "ZZBSH", "ZZBSL"
	try:
		for k in (kode, lain):
			frappe.get_doc({"doctype": "SPBE", "kode": k, "nama": k, "mor": "MOR 3"}).db_insert()
		dok = {}
		for k in (kode, lain):
			for dt in DATA:
				d = frappe.get_doc({"doctype": dt, "name": frappe.generate_hash(length=12), "spbe": k})
				if dt == "Dokumen SPBE":  # one number at both SPBEs: the other's row is marked against ours
					d.update({"nomor_kunci": "ZZBSH-UJI", "status": "OPEN"})
					d.bentrok_dengan = dok.get((kode, dt))
				d.db_insert()
				dok[(k, dt)] = d.name
		riw = frappe.get_doc({"doctype": "Riwayat Dokumen SPBE", "name": frappe.generate_hash(length=12),
			"dokumen": dok[(kode, "Dokumen SPBE")]})
		riw.db_insert()
		kendaraan = frappe.db.count("Kendaraan SPBE")
		tag = frappe.db.count("Tag RFID SPBE")

		satu = dict.fromkeys(DATA, 1)
		assert rencana(kode) == {"Riwayat Dokumen SPBE": 1, **satu}, rencana(kode)
		for salah in ("", "zzbsh", lain):
			try:
				jalankan(kode, salah)
				raise AssertionError(f"yakin {salah!r} passed")
			except frappe.ValidationError:
				pass
		for kosong in ("", "TIDAKADA", ["like", "%"]):
			try:
				rencana(kosong)
				raise AssertionError(f"kode {kosong!r} passed")
			except frappe.ValidationError:
				pass
		with patch("bpt.bersihkan_spbe.mode", return_value="salinan"):
			try:
				rencana(kode)
				raise AssertionError("salinan passed")
			except frappe.ValidationError:
				pass
		assert frappe.db.exists("Dokumen SPBE", dok[(kode, "Dokumen SPBE")]), "a refusal deleted something"

		assert _hapus(kode) == {"Riwayat Dokumen SPBE": 1, **satu}
		assert rencana(kode) == {"Riwayat Dokumen SPBE": 0, **dict.fromkeys(DATA, 0)}
		assert rencana(lain) == {"Riwayat Dokumen SPBE": 0, **satu}, "another SPBE lost rows"
		assert frappe.db.exists("SPBE", kode), "the SPBE row went"
		assert not frappe.db.get_value("Dokumen SPBE", dok[(lain, "Dokumen SPBE")], "bentrok_dengan"), "stale clash mark"
		assert (frappe.db.count("Kendaraan SPBE"), frappe.db.count("Tag RFID SPBE")) == (kendaraan, tag)
		assert frappe.db.exists("Deleted Document", {"deleted_doctype": "Dokumen SPBE",
			"deleted_name": dok[(kode, "Dokumen SPBE")]}), "no Deleted Document row"
	finally:
		frappe.db.rollback()
	return "ok"
