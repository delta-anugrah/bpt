---
paths:
  - "bpt/bengkel.py"
  - "bpt/public/js/bengkel.bundle.js"
  - "bpt/bpt/page/bengkel/**"
---

# Bengkel Baru: our team onboards a bengkel from Desk (`bpt/bengkel.py`)

Spec `docs/superpowers/specs/2026-11-06-bengkel-baru-design.md`, plan `docs/superpowers/plans/2026-11-06-bengkel-baru.md`
(Abel 2026-11-06). Why: after deploy our team never goes into the server's terminal again; the terminal is only for
`make setup-*`. Before this a bengkel's Company, gudang, Plant Floor and 18 Workstations existed only through the
sample path of `seed_demo`, and its owner and machines through bench commands (`pasang`'s CSV, `mesin.buat_mesin`).

## Where

- Page `bengkel` (`/desk/bengkel`, roles System Manager; `bpt/bpt/page/bengkel/`), drawn by
  `public/js/bengkel.bundle.js`. It sits in the Pengguna sidebar beside the owner's `pengguna-bengkel` and opens in
  mode sumber only (`blokir.HALAMAN_MODE`; `HALAMAN_PERAN` keeps it in the boot of Administrator and of a System
  Manager by its own Has Role rows, `blokir.md`). The Pengguna desktop icon's roles include System Manager for it.
- Whitelisted: `daftar` (GET), `buat_bengkel`, `buat_pemilik`, `reset_pemilik`, `buat_mesin`, `ganti_kunci`,
  `ubah_paket`, `aktifkan` (POST). Nothing else in the module is whitelisted (`_check` asserts it).

## Rules

- **Who.** Every method starts with `_jaga(aksi)`: `replikasi.mode() == "sumber"` exactly (a typo closes it), caller
  Administrator or holding System Manager in its own Has Role rows (`akun.peran_user`, never `frappe.get_roles`).
  Refusal: `akun._tidak(aksi, target, alasan)`, one text ("Tidak diizinkan."), the reason only in
  `logs/bpt.akun.log`. On the cloud both sign in only with a verified OTP and their tokens are refused
  (`auth.saring_token`), so every call is a cookie session with an OTP behind it.
- **Validation without a dialog.** A refused input is `Salah(field, text)`; the response key `KUNCI_SALAH`
  (`bpt_salah`) names the field, and the bundle (every call `silent`) writes the text under that field, or into the
  dialog's or the screen's error line. Every check comes before the first write. Names, abbreviation and code refuse
  `` < > " ' & ` `` (`utils.NAMA_HTML`).
- **Names.** A PT on Pertamina's registered list (`alokasi.terdaftar()`) is picked from it (`dari_daftar` 1, stored
  under exactly the registered spelling). A typed name that folds (`lipat_nama`: trimmed, spaces collapsed, upper case)
  to a registered one is refused "PT ini sudah ada di daftar Pertamina, pilih dari daftar."; to an existing Company or
  Plant Floor "PT ini sudah terdaftar sebagai bengkel.". So a pick and a match land on the same Alokasi row (its link
  set by `alokasi.sinkron`, which matches with the same fold) and BPT Live shows one dot (`peta.js` `lipat`).
  Abbreviation and BPT code `^[A-Z0-9]{2,5}$`, MOR 1-8, coordinates inside Indonesia's box (`LINTANG`, `BUJUR`), package
  Pro or Max. Known gap: `lipat_nama` does not fold accents (MariaDB does): a wrong message, nothing left behind.
- **`buat_bengkel`** builds through `setup.pasang_situs(s, contoh=False)`, the seed's own code (Company with no
  accounting, one gudang, Plant Floor with `bpt_data_contoh` 0, the 18 Workstations of `setup.STATIONS`), then the
  package through the Company document (`peran.ubah`). All of it under one savepoint: any failure half way (ERPNext's
  Company insert, an abbreviation race) rolls everything back, clears ERPNext's messages and answers `GAGAL` ("Gagal
  memproses. Coba lagi.", class name to bpt.akun.log only, never `frappe.log_error`). The Plant Floor's doc_events log
  it and its Workstations for replication and give it its Alokasi row. A real bengkel has no sample retests, stock or
  DOs, and the daily stock closing skips it (`stok.bpt_tutup()`: only `bpt_data_contoh` 1; its sample consumption rates
  would fail every day on an empty gudang).
- **Owner.** `buat_pemilik(plant_floor, email, nama, pwd_sementara=None)`: one enabled owner per bengkel (refused
  "Bengkel ini sudah punya pemilik aktif. Pakai Reset OTP Pemilik."), exactly Pemilik BPT (Paket Max follows the
  package through `peran.atur`), System User, no welcome mail (its reset key would skip the OTP). The temporary
  password is random or typed (`pwd_sementara`, judged by `akun.sandi_lemah` before any write) and set by
  `akun.beri_sandi_sementara(email, pwd)`. The Company row is locked first; the owner, e-mail and deactivation checks
  after it are locking reads (MariaDB's REPEATABLE READ snapshot of a second tab would miss the first tab's commit: two
  owners or a duplicate-key `GAGAL`; `_check_paralel`). `reset_pemilik`: `akun.reset_otp` for a bengkel's owner only
  (its own Has Role rows within {Pemilik BPT, Paket Max}, one Company permission, a bengkel not deactivated);
  Administrator, System Managers, operators, machines and Pertamina accounts are the one refusal.
- **Machines.** `buat_mesin(plant_floor, nama)`: `mesin.siapkan_mesin(plant_floor, nama, rotasi=False)` (not
  whitelisted, no file, no commit; shared with the bench's `mesin.buat_mesin`). Never a rotation: a name already used at
  that BPT is refused "Nama mesin ini sudah dipakai di BPT ini. Pakai Ganti kunci." and the old key keeps working.
  `ganti_kunci(email)` rotates (target roles exactly {Mesin BPT}, its BPT a bengkel not deactivated; the old key dies).
  Both return `{email, kunci: "key:secret"}`.
- **Secrets.** A temporary password or `key:secret` is in that one response only: those methods run under
  `akun._tertutup`, typed passwords travel as `pwd_sementara`, no audit line holds one. The bundle shows each once in a
  dialog that only its own button closes (header `pasang.KOP_RAHASIA`, "SIMPAN SEKARANG, tidak ditampilkan lagi"; Salin,
  and Unduh for a machine key) and drops it on close (variable, DOM, `frappe.last_response`, `frappe.last_request`).
- **Package.** `ubah_paket(company, paket)` through the Company document, so `peran.ubah` re-scopes and gives or takes
  Paket Max.
- **Deactivate.** `aktifkan(company, aktif)` sets `Plant Floor.bpt_nonaktif` (Check, permlevel 1, read only,
  replicated; set by this method only) on each of the company's BPTs through the document (the change log records it,
  the copy shows the marker). 0: owners, operators and machines disabled (never Administrator or a System Manager) and
  their sessions ended (`akun._akhiri_sesi`, not Frappe's `clear_sessions`, which commits mid-request). 1: owners and
  machines come back, operators stay off for the owner to switch on. While deactivated: `mesin.kirim` refuses its
  machines (`mesin:nonaktif`, a still-valid key included), `akun_pemilik.simpan_user` accepts only `aktif` 0 (audit
  `nonaktif`), and every bengkel method but `aktifkan`, `ubah_paket` and `daftar` refuses it. Records, the Plant Floor
  and its Workstations stay. Marked "Nonaktif": BPT Live's pin and twin (`api.peta`'s `nonaktif`, `twin.md`), the
  Alokasi row (`Alokasi Tabung.nonaktif`, follows its Plant Floor, not replicated) and Rekap Harian's Status column.
  Known gaps: `aktifkan(1)` re-enables owners and machines disabled on purpose earlier; `ganti_kunci` re-enables an
  individually disabled machine.
- `daftar` sends each bengkel's owners, operator count and machines (last sent), the registered PTs not yet a bengkel,
  and `mesin_aktif` (whether `bpt_mesin` is 1 with its gate secret; never the values). The page warns "Endpoint mesin
  belum aktif di server ini." when it is false.

## Checks

- `bench --site bpt.localhost execute bpt.bengkel._check`: faked cloud (`konfig_uji`), rolled back, needs `seed_demo`.
  Guards per mode and caller, register (picked, typed, folded names), a half-made bengkel, wrong inputs, one owner and a
  double click, reset, machine name collision, package, the deactivated bengkel's back doors, no secret in a log.
- `bench --site bpt.localhost execute bpt.bengkel._check_paralel`: the two-tab races with a second DB connection, which
  commits throwaway users and deletes them; tunggal site with an empty Log Replikasi only.
- Also replayed elsewhere: `mesin._check_buat`/`_check_kirim` (`siapkan_mesin`, `mesin:nonaktif`),
  `akun._check` (typed temporary password), `akun_pemilik._check` (7b, nonaktif), `peran._cek_nonaktif`,
  `pengiriman._cek_tanpa_contoh`, `setup._check_seed` (`pasang_situs`), `blokir._check` (the page per mode and role),
  `petatest` (`?nyata`, `?nonaktif`).
- Two sites: `tools/e2e_salinan.sh` check 10 (`tools.md`) drives the page in Desk end to end and `crawl` walks the cloud
  as a developer.
