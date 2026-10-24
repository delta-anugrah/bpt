# BPT Hybrid P1 (sisa) + P2: Implementation Plan

> **Status: selesai (2026-10-23/24).** P1 sisa dan P2 sudah dikerjakan dan dites di branch `feat/bpt-onprem-cloud`.
> Kotak di bawah tidak dicentang ulang; baca ini sebagai rencana awal. Kalau beda dengan kode, yang berlaku kode dan
> `.claude/rules/replikasi.md`.

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Fondasi replikasi (pengalih mode, tabel izin `REPLIKA`, simpan apa adanya) plus seluruh sisi cloud (log
perubahan berurutan commit, endpoint `tarik` dengan penjaga lapis 4 dan 5, audit log). Semuanya mati selama site
config `bpt_mode` tidak diisi.

**Architecture:** Paket `bpt/replikasi/`: `__init__` (mode, konfig, audit), `skema` (`REPLIKA` dan pembaca SQL yang
dibangkitkan darinya), `simpan` (upsert tanpa controller), `log` (DocType `Log Replikasi`, pencatat lewat doc_events
`"*"`, pengurut `GET_LOCK`, isi awal, pembersihan), `sumber` (endpoint `tarik`, lapis 5, klien), `auth` (lapis 4).
Situs tanpa `bpt_mode` (dev, demo) jalan seperti sekarang. Tiap modul punya `_check()`; yang menyangkut autentikasi
diuji lewat request WSGI asli.

**Tech Stack:** Frappe `2231252`, ERPNext `83f5c03`, MariaDB 11.8.9 (bench Abel) / 12.2.2 (Jesse), Python 3.14,
mysqlclient, `cryptography` 46 (sudah ikut Frappe), werkzeug test `Client`.

**Spec:** `docs/superpowers/specs/2026-10-23-bpt-onprem-cloud-design.md` (revisi 2). P1 sisa = §12 baris P1 tanpa
§15 no. 7, 9, 10, 11, 13 (sudah, `913c049`): fondasi replikasi dan no. 12. P2 = §12 baris P2.

**Beda dari spec** (diputuskan di sini, ditulis balik ke spec di Task 13):

1. Pencatat log lewat doc_events `"*"`: `on_change`, `after_delete`, `after_rename` (spec: `after_insert`,
   `on_update`, `on_trash`, `after_rename` per DocType). Di Frappe 2231252 `on_change` jalan juga saat insert dan
   `doc.db_set`, `after_delete` tetap jalan saat `on_trash` dilewati, dan `"*"` bikin `REPLIKA` satu-satunya daftar.
2. `ringkasan` dan `daftar` (pencocokan) pindah ke rencana P3, dibangun bareng pemakainya. Bentuk partisinya
   ditentukan cara mencocokkan, dan biayanya baru diukur di P4. Di P2 `METODE` cuma `tarik`.
3. Klien didaftarkan per user di satu kunci `bpt_replikasi_klien` (sidik sertifikat + IP), bukan `bpt_replikasi_ip`
   datar, karena tiap salinan (pusat, MOR) punya IP sendiri.
4. User replikasi tanpa password sama sekali (spec: password acak tanpa disimpan). Efeknya sama, dan lapis 4
   menolak sesi cookie user itu.
5. Kursor terkonfirmasi disimpan di Redis, bukan DB: `frappe.db.set_default` mengosongkan seluruh cache situs
   (`frappe/defaults.py` `_clear_cache`), dan ini ditulis tiap menit. Kalau Redis kosong, pembersihan cuma menunda
   sampai tarikan berikutnya.
6. Tambahan: pembersihan tidak pernah menghapus baris bernomor terbaru (nomor `urutan` tidak boleh mundur), dan
   `tarik` menolak kursor yang lebih besar dari nomor terakhir sumber (tanda cloud di-restore dari backup lama).
7. Tambahan: `log.isi_awal()` mencatat semua record yang sudah ada saat cloud masuk mode sumber, jadi muat awal
   on-prem (§6.5) cukup lewat `tarik`.

## Global Constraints

- Mati secara default: tanpa `bpt_mode`, situs berperilaku persis seperti sekarang. Satu-satunya perubahan yang
  kelihatan: `_pindah` menaikkan `modified`/`modified_by` Tabung LPG (spec §15 no. 1).
- `bpt_mode` cuma `tunggal` (atau kosong), `sumber`, `salinan`. Nilai lain gagal tertutup: semua cek ditulis
  `mode() == "<nilai>"` persis, dan migrate menolak mode yang tidak dikenal.
- Allowlist: yang tidak tercantum di `REPLIKA` tidak dikirim. Kolom SQL cuma dari `REPLIKA` (di-backtick), nilai
  cuma lewat parameter `%s`, tanpa `select *`.
- Tidak pernah dikirim: `owner`, `modified_by`, `_comments`, `_assign`, `_liked_by`, `_user_tags`, `_seen`,
  `do_terakhir`, `warehouse`, biaya (`hour_rate`, `workstation_costs`), `operator`.
- Error ke klien generik: status HTTP + id request. Alasan sebenarnya cuma di log `bpt.replikasi`. Log berisi
  jumlah, nama dokumen, durasi; tidak pernah isi record, rahasia, atau PEM.
- Uji autentikasi lewat request HTTP asli (`frappe.app.application` + werkzeug `Client`), bukan memanggil hook
  langsung. Polanya `bpt/replikasi/auth.py::_check`: commit sebelum tiap request, user buangan, bersih-bersih di
  `finally`. `_check` lain di-rollback.
- `konfig_uji()` cuma dipakai di `_check`, tidak pernah di kode jalan. Bagian `_check` yang commit cuma jalan di
  situs tunggal dengan tabel `Log Replikasi` kosong, supaya tidak pernah menomori data asli.
- Nama Indonesia, komentar dan docstring Inggris, teks UI Indonesia tanpa `__()`. Python 3.14, ruff, tab, baris
  ≤ 110. Modul baru dibuka docstring yang bilang kenapa modul itu ada (`.claude/rules/code-style.md`).
- Tanpa `developer_mode`: JSON DocType ditulis tangan, `modified` dinaikkan, Select diawali opsi kosong
  (`.claude/rules/frappe-json.md`).
- Habis edit `hooks.py`: minta Abel restart `bench start` di terminalnya, lalu `bench --site bpt.localhost
  clear-cache`, baru jalankan cek. Jangan hapus fungsi yang di-hook sebelum itu.
- Jangan `bench new-site`/`drop-site`; jangan sentuh sawit (`~/Desktop/frappe-bench`, `pks.localhost`,
  `autoerp.localhost`).
- Bench mesin ini: `$BPT_BENCH` = `~/Desktop/Projects/pertamina/bpt-bench`, site `bpt.localhost`. Semua perintah
  `bench` dijalankan dari folder itu. Lint: `uvx ruff check <file yang diubah>` dan `uvx ruff format --check
  <file yang diubah>`.
- Commit Conventional Commits berbahasa Inggris, tanpa baris atribusi Claude. Tidak push.

## Review Focus

1. Pengurut menunggu atau melewatkan transaksi yang belum commit (DO besar, seed). Harusnya langsung jalan,
   menomori yang sudah commit saja, dan yang telat commit dapat nomor lebih besar. Diuji di Task 9 Step 1 (koneksi
   kedua).
2. Administrator punya semua role, termasuk `Replikasi BPT` (`frappe.get_roles("Administrator")`). Lapis 4 tidak
   boleh menganggapnya user replikasi; kalau iya, Desk Administrator mati. Diuji di Task 11 Step 1 nomor 6.
3. Ganti nama yang melewati batas halaman. Nama lama yang di halaman ini sudah tidak ada karena di-rename di halaman
   berikut tidak boleh dikirim sebagai `hapus` (on-prem bakal mengarsipkannya, lalu rename-nya gagal). Diuji di
   Task 12 Step 1.
4. GET di Frappe di-rollback di akhir request (`frappe/app.py` `sync_database`). Nomor dari pengurut harus di-commit
   eksplisit, kalau tidak hilang dan kursor on-prem melompat. Diuji di Task 12 Step 2.
5. Pembersihan log membuang baris bernomor terbesar, `max(urutan)` mundur, lalu nomor dipakai ulang di bawah kursor
   on-prem: data baru tidak pernah ditarik. Diuji di Task 10 Step 1.

---

## Fase P1 (sisa)

### Task 1: Pengalih mode; `bpt_buka_semua` cuma di mode tunggal

Spec §15 no. 12, T22.

**Files:**
- Modify: `bpt/replikasi/__init__.py` (sekarang kosong)
- Modify: `bpt/blokir.py` (`buka`, `_check`), `bpt/setup.py` (`ensure_setup`, baris pertama)
- Docs: `.claude/rules/blokir.md` (escape hatch), `.claude/skills/blokir-access/SKILL.md:62`

**Interfaces:**
- Produces:
  - `bpt.replikasi.MODE = ("tunggal", "sumber", "salinan")`
  - `konfig(kunci: str, bawaan=None)`: nilai dari `_UJI` kalau kuncinya ada di sana (`None` = dianggap tidak
    diisi), kalau tidak `frappe.conf.get(kunci, bawaan)`.
  - `mode() -> str`: `konfig("bpt_mode") or "tunggal"`; nilai tak dikenal dikembalikan apa adanya.
  - `pastikan_mode() -> None`: `frappe.throw(..., frappe.ValidationError)` kalau `mode()` bukan anggota `MODE`.
  - `konfig_uji(**nilai)`: context manager, boleh bersarang, mengembalikan `_UJI` seperti semula di `finally`.

- [ ] **Step 1: Tulis check yang gagal** di `bpt/replikasi/__init__.py`, sesudah docstring modul (kenapa: satu
  image, tiga peran, spec §4):

```python
def _check():
	"""Self-check, no writes: `bench --site bpt.localhost execute bpt.replikasi._check`."""
	from bpt import blokir

	assert mode() in MODE, f"bpt_mode {mode()!r} is not one of {MODE}: fix site_config.json"
	with konfig_uji(bpt_mode=None):
		assert mode() == "tunggal"
		with konfig_uji(bpt_mode="sumber"):
			assert mode() == "sumber"
		assert mode() == "tunggal"  # a nested value comes back
	with konfig_uji(bpt_mode="sumbr"):
		assert not blokir.buka()  # a typo fails closed
		try:
			pastikan_mode()
			raise AssertionError("an unknown bpt_mode passed pastikan_mode")
		except frappe.ValidationError:
			frappe.clear_messages()
	with konfig_uji(bpt_buka_semua=1, bpt_mode=None):
		assert blokir.buka()
		for m in ("sumber", "salinan"):
			with konfig_uji(bpt_mode=m):
				assert not blokir.buka(), f"bpt_buka_semua lifted the blocks in mode {m}"
	return "ok"
```

- [ ] **Step 2: Jalankan** `bench --site bpt.localhost execute bpt.replikasi._check`. Harus gagal (`NameError`).
- [ ] **Step 3: Implement.** `konfig`, `mode`, `pastikan_mode`, `konfig_uji`. `blokir.buka()` jadi
  `bool(konfig("bpt_buka_semua")) and mode() == "tunggal"` (komentar: di cloud atau salinan satu kunci config akan
  membuka semua blokir, §15 no. 12). `setup.ensure_setup()` memanggil `pastikan_mode()` paling awal, jadi migrate
  gagal keras sebelum menulis apa pun. `blokir._check`, sebelum `if buka()`: assert `not (konfig("bpt_buka_semua")
  and mode() != "tunggal")` dengan pesan "bpt_buka_semua has no effect in mode …: remove it from site_config.json".
- [ ] **Step 4: Jalankan** `bpt.replikasi._check` → `ok`, `bpt.blokir._check` → selesai tanpa error.
- [ ] **Step 5: Docs.** `blokir.md` dan `blokir-access/SKILL.md:62`: escape hatch cuma berlaku di mode tunggal; di
  sumber/salinan diabaikan dan `blokir._check` gagal kalau kuncinya ada.
- [ ] **Step 6: Commit**

```bash
git add bpt/replikasi/__init__.py bpt/blokir.py bpt/setup.py .claude/rules/blokir.md .claude/skills/blokir-access/SKILL.md
git commit -m "feat(replikasi): bpt_mode switch; bpt_buka_semua only on a standalone site"
```

### Task 2: Sisa cek P1 (nama lama, setelan keamanan)

T18 ("nama lama belum dipindai") dan T21 ("tidak ada `_check` yang assert").

**Files:**
- Modify: `bpt/utils.py` (fungsi baru + `_check`), `bpt/replikasi/auth.py` (`_check`)

**Interfaces:**
- Produces: `utils.nama_tidak_aman() -> list[tuple[str, str]]`: (doctype, name) Workstation, Plant Floor dan
  Workstation Type yang `name` atau field namanya (`NAMA_FIELD`) memuat karakter `NAMA_HTML`.

- [ ] **Step 1: Tulis check.** Di `utils._check`, sebelum `return`:

```python
	assert not nama_tidak_aman(), f"stored names with HTML characters: {nama_tidak_aman()[:5]}; rename them"
	# the scan bites: a name written past validate, as data stored before nama_aman would be
	wt = frappe.get_all("Workstation Type", limit=1, pluck="name")[0]
	frappe.db.sql("update `tabWorkstation Type` set workstation_type = %s where name = %s", ("A<b>", wt))
	assert ("Workstation Type", wt) in nama_tidak_aman()
	frappe.db.rollback()
```

  Di awal `replikasi.auth._check`: assert System Settings `allow_error_traceback` dan OAuth Settings
  `enable_dynamic_client_registration` bernilai 0, pesan "run migrate: setup._ensure_brand turns it off".
- [ ] **Step 2: Jalankan** `bpt.utils._check` → gagal (`NameError`). `bpt.replikasi.auth._check` → `ok` (setelannya
  memang sudah 0; ini penjaga supaya tidak kambuh).
- [ ] **Step 3: Implement** `nama_tidak_aman()`.
- [ ] **Step 4: Jalankan** keduanya → `ok`.
- [ ] **Step 5: Commit** `test(security): scan stored station/BPT names; assert tracebacks and OAuth registration stay off`

### Task 3: Tabel izin `REPLIKA` (`bpt/replikasi/skema.py`)

Spec §5.

**Files:**
- Create: `bpt/replikasi/skema.py`

**Interfaces:**
- Produces:
  - `STANDAR = ("name", "creation", "modified", "docstatus", "idx")`
  - `REPLIKA: dict[str, dict]`, urut dependensi. Per DocType: `field` (dikirim), `tidak` (sengaja tidak dikirim),
    opsional `anak` (`{fieldname: DocType anak}`).
  - `ANAK: dict[str, dict]`: DocType anak dengan `field` dan `tidak`.
  - `TERLARANG: tuple[str, ...]`: kunci yang tidak boleh muncul di mana pun.
  - `kolom(doctype: str) -> tuple[str, ...]`: `STANDAR + field` (induk atau anak).
  - `baca(doctype: str, nama: list[str]) -> list[dict]`: keadaan terkini dokumen induk, urut `name`. Anak
    bersarang di fieldname-nya, urut `idx`, kuncinya `kolom(anak)`. Nama yang tidak ada dilewati. Nilai apa adanya
    dari DB (datetime, Decimal, timedelta); serialisasi JSON urusan pemanggil. DocType di luar `REPLIKA` atau DocType
    anak → `frappe.ValidationError`.

Isi tabel, disalin persis. Workstation `description` dan `total_working_hours` tidak disebut spec, jadi masuk
`tidak` (teks bebas dan jam kerja, tidak dipakai BPT Live):

```python
REPLIKA = {
	"Workstation Type": {"field": ("workstation_type", "description"), "tidak": ("hour_rate", "workstation_costs")},
	"Plant Floor": {
		"field": ("floor_name", "company", "bpt_kode", "bpt_kota", "bpt_wilayah", "bpt_target_harian",
			"bpt_operator_keliling", "bpt_data_contoh", "bpt_lintang", "bpt_bujur", "bpt_mor"),
		"tidak": ("warehouse",),
	},
	"Workstation": {
		"field": ("workstation_name", "workstation_type", "plant_floor", "status", "production_capacity", "bpt_stasiun",
			"bpt_jumlah_operator", "bpt_mati_sejak"),
		"tidak": ("description", "hour_rate", "working_hours", "holiday_list", "on_status_image", "off_status_image",
			"warehouse", "total_working_hours", "disabled", "workstation_costs"),
	},
	"Tabung LPG": {
		"field": ("tabung_code", "kode_pabrikan", "no_seri", "tahun_pembuatan", "berat_tertulis", "status",
			"retest_terakhir", "bpt_terakhir", "retest_berikutnya", "jumlah_retest"),
		"tidak": ("do_terakhir",),
	},
	"Retest Tabung": {
		"field": ("tabung", "plant_floor", "waktu_baca", "tanggal", "retest_ke", "kelas", "status", "alasan_afkir",
			"jalur_pas", "source", "bocor_awal", "valve_diganti", "p1", "p2", "persen_pengembangan", "tebal_plat",
			"berat_tertulis", "berat_aktual", "jumlah_plat", "berat_akhir", "kode_stempel", "stempel_terbaca",
			"tebal_cat", "torsi_valve"),
		"anak": {"jejak_proses": "Jejak Proses Tabung"},
		"tidak": (),
	},
	"Downtime Entry": {
		"field": ("naming_series", "workstation", "from_time", "to_time", "downtime", "stop_reason", "remarks"),
		"tidak": ("operator",),
	},
}
ANAK = {"Jejak Proses Tabung": {"field": ("langkah", "stasiun", "waktu", "sumber", "hasil", "status", "bukti"), "tidak": ()}}
TERLARANG = ("owner", "modified_by", "_comments", "_assign", "_liked_by", "_user_tags", "_seen", "do_terakhir",
	"warehouse", "hour_rate", "workstation_costs", "operator")
```

- [ ] **Step 1: Tulis check yang gagal.** `skema._check()`, tanpa tulis:
  - per DocType di `REPLIKA` dan `ANAK`: tiap `field` ada di `frappe.get_meta(dt)`; `field` dan `tidak` tidak
    beririsan; tiap field meta yang fieldtype-nya bukan `frappe.model.display_fieldtypes` ada di `field`, `anak`
    atau `tidak` (pesan "classify <dt>.<field> in skema.REPLIKA (field or tidak)"); tiap `anak` adalah field
    `Table` dengan `options` = DocType di `ANAK`;
  - tidak ada anggota `TERLARANG` di `kolom()` mana pun;
  - `baca("Retest Tabung", [r])` (r dari seed; kalau tidak ada: "run bpt.setup.seed_demo first"): satu dict,
    kunci = `set(kolom("Retest Tabung")) | {"jejak_proses"}`, kunci tiap anak = `set(kolom("Jejak Proses Tabung"))`,
    `idx` anak naik, `tanggal` sama dengan `frappe.db.get_value`;
  - `baca("Retest Tabung", ["RTB-TIDAK-ADA"]) == []`; `baca("User", ...)` dan `baca("Jejak Proses Tabung", ...)`
    melempar `frappe.ValidationError`.
- [ ] **Step 2: Jalankan** `bench --site bpt.localhost execute bpt.replikasi.skema._check` → gagal.
- [ ] **Step 3: Implement** tabel, `kolom`, `baca`: satu SELECT per tabel, kolom dari `kolom()`, `name in %s`; anak
  `parenttype = %s and parentfield = %s and parent in %s order by parent, idx`.
- [ ] **Step 4: Jalankan** → `ok`. Kalau ada field ERPNext atau custom di situs yang belum diklasifikasi, masukkan
  ke `tidak` (aman secara bawaan) dan tulis alasannya di komentar.
- [ ] **Step 5: Commit** `feat(replikasi): REPLIKA allowlist and generated reader`

### Task 4: Simpan apa adanya (`bpt/replikasi/simpan.py`)

Spec §6.3 "Simpan apa adanya", §15 no. 4.

**Files:**
- Create: `bpt/replikasi/simpan.py`

**Interfaces:**
- Consumes: `skema.REPLIKA`, `skema.ANAK`, `skema.kolom`, `skema.baca` (Task 3).
- Produces: `simpan(doctype: str, rekaman: list[dict], oleh: str) -> list[str]`. Upsert baris induk (bentuk
  `skema.baca` sesudah lewat JSON), kembalian nama yang ditulis. Aturannya:
  - kolom cuma `kolom(doctype)` plus `owner` dan `modified_by` (keduanya = `oleh`); kunci lain di input diabaikan
    (validasi dan pencatatannya P3);
  - `creation`, `modified`, `docstatus`, `idx` dari input dipertahankan;
  - `None` di kolom bertipe `Int`, `Long Int`, `Float`, `Currency`, `Percent`, `Check` jadi `0` (kolomnya NOT NULL,
    lihat komentar di `setup._buat_retest`);
  - anak diganti utuh per induk: hapus `parent in %s` + `parenttype` + `parentfield`, lalu insert; `parent`,
    `parenttype`, `parentfield` diisi simpan, tidak dari input;
  - SQL `insert … on duplicate key update`, potongan 500 baris;
  - tidak memanggil controller, doc_events, `frappe.get_doc`, cache, atau commit;
  - DocType di luar `REPLIKA`, DocType anak, atau baris tanpa `name` → `frappe.ValidationError`.

- [ ] **Step 1: Tulis check yang gagal.** `simpan._check()`, rollback di `finally`, butuh seed:
  1. Pulang-pergi: `asli = frappe.parse_json(frappe.as_json(skema.baca("Retest Tabung", [r])))[0]`; ganti `name`
     ke `"RTB-9999990"` (assert belum ada) dan nama anak ke `f"RTB-9999990-{idx:02d}"`; `simpan(...,
     oleh="cek-simpan@contoh.invalid")`; hasil `baca` (lewat JSON yang sama) harus sama persis dengan yang dikirim;
     `owner` dan `modified_by` di tabel = `cek-simpan@contoh.invalid`.
  2. Tanpa efek samping retest: `jumlah_retest`, `status`, `modified` Tabung LPG-nya tidak berubah.
  3. Tanpa efek samping stasiun: Workstation hasil seed (Production) di-simpan dengan `status = "Problem"`,
     `bpt_mati_sejak = None`, `modified` lamanya. Jumlah Downtime Entry dan User Permission sama, `bpt_mati_sejak`
     tetap kosong, `modified` sama dengan yang dikirim.
  4. Simpan ulang RTB-9999990 dengan 2 anak → tinggal 2 baris anak.
  5. Tabung LPG dengan kunci tambahan `"do_terakhir": "DN-PALSU"` dan `"owner": "orang@luar.invalid"` →
     `do_terakhir` di tabel tidak berubah, `owner` = `oleh`.
  6. `"jumlah_plat": None` di Retest Tabung → tersimpan `0`.
  7. `simpan("User", ...)`, `simpan("Jejak Proses Tabung", ...)`, baris tanpa `name` → `frappe.ValidationError`.
- [ ] **Step 2: Jalankan** `bench --site bpt.localhost execute bpt.replikasi.simpan._check` → gagal.
- [ ] **Step 3: Implement** `simpan`. Tipe kolom dari `frappe.get_meta(doctype)`; `docstatus` dan `idx` integer.
- [ ] **Step 4: Jalankan** `simpan._check` dan `skema._check` → `ok`.
- [ ] **Step 5: Commit** `feat(replikasi): simpan, upsert as-is without controllers`

### Task 5: `_pindah` menaikkan `modified`

Spec §15 no. 1, bagian P1. Pencatatan log-nya di Task 8.

**Files:**
- Modify: `bpt/pengiriman.py` (`_pindah`, `_check`)

- [ ] **Step 1: Tulis check yang gagal.** Di `pengiriman._check`, sebelum `dn.submit()`:
  `sebelum = dict(frappe.get_all("Tabung LPG", filters={"name": ("in", siap)}, fields=["name", "modified"],
  as_list=True))`. Sesudahnya:

```python
		for name, modified, oleh in frappe.get_all("Tabung LPG", filters={"name": ("in", siap)},
				fields=["name", "modified", "modified_by"], as_list=True):
			assert modified > sebelum[name] and oleh == "Administrator", "shipping must touch modified (design §15 item 1)"
```

- [ ] **Step 2: Jalankan** `bpt.pengiriman._check` → `AssertionError: shipping must touch modified`.
- [ ] **Step 3: Implement.** UPDATE di `_pindah` juga mengisi `modified = %s, modified_by = %s` dengan
  `frappe.utils.now()` dan `frappe.session.user`. Komentar: tanpa itu, sinkron dan pencocokan tidak melihat
  pengiriman dan pembatalan DO.
- [ ] **Step 4: Jalankan** → `ok`.
- [ ] **Step 5: Commit** `fix(pengiriman): moving cylinders on a DO updates modified`

### Task 6: Tutup fase P1

**Files:**
- Create: `.claude/rules/replikasi.md` (frontmatter `paths: ["bpt/replikasi/**"]`)
- Modify: `CLAUDE.md` (Commands, App map `bpt/replikasi/`), `.claude/skills/run-checks/SKILL.md`,
  `.claude/agents/docs-sync.md` (peta: `bpt/replikasi/` → `replikasi.md`), spec (Status)

- [ ] **Step 1: Docs.** `replikasi.md`: `bpt_mode` dan gagal tertutup, `konfig_uji` cuma di `_check`, aturan
  `REPLIKA` (allowlist, klasifikasi wajib, SQL dibangkitkan, `TERLARANG`), aturan `simpan`. CLAUDE.md Commands:
  `bpt.replikasi._check`, `bpt.replikasi.skema._check`, `bpt.replikasi.simpan._check`. run-checks: `bpt/replikasi/`
  → `replikasi`, `replikasi.skema`, `replikasi.simpan`, `replikasi.auth`, `blokir`. Spec Status: P1 selesai.
- [ ] **Step 2: Agen `docs-sync`** dengan daftar file Task 1–5; perbaiki temuannya.
- [ ] **Step 3: Lint** file Python yang diubah di Task 1–5 (Global Constraints).
- [ ] **Step 4: `/run-checks changed`.** Wajib lolos: `replikasi`, `replikasi.skema`, `replikasi.simpan`,
  `replikasi.auth`, `blokir`, `peran`, `pengiriman`, `utils`, `seed`. Laporkan tabelnya.
- [ ] **Step 5: Commit** `docs: replikasi rules and P1 checks`

---

## Fase P2

### Task 7: DocType `Log Replikasi` dan pencatatnya

Spec §6.1.

**Files:**
- Create: `bpt/bpt/doctype/log_replikasi/__init__.py`, `log_replikasi.json`, `log_replikasi.py` (kelas kosong
  seperti `tabung_lpg.py`)
- Create: `bpt/replikasi/log.py`
- Modify: `bpt/hooks.py` (`doc_events`)

**Interfaces:**
- Consumes: `replikasi.mode()` (Task 1), `skema.REPLIKA` (Task 3).
- Produces:
  - DocType `Log Replikasi`: modul BPT, `autoname: "autoincrement"` (kolom `name` bigint + sequence
    `log_replikasi_id_seq`, `frappe/database/sequence.py`), `read_only: 1`, `in_create: 1`, tanpa permission
    (cuma Administrator bisa membuka), tidak ada di sidebar. Field: `ref_doctype` (Data), `nama` (Data), `jenis`
    (Select `"\nsimpan\nhapus\nganti_nama\ngabung"`), `nama_lama` (Data, `search_index`), `urutan` (Long Int,
    `search_index`). Struktur JSON contohnya `bpt/bpt/doctype/tabung_lpg/tabung_lpg.json`.
  - `log.JENIS = ("simpan", "hapus", "ganti_nama", "gabung")`; `gabung` = rename dengan merge.
  - `catat(doctype: str, nama: str, jenis: str = "simpan", nama_lama: str | None = None) -> None`: no-op kecuali
    `mode() == "sumber"` dan `doctype` ada di `REPLIKA` (bukan anak). Satu INSERT dengan
    `` nextval(`log_replikasi_id_seq`) ``, `urutan` kosong, di transaksi pemanggil.
  - `catat_banyak(doctype: str, nama: Iterable[str], jenis: str = "simpan") -> None`: sama, INSERT multi-baris per
    1.000.
  - `catat_doc(doc, method=None, *args) -> None`: handler doc_events `"*"`. `on_change` → `simpan` (dilewati kalau
    `doc.flags.in_delete`); `after_delete` → `hapus`; `after_rename` (`args` = old, new, merge) → `ganti_nama` atau
    `gabung`, `nama` = new, `nama_lama` = old. Dokumen anak dicatat sebagai `simpan` induknya.

- [ ] **Step 1: Tulis check yang gagal.** `log._check()` bagian 1 (rollback):
  - mode tunggal: simpan ulang Workstation hasil seed → `max(name)` Log Replikasi tidak berubah;
  - dalam `konfig_uji(bpt_mode="sumber")`:
    - status Workstation diubah → ada baris (`Workstation`, nama, `simpan`);
    - Retest Tabung baru (`frappe.get_doc`, nilai ukur disalin dari satu hasil seed) → baris untuk Retest Tabung itu
      dan untuk Tabung LPG-nya (`after_insert` menyimpannya);
    - Workstation Type `"Cek Log A"` dibuat, di-rename (`force=True`) ke `"Cek Log B"`, lalu dihapus → baris `simpan`
      A, `ganti_nama` (nama B, nama_lama A), `hapus` B;
    - `rt.jejak_proses[0].db_set("hasil", "x")` → baris `simpan` untuk Retest Tabung induknya;
    - ToDo baru → tidak ada baris;
    - `catat_banyak("Tabung LPG", <3 nama>)` → 3 baris; `catat_banyak("Jejak Proses Tabung", ...)` dan
      `catat_banyak("User", ...)` → 0 baris.
- [ ] **Step 2: Jalankan** `bench --site bpt.localhost execute bpt.replikasi.log._check` → gagal.
- [ ] **Step 3: Implement** DocType (JSON tangan, `creation`/`modified` waktu ditulis), `log.py` (docstring: kenapa
  log berurutan commit, §6.1), dan hooks:

```python
doc_events = {
	# the change log of the hybrid split (bpt/replikasi/log.py): REPLIKA doctypes only, mode sumber only.
	# on_change also fires on insert and doc.db_set; after_delete also when on_trash is skipped
	"*": {
		"on_change": "bpt.replikasi.log.catat_doc",
		"after_delete": "bpt.replikasi.log.catat_doc",
		"after_rename": "bpt.replikasi.log.catat_doc",
	},
	# ... the existing entries stay as they are
```

- [ ] **Step 4: Migrate dan restart.** `bench --site bpt.localhost migrate`; minta Abel restart `bench start`;
  `bench --site bpt.localhost clear-cache`.
- [ ] **Step 5: Jalankan** `log._check` → `ok`; `blokir._check` dan `peran._check` tetap lolos.
- [ ] **Step 6: Commit** `feat(replikasi): Log Replikasi and the change recorder`

### Task 8: Jalur tulis yang melewati hook

Spec §6.1 "secara eksplisit di jalur yang melewati hook", §15 no. 1.

**Files:**
- Modify: `bpt/pengiriman.py` (`_pindah`), `bpt/setup.py` (`_bulk`, `_seed_stok`, `_pastikan_situs`),
  `bpt/stok.py` (`ensure_masters`), `bpt/replikasi/simpan.py` (`simpan`), `bpt/replikasi/log.py`

**Interfaces:**
- Consumes: `log.catat`, `log.catat_banyak` (Task 7).
- Produces:
  - `log.TULIS_TERCATAT: dict[tuple[str, str], str]`: (path relatif repo, teks yang cocok) → alasan aman.
  - `log._pindai(teks: str) -> list[str]`: potongan tulis ke DocType `REPLIKA`/`ANAK` di `teks`. Pola
    (case-insensitive): SQL `update|insert into|delete from|replace into` + `` `tab<DocType>` ``;
    `frappe.db.set_value|delete|bulk_insert("<DocType>"`; `_bulk("<DocType>"`; SQL tulis ke `` `tab{ `` (nama tabel
    dinamis); `frappe.qb.update(`.
  - `log.tulis_tak_tercatat() -> list[str]`: `_pindai` atas `bpt/**/*.py` dan `deploy/**/*.py`, dikurangi
    `TULIS_TERCATAT`, dalam bentuk `"path: teks"`.

- [ ] **Step 1: Tulis check yang gagal.** Tambahan `log._check` bagian 1 (sumber lewat `konfig_uji`, rollback):
  - `pengiriman._pindah(frappe._dict(bpt_tabung=[<2 Tabung Siap Kirim>]), ("Siap Kirim", None), ("Beredar",
    "DN-CEK"))` → 2 baris Tabung LPG;
  - `setup._bulk("Workstation Type", [{"name": "Cek Bulk", "workstation_type": "Cek Bulk", "creation": now,
    "modified": now, "owner": "Administrator", "modified_by": "Administrator", "docstatus": 0}])` → 1 baris;
  - `simpan.simpan("Workstation Type", [...], "Administrator")` → 1 baris;
  - `_pindai("frappe.db.sql('update `tabRetest Tabung` set a = 1')")` → 1 potongan (pemindainya menggigit);
  - `assert not tulis_tak_tercatat()`, pesan "log it with log.catat/catat_banyak, then add it to TULIS_TERCATAT
    with the reason".
- [ ] **Step 2: Jalankan** `log._check` → gagal.
- [ ] **Step 3: Implement.**
  - `_pindah`: `log.catat_banyak("Tabung LPG", ada)` sesudah UPDATE.
  - `_bulk`: `log.catat_banyak(doctype, [r["name"] for r in rows])`. Anak diabaikan `catat_banyak`; induknya
    tercatat lewat `_bulk` induk. Ini juga menutup `deploy/droplet/seed_panjang.py` (lewat `_seed_situs`).
  - `_seed_stok`: pilih namanya dulu, UPDATE per nama, `catat_banyak`.
  - `_pastikan_situs` dan `stok.ensure_masters`: `log.catat("Plant Floor", pf)` sesudah `set_value` (`modified`-nya
    ikut berubah).
  - `simpan`: `log.catat_banyak(doctype, nama)` di akhir (no-op di salinan; di sumber, impor data lama ikut
    tercatat).
  - `TULIS_TERCATAT` berisi semua temuan pemindai beserta alasannya. Yang diharapkan: UPDATE `_pindah` (dicatat) dan
    dua `set_value` di `pengiriman._check` (rollback); tiga `_bulk`, UPDATE `_seed_stok` dan `set_value` Plant Floor
    di `setup.py` (dicatat); `set_value` Plant Floor di `stok.py` (dicatat); probe kunci 4 di `asisten.py`
    (ditolak/rollback); probe Task 2 di `utils.py` (rollback); SQL dinamis `simpan.py` (dicatat); `frappe.qb.update`
    di `blokir.py` (tabel DocType, bukan REPLIKA); probe pemindai di `log.py` sendiri (string uji). Temuan lain
    dipindah ke jalur yang tercatat, jangan ditambah ke tabel tanpa alasan.
- [ ] **Step 4: Jalankan** `log._check`, `pengiriman._check`, `setup._check_seed` → `ok`.
- [ ] **Step 5: Commit** `feat(replikasi): log the writes that skip doc_events; scan for new ones`

### Task 9: Pengurut

Spec §6.1 "Pengurut".

**Files:**
- Modify: `bpt/replikasi/log.py`

**Interfaces:**
- Produces:
  - `log.KUNCI = "bpt_replikasi_urutan"` (nama `GET_LOCK`).
  - `log.urutan_terakhir() -> int`: `coalesce(max(urutan), 0)`.
  - `log._beri_urutan(maks: int = 50_000) -> int`: di transaksi yang sedang jalan, baca (consistent read, tanpa lock)
    nama baris dengan `urutan is null` urut `name`, maksimal `maks`; beri nomor `urutan_terakhir() + 1 …` lewat
    UPDATE per primary key (potongan 1.000, `case name when … end where name in …`). **Jangan pernah** UPDATE
    dengan `where urutan is null`: range scan itu menunggu lock baris transaksi lain yang belum commit. Kembalian
    jumlah yang dinomori.
  - `log.urutkan(maks: int = 50_000) -> int`: `select get_lock(KUNCI, 0)`; kalau sibuk kembalikan 0 tanpa menunggu;
    kalau dapat: `frappe.db.commit()` (snapshot baru), `_beri_urutan`, `frappe.db.commit()`, `release_lock` di
    `finally`.

- [ ] **Step 1: Tulis check yang gagal.** `log._check` bagian 2, **commit**. Prasyarat: situs tunggal (config
  asli) dan tabel Log Replikasi kosong, pesan "Log Replikasi has rows or the site is not tunggal: look before
  running the check". `finally`: hapus semua baris log dengan `name >= awal` di kedua koneksi, commit, tutup
  koneksi kedua.
  - Rollback dulu: `catat` 3 baris (sumber lewat `konfig_uji`) → `_beri_urutan() == 3`, nomornya berurutan dari
    `urutan_terakhir() + 1` mengikuti `name`; panggilan kedua `== 0`; rollback.
  - Koneksi kedua dengan kredensial situs: `db2 = frappe.database.get_db(host=frappe.conf.db_host,
    port=frappe.conf.db_port, user=frappe.conf.db_user, password=frappe.conf.db_password,
    cur_db_name=frappe.conf.db_name)`. db2 insert satu baris log seperti `catat`, **belum commit**.
  - Koneksi utama: `catat` satu baris, commit, `set session innodb_lock_wait_timeout = 1`, lalu:

```python
		mulai = time.monotonic()
		assert urutkan() == 1, "only the committed row gets a number"
		assert time.monotonic() - mulai < 1, "the sequencer waited for an open transaction"
```

  - db2 commit → `urutkan() == 1`, dan nomor baris db2 lebih besar dari nomor baris utama.
  - db2 `select get_lock(KUNCI, 0)` → `urutkan() == 0` tanpa menunggu; db2 `release_lock`.
- [ ] **Step 2: Jalankan** `log._check` → gagal (`AttributeError: urutkan`).
- [ ] **Step 3: Implement** `urutan_terakhir`, `_beri_urutan`, `urutkan`. Komentar: kenapa PK saja, kenapa commit
  dulu, kenapa `get_lock(…, 0)`.
- [ ] **Step 4: Jalankan** `log._check` dua kali berturut-turut → `ok` keduanya (bukti bersih-bersihnya benar).
- [ ] **Step 5: Commit** `feat(replikasi): commit-order sequencer for the change log`

### Task 10: Isi awal, konfirmasi kursor, pembersihan

Spec §6.1 (dibersihkan setelah 30 hari, di bawah kursor terkonfirmasi), §6.5.

**Files:**
- Modify: `bpt/replikasi/log.py`, `bpt/hooks.py` (`scheduler_events`)

**Interfaces:**
- Consumes: `replikasi.konfig("bpt_replikasi_klien")` (dict email → isian klien; isinya dipakai Task 11).
- Produces:
  - `log.RETENSI_HARI = 30`
  - `log.isi_awal(doctype: tuple[str, ...] | None = None) -> dict[str, int]`: cuma di mode sumber (selain itu
    `frappe.throw`). Per DocType `REPLIKA` (urut tabel; `doctype` membatasi, untuk `_check`) catat `simpan` semua
    nama urut `creation`, potongan 10.000, commit per potongan. Kembalian jumlah per DocType. Dijalankan sekali
    waktu cloud masuk mode sumber.
  - `log.konfirmasi(user: str, kursor: int) -> None`: Redis `frappe.cache.set_value("bpt_replikasi_kursor:" + user,
    max(lama, kursor))`.
  - `log.bersihkan() -> int`: scheduler harian, 0 kecuali mode sumber. Batas = minimum kursor terkonfirmasi semua
    user di `bpt_replikasi_klien`; tidak ada klien atau ada klien tanpa konfirmasi → 0. Hapus baris dengan
    `urutan <= batas`, `urutan < urutan_terakhir()` (baris bernomor terbaru selalu tinggal) dan `creation` lebih tua
    dari `RETENSI_HARI` hari; potongan 10.000 + commit. Kembalian jumlah yang dihapus.

- [ ] **Step 1: Tulis check yang gagal.** Tambahan `log._check` bagian 2 (commit), dalam `konfig_uji(bpt_mode=
  "sumber", bpt_replikasi_klien={"cek-a@contoh.invalid": {}, "cek-b@contoh.invalid": {}})`; `finally` juga menghapus
  kunci Redis `bpt_replikasi_kursor:cek-*`:
  - `isi_awal(("Workstation Type", "Plant Floor"))` → jumlahnya = `frappe.db.count` masing-masing, dan semua baris
    Workstation Type punya `name` lebih kecil dari baris Plant Floor; di mode tunggal → `frappe.ValidationError`.
  - `konfirmasi(a, 5)` lalu `konfirmasi(a, 3)` → nilainya tetap 5.
  - `catat` 3 baris, `urutkan()`, mundurkan `creation` ketiganya 40 hari (UPDATE langsung ke baris uji). Konfirmasi
    `a` = nomor terbesar, `b` belum → `bersihkan() == 0`. Konfirmasi `b` juga → `bersihkan() == 2` (yang terbaru
    tinggal). `catat` satu lagi + `urutkan()` → nomornya lebih besar dari nomor terbesar sebelumnya (Review Focus 5).
  - mode tunggal → `bersihkan() == 0`.
- [ ] **Step 2: Jalankan** → gagal.
- [ ] **Step 3: Implement**, plus `scheduler_events = {"daily": ["bpt.stok.tutup_kemarin",
  "bpt.replikasi.log.bersihkan"]}`.
- [ ] **Step 4: Restart dan jalankan.** Minta Abel restart `bench start`, `clear-cache`, lalu `log._check` → `ok`.
- [ ] **Step 5: Commit** `feat(replikasi): initial log fill, confirmed cursors, log retention`

### Task 11: Siapa yang boleh memanggil (klien, lapis 4b dan 5, audit)

Spec §6.2 tabel penjaga lapis 4 dan 5, T1, T4, T9, T10, T11.

**Files:**
- Modify: `bpt/replikasi/__init__.py`, `bpt/replikasi/auth.py`
- Create: `bpt/replikasi/sumber.py`

**Interfaces:**
- Consumes: `konfig`, `mode`, `konfig_uji` (Task 1).
- Produces:
  - `replikasi.PERAN = "Replikasi BPT"`.
  - `replikasi.pengguna_replikasi(user: str) -> bool`: `False` untuk `Administrator` (dia punya semua role), selain
    itu `PERAN in frappe.get_roles(user)`.
  - `replikasi.audit(**isi) -> None`: satu baris JSON (`separators=(",", ":")`) ke `frappe.logger("bpt.replikasi")`
    level INFO, file `sites/<site>/logs/bpt.replikasi.log`.
  - `replikasi.tolak(alasan: str, **info) -> NoReturn`: `id = secrets.token_hex(8)`, `audit(hasil=f"tolak:{alasan}",
    id=id, **info)`, lalu `frappe.throw(f"Ditolak. ID {id}", frappe.PermissionError)`. Satu teks untuk semua alasan,
    dipakai lapis 4b dan 5.
  - `sumber.METODE = ("bpt.replikasi.sumber.tarik",)`, `sumber.VERSI = 1`, `sumber.BATAS_PANGGIL = 120` per 60 detik
    per sidik (config `bpt_replikasi_batas_panggil` menimpa).
  - Config situs: `bpt_replikasi_gerbang` (rahasia bersama dengan nginx, minimal 32 karakter) dan
    `bpt_replikasi_klien = {email: {"sidik": [sha256 hex], "ip": [alamat atau CIDR]}}`. Config rusak = ditolak.
  - Header yang ditimpa nginx (lapis 3, dibangun di P4): `X-BPT-Gerbang`, `X-BPT-Sertifikat`
    (`$ssl_client_escaped_cert`), `X-BPT-IP` (`$remote_addr`).
  - `sumber.sidik(pem_escaped: str | None) -> str`: `urllib.parse.unquote` → `ssl.PEM_cert_to_DER_cert` →
    `hashlib.sha256(...).hexdigest()`; input rusak → `""`.
  - `sumber._jaga() -> frappe._dict` (`user`, `sidik`, `ip`, `id`). Urutan cek: `mode() == "sumber"`; gerbang di
    config ada (≥ 32) dan cocok lewat `hmac.compare_digest`; `pengguna_replikasi(user)` dan user terdaftar di
    `bpt_replikasi_klien`; sidik header ada di daftar user itu; `X-BPT-IP` valid dan masuk salah satu jaringannya
    (`ipaddress`); lalu rate limit Redis per sidik (pola `frappe/rate_limiter.py`: `make_key`, `setex`, `incrby`) →
    `frappe.RateLimitExceededError` (429). Gagal apa pun → `tolak("<alasan>", user=…, ip=…)`; `id` sukses juga
    `secrets.token_hex(8)`.
  - `sumber.tarik(versi: int, kursor: int, batas: int = 500) -> dict`, `@frappe.whitelist(methods=["GET"])`. Di task
    ini cuma `_jaga()` lalu `{"versi": VERSI, "id": …}`; Task 12 mengisinya.
  - `sumber.buat_klien(email: str, keluar: str) -> str`: cuma di mode sumber. Buat Role `PERAN` kalau belum
    (`desk_access` 0). Buat atau perbarui User Website `email` tanpa password, tanpa welcome email, Has Role-nya cuma
    `PERAN`. API key `secrets.token_hex(16)` dan secret `secrets.token_hex(32)` baru (jalankan ulang = rotasi, key
    lama mati). Tulis `key:secret` ke `keluar` dengan mode 0600 sejak dibuat (pola `deploy/droplet/akun_demo.py`).
    Commit. Kembalian: pengingat untuk mengisi `bpt_replikasi_klien`.
  - `auth.saring_token()` lapis 4b: kalau `pengguna_replikasi(user)`, `tolak(…)` kecuali header `Authorization`
    berskema `token`, `mode() == "sumber"`, dan `blokir.panggilan()` adalah `("method", m, …)` dengan `m` di
    `sumber.METODE` (import di dalam fungsi). User lain: perilaku lama (`TOLAK`), ditambah
    `audit(hasil="tolak:token", user=…, path=…)` di tiap penolakan.

- [ ] **Step 1: Tulis check yang gagal.** `sumber._check()`, commit, WSGI seperti `auth._check`. Prasyarat sama
  dengan `log._check` bagian 2. User buangan `cek-sumber@contoh.invalid` lewat `buat_klien` ke file sementara. Dua
  sertifikat self-signed dibuat di proses dengan `cryptography` (A terdaftar, B tidak). Semua dalam
  `konfig_uji(bpt_mode="sumber", bpt_replikasi_gerbang=secrets.token_hex(32), bpt_replikasi_klien={user: {"sidik":
  [sidik(A)], "ip": ["203.0.113.0/24"]}})`. Header lengkap = token + gerbang + `quote(PEM A)` + `X-BPT-IP:
  203.0.113.7`. `finally`: hapus user, file key, kunci rate limit; commit. Assert:
  1. `sidik(quote(pem_A)) == A.fingerprint(hashes.SHA256()).hex()` (implementasi independen); `sidik("rusak") == ""`.
  2. Header lengkap → 200 dan `message.versi == 1`.
  3. 403 untuk: tanpa gerbang; gerbang salah; sertifikat B; tanpa sertifikat; `X-BPT-IP: 198.51.100.1`;
     `X-Forwarded-For: 203.0.113.9` dengan `X-BPT-IP` salah; `konfig_uji(bpt_mode=None)`. Isi respons semua kasus
     ini sama persis setelah id dibuang.
  4. Token replikasi ke `/api/method/frappe.client.get_list` (Retest Tabung) dan `/api/resource/Retest Tabung` →
     403; ke `/api/v2/method/bpt.replikasi.sumber.tarik` dengan header lengkap → 200.
  5. Sesi cookie user replikasi: beri password acak khusus di check ini, `POST /api/method/login`, lalu `GET
     /api/method/frappe.auth.get_logged_user` dengan cookie `sid`-nya (satu `Client`) → 403.
  6. `pengguna_replikasi("Administrator") is False`, dan `saring_token()` sebagai Administrator tanpa header
     (request palsu lewat `EnvironBuilder`, seperti `blokir._check`; kunci API Administrator tidak diutak-atik di
     check) tidak melempar (Review Focus 2).
  7. Rate limit: kosongkan kuncinya, `konfig_uji(bpt_replikasi_batas_panggil=6)`, 6 panggilan → 200, ke-7 → 429.
  8. `buat_klien` kedua kali → key lama ditolak (401/403), key baru 200; Has Role user = `[PERAN]`, `user_type ==
     "Website User"`; mode file key `0o600`.
  9. `sites/<site>/logs/bpt.replikasi.log` memuat id satu panggilan sukses dan satu penolakan, masing-masing dengan
     `"hasil"`, dan tidak memuat nilai gerbang maupun `BEGIN CERTIFICATE`.
- [ ] **Step 2: Jalankan** `bench --site bpt.localhost execute bpt.replikasi.sumber._check` → gagal.
- [ ] **Step 3: Implement** sesuai Interfaces. Docstring `sumber.py`: lima lapis dan alasan tiap lapis (§6.2,
  termasuk "Frappe membandingkan API secret dengan `==`").
- [ ] **Step 4: Jalankan** `sumber._check`, `replikasi.auth._check`, `peran._check`, `blokir._check` → lolos.
- [ ] **Step 5: Commit** `feat(replikasi): replication client, auth layers 4-5, audit log`

### Task 12: Isi `tarik`

Spec §6.2 `tarik`, §6.1 kursor.

**Files:**
- Modify: `bpt/replikasi/sumber.py`

**Interfaces:**
- Consumes: `log.urutkan`, `log.urutan_terakhir`, `log._beri_urutan`, `log.konfirmasi` (Task 9–10); `skema.REPLIKA`,
  `skema.baca`, `skema.kolom`, `skema.TERLARANG` (Task 3); `_jaga` (Task 11).
- Produces:
  - `sumber.BATAS_HALAMAN = 1000`
  - `sumber.halaman(kursor: int, batas: int) -> dict`: baca saja, satu snapshot, tanpa auth (dipanggil `tarik`,
    diuji langsung). Baris log `urutan > kursor` urut `urutan`, ambil `batas + 1` untuk `ada_lagi`; baris untuk
    DocType di luar `REPLIKA` dilewati (allowlist juga berlaku saat baca). Kembalian:
    - `rekaman: {doctype: [baris skema.baca]}` urut `REPLIKA` (on-prem menerapkan dengan urutan itu);
    - `hapus: [{"doctype", "nama"}]`;
    - `ganti_nama: [{"doctype", "lama", "baru", "gabung"}]` urut `urutan` (on-prem menerapkan ini duluan);
    - `urutan_terakhir`: `urutan` baris terakhir halaman, atau `kursor` kalau halaman kosong;
    - `ada_lagi: bool`.

    Nama yang disentuh = `nama` tiap baris (untuk `ganti_nama`/`gabung` itu nama baru). Kalau dokumennya ada
    sekarang → `rekaman`. Kalau tidak ada dan ada baris `ganti_nama`/`gabung` DocType yang sama dengan `nama_lama` =
    nama itu yang `urutan`-nya lebih besar dari sentuhan terakhir di halaman ini, atau masih kosong → dilewati
    (halaman yang memuat rename itu yang membawa keadaan barunya). Selain itu → `hapus`.
  - `tarik(versi, kursor, batas=500)` lengkap: `_jaga()`; parameter (`int()`; `versi == VERSI`, `kursor >= 0`,
    `1 <= batas <= BATAS_HALAMAN`) gagal → `frappe.ValidationError(f"Parameter tidak valid. ID {id}")`; `set session
    max_statement_time = 30`; `log.urutkan()` (commit sendiri: GET di-rollback Frappe di akhir request);
    `log.konfirmasi(user, kursor)`; kalau `kursor > log.urutan_terakhir()` → `audit(hasil="kursor_di_depan")` +
    `frappe.ValidationError(f"Kursor di depan sumber. ID {id}")` (cloud di-restore dari backup lama: on-prem harus
    alarm, lalu sinkron ulang penuh); lalu `halaman()`. Kembalian `{"versi", "id", "waktu_server", **halaman}`.
    `audit(hasil="ok", kursor, batas, baris, rekaman, hapus, ganti_nama, ms)`.

- [ ] **Step 1: Tulis check yang gagal (halaman, rollback).** Bagian awal `sumber._check`, sebelum bagian WSGI,
  dalam `konfig_uji(bpt_mode="sumber")`: `k0 = log.urutan_terakhir()`; Workstation Type `"Cek Halaman A"` dibuat
  lalu di-rename ke `"Cek Halaman B"`; `"Cek Halaman C"` dibuat lalu dihapus; `log.catat("Retest Tabung", r)` (r dari
  seed); `log._beri_urutan()`. Lalu:

```python
		h = halaman(k0, 1)  # only "simpan A": A is gone, renamed on a later page
		assert h["ganti_nama"] == [] and h["hapus"] == [] and h["rekaman"] == {}, h
		assert h["ada_lagi"] and h["urutan_terakhir"] == k0 + 1
		h = halaman(k0, 1000)
		assert h["ganti_nama"] == [{"doctype": "Workstation Type", "lama": "Cek Halaman A", "baru": "Cek Halaman B", "gabung": False}]
		assert [d["name"] for d in h["rekaman"]["Workstation Type"]] == ["Cek Halaman B"]
		assert h["hapus"] == [{"doctype": "Workstation Type", "nama": "Cek Halaman C"}] and not h["ada_lagi"]
```

  Plus: Retest Tabung r membawa `jejak_proses` dengan kunci anak = `set(kolom("Jejak Proses Tabung"))`; tidak ada
  kunci `TERLARANG` di mana pun (telusuri rekursif); `halaman(log.urutan_terakhir(), 10)` kosong dengan
  `urutan_terakhir` yang sama. Rollback.
- [ ] **Step 2: Tulis check yang gagal (tarik lewat WSGI, commit).** Tambahan bagian WSGI: `log.catat` dua baris
  (satu Workstation Type dan satu Plant Floor hasil seed) + commit, lalu:
  - `tarik(versi=1, kursor=k0)` → 200 dengan `rekaman` berisi keduanya; `urutan_terakhir` di respons ==
    `log.urutan_terakhir()` dibaca sesudah `frappe.db.rollback()` (nomornya ter-commit, Review Focus 4);
  - `tarik(kursor=<urutan_terakhir tadi>)` → `rekaman == {}`, `urutan_terakhir` sama;
  - `kursor = urutan_terakhir + 1000` → 417, pesan memuat "Kursor di depan sumber";
  - `versi=2`, `batas=5000`, `kursor=-1` → 417, pesan memuat "Parameter tidak valid";
  - kunci Redis `bpt_replikasi_kursor:<user>` = kursor valid terbesar yang dikirim;
  - `finally` juga menghapus baris log uji dan kunci kursor.
- [ ] **Step 3: Jalankan** `sumber._check` → gagal (`AttributeError: halaman`).
- [ ] **Step 4: Implement** `halaman` dan `tarik`.
- [ ] **Step 5: Jalankan** `sumber._check` dua kali, `log._check`, `skema._check` → lolos semua.
- [ ] **Step 6: Commit** `feat(replikasi): tarik serves the change log as pages of current records`

### Task 13: Tutup fase P2

**Files:**
- Modify: `CLAUDE.md`, `.claude/rules/replikasi.md`, `.claude/rules/peran.md`, `.claude/agents/leak-hunter.md`,
  `.claude/skills/run-checks/SKILL.md`, `docs/deploy-prep.md`, spec

- [ ] **Step 1: Docs.**
  - CLAUDE.md: Commands `bpt.replikasi.log._check` dan `bpt.replikasi.sumber._check` (keduanya commit dan
    membersihkan diri, cuma di situs tunggal); App map: modul `bpt/replikasi/`, DocType Log Replikasi, doc_events
    `"*"`, scheduler `log.bersihkan`, `auth_hooks` mengizinkan user replikasi untuk `METODE`.
  - `replikasi.md`: aturan log (tiap tulis ke DocType `REPLIKA` di luar doc_events wajib `log.catat`/`catat_banyak`
    dan masuk `TULIS_TERCATAT`); invarian pengurut (PK saja, `get_lock(…, 0)`, commit eksplisit di GET, baris
    terbaru tidak dibersihkan); rename diulang di salinan supaya Link lokal ikut berubah; lima lapis dan config-nya.
  - `peran.md`: pengecualian token untuk user replikasi.
  - `leak-hunter.md`: kelas celah baru (endpoint `tarik`, allowlist `REPLIKA`, header `X-BPT-*`, user replikasi
    lewat cookie atau metode lain).
  - run-checks: baris `log` dan `sumber`.
  - `deploy-prep.md`: kunci config (`bpt_mode`, `bpt_replikasi_gerbang`, `bpt_replikasi_klien`,
    `bpt_replikasi_batas_panggil`). Urutan menyalakan cloud: deploy → migrate → `set-config bpt_mode sumber` (+
    gerbang) → `log.isi_awal` → `sumber.buat_klien` → isi `bpt_replikasi_klien`. **Jangan nyalakan mode sumber di
    host yang menghadap internet sebelum server block nginx replikasi (P4/P5) ada**: tanpa lapis 1–3, header
    `X-BPT-*` bisa dipalsukan dan pengamannya tinggal API key + gerbang.
  - Spec: "Beda dari spec" 1–7 ke §6.1, §6.2, §6.5, §12, §14; Status: P1 dan P2 selesai.
- [ ] **Step 2: Agen `docs-sync`** dengan daftar file Task 7–12; perbaiki.
- [ ] **Step 3: Agen `leak-hunter`** atas `git diff main...HEAD` (auth hook, endpoint, DocType baru, doc_events
  `"*"`). Perbaiki temuannya dan tambahkan tiap celah ke `_check` yang relevan.
- [ ] **Step 4: Lint** file Python yang diubah di Task 7–12.
- [ ] **Step 5: `/run-checks all`.** Minta Abel restart `bench start`, `clear-cache` dulu. Wajib lolos: semua `_check`
  lama dan baru, `twintest`, `petatest`, `peta_desk`, `desk_crawl` per role (bukti mode tunggal tidak berubah).
- [ ] **Step 6: Commit** `docs: replikasi change log and source endpoint`

---

## Di luar rencana ini

- P3: pengambil data on-prem, validasi lengkap, arsip, mode salinan read-only, `ringkasan`/`daftar` + pencocokan,
  `Status Replikasi`, badge BPT Live, `peran.sinkron` + `publish` sesudah tiap halaman.
- P4: server block nginx (lapis 1–3, gzip respons), dua site lokal dengan mTLS, uji beban.
- P5–P7: 2FA, header keamanan, timpa `X-Forwarded-For` di vhost utama, cosign/SBOM/trivy, rahasia lewat file,
  runbook, alarm, format SIEM.
- T19 (netralkan `= + - @` saat ekspor CSV/Excel): butuh override endpoint ekspor Frappe, masuk P6. Hari ini cuma
  Administrator yang bisa menulis teks bebas itu.
- Escape nama di `bpt_live.bundle.js` (T18): nama sudah tidak bisa membawa HTML, jadi tidak mendesak.
