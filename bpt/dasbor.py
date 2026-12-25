"""Dasbor Proses (Laporan): the retest processes in charts, for the BPTs the user may read (Jesse 2026-10-22).

Purging (the gas evacuated at the evacuation station), leak test, sandblast and painting, plus the day's lolos/afkir,
from Retest Tabung's own fields (never the Jejak trail's step numbers: each BPT numbers its own layout, setup._tata).
Rekonsiliasi (Abel 2026-12-08): cylinders in against machine cycles, sample figures on sample BPTs only (MESIN, selisih).
Every chart is one function in GRAFIK: add a chart by adding a function that returns {bagian, judul, keterangan, type,
data, ...} for frappe-charts.
"""

import random
import zlib

import frappe
from frappe.utils import add_days, formatdate, getdate, nowdate

from bpt import akses, ingatan
from bpt.api import bpt_terlihat
from bpt.rbs import CAT_MIN, LANGKAH_AFKIR

# the histograms' buckets, in order: (label, the SQL test that ends it); the last takes the rest
GAS = (("0", "= 0"), ("< 0,1", "< 0.1"), ("0,1–0,25", "< 0.25"), ("0,25–0,5", "< 0.5"), ("≥ 0,5", None))
CAT = (("< 40", f"< {CAT_MIN}"), ("40–49", "< 50"), ("50–59", "< 60"), ("60–69", "< 70"), ("70–79", "< 80"), ("≥ 80", None))
ALASAN = tuple(LANGKAH_AFKIR)  # afkir reasons, in §7 order
BIRU, HIJAU, MERAH, ABU = "#0455b5", "#22c55e", "#ef4444", "#94a3b8"


@frappe.whitelist(methods=["GET"])
def hari_terakhir(plant_floor=None) -> dict:
	"""Dasbor Proses' and Rekap Harian's default range, behind either one's Setelan Akses switch (the Asisten reads
	`hari_akhir` itself)."""
	if not akses._lolos("rekap"):
		akses.wajib("dasbor")
	return hari_akhir(plant_floor)


def hari_akhir(plant_floor=None) -> dict:
	"""The 7 days ending on the latest day with retests at the user's BPTs (the sample data stops on its seed day)."""
	pfs = [p for p in bpt_terlihat() if not plant_floor or p == plant_floor]
	return ingatan.ingat("hari_terakhir", pfs, lambda: _hari_terakhir(pfs))


def _hari_terakhir(pfs) -> dict:
	# max per BPT, then the max of those: MariaDB answers each BPT's from the (plant_floor, tanggal) index ("index for
	# group-by"); one max over `plant_floor in (...)` read every row of every BPT (0.27 s at 34 BPTs, 2026-11-19)
	akhir = pfs and frappe.db.sql(
		"select max(m) from (select max(tanggal) m from `tabRetest Tabung` where plant_floor in %s group by plant_floor) t",
		[pfs],
	)[0][0]
	akhir = getdate(akhir or nowdate())
	return {"from_date": str(add_days(akhir, -6)), "to_date": str(akhir)}


def lingkup(filters, pfs=None) -> tuple:
	"""(from, to, BPTs) of a report or dashboard run: hari_terakhir by default, the user's BPTs narrowed to the filter's.
	`pfs`: those BPTs, when the caller already has them (they key its cache)."""
	f = frappe._dict(filters or {})
	if pfs is None:
		pfs = [p for p in bpt_terlihat() if not f.plant_floor or p == f.plant_floor]
	if not f.from_date or not f.to_date:
		d = _hari_terakhir(pfs)
		f.from_date, f.to_date = f.from_date or d["from_date"], f.to_date or d["to_date"]
	return getdate(f.from_date), getdate(f.to_date), pfs


def _ember(kolom, batas) -> str:
	"""A SQL CASE that gives `kolom`'s bucket index in `batas`."""
	return "case " + " ".join(f"when {kolom} {t} then {i}" for i, (_, t) in enumerate(batas) if t) + f" else {len(batas) - 1} end"


# per (day, BPT): the cards' and charts' sums, then the two histograms' buckets; one scan of the range (four before
# 2026-11-19: per day, per BPT and each histogram). Day and BPT totals are added up in Python from these rows.
_JUMLAH = ("n", "lulus", "afkir", "gas", "bergas", "bocor", "blast", "r1", "sebelum", "cat", "dicat", "uji", *ALASAN)
# Rekonsiliasi (Abel 2026-12-08, the PETRAS proposal's pages 12-13): cylinders in against the machines' own cycle counts.
# The app has no machine counter, so a sample BPT's (bpt_data_contoh) cycles are its retests plus a gap fixed per BPT,
# day and machine (DATA CONTOH, nothing stored, as Laporan SPBE); a real BPT gets none: invented figures would lie.
MESIN = (("evak", "Evakuasi gas"), ("uji", "Uji tekan"))
SELISIH = ((0.55, 0), (0.80, -1), (0.92, -2), (0.97, -3), (1.0, 1))  # (cumulative chance, cycles missing or extra)


def _acak(*bagian) -> random.Random:
	return random.Random(zlib.crc32("|".join(map(str, ("rekonsiliasi", *bagian))).encode()))


def selisih(pf, tanggal, mesin) -> int:
	"""A sample BPT's machine cycles minus the cylinders it should have cycled, that day."""
	r = _acak(pf, tanggal, mesin).random()
	return next(d for p, d in SELISIH if r < p)


@frappe.whitelist(methods=["GET"])
def data(from_date=None, to_date=None, plant_floor=None) -> dict:
	"""Cards and charts for the range (default: hari_terakhir) at the user's BPTs (all of them, or `plant_floor`).
	Cached per BPT list and dates (bpt/ingatan.py): every user with the same BPTs shares one answer for a minute."""
	akses.wajib("dasbor")
	pfs = [p for p in bpt_terlihat() if not plant_floor or p == plant_floor]
	return ingatan.ingat("dasbor", [pfs, from_date, to_date], lambda: _data(pfs, from_date, to_date))


def _data(pfs, from_date, to_date) -> dict:
	dari, sampai, pfs = lingkup({"from_date": from_date, "to_date": to_date}, pfs)
	c = frappe._dict(dari=dari, sampai=sampai, hari=[], bpt=[], gas=[0] * len(GAS), cat=[0] * len(CAT), rekon={}, jam=None)
	if pfs:
		v = {"pfs": pfs, "dari": dari, "sampai": sampai}
		w = "plant_floor in %(pfs)s and tanggal between %(dari)s and %(sampai)s"
		# afkir before the blast. ponytail: the default line's order; SMD weighs before it blasts, so its few Berat afkirs
		# (~4 %, v0.0.78) count as blasted here and in peran._cek_dasbor. Per-BPT order (Workstation.bpt_kunci) if that matters.
		lewat = "ifnull(alasan_afkir, '') in ('Bocor', 'Pengembangan')"
		kolom = f"""count(*) n, sum(status = 'Lulus') lulus, sum(status = 'Afkir') afkir, sum(gas_dibuang) gas,
			sum(gas_dibuang > 0) bergas, sum(alasan_afkir = 'Bocor') bocor, sum(not {lewat} and ifnull(kelas, '') != 'R1') blast,
			sum(not {lewat} and kelas = 'R1') r1, sum({lewat}) sebelum, sum(tebal_cat) cat, sum(tebal_cat > 0) dicat,
			sum(p1 > 0) uji, """ + ", ".join(f"sum(alasan_afkir = '{a}') `{a}`" for a in ALASAN)
		ember = "".join(f", sum(({_ember('gas_dibuang', GAS)}) = {i}) g{i}" for i in range(len(GAS)))
		ember += "".join(f", sum(tebal_cat > 0 and ({_ember('tebal_cat', CAT)}) = {i}) c{i}" for i in range(len(CAT)))
		baris = frappe.db.sql(f"select tanggal, plant_floor, {kolom}{ember} from `tabRetest Tabung` where {w} group by tanggal, plant_floor", v, as_dict=True)
		hari, bpt = {}, {}
		contoh = set(frappe.get_all("Plant Floor", filters={"name": ("in", pfs), "bpt_data_contoh": 1}, pluck="name"))
		for r in baris:
			if r.plant_floor in contoh:  # one rekonsiliasi row per day, over the sample BPTs only
				k = c.rekon.setdefault(r.tanggal, frappe._dict(tanggal=r.tanggal, masuk=0, evak=0, harap_uji=0, uji=0))
				k.masuk += int(r.n)
				k.harap_uji += int(r.uji or 0)
				k.evak += max(0, int(r.n) + selisih(r.plant_floor, r.tanggal, "evak"))
				k.uji += max(0, int(r.uji or 0) + selisih(r.plant_floor, r.tanggal, "uji"))
			for kelompok, k, ikut in ((hari, r.tanggal, "tanggal"), (bpt, r.plant_floor, "plant_floor")):
				t = kelompok.setdefault(k, frappe._dict({ikut: k, **dict.fromkeys(_JUMLAH, 0)}))
				for j in _JUMLAH:
					t[j] += float(r[j] or 0)
			for i in range(len(GAS)):
				c.gas[i] += int(r[f"g{i}"] or 0)
			for i in range(len(CAT)):
				c.cat[i] += int(r[f"c{i}"] or 0)
		c.hari = [hari[k] for k in sorted(hari)]
		c.bpt = list(bpt.values())
		kode = dict(frappe.get_all("Plant Floor", filters={"name": ("in", pfs)}, fields=["name", "bpt_kode"], as_list=True))
		for b in c.bpt:
			b.kode = kode.get(b.plant_floor) or b.plant_floor
		c.bpt.sort(key=lambda b: pfs.index(b.plant_floor))  # oldest BPT first, as everywhere else
		if c.rekon:
			c.jam = _per_jam(sorted(contoh), max(c.rekon))
	c.rekon = [c.rekon[k] for k in sorted(c.rekon)]
	t = frappe._dict({k: sum(float(h[k] or 0) for h in c.hari) for k in ("n", "gas", "bergas", "bocor", "blast", "cat", "dicat")})
	kartu = [
		{"label": "Gas dibuang", "value": f"{_angka(t.gas, 1)} kg", "indicator": "Blue"},
		{"label": "Gas rata-rata", "value": f"{_angka(t.gas / t.n if t.n else 0, 3)} kg/tabung", "indicator": "Blue"},
		{"label": "Tabung datang bergas", "value": _persen(t.bergas, t.n), "indicator": "Blue"},
		{"label": "Tabung bocor", "value": f"{_angka(t.bocor)} ({_persen(t.bocor, t.n)})", "indicator": "Red"},
		{"label": "Tabung di-sandblast", "value": _angka(t.blast), "indicator": "Grey"},
		{"label": "Tebal cat rata-rata", "value": f"{_angka(t.cat / t.dicat if t.dicat else 0, 1)} µm", "indicator": "Green"},
	]
	if c.rekon:
		masuk, evak, harap_uji, uji = (sum(k[x] for k in c.rekon) for x in ("masuk", "evak", "harap_uji", "uji"))
		warna = lambda s: "Red" if s else "Green"  # noqa: E731
		kartu[:0] = [
			{"label": "Tabung masuk (BPT contoh)", "value": _angka(masuk), "indicator": "Blue"},
			{"label": "Siklus mesin evakuasi", "value": _angka(evak), "indicator": "Blue"},
			{"label": "Selisih evakuasi", "value": _angka(abs(masuk - evak)), "indicator": warna(masuk - evak)},
			{"label": "Selisih uji tekan", "value": _angka(abs(harap_uji - uji)), "indicator": warna(harap_uji - uji)},
		]
	return {"from_date": str(dari), "to_date": str(sampai), "ada": bool(c.hari), "kartu": kartu, "grafik": [g for g in (f(c) for f in GRAFIK) if g]}


def _per_jam(contoh, tanggal) -> dict:
	"""{hour: [cylinders in, evakuasi cycles]} on `tanggal` at the sample BPTs, by `waktu_baca`'s hour. Each BPT's day gap
	(`selisih`) lands on hours drawn by its own seed, so the hours add up to the day's figures."""
	jam = {}
	baris = frappe.db.sql("""select plant_floor, hour(waktu_baca) j, count(*) n from `tabRetest Tabung`
		where plant_floor in %s and tanggal = %s and waktu_baca is not null group by plant_floor, j""", [contoh, tanggal], as_dict=True)
	per_bpt = {}
	for r in baris:
		per_bpt.setdefault(r.plant_floor, {})[r.j] = int(r.n)
		j = jam.setdefault(r.j, [0, 0])
		j[0] += int(r.n)
		j[1] += int(r.n)
	for pf, n in per_bpt.items():
		d, rng = selisih(pf, tanggal, "evak"), _acak(pf, tanggal, "jam")
		for _ in range(abs(d)):
			ada = [h for h in sorted(n) if d > 0 or n[h] > 0]
			if not ada:
				break
			h = rng.choice(ada)
			n[h] += 1 if d > 0 else -1
			jam[h][1] += 1 if d > 0 else -1
	return {h: jam[h] for h in sorted(jam)}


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
	return {"bagian": "Ringkasan", "judul": "Lulus dan afkir per hari", "keterangan": "Semua tabung yang diretest", "type": "bar",
		"data": {"labels": _hari(c), "datasets": [{"name": "Lulus", "values": _nilai(c.hari, "lulus")}, {"name": "Afkir", "values": _nilai(c.hari, "afkir")}]},
		"colors": [HIJAU, MERAH], "barOptions": {"stacked": 1}, **HARIAN}


def afkir_alasan(c):
	return {"bagian": "Ringkasan", "judul": "Afkir menurut alasan", "keterangan": "Dihitung dari pemeriksaan pertama yang gagal",
		"type": "bar", "data": {"labels": list(ALASAN), "datasets": [{"name": "Afkir", "values": [sum(int(h[a] or 0) for h in c.hari) for a in ALASAN]}]},
		"colors": [MERAH]}


def rekon_jam(c):
	if not c.jam:
		return None
	jam, masuk, mesin = list(c.jam), [], []
	for h in jam:
		masuk.append((masuk[-1] if masuk else 0) + c.jam[h][0])
		mesin.append((mesin[-1] if mesin else 0) + c.jam[h][1])
	return {"bagian": "Rekonsiliasi", "judul": f"Tabung masuk vs siklus mesin, {formatdate(c.rekon[-1].tanggal, 'dd-MM-yyyy')}",
		"keterangan": "Kumulatif per jam; siklus mesin evakuasi gas. DATA CONTOH: BPT contoh saja",
		"type": "line", "data": {"labels": [f"{h:02d}" for h in jam], "datasets": [{"name": "Tabung masuk", "values": masuk},
			{"name": "Siklus mesin", "values": mesin}]}, "colors": [MERAH, BIRU], "lineOptions": {"dotSize": 4}}


def rekon_hari(c):
	if not c.rekon:
		return None
	return {"bagian": "Rekonsiliasi", "judul": "Selisih per hari per mesin", "keterangan":
		"Siklus mesin dibanding tabung yang semestinya lewat; R2 dan tabung bocor tidak diuji tekan. DATA CONTOH: BPT contoh saja",
		"type": "bar", "data": {"labels": [formatdate(k.tanggal, "dd-MM") for k in c.rekon], "datasets": [
			{"name": "Evakuasi gas", "values": [abs(k.masuk - k.evak) for k in c.rekon]},
			{"name": "Uji tekan", "values": [abs(k.harap_uji - k.uji) for k in c.rekon]}]},
		"colors": [BIRU, MERAH], **HARIAN}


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


GRAFIK = [lolos_afkir, afkir_alasan, rekon_jam, rekon_hari, gas_per_hari, gas_per_bpt, gas_sebaran, bocor_per_hari, bocor_per_bpt, blast_per_hari, blast_per_bpt, cat_sebaran, cat_per_bpt]
