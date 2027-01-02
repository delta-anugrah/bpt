"""The reports behind the screens' "Unduh" button (Abel 2026-12-24: the table alone was too thin to hand in as a report).

`susun(laporan, saringan)` returns the spec `laporan.pdf`/`xlsx` render: key figures, a summary in sentences, recaps
with charts, the full detail with totals, notes and signature boxes. Every row is read here, as the asking user, by the
screen's own read (`spbe_laporan.data`, `dokumen_spbe._baris`, `master_spbe.daftar`, the script reports) or by
`frappe.get_list`, behind the screen's own Setelan Akses switch: the browser sends only its filters, so a file holds
what the database holds, never figures typed into a request. Every sentence is computed; nothing is guessed.
"""

from collections import Counter, defaultdict

import frappe
from babel.dates import format_date, format_datetime
from frappe.utils import add_days, cint, date_diff, get_datetime, getdate, now_datetime, today
from frappe.utils.xlsxutils import ILLEGAL_CHARACTERS_RE

from bpt import akses, replikasi
from bpt.laporan import angka

MAKS_BARIS = 5000  # detail rows
MAKS_HARI = 366  # a visit report's period
MAKS_SEL = 500  # characters per cell
GRAFIK = 15  # bars a chart shows; its table lists them all
# WeasyPrint's time and memory follow the cells: 1,000 rows x 12 took 10 s and 400 MB over the baseline, past a small
# server's 450 MB container (leak hunt 2026-12-23), so a PDF prints this much of the detail and Excel holds the rest
MAKS_PDF_SEL = 3000
MAKS_PDF_HURUF = 200_000


# ---------- building blocks ----------


def _aman(v):
	"""A cell openpyxl takes: no control character (it raises), never a huge text."""
	return ILLEGAL_CHARACTERS_RE.sub("", v)[:MAKS_SEL] if isinstance(v, str) else v


def _persen(a, b) -> float:
	return round(100 * a / b, 2) if b else 0


def _p(a, b) -> str:
	return f"{angka(_persen(a, b))}%"


def _tgl(d) -> str:
	return format_date(getdate(d), "d MMMM yyyy", locale="id")


def _periode(a, b) -> str:
	return _tgl(a) if getdate(a) == getdate(b) else f"{_tgl(a)} s.d. {_tgl(b)}"


def _kpi(judul, nilai, ket="", nada="") -> dict:
	return {"judul": judul, "nilai": nilai, "ket": ket, "nada": nada}


def _bagian(judul, kolom, baris, ket="", tampil="tabel", nilai=(), total=True, grafik_saja=False) -> dict | None:
	"""One section. `kolom`: (label, kind), kind "" text, "n" a number summed in the total row, "x" a number that is not
	(an average, a rate); `total` False leaves the row out, a dict {column: value} fills its "x" cells. A chart draws
	the `nilai` columns against the first. Columns empty in every row are dropped, so no report prints a blank one.
	`grafik_saja`: the PDF leaves the table to Excel. None without rows."""
	if not baris:
		return None
	baris = [[_aman(v) for v in r] for r in baris]
	terpotong, semua = len(baris) > MAKS_BARIS, baris
	jumlah = []
	for j, (_, k) in enumerate(kolom):
		jumlah.append(round(sum(r[j] or 0 for r in semua), 2) if k == "n" else (total.get(j) if isinstance(total, dict) else None))
	baris = baris[:MAKS_BARIS]
	pakai = [j for j in range(len(kolom)) if j == 0 or j in nilai or any(r[j] not in (None, "") for r in semua)]
	baru = {j: i for i, j in enumerate(pakai)}
	desimal = [max((len(str(round(r[j], 2)).partition(".")[2].rstrip("0")) for r in semua if isinstance(r[j], float)), default=0) for j in range(len(kolom))]
	jumlah[0] = "Total"
	if len(semua) < 2 or not any(k == "n" for _, k in kolom):
		total = False
	return {
		"judul": judul, "keterangan": _aman(ket), "tampil": tampil, "grafik_saja": grafik_saja, "kolom": [kolom[j][0] for j in pakai],
		"angka": [kolom[j][1] != "" for j in pakai], "agregat": [kolom[j][1] != "" for j in pakai],
		"desimal": [desimal[j] for j in pakai], "label": 0 if nilai else None, "nilai": [baru[j] for j in nilai], "grafik_maks": GRAFIK if tampil == "batang" and not grafik_saja else None,
		"baris": [[r[j] for j in pakai] for r in baris], "jumlah": len(baris), "terpotong": terpotong,
		"total": [jumlah[j] for j in pakai] if total is not False else None,
	}


def _nomor(baris) -> list:
	return [[i, *r] for i, r in enumerate(baris, 1)]


def _rinci(judul, kolom, baris, ket="", **k) -> dict | None:
	"""A detail table, its rows numbered."""
	b = _bagian(judul, [("No", ""), *kolom], _nomor(baris), ket, **k)
	if b and b["total"]:
		b["total"][0] = ""
		b["total"][1] = "Total"
	return b


def _rekap(baris, kunci, hitung) -> list:
	"""[[key, *hitung(rows of the key)]], the biggest second column first."""
	per = defaultdict(list)
	for b in baris:
		per[kunci(b) or "(tidak diisi)"].append(b)
	return sorted(([k, *hitung(v)] for k, v in per.items()), key=lambda r: (-(r[1] or 0), str(r[0])))


def _n(baris, f) -> int:
	return sum(1 for b in baris if f(b))


def _batas_pdf(bagian) -> None:
	"""Share the PDF's cells and characters over the sections, in order: the recaps come first and stay whole."""
	sel, huruf = MAKS_PDF_SEL, MAKS_PDF_HURUF
	for b in bagian:
		n = 0
		if b["grafik_saja"]:
			b["maks_pdf"] = len(b["baris"])
			continue
		for r in b["baris"]:
			sel -= len(r)
			huruf -= sum(len(str(v)) for v in r if v is not None)
			if sel < 0 or huruf < 0:
				break
			n += 1
		b["maks_pdf"] = n


def _filter(saringan, nama: str, maks: int = 140) -> str | None:
	v = saringan.get(nama)
	if v in (None, ""):
		return None
	if not isinstance(v, str) or len(v) > maks:
		raise ValueError("Filter tidak sah.")
	return v


def _hari(saringan, nama: str):
	v = _filter(saringan, nama, 10)
	try:
		return getdate(v) if v else None
	except Exception:
		frappe.clear_messages()
		raise ValueError("Tanggal tidak sah.") from None


# Master SPBE's own words (master_spbe.bundle.js)
KATA = {
	"ACTIVE": "Aktif", "INACTIVE": "Nonaktif", "BLOCKED": "Diblokir", "TRANSPORTER": "Transportir", "AGENT": "Agen",
	"AMT": "AMT (skid tank)", "DRIVER": "AMT (truk agen)", "OWNER": "Milik sendiri",
}


def _label(kode) -> str:
	"""A stored code in the screens' words."""
	from bpt.asisten import KATA_KODE
	from bpt.spbe import label

	return KATA.get(kode) or KATA_KODE.get(kode) or (label(kode) if kode else "")


def _daftar(nama: list, maks: int = 3) -> str:
	return ", ".join(nama[:maks]) + (f" dan {len(nama) - maks} lainnya" if len(nama) > maks else "")


# ---------- Laporan SPBE: the scales' recap ----------


def timbangan(s) -> dict:
	from bpt import spbe_laporan

	dari, sampai = _hari(s, "dari"), _hari(s, "sampai")
	d = spbe_laporan.data(dari and str(dari), sampai and str(sampai), _filter(s, "plant_floor"))  # behind `spbe_live`
	b = [frappe._dict(x) for x in d["baris"]]
	if not b:
		raise ValueError("Belum ada SPBE yang bisa Anda lihat.")
	jum = lambda rows, k: sum(r[k] for r in rows)  # noqa: E731
	rata = lambda rows, k, bobot: round(sum(r[k] * r[bobot] for r in rows) / (jum(rows, bobot) or 1), 2)  # noqa: E731
	gas = lambda rows: round(sum(r.dimuat * r.rata_gas for r in rows) / 1000, 1)  # noqa: E731

	def angka2(rows):
		t = jum(rows, "ditimbang")
		return [
			t, jum(rows, "tolak_kosong"), _persen(jum(rows, "tolak_kosong"), t), jum(rows, "diisi"), jum(rows, "kurang_isi"),
			_persen(jum(rows, "kurang_isi"), jum(rows, "diisi")), jum(rows, "bocor"), _persen(jum(rows, "bocor"), jum(rows, "diisi")),
			jum(rows, "dimuat"), rata(rows, "rata_gas", "ditimbang"), gas(rows),
		]

	kolom = [
		("Ditimbang kosong", "n"), ("Kosong < 4,95 kg", "n"), ("% ditolak", "x"), ("Diisi", "n"), ("Isi < 7,98 kg", "n"),
		("% diisi ulang", "x"), ("Bocor", "n"), ("% bocor", "x"), ("Dimuat ke truk", "n"), ("Rata-rata gas (kg)", "x"),
		("Perkiraan gas (ton)", "n"),
	]
	semua = angka2(b)
	total = {3: semua[2], 6: semua[5], 8: semua[7], 10: semua[9]}
	hari = sorted({r.tanggal for r in b})
	per_hari = [[getdate(t), *angka2([r for r in b if r.tanggal == t])] for t in hari]
	per_spbe = _rekap(b, lambda r: r.plant_floor, angka2)
	ramai, sepi = max(per_hari, key=lambda r: r[9]), min(per_hari, key=lambda r: r[9])
	ringkas = [
		f"Selama {len(hari)} hari, {angka(semua[0])} tabung kosong ditimbang dan {angka(semua[8])} tabung isi dimuat ke truk, rata-rata {angka(round(semua[8] / len(hari)))} tabung per hari.",
		f"{angka(semua[1])} tabung ({angka(semua[2])}%) dikembalikan ke truk karena berat kosongnya di bawah 4,95 kg.",
		f"{angka(semua[4])} tabung ({angka(semua[5])}% dari yang diisi) kurang dari 7,98 kg dan diisi ulang; {angka(semua[6])} tabung ({angka(semua[7])}%) bocor di leak test.",
		f"Rata-rata isi gas {angka(semua[9])} kg per tabung, perkiraan gas yang dimuat {angka(semua[10])} ton.",
	]
	if len(hari) > 1:
		ringkas.append(f"Hari tersibuk {_tgl(ramai[0])} ({angka(ramai[9])} tabung dimuat), hari paling sepi {_tgl(sepi[0])} ({angka(sepi[9])} tabung).")
	if len(per_spbe) > 1:
		tinggi = max(per_spbe, key=lambda r: r[6])
		ringkas.append(f"Muatan terbanyak dari {per_spbe[0][0]} ({_p(per_spbe[0][9], semua[8])} dari total). Tabung diisi ulang tertinggi di {tinggi[0]} ({angka(tinggi[6])}%).")
	pf = _filter(s, "plant_floor")
	return {
		"judul": "Laporan Rekap Timbangan SPBE", "cakupan": pf or f"Semua SPBE ({len(d['spbe'])})",
		"periode": _periode(d["dari"], d["sampai"]), "contoh": True, "mendatar": True, "ringkas": ringkas,
		"kpi": [
			_kpi("Ditimbang kosong", semua[0], "tabung"), _kpi("Diisi", semua[3], "tabung"),
			_kpi("Dimuat ke truk", semua[8], "tabung", "baik"), _kpi("Ditolak saat kosong", semua[1], f"{angka(semua[2])}% dari ditimbang", "awas"),
			_kpi("Diisi ulang", semua[4], f"{angka(semua[5])}% dari diisi", "awas"), _kpi("Bocor", semua[6], f"{angka(semua[7])}% dari diisi", "buruk"),
		],
		"bagian": [
			_bagian("Tren harian", [("Tanggal", ""), *kolom], per_hari, "Grafik: tabung dimuat ke truk per hari.", "garis", [9], total) if len(hari) > 1 else None,
			_bagian("Mutu pengisian per hari", [("Tanggal", ""), ("% ditolak", "x"), ("% diisi ulang", "x"), ("% bocor", "x")],
				[[r[0], r[3], r[6], r[8]] for r in per_hari], "Persentase tabung yang tidak lulus timbangan atau leak test.", "garis", [1, 2, 3], False, True) if len(hari) > 1 else None,
			_bagian("Rekap per SPBE", [("SPBE", ""), *kolom], per_spbe, "Grafik: tabung dimuat ke truk per SPBE.", "batang", [9], total) if len(per_spbe) > 1 else None,
			_rinci("Rincian harian per SPBE", [("Tanggal", ""), ("SPBE", ""), *kolom, ("Rata-rata kosong (kg)", "x"), ("Rata-rata isi (kg)", "x")],
				[[getdate(r.tanggal), r.plant_floor, *angka2([r]), r.rata_kosong, r.rata_isi] for r in b],
				total={j + 2: v for j, v in total.items()}),
		],
		"catatan": [
			"Angka di laporan ini simulasi (DATA CONTOH), belum dari timbangan SPBE.",
			"Tabung kosong di bawah 4,95 kg dikembalikan ke truk. Tabung isi di bawah 7,98 kg diisi ulang lalu tetap dimuat.",
			"Tabung bocor tidak dimuat: Dimuat = Diisi dikurangi Bocor.",
			"Timbangan belum membaca ID tabung, jadi yang tercatat jumlah dan rata-rata, bukan berat tiap tabung.",
			"Perkiraan gas = tabung dimuat x rata-rata gas per tabung pada hari itu.",
		],
	}


# ---------- Data Kendaraan: truck visits ----------


def _menit(k):
	if not k.gate_in_at or not k.gate_out_at:
		return None
	return max(0, round((get_datetime(k.gate_out_at) - get_datetime(k.gate_in_at)).total_seconds() / 60))


def _lama(m) -> str:
	m = round(m)
	return f"{m} menit" if m < 60 else f"{m // 60} jam {m % 60} menit"


def _spbe_pilih(s) -> frappe._dict:
	"""The gate row the screen shows, among those the user reads."""
	from bpt import spbe

	akses.wajib("data_kendaraan")
	if not set(frappe.get_roles()) & set(spbe.PERAN_DATA):
		frappe.throw("Tidak diizinkan.", frappe.PermissionError)
	kode = _filter(s, "spbe")
	baris = frappe.get_list("SPBE", filters={"name": kode}, fields=["name", "nama_spbe", "mor"], limit_page_length=1) if kode else []
	if not baris:
		raise ValueError("Pilih SPBE dulu.")
	return baris[0]


def _nomor_dok(v) -> str:
	"""Type and number; most numbers already start with their type ("SPA/2612/1")."""
	jenis, nomor = v.document_type or "", v.document_number or ""
	return nomor if nomor.upper().startswith(jenis) else f"{jenis} {nomor}".strip()


def kunjungan(s) -> dict:
	from bpt.spbe import HIDUP

	g = _spbe_pilih(s)
	sampai = _hari(s, "sampai") or getdate(today())
	dari = _hari(s, "dari") or getdate(add_days(sampai, -6))
	dari, sampai = min(dari, sampai), max(dari, sampai)
	if date_diff(sampai, dari) >= MAKS_HARI:
		raise ValueError(f"Periode paling lama {MAKS_HARI} hari.")
	rentang = ["between", [f"{dari} 00:00:00", f"{sampai} 23:59:59.999999"]]
	baca = lambda dt, kolom, fields, urut: frappe.get_list(  # noqa: E731
		dt, filters={"spbe": g.name, kolom: rentang, **(HIDUP if dt != "Mutasi Stok SPBE" else {})}, fields=fields,
		order_by=urut, limit_page_length=MAKS_BARIS + 1,
	)
	k = baca("Kunjungan SPBE", "gate_in_at", [
		"name", "plate", "company_name", "driver_name", "vehicle_type", "flow", "state", "gate_in_at", "gate_out_at", "document_type",
		"document_number", "in_attempt_id", "out_attempt_id", "bast_number", "bast_kg", "cylinders_in", "cylinders_out", "gi_number", "simulasi",
	], "gate_in_at asc")
	ov = baca("Override SPBE", "created_at", ["attempt_id", "hold_code", "action", "reason", "plate", "created_at"], "created_at asc")
	ks = baca("Ketidaksesuaian SPBE", "created_at", ["visit_id", "check_code", "gate", "decision", "reason", "decided_at", "created_at"], "created_at asc")
	mu = baca("Mutasi Stok SPBE", "waktu", ["waktu", "jenis", "product", "cylinders", "kg", "document_number", "plate"], "waktu asc")
	if max(len(k), len(ov), len(ks), len(mu)) > MAKS_BARIS:  # cut, the totals would be wrong without a word
		raise ValueError(f"Lebih dari {MAKS_BARIS} catatan. Persempit periodenya.")
	if not (k or ov or ks or mu):
		raise ValueError(f"Tidak ada kunjungan pada {_periode(dari, sampai)}.")
	per_upaya = defaultdict(list)
	for o in ov:
		per_upaya[o.attempt_id].append(o)
	for v in k:
		v.menit = _menit(v)
		v.tahan = [o for a in (v.in_attempt_id, v.out_attempt_id) if a for o in per_upaya.get(a, [])]
	plat = {v.name: v.plate for v in k}
	tangki, agen, sendiri = (lambda v, x=x: v.vehicle_type == x for x in ("SKID_TANK", "AGENT_TRUCK", "OWNER"))
	rata = lambda rows: (lambda m: round(sum(m) / len(m)) if m else None)([v.menit for v in rows if v.menit is not None])  # noqa: E731
	hitung = lambda rows: [  # noqa: E731
		len(rows), _n(rows, tangki), _n(rows, agen), _n(rows, sendiri), len({v.plate for v in rows if v.plate}), rata(rows), _n(rows, lambda v: v.tahan),
	]
	kolom = [("Kunjungan", "n"), ("Skid tank", "n"), ("Truk agen", "n"), ("Milik sendiri", "n"), ("Truk berbeda", "x"), ("Rata-rata durasi (menit)", "x"), ("Kunjungan ditahan", "n")]
	semua = hitung(k)
	total = {5: semua[4], 6: semua[5]}
	hari = [getdate(add_days(dari, i)) for i in range(date_diff(sampai, dari) + 1)]
	per_tgl = defaultdict(list)
	for v in k:
		per_tgl[getdate(v.gate_in_at)].append(v)
	per_hari = [[t, *hitung(per_tgl[t])] for t in hari]
	jam = Counter(get_datetime(v.gate_in_at).hour for v in k)
	per_jam = [[f"{j:02d}.00", jam[j]] for j in range(min(jam), max(jam) + 1)] if jam else []
	per_pt = _rekap(k, lambda v: v.company_name, hitung)
	selesai, dalam, batal = (_n(k, lambda v, x=x: v.state == x) for x in ("COMPLETED", "IN_SITE", "CANCELLED"))
	lama = max((v for v in k if v.menit is not None), key=lambda v: v.menit, default=None)
	izin, tolak = _n(ov, lambda o: o.action == "ALLOW"), _n(ov, lambda o: o.action == "REJECT")
	sim, bast = _n(k, lambda v: v.simulasi), sum(v.bast_kg or 0 for v in k)
	ringkas = [f"{angka(len(k))} kunjungan truk tercatat dalam {len(hari)} hari: {semua[1]} skid tank, {semua[2]} truk agen dan {semua[3]} truk milik sendiri, dari {len(per_pt)} perusahaan dan {semua[4]} truk berbeda."]
	if k:
		ringkas.append(f"{selesai} kunjungan selesai, {dalam} truk belum tercatat keluar, {batal} dibatalkan.")
	if lama:
		ringkas.append(f"Rata-rata truk berada di lokasi {_lama(semua[5])}. Paling lama {_lama(lama.menit)}, truk {lama.plate or '-'} pada {_tgl(lama.gate_in_at)}.")
	if len(hari) > 1 and k:
		r = max(per_hari, key=lambda x: x[1])
		ringkas.append(f"Hari tersibuk {_tgl(r[0])} dengan {r[1]} kunjungan; jam masuk teramai pukul {max(jam, key=lambda j: (jam[j], -j)):02d}.00.")
	if len(per_pt) > 1:
		ringkas.append(f"Kunjungan terbanyak dari {per_pt[0][0]}: {per_pt[0][1]} ({_p(per_pt[0][1], len(k))}).")
	ringkas.append(
		f"Petugas gate memutuskan {len(ov)} penahanan: {izin} diizinkan, {tolak} ditolak." if ov else "Tidak ada truk yang ditahan di gate pada periode ini."
	)
	status = lambda v: _label(v.state) + (" (simulasi)" if v.simulasi else "")  # noqa: E731
	mutasi = _rekap(mu, lambda m: f"{_label(m.jenis)} · {_label(m['product']) or '-'}", lambda r: [len(r), sum(m.cylinders or 0 for m in r), round(sum(m.kg or 0 for m in r), 2)])
	return {
		"judul": f"Laporan Kunjungan Truk {g.nama_spbe or g.name}", "cakupan": f"{g.nama_spbe or g.name} ({g.mor or '-'})",
		"periode": _periode(dari, sampai), "contoh": bool(k) and sim == len(k), "mendatar": True, "ringkas": ringkas,
		"kpi": [
			_kpi("Kunjungan", len(k), f"{angka(round(len(k) / len(hari), 1))} per hari"), _kpi("Selesai", selesai, _p(selesai, len(k)), "baik"),
			_kpi("Belum keluar", dalam, "truk", "awas" if dalam else ""),
			_kpi("Rata-rata durasi", _lama(semua[5]) if semua[5] is not None else "-", "masuk sampai keluar"),
			_kpi("Penahanan di gate", len(ov), f"{izin} diizinkan, {tolak} ditolak", "awas" if ov else ""),
			_kpi("Diterima (BAST)", round(bast, 2), "kg") if bast else _kpi("Ketidaksesuaian", len(ks), "laporan", "buruk" if ks else ""),
		],
		"bagian": [
			_bagian("Kunjungan per hari", [("Tanggal", ""), *kolom], per_hari, "Dihitung dari tanggal masuk gate.", "garis" if len(hari) > GRAFIK else "batang", [2, 3, 4], total) if len(hari) > 1 and k else None,
			_bagian("Jam masuk truk", [("Jam", ""), ("Kunjungan", "n")], per_jam, "Jumlah truk masuk per jam, seluruh periode.", "batang", [1], grafik_saja=True),
			_bagian("Rekap per perusahaan", [("Perusahaan", ""), *kolom], per_pt, f"Grafik: paling banyak {GRAFIK} perusahaan teratas.", "batang", [1], total),
			_bagian("Stok masuk dan keluar", [("Mutasi", ""), ("Catatan", "n"), ("Tabung", "n"), ("Berat (kg)", "n")], mutasi, "Dari buku stok SPBE (GR dan GI).", total=False),
			_bagian("Alasan penahanan", [("Alasan", ""), ("Jumlah", "n"), ("Diizinkan", "n"), ("Ditolak", "n")],
				_rekap(ov, lambda o: _label(o.hold_code), lambda r: [len(r), _n(r, lambda o: o.action == "ALLOW"), _n(r, lambda o: o.action == "REJECT")])),
			_rinci("Rincian penahanan", [("Waktu", ""), ("Plat", ""), ("Alasan ditahan", ""), ("Keputusan", ""), ("Keterangan petugas", "")],
				[[o.created_at, o.plate, _label(o.hold_code), _label(o.action), o.reason] for o in ov]),
			_rinci("Rincian ketidaksesuaian", [("Waktu", ""), ("Plat", ""), ("Gate", ""), ("Pemeriksaan", ""), ("Keputusan", ""), ("Keterangan", "")],
				[[x.decided_at or x.created_at, plat.get(x.visit_id), {"IN": "Masuk", "OUT": "Keluar"}.get(x.gate, x.gate), _label(x.check_code), _label(x.decision), x.reason] for x in ks]),
			_rinci("Rincian kunjungan", [
				("Masuk", ""), ("Keluar", ""), ("Durasi (menit)", "x"), ("Plat", ""), ("Perusahaan", ""), ("AMT", ""), ("Jenis", ""), ("Status", ""),
				("Dokumen", ""), ("BAST", ""), ("BAST (kg)", "n"), ("Tabung masuk", "n"), ("Tabung keluar", "n"), ("No. GI", ""), ("Penahanan", ""),
			], [[
				v.gate_in_at, v.gate_out_at, v.menit, v.plate, v.company_name, v.driver_name, _label(v.vehicle_type), status(v),
				_nomor_dok(v), v.bast_number, v.bast_kg or None, v.cylinders_in or None,
				v.cylinders_out or None, v.gi_number, "; ".join(f"{_label(o.hold_code)}: {_label(o.action)}" for o in v.tahan),
			] for v in k], "Urut waktu masuk."),
		],
		"catatan": [
			"Sumber: catatan gate SPBE yang sudah terkirim ke BPT Auto saat laporan dibuat.",
			"Durasi dihitung dari jam masuk sampai jam keluar gate; truk yang belum keluar tidak ikut rata-rata.",
			"Kolom yang tidak ada isinya sama sekali pada periode ini tidak ditampilkan.",
			*([f"{sim} kunjungan adalah simulasi, bukan truk sungguhan."] if sim else []),
		],
	}


# ---------- Kejadian Gate: vehicles through the gate, with or without the process ----------


def kejadian_gate(s) -> dict:
	from bpt import kejadian

	kejadian.jaga_salinan()
	g = _spbe_pilih(s)
	dari, sampai = _hari(s, "dari"), _hari(s, "sampai")
	try:
		dari, sampai = kejadian._rentang(dari, sampai)
	except frappe.ValidationError:
		frappe.clear_messages()
		raise ValueError("Tanggal tidak sah.") from None
	d = kejadian._hitung(g.name, dari, sampai)  # not laporan's cached answer: the figures must match the rows below
	k, periode = d["kartu"], _periode(dari, sampai)
	if not d["sejak"]:
		raise ValueError("Gate ini belum mengirim kejadian.")
	mulai = "" if d["utuh"] else f"Catatan yang tersimpan mulai {_tgl(d['sejak'])}."
	if not k["total"] and not d["buta_menit"]:
		raise ValueError(f"Tidak ada kendaraan lewat pada {periode}. {mulai}".strip())
	CARA, ARAH = kejadian.LABEL["opened_by"], kejadian.LABEL["direction"]
	tanpa = frappe.get_list(
		kejadian.DT,
		filters=[
			["spbe", "=", g.name], ["code", "=", "PASSAGE"], *kejadian._saring_keadaan("NO", kejadian._dicek(g.name)),
			["at", ">=", f"{dari} 00:00:00"], ["at", "<", f"{add_days(sampai, 1)} 00:00:00"],
		],
		fields=["at", "plate", "tag_plate", "company_name", "vehicle_id", "direction", "opened_by"],
		order_by="at asc, name asc", limit_page_length=MAKS_BARIS + 1,
	)
	per_jam, tiga = d["per"] == "jam", [(kejadian.LABEL["process"][x], "n") for x in ("YES", "NO", "UNKNOWN")]
	nilai = lambda r: [r["proses"], r["tanpa"], r["belum"]]  # noqa: E731
	ya = lambda x: "Ya" if x else "Tidak"  # noqa: E731
	banding = lambda n: "" if mulai else f"{angka(d['banding'][n])} di periode sebelumnya"  # noqa: E731
	ringkas = [f"{angka(k['total'])} kendaraan lewat gate: {angka(k['proses'])} lewat proses, {angka(k['tanpa'])} tanpa proses ({_p(k['tanpa'], k['total'])}), {angka(k['belum'])} belum pasti."]
	if mulai:
		ringkas.append(mulai)
	if k["tanpa"]:
		ringkas.append(f"Dari yang tanpa proses, {angka(k['tanpa_terdaftar'])} truk terdaftar dan {angka(k['tanpa'] - k['tanpa_terdaftar'])} kendaraan lain. {angka(d['tanpa_plat'])} tidak terbaca platnya.")
	if d["buta_menit"]:
		alat = ", ".join(f"{b['alat'].lower()} {_lama(b['menit'])}" for b in d["buta"])
		ringkas.append(f"Data tidak lengkap: {_lama(d['buta_menit'])} alat putus ({alat}). Truk yang lewat saat itu bisa tidak tercatat.")
	return {
		"judul": f"Laporan Kejadian Gate {g.nama_spbe or g.name}", "cakupan": f"{g.nama_spbe or g.name} ({g.mor or '-'})",
		"periode": periode, "mendatar": True, "ringkas": ringkas,
		"kpi": [
			_kpi("Kendaraan lewat", k["total"], banding("total")), _kpi("Lewat proses", k["proses"], banding("proses"), "baik"),
			_kpi("Tanpa proses", k["tanpa"], banding("tanpa"), "buruk" if k["tanpa"] else ""),
			_kpi("Belum pasti", k["belum"], banding("belum"), "awas" if k["belum"] else ""),
			_kpi("Data tidak lengkap", _lama(d["buta_menit"]), "alat putus", "awas" if d["buta_menit"] else ""),
		],
		"bagian": [
			_bagian(f"Kendaraan lewat per {d['per']}", [("Jam" if per_jam else "Tanggal", ""), *tiga, ("Data tidak lengkap (menit)", "x")],
				[[r["label"] if per_jam else getdate(r["label"]), *nilai(r), r["buta"]] for r in d["deret"]], "",
				"garis" if len(d["deret"]) > GRAFIK else "batang", [1, 2, 3], {4: d["buta_menit"]}),
			_bagian("Cara palang dibuka (tanpa proses)", [("Cara", ""), ("Kendaraan", "n")], [[CARA[c], n] for c, n in d["cara"].items()], "", "batang", [1]) if k["tanpa"] else None,
			_bagian("Jam rawan (tanpa proses)", [("Jam", ""), ("Kendaraan", "n")], [[f"{j:02d}.00", n] for j, n in enumerate(d["jam"])], "Seluruh periode dijumlahkan.", "batang", [1], grafik_saja=True) if k["tanpa"] else None,
			_bagian("Alasan belum pasti", [("Alasan", ""), ("Kendaraan", "n")], [[kejadian.SEBAB.get(x["reason"], x["reason"]) or "tidak disebutkan", x["n"]] for x in d["sebab"]]),
			_bagian("Masuk dan keluar", [("Arah", ""), *tiga], [[ARAH[a], *nilai(r)] for a, r in d["arah"].items()]),
			_rinci("Paling sering tanpa proses", [("Plat", ""), ("Perusahaan", ""), ("Truk terdaftar", ""), ("Kali", "n"), ("Terakhir", "")],
				[[t["plate"], t["company_name"], ya(t["terdaftar"]), t["n"], t["terakhir"]] for t in d["teratas"]], "Paling banyak 20 plat.", total=False),
			_rinci("Daftar kendaraan tanpa proses", [
				("Waktu", ""), ("Plat", ""), ("Plat dari tag", ""), ("Perusahaan", ""), ("Truk terdaftar", ""), ("Arah", ""), ("Cara palang dibuka", ""),
			], [[r.at, r.plate, r.tag_plate, r.company_name, ya(r.vehicle_id), ARAH[r.direction or ""], CARA.get(r.opened_by, "")] for r in tanpa], "Urut waktu."),
		],
		"catatan": [
			"Sumber: catatan gate SPBE yang sudah terkirim ke BPT Auto saat laporan dibuat.",
			"Orang, motor, dan kejadian yang masih dicek PC gate tidak dihitung.",
			"Tanpa proses: kendaraan lewat tanpa proses di aplikasi gate. Bukan dari aplikasi: palang tidak dibuka oleh aplikasi gate.",
			f"Periode paling lama {kejadian.HARI_MAKS} hari; yang lebih panjang dipotong ke hari-hari terakhirnya.",
			"Foto hanya ada di layar Kejadian Gate.",
		],
	}


# ---------- Pantau SPBE: one SPBE's whole day ----------


def pantau_spbe(s) -> dict:
	from bpt import pantau

	spbe, hari = _filter(s, "spbe"), _hari(s, "tanggal")
	g = next((x for x in pantau._jaga() if x.name == spbe), None)
	if not g:
		raise ValueError("Pilih SPBE dulu.")
	try:
		hari = pantau._tanggal(hari)
	except frappe.ValidationError:
		frappe.clear_messages()
		raise ValueError("Tanggal tidak sah.") from None
	d = pantau._untuk(pantau._hari(g.name, hari))  # not the page's cached answer
	alat = "alat" in d["bagian"]  # our team's only, like the flags
	b, nilai = d["bagian"], lambda k: "Belum ada data" if k["nilai"] is None else f"{k['awalan']} {angka(k['nilai'])}".strip()  # noqa: E731
	kemarin = lambda k: "" if k["kemarin"] is None else f"kemarin {k['kemarin_awalan']} {angka(k['kemarin'])}".replace("  ", " ")  # noqa: E731
	sel = lambda x: x["t"] + (f": {x['ket']}" if x["ket"] else "")  # noqa: E731
	urut = lambda k: sorted(b[k], key=lambda r: r["at"])  # noqa: E731
	jam = lambda t: t and t[11:19]  # noqa: E731
	return {
		"judul": f"Laporan Harian {g.nama_spbe or g.name}", "cakupan": f"{g.nama_spbe or g.name} ({g.mor or '-'})", "periode": _tgl(hari),
		"mendatar": True, "ringkas": [t["teks"] + "." * (not t["teks"].endswith(".")) for t in d["tanda"]] or ["Tidak ada tanda yang perlu diperiksa pada hari ini."] * alat,
		"kpi": [
			_kpi(k["judul"], nilai(k), "; ".join(x for x in (k["satuan"] if k["nilai"] is not None else "", k["ket"], kemarin(k)) if x), "buruk" if k["kunci"] in ("tanpa", "alat") and k["nilai"] else "")
			for k in d["kartu"]
		],
		"bagian": [
			_rinci("Kendaraan", [
				("Jam", ""), ("Arah", ""), ("Plat", ""), ("Perusahaan", ""), ("AMT", ""), ("RFID", ""), ("Kamera plat", ""), ("Face ID", ""), ("Dokumen", ""),
				("Palang", ""), ("Proses", ""), ("Catatan", ""),
			], [[jam(r["at"]), r["arah"], r["plat"] or "Tidak terbaca", r["perusahaan"], r["amt"], *(sel(r[c]) for c in pantau.CEK), r["proses"] + (f": {r['sebab']}" if r["sebab"] else ""), r["catatan"]] for r in urut("periksa")], d["catatan"]["periksa"]),
			_rinci("Tanpa proses", [("Jam", ""), ("Plat", ""), ("Perusahaan", ""), ("Truk terdaftar", ""), ("Arah", ""), ("Cara palang dibuka", "")],
				[[jam(r["at"]), r["plat"] or "Tidak terbaca", r["perusahaan"], "Ya" if r["terdaftar"] else "Tidak", r["arah"], r["cara"]] for r in urut("tanpa")], d["catatan"]["tanpa"]),
			_rinci("Data", [("Jam", ""), ("Jenis", ""), ("Nama atau nomor", ""), ("Aksi", ""), ("Oleh", ""), ("Dari", "")],
				[[jam(r["at"]), r["jenis"], r["nama"], r["aksi"], r["oleh"], r["asal"]] for r in urut("data")], d["catatan"]["data"]),
			_rinci("Login", [("Nama", ""), ("Peran", ""), ("Login pertama", ""), ("Login terakhir", ""), ("Jumlah login", "n"), ("Gagal", "n"), ("Data diisi", "n")],
				[[r["nama"], r["peran"], jam(r["awal"]), jam(r["akhir"]), r["kali"], r["gagal"], r["data"]] for r in b["pakai"]], d["catatan"]["pakai"], total=False),
			*([_rinci("Alat", [("Alat", ""), ("Keadaan", ""), ("Menit putus", "x"), ("Berapa kali", "x"), ("Jam putus", "")],
				[[r["nama"], r["keadaan"], r["menit"], r["kali"], r["rincian"]] for r in b["alat"]], d["catatan"]["alat"])] if alat else []),
			_rinci("Semua kejadian", [("Jam", ""), ("Jenis", ""), ("Kejadian", ""), ("Oleh", "")],
				[[jam(r["at"]), pantau.JENIS[r["jenis"]], r["teks"], r["oleh"]] for r in urut("waktu")], d["catatan"]["waktu"]),
		],
		"catatan": [
			"Sumber: data yang sudah terkirim ke BPT Auto saat laporan dibuat.",
			"Belum ada data berarti sumbernya tidak ada atau mati, bukan nol.",
			"Bukan dari aplikasi berarti palang tidak dibuka oleh aplikasi gate, belum tentu lewat remote.",
			"Laporan ini memuat nama petugas dan AMT. Simpan dan bagikan seperlunya. Foto hanya ada di layar.",
		],
	}


# ---------- Dokumen SPA/LO ----------


def dokumen(s) -> dict:
	from bpt import dokumen_spbe

	akses.wajib("dokumen_spbe")
	f = {k: _filter(s, k) for k in ("spbe", "jenis", "status", "sumber", "cari", "urut")}
	f["urut"] = f["urut"] or "baru"
	d = dokumen_spbe._baris(**f, bentrok=cint(s.get("bentrok")), belum=cint(s.get("belum")), batas=MAKS_BARIS + 1, kolom=["creation"])
	if len(d) > MAKS_BARIS:
		raise ValueError(f"Lebih dari {MAKS_BARIS} dokumen. Persempit filternya.")
	if not d:
		raise ValueError("Tidak ada dokumen yang cocok dengan filter ini.")
	kini = now_datetime()
	for x in d:
		x.lewat = bool(x.status == "OPEN" and x.valid_to and get_datetime(x.valid_to) < kini)
	kg = lambda r: round(sum(x.qty or 0 for x in r if x.uom == "KG"), 2)  # noqa: E731
	tabung = lambda r: cint(sum(x.qty or 0 for x in r if x.uom == "CYL"))  # noqa: E731
	st = lambda r, k: _n(r, lambda x: x.status == k)  # noqa: E731
	hitung = lambda r: [len(r), st(r, "OPEN"), st(r, "IN_USE"), st(r, "CONSUMED"), st(r, "CANCELLED"), kg(r), tabung(r)]  # noqa: E731
	kolom = [("Dokumen", "n"), ("Belum dipakai", "n"), ("Sedang dipakai", "n"), ("Selesai", "n"), ("Batal", "n"), ("Jumlah (kg)", "n"), ("Jumlah (tabung)", "n")]
	semua = hitung(d)
	per_jenis, per_spbe = _rekap(d, lambda x: x.type, hitung), _rekap(d, lambda x: x.spbe_nama, hitung)
	per_pt = _rekap(d, lambda x: x.company_name, hitung)
	masalah = []
	for x in (x for x in d if x.status != "CANCELLED"):
		sebab = [t for ya, t in (
			(x.belum_lengkap, f"Belum lengkap: {', '.join(x.kurang) or '-'}"), (x.bentrok_dengan, "Nomor ganda dengan dokumen lain"),
			(x.lewat, "Masa berlaku lewat, belum dipakai"), (x.diubah_di_gate, "Diubah di gate"),
		) if ya]
		if sebab:
			masalah.append([x.number, x.type, x.spbe_nama, x.company_name, _label(x.status), "; ".join(sebab)])
	lewat = _n(d, lambda x: x.lewat)
	buat = [getdate(x.creation) for x in d]
	saring = [
		("Jenis", f["jenis"]), ("Status", _label(f["status"])), ("Sumber", _label(f["sumber"])), ("Cari", f["cari"]),
		("", cint(s.get("bentrok")) and "hanya yang nomornya ganda"), ("", cint(s.get("belum")) and "hanya yang belum lengkap"),
	]
	cakupan = [d[0].spbe_nama if f["spbe"] else f"Semua SPBE ({len(per_spbe)})", *(f"{k}: {v}" if k else v for k, v in saring if v)]
	return {
		"judul": "Laporan Dokumen SPA/LO", "cakupan": " · ".join(cakupan), "periode": f"Dibuat {_periode(min(buat), max(buat))}",
		"contoh": all(x.sumber == dokumen_spbe.SIMULASI for x in d), "mendatar": True,
		"ringkas": [
			f"{angka(len(d))} dokumen: {', '.join(f'{r[1]} {r[0]}' for r in per_jenis)}, dari {len(per_pt)} perusahaan di {len(per_spbe)} SPBE.",
			f"{semua[1]} belum dipakai, {semua[2]} sedang dipakai truk, {semua[3]} selesai, dan {semua[4]} dibatalkan.",
			f"Jumlah di dokumen: {angka(semua[5])} kg LPG curah dan {angka(semua[6])} tabung, termasuk dokumen yang dibatalkan ({angka(kg([x for x in d if x.status == 'CANCELLED']))} kg dan {angka(tabung([x for x in d if x.status == 'CANCELLED']))} tabung).",
			*([f"Perusahaan dengan dokumen terbanyak: {per_pt[0][0]} ({per_pt[0][1]} dokumen)."] if len(per_pt) > 1 else []),
			f"{len(masalah)} dokumen perlu diperiksa, {lewat} di antaranya lewat masa berlaku tetapi belum dipakai." if masalah else "Tidak ada dokumen yang bermasalah.",
		],
		"kpi": [
			_kpi("Dokumen", len(d), ", ".join(f"{r[1]} {r[0]}" for r in per_jenis)), _kpi("Belum dipakai", semua[1], _p(semua[1], len(d))),
			_kpi("Selesai", semua[3], _p(semua[3], len(d)), "baik"), _kpi("Batal", semua[4], _p(semua[4], len(d))),
			_kpi("LPG curah", semua[5], "kg di dokumen"), _kpi("Perlu diperiksa", len(masalah), "dokumen", "buruk" if masalah else "baik"),
		],
		"bagian": [
			_bagian("Rekap per jenis", [("Jenis", ""), *kolom], per_jenis, "Grafik: dokumen menurut status.", "batang", [2, 3, 4, 5]),
			_bagian("Rekap per produk", [("Produk", ""), *kolom], _rekap(d, lambda x: _label(x["product"]), hitung)),
			_bagian("Rekap per SPBE", [("SPBE", ""), *kolom], per_spbe, "Grafik: jumlah dokumen.", "batang", [1]) if len(per_spbe) > 1 else None,
			_bagian("Rekap per perusahaan", [("Perusahaan", ""), *kolom], per_pt, f"Grafik: jumlah dokumen, paling banyak {GRAFIK} perusahaan teratas.", "batang", [1]),
			_rinci("Dokumen yang perlu diperiksa", [("Nomor", ""), ("Jenis", ""), ("SPBE", ""), ("Perusahaan", ""), ("Status", ""), ("Sebab", "")], masalah),
			_rinci("Rincian dokumen", [
				("Nomor", ""), ("Jenis", ""), ("SPBE", ""), ("Perusahaan", ""), ("Plat", ""), ("Produk", ""), ("Jumlah (kg)", "n"), ("Jumlah (tabung)", "n"),
				("Berlaku mulai", ""), ("Berlaku sampai", ""), ("Status", ""), ("Sumber", ""), ("Dibuat oleh", ""), ("Keterangan", ""),
			], [[
				x.number, x.type, x.spbe_nama, x.company_name, x.plate, _label(x["product"]), (x.qty or None) if x.uom == "KG" else None,
				cint(x.qty) or None if x.uom == "CYL" else None, x.valid_from, x.valid_to, _label(x.status), _label(x.sumber), x.dibuat_oleh, x.alasan_batal or _label(x.alasan),
			] for x in d]),
		],
		"catatan": [
			"SPA dicatat dalam kilogram (LPG curah untuk skid tank), LO dalam jumlah tabung (truk agen).",
			"Jumlah yang kosong berarti tidak diisi di dokumennya.",
			*([f"Pencarian hanya mengambil {dokumen_spbe.CARI_MAKS} dokumen terbaru yang cocok."] if f["cari"] and len(d) >= dokumen_spbe.CARI_MAKS else []),
			f"Lewat masa berlaku dihitung pada saat laporan dibuat, {format_datetime(kini, 'd MMMM yyyy HH:mm', locale='id')}.",
		],
	}


# ---------- Master SPBE and the vehicle register ----------


WAJAH = {"ada": "Terdaftar", "belum": "Belum ada", "tanpa": "Belum diketahui"}  # as the page's Face ID column


def _master(s, jenis: str) -> dict:
	from bpt import master_spbe

	mor = _filter(s, "mor")
	m = master_spbe.daftar(mor)  # behind `dokumen_spbe`, scoped to the MORs the user reads
	cari = _filter(s, "cari", 100) or ""
	rapat = lambda x: "".join(str(x or "").lower().split())  # noqa: E731  as the page's own search
	kolom = {"perusahaan": ("nama", "code"), "kendaraan": ("plate_display", "company_name", "company_code"), "awak": ("nama", "company_name", "company_code")}[jenis]
	m["pakai"] = sorted(
		(x for x in m[jenis] if any(rapat(cari) in rapat(x.get(k)) for k in kolom)),
		key=lambda x: (str(x.get("company_name") or ""), str(x.get("plate_display") or x.get("nama") or "")),
	)
	wajah = _filter(s, "wajah") if jenis == "awak" else None
	if wajah:
		if wajah not in WAJAH:
			raise ValueError("Filter Face ID tidak dikenal.")
		m["pakai"] = [x for x in m["pakai"] if (x.wajah or "tanpa") == wajah]
	if not m["pakai"]:
		raise ValueError("Tidak ada data yang cocok dengan filter ini.")
	m["cakupan"] = " · ".join(x for x in (m["mor"], f"Cari: {cari}" if cari else "", f"Face ID: {WAJAH[wajah]}" if wajah else "") if x)
	return m


CATATAN_MASTER = "Data per saat laporan dibuat; data yang sudah dihapus tidak ikut."


def perusahaan(s) -> dict:
	m = _master(s, "perusahaan")
	d = m["pakai"]
	truk, awak = Counter(x.company_id for x in m["kendaraan"]), Counter(x.company_id for x in m["awak"])
	kosong = [x.nama for x in d if not truk[x.name]]
	hitung = lambda r: [len(r), _n(r, lambda x: x.status == "ACTIVE"), sum(truk[x.name] for x in r), sum(awak[x.name] for x in r)]  # noqa: E731
	kolom = [("Perusahaan", "n"), ("Aktif", "n"), ("Kendaraan", "n"), ("AMT", "n")]
	per, semua = _rekap(d, lambda x: _label(x.kind), hitung), hitung(d)
	return {
		"judul": f"Daftar Transportir dan Agen {m['mor']}", "cakupan": m["cakupan"], "ringkas": [
			f"{len(d)} perusahaan terdaftar ({', '.join(f'{r[1]} {r[0].lower()}' for r in per)}), {semua[1]} aktif.",
			f"Mereka memiliki {semua[2]} kendaraan dan {semua[3]} AMT yang terdaftar.",
			f"{len(kosong)} perusahaan belum punya kendaraan terdaftar: {_daftar(kosong)}." if kosong else "Semua perusahaan sudah punya kendaraan terdaftar.",
		],
		"kpi": [_kpi("Perusahaan", len(d)), _kpi("Aktif", semua[1], _p(semua[1], len(d)), "baik"), _kpi("Kendaraan", semua[2]), _kpi("AMT", semua[3])],
		"bagian": [
			_bagian("Rekap per jenis", [("Jenis", ""), *kolom], per),
			_rinci("Daftar perusahaan", [("Nama", ""), ("Kode", ""), ("Jenis", ""), ("Status", ""), ("Kendaraan", "n"), ("AMT", "n"), ("Didaftarkan", ""), ("Asal data", "")],
				[[x.nama, x.code, _label(x.kind), _label(x.status), truk[x.name], awak[x.name], getdate(x.dibuat), "Tablet" if x.dari_tablet else "BPT Auto"] for x in d]),
		],
		"catatan": [CATATAN_MASTER],
	}


def kendaraan(s) -> dict:
	m = _master(s, "kendaraan")
	d = m["pakai"]
	hitung = lambda r: [  # noqa: E731
		len(r), _n(r, lambda x: x.type == "SKID_TANK"), _n(r, lambda x: x.type == "AGENT_TRUCK"), _n(r, lambda x: x.tag_aktif),
		_n(r, lambda x: x.status == "BLOCKED"), sum(x.capacity_kg or 0 for x in r), sum(x.capacity_cylinders or 0 for x in r),
	]
	kolom = [("Kendaraan", "n"), ("Skid tank", "n"), ("Truk agen", "n"), ("Sudah bertag RFID", "n"), ("Diblokir", "n"), ("Kapasitas (kg)", "n"), ("Kapasitas (tabung)", "n")]
	per, semua = _rekap(d, lambda x: x.company_name, hitung), hitung(d)
	tanpa = len(d) - semua[3]
	return {
		"judul": f"Daftar Kendaraan {m['mor']}", "cakupan": m["cakupan"], "mendatar": True, "ringkas": [
			f"{len(d)} kendaraan dari {len(per)} perusahaan: {semua[1]} skid tank dan {semua[2]} truk agen.",
			f"{semua[3]} kendaraan ({_p(semua[3], len(d))}) sudah punya tag RFID aktif, {tanpa} belum.",
			f"{semua[4]} kendaraan diblokir." if semua[4] else "Tidak ada kendaraan yang diblokir.",
		],
		"kpi": [
			_kpi("Kendaraan", len(d), f"{len(per)} perusahaan"), _kpi("Skid tank", semua[1]), _kpi("Truk agen", semua[2]),
			_kpi("Bertag RFID", semua[3], _p(semua[3], len(d)), "baik"), _kpi("Belum bertag", tanpa, "", "awas" if tanpa else ""),
			_kpi("Diblokir", semua[4], "", "buruk" if semua[4] else ""),
		],
		"bagian": [
			_bagian("Rekap per perusahaan", [("Perusahaan", ""), *kolom], per, f"Grafik: paling banyak {GRAFIK} perusahaan teratas.", "batang", [1]),
			_rinci("Daftar kendaraan", [
				("Plat", ""), ("Perusahaan", ""), ("Kode", ""), ("Jenis", ""), ("Kapasitas (kg)", "n"), ("Kapasitas (tabung)", "n"), ("Tag RFID aktif", ""),
				("Status", ""), ("Didaftarkan", ""), ("Asal data", ""),
			], [[
				x.plate_display, x.company_name, x.company_code, _label(x.type), x.capacity_kg or None, x.capacity_cylinders or None,
				x.tag_aktif or "Belum ada", _label(x.status), getdate(x.dibuat), "Tablet" if x.dari_tablet else "BPT Auto",
			] for x in d]),
		],
		"catatan": [CATATAN_MASTER, "Kapasitas yang kosong berarti belum diisi."],
	}


def awak(s) -> dict:
	m = _master(s, "awak")
	d = m["pakai"]
	hitung = lambda r: [len(r), _n(r, lambda x: x.role == "AMT"), _n(r, lambda x: x.role == "DRIVER"), _n(r, lambda x: x.status == "ACTIVE"), _n(r, lambda x: x.consent_at), _n(r, lambda x: x.wajah == "ada"), _n(r, lambda x: x.wajah == "belum")]  # noqa: E731
	kolom = [("AMT", "n"), ("Skid tank", "n"), ("Truk agen", "n"), ("Aktif", "n"), ("Sudah setuju", "n"), ("Face ID terdaftar", "n"), ("Belum ada Face ID", "n")]
	per, semua = _rekap(d, lambda x: x.company_name, hitung), hitung(d)
	return {
		"judul": f"Daftar AMT {m['mor']}", "cakupan": m["cakupan"], "ringkas": [
			f"{len(d)} AMT dari {len(per)} perusahaan: {semua[1]} untuk skid tank dan {semua[2]} untuk truk agen. {semua[3]} aktif.",
			f"{semua[4]} orang ({_p(semua[4], len(d))}) sudah tercatat memberi persetujuan data pribadi, {len(d) - semua[4]} belum.",
			f"Face ID: {semua[5]} terdaftar, {semua[6]} belum ada" + (f", {len(d) - semua[5] - semua[6]} belum diketahui (gate belum mengirim statusnya)." if semua[5] + semua[6] < len(d) else "."),
		],
		"kpi": [
			_kpi("AMT", len(d), f"{len(per)} perusahaan"), _kpi("Aktif", semua[3], _p(semua[3], len(d)), "baik"),
			_kpi("Sudah setuju", semua[4], "persetujuan data pribadi"), _kpi("Belum setuju", len(d) - semua[4], "", "awas" if semua[4] < len(d) else ""),
			_kpi("Belum ada Face ID", semua[6], "", "awas" if semua[6] else ""),
		],
		"bagian": [
			_bagian("Rekap per perusahaan", [("Perusahaan", ""), *kolom], per, f"Grafik: paling banyak {GRAFIK} perusahaan teratas.", "batang", [1]),
			_rinci("Daftar AMT", [("Nama", ""), ("Perusahaan", ""), ("Jenis", ""), ("Status", ""), ("Persetujuan", ""), ("Face ID", ""), ("Didaftarkan", ""), ("Asal data", "")],
				[[x.nama, x.company_name, _label(x.role), _label(x.status), getdate(x.consent_at) if x.consent_at else "Belum", WAJAH[x.wajah or "tanpa"], getdate(x.dibuat), "Tablet" if x.dari_tablet else "BPT Auto"] for x in d]),
		],
		"catatan": [CATATAN_MASTER, "Laporan ini memuat data pribadi. Simpan dan bagikan seperlunya."],
	}


def kendaraan_spbe(s) -> dict:
	"""Data Kendaraan's second tab: the vehicles of the SPBE's MOR (`spbe.data`), without Master SPBE's tags."""
	from bpt import spbe

	g = _spbe_pilih(s)
	d = sorted(spbe.data(g.name)["kendaraan"], key=lambda x: (x.company_name or "", x.plate_display or ""))
	if not d:
		raise ValueError("Belum ada kendaraan di SPBE ini.")
	hitung = lambda r: [len(r), _n(r, lambda x: x.type == "SKID_TANK"), _n(r, lambda x: x.type == "AGENT_TRUCK"), _n(r, lambda x: x.status == "BLOCKED")]  # noqa: E731
	per, semua = _rekap(d, lambda x: x.company_name, hitung), hitung(d)
	return {
		"judul": f"Daftar Kendaraan {g.nama_spbe or g.name}", "cakupan": f"{g.nama_spbe or g.name} ({g.mor or '-'})", "ringkas": [
			f"{len(d)} kendaraan dari {len(per)} perusahaan boleh masuk: {semua[1]} skid tank dan {semua[2]} truk agen.",
			f"{semua[3]} kendaraan diblokir." if semua[3] else "Tidak ada kendaraan yang diblokir.",
		],
		"kpi": [_kpi("Kendaraan", len(d), f"{len(per)} perusahaan"), _kpi("Skid tank", semua[1]), _kpi("Truk agen", semua[2]), _kpi("Diblokir", semua[3], "", "buruk" if semua[3] else "")],
		"bagian": [
			_bagian("Rekap per perusahaan", [("Perusahaan", ""), ("Kendaraan", "n"), ("Skid tank", "n"), ("Truk agen", "n"), ("Diblokir", "n")], per, f"Grafik: paling banyak {GRAFIK} perusahaan teratas.", "batang", [1]),
			_rinci("Daftar kendaraan", [("Plat", ""), ("Perusahaan", ""), ("Jenis", ""), ("Status", ""), ("Didaftarkan", "")],
				[[x.plate_display, x.company_name, _label(x.type), _label(x.status), getdate(x.dibuat)] for x in d]),
		],
		"catatan": [CATATAN_MASTER, *([f"Hanya {spbe.KENDARAAN_MAKS} kendaraan terbaru."] if len(d) >= spbe.KENDARAAN_MAKS else [])],
	}


# ---------- the BPT script reports ----------


def _laporan_desk(nama: str) -> None:
	"""Desk's own gates for running and exporting a report."""
	from frappe.desk.query_report import get_report_doc
	from frappe.permissions import can_export

	can_export(get_report_doc(nama).ref_doctype, raise_exception=True)


def _contoh_bpt(pfs) -> bool:
	return bool(pfs) and bool(frappe.get_all("Plant Floor", filters={"name": ("in", list(pfs)), "bpt_data_contoh": 1}, limit=1))


def rekap_harian(s) -> dict:
	from bpt.bpt.report.rekap_harian import rekap_harian as r

	akses.wajib("rekap")
	_laporan_desk("Rekap Harian")
	dari, sampai, pf = _hari(s, "from_date"), _hari(s, "to_date"), _filter(s, "plant_floor")
	if dari and abs(date_diff(sampai or getdate(today()), dari)) >= MAKS_HARI:
		raise ValueError(f"Periode paling lama {MAKS_HARI} hari.")
	_, d, _, _, kartu = [*r.execute({"from_date": dari and str(dari), "to_date": sampai and str(sampai), "plant_floor": pf}), None, None, None][:5]
	if not d:
		raise ValueError("Tidak ada retest pada rentang tanggal ini.")
	d = [frappe._dict(x) for x in d]
	alasan = [frappe.scrub(a) for a in r.ALASAN]
	jalur = [f"jalur_{j.lower()}" for j in r.JALUR]
	jum = lambda rows, k: sum(x[k] for x in rows)  # noqa: E731

	def hitung(rows):
		n = [jum(rows, k) for k in ("tabung", "functional_test", "lulus", "afkir")]
		return [*n, _persen(n[2], n[0]), *(jum(rows, a) for a in alasan)]

	kolom = [("Diproses", "n"), ("Functional Test", "n"), ("Lulus", "n"), ("Afkir", "n"), ("% lulus", "x"), *((f"Afkir {a}", "n") for a in r.ALASAN)]
	semua = hitung(d)
	total = {5: semua[4]}
	per_tgl = defaultdict(list)
	for x in d:
		per_tgl[getdate(x.tanggal)].append(x)
	hari = sorted(per_tgl)
	per_hari = [[t, *hitung(per_tgl[t])] for t in hari]
	per_bpt = _rekap(d, lambda x: x.plant_floor, hitung)
	sebab = sorted(([a, jum(d, k), _persen(jum(d, k), semua[3])] for a, k in zip(r.ALASAN, alasan, strict=True)), key=lambda x: -x[1])
	operator = next((k["value"] for k in kartu or [] if k["label"] == "Operator"), 0)
	ringkas = [
		f"{angka(semua[0])} tabung diproses dalam {len(hari)} hari di {len(per_bpt)} BPT, rata-rata {angka(round(semua[0] / len(hari)))} tabung per hari.",
		f"{angka(semua[2])} tabung lulus ({angka(semua[4])}%) dan {angka(semua[3])} tabung afkir ({_p(semua[3], semua[0])}).",
	]
	if semua[3]:
		ringkas.append(f"Penyebab afkir terbanyak: {sebab[0][0]}, {angka(sebab[0][1])} tabung ({angka(sebab[0][2])}% dari afkir).")
	if len(hari) > 1:
		a, b = max(per_hari, key=lambda x: x[1]), min(per_hari, key=lambda x: x[5])
		ringkas.append(f"Hari tersibuk {_tgl(a[0])} ({angka(a[1])} tabung). Tingkat lulus terendah {angka(b[5])}% pada {_tgl(b[0])}.")
	if len(per_bpt) > 1:
		b = min(per_bpt, key=lambda x: x[5])
		ringkas.append(f"BPT dengan tabung terbanyak: {per_bpt[0][0]} ({angka(per_bpt[0][1])}). Tingkat lulus terendah: {b[0]} ({angka(b[5])}%).")
	return {
		"judul": "Laporan Rekap Harian Retest Tabung", "jenis": "Laporan BPT", "cakupan": pf or f"Semua BPT yang ada datanya ({len(per_bpt)})",
		"periode": _periode(dari or hari[0], sampai or hari[-1]), "contoh": _contoh_bpt({x.plant_floor for x in d}), "mendatar": True, "ringkas": ringkas,
		"kpi": [
			_kpi("Tabung diproses", semua[0], f"{len(hari)} hari"), _kpi("Functional Test", semua[1], _p(semua[1], semua[0])),
			_kpi("Lulus", semua[2], "tabung", "baik"), _kpi("Afkir", semua[3], "tabung", "buruk"),
			_kpi("Tingkat lulus", f"{angka(semua[4])}%", "", "baik"), _kpi("Operator", operator, f"{len(per_bpt)} BPT"),
		],
		"bagian": [
			_bagian("Tren harian", [("Tanggal", ""), *kolom], per_hari, "Grafik: tabung lulus dan afkir per hari.", "garis", [3, 4], total) if len(hari) > 1 else None,
			_bagian("Penyebab afkir", [("Penyebab", ""), ("Tabung", "n"), ("% dari afkir", "x")], sebab, "Tabung dihitung pada pemeriksaan pertama yang gagal.", "batang", [1]) if semua[3] else None,
			_bagian("Jalur PERTA PAS", [("Jalur", ""), ("Tabung", "n"), ("% dari diproses", "x")],
				[[f"Jalur {j}", jum(d, k), _persen(jum(d, k), semua[0])] for j, k in zip(r.JALUR, jalur, strict=True)], "Hasil penimbangan: OK tanpa plat, T1 sampai T4 menurut jumlah plat penambah.", "batang", [1]),
			_bagian("Rekap per BPT", [("BPT", ""), *kolom], per_bpt, f"Grafik: tabung diproses, paling banyak {GRAFIK} BPT teratas.", "batang", [1], total) if len(per_bpt) > 1 else None,
			_rinci("Rincian harian per BPT", [("Tanggal", ""), ("BPT", ""), ("Status", ""), *kolom, *((f"Jalur {j}", "n") for j in r.JALUR)],
				[[getdate(x.tanggal), x.plant_floor, x.status, *hitung([x]), *(x[k] for k in jalur)] for x in d], total={8: semua[4]}),
		],
		"catatan": [
			"Sumber: catatan Retest Tabung.",
			"Functional Test menghitung tabung yang melewati uji tekan; tabung kelas R2 dan yang afkir karena bocor tidak melewatinya.",
			"Status Nonaktif berarti BPT itu sudah dinonaktifkan; data lamanya tetap dihitung.",
		],
	}


def status_stasiun(s) -> dict:
	from bpt.bpt.report.status_stasiun import status_stasiun as r

	akses.wajib("status_stasiun")
	_laporan_desk("Status Stasiun")
	pf = _filter(s, "plant_floor")
	d = [frappe._dict(x) for x in r.execute({"plant_floor": pf})[1]]
	if not d:
		raise ValueError("Belum ada stasiun yang bisa Anda lihat.")
	mati = [x for x in d if x.status != "Jalan"]
	kini = now_datetime()
	lama = lambda x: round((kini - get_datetime(x.berhenti_sejak)).total_seconds() / 3600, 1) if x.berhenti_sejak else None  # noqa: E731
	hitung = lambda b: [len(b), _n(b, lambda x: x.status == "Jalan"), _n(b, lambda x: x.status != "Jalan"), _persen(_n(b, lambda x: x.status == "Jalan"), len(b)), _n(b, lambda x: x.jenis == "Otomatis"), sum(x.operator or 0 for x in b)]  # noqa: E731
	kolom = [("Stasiun", "n"), ("Jalan", "n"), ("Berhenti", "n"), ("% jalan", "x"), ("Otomatis", "n"), ("Operator stasiun", "n")]
	semua, per = hitung(d), sorted(_rekap(d, lambda x: x.plant_floor, hitung), key=lambda x: (-x[3], x[0]))
	henti = [x[0] for x in per if x[3]]
	return {
		"judul": "Laporan Status Stasiun BPT", "jenis": "Laporan BPT", "cakupan": pf or f"Semua BPT ({len(per)})", "periode": f"Per {format_datetime(kini, 'd MMMM yyyy HH:mm', locale='id')}",
		"contoh": _contoh_bpt({x.plant_floor for x in d}), "mendatar": True, "ringkas": [
			f"{angka(semua[1])} dari {angka(semua[0])} stasiun berjalan ({angka(semua[3])}%) di {len(per)} BPT.",
			f"{len(mati)} stasiun berhenti di {_daftar(henti)}." if mati else "Tidak ada stasiun yang berhenti.",
			f"{angka(semua[4])} stasiun otomatis dan {angka(semua[0] - semua[4])} manual, dengan {angka(semua[5])} operator stasiun.",
		],
		"kpi": [
			_kpi("Stasiun", semua[0], f"{len(per)} BPT"), _kpi("Jalan", semua[1], f"{angka(semua[3])}%", "baik"), _kpi("Berhenti", len(mati), "", "buruk" if mati else ""),
			_kpi("Gangguan", _n(d, lambda x: x.status == "Gangguan"), "stasiun"), _kpi("Perawatan", _n(d, lambda x: x.status == "Perawatan"), "stasiun"), _kpi("Operator stasiun", semua[5]),
		],
		"bagian": [
			_rinci("Stasiun yang berhenti", [("BPT", ""), ("No. stasiun", ""), ("Stasiun", ""), ("Status", ""), ("Berhenti sejak", ""), ("Lama berhenti (jam)", "x")],
				[[x.plant_floor, x.no, x.stasiun, x.status, x.berhenti_sejak, lama(x)] for x in mati]),
			_bagian("Rekap per BPT", [("BPT", ""), *kolom], per, "BPT dengan stasiun berhenti ada di urutan atas.", total={4: semua[3]}),
			_rinci("Rincian stasiun", [("BPT", ""), ("No. stasiun", ""), ("Stasiun", ""), ("Jenis", ""), ("Operator", "n"), ("Status", ""), ("Berhenti sejak", ""), ("Tanggal data", ""), ("Tabung diproses", "x")],
				[[x.plant_floor, x.no, x.stasiun, x.jenis, x.operator, x.status, x.berhenti_sejak, x.tanggal and getdate(x.tanggal), x.diproses] for x in d]),
		],
		"catatan": [
			"Tabung diproses adalah jumlah pada hari terakhir yang ada datanya di BPT itu. Satu tabung melewati banyak stasiun, jadi angkanya tidak dijumlahkan.",
			"Operator keliling tidak termasuk operator stasiun.",
		],
	}


LAPORAN = {f.__name__: f for f in (timbangan, kunjungan, kejadian_gate, pantau_spbe, kendaraan_spbe, dokumen, perusahaan, kendaraan, awak, rekap_harian, status_stasiun)}


def susun(laporan, saringan) -> dict:
	"""The report `laporan` (a `LAPORAN` name) under the screen's filters, ready for `laporan.pdf`/`xlsx`. A bad filter or
	an empty result is a ValueError in plain words; a missing right is Frappe's PermissionError."""
	if not isinstance(laporan, str) or laporan not in LAPORAN or not isinstance(saringan, dict):
		raise ValueError("Laporan tidak dikenal.")
	r = LAPORAN[laporan](saringan)
	bagian = [b for b in r["bagian"] if b]
	_batas_pdf(bagian)
	potong = any(b["maks_pdf"] < len(b["baris"]) for b in bagian)
	return {
		"judul": _aman(r["judul"]), "jenis": r.get("jenis", "Laporan SPBE"), "bpt": "PERTA PAS", "cakupan": _aman(r["cakupan"]),
		"periode": r.get("periode") or "", "waktu": format_datetime(now_datetime(), "d MMMM yyyy HH:mm", locale="id"),
		"oleh": _aman(frappe.utils.get_fullname(frappe.session.user)), "data_contoh": bool(r.get("contoh")) or replikasi.mode() == "tunggal",
		"mendatar": bool(r.get("mendatar")), "kop": True, "ttd": True, "kpi": r["kpi"], "ringkasan": "",
		"poin": [_aman(x) for x in r["ringkas"]], "bagian": bagian,
		"catatan": [*r["catatan"], *(["PDF ini memuat sebagian baris rincian. Semua baris ada di versi Excel."] if potong else [])],
	}


def _check():
	"""bench --site bpt.localhost execute bpt.laporan_layar._check: every report's figures against the rows behind it, both
	files built, HTML and formulas stay text, the PDF's cut said in the notes, bad filters refused, each screen's scope
	and switch held (seed_demo's users). A throwaway SPBE; rolled back."""
	import io

	from openpyxl import load_workbook
	from pypdf import PdfReader

	from bpt import laporan as berkas

	def tolak(f, *salah):
		try:
			f()
		except salah or (ValueError,):
			frappe.clear_messages()
			return
		raise AssertionError("accepted")

	def berkas_jadi(lap):
		pdf = PdfReader(io.BytesIO(berkas.pdf(lap)))
		wb = load_workbook(io.BytesIO(berkas.xlsx(lap)))
		assert len(wb.sheetnames) == 1 + len(lap["bagian"]), wb.sheetnames
		return "\n".join(p.extract_text() for p in pdf.pages), wb

	cari = lambda lap, judul: next(b for b in lap["bagian"] if b["judul"] == judul)  # noqa: E731
	nilai = lambda lap, judul: next(k["nilai"] for k in lap["kpi"] if k["judul"] == judul)  # noqa: E731
	kolom = lambda b, nama: [r[b["kolom"].index(nama)] for r in b["baris"]]  # noqa: E731
	total = lambda b, nama: b["total"][b["kolom"].index(nama)]  # noqa: E731
	kode, jahat = "CEKLAP", "<script>x</script>"
	try:
		frappe.set_user("Administrator")
		frappe.get_doc({"doctype": "SPBE", "kode": kode, "nama_spbe": "SPBE Cek Laporan", "mor": "MOR 3"}).insert()

		def baris(dt, i, **k):
			frappe.get_doc({"doctype": dt, "name": f"ceklap-{frappe.scrub(dt)}-{i}", "spbe": kode, "seq": i, **k}).db_insert()

		for i, (jenis, state, keluar) in enumerate((
			("SKID_TANK", "COMPLETED", "2026-12-01 09:00:00"), ("AGENT_TRUCK", "COMPLETED", "2026-12-02 08:30:00"), ("OWNER", "IN_SITE", None),
		), 1):
			baris("Kunjungan SPBE", i, plate=f"D {i} CEK", company_name="=1+1" if i == 1 else "PT B & C", driver_name=jahat, vehicle_type=jenis, state=state,
				gate_in_at=f"2026-12-0{min(i, 2)} 08:00:00", gate_out_at=keluar, in_attempt_id=f"u{i}", bast_kg=15000 if i == 1 else 0)
		baris("Override SPBE", 1, attempt_id="u1", hold_code="QTY_MISMATCH", action="ALLOW", reason="kurang \x07 satu", plate="D 1 CEK", created_at="2026-12-01 08:01:00")
		baris("Ketidaksesuaian SPBE", 1, visit_id="ceklap-kunjungan_spbe-1", check_code="SEGEL", gate="IN", decision="REJECT", created_at="2026-12-01 08:02:00")
		baris("Mutasi Stok SPBE", 1, jenis="GR", product="LPG_BULK", kg=15000, waktu="2026-12-01 08:50:00")
		periode = {"spbe": kode, "dari": "2026-12-01", "sampai": "2026-12-03"}
		k = susun("kunjungan", periode)
		assert nilai(k, "Kunjungan") == 3 and nilai(k, "Belum keluar") == 1 and nilai(k, "Penahanan di gate") == 1, k["kpi"]
		assert nilai(k, "Rata-rata durasi") == "45 menit" and nilai(k, "Diterima (BAST)") == 15000, k["kpi"]
		hr = cari(k, "Kunjungan per hari")
		assert [total(hr, x) for x in ("Kunjungan", "Skid tank", "Truk agen", "Milik sendiri", "Truk berbeda", "Rata-rata durasi (menit)")] == [3, 1, 1, 1, 3, 45], hr["total"]
		rinci = cari(k, "Rincian kunjungan")
		assert kolom(rinci, "Durasi (menit)") == [60, 30, None] and total(rinci, "BAST (kg)") == 15000, rinci["baris"]
		assert "Tabung masuk" not in rinci["kolom"] and "Plat" in rinci["kolom"], "an empty column is left out"
		assert kolom(cari(k, "Kunjungan per hari"), "Kunjungan") == [1, 2, 0], "a day without a truck shows 0"
		assert kolom(cari(k, "Rincian penahanan"), "Alasan ditahan") == ["Selisih jumlah"] and cari(k, "Rincian ketidaksesuaian")["baris"][0][2] == "D 1 CEK"
		teks, wb = berkas_jadi(k)
		assert jahat in teks and "Disetujui oleh" in teks and "Masuk (GR)" in teks, teks[-600:]
		ws = wb.worksheets[-1]
		sel = next(c for r in ws.iter_rows() for c in r if c.value == "=1+1")
		assert sel.data_type == "s", "a formula ran in Excel"
		tolak(lambda: susun("kunjungan", {**periode, "dari": "2024-01-01"}))
		tolak(lambda: susun("kunjungan", {**periode, "dari": "kemarin"}))
		tolak(lambda: susun("kunjungan", {**periode, "dari": "2020-01-01", "sampai": "2020-01-02"}))
		tolak(lambda: susun("kunjungan", {**periode, "spbe": ["like", "%"]}))

		for i, (jenis, st, uom, q) in enumerate((("SPA", "OPEN", "KG", 8000), ("LO", "CONSUMED", "CYL", 560), ("LO", "CANCELLED", "CYL", 100)), 1):
			baris("Dokumen SPBE", i, type=jenis, number=f"CEKLAP/{i}", status=st, uom=uom, qty=q, sumber="Cloud", valid_to="2026-12-01 00:00:00",
				company_name="PT B & C", product="LPG_BULK" if uom == "KG" else "LPG_3KG")
		d = susun("dokumen", {"spbe": kode})
		assert d["periode"].endswith(_periode(today(), today())), d["periode"]
		frappe.db.set_value("Dokumen SPBE", "ceklap-dokumen_spbe-1", "creation", "2026-11-02 08:00:00", update_modified=False)
		assert "2 November 2026" in susun("dokumen", {"spbe": kode})["periode"], "the documents' own dates, not today's"
		assert nilai(d, "Dokumen") == 3 and nilai(d, "LPG curah") == 8000 and nilai(d, "Perlu diperiksa") == 1, d["kpi"]
		assert total(cari(d, "Rincian dokumen"), "Jumlah (tabung)") == 660
		assert nilai(susun("dokumen", {"spbe": kode, "status": "OPEN"}), "Dokumen") == 1
		berkas_jadi(d)
		tolak(lambda: susun("dokumen", {"spbe": kode, "status": "x"}), frappe.ValidationError)

		t = susun("timbangan", {"dari": "2026-12-01", "sampai": "2026-12-07"})
		rinci = cari(t, "Rincian harian per SPBE")
		assert total(rinci, "Dimuat ke truk") == sum(kolom(rinci, "Dimuat ke truk")) == nilai(t, "Dimuat ke truk") and t["data_contoh"]
		berkas_jadi(t)
		tolak(lambda: susun("rekap_harian", {"from_date": "2024-01-01", "to_date": "2026-01-01"}))
		r = susun("rekap_harian", {})
		rinci = cari(r, "Rincian harian per BPT")
		assert total(rinci, "Diproses") == nilai(r, "Tabung diproses") == nilai(r, "Lulus") + nilai(r, "Afkir"), r["kpi"]
		assert sum(len(b["kolom"]) * b["maks_pdf"] for b in r["bagian"] if not b["grafik_saja"]) <= MAKS_PDF_SEL
		if rinci["maks_pdf"] < len(rinci["baris"]):
			assert any("Excel" in c for c in r["catatan"]), "a cut PDF says so"
		berkas_jadi(r)
		s = susun("status_stasiun", {})
		assert nilai(s, "Stasiun") == nilai(s, "Jalan") + nilai(s, "Berhenti")
		berkas_jadi(s)
		for nama in ("perusahaan", "kendaraan", "awak"):
			if frappe.db.exists(f"{nama.title()} SPBE", {"mor": "MOR 3", "deleted_at": ("is", "not set")}):
				m = susun(nama, {"mor": "MOR 3"})
				assert m["bagian"][-1]["jumlah"] == m["kpi"][0]["nilai"], m["kpi"]
				berkas_jadi(m)
		for salah in ("_master", "susun", "", None, ["timbangan"]):
			tolak(lambda x=salah: susun(x, {}))
		tolak(lambda: susun("timbangan", []))

		if frappe.db.exists("User", "operator@chunur.test"):
			for user, nama, saring in (
				("operator@chunur.test", "kunjungan", periode), ("operator@chunur.test", "kendaraan_spbe", periode), ("operator@sumedang.test", "timbangan", {}),
				("operator@sumedang.test", "dokumen", {}), ("operator@sumedang.test", "kunjungan", periode), ("operator@chunur.test", "rekap_harian", {}),
				("operator@chunur.test", "status_stasiun", {}),
			):
				frappe.set_user(user)
				tolak(lambda n=nama, x=saring: susun(n, x), ValueError, frappe.PermissionError)
			frappe.set_user("operator@sumedang.test")
			assert {x[2] for x in cari(susun("rekap_harian", {}), "Rincian harian per BPT")["baris"]} == {"PT Sumedang Indah"}
			frappe.set_user("mor3@contoh.test")
			assert nilai(susun("kunjungan", periode), "Kunjungan") == 3, "MOR 3 reads its own gate"
			frappe.db.set_value("SPBE", kode, "mor", "MOR 1")
			tolak(lambda: susun("kunjungan", periode))
			tolak(lambda: susun("perusahaan", {"mor": "MOR 1"}), ValueError, frappe.ValidationError)
			# a crew another gate made and never shared: its own MOR sees it, another SPBE's operator does not
			frappe.set_user("Administrator")
			frappe.db.set_value("SPBE", kode, "mor", "MOR 3")
			baris("Perusahaan SPBE", 1, mor="MOR 3", code="CEKLAP", nama="PT Cek Laporan", kind="AGENT", status="ACTIVE")
			baris("Awak SPBE", 1, mor="MOR 3", company_id="ceklap-perusahaan_spbe-1", nama="Awak Cek Laporan", role="DRIVER", status="ACTIVE")
			nama_awak = lambda: str(susun("awak", {"mor": "MOR 3"})["bagian"])  # noqa: E731
			assert "Awak Cek Laporan" in nama_awak()
			frappe.set_user("operator@chunur.test")
			try:
				assert "Awak Cek Laporan" not in nama_awak(), "another gate's unshared crew"
			except (ValueError, frappe.ValidationError):  # no crew at all in its scope
				frappe.clear_messages()
		else:
			print("laporan_layar._check: seed_demo's users missing, per-role part skipped")
	finally:
		frappe.set_user("Administrator")
		frappe.db.rollback()
	print("laporan_layar._check: ok")
