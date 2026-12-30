import json
import random
import re
from datetime import datetime, time, timedelta
from pathlib import Path

import frappe
from frappe.custom.doctype.custom_field.custom_field import create_custom_fields
from frappe.custom.doctype.property_setter.property_setter import make_property_setter
from frappe.permissions import add_permission, update_permission_property
from frappe.utils import add_years, getdate, now_datetime, nowdate

from bpt import alokasi, blokir, pengguna, peran, rbs, stok, tiruan
from bpt.brand import BRAND, LOGO, MARK
from bpt.replikasi import log, mode, salinan_atau_asing

ROLE = "BPT User"
OPERATOR = "operator@sumedang.test"
PERTAMINA_USER = "pertamina@contoh.test"
MOR_USER = "mor3@contoh.test"
# The sample sites (DATA CONTOH), one company each (stok: one gudang per company): eight base BPTs, one per Pertamina
# MOR (SMD the original), 25 small ones (Abel 2026-11-09: 3 per MOR, MOR 3 four with CMG, on Jesse's 22-station Ciayu
# layout), Ujung Berung (UJB, MOR 3, Jesse 2026-11-17), and two SPBEs, Chunur and Ujung Berung (`jenis`, Plant Floor.bpt_jenis; Jesse
# 2026-10-30); then every other registered MOR 3 BPT with a location (`_situs_terdaftar`, Abel 2026-12-09). `bagian`: the BPT's share of seed_demo's daily volume, so they don't all show the same totals.
# `terdaftar`: its name on Pertamina's registered list when the site goes by another (UJB)
_S = lambda pf, kode, kota, wilayah, mor, lintang, bujur, seed, bagian, pemilik=None, operator=None, jenis="BPT", terdaftar=None: {  # noqa: E731
	"pf": pf, "kode": kode, "company": pf, "kota": kota, "wilayah": wilayah, "mor": mor, "lintang": lintang,
	"bujur": bujur, "seed": seed, "bagian": bagian, "pemilik": pemilik, "operator": operator, "jenis": jenis,
	"terdaftar": terdaftar,
}
SITUS = [
	_S("PT Sumedang Indah", "SMD", "Kab. Sumedang", "Jawa Barat", 3, -6.86, 107.92, 26, 1, "pemilik@sumedang.test", OPERATOR),
	_S("PT Mebidangro Gas", "MBD", "Kab. Deli Serdang", "Sumatera Utara", 1, 3.55, 98.87, 31, 0.91,
		"pemilik@mebidangro.test", "operator@mebidangro.test"),
	_S("PT Patungraya Gas", "PTR", "Kab. Ogan Ilir", "Sumatera Selatan", 2, -3.22, 104.65, 32, 0.84),
	_S("PT Kedungsepur Gas", "KDS", "Kab. Semarang", "Jawa Tengah", 4, -7.14, 110.40, 34, 0.95),
	_S("PT Gerbangkertosusila Gas", "GKS", "Kab. Sidoarjo", "Jawa Timur", 5, -7.45, 112.70, 35, 0.97),
	_S("PT Mahakam Gas", "MHK", "Kab. Kutai Kartanegara", "Kalimantan Timur", 6, -0.42, 116.99, 36, 0.82),
	_S("PT Mamminasata Gas", "MMS", "Kab. Maros", "Sulawesi Selatan", 7, -5.00, 119.57, 37, 0.88),
	_S("PT Ambon Manise Gas", "AMB", "Kota Ambon", "Maluku", 8, -3.70, 128.18, 38, 0.80),
	# Three more per MOR (Abel 2026-11-09, the client: "tiap bpt beda", not every MOR 3 pin a copy of Sumedang), small
	# bengkel (`bagian` 0.20-0.30) so the add-on seed stays near an hour. MOR 3's three are registered BPTs, named
	# exactly as in terdaftar.json, so each replaces its map copy and its Alokasi row (names fold alike); the rest are
	# invented. Real names with invented figures, like the map copies (Jesse 2026-10-22, no mark).
	_S("PT Serambi Gas Aceh", "SRB", "Kab. Aceh Besar", "Aceh", 1, 5.45, 95.48, 40, 0.20),
	_S("PT Lancang Kuning Gas", "LKG", "Kab. Kampar", "Riau", 1, 0.33, 101.15, 41, 0.25),
	_S("PT Ranah Minang Gas", "RMG", "Kab. Padang Pariaman", "Sumatera Barat", 1, -0.62, 100.25, 42, 0.30),
	_S("PT Batanghari Gas", "BHG", "Kab. Muaro Jambi", "Jambi", 2, -1.60, 103.70, 43, 0.20),
	_S("PT Sang Bumi Gas", "SBG", "Kab. Lampung Selatan", "Lampung", 2, -5.55, 105.35, 44, 0.25),
	_S("PT Rafflesia Gas", "RFG", "Kab. Bengkulu Tengah", "Bengkulu", 2, -3.75, 102.40, 45, 0.30),
	_S("PT BUDI GAS UTAMA", "BGU", "Kab. Bandung", "Jawa Barat", 3, -7.009956, 107.721371, 46, 0.20),
	_S("PT ADHI PETROGAS SARANA", "APS", "Kab. Bogor", "Jawa Barat", 3, -6.509142, 106.855803, 47, 0.25),
	_S("PT ANDALAS KRISNA UTAMA", "AKU", "Kab. Bekasi", "Jawa Barat", 3, -6.280812, 107.126316, 48, 0.30),
	# a fifth for MOR 3 (Abel 2026-11-12: SenSen presents to this BPT), registered name and location from terdaftar.json;
	# its stations and twin are Jesse's from his drawing of BPT Ciayu (TATA["CMG"], twin_cym.js; 2026-11-03, merged 2026-11-17)
	_S("PT CIAYUMAJAKUNING GAS", "CMG", "Kab. Cirebon", "Jawa Barat", 3, -6.783245, 108.624455, 64, 0.30),
	_S("PT Merapi Gas", "MRP", "Kab. Sleman", "DI Yogyakarta", 4, -7.72, 110.36, 49, 0.20),
	_S("PT Pekalongan Raya Gas", "PKR", "Kab. Pekalongan", "Jawa Tengah", 4, -6.95, 109.65, 50, 0.25),
	_S("PT Banyumas Gas", "BYM", "Kab. Banyumas", "Jawa Tengah", 4, -7.45, 109.20, 51, 0.30),
	_S("PT Brantas Gas", "BRT", "Kab. Malang", "Jawa Timur", 5, -8.05, 112.65, 52, 0.20),
	_S("PT Dewata Gas", "DWT", "Kab. Badung", "Bali", 5, -8.60, 115.18, 53, 0.25),
	_S("PT Rinjani Gas", "RNJ", "Kab. Lombok Barat", "Nusa Tenggara Barat", 5, -8.65, 116.15, 54, 0.30),
	_S("PT Barito Gas", "BRO", "Kab. Banjar", "Kalimantan Selatan", 6, -3.35, 114.80, 55, 0.20),
	_S("PT Kapuas Gas", "KPS", "Kab. Kubu Raya", "Kalimantan Barat", 6, -0.10, 109.40, 56, 0.25),
	_S("PT Kahayan Gas", "KHY", "Kab. Pulang Pisau", "Kalimantan Tengah", 6, -2.75, 114.10, 57, 0.30),
	_S("PT Minahasa Gas", "MNH", "Kab. Minahasa Utara", "Sulawesi Utara", 7, 1.45, 124.95, 58, 0.20),
	_S("PT Palu Lore Gas", "PLG", "Kab. Sigi", "Sulawesi Tengah", 7, -1.00, 119.90, 59, 0.25),
	_S("PT Kendari Bahari Gas", "KDB", "Kab. Konawe Selatan", "Sulawesi Tenggara", 7, -4.10, 122.45, 60, 0.30),
	_S("PT Cenderawasih Gas", "CDW", "Kab. Jayapura", "Papua", 8, -2.58, 140.50, 61, 0.20),
	_S("PT Halmahera Gas", "HLM", "Kota Ternate", "Maluku Utara", 8, 0.80, 127.38, 62, 0.25),
	_S("PT Sorong Raya Gas", "SRG", "Kab. Sorong", "Papua Barat Daya", 8, -0.88, 131.30, 63, 0.30),
	# BPT Petras Ujung Berung (Jesse 2026-11-17), registered as PT PATRA TRADING UJUNG BERUNG: `terdaftar` links that
	# Alokasi row and map pin to it under its own name (alokasi.sinkron, alokasi.nama_situs); where Jesse filmed it, 0.4 km
	# from the list's address point
	_S("BPT Petras Ujung Berung", "UJB", "Kota Bandung", "Jawa Barat", 3, -6.938, 107.6937, 65, 0.86,
		terdaftar="PT PATRA TRADING UJUNG BERUNG"),
	# an SPBE owned by SMD's owner, as its own PT (Jesse 2026-10-30: an owner usually runs a BPT and an SPBE); PT Tampomas
	# Elpiji (TPM, Kab. Sumedang) until Abel 2026-12-09 renamed it after the proposal film's "SPBE CHUNUR COMPANY"
	# (patch spbe_chunur renames a seeded TPM)
	_S("PT Chunur", "CNR", "Kab. Cianjur", "Jawa Barat", 3, -6.82, 107.14, 0, 0, "pemilik@sumedang.test",
		"operator@chunur.test", jenis="SPBE"),
	# SPBE Ujung Berung (Abel 2026-12-20): SPBE Live draws its own site for code UJBS (spbe_live.bundle.js TATA_SPBE,
	# twin_spbe.js tata "ujb"), at its real location; no demo users (our team makes them by hand)
	_S("SPBE Ujung Berung", "UJBS", "Kota Bandung", "Jawa Barat", 3, -6.914874, 107.696637, 0, 0, jenis="SPBE"),
]


def _situs_terdaftar(situs: list[dict]) -> list[dict]:
	"""Every other BPT on Pertamina's registered list (bpt/terdaftar.json) with a location, as a sample BPT (Abel
	2026-12-09: every pin on BPT Live's map has records, so the Asisten, Laporan and the downloads work for all of them).
	Its registered name, so it takes that Alokasi row and replaces its map copy (names fold alike, alokasi.sinkron); its
	code by the map copies' rule (bpt_live.bundle.js kodeDari), so a pin keeps its code; small (`bagian` 0.10-0.20,
	fixed per name), the default layout, no demo users. An entry with no location stays a registered row only."""
	lipat = lambda n: " ".join(n.split()).upper()  # noqa: E731  bengkel.lipat_nama (bengkel imports this module)
	ada = {lipat(s["terdaftar"] or s["pf"]) for s in situs}
	pakai, out = {s["kode"] for s in situs}, []
	for i, t in enumerate(json.loads(Path(__file__).with_name("terdaftar.json").read_text())):
		if t.get("lat") is None or t.get("lon") is None or lipat(t["nama"]) in ada:
			continue
		huruf = re.sub(r"[^A-Za-z0-9 ]", "", re.sub(r"^(PT|CV)\.?\s+", "", t["nama"], flags=re.I)).upper()
		kode, n = ("".join(w[0] for w in huruf.split()) + "".join(huruf.split()))[:3], 2
		while kode in pakai:
			kode, n = kode[:2] + str(n), n + 1
		pakai.add(kode)
		kota = t["kota"] or t["area"]
		wilayah = "DKI Jakarta" if "Jakarta" in kota else "Banten" if re.search(
			r"Tangerang|Serang|Lebak|Pandeglang|Cilegon", kota) else "Jawa Barat"
		bagian = round(random.Random(t["nama"]).uniform(0.10, 0.20), 2)
		out.append(_S(t["nama"], kode, kota.replace("Kabupaten ", "Kab. "), wilayah, t["mor"], t["lat"], t["lon"], 100 + i, bagian))
	return out


SITUS += _situs_terdaftar(SITUS)
# The 18 stations of Panduan BPT 2025 §7, in its order (~/Desktop/MotionClone/_library/pertamina/STANDARD.md; the twin's
# layout is MotionClone/bpt-overhaul/research/standard_relayout.md), plus the seal tape split out of §7.18 Pasangan Valve
# as its own station 16, two bench machines in the ruang ganti as at Sumedang (Jesse 2026-10-29): 19 in all.
# (number, name as the standard writes it, workstation type, fixed operators). Manual = operators run it. No annealing:
# the standard allows a BPT without it (§2.1). Operators per station = the rebuilt twin's ST[k].ops, 18 in total (the
# seal-tape operator moved from Pasangan Valve to station 16, with a second beside them); the troli operator counts at
# station 13, so the plant floor's `bpt_operator_keliling` is 0.
STATIONS = [
	(1, "Membongkar dan Memuat Tabung", "Manual", 2),
	(2, "Seleksi Tabung", "Manual", 1),
	(3, "Evakuasi Gas", "Otomatis", 0),
	(4, "Leakage Test", "Otomatis", 0),
	(5, "Pelepasan Valve", "Otomatis", 0),
	(6, "Test Valve Awal", "Manual", 1),
	(7, "Perbaikan Handguard dan Footring", "Otomatis", 0),
	(8, "Functional Test", "Manual", 1),
	(9, "Sandblasting Tabung", "Manual", 1),
	(10, "Pemeriksaan Ketebalan Plat Body Tabung", "Manual", 1),
	(11, "Pemeriksaan Bagian Dalam Tabung", "Manual", 1),
	(12, "Penimbangan Tabung", "Otomatis", 0),
	(13, "Penambahan Plat Balancer", "Manual", 3),
	(14, "Stamping / Pemarkaan", "Manual", 1),
	(15, "Pengecatan dan Penyablonan Tabung", "Manual", 3),
	(16, "Seal Tape Valve", "Manual", 2),
	(17, "Pasangan Valve", "Otomatis", 0),
	(18, "Leakage Test Akhir", "Otomatis", 0),
	(19, "Penimbangan Akhir · Uji Kualitas Cat", "Otomatis", 1),
]
# Each station's role in BPT Live (= the standalone's ST[k].key). The twins match a Workstation record by this key, not
# by its number: layouts number differently, and by number the 18-station twin labelled its sandblaster "Seal Tape
# Katup" (Jesse 2026-10-29). Stored on the Workstation as `bpt_kunci`; the seed and the rules (rbs.TANPA,
# rbs.LANGKAH_AFKIR, stok.PEMAKAIAN) go by it too, so each layout keeps its own numbers.
KUNCI = {
	1: "bongkar", 2: "seleksi", 3: "evak", 4: "leak", 5: "valve", 6: "vtest", 7: "press", 8: "hydro", 9: "blast",
	10: "ut", 11: "dalam", 12: "pas", 13: "las", 14: "stamp", 15: "cat", 16: "seal", 17: "pasang", 18: "leak2",
	19: "akhir",
}
# the trail's source per station role
SUMBER = {
	"bongkar": "Truk SPBE · troli",
	"seleksi": "Pemindai seri · timbangan digital",
	"evak": "Mesin evakuasi gas · sensor tekanan",
	"leak": "Bak test · sensor tekanan",
	"valve": "Mesin buka/pasang valve",
	"vtest": "Valve tester",
	"press": "Mesin press · kamera",
	"hydro": "Kit audit S1 · CAM 1",
	"blast": "Mesin sandblasting",
	"ut": "Metal thickness gauge (ultrasonik)",
	"dalam": "Kamera inspeksi",
	"pas": "PERTA PAS · CAM 2 · 0,002 kg",
	"las": "Stasiun las · timbang ulang",
	"stamp": "Alat stamping · foto",
	"cat": "Booth cat · konveyor gantung",
	"seal": "2 mesin seal tape · ruang ganti",  # tapered valves get seal tape, 3-4 threads left showing (§7.18 p.67)
	"pasang": "Mesin pasang valve · torsi meter",
	"leak2": "Bak test · sensor tekanan",
	"akhir": "Timbangan inline · coating thickness tester",
}
# minutes from the weighing (PERTA PAS, `pas`) to each station; the troli and the paint chain add the waits
MENIT = {
	"bongkar": -23.8, "seleksi": -22.2, "evak": -17.6, "leak": -15.4, "valve": -14, "vtest": -12.1, "press": -11.2,
	"hydro": -8.1, "blast": -3.8, "ut": -2.2, "dalam": -1.3, "pas": 0, "las": 9.3, "stamp": 11.9, "cat": 46.8,
	"seal": 64.9, "pasang": 66.4, "leak2": 69.2, "akhir": 75.4,
}
# PT Sumedang Indah's own layout (Jesse 2026-10-29: Panduan BPT 2025 is a guide, a BPT's layout is its owner's). Its twin
# (twin14.js, tools/bpt_live_14.html) keeps its building, lines and order, plus four stations on the cylinders' paths:
# Stamping after Plat + Las, Tebal Plat and Cek Bagian Dalam after the blast, Pasang Katup before the second leak test.
# No Seleksi station: Cek Berat does it. It weighs before it checks the plate, so _buat_retest never makes a cylinder
# that fails both (rbs names the plate first). Paint thickness is its own station, on 1 cylinder in 20. Operators =
# twin14's ST.ops, 11, plus 2 roaming ones (seal tape, receiving and loading): `bpt_operator_keliling` 2.
STATIONS_SMD = [
	(1, "Pengosongan Gas", "Otomatis", 0),
	(2, "Uji Kebocoran", "Otomatis", 0),
	(3, "Functional Test", "Otomatis", 0),
	(4, "Cek Fisik", "Otomatis", 0),
	(5, "Cek Berat", "Otomatis", 0),
	(6, "Plat + Las", "Manual", 2),
	(7, "Stamping", "Manual", 1),
	(8, "Lepas Katup", "Otomatis", 0),
	(9, "Uji Katup", "Otomatis", 0),
	(10, "Seal Tape Katup", "Manual", 2),
	(11, "Sandblast", "Manual", 1),
	(12, "Tebal Plat", "Manual", 1),
	(13, "Cek Bagian Dalam", "Manual", 1),
	(14, "Cat Ulang", "Manual", 2),
	(15, "Pasang Katup", "Otomatis", 0),
	(16, "Uji Kebocoran Ulang", "Otomatis", 0),
	(17, "Tebal Cat", "Manual", 1),
	(18, "Timbang Akhir", "Manual", 0),
]
KUNCI_SMD = {
	1: "evak", 2: "leak", 3: "hydro", 4: "press", 5: "pas", 6: "las", 7: "stamp", 8: "valve", 9: "vtest", 10: "seal",
	11: "blast", 12: "ut", 13: "dalam", 14: "cat", 15: "pasang", 16: "leak2", 17: "tebalcat", 18: "akhir",
}
# its sources are twin14's ST[k].src (tools/bpt_live_14.html)
SUMBER_SMD = {
	"evak": "Rak purging · sensor tekanan",
	"leak": "Rangka uji bocor 2 jalur · sensor (= stasiun 16)",
	"hydro": "Kit audit S1 · CAM 1",
	"press": "Press straightener · kamera",
	"pas": "PERTA PAS · CAM 2 · timbangan",
	"las": "Gudang las · 2 operator las + 1 operator troli",
	"stamp": "Alat stamping · foto",
	"valve": "Mesin lepas katup",
	"vtest": "Bangku uji katup",
	"seal": "2 mesin seal tape · 2 operator keliling",
	"blast": "Shot blasting · 1 operator mesin",
	"ut": "Metal thickness gauge (ultrasonik)",
	"dalam": "Kamera inspeksi",
	"cat": "Booth cat · 2 operator (1 gantung, 1 semprot)",
	"pasang": "Mesin pasang katup · torsi meter",
	"leak2": "Rangka uji bocor 2 jalur · sensor (= stasiun 2)",
	"tebalcat": "Alat ukur tebal cat",
	"akhir": "Timbangan inline · muat ke truk oleh operator keliling",
}
MENIT_SMD = {
	"evak": -6, "leak": -4.5, "hydro": -3, "press": -1.5, "pas": 0, "las": 8, "stamp": 11, "valve": 14, "vtest": 15,
	"seal": 16, "blast": 20, "ut": 22, "dalam": 23.5, "cat": 35, "pasang": 48, "leak2": 50, "tebalcat": 52, "akhir": 55,
}
# PT CIAYUMAJAKUNING GAS's own layout (CMG; Jesse 2026-11-03, first as code CYM), from his drawing of BPT Ciayu:
# Panduan §7's order on its areas, the stations the drawing leaves out (Seleksi, Pelepasan Valve, Handguard, Tebal Plat,
# Bagian Dalam, Plat Balancer, Uji Kualitas Cat) in the nearest drawn area. Its own stations: Pembersih Seal Tape cleans
# the old tape off removed valves before Test Valve, and Sablon prints after the paint. The first BPT with annealing
# (§7.16 p.64-65, after stamping): only its R4 cylinders pass it (_buat_retest). Leak Test I and II have 5 cavities each,
# Functional Test 8 heads. Operators = its twin's ST.ops (tools/bpt_live_cym.html), 20, none roaming.
STATIONS_CMG = [
	(1, "Membongkar dan Memuat Tabung", "Manual", 2),
	(2, "Seleksi Tabung", "Manual", 1),
	(3, "Evakuasi Tabung", "Otomatis", 0),
	(4, "Leak Test I", "Otomatis", 0),
	(5, "Pelepasan Valve", "Otomatis", 0),
	(6, "Pembersih Seal Tape", "Manual", 1),
	(7, "Test Valve", "Manual", 1),
	(8, "Perbaikan Handguard dan Footring", "Otomatis", 0),
	(9, "Functional Test", "Manual", 1),
	(10, "Sand Blasting", "Manual", 1),
	(11, "Tebal Plat", "Manual", 1),
	(12, "Pemeriksaan Bagian Dalam Tabung", "Manual", 1),
	(13, "Penimbangan", "Otomatis", 0),
	(14, "Penambahan Plat Balancer", "Manual", 3),
	(15, "Stamping", "Manual", 1),
	(16, "Annealing", "Manual", 1),
	(17, "Stasiun Cat", "Manual", 2),
	(18, "Sablon", "Manual", 1),
	(19, "Seal Tape Valve", "Manual", 2),
	(20, "Assy Valve", "Otomatis", 0),
	(21, "Leak Test II", "Otomatis", 0),
	(22, "Penimbangan Akhir · Uji Kualitas Cat", "Otomatis", 1),
]
KUNCI_CMG = {
	1: "bongkar", 2: "seleksi", 3: "evak", 4: "leak", 5: "valve", 6: "bersih", 7: "vtest", 8: "press", 9: "hydro",
	10: "blast", 11: "ut", 12: "dalam", 13: "pas", 14: "las", 15: "stamp", 16: "anneal", 17: "cat", 18: "sablon",
	19: "seal", 20: "pasang", 21: "leak2", 22: "akhir",
}
# the default's sources and minutes where the station is the same
SUMBER_CMG = {
	**SUMBER,
	"bongkar": "Truk SPBE · troli · Area Tabung",
	"leak": "Bak test 5 stasiun · sensor tekanan",
	"bersih": "Bangku pembersih seal tape",
	"hydro": "Kit audit S1 · CAM 1 · 8 stasiun",
	"anneal": "Las sambungan · mesin annealing 640 °C",
	"sablon": "Meja sablon",
	"leak2": "Bak test 5 stasiun · sensor tekanan",
}
# neighbours at least 1 minute apart, so _buat_retest's 0-1 minute jitter never puts a step before the previous one
MENIT_CMG = {**MENIT, "valve": -14.4, "bersih": -13.4, "vtest": -12.3, "dalam": -1.2, "anneal": 20, "sablon": 52}
# BPT Petras Ujung Berung's own layout (UJB; Jesse 2026-11-17), from the official "Peta Luasan Area Retester PT Patra
# Trading Ujung Berung" (workshop 29,55 x 15,20 m): its 14 stations, the document's names in process order. It has no
# Handguard press, Tebal Plat, Bagian Dalam, Seal Tape or final weighing, so no Tebal Plat afkir there (_buat_retest);
# it stamps and has a final leak test. Operators = its twin's ST.ops (tools/bpt_live_ujb.html), 12, none roaming.
STATIONS_UJB = [
	(1, "Bongkar Muat Tabung", "Manual", 2),
	(2, "Seleksi Tabung", "Manual", 1),
	(3, "Evakuasi Tabung", "Otomatis", 0),
	(4, "Leak Test Awal", "Otomatis", 0),
	(5, "Open Valve", "Otomatis", 0),
	(6, "Test Valve", "Manual", 1),
	(7, "Functional Test", "Manual", 1),
	(8, "Sandblasting", "Manual", 1),
	(9, "Penimbangan", "Manual", 1),
	(10, "Las", "Manual", 2),
	(11, "Stamping", "Manual", 1),
	(12, "Paint Booth", "Manual", 2),
	(13, "Close Valve", "Otomatis", 0),
	(14, "Leak Test Akhir", "Otomatis", 0),
]
KUNCI_UJB = {
	1: "bongkar", 2: "seleksi", 3: "evak", 4: "leak", 5: "valve", 6: "vtest", 7: "hydro", 8: "blast", 9: "pas", 10: "las",
	11: "stamp", 12: "cat", 13: "pasang", 14: "leak2",
}
# written out, not spread from SUMBER/MENIT: _check_seed wants exactly the layout's keys
SUMBER_UJB = {
	"bongkar": "Dok konveyor dinding utara · troli",
	"seleksi": "Meja seleksi · timbangan digital",
	"evak": "Mesin evakuasi · cerobong buang",
	"leak": "Bak leak test · sensor tekanan",
	"valve": "Mesin open valve · konveyor rol",
	"vtest": "Bangku test valve",
	"hydro": "Panel functional test dinding timur · CAM 1",
	"blast": "Mesin sandblasting · konveyor masuk",
	"pas": "PERTA PAS · CAM 2 · timbangan meja",
	"las": "Meja las · plat balancer",
	"stamp": "Meja stamping · foto",
	"cat": "Paint booth · exhaust ke dinding selatan",
	"pasang": "Mesin close valve · torsi meter",
	"leak2": "Bak leak test akhir · sensor tekanan",
}
MENIT_UJB = {
	"bongkar": -20, "seleksi": -18.5, "evak": -15, "leak": -12.8, "valve": -11.2, "vtest": -9.8, "hydro": -7, "blast": -3,
	"pas": 0, "las": 8, "stamp": 11, "cat": 40, "pasang": 58, "leak2": 61,
}
# A BPT's layout by its code; every other BPT has the default one. Its stations (number, name, type, operators), their
# role keys, the trail's sources and minutes, and the plant floor's roaming operators.
TATA_BAKU = dict(stasiun=STATIONS, kunci=KUNCI, sumber=SUMBER, menit=MENIT, keliling=0)
TATA = {
	"SMD": dict(stasiun=STATIONS_SMD, kunci=KUNCI_SMD, sumber=SUMBER_SMD, menit=MENIT_SMD, keliling=2),
	"CMG": dict(stasiun=STATIONS_CMG, kunci=KUNCI_CMG, sumber=SUMBER_CMG, menit=MENIT_CMG, keliling=0),
	"UJB": dict(stasiun=STATIONS_UJB, kunci=KUNCI_UJB, sumber=SUMBER_UJB, menit=MENIT_UJB, keliling=0),
}
# a station's name in any layout -> its role key, for the backfill (_isi_kunci); "Seal Tape Katup" (SMD) and "Seal Tape
# Valve" are both `seal`
KUNCI_NAMA = {nama: t["kunci"][no] for t in (TATA_BAKU, *TATA.values()) for no, nama, _, _ in t["stasiun"]}
# Abel 2026-12-10: the pressure test station is "Functional Test" on every layout. Its old names, for patch
# functional_test (renames the Workstations) and for the trails seeded before it, which keep the old text (_jejak_salah)
NAMA_LAMA = {
	"Functional Test / Uji Tekan Tabung": "Functional Test",
	"Uji Hidrostatik": "Functional Test",
	"Fungsional Test": "Functional Test",
	"Hydrostatic Test": "Functional Test",
}
KUNCI_NAMA |= {lama: KUNCI_NAMA[baru] for lama, baru in NAMA_LAMA.items()}


def _tata(kode: str | None) -> dict:
	return TATA.get(kode, TATA_BAKU)


# An SPBE's stations (DATA CONTOH): SPBE Live's ST (~/Desktop/MotionClone/spbe-live/index.html), (number, name, type,
# operators), 15 operators. Its role keys are what SPBE Live will place the records by (Phase 3). Kept out of TATA and
# KUNCI_NAMA, which are BPT layouts: its "Uji Kebocoran" is also SMD's leak test, and _isi_kunci reads names.
STATIONS_SPBE = [
	(1, "Bongkar Tabung Kosong", "Manual", 2),
	(2, "Cek Tabung Kosong", "Otomatis", 0),
	(3, "Pengisian", "Manual", 6),
	(4, "Cek Berat Isi", "Otomatis", 0),
	(5, "Koreksi Isi", "Manual", 1),
	(6, "Uji Kebocoran", "Manual", 1),
	(7, "Pasang Seal Cap", "Manual", 3),
	(8, "Muat ke Truk", "Manual", 2),
]
KUNCI_SPBE = {1: "bongkar", 2: "cek_kosong", 3: "isi", 4: "cek_isi", 5: "koreksi", 6: "bocor", 7: "seal_cap", 8: "muat"}
TATA_SPBE = dict(stasiun=STATIONS_SPBE, kunci=KUNCI_SPBE, keliling=0)
TARGET_SPBE = 10000  # SPBE Live's DAY_TARGET, cylinders filled a day


def _tata_situs(s: dict) -> dict:
	"""A SITUS entry's stations: an SPBE's, or its BPT layout (the Bengkel Baru page's entries have no `jenis`: a BPT)."""
	return TATA_SPBE if s.get("jenis") == "SPBE" else _tata(s["kode"])


# DATA CONTOH mix; R4 only at a BPT with an annealing station (CMG), which adds it in _buat_retest
KELAS = (("R1", 0.25), ("R2", 0.10), ("R3", 0.65))
PABRIKAN = ["DLC", "BRP", "RSPK", "WIK", "MKT"]


def ensure_setup():
	"""Custom fields, workstation types and read access for BPT users. Safe to run again (install and migrate)."""
	from bpt import akses, akun_pc, cctv, hapus, kejadian, perangkat, retest, rilis, wajah_gagal
	from bpt.replikasi import akun, cocok, pastikan_mode

	pastikan_mode()  # an unknown bpt_mode stops migrate before anything is written
	akun.pastikan()  # the role Admin Pertamina; on a copy also 2FA for Pertamina's roles (replikasi/akun.py)
	akses.pastikan()  # Setelan Akses's defaults, once (bpt/akses.py)
	cctv.pastikan()  # the gate CCTV live view's signing key in site config, once (bpt/cctv.py)
	akun_pc.pastikan()  # the role PC BPT (bpt/akun_pc.py)
	retest.pastikan()  # Retest Tabung's daily-cap indexes (bpt/retest.py)
	perangkat.pastikan()  # the role Gate SPBE (bpt/perangkat.py)
	cocok.pastikan()  # the SPBE event DocTypes' date indexes for reconciliation (bpt/replikasi/cocok.py)
	kejadian.pastikan()  # the gate events' list indexes (bpt/kejadian.py)
	wajah_gagal.pastikan()  # the failed face scans' (bpt/wajah_gagal.py)
	hapus.pastikan()  # Deleted Document's index, read for every new item a PC sends (bpt/hapus.py)
	rilis.pastikan()  # Setelan Rilis's default update window, once (bpt/rilis.py)
	create_custom_fields(
		{
			"Plant Floor": [
				dict(fieldname="bpt_sec", fieldtype="Section Break", label="BPT", insert_after="company"),
				dict(fieldname="bpt_kode", fieldtype="Data", label="Kode BPT", insert_after="bpt_sec"),
				# a site is a BPT or an SPBE (Jesse 2026-10-30): scope covers both (peran.LOKASI), BPT screens only BPTs (peran.BPT)
				dict(fieldname="bpt_jenis", fieldtype="Select", label="Jenis Lokasi", options="\nBPT\nSPBE", default="BPT",
					insert_after="bpt_kode", in_standard_filter=1, in_list_view=1),
				dict(fieldname="bpt_kota", fieldtype="Data", label="Kota / Kabupaten", insert_after="bpt_jenis"),
				dict(fieldname="bpt_wilayah", fieldtype="Data", label="Wilayah", insert_after="bpt_kota"),
				dict(fieldname="bpt_col", fieldtype="Column Break", insert_after="bpt_wilayah"),
				dict(fieldname="bpt_target_harian", fieldtype="Int", label="Target Harian (tabung)", insert_after="bpt_col"),
				dict(
					fieldname="bpt_operator_keliling",
					fieldtype="Int",
					label="Operator Keliling",
					description="Operator tanpa stasiun tetap (troli, turun gantungan)",
					insert_after="bpt_target_harian",
				),
				dict(fieldname="bpt_data_contoh", fieldtype="Check", label="Data Contoh", insert_after="bpt_operator_keliling"),
				# where the BPT sits on the Pertamina map in BPT Live
				dict(fieldname="bpt_lintang", fieldtype="Float", label="Lintang", precision="6", insert_after="bpt_data_contoh"),
				dict(fieldname="bpt_bujur", fieldtype="Float", label="Bujur", precision="6", insert_after="bpt_lintang"),
				dict(fieldname="bpt_mor", fieldtype="Select", label="MOR Pertamina", options=peran.MOR_OPSI, insert_after="bpt_bujur",
					in_list_view=1, in_standard_filter=1),
				# a deactivated bengkel (Bengkel Baru, Abel 2026-11-06). Permlevel 1 and read only: only the cloud's
				# bengkel methods set it, through the document
				dict(fieldname="bpt_nonaktif", fieldtype="Check", label="Nonaktif", insert_after="bpt_mor", permlevel=1,
					read_only=1, in_list_view=1),
			],
			# the "Pengguna Baru" form on the first tab, tunggal and the cloud (bpt/pengguna.py, Abel 2026-11-09/12-16). Permlevel 1,
			# like User.roles: everyone may save their own User record, and a self-chosen role or MOR would re-scope
			# the user (peran.ubah). Hidden on the copy (its Pengguna screen manages accounts)
			"User": [
				# the section stays in every mode: bpt_mor and bpt_mesin_bpt sit in it. It follows a custom field:
				# Frappe moves a custom Section Break inserted after a standard field down to the next Section Break,
				# which for user_image is past the Roles tab (meta.sort_fields)
				dict(fieldname="bpt_peran_sec", fieldtype="Section Break", label="Peran & Akses",
					insert_after="bpt_sandi_sementara"),
				dict(fieldname="bpt_peran", fieldtype="Select", label="Peran", options="\n" + "\n".join(pengguna.PERAN),
					insert_after="bpt_peran_sec", permlevel=1, no_copy=1, depends_on='eval:["tunggal","sumber"].includes(frappe.boot.bpt_mode)'),
				dict(fieldname="bpt_mor", fieldtype="Select", label="MOR Pertamina (peran Pertamina MOR)", options=peran.MOR_OPSI,
					insert_after="bpt_peran", permlevel=1,
					depends_on='eval:doc.bpt_peran=="Pertamina MOR" || !["tunggal","sumber"].includes(frappe.boot.bpt_mode)',
					mandatory_depends_on='eval:doc.bpt_peran=="Pertamina MOR"'),
				dict(fieldname="bpt_perusahaan", fieldtype="Link", label="Perusahaan", options="Company",
					insert_after="bpt_mor", permlevel=1, no_copy=1, ignore_user_permissions=1,
					depends_on='eval:["Pemilik BPT","BPT User","Pemilik SPBE","SPBE User","Admin SPBE"].includes(doc.bpt_peran)',
					mandatory_depends_on='eval:["Pemilik BPT","BPT User","Pemilik SPBE","SPBE User","Admin SPBE"].includes(doc.bpt_peran)'),
				dict(fieldname="bpt_bpt", fieldtype="Link", label="BPT", options="Plant Floor", insert_after="bpt_perusahaan",
					permlevel=1, no_copy=1, ignore_user_permissions=1, depends_on='eval:["BPT User","SPBE User","Admin SPBE"].includes(doc.bpt_peran)',
					mandatory_depends_on='eval:["BPT User","SPBE User","Admin SPBE"].includes(doc.bpt_peran)'),
				dict(fieldname="bpt_pantau", fieldtype="Table MultiSelect", label="SPBE yang Dipantau", options="SPBE Dipantau",
					insert_after="bpt_bpt", permlevel=1, no_copy=1, depends_on='eval:doc.bpt_peran=="Pemantau SPBE"',
					mandatory_depends_on='eval:doc.bpt_peran=="Pemantau SPBE"'),
				dict(fieldname="bpt_peran_col", fieldtype="Column Break", insert_after="bpt_pantau"),
				# never stored: pengguna.sebelum hands it to Frappe's own new_password (strength check included)
				dict(fieldname="bpt_sandi", fieldtype="Password", label="Kata Sandi", insert_after="bpt_peran_col",
					permlevel=1, no_copy=1, print_hide=1, report_hide=1, depends_on='eval:["tunggal","sumber"].includes(frappe.boot.bpt_mode)'),
				dict(fieldname="bpt_sandi_ulang", fieldtype="Password", label="Konfirmasi Kata Sandi",
					insert_after="bpt_sandi", permlevel=1, no_copy=1, print_hide=1, report_hide=1,
					depends_on='eval:["tunggal","sumber"].includes(frappe.boot.bpt_mode)'),
				# the User list's columns (pengguna.daftar fills them live in public/js/user_list.js; always empty here)
				*(dict(fieldname=f, fieldtype="Data", label=l, insert_after=a, read_only=1, hidden=1, in_list_view=1,
					permlevel=1, no_copy=1, print_hide=1, report_hide=1)
					for f, l, a in (("bpt_kolom_peran", "Peran", "bpt_sandi_ulang"),
						("bpt_kolom_pt", "Perusahaan / MOR", "bpt_kolom_peran"), ("bpt_kolom_paket", "Paket", "bpt_kolom_pt"))),
				# when an Admin Pertamina issued the account's temporary password (replikasi/akun.py). Permlevel 1 and
				# read only: the user can't clear it by saving its own record; only `akun.ganti_sandi` does
				dict(fieldname="bpt_sandi_sementara", fieldtype="Datetime", label="Sandi Sementara Sejak", insert_after="user_image",
					permlevel=1, read_only=1, hidden=1, no_copy=1, print_hide=1, report_hide=1),
				# the BPT of a bengkel PC's account (role PC BPT, bpt/akun_pc.py; the fieldname is a stored name, kept).
				# Permlevel 1 and read only: nobody re-points it from User Settings.
				# ignore_user_permissions: Frappe fills an empty Link of a new document from its creator's User
				# Permissions, so every operator an owner made got the owner's Plant Floor here (e2e check 10)
				dict(fieldname="bpt_mesin_bpt", fieldtype="Link", label="BPT PC", options="Plant Floor",
					insert_after="bpt_mor", permlevel=1, read_only=1, no_copy=1, print_hide=1, report_hide=1,
					ignore_user_permissions=1),
				# the company whose owner created this account on its Pengguna screen
				# (replikasi/akun_pemilik.py): such an account stays that company's operator for good
				# (akun.cek_user, peran.atur). Set at insert only. ignore_user_permissions: Frappe's new form filled it
				# with the creator's default company, so every account made in Desk was marked (patch
				# tanda_pemilik_salah, demo 2026-11-09)
				dict(fieldname="bpt_dibuat_pemilik", fieldtype="Link", label="Dibuat Pemilik",
					options="Company", insert_after="bpt_mesin_bpt", permlevel=1, read_only=1, hidden=1,
					no_copy=1, print_hide=1, report_hide=1, ignore_user_permissions=1),
				# the account `bengkel.aktifkan(0)` switched off (Bengkel Baru, leak hunt RISK 3, Abel 2026-11-06):
				# reactivation brings back only these, never an owner or machine disabled on purpose before
				dict(fieldname="bpt_nonaktif_bengkel", fieldtype="Check", label="Dinonaktifkan Bersama Bengkel",
					insert_after="bpt_dibuat_pemilik", permlevel=1, read_only=1, hidden=1, no_copy=1, print_hide=1,
					report_hide=1),
			],
			"Workstation": [
				# permlevel 1: a Max owner or operator changes a station's status only (`_kunci_stasiun`)
				dict(
					fieldname="bpt_stasiun",
					fieldtype="Int",
					label="Stasiun BPT (urutan proses)",  # SMD numbers its own order, not §7's (Jesse 2026-10-29)
					insert_after="workstation_type",
					in_list_view=1,
					permlevel=1,
				),
				dict(
					fieldname="bpt_kunci",
					fieldtype="Data",
					label="Peran Stasiun (twin)",
					description="Peran stasiun ini di BPT Live, diisi tim kami",
					insert_after="bpt_stasiun",
					read_only=1,
					permlevel=1,
				),
				dict(
					fieldname="bpt_jumlah_operator", fieldtype="Int", label="Jumlah Operator", insert_after="bpt_kunci",
					permlevel=1,
				),
				dict(
					fieldname="bpt_mati_sejak",
					fieldtype="Datetime",
					label="Berhenti Sejak",
					description="Diisi otomatis saat stasiun berhenti; tercatat di Stasiun Berhenti saat jalan lagi",
					insert_after="bpt_jumlah_operator",
					read_only=1,
					permlevel=1,
				),
			],
			"Stock Entry": [
				dict(
					fieldname="bpt_tanggal",
					fieldtype="Date",
					label="Tutup Hari BPT",
					insert_after="stock_entry_type",
					read_only=1,
					in_standard_filter=1,
				),
				dict(
					fieldname="bpt_workstation",
					fieldtype="Link",
					options="Workstation",
					label="Stasiun (suku cadang)",
					insert_after="bpt_tanggal",
				),
			],
			"Delivery Note": [
				dict(fieldname="bpt_sec", fieldtype="Section Break", label="Tabung Dikirim", insert_after="items"),
				dict(fieldname="bpt_tabung", fieldtype="Table", options="Tabung Dikirim", label="Tabung", insert_after="bpt_sec"),
			],
			# its site: through its Workstation alone, a Max user whose sites have no station yet read every company's downtime
			# (Phase 2, 2026-10-30). peran.kondisi_downtime scopes by it. Not by User Permission: Frappe's report row filter
			# ORs a doctype's permission doctypes (query_report.has_match), and Downtime Analysis has no Plant Floor column,
			# so a second link let every row through export_query
			"Downtime Entry": [
				dict(fieldname="bpt_plant_floor", fieldtype="Link", options="Plant Floor", label="Lokasi", insert_after="workstation",
					fetch_from="workstation.plant_floor", read_only=1, in_standard_filter=1, ignore_user_permissions=1),
			],
			# the package an owner pays for, per company (Jesse 2026-10-22); peran.atur turns it into the Paket Max role
			# a customer belongs to one company (leak hunt 2026-12-09: every company's Max read every customer, and the DO
			# form's address bypass would have shown their addresses); peran.kondisi_pelanggan scopes by it. Not by User
			# Permission, for the reason above. A sample customer (DATA CONTOH) is shared and read only
			"Customer": [
				dict(fieldname="bpt_perusahaan", fieldtype="Link", options="Company", label="Perusahaan (BPT)",
					insert_after="customer_name", in_standard_filter=1, in_list_view=1, ignore_user_permissions=1,
					search_index=1,  # peran.kondisi_pelanggan, and pelanggan._tolak_dobel's lock stays on one company's rows
					depends_on="eval:!doc.bpt_data_contoh"),
				dict(fieldname="bpt_data_contoh", fieldtype="Check", label="Data Contoh", insert_after="bpt_perusahaan",
					read_only=1, permlevel=1, hidden=1),
			],
			"Company": [
				dict(fieldname="bpt_paket", fieldtype="Select", label="Paket PERTA PAS", options="\nPro\nMax", default="Max",
					insert_after="abbr", description="Pro: tanpa BPT Live, Asisten PERTA PAS, Stasiun dan Persediaan."),
			],
		},
		update=True,
	)
	frappe.db.sql("update tabCompany set bpt_paket = 'Max' where ifnull(bpt_paket, '') = ''")  # existing BPTs keep everything
	_pelanggan_perusahaan()
	# every site so far is a BPT; raw SQL skips doc_events, so the change log gets the rows (a no-op outside mode sumber)
	tanpa_jenis = frappe.get_all("Plant Floor", filters={"bpt_jenis": ("is", "not set")}, pluck="name")
	if tanpa_jenis:
		frappe.db.sql("update `tabPlant Floor` set bpt_jenis = 'BPT' where ifnull(bpt_jenis, '') = ''")
		log.catat_banyak("Plant Floor", tanpa_jenis)
	frappe.db.sql("""update `tabDowntime Entry` d join tabWorkstation w on w.name = d.workstation set d.bpt_plant_floor = w.plant_floor
		where ifnull(d.bpt_plant_floor, '') = '' and ifnull(w.plant_floor, '') != ''""")  # downtime filed before the field
	for wtype in ("Otomatis", "Manual"):
		if not frappe.db.exists("Workstation Type", wtype):
			# a copy refuses writes to replicated DocTypes (replikasi/kunci.py); the cloud's rows replace these by name
			lama = frappe.flags.bpt_replikasi
			frappe.flags.bpt_replikasi = True
			try:
				frappe.get_doc({"doctype": "Workstation Type", "workstation_type": wtype}).insert(ignore_permissions=True)
			finally:
				frappe.flags.bpt_replikasi = lama
	_isi_kunci()
	# Read, plus `TULIS` on Max (station status and DOs, `_tulis_max`). ERPNext grants these doctypes only to its own roles. Owners and operators read
	# stations, downtime, stock and DOs on the Max package (Paket Max), granted here. What the other roles (the ATUR
	# roles: owners, operators, Pertamina's) read is Setelan Akses's, projected by akses.terapkan at the end.
	# BPT Live and the Asisten read stations through their BPT (api.twin_snapshot, kendali_twin).
	for role in (peran.PEMILIK, peran.PERTAMINA, peran.PERTAMINA_MOR, peran.MAX, *peran.PERAN_SPBE, peran.PEMANTAU_SPBE):
		if not frappe.db.exists("Role", role):
			frappe.get_doc({"doctype": "Role", "role_name": role, "desk_access": 1}).insert(ignore_permissions=True)
	for role, baca, laporan in ((peran.MAX, BACA, LAPORAN),):
		if not frappe.db.exists("Role", role):
			continue
		# what a role held before (packages, and Pertamina's stations and downtime, 2026-10-22): taken off again
		lepas = sorted(set(BACA) - set(baca))
		if lepas and frappe.db.exists("Custom DocPerm", {"role": role, "parent": ("in", lepas)}):
			frappe.db.delete("Custom DocPerm", {"role": role, "parent": ("in", lepas)})
			for dt in lepas:
				frappe.clear_cache(doctype=dt)
		for report in set(LAPORAN) - set(laporan):
			_cabut_laporan(report, role)
		for dt in baca:
			if not frappe.db.exists("Custom DocPerm", {"parent": dt, "role": role, "permlevel": 0}):
				add_permission(dt, role)
		for dt in ("Item", "Stock Ledger Entry", "Stock Entry", "Delivery Note", "Downtime Entry"):  # the report views
			if dt in baca:
				update_permission_property(dt, role, 0, "report", 1)
		if "Delivery Note" in baca:  # the surat jalan: owners and operators print their own DOs
			update_permission_property("Delivery Note", role, 0, "print", 1)
		for report in laporan:
			_izinkan_laporan(report, role)
	_tulis_max()
	# Items are shared by every BPT company: a company-scoped user must still open one whose defaults name another
	make_property_setter("Item Default", "company", "ignore_user_permissions", 1, "Check", validate_fields_for_doctype=False)
	# no HR: a downtime is a machine's, never a named operator's
	make_property_setter("Downtime Entry", "operator", "reqd", 0, "Check", validate_fields_for_doctype=False)
	make_property_setter("Downtime Entry", "operator", "hidden", 1, "Check", validate_fields_for_doctype=False)
	# "Pengguna Baru" (bpt/pengguna.py): the full form, not quick entry; no welcome e-mail by default (no mail server
	# yet: the admin types the password)
	make_property_setter("User", None, "quick_entry", 0, "Check", for_doctype=True)
	make_property_setter("User", "send_welcome_email", "default", "0", "Text", validate_fields_for_doctype=False)
	# one gudang per BPT: Gudang opens as a list (public/js/warehouse_list.js hides the root folder), not ERPNext's tree
	make_property_setter("Warehouse", None, "default_view", "List", "Select", for_doctype=True)
	for field in ("account", "is_group"):  # accounting, and the root folder the list hides anyway
		make_property_setter("Warehouse", field, "in_list_view", 0, "Check", validate_fields_for_doctype=False)
	# the same for Company: its Tree view is refused (blokir.bundle.js POHON_TOLAK), so /desk/company was "not found" and
	# Administrator had no way from the menu to a company's package (BPT sidebar "Perusahaan (Paket)", tunggal only)
	make_property_setter("Company", None, "default_view", "List", "Select", for_doctype=True)
	make_property_setter("Company", "bpt_paket", "in_list_view", 1, "Check", validate_fields_for_doctype=False)
	for field in ("parent_company", "accounts_frozen_till_date", "role_allowed_for_frozen_entries"):  # accounting
		make_property_setter("Company", field, "in_list_view", 0, "Check", validate_fields_for_doctype=False)
	# the form keeps what BPT uses (blokir.SEMBUNYI hides the rest), with examples; no "New": a bengkel comes from the
	# Bengkel page or the seed, whose inserts in_create doesn't touch (blokir._pangkas drops it from the boot too)
	make_property_setter("Company", None, "in_create", 1, "Check", for_doctype=True)
	for field, contoh in CONTOH_PERUSAHAAN.items():
		if frappe.get_meta("Company").get_field(field):
			make_property_setter("Company", field, "placeholder", contoh, "Data", validate_fields_for_doctype=False)
	_siapkan_perusahaan()
	_cetak()
	_sembunyikan_ikon()
	alokasi.sinkron()   # a row per BPT in Pertamina's network (bpt/alokasi.py)
	alokasi.baca_saja_cloud()  # on the cloud the figures are the copy's, read-only (§6.6)
	blokir.rapikan_form()
	blokir.terapkan()
	# Frappe turns a script report into a queued "prepared report" after one run over 15 s (Report.execute_script_report,
	# disable_prepared_report doesn't stop it); our screens, peran._check and the Asisten read `result` at once
	# ERPNext's own that BPT shows (`LAPORAN`) too: Stok Gudang was switched by one slow run (2026-12-25)
	for saring in ({"module": "BPT"}, {"name": ("in", list(LAPORAN))}):
		frappe.db.set_value("Report", {**saring, "prepared_report": 1}, "prepared_report", 0, update_modified=False)
	_ensure_brand()
	_login_demo()
	peran.sinkron()
	# last: migrate has synced the page, report and icon JSON roles back by now; this sets the ATUR roles' rows
	akses.terapkan()


def _siapkan_perusahaan():
	"""No accounting on any company (stock posts no GL); the gudang, the items and no ERPNext default warehouses on every
	company with a BPT, and on the default company (after the setup wizard, before the first BPT). Another site's company
	(an SPBE) keeps its own warehouses (2026-10-30). A copy sets up only the default: the BPT companies are not replicated
	(spec §15 item 2), so setting them up would fail migrate."""
	default = frappe.defaults.get_global_default("company") or frappe.db.get_value("Company", {}, "name")
	if mode() == "salinan":
		semua = bpt = [default] if default else []
	else:
		semua = frappe.get_all("Company", pluck="name", order_by="creation")
		bpt = frappe.get_all("Plant Floor", filters=peran.BPT | {"company": ("is", "set")}, pluck="company")
	for company in semua:
		_tanpa_akuntansi(company)
	for company in sorted(set(bpt) | ({default} if default else set())):
		stok.ensure_masters(company)


def _kunci(nama: str) -> str | None:
	"""A station's role key from its name, "<KODE>-NN <name>" or the bare name; None for a name of no layout."""
	return KUNCI_NAMA.get(re.sub(r"^\S+-\d+ ", "", nama or ""))


def nama_baru(nama: str) -> str:
	"""A station name, bare or "<KODE>-NN <name>", with an old name (NAMA_LAMA) replaced by its current one."""
	m = re.match(r"(\S+-\d+ )?(.*)$", nama or "", re.S)
	return (m[1] or "") + NAMA_LAMA.get(m[2], m[2])


def _isi_kunci():
	"""bpt_kunci for the stations made before it (Jesse 2026-10-29), read from their names. A set key is never
	overwritten; a station whose name is of no layout keeps none, and the twin places it by number. BPT stations only: an
	SPBE's "Uji Kebocoran" would become the BPT's leak test (2026-10-30)."""
	bpt = frappe.get_all("Plant Floor", filters=peran.BPT, pluck="name")
	if not bpt:
		return
	for ws in frappe.get_all(
		"Workstation", filters={"bpt_stasiun": (">", 0), "bpt_kunci": ("is", "not set"), "plant_floor": ("in", bpt)},
		fields=["name", "workstation_name"],
	):
		if kunci := _kunci(ws.workstation_name):
			frappe.db.set_value("Workstation", ws.name, "bpt_kunci", kunci, update_modified=False)
			log.catat("Workstation", ws.name)  # set_value skips doc_events (a no-op outside mode sumber)


CONTOH_PERUSAHAAN = {  # the Company form's placeholders (setup, after the package's Property Setters)
	"company_name": "PT Contoh Gas", "abbr": "CTH", "default_currency": "IDR", "country": "Indonesia",
	"phone_no": "022 1234567", "email": "bpt@contoh.co.id", "website": "https://contoh.co.id",
}


CETAK_SEMBUNYI = {
	"Delivery Note Item": (
		"returned_qty", "discount_amount", "distributed_discount_amount", "rate", "amount", "stock_uom_rate",
		"grant_commission", "weight_per_unit", "total_weight", "packed_qty",
	),
	"Delivery Note": (
		"total", "grand_total", "rounded_total", "in_words", "amount_eligible_for_commission",
		"base_grand_total", "currency", "per_billed", "per_installed",  # the report view's default columns
	),
	"Stock Entry": (
		"total_amount", "value_difference", "total_additional_costs", "is_opening", "process_loss_percentage",
		"process_loss_qty",
	),
	"Stock Entry Detail": ("valuation_rate", "amount", "landed_cost_voucher_amount"),
	"Workstation": ("hour_rate",),
	"Downtime Entry": ("naming_series",),
}


SURAT_JALAN = "Surat Jalan BPT"


def _cetak():
	"""Prints (rendered by bpt/cetak.py): a DO prints as a surat jalan, nothing prints "None", a font that loads."""
	# the DO's default print: its cylinders, compact (bpt/templates/surat_jalan.html; edit it there, migrate copies it)
	html = (Path(__file__).parent / "templates" / "surat_jalan.html").read_text()
	if not frappe.db.exists("Print Format", SURAT_JALAN):
		frappe.get_doc({
			"doctype": "Print Format", "name": SURAT_JALAN, "doc_type": "Delivery Note", "module": "BPT", "standard": "No",
			"custom_format": 1, "print_format_type": "Jinja", "html": html,
		}).insert(ignore_permissions=True)
	elif frappe.db.get_value("Print Format", SURAT_JALAN, "html") != html:
		frappe.db.set_value("Print Format", SURAT_JALAN, "html", html)
	make_property_setter("Delivery Note", None, "default_print_format", SURAT_JALAN, "Data", for_doctype=True)
	# the Standard format stays selectable: without ERPNext's money columns, which ran off the page at Rp 0,00. Nor
	# are they a report view's columns (and its print), even those a user's saved settings still list
	for dt, fields in CETAK_SEMBUNYI.items():
		meta = frappe.get_meta(dt)
		for f in fields:
			for prop, nilai in (("print_hide", 1), ("report_hide", 1), ("in_list_view", 0)):  # DO list: Grand Total, % Installed
				if meta.get_field(f) and bool(meta.get_field(f).get(prop)) != bool(nilai):
					make_property_setter(dt, f, prop, nilai, "Check", validate_fields_for_doctype=False)
	# ERPNext's DN formats leave the cylinders out; its sample letterheads print doc.company, which retests don't have
	frappe.db.set_value("Print Format", {"name": ("in", ("Delivery Note Standard", "Delivery Note with Item Image"))}, "disabled", 1)
	frappe.db.set_value("Letter Head", {"name": ("in", ("Company Letterhead", "Company Letterhead - Grey"))}, "disabled", 1)
	# ERPNext's reports name its sample letterheads ("Gadgets International"), which their Print/PDF dialog pre-fills
	frappe.db.set_value("Report", {"letter_head": ("is", "set")}, "letter_head", None, update_modified=False)
	# "Default" is a font stack with a stray quote (frappe/www/printview.py), which drops the whole declaration
	if frappe.db.get_single_value("Print Settings", "font") != "Inter":
		frappe.db.set_single_value("Print Settings", "font", "Inter")


def _tanpa_akuntansi(company: str):
	"""No accounting: stock moves post no GL (only allowed to flip while no stock ledger exists, so do it early)."""
	if frappe.db.get_value("Company", company, "enable_perpetual_inventory") and not frappe.db.exists("Stock Ledger Entry", {"company": company}):
		frappe.db.set_value("Company", company, "enable_perpetual_inventory", 0)


# Read access for owners and operators beyond their own doctypes on Max (role peran.MAX). The rest (a site's Plant
# Floor and Company on every package, Pertamina's BPTs) is akses.DASAR since Setelan Akses (2026-11-24)
BACA = (
	"Plant Floor", "Workstation", "Workstation Type", "Downtime Entry",
	"Item", "Warehouse", "Stock Entry", "Stock Ledger Entry", "Delivery Note", "Customer", "Company",
	"Stock Settings",  # the Stock Entry form reads it on load (a 403 dialog without)
)
LAPORAN = ("Stock Projected Qty", "Stock Ledger", "Downtime Analysis")  # Stock Balance is a background (prepared) report
# Write on Max (Abel 2026-12-09): owners and operators had no role that wrote a station's status or a DO, so a real BPT
# could record neither a breakdown nor a shipment. They change their own stations' status (a Problem stamps the downtime,
# `utils.catat_downtime`) and make, submit and cancel their own company's DOs (`pengiriman.validate` checks every
# cylinder). Scope is the User Permissions' (`peran.atur`); Setelan Akses `stasiun`/`kirim` off refuses the write too
# (`akses.boleh_doc` judges every ptype). No delete, rename or amend; a Workstation is never created here.
TULIS = {"Workstation": ("write",), "Delivery Note": ("write", "create", "submit", "cancel")}
# every other Workstation field is permlevel 1, which Max only reads: Frappe puts a level-1 value back on save
# (`validate_higher_perm_levels`) and the form shows it read only, so a station's name, number, site, type, working
# hours and `disabled` (ERPNext's status broadcast crashes on it) stay our team's
STASIUN_UBAH = ("status",)
# The DO form validates the customer's group and territory links (validate_link_and_fetch): shared masters, no tenant data
PILIH = ("Customer Group", "Territory")


def _tulis_max() -> None:
	"""Paket Max's write rows (`TULIS`) and the station field lock (`_kunci_stasiun`); idempotent, every migrate."""
	if not frappe.db.exists("Role", peran.MAX):
		return
	_kunci_stasiun()
	for dt, hak in TULIS.items():
		if not frappe.db.exists("Custom DocPerm", {"parent": dt, "role": peran.MAX, "permlevel": 0}):
			add_permission(dt, peran.MAX)
		for ptype in hak:
			update_permission_property(dt, peran.MAX, 0, ptype, 1)
		frappe.clear_cache(doctype=dt)
	for dt in PILIH:  # select only: the link check, no list or form
		if not frappe.db.exists("Custom DocPerm", {"parent": dt, "role": peran.MAX, "permlevel": 0}):
			add_permission(dt, peran.MAX)
			update_permission_property(dt, peran.MAX, 0, "read", 0)
		update_permission_property(dt, peran.MAX, 0, "select", 1)
		frappe.clear_cache(doctype=dt)


def _kunci_stasiun() -> None:
	"""Every Workstation field but `STASIUN_UBAH` to permlevel 1 (bpt's own fields are permlevel 1 in their Custom
	Field), and Paket Max reads level 1 (the list's Stasiun column, the form)."""
	meta = frappe.get_meta("Workstation", cached=False)
	for df in meta.fields:
		if df.fieldname in STASIUN_UBAH or df.fieldtype in frappe.model.display_fieldtypes or df.get("is_custom_field"):
			continue
		if (df.permlevel or 0) != 1:
			make_property_setter(
				"Workstation", df.fieldname, "permlevel", 1, "Int", validate_fields_for_doctype=False
			)
	if not frappe.db.exists("Custom DocPerm", {"parent": "Workstation", "role": peran.MAX, "permlevel": 1}):
		add_permission("Workstation", peran.MAX, 1)
	# who wrote every field before the lock still does: our team (System Manager, ERPNext's Manufacturing User)
	for role in ("System Manager", "Manufacturing User"):
		if not frappe.db.exists("Custom DocPerm", {"parent": "Workstation", "role": role, "permlevel": 1}):
			add_permission("Workstation", role, 1)
		update_permission_property("Workstation", role, 1, "write", 1)
	frappe.clear_cache(doctype="Workstation")
# Desktop icons besides bpt's own that stay: label -> (hidden, roles). Every other one is hidden, System Manager only.
# Manufacturing and Stock: owners and operators on Max only (Jesse 2026-10-22), not Pertamina.
ADMIN, MAKS = ("System Manager",), ("System Manager", peran.MAX)
IKON = {
	# their screens worth a link are in the Developer menu (Abel 2026-12-26: three admin tiles were two too many)
	"Users": (1, ADMIN),
	"System": (1, ADMIN),
	"Manufacturing": (0, MAKS),
	"Stock": (0, MAKS),
	"AutoERP": (1, MAKS),  # the folder of Manufacturing and Stock: a child whose parent isn't permitted is dropped
	"ERPNext": (1, MAKS),  # the same folder on upstream ERPNext, which AutoERP renamed
}
# desktop order after BPT (idx 0), SPBE (1), Laporan (2), Alokasi (3) and Pengguna (4) (their desktop_icon/*.json): the
# work first (Jesse 2026-10-18), Developer (10) last
URUTAN = {"Manufacturing": 5, "Stock": 6}
# ERPNext sidebars that stay, cut down to what BPT uses, in this order (the icon opens the first item)
SIDEBAR = {
	"Manufacturing": ("Workstation", "Plant Floor", "Downtime Entry", "Downtime Analysis", "Workstation Type"),
	# Customer is not in ERPNext's Stock sidebar: added so Persediaan reaches Pelanggan beside DO (Abel 2026-12-09)
	"Stock": ("Stock Entry", "Delivery Note", "Customer", "Stock Projected Qty", "Stock Ledger", "Item", "Warehouse"),
}
TAMBAH_SIDEBAR = {"Customer"}  # links SIDEBAR adds where ERPNext's own sidebar has none
# the names the BPT sidebar uses (bpt/workspace_sidebar/bpt.json), so every sidebar calls a thing the same
LABEL = {
	"Workstation": "Daftar Stasiun", "Plant Floor": "Daftar BPT", "Workstation Type": "Tipe Stasiun",
	"Downtime Entry": "Stasiun Berhenti", "Downtime Analysis": "Analisis Stasiun Berhenti", "Stock Projected Qty": "Stok Gudang",
	"Stock Ledger": "Buku Stok", "Delivery Note": "Surat Jalan (DO)", "Item": "Barang", "Warehouse": "Gudang",
	"Customer": "Pelanggan", "Stock Entry": "Stok Masuk & Keluar",
}
# sidebar icons (Lucide, frappe/public/icons/lucide/icons.svg); bpt.json uses the same ones
IKON_MENU = {
	"Workstation": "factory", "Plant Floor": "building-2", "Downtime Entry": "timer-off", "Downtime Analysis": "chart-bar",
	"Workstation Type": "layers", "Stock Entry": "arrow-left-right", "Delivery Note": "file-text",
	"Stock Projected Qty": "chart-column", "Stock Ledger": "notebook-text", "Item": "package", "Warehouse": "warehouse", "Customer": "users",
}


def _izinkan_laporan(report: str, role: str = ROLE):
	"""A Custom Role replaces the report's roles, so it carries them over plus `role`."""
	name = frappe.db.get_value("Custom Role", {"report": report})
	doc = frappe.get_doc("Custom Role", name) if name else frappe.get_doc({"doctype": "Custom Role", "report": report})
	have = {r.role for r in doc.roles}
	if not name:
		have_report = frappe.get_all("Has Role", filters={"parent": report, "parenttype": "Report"}, pluck="role")
		for ada in have_report:  # not `role`: shadowing it skipped the save below on every fresh site
			doc.append("roles", {"role": ada})
			have.add(ada)
	if role not in have:
		doc.append("roles", {"role": role})
		doc.save(ignore_permissions=True)


def _cabut_laporan(report: str, role: str):
	"""Take `role` off a report's Custom Role (see _izinkan_laporan)."""
	name = frappe.db.get_value("Custom Role", {"report": report})
	doc = frappe.get_doc("Custom Role", name) if name else None
	if doc and any(r.role == role for r in doc.roles):
		doc.set("roles", [r for r in doc.roles if r.role != role])
		doc.save(ignore_permissions=True)


def _sembunyikan_ikon():
	"""Only BPT, Manufacturing and Stock on the desktop: no buying, selling, accounting, taxes. Server-side for
	non-admins (roles), visual for Administrator (hidden). Re-applied every migrate because ERPNext's icon and sidebar
	JSON would bring them back."""
	for name in frappe.get_all("Desktop Icon", filters={"standard": 1, "app": ("!=", "bpt")}, pluck="name"):
		icon = frappe.get_doc("Desktop Icon", name)
		hidden, roles = IKON.get(name, (1, ADMIN))
		idx = URUTAN.get(name, icon.idx)
		if icon.hidden == hidden and icon.idx == idx and {r.role for r in icon.roles} == set(roles):
			continue
		icon.hidden, icon.idx = hidden, idx
		icon.set("roles", [{"role": r} for r in roles])
		icon.save(ignore_permissions=True)
	for name, keep in SIDEBAR.items():
		sidebar = frappe.get_doc("Workspace Sidebar", name) if frappe.db.exists("Workspace Sidebar", name) else None
		ada = {i.link_to: i for i in sidebar.items if i.type == "Link"} if sidebar else {}
		items = [
			{**(ada[k].as_dict(no_default_fields=True) if k in ada else {"type": "Link", "link_type": "DocType", "link_to": k}),
				"child": 0, "indent": 0, "label": LABEL.get(k) or ada[k].label, "icon": IKON_MENU[k]}
			for k in keep if k in ada or k in TAMBAH_SIDEBAR
		]
		if not items or [(i.link_to, i.label, i.icon) for i in sidebar.items] == [(i["link_to"], i["label"], i["icon"]) for i in items]:
			continue
		sidebar.set("items", items)
		sidebar.save(ignore_permissions=True)
	frappe.db.delete("Desktop Layout")  # a saved layout would show the hidden icons again
	frappe.cache.delete_key("desktop_icons")
	_sidebar_sistem()


# The demo switches sat in Frappe's System sidebar from 2026-11-16 (appended here every migrate); since 2026-11-19 they
# are in the Developer sidebar (`workspace_sidebar/developer.json`), so this takes them, and their Demo section, out.
SISTEM_DEMO = ("Retest Demo", "SPBE Demo")


def _sidebar_sistem():
	if not frappe.db.exists("Workspace Sidebar", "System"):
		return
	sidebar = frappe.get_doc("Workspace Sidebar", "System")
	sisa = [
		i for i in sidebar.items
		if not (i.link_to in SISTEM_DEMO or (i.type == "Section Break" and i.label == "Demo"))
	]
	if len(sisa) != len(sidebar.items):
		sidebar.set("items", sisa)
		sidebar.save(ignore_permissions=True)


# Labels Frappe/ERPNext pass through __() that still name them; the site language is Indonesian.
TERJEMAHAN = {
	"Kejadian Gate SPBE": "Kejadian Gate",
	"Wajah Gagal SPBE": "Wajah Gagal",
	# the list Filter popover (Abel 2026-12-27): Frappe's id file reads "Aku S" for Is, "Suka" for Like
	"Equals": "Sama dengan",
	"Not Equals": "Tidak sama dengan",
	"Like": "Mengandung",
	"Not Like": "Tidak mengandung",
	"In": "Salah satu dari",
	"Not In": "Bukan salah satu dari",
	"Is": "Terisi atau kosong",
	"Greater Than": "Lebih dari",
	"Less Than": "Kurang dari",
	"Greater Than Or Equal To": "Minimal",
	"Less Than Or Equal To": "Maksimal",
	"Between": "Antara",
	"Timespan": "Rentang waktu",
	"Before": "Sebelum",
	"After": "Setelah",
	"On or Before": "Sampai dengan",
	"On or After": "Mulai dari",
	"Add a Filter": "Tambah filter",
	"Clear Filters": "Hapus filter",
	"Apply Filters": "Terapkan",
	"No filters selected": "Belum ada filter",
	"values separated by commas": "pisahkan dengan koma",
	"use % as wildcard": "boleh sebagian kata",
	"Edit Filter": "Ubah filter",
	"Remove Filter": "Hapus filter ini",
	"Clear all filters": "Hapus semua filter",
	"Filters {0}": "Filter {0}",
	"Set:Field value is set": "Terisi",
	"Not Set:Field value is not set": "Kosong",
	"Descendants Of": "Di bawah",
	"Descendants Of (inclusive)": "Di bawah, termasuk dirinya",
	"Not Descendants Of": "Bukan di bawah",
	"Ancestors Of": "Di atas",
	"Not Ancestors Of": "Bukan di atas",
	"Last 7 Days": "7 hari terakhir",
	"Last 14 Days": "14 hari terakhir",
	"Last 30 Days": "30 hari terakhir",
	"Last 90 Days": "90 hari terakhir",
	"Last Week": "Minggu lalu",
	"Last Month": "Bulan lalu",
	"Last Quarter": "Kuartal lalu",
	"Last Year": "Tahun lalu",
	"Next 7 Days": "7 hari ke depan",
	"Next 14 Days": "14 hari ke depan",
	"Next 30 Days": "30 hari ke depan",
	"Next Week": "Minggu depan",
	"Next Month": "Bulan depan",
	"Next Year": "Tahun depan",
	"DRIVER": "AMT (truk agen)",  # Awak SPBE's stored role code (Abel 2026-12-23)
	# the role as Desk shows it (Abel 2026-12-27): whole strings only, so "Pertamina MOR", "Admin Pertamina" and the
	# company's name in a sentence stay; the role's record name is never renamed
	"Pertamina": "Pertamina Pusat",
	"Frappe Light": "Terang",
	"Timeless Night": "Gelap",
	"Frappe Framework": BRAND,
	"AutoERP": BRAND,
	"AutoERP Settings": "Pengaturan Sistem",
	"ERPNext": BRAND,  # upstream ERPNext's names for the same labels
	"ERPNext Settings": "Pengaturan Sistem",
	"Login to {0}": "Masuk ke {0}",
	"Collapse": "Tutup sidebar",  # the sidebar toggle (Abel 2026-10-28); Frappe's id file says "Jatuh" (fall)
	"Stock": "Persediaan",  # ERPNext's id file has it lowercase: the Stock sidebar header and desktop tile
	"Manufacturing": "Stasiun",  # its tile and sidebar hold the stations; a BPT makes nothing (Jesse 2026-10-29)
	# the lists' own titles, in the menu's words (Abel 2026-12-25; ERPNext's id file: Entri Persediaan, Nota Pengiriman;
	# Workstation and Downtime Entry: translations/id.csv)
	"Stock Entry": "Stok Masuk & Keluar",
	"Delivery Note": "Surat Jalan",
	"Perangkat Lokasi": "PC Lokasi",
	"Baca Kamera": "Log Baca Kamera",
	"Setelan Rilis": "Jadwal Update PC",
	"Awak SPBE": "AMT SPBE",
	"Override SPBE": "Truk Ditahan SPBE",
	"Event Palang SPBE": "Catatan Palang SPBE",
	"Warehouse": "Gudang",  # the id file leaves it in English: Gudang's list title and "Tambah Gudang"
	"[Important] [AutoERP] Auto Reorder Errors": f"[Penting] [{BRAND}] Galat Pemesanan Ulang Otomatis",
	"[Important] [ERPNext] Auto Reorder Errors": f"[Penting] [{BRAND}] Galat Pemesanan Ulang Otomatis",
	# the Address form and the Customer's address block, left in English by the id file (Abel 2026-12-09)
	"Address Title": "Judul Alamat",
	"Address Type": "Jenis Alamat",
	"Address Line 1": "Alamat",
	"Address Line 2": "Alamat (lanjutan)",
	"City/Town": "Kota/Kabupaten",
	"County": "Kecamatan",
	"State/Province": "Provinsi",
	"Postal Code": "Kode Pos",
	"Phone": "Telepon",
	"Fax": "Faks",
	"Billing": "Penagihan",
	"Shipping": "Pengiriman",
	"Preferred Billing Address": "Alamat Penagihan Utama",
	"Preferred Shipping Address": "Alamat Pengiriman Utama",
	"Is Your Company Address": "Alamat Perusahaan Sendiri",
	"Link Document Type": "Jenis Dokumen",
	"Link Name": "Nama Dokumen",
	"Link Title": "Judul Dokumen",
	"New Address": "Alamat Baru",
	"New Contact": "Kontak Baru",
	"No contacts added yet.": "Belum ada kontak.",
	"Primary Address and Contact": "Alamat dan Kontak Utama",
	"Customer Primary Address": "Alamat Utama Pelanggan",
	"Customer Primary Contact": "Kontak Utama Pelanggan",
	# Dokumen SPBE's Select values, stored as the gate's English codes (Abel 2026-12-15; labels as Data Kendaraan's)
	"OPEN": "Belum dipakai",  # Event Palang SPBE's OPEN is "Dibuka" (public/js/event_palang.js)
	"IN_USE": "Sedang dipakai",
	"CONSUMED": "Selesai",
	"CANCELLED": "Batal",
	"Cloud": "BPT Auto",  # sumber: stored values, sent on the wire, never renamed
	"Manual gate": "Dibuat di gate",
	"Belum dicek cloud": "Belum dicek",
	"LPG_BULK": "LPG curah",
	"LPG_3KG": "LPG 3 kg",
	"LPG_5_5KG": "LPG 5,5 kg",
	"LPG_12KG": "LPG 12 kg",
	"LPG_50KG": "LPG 50 kg",
	"KG": "kg",
	"CYL": "tabung",
	"IN_SITE": "Di dalam",  # Kunjungan SPBE's state: CANCELLED is now "Batal", so the other two follow
	"COMPLETED": "Selesai",
	# the other SPBE DocTypes' Select codes, in Kunjungan Truk's words (Abel 2026-12-25)
	"Data sebelum SPA/LO cloud": "Dokumen lama, dibuat sebelum ada BPT Auto",  # spbe.ALASAN_LAMA
	"RECEIVING": "Bongkar",
	"DISPATCH": "Muat",
	"SKID_TANK": "Skid tank",
	"AGENT_TRUCK": "Truk agen",
	"OWNER": "Milik sendiri",
	"TRANSPORTER": "Transportir",
	"AGENT": "Agen",
	"ACTIVE": "Aktif",
	"INACTIVE": "Nonaktif",
	"BLOCKED": "Diblokir",
	"LOST": "Hilang",
	"REPLACED": "Diganti",
	"ALLOW": "Diizinkan",
	"REJECT": "Ditolak",
	"IN": "Masuk",
	"OUT": "Keluar",
	"AUTO": "Otomatis",
	"OVERRIDE": "Izin petugas",
	"MANUAL": "Manual",
	"POWER": "Listrik padam",
}
# Help menu items hidden on every site: Frappe's own, and the four upstream ERPNext adds (AutoERP ships none)
BANTUAN_SEMBUNYI = ("About", "Frappe Support", "Documentation", "User Forum", "Frappe School", "Report an Issue")


def _tanpa_daftar():
	"""A copy takes no sign-up and no account made by SSO (`oauth2_logins` creates Website Users while sign-up is
	on): accounts are Admin Pertamina's. Server-side `blokir.SALINAN_METODE` refuses `sign_up` too."""
	if mode() == "salinan" and not frappe.db.get_single_value("Website Settings", "disable_signup"):
		frappe.db.set_single_value("Website Settings", "disable_signup", 1)


def _ensure_brand():
	"""Whitelabel the site as PERTA PAS: names, logos, Help menu, email footer. Also two security settings: System
	Settings allow_error_traceback and enable_telemetry off, and OAuth Settings dynamic client registration off (a separate doctype, saved on
	its own). Idempotent; runs on every migrate. On a copy also Website Settings disable_signup."""
	_tanpa_daftar()
	for field, value in {
		"app_name": BRAND,
		"app_logo": LOGO,
		"favicon": MARK,
		"splash_image": MARK,
		"brand_html": f'<img src="{LOGO}" alt="{BRAND}" style="height: 28px">',
		"footer_powered": "PT Perta Solusi Energi",
	}.items():
		if frappe.db.get_single_value("Website Settings", field) != value:
			frappe.db.set_single_value("Website Settings", field, value)

	navbar = frappe.get_single("Navbar Settings")
	changed = navbar.app_logo != MARK
	navbar.app_logo = MARK
	for item in navbar.help_dropdown:
		if item.item_label in BANTUAN_SEMBUNYI and not item.hidden:
			item.hidden = changed = 1
	if changed:
		navbar.save(ignore_permissions=True)

	system = frappe.get_single("System Settings")
	wanted = {
		"app_name": BRAND,
		"disable_standard_email_footer": 1,  # drops ERPNext's "Sent via AutoERP"
		"disable_system_update_notification": 1,
		"disable_change_log_notification": 1,
		"disable_product_suggestion": 1,  # "Try the new Print Designer" (frappecloud.com) on every print page
		"login_with_email_link": 0,  # no outgoing Email Account: the link would never arrive
		"allow_error_traceback": 0,  # default 1 shows a full traceback to any Desk user on a 500 (design §15 item 11)
		# no telemetry or Sentry (whitelabelled; with FRAPPE_SENTRY_DSN set, Frappe's capture_exception would send the
		# request body and the X-BPT-* headers: a machine batch, the gate secrets)
		"enable_telemetry": 0,
	}
	if any(system.get(k) != v for k, v in wanted.items()):
		system.update(wanted)
		system.save(ignore_permissions=True)
	# BPT is never an OAuth provider, and Frappe ships dynamic client registration on with allow_guest endpoints: a
	# stranger could self-register an "all" scope client (bpt.replikasi.auth). Turn it off; blokir blocks the endpoints.
	oauth = frappe.get_single("OAuth Settings")
	if oauth.get("enable_dynamic_client_registration"):
		oauth.enable_dynamic_client_registration = 0
		oauth.save(ignore_permissions=True)
	# a new User form takes the "time_zone" default (frappe.sys_defaults), not System Settings: a demo account got
	# Asia/Kolkata while the site ran Asia/Jakarta, and its DO times were 1.5 h off (demo 2026-12-09). Only WIB, WITA
	# or WIT (pengguna.ZONA, Abel 2026-12-22): another System Settings zone gives WIB, System Settings itself untouched
	from bpt.pengguna import ZONA

	zona = frappe.db.get_single_value("System Settings", "time_zone")
	zona = zona if zona in ZONA else ZONA[0]
	if frappe.db.get_default("time_zone") != zona:
		frappe.db.set_default("time_zone", zona)
	# email and boot read these two as defaults, which save() only writes when the field itself changed
	for key in ("disable_standard_email_footer", "disable_change_log_notification"):
		frappe.db.set_default(key, 1)

	for account in frappe.get_all("Email Account", filters={"brand_logo": ("!=", LOGO)}, pluck="name"):
		frappe.db.set_value("Email Account", account, "brand_logo", LOGO)

	if frappe.db.exists("Desktop Icon", "Framework"):
		icon = frappe.get_doc("Desktop Icon", "Framework")
		if icon.logo_url != MARK or not icon.roles:  # operators shouldn't see Frappe's Build tile
			icon.logo_url = MARK
			if not icon.roles:
				icon.append("roles", {"role": "System Manager"})
			icon.save(ignore_permissions=True)

	for source, target in TERJEMAHAN.items():
		name = frappe.db.get_value("Translation", {"language": "id", "source_text": source})
		if not name:
			frappe.get_doc(
				{"doctype": "Translation", "language": "id", "source_text": source, "translated_text": target}
			).insert(ignore_permissions=True)
		elif frappe.db.get_value("Translation", name, "translated_text") != target:
			frappe.db.set_value("Translation", name, "translated_text", target)

	frappe.clear_cache()


def seed_demo(days: int = 7, per_day: int = 1450) -> str:
	"""Sample sites for the demo (DATA CONTOH): every site in SITUS, its company, its stations (a BPT's layout, `_tata`: the
	default 19, §7's 18 and the seal tape; PT Sumedang Indah its own 18, Jesse 2026-10-29; PT CIAYUMAJAKUNING GAS (CMG) its
	own 22, 2026-11-03), its users and `days` of retests ending today. A BPT that has stations keeps them; to move a BPT to
	another layout, wipe its stations and sample data first. An SPBE gets its company, site, stations and users only (Phase 2).

	Explicit only (never on install). Idempotent: companies, plants, stations and users are created once and records
	are only seeded for a plant that has none (their trails follow its layout); committed per site, so a failure keeps
	the sites done and a rerun continues. Bulk-inserted, so the RBS rules are
	applied here (same functions as validate). Refused on a copy: its data comes from the cloud."""
	if salinan_atau_asing():  # an unknown mode counts as a copy (seed_demo runs without migrate's mode check)
		frappe.throw("seed_demo tidak jalan di mode salinan: datanya dari cloud.", frappe.ValidationError)
	# a demo switch writing retests or visits meanwhile clashed with the bulk insert (error 1020 on the demo, 2026-12-10)
	nyala = [dt for dt in ("Retest Demo", "SPBE Demo") if frappe.db.get_single_value(dt, "aktif")]
	if nyala:
		frappe.throw(f"Matikan dulu {' dan '.join(nyala)}, lalu jalankan seed_demo lagi.", frappe.ValidationError)
	ensure_setup()
	out = []
	for s in SITUS:  # commit per site: 35 sites in one transaction pass Frappe's 200,000-writes guard (rolled back)
		out.append(_seed_situs(s, days, per_day))
		frappe.db.commit()
	_pengguna_pertamina()
	_login_demo()  # the new users' logins now, not at the next migrate (only where bpt_demo_sandi opts in)
	alokasi.sinkron()
	if mode() != "sumber":  # on the cloud the figures come from the copy (§6.6)
		out.append(alokasi.contoh())   # Pertamina's sample allocations (bpt/alokasi.py)
	alokasi.otomasi_contoh()  # random automation levels for the map's pin colours, only where unset
	frappe.db.commit()
	return "; ".join(out)


def _seed_situs(s: dict, days: int, per_day: int) -> str:
	pf = pasang_situs(s, contoh=True)
	if s["jenis"] == "SPBE":  # its fills, stock and twin come later (Phases 3-4): no records, stock, DOs or Alokasi
		# its owner and operator only on a dev site that opts in to demo logins, for the checks and Desk tests: on the
		# demo and the cloud our team makes them by hand (Abel 2026-12-09)
		if frappe.get_file_json(frappe.get_site_path("site_config.json")).get("bpt_demo_sandi"):
			_pengguna_situs(s)
		return f"{pf}: SPBE and its stations"
	if not frappe.db.exists("Retest Tabung", {"plant_floor": pf}):
		n0 = _seri_rtb()
		used = set(frappe.get_all("Tabung LPG", pluck="name"))  # another BPT's cylinders keep their codes
		tabung, retest, jejak = _buat_retest(pf, days, round(per_day * s["bagian"]), s["seed"], s["kode"], n0, used)
		_bulk("Tabung LPG", tabung)
		_bulk("Retest Tabung", retest)
		_bulk("Jejak Proses Tabung", jejak)
		_seri_rtb(n0 + len(retest))
		msg = f"{pf}: {len(retest)} retests, {len(tabung)} cylinders, {len(jejak)} trail rows"
	else:
		msg = f"{pf}: retests already seeded"
	msg += "; " + _seed_stok(pf)
	_pengguna_situs(s)
	return msg


def _seri_rtb(naik_ke: int | None = None) -> int:
	"""The RTB- naming series: read it, or raise it to `naik_ke` after a bulk insert."""
	if naik_ke is not None:
		frappe.db.sql(
			"insert into `tabSeries` (name, current) values ('RTB-', %s) on duplicate key update current = greatest(current, %s)",
			(naik_ke, naik_ke),
		)
	cur = frappe.db.sql("select current from `tabSeries` where name = 'RTB-'")
	return cur[0][0] if cur else 0


def pasang_situs(s: dict, contoh: bool = True) -> str:
	"""A site's company (no accounting; a BPT's one gudang), Plant Floor and Workstations, its layout's (`_tata_situs`: a
	BPT's by its code, 19 by default; an SPBE's 8), each with its role key `bpt_kunci`; returns the Plant Floor's name.
	Idempotent. The seed calls it with `contoh` True (DATA CONTOH); the Bengkel Baru screen builds a real bengkel with
	False (`bpt_data_contoh` 0). `s` has `_S`'s keys plus an optional `abbr` (default: `kode`); no `jenis` is a BPT (Abel
	2026-11-06). An SPBE's stock is Phase 4: its company keeps ERPNext's default warehouses for now, and its Plant Floor
	names none."""
	pf, t = s["pf"], _tata_situs(s)
	spbe = s.get("jenis") == "SPBE"
	if not frappe.db.exists("Company", s["company"]):
		frappe.local.lang = "id"  # ERPNext names the company's defaults in the site language ("Semua Gudang - X")
		frappe.get_doc(
			{
				"doctype": "Company", "company_name": s["company"], "abbr": s.get("abbr") or s["kode"], "default_currency": "IDR",
				"country": "Indonesia", "create_chart_of_accounts_based_on": "Standard Template", "chart_of_accounts": "Standard",
			}
		).insert(ignore_permissions=True)
	_tanpa_akuntansi(s["company"])
	if not spbe:
		stok.ensure_masters(s["company"])
	letak = {"bpt_lintang": s["lintang"], "bpt_bujur": s["bujur"], "bpt_mor": f"MOR {s['mor']}"}
	if not frappe.db.exists("Plant Floor", s["pf"]):
		frappe.get_doc(
			{
				"doctype": "Plant Floor",
				"floor_name": s["pf"],
				"company": s["company"],
				"warehouse": None if spbe else stok.gudang(s["company"]),
				"bpt_kode": s["kode"],
				"bpt_jenis": "SPBE" if spbe else "BPT",
				"bpt_kota": s["kota"],
				"bpt_wilayah": s["wilayah"],
				"bpt_target_harian": TARGET_SPBE if spbe else 2000,
				"bpt_operator_keliling": t["keliling"],
				"bpt_data_contoh": int(contoh),
				**letak,
			}
		).insert(ignore_permissions=True)
	elif frappe.db.get_value("Plant Floor", s["pf"], list(letak), as_dict=True) != letak:
		frappe.db.set_value("Plant Floor", s["pf"], letak)
		log.catat("Plant Floor", s["pf"])
	# only a site with no stations: an older layout would otherwise get the new one beside it (Jesse 2026-10-29)
	if not frappe.db.exists("Workstation", {"plant_floor": pf, "bpt_stasiun": (">", 0)}):
		for no, name, wtype, ops in t["stasiun"]:
			frappe.get_doc(
				{
					"doctype": "Workstation",
					"workstation_name": f"{s['kode']}-{no:02d} {name}",
					"plant_floor": pf,
					"workstation_type": wtype,
					"bpt_stasiun": no,
					"bpt_kunci": t["kunci"][no],
					"bpt_jumlah_operator": ops,
					"production_capacity": 1,
					"status": "Production",
				}
			).insert(ignore_permissions=True)
	return pf


def _pengguna(email: str, first: str, last: str, roles: list[str]):
	"""A demo user; its username and password come from _login_demo (or open BPT Live as it with tools/masuk.sh <email>)."""
	if not frappe.db.exists("User", email):
		frappe.get_doc(
			{"doctype": "User", "email": email, "first_name": first, "last_name": last, "send_welcome_email": 0,
			"roles": [{"role": r} for r in roles]}
		).insert(ignore_permissions=True)
	else:
		frappe.get_doc("User", email).add_roles(*roles)


# Demo logins on /login (Jesse 2026-10-22): a username per demo user and one shared password, set only where a user has
# none, so a changed password stays. Only on a site that opts in with its own password in site config (`bpt_demo_sandi`,
# set by the developer on a dev site): a password in the code reached every site that migrates, the internet-facing demo
# too (audit 2026-10-26), whose logins are deploy/droplet/akun_demo.py's (random, or chosen with atur-sandi.sh).
def _login_demo():
	# the site's own file: frappe.conf also merges common_site_config, where one key would opt in every site on the bench
	sandi = frappe.get_file_json(frappe.get_site_path("site_config.json")).get("bpt_demo_sandi")
	if not sandi:
		return
	nama = {PERTAMINA_USER: "pertamina", MOR_USER: "mor3"}
	for s in SITUS:
		for peran_, u in (("pemilik", s["pemilik"]), ("operator", s["operator"])):
			if u:
				nama.setdefault(u, f"{peran_}.{s['kode'].lower()}")  # an owner of two PTs keeps its first: pemilik.smd
	nama = {u: n for u, n in nama.items() if frappe.db.exists("User", u)}
	if mode() == "salinan":
		return  # a copy has no demo users at all
	if mode() == "sumber":  # Pertamina's accounts live on the copy only
		nama = {u: n for u, n in nama.items() if u not in (PERTAMINA_USER, MOR_USER)}
	if not nama:
		return
	from frappe.utils.password import update_password

	berpw = set(frappe.db.sql(
		"select name from `__Auth` where doctype='User' and fieldname='password' and name in %s", [list(nama)], pluck=True
	))
	for u, n in nama.items():
		if frappe.db.get_value("User", u, "username") != n:
			frappe.db.set_value("User", {"username": n, "name": ("!=", u)}, "username", None)  # usernames are unique
			frappe.db.set_value("User", u, "username", n)
		if u not in berpw:
			update_password(u, sandi)
	if not frappe.db.get_single_value("System Settings", "allow_login_using_user_name"):
		frappe.db.set_single_value("System Settings", "allow_login_using_user_name", 1)


# a site's owner and operator roles, by its jenis (Jesse 2026-10-30)
PERAN_SITUS = {"BPT": (peran.PEMILIK, ROLE), "SPBE": (peran.PEMILIK_SPBE, peran.OPERATOR_SPBE)}


def _pengguna_situs(s: dict):
	"""The site's owner (its company; an owner of a BPT and an SPBE holds both owner roles and reads both) and operator
	(this site), scoped by peran."""
	if not s["pemilik"]:
		return
	# named after the site, not its town: the sample SPBE's operator was "Operator Sumedang", like SMD's (review 2026-10-31)
	nama = s["pf"].removeprefix("PT ").split()[0]
	pemilik, operator = PERAN_SITUS[s["jenis"]]
	_pengguna(s["pemilik"], "Pemilik", nama, [pemilik])
	_pengguna(s["operator"], "Operator", nama, [operator])
	peran.atur(s["pemilik"], s["company"])
	peran.atur(s["operator"], s["company"], s["pf"])


def _pengguna_pertamina():
	"""Pertamina (every BPT) and a Pertamina MOR user (MOR 3), operations only (bpt/peran.py). Not on the cloud:
	Pertamina's accounts live on the copy (replikasi/akun.py)."""
	if mode() == "sumber":
		return
	_pengguna(PERTAMINA_USER, "Pengawas", "Pertamina", [peran.PERTAMINA])
	_pengguna(MOR_USER, "Pengawas", "MOR 3", [peran.PERTAMINA_MOR])
	if frappe.db.get_value("User", MOR_USER, "bpt_mor") != "MOR 3":
		frappe.db.set_value("User", MOR_USER, "bpt_mor", "MOR 3")
	peran.atur_mor(MOR_USER, 3)


def _buat_retest(
	pf: str, days: int, per_day: int, seed: int, kode: str = "SMD", n0: int = 0, used: set | None = None
) -> tuple[list, list, list]:
	"""`days` of sample retests ending today, with their cylinders and trails, as rows for bulk insert. No writes.
	The trails follow the BPT's layout (`_tata(kode)`): its numbers and names, every rule by role key. RTB names start
	after `n0`; cylinder codes avoid `used` (another BPT's)."""
	t = _tata(kode)
	no = {kunci: k for k, kunci in t["kunci"].items()}  # role key -> this layout's station number
	cat_akhir = "tebalcat" not in no  # the default's final weighing also checks the paint; SMD has its own station
	sablon = "sablon" in no  # CMG prints at its own station, so its paint booth only paints
	# R4 (repair welding and annealing) only where the layout anneals; the others' draws stay as they were
	kelas_mix = (*KELAS, ("R4", 0.03)) if "anneal" in no else KELAS
	rng, today, now = random.Random(seed), getdate(nowdate()), now_datetime()
	std = {"creation": now, "modified": now, "owner": "Administrator", "modified_by": "Administrator", "docstatus": 0}
	tabung, retest, jejak, used = [], [], [], set(used or ())
	n = 0
	for back in range(days - 1, -1, -1):
		day = today - timedelta(days=back)
		for secs in sorted(rng.uniform(7 * 3600, 16 * 3600) for _ in range(round(rng.gauss(per_day, 60)))):
			n += 1
			name, waktu = f"RTB-{n0 + n:07d}", datetime.combine(day, time()) + timedelta(seconds=int(secs))
			code = None
			while not code or code in used:
				pabrik, seri = rng.choice(PABRIKAN), str(rng.randrange(10**6, 10**7))
				code = f"{pabrik}-{seri}"
			used.add(code)
			kelas = rng.choices([k for k, _ in kelas_mix], [w for _, w in kelas_mix])[0]
			gas = gas_contoh(name)
			uji_tekan = kelas != "R2"  # R2 (repaint only) skips the functional test (§7.9)
			# every reading first; a cylinder that fails a check never reaches the stations after it, which keep none.
			# R4's leak is at a weld seam: repaired and annealed, never afkir
			bocor = rng.random() < tiruan.P_BOCOR and kelas != "R4"
			p1, p2 = (rng.randint(30, 36), rng.randint(0, 2)) if uji_tekan else (None, None)
			if uji_tekan and not bocor and rng.random() < tiruan.P_KEMBANG:
				p2 = rng.randint(4, 5)
			if bocor:  # afkir at the leak test: never reaches uji tekan, so no readings (api functional_test)
				p1 = p2 = None
			tebal = round(rng.uniform(1.80, 1.90) if rng.random() < tiruan.P_TIPIS else rng.uniform(1.95, 2.30), 3)
			# weighed at PERTA PAS in 2 g steps (0,002 kg, §5.14)
			g = 2 * round((rng.uniform(4640, 4749) if rng.random() < tiruan.P_RINGAN else rng.uniform(4760, 5040)) / 2)
			if tebal < rbs.TEBAL_MIN and rbs.jumlah_plat(g) > rbs.PLAT_MAKS:
				# never both: rbs names the thin plate (§7 order), SMD weighs first and would stop at Berat (Jesse 2026-10-29)
				g = 2 * round(rng.uniform(4760, 5040) / 2)
			# a BPT without a plate-thickness station (UJB) never measures it: no Tebal Plat afkir there. The draws above
			# stay, so every other BPT's sample is unchanged
			tebal = tebal if "ut" in no else 0
			alasan = rbs.alasan_afkir(g, p1, p2, bocor, tebal)
			last = no[rbs.LANGKAH_AFKIR[alasan]] if alasan else len(t["stasiun"])
			g = g if no["pas"] <= last else None  # afkir before PERTA PAS: never weighed
			plat = rbs.jumlah_plat(g) if g else None
			akhir = rbs.berat_akhir(g) if g else None  # after welding; an afkir's record keeps none (validate)
			lane = rbs.jalur(g, p1, p2)
			cat = rng.randint(48, 85) if kelas != "R1" and not alasan else 0  # R1 is only screen-printed
			uji_cat = bool(cat) and random.Random(name + ":tebalcat").random() < 0.05  # SMD's Tebal Cat: 1 in 20
			valve = no["vtest"] <= last and rng.random() < 0.04
			# SMD stamps before it checks the plate, so its Tebal Plat afkirs carry a stamp too
			stempel = (
				f"{add_years(day, rbs.INTERVAL_TAHUN):%m%y}-{kode}" if no.get("stamp", last + 1) <= last and kelas != "R2" else ""
			)
			retest.append(
				{
					**std, "name": name, "tabung": code, "plant_floor": pf, "waktu_baca": waktu, "tanggal": day, "retest_ke": 1,
					"kelas": kelas, "status": "Afkir" if alasan else "Lulus", "alasan_afkir": alasan or "", "jalur_pas": lane,
					"source": "Mesin", "gas_dibuang": gas,
					# numeric columns are NOT NULL DEFAULT 0 and bulk_insert skips the None -> 0 a normal insert does
					"bocor_awal": int(bocor), "valve_diganti": int(valve), "tebal_plat": tebal if no.get("ut", last + 1) <= last else 0,
					"berat_tertulis": 5.0, "berat_aktual": g / 1000 if g else 0, "jumlah_plat": plat or 0,
					"berat_akhir": akhir / 1000 if akhir and not alasan else 0, "p1": p1 or 0, "p2": p2 or 0,
					"persen_pengembangan": rbs.persen_pengembangan(p1, p2), "tebal_cat": cat,
					"torsi_valve": rbs.TORSI if not alasan else 0, "kode_stempel": stempel, "stempel_terbaca": int(bool(stempel)),
				}
			)
			tabung.append(
				{
					**std, "name": code, "tabung_code": code, "kode_pabrikan": pabrik, "no_seri": seri,
					"tahun_pembuatan": rng.randint(2008, 2021), "berat_tertulis": 5.0, "status": "Afkir" if alasan else "Siap Kirim",
					"retest_terakhir": day, "bpt_terakhir": pf, "retest_berikutnya": None if alasan else add_years(day, rbs.INTERVAL_TAHUN),
					"jumlah_retest": 1,
				}
			)
			awal = 2 * round(rng.uniform(5100, 5300) / 2)  # at Seleksi: still with its valve and some gas
			r = dict(awal=awal, kelas=kelas, g=g, plat=plat, akhir=akhir, p1=p1, p2=p2, tebal=tebal, cat=cat, valve=valve,
				stempel=stempel, gas=gas, cat_akhir=cat_akhir, sablon=sablon)
			idx = 0
			for k, nama, _, _ in t["stasiun"][:last]:
				kunci = t["kunci"][k]
				# no plates needed: no welding; SMD measures the paint on a sample; only R4 is welded and annealed
				# (§7.16 p.64-65)
				if (
					kunci in rbs.TANPA[kelas] or (kunci == "las" and not plat) or (kunci == "tebalcat" and not uji_cat)
					or (kunci == "anneal" and kelas != "R4")
				):
					continue
				idx += 1
				jam = (waktu + timedelta(minutes=t["menit"][kunci] + rng.uniform(0, 1))).time().replace(microsecond=0)
				gagal = k == last and alasan is not None
				jejak.append(
					{
						**std, "name": f"{name}-{k:02d}", "parent": name, "parenttype": "Retest Tabung", "parentfield": "jejak_proses",
						"idx": idx, "langkah": k, "stasiun": nama, "waktu": jam, "sumber": t["sumber"][kunci],
						"hasil": _hasil(kunci, r, gagal), "status": "Gagal" if gagal else "Lulus",
						"bukti": f"IMG-{kode}-{k:02d}-{jam:%H%M%S}.jpg" if kunci in ("hydro", "pas") else "",  # CAM 1, CAM 2
					}
				)
	return tabung, retest, jejak


def _check_seed():
	"""Self-check of the sample trails, generated for every BPT in SITUS on its own layout (no writes), then of the seeded
	stations and trails in the database: `bench --site bpt.localhost execute bpt.setup._check_seed`."""
	import inspect
	from collections import Counter

	from bpt import utils
	from bpt.bengkel import lipat_nama
	from bpt.replikasi.periksa import _SUDUT

	# 4 hand-written sample BPTs per MOR (Abel 2026-11-09), MOR 3 also CMG (Abel 2026-11-12) and UJB (Jesse 2026-11-17),
	# plus the SPBE; then every other registered BPT with a location (`_situs_terdaftar`, Abel 2026-12-09)
	bpt = [s for s in SITUS if s["jenis"] == "BPT"]
	tangan = [s for s in bpt if s["seed"] < 100]
	kode = [s["kode"] for s in SITUS]
	# a BPT's code is 3 characters (the map copies' rule); an SPBE's 2-5, as the Bengkel page allows (UJBS)
	assert len(set(kode)) == len(kode) and all(
		re.fullmatch(r"[A-Z0-9]{3}" if s["jenis"] == "BPT" else r"[A-Z0-9]{2,5}", s["kode"]) for s in SITUS
	), "SITUS codes: unique, 3 characters (an SPBE 2-5)"
	assert len(tangan) == 34 and sum(s["jenis"] == "SPBE" for s in SITUS) == 2, "34 hand-written BPTs, 2 SPBEs"
	assert len({lipat_nama(s["company"]) for s in SITUS}) == len(SITUS), "SITUS companies must be unique"
	assert all(sum(s["mor"] == m for s in tangan) == (6 if m == 3 else 4) for m in range(1, 9)), "4 sample BPTs per MOR, MOR 3 six"
	assert all(s["mor"] == 3 for s in bpt if s["seed"] >= 100), "the registered list is MOR 3's"
	daftar = {lipat_nama(t["nama"]) for t in alokasi.terdaftar()}
	# MOR 3's sample BPTs are all registered BPTs (PT SUMEDANG INDAH is on the list too), and every registered BPT with
	# a location is a sample BPT: no map copy is left on the map
	assert all(lipat_nama(s["terdaftar"]) in daftar for s in SITUS if s["terdaftar"]), "a site's `terdaftar` isn't on the list"
	assert all(lipat_nama(s["terdaftar"] or s["pf"]) in daftar for s in bpt if s["mor"] == 3), "MOR 3's sample BPTs come from terdaftar.json"
	assert {lipat_nama(t["nama"]) for t in alokasi.terdaftar() if t.get("lat") is not None} <= {
		lipat_nama(s["terdaftar"] or s["pf"]) for s in bpt
	}, "a registered BPT with a location is not a sample BPT"
	assert not any(c in s["pf"] + s["kota"] for s in SITUS for c in utils.NAMA_HTML), "an HTML character in a site's name"
	assert all(0.1 <= s["bagian"] <= 1 and s["pf"] == s["company"] for s in bpt)
	assert len({s["seed"] for s in bpt}) == len(bpt), "a seed per BPT, so no two show the same figures"
	# Bengkel Baru (Abel 2026-11-06): the seed builds a site through the shared pasang_situs
	assert "pasang_situs" in inspect.getsource(_seed_situs), "_seed_situs must build the BPT through pasang_situs"
	# make setup refuses a typed company code a sample BPT holds (tools/tanya.sh KODE_CONTOH); absent in an image
	tanya = Path(__file__).parents[1] / "tools" / "tanya.sh"
	if tanya.exists():
		baris = next(b for b in tanya.read_text().splitlines() if b.startswith("KODE_CONTOH="))
		assert set(baris.split('"')[1].split()) == set(kode), "tools/tanya.sh KODE_CONTOH differs from setup.SITUS's codes"

	# the layouts (Jesse 2026-10-29): numbered 1..N in line order, one role key per station, a source and a minute for
	# every key (from the weighing, rising along the line), and every key the seed and the rules name. Per layout (None:
	# the default): stations, operators (each twin's ST.ops) and roaming operators
	harap = {None: (19, 18, 0), "SMD": (18, 11, 2), "CMG": (22, 20, 0), "UJB": (14, 12, 0)}
	assert set(harap) == {None, *TATA}, "a layout in TATA with no expectation here"
	for kode, (n, ops, keliling) in harap.items():
		t = _tata(kode)
		nomor = [s[0] for s in t["stasiun"]]
		kunci = [t["kunci"][k] for k in nomor]
		assert nomor == list(range(1, n + 1)) and sorted(t["kunci"]) == nomor and len(set(kunci)) == n, t["kunci"]
		assert sum(s[3] for s in t["stasiun"]) == ops and t["keliling"] == keliling, "the twin's ST.ops and roaming operators"
		assert set(t["sumber"]) == set(t["menit"]) == set(kunci) and t["menit"]["pas"] == 0, t["menit"]
		menit = [t["menit"][k] for k in kunci]
		assert menit == sorted(menit) and len(set(menit)) == n, ("the trail's minutes run along the line", menit)
		# every key the seed, the rules and the twins' port need; the plate thickness and the seal tape may be missing
		# (UJB has neither, Jesse 2026-11-17)
		assert {"evak", "leak", "vtest", "hydro", "blast", "pas", "las"} <= set(kunci), kunci
		# §7's order (rbs.alasan_afkir) and the line's agree on the leak and uji tekan afkirs; the plate and the weight
		# come in either order (SMD weighs first), and the seed never fails both
		no = {k: i for i, k in t["kunci"].items()}
		assert no["leak"] < no["hydro"] < min(no.get("ut", no["pas"]), no["pas"]), no
	# the twins match station records by role key: the backfill reads every layout's names, each to its own key. SMD's
	# seal tape and the default's share `seal`, so a MOR 3 map copy of SMD puts SMD's seal tape record on it
	assert all(
		_kunci(f"X-{k:02d} {nama}") == t["kunci"][k] for t in (TATA_BAKU, *TATA.values()) for k, nama, _, _ in t["stasiun"]
	)
	assert [_kunci(n) for n in ("SMD-10 Seal Tape Katup", "MBD-16 Seal Tape Valve", "MBD-09 Sandblasting Tabung", "Sandblast",
		"SMD-12 Tebal Plat")] == ["seal", "seal", "blast", "blast", "ut"]
	assert KUNCI[16] == KUNCI_SMD[10] == "seal" and KUNCI[17] == KUNCI_SMD[15] == "pasang", (KUNCI, KUNCI_SMD)
	assert _kunci("MBD-09 Mesin Lain") is None and _kunci(None) is None
	# the retest core numbers a retest's steps by its BPT's layout: the longest fits, and the sample retests' default
	# layout (bpt/tiruan.py, which can't import this module) is the default here
	from bpt import retest, tiruan

	assert retest.JEJAK_MAKS == max(len(t["stasiun"]) for t in (TATA_BAKU, *TATA.values())), "retest.JEJAK_MAKS"
	assert tiruan.KUNCI == KUNCI and tiruan.MENIT == MENIT, "bpt/tiruan.py's KUNCI and MENIT must equal setup's"

	# the SPBE's stations: numbered 1..8 in line order, one role key each, SPBE Live's 15 operators (`harap`, above, keeps
	# them out of TATA, so out of the BPT names _isi_kunci reads)
	assert [x[0] for x in STATIONS_SPBE] == sorted(KUNCI_SPBE) == list(range(1, 9)) and len(set(KUNCI_SPBE.values())) == 8
	assert sum(x[3] for x in STATIONS_SPBE) == 15, "SPBE Live's ST.ops"

	semua, kelas = Counter(), Counter()
	for s in (s for s in SITUS if s["jenis"] == "BPT"):
		t, kode = _tata(s["kode"]), s["kode"]
		no = {k: i for i, k in t["kunci"].items()}
		tabung, retest, jejak = _buat_retest(s["pf"], 2, round(1450 * s["bagian"]), s["seed"], kode)
		langkah = {}
		for j in jejak:
			langkah.setdefault(j["parent"], []).append((j["langkah"], j["status"], j["hasil"], j["stasiun"]))
		cat_diuji = 0
		for r in retest:
			jalan = langkah[r["name"]]
			nomor = [k for k, *_ in jalan]
			kunci = [t["kunci"][k] for k in nomor]
			assert nomor == sorted(set(nomor)) and nomor[0] == 1 and all(h for _, _, h, _ in jalan), r["name"]
			assert all(nama == t["stasiun"][k - 1][1] for k, _, _, nama in jalan), (kode, r["name"], "a step under another name")
			assert not set(kunci) & rbs.TANPA[r["kelas"]], (r["name"], r["kelas"], kunci)
			assert ("las" in kunci) == bool(r["jumlah_plat"]) or r["status"] == "Afkir", r["name"]
			# only R4 is annealed, after stamping, so an R4 afkir never gets there (Jesse 2026-11-03)
			assert ("anneal" in kunci) == (r["kelas"] == "R4" and r["status"] == "Lulus"), (r["name"], r["kelas"], kunci)
			# the readings are exactly where the trail went: SMD weighs its Tebal Plat afkirs, never measures its Berat ones
			assert bool(r["p1"]) == ("hydro" in kunci) and bool(r["berat_aktual"]) == (no["pas"] <= nomor[-1]), r["name"]
			assert bool(r["tebal_plat"]) == (no.get("ut", nomor[-1] + 1) <= nomor[-1]), r["name"]
			# bulk-inserted, so no validate: the record must be what Retest Tabung.validate would derive
			g = round(r["berat_aktual"] * 1000) or None
			assert (rbs.alasan_afkir(g, r["p1"], r["p2"], r["bocor_awal"], r["tebal_plat"]) or "") == r["alasan_afkir"], r["name"]
			assert rbs.jalur(g, r["p1"], r["p2"]) == r["jalur_pas"] and r["status"] == ("Afkir" if r["alasan_afkir"] else "Lulus")
			if r["status"] == "Afkir":
				# cut at the reason's station in the BPT's own numbering
				assert nomor[-1] == no[rbs.LANGKAH_AFKIR[r["alasan_afkir"]]] and jalan[-1][1] == "Gagal", (r["name"], nomor)
				assert [s for _, s, _, _ in jalan].count("Gagal") == 1
			else:
				assert nomor[-1] == len(t["stasiun"]) and {s for _, s, _, _ in jalan} == {"Lulus"}, r["name"]
				# every fitted valve passes the seal tape station first, whatever the job class (Jesse 2026-10-29), where
				# the BPT has one
				assert "seal" not in no or any(
					k == "seal" and "seal tape" in h.lower() for k, (_, _, h, _) in zip(kunci, jalan)
				), (r["name"], nomor)
				assert rbs.TOL_MIN <= round(r["berat_akhir"] * 1000) <= rbs.TOL_MAX
				assert r["tebal_plat"] >= rbs.TEBAL_MIN if "ut" in no else not r["tebal_plat"], r["name"]
				assert r["kelas"] == "R1" or r["tebal_cat"] >= rbs.CAT_MIN
				assert bool(r["kode_stempel"]) == (r["kelas"] != "R2" and "stamp" in no), r["name"]
			if "tebalcat" in kunci:  # SMD's paint thickness: a sample of the painted cylinders that passed
				assert r["status"] == "Lulus" and r["tebal_cat"] >= rbs.CAT_MIN, r["name"]
				cat_diuji += 1
		assert all(r["kode_stempel"].endswith(f"-{kode}") for r in retest if r["kode_stempel"]), "stamp carries the BPT's code"
		assert all(j["bukti"].startswith(f"IMG-{kode}-") for j in jejak if j["bukti"])
		alasan = Counter(r["alasan_afkir"] for r in retest if r["alasan_afkir"])
		# every reject reason the layout has a station for shows up in a big enough sample (Abel's small BPTs, `bagian`
		# 0.20-0.30, see a Tebal Plat afkir, 0.3 %, only now and then), and no other
		bisa = {a for a, k in rbs.LANGKAH_AFKIR.items() if k in no}
		assert set(alasan) == bisa if len(retest) >= 2000 else set(alasan) <= bisa, (kode, alasan)
		assert len(tabung) == len(retest)
		assert any(r["kelas"] == "R4" for r in retest) == ("anneal" in no), (kode, "R4 only where the layout anneals")
		dicat = sum(r["status"] == "Lulus" and r["tebal_cat"] > 0 for r in retest)
		assert (0.03 < cat_diuji / dicat < 0.08) if "tebalcat" in no else not cat_diuji, (kode, cat_diuji, dicat)
		# Dasbor Proses' purging: about 10 % come in empty, the rest 0.02-0.8 kg, and the evacuation step says how much
		assert all(0 <= r["gas_dibuang"] <= 0.8 for r in retest) and 0.03 < sum(not r["gas_dibuang"] for r in retest) / len(retest) < 0.2
		assert all(("kg dibuang" in h) == bool(r["gas_dibuang"]) for r in retest for k, _, h, _ in langkah[r["name"]] if k == no["evak"])
		# every sample value must pass the copy's page check, or the on-prem puller stops (tahap Berhenti) at it
		sudut = [
			(b.get("parent") or b["name"], k)
			for b in tabung + retest + jejak
			for k, v in b.items()
			if isinstance(v, str) and _SUDUT.search(v)
		]
		assert not sudut, f"'<' or '>' in sample values, which the copy refuses: {sudut[:5]}"
		assert ("Tebal Plat" in alasan) == any(TEBAL_AFKIR in j["hasil"] for j in jejak), "the Tebal Plat afkir text"
		semua += alasan
		kelas += Counter(r["kelas"] for r in retest)

	assert set(semua) == set(rbs.LANGKAH_AFKIR), ("every reject reason in the samples", semua)

	# the database: every seeded BPT's stations are its layout, and its trails name each step by that numbering
	situs = {s["pf"]: s for s in SITUS if frappe.db.exists("Plant Floor", s["pf"])}
	assert situs, "run bpt.setup.seed_demo first"
	# only the Plant Floors of SITUS: a real bengkel (Bengkel page, `bpt_data_contoh` 0, maybe deactivated) on the same
	# site must not fail the seed's check; a seeded one is sample data and active
	pfs = frappe.get_all("Plant Floor", filters={"name": ("in", list(situs))}, fields=["name", "bpt_data_contoh", "bpt_nonaktif"])
	assert all(p.bpt_data_contoh == 1 and p.bpt_nonaktif == 0 for p in pfs), ("a seeded site is sample data and active", pfs)
	for pf, s in situs.items():
		t = _tata_situs(s)
		assert frappe.db.get_value("Plant Floor", pf, "bpt_jenis") == s["jenis"], (pf, "its jenis")
		ws = frappe.get_all("Workstation", filters={"plant_floor": pf, "bpt_stasiun": (">", 0)}, order_by="bpt_stasiun",
			fields=["bpt_stasiun", "bpt_kunci", "workstation_type", "bpt_jumlah_operator"], as_list=True)
		assert [tuple(w) for w in ws] == [(k, t["kunci"][k], ty, ops) for k, _, ty, ops in t["stasiun"]], (
			f"{pf}: its stations aren't its layout (setup._tata); it needs the reseed")
		assert frappe.db.get_value("Plant Floor", pf, "bpt_operator_keliling") == t["keliling"], (pf, "roaming operators")
	# a site registered under another name (`terdaftar`, UJB) has the registered row, linked, and no row of its own
	for s in situs.values():
		if s["terdaftar"]:
			baris = frappe.get_all(alokasi.DT, filters={"plant_floor": s["pf"]}, pluck="name")
			assert baris == [s["terdaftar"]] and not frappe.db.exists(alokasi.DT, s["pf"]), (s["pf"], "its Alokasi row", baris)
	salah = _jejak_salah(
		frappe.db.sql(
			"""select r.plant_floor, j.langkah, j.stasiun from `tabJejak Proses Tabung` j join `tabRetest Tabung` r
			on r.name = j.parent where j.parenttype = 'Retest Tabung' and r.plant_floor in %s
			group by r.plant_floor, j.langkah, j.stasiun""",
			[[pf for pf, s in situs.items() if s["jenis"] == "BPT"] or [""]],
		),
		situs,
	)
	assert not salah, f"{salah[0][0]}: its trails name step {salah[0][1]} {salah[0][2]!r}; it needs the reseed"
	# both names pass and an old layout's does not (the droplet's camera retests failed the check, 2026-11-18)
	pf, ws1 = next(
		(pf, w)
		for pf, s in situs.items()
		if s["jenis"] == "BPT" and (w := frappe.db.get_value("Workstation", {"plant_floor": pf, "bpt_stasiun": 1}))
	)
	satu = _tata(situs[pf]["kode"])["stasiun"][0][1]
	assert not _jejak_salah([(pf, 1, satu), (pf, 1, ws1)], situs), (pf, "the layout's name and the Workstation's pass")
	assert _jejak_salah([(pf, 1, "Stasiun Tata Lama")], situs), (pf, "an old layout's station name fails")
	return f"ok: {sum(s['jenis'] == 'BPT' for s in SITUS)} sites (BPTs x 2 days), afkir {dict(semua)}, kelas {dict(kelas)}; database: {len(situs)} sites on their layouts"


def _jejak_salah(baris, situs: dict) -> list[tuple]:
	"""The trail rows `(plant_floor, langkah, stasiun)` that don't name their step on the BPT's layout. Two names are
	right: the layout's own (the seed writes it) and that BPT's Workstation for the step (the retest core,
	`retest._stasiun`, used by the camera and Retest Demo, writes e.g. "BGU-01 Membongkar dan Memuat Tabung")."""
	baris = [tuple(b) for b in baris]
	ws: dict[tuple, set] = {}
	for pf, k, nama in frappe.get_all(
		"Workstation",
		filters={"plant_floor": ("in", list({b[0] for b in baris}) or [""]), "bpt_stasiun": (">", 0)},
		fields=["plant_floor", "bpt_stasiun", "name"],
		as_list=True,
	):
		ws.setdefault((pf, k), set()).add(nama)
	salah = []
	for pf, k, nama in baris:
		nama = nama_baru(nama)
		st = _tata(situs[pf]["kode"])["stasiun"]
		if not (1 <= k <= len(st) and (st[k - 1][1] == nama or nama in ws.get((pf, k), ()))):
			salah.append((pf, k, nama))
	return salah


# the Tebal Plat station's (`ut`) afkir trail text; bpt/patches/jejak_tanpa_sudut.py rewrote the old "< 1,905"
TEBAL_AFKIR = "di bawah 1,905"
PELANGGAN_LAMA = "SPPBE Contoh (DATA CONTOH)"  # the one customer every sample DO had until v0.0.78
# DATA CONTOH: the SPBEs and agents the sample DOs ship to (Abel 2026-12-09: one customer on every DO looked fake)
PELANGGAN = [
	"SPBE Cibatu Jaya (DATA CONTOH)",
	"SPBE Sumber Energi Priangan (DATA CONTOH)",
	"SPBE Karya Gas Mandiri (DATA CONTOH)",
	"SPBE Tirta Elpiji Lestari (DATA CONTOH)",
	"SPBE Bumi Sentosa Gas (DATA CONTOH)",
	"SPBE Mitra Nusa Elpiji (DATA CONTOH)",
	"Agen Gas Sejahtera Abadi (DATA CONTOH)",
	"Agen Gas Harapan Makmur (DATA CONTOH)",
]


def pelanggan_do(pf: str, day) -> str:
	"""The customer of a sample DO: fixed per BPT and day (crc32, not hash(): Python salts str hashes per process)."""
	import zlib

	return PELANGGAN[zlib.crc32(f"{pf}:{day}".encode()) % len(PELANGGAN)]


def buat_pelanggan() -> None:
	"""The sample customers, made when missing: shared by every sample BPT, read only (peran.boleh_pelanggan)."""
	for nama in PELANGGAN:
		if not frappe.db.exists("Customer", nama):
			frappe.get_doc(
				{"doctype": "Customer", "customer_name": nama, "customer_type": "Company",
				"customer_group": "Commercial", "territory": "Indonesia", "bpt_data_contoh": 1}
			).insert(ignore_permissions=True)


def _pelanggan_perusahaan() -> None:
	"""Customers made before `Customer.bpt_perusahaan` (2026-12-09): a sample one is marked DATA CONTOH, any other gets
	the company of its DOs when they are all one company's. The rest stay empty, which no scoped user reads, until our
	team sets it. Customer is not replicated. Only empty values change, so a rerun changes nothing."""
	for c in frappe.get_all("Customer", {"bpt_perusahaan": ("is", "not set"), "bpt_data_contoh": 0}, pluck="name"):
		if c in PELANGGAN or c == PELANGGAN_LAMA:
			frappe.db.set_value("Customer", c, "bpt_data_contoh", 1, update_modified=False)
			continue
		pt = frappe.get_all("Delivery Note", {"customer": c}, pluck="company", distinct=True)
		if len(pt) == 1:
			frappe.db.set_value("Customer", c, "bpt_perusahaan", pt[0], update_modified=False)

# DATA CONTOH: opening stock in the gudang -> (item, qty)
STOK_AWAL = [
	("PLAT-50G", 20000), ("CAT", 2000), ("SEAL-TAPE", 5000), ("PASIR-BLAST", 8000), ("KATUP", 500),
	("SC-NOZZLE-BLAST", 10), ("SC-SEAL-HIDRO", 20), ("SC-ELEKTRODA-LAS", 25),
]


def _seed_do(pf: str, company: str, day, kirim):
	"""One DO, the next morning, for every cylinder that passed on `day`."""
	kode = frappe.get_all("Retest Tabung", filters={"plant_floor": pf, "tanggal": day, "status": "Lulus"}, pluck="tabung")
	dn = frappe.get_doc(
		{
			"doctype": "Delivery Note", "customer": pelanggan_do(pf, kirim), "company": company, "set_posting_time": 1,
			"posting_date": kirim, "posting_time": "08:00:00",
			"items": [
				{"item_code": stok.TABUNG, "qty": len(kode), "rate": 0, "allow_zero_valuation_rate": 1,
				"warehouse": stok.gudang(company)}
			],
			"bpt_tabung": [{"tabung": k} for k in kode],
		}
	)
	dn.insert(ignore_permissions=True)
	dn.submit()


def _seed_stok(pf: str) -> str:
	"""Stock, DOs and downtime for the seeded days: every day before today is closed (stok.tutup_hari), every closed
	day but the last is shipped on one DO the next morning. Today stays open, as the daily scheduler would leave it.
	Once per plant: skipped when a closed day exists."""
	company = frappe.db.get_value("Plant Floor", pf, "company")
	stok.ensure_masters(company)
	buat_pelanggan()
	if frappe.db.exists("Stock Entry", {"company": company, "bpt_tanggal": ("is", "set")}):
		return "stock already seeded"
	today = getdate(nowdate())
	days = frappe.db.sql_list(
		"select distinct tanggal from `tabRetest Tabung` where plant_floor = %s and tanggal < %s order by tanggal", (pf, today)
	)
	if not days:
		return "no closed days to seed"
	# seeds from before the DO flow left passed cylinders Beredar
	beredar = frappe.db.sql_list(
		"select name from `tabTabung LPG` where status = 'Beredar' and do_terakhir is null and bpt_terakhir = %s", pf
	)
	for i in range(0, len(beredar), 5000):
		frappe.db.sql(
			"update `tabTabung LPG` set status = 'Siap Kirim' where name in %s", (tuple(beredar[i : i + 5000]),)
		)
	log.catat_banyak("Tabung LPG", beredar)
	# STOK_AWAL covers about 8,000 retests; scale it to the seeded days so the closing never runs out
	kali = max(1, -(-frappe.db.count("Retest Tabung", {"plant_floor": pf, "tanggal": ("<", today)}) // 8000))
	awal = [(i, q * kali) for i, q in STOK_AWAL]
	stok.entry(company, "Material Receipt", awal, tanggal=days[0] - timedelta(days=1), jam="07:00:00")
	for i, day in enumerate(days):  # in posting order, so nothing is back-dated and reposted
		if i:
			_seed_do(pf, company, days[i - 1], day)
		stok.tutup_hari(pf, day)
	# by role, not number: each layout numbers its stations its own way (Jesse 2026-10-29)
	sandblast = frappe.db.get_value("Workstation", {"plant_floor": pf, "bpt_kunci": "blast"})
	for ws, day, jam, menit, alasan in (
		(sandblast, days[-1], 10, 45, "Machine malfunction"),
		(frappe.db.get_value("Workstation", {"plant_floor": pf, "bpt_kunci": "las"}), days[0], 13, 30, "Unplanned machine maintenance"),
	):
		mulai = datetime.combine(day, time(jam))
		frappe.get_doc(
			{"doctype": "Downtime Entry", "workstation": ws, "from_time": mulai, "to_time": mulai + timedelta(minutes=menit),
			"stop_reason": alasan, "remarks": "DATA CONTOH"}
		).insert(ignore_permissions=True)
	stok.entry(
		company, "Material Issue", [("SC-NOZZLE-BLAST", 1)], tanggal=days[-1], jam="11:00:00",
		bpt_workstation=sandblast,
	)
	return f"stock: {len(days)} days closed, {len(days) - 1} DOs"


def gas_contoh(name: str) -> float:
	"""Residual LPG evacuated at the gas evacuation station (`evak`), kg (DATA CONTOH), fixed per retest: ~10 % come in empty, 70 % with
	0,02-0,25 kg, 20 % with 0,25-0,8 kg."""
	rng = random.Random(name + ":gas")
	u = rng.random()
	return 0.0 if u < 0.10 else round(rng.uniform(0.02, 0.25) if u < 0.80 else rng.uniform(0.25, 0.8), 3)


def isi_proses_contoh() -> str:
	"""Fills the process figures the sample retests seeded before 2026-10-22 lack, for Laporan's Dasbor Proses (Jesse
	2026-10-22): gas dibuang, the job class (R1 ~25 %, else R3; R2 would change uji tekan and stamping), paint thickness
	on passed cylinders (48-85 µm; R1 is only screen-printed) and leak-test afkirs (~40 % of the Pengembangan afkirs
	become Bocor: they never reach uji tekan, their trail ends at the leak test; only records with no job class, the ones seeded
	before). Idempotent and fixed per retest name; only empty values are filled. The afkir totals and the cylinders' statuses don't change.
	`bench --site bpt.localhost execute bpt.setup.isi_proses_contoh`"""
	ubah, r1, bocor = {}, [], []
	for r in frappe.db.sql(
		"select name, status, alasan_afkir, kelas, gas_dibuang, tebal_cat from `tabRetest Tabung`", as_dict=True
	):
		u = {}
		if not r.gas_dibuang and (g := gas_contoh(r.name)):
			u["gas_dibuang"] = g
		kelas = r.kelas
		if not kelas:
			kelas = u["kelas"] = "R1" if random.Random(r.name + ":kelas").random() < 0.25 else "R3"
			if kelas == "R1":
				r1.append(r.name)
		if r.status == "Lulus" and not r.tebal_cat and kelas != "R1":
			u["tebal_cat"] = random.Random(r.name + ":cat").randint(48, 85)
		if r.alasan_afkir == "Pengembangan" and not r.kelas and random.Random(r.name + ":bocor").random() < 0.4:
			u.update(alasan_afkir="Bocor", bocor_awal=1, p1=0, p2=0, persen_pengembangan=0)
			bocor.append(r.name)
		if u:
			ubah[r.name] = u
	frappe.db.bulk_update("Retest Tabung", ubah, chunk_size=1000, update_modified=False)
	J = "Jejak Proses Tabung"
	for i in range(0, len(r1), 1000):   # R1 isn't blasted (rbs.TANPA): its trail loses the sandblast step
		frappe.db.delete(J, {"parenttype": "Retest Tabung", "parent": ("in", r1[i:i + 1000]), "stasiun": ("like", "Sandblast%")})
	for name in bocor:                  # the trail stops at the (first) leak test, which failed
		baris = frappe.get_all(J, filters={"parenttype": "Retest Tabung", "parent": name}, fields=["name", "idx", "stasiun"], order_by="idx")
		uji = next((b for b in baris if b.stasiun in ("Uji Kebocoran", "Leakage Test")), None)
		if not uji:
			continue
		frappe.db.set_value(J, uji.name, {"status": "Gagal", "hasil": f"{rbs.UJI_BOCOR} kg/cm² · bocor body → afkir"}, update_modified=False)
		lewat = [b.name for b in baris if b.idx > uji.idx]
		if lewat:
			frappe.db.delete(J, {"name": ("in", lewat)})
	# bulk_update and the trail edits skip doc_events: log every retest whose figures or trail changed (mode sumber)
	log.catat_banyak("Retest Tabung", list(ubah))
	frappe.db.commit()
	return f"{len(ubah)} retests filled: {len(r1)} set R1, {len(bocor)} Pengembangan afkirs made Bocor"


def _kg(g: int) -> str:
	return f"{g / 1000:.3f}".replace(".", ",")


def _hasil(kunci: str, r: dict, gagal: bool) -> str:
	"""The trail's result text per station role, the same in every layout, with the standard's numbers (rbs.py)."""
	if kunci == "seleksi":
		return f"Kelas {r['kelas']} · seri terbaca · {_kg(r['awal'])} kg"
	if kunci == "evak":
		return "Manometer 0 · " + (f"{_kg(r['gas'] * 1000)} kg dibuang" if r.get("gas") else "kosong")
	if kunci == "leak":
		if r["kelas"] == "R4":
			return f"{rbs.UJI_BOCOR} kg/cm² · bocor sambungan las → annealing"
		return f"{rbs.UJI_BOCOR} kg/cm² · " + ("bocor body → afkir" if gagal else "tanpa bocor")
	if kunci == "vtest":
		return f"{rbs.UJI_VALVE} kg/cm² · " + ("valve afkir, diganti baru" if r["valve"] else "rapat")
	if kunci == "hydro":
		exp = f"{rbs.persen_pengembangan(r['p1'], r['p2']):.1f}".replace(".", ",")
		uji = f"{str(rbs.UJI_TEKAN).replace('.', ',')} kg/cm² · {rbs.TAHAN_DETIK} dtk · P1 {r['p1']} / P2 {r['p2']} ({exp} %)"
		return uji + (" → afkir" if gagal else "")
	if kunci == "ut":
		tebal = f"min {r['tebal']:.3f} mm".replace(".", ",")
		# words, not "<": the copy refuses "<" and ">" in every replicated value (replikasi/periksa.py), so a trail
		# text with one stopped the on-prem puller at the first afkir (Task 13's two-site run)
		return tebal + (f" {TEBAL_AFKIR} → afkir" if gagal else " (≥ 1,905)")
	if kunci == "pas":
		return f"{_kg(r['g'])} kg → " + ("afkir" if gagal else f"jalur {rbs.jalur(r['g'], r['p1'], r['p2'])}")
	if kunci == "las":
		return f"{r['plat']} plat · {_kg(r['akhir'])} kg"
	if kunci == "stamp":
		return f"Masa uji s.d. {r['stempel'][:2]}/{r['stempel'][2:4]}"
	if kunci == "cat":
		if r["sablon"]:  # the printing is its own station
			return "Tanpa cat ulang (R1)" if r["kelas"] == "R1" else f"{r['cat']} µm"
		return ("Sablon" if r["kelas"] == "R1" else f"{r['cat']} µm · sablon") + " · neck ring merah"
	if kunci == "seal":
		return "Seal tape · valve tirus · sisa 3–4 ulir"
	if kunci == "pasang":
		return f"{rbs.TORSI} Nm"
	if kunci == "leak2":
		return f"{rbs.UJI_BOCOR} kg/cm² · tanpa bocor"
	if kunci == "tebalcat":
		return f"{r['cat']} µm (≥ {rbs.CAT_MIN})"
	if kunci == "akhir":
		return f"{_kg(r['akhir'])} kg" + (f" · cat {r['cat']} µm" if r["cat"] and r["cat_akhir"] else "")
	return {"bongkar": "Diterima dari SPBE", "valve": "Valve dilepas", "press": "Sesuai standar", "blast": "Bersih",
		"dalam": "Bersih", "bersih": "Seal tape lama dibersihkan", "anneal": "Las sambungan · 640 ± 10 °C · 14 menit",
		"sablon": "Sablon · neck ring merah"}[kunci]


def _bulk(doctype: str, rows: list[dict]):
	if rows:
		fields = list(rows[0])
		frappe.db.bulk_insert(doctype, fields, [[r[f] for f in fields] for r in rows], chunk_size=5000)
		log.catat_banyak(doctype, [r["name"] for r in rows])  # bulk_insert skips doc_events; children are ignored
