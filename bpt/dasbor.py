"""Dasbor Proses (Laporan): the retest processes in charts, for the BPTs the user may read (Jesse 2026-10-22).

Purging (the gas evacuated at the evacuation station), leak test, sandblast and painting, plus the day's lolos/afkir,
from Retest Tabung's own fields (never the Jejak trail's step numbers: each BPT numbers its own layout, setup._tata).
Every chart is one function in GRAFIK: add a chart by adding a function that returns {bagian, judul, keterangan, type,
data, ...} for frappe-charts.
"""

import frappe
from frappe.utils import add_days, formatdate, getdate, nowdate

from bpt.api import bpt_terlihat
from bpt.rbs import CAT_MIN, LANGKAH_AFKIR

# the histograms' buckets, in order: (label, the SQL test that ends it); the last takes the rest
GAS = (("0", "= 0"), ("< 0,1", "< 0.1"), ("0,1–0,25", "< 0.25"), ("0,25–0,5", "< 0.5"), ("≥ 0,5", None))
CAT = (("< 40", f"< {CAT_MIN}"), ("40–49", "< 50"), ("50–59", "< 60"), ("60–69", "< 70"), ("70–79", "< 80"), ("≥ 80", None))
ALASAN = tuple(LANGKAH_AFKIR)  # afkir reasons, in §7 order
BIRU, HIJAU, MERAH, ABU = "#0455b5", "#22c55e", "#ef4444", "#94a3b8"


@frappe.whitelist(methods=["GET"])
def hari_terakhir(plant_floor=None) -> dict:
	"""The 7 days ending on the latest day with retests at the user's BPTs (the sample data stops on its seed day)."""
	pfs = [p for p in bpt_terlihat() if not plant_floor or p == plant_floor]
	akhir = pfs and frappe.db.sql("select max(tanggal) from `tabRetest Tabung` where plant_floor in %s", [pfs])[0][0]
	akhir = getdate(akhir or nowdate())
	return {"from_date": str(add_days(akhir, -6)), "to_date": str(akhir)}


def lingkup(filters) -> tuple:
	"""(from, to, BPTs) of a report or dashboard run: hari_terakhir by default, the user's BPTs narrowed to the filter's."""
	f = frappe._dict(filters or {})
	if not f.from_date or not f.to_date:
		d = hari_terakhir(f.plant_floor)
		f.from_date, f.to_date = f.from_date or d["from_date"], f.to_date or d["to_date"]
	return getdate(f.from_date), getdate(f.to_date), [p for p in bpt_terlihat() if not f.plant_floor or p == f.plant_floor]


def _ember(kolom, batas) -> str:
	"""A SQL CASE that gives `kolom`'s bucket index in `batas`."""
	return "case " + " ".join(f"when {kolom} {t} then {i}" for i, (_, t) in enumerate(batas) if t) + f" else {len(batas) - 1} end"


@frappe.whitelist(methods=["GET"])
def data(from_date=None, to_date=None, plant_floor=None) -> dict:
	"""Cards and charts for the range (default: hari_terakhir) at the user's BPTs (all of them, or `plant_floor`)."""
	dari, sampai, pfs = lingkup({"from_date": from_date, "to_date": to_date, "plant_floor": plant_floor})
	c = frappe._dict(dari=dari, sampai=sampai, hari=[], bpt=[], gas=[0] * len(GAS), cat=[0] * len(CAT))
	if pfs:
		v = {"pfs": pfs, "dari": dari, "sampai": sampai}
		w = "plant_floor in %(pfs)s and tanggal between %(dari)s and %(sampai)s"
		# afkir before the blast. ponytail: the default line's order; SMD weighs before it blasts, so its few Berat afkirs
		# (~1 %) count as blasted here and in peran._cek_dasbor. Per-BPT order (Workstation.bpt_kunci) if that matters.
		lewat = "ifnull(alasan_afkir, '') in ('Bocor', 'Pengembangan')"
		kolom = f"""count(*) n, sum(status = 'Lulus') lulus, sum(status = 'Afkir') afkir, sum(gas_dibuang) gas,
			sum(gas_dibuang > 0) bergas, sum(alasan_afkir = 'Bocor') bocor, sum(not {lewat} and ifnull(kelas, '') != 'R1') blast,
			sum(not {lewat} and kelas = 'R1') r1, sum({lewat}) sebelum, sum(tebal_cat) cat, sum(tebal_cat > 0) dicat, """ + ", ".join(f"sum(alasan_afkir = '{a}') `{a}`" for a in ALASAN)
		c.hari = frappe.db.sql(f"select tanggal, {kolom} from `tabRetest Tabung` where {w} group by tanggal order by tanggal", v, as_dict=True)
		c.bpt = frappe.db.sql(f"select plant_floor, {kolom} from `tabRetest Tabung` where {w} group by plant_floor", v, as_dict=True)
		kode = dict(frappe.get_all("Plant Floor", filters={"name": ("in", pfs)}, fields=["name", "bpt_kode"], as_list=True))
		for b in c.bpt:
			b.kode = kode.get(b.plant_floor) or b.plant_floor
		c.bpt.sort(key=lambda b: pfs.index(b.plant_floor))  # oldest BPT first, as everywhere else
		for i, n in frappe.db.sql(f"select {_ember('gas_dibuang', GAS)} e, count(*) from `tabRetest Tabung` where {w} group by e", v):
			c.gas[int(i)] = n
		for i, n in frappe.db.sql(f"select {_ember('tebal_cat', CAT)} e, count(*) from `tabRetest Tabung` where {w} and tebal_cat > 0 group by e", v):
			c.cat[int(i)] = n
	t = frappe._dict({k: sum(float(h[k] or 0) for h in c.hari) for k in ("n", "gas", "bergas", "bocor", "blast", "cat", "dicat")})
	kartu = [
		{"label": "Gas dibuang", "value": f"{_angka(t.gas, 1)} kg", "indicator": "Blue"},
		{"label": "Gas rata-rata", "value": f"{_angka(t.gas / t.n if t.n else 0, 3)} kg/tabung", "indicator": "Blue"},
		{"label": "Tabung datang bergas", "value": _persen(t.bergas, t.n), "indicator": "Blue"},
		{"label": "Tabung bocor", "value": f"{_angka(t.bocor)} ({_persen(t.bocor, t.n)})", "indicator": "Red"},
		{"label": "Tabung di-sandblast", "value": _angka(t.blast), "indicator": "Grey"},
		{"label": "Tebal cat rata-rata", "value": f"{_angka(t.cat / t.dicat if t.dicat else 0, 1)} µm", "indicator": "Green"},
	]
	return {"from_date": str(dari), "to_date": str(sampai), "ada": bool(c.hari), "kartu": kartu, "grafik": [g for g in (f(c) for f in GRAFIK) if g]}


def _angka(x, d=0) -> str:
	"""Indonesian number format: 14.716,3"""
	return f"{x:,.{d}f}".replace(",", "_").replace(".", ",").replace("_", ".")


def _persen(a, b) -> str:
	return f"{_angka(100 * a / b, 1)} %" if b else "–"


# ---------- the charts: one function each, in GRAFIK's order; c has hari (per day), bpt (per BPT), gas and cat (the
# histograms). A function returns None to leave its chart out. Every key but bagian/judul/keterangan goes to frappe-charts.
HARIAN = {"axisOptions": {"xIsSeries": 1}}  # a day axis: frappe-charts skips labels when narrow instead of cutting them


def _hari(c):
	return [formatdate(h.tanggal, "dd-MM") for h in c.hari]


def _nilai(rows, k, d=0):
	return [round(float(r[k] or 0), d) for r in rows]


def lolos_afkir(c):
	return {"bagian": "Ringkasan", "judul": "Lolos dan afkir per hari", "keterangan": "Semua tabung yang diretest", "type": "bar",
		"data": {"labels": _hari(c), "datasets": [{"name": "Lolos", "values": _nilai(c.hari, "lulus")}, {"name": "Afkir", "values": _nilai(c.hari, "afkir")}]},
		"colors": [HIJAU, MERAH], "barOptions": {"stacked": 1}, **HARIAN}


def afkir_alasan(c):
	return {"bagian": "Ringkasan", "judul": "Afkir menurut alasan", "keterangan": "Pemeriksaan pertama yang gagal, urut §7",
		"type": "bar", "data": {"labels": list(ALASAN), "datasets": [{"name": "Afkir", "values": [sum(int(h[a] or 0) for h in c.hari) for a in ALASAN]}]},
		"colors": [MERAH]}


def gas_per_hari(c):
	return {"bagian": "Evakuasi gas (purging)", "judul": "Gas dibuang per hari (kg)", "keterangan": "Sisa LPG yang dievakuasi di stasiun evakuasi gas",
		"type": "bar", "data": {"labels": _hari(c), "datasets": [{"name": "Gas dibuang (kg)", "values": _nilai(c.hari, "gas", 1)}]}, "colors": [BIRU], **HARIAN}


def gas_per_bpt(c):
	if len(c.bpt) < 2:
		return None
	return {"bagian": "Evakuasi gas (purging)", "judul": "Gas dibuang per BPT (kg)", "keterangan": "Dalam rentang tanggal",
		"type": "bar", "data": {"labels": [b.kode for b in c.bpt], "datasets": [{"name": "Gas dibuang (kg)", "values": _nilai(c.bpt, "gas", 1)}]}, "colors": [BIRU]}


def gas_sebaran(c):
	return {"bagian": "Evakuasi gas (purging)", "judul": "Sisa gas per tabung (kg)", "keterangan": "Jumlah tabung menurut sisa gas saat datang",
		"type": "bar", "data": {"labels": [g[0] for g in GAS], "datasets": [{"name": "Tabung", "values": c.gas}]}, "colors": [BIRU]}


def bocor_per_hari(c):
	return {"bagian": "Leak test", "judul": "Tabung bocor per hari", "keterangan": "Leakage test 8 kg/cm²; yang bocor afkir",
		"type": "bar", "data": {"labels": _hari(c), "datasets": [{"name": "Bocor", "values": _nilai(c.hari, "bocor")}]}, "colors": [MERAH], **HARIAN}


def bocor_per_bpt(c):
	if len(c.bpt) < 2:
		return None
	return {"bagian": "Leak test", "judul": "Tingkat bocor per BPT (%)", "keterangan": "Tabung bocor dibagi tabung yang diuji",
		"type": "bar", "data": {"labels": [b.kode for b in c.bpt],
			"datasets": [{"name": "Bocor (%)", "values": [round(100 * float(b.bocor or 0) / b.n, 2) if b.n else 0 for b in c.bpt]}]}, "colors": [MERAH]}


def blast_per_hari(c):
	return {"bagian": "Sandblast", "judul": "Sandblast per hari", "keterangan": "R1 tidak di-sandblast; tabung yang afkir di leak test atau uji tekan tidak sampai",
		"type": "bar", "data": {"labels": _hari(c), "datasets": [{"name": "Di-sandblast", "values": _nilai(c.hari, "blast")},
			{"name": "Dilewati (R1)", "values": _nilai(c.hari, "r1")}, {"name": "Afkir sebelumnya", "values": _nilai(c.hari, "sebelum")}]},
		"colors": [BIRU, ABU, MERAH], "barOptions": {"stacked": 1}, **HARIAN}


def blast_per_bpt(c):
	if len(c.bpt) < 2:
		return None
	return {"bagian": "Sandblast", "judul": "Tabung di-sandblast per BPT", "keterangan": "Dalam rentang tanggal",
		"type": "bar", "data": {"labels": [b.kode for b in c.bpt], "datasets": [{"name": "Di-sandblast", "values": _nilai(c.bpt, "blast")}]}, "colors": [BIRU]}


def cat_sebaran(c):
	tipis = [n if i == 0 else 0 for i, n in enumerate(c.cat)]
	return {"bagian": "Pengecatan", "judul": "Sebaran tebal cat (µm)", "keterangan": f"Minimum {CAT_MIN} µm; yang lebih tipis dicat ulang",
		"type": "bar", "data": {"labels": [g[0] for g in CAT], "datasets": [{"name": "Di bawah minimum", "values": tipis},
			{"name": "Memenuhi", "values": [n - m for n, m in zip(c.cat, tipis)]}]}, "colors": [MERAH, HIJAU], "barOptions": {"stacked": 1}}


def cat_per_bpt(c):
	if len(c.bpt) < 2:
		return None
	return {"bagian": "Pengecatan", "judul": "Tebal cat rata-rata per BPT (µm)", "keterangan": "Tabung yang dicat (R1 hanya disablon)",
		"type": "bar", "data": {"labels": [b.kode for b in c.bpt],
			"datasets": [{"name": "Tebal cat (µm)", "values": [round(float(b.cat or 0) / b.dicat, 1) if b.dicat else 0 for b in c.bpt]}],
			"yMarkers": [{"label": f"min {CAT_MIN} µm", "value": CAT_MIN}]}, "colors": [HIJAU]}


GRAFIK = [lolos_afkir, afkir_alasan, gas_per_hari, gas_per_bpt, gas_sebaran, bocor_per_hari, bocor_per_bpt, blast_per_hari, blast_per_bpt, cat_sebaran, cat_per_bpt]
