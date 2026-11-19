"""Rekap Harian: BPT Live's KPI row and PAS lanes as a report, one row per day and BPT (Jesse 2026-10-22: Pro's
reports are the twin's panels, plainer and not live). The same counts as api._hari. Every query is limited to the BPTs the user may read (dasbor.lingkup: the last 7 days with retests by default): Frappe's
own row filter skips the chart and the summary."""

import frappe
from frappe.utils import formatdate

from bpt import ingatan
from bpt.api import bpt_terlihat
from bpt.dasbor import lingkup

ALASAN = ("Bocor", "Pengembangan", "Tebal Plat", "Berat")  # afkir reasons, in §7 order (rbs.LANGKAH_AFKIR)
JALUR = ("OK", "T1", "T2", "T3", "T4")  # the twin's PAS lane chips; its AFKIR lane is Afkir Berat


def execute(filters=None):
	"""Cached per BPT list and dates (bpt/ingatan.py, as Dasbor Proses): one answer a minute for every user with the same BPTs."""
	f = frappe._dict(filters or {})
	pfs = [p for p in bpt_terlihat() if not f.plant_floor or p == f.plant_floor]
	return ingatan.ingat("rekap_harian", [pfs, f.from_date, f.to_date], lambda: _execute(f, pfs))


def _execute(filters, pfs):
	dari, sampai, pfs = lingkup(filters, pfs)
	columns = [
		{"fieldname": "tanggal", "label": "Tanggal", "fieldtype": "Date", "width": 110},
		{"fieldname": "plant_floor", "label": "BPT", "fieldtype": "Link", "options": "Plant Floor", "width": 200},
		# a deactivated bengkel (Plant Floor.bpt_nonaktif, Abel 2026-11-06): its old days stay, marked
		{"fieldname": "status", "label": "Status", "fieldtype": "Data", "width": 90},
		{"fieldname": "tabung", "label": "Tabung Diproses", "fieldtype": "Int", "width": 130},
		{"fieldname": "functional_test", "label": "Functional Test", "fieldtype": "Int", "width": 130},
		{"fieldname": "lulus", "label": "Lolos", "fieldtype": "Int", "width": 90},
		{"fieldname": "afkir", "label": "Afkir", "fieldtype": "Int", "width": 90},
		*({"fieldname": frappe.scrub(a), "label": f"Afkir {a}", "fieldtype": "Int", "width": 130} for a in ALASAN),
		*({"fieldname": f"jalur_{j.lower()}", "label": f"Jalur {j}", "fieldtype": "Int", "width": 90} for j in JALUR),
		{"fieldname": "tingkat_lolos", "label": "Tingkat Lolos", "fieldtype": "Percent", "precision": 1, "width": 110},
	]
	if not pfs:
		return columns, []
	hari = {}
	for r in frappe.db.sql(
		"""select tanggal, plant_floor, status, alasan_afkir, jalur_pas, count(*) n, sum(p1 > 0) uji from `tabRetest Tabung`
		where plant_floor in %(pfs)s and tanggal between %(dari)s and %(sampai)s
		group by tanggal, plant_floor, status, alasan_afkir, jalur_pas""",
		{"pfs": pfs, "dari": dari, "sampai": sampai},
		as_dict=True,
	):
		h = hari.setdefault((r.tanggal, r.plant_floor), frappe._dict(
			tanggal=r.tanggal, plant_floor=r.plant_floor, tabung=0, functional_test=0, lulus=0, **{frappe.scrub(a): 0 for a in ALASAN},
			**{f"jalur_{j.lower()}": 0 for j in JALUR}
		))
		h.tabung += r.n
		h.functional_test += int(r.uji or 0)
		if r.jalur_pas in JALUR:
			h[f"jalur_{r.jalur_pas.lower()}"] += r.n
		if r.status == "Lulus":
			h.lulus += r.n
		elif r.alasan_afkir in ALASAN:
			h[frappe.scrub(r.alasan_afkir)] += r.n
	data = sorted(hari.values(), key=lambda h: (h.tanggal, h.plant_floor))
	# permlevel 1 on Plant Floor: read past field permissions, for the BPTs lingkup already scoped
	nonaktif = set(frappe.get_all("Plant Floor", filters={"name": ("in", pfs), "bpt_nonaktif": 1}, pluck="name"))
	for h in data:
		h.status = "Nonaktif" if h.plant_floor in nonaktif else ""
		h.afkir = h.tabung - h.lulus
		h.tingkat_lolos = round(100 * h.lulus / h.tabung, 1)
	total = {k: sum(h[k] for h in data) for k in ("tabung", "functional_test", "lulus", "afkir")}
	lolos = round(100 * total["lulus"] / total["tabung"], 1) if total["tabung"] else 0
	summary = [
		{"label": "Tabung Diproses", "value": total["tabung"], "datatype": "Int", "indicator": "Blue"},
		{"label": "Functional Test", "value": total["functional_test"], "datatype": "Int", "indicator": "Blue"},
		{"label": "Lolos", "value": total["lulus"], "datatype": "Int", "indicator": "Green"},
		{"label": "Afkir", "value": total["afkir"], "datatype": "Int", "indicator": "Red"},
		# as text: a Percent card shows the site's 3 decimals ("97,800%")
		{"label": "Tingkat Lolos", "value": f"{lolos:.1f} %".replace(".", ","), "datatype": "Data", "indicator": "Green"},
		# the twin's Operator card: station operators plus the roaming ones, fixed per BPT
		{"label": "Operator", "value": sum(n or 0 for n in [
			*frappe.get_all("Workstation", filters={"plant_floor": ("in", pfs), "bpt_stasiun": (">", 0)}, pluck="bpt_jumlah_operator"),
			*frappe.get_all("Plant Floor", filters={"name": ("in", pfs)}, pluck="bpt_operator_keliling"),
		]), "datatype": "Int", "indicator": "Blue"},
	]
	tanggal = sorted({h.tanggal for h in data})
	per = lambda k: [sum(h[k] for h in data if h.tanggal == t) for t in tanggal]  # noqa: E731
	chart = {
		"data": {"labels": [formatdate(t, "dd-MM") for t in tanggal],
			"datasets": [{"name": "Lolos", "values": per("lulus")}, {"name": "Afkir", "values": per("afkir")}]},
		"type": "bar",
		"barOptions": {"stacked": 1},
		"colors": ["#22c55e", "#ef4444"],
	}
	return columns, data, None, chart, summary
