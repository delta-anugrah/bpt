---
paths:
  - "bpt/bengkel.py"
  - "bpt/public/js/bengkel.bundle.js"
  - "bpt/bpt/page/bengkel/**"
---

# Lokasi (page `bengkel`): our team onboards a BPT or an SPBE from Desk (`bpt/bengkel.py`)

Spec `docs/superpowers/specs/2026-11-06-bengkel-baru-design.md`, plan `docs/superpowers/plans/2026-11-06-bengkel-baru.md`
(Abel 2026-11-06). Why: after deploy our team never goes into the server's terminal again; the terminal is only for
`make setup-*`. Before this a bengkel's Company, gudang, Plant Floor and Workstations existed only through the
sample path of `seed_demo`, and its owner and machines through bench commands (`pasang`'s CSV, the old `mesin.buat_mesin`, removed 2026-11-17). On the
cloud the owner is now made on this page and a bengkel's PC (PC BPT: the station camera software, nexio-pro-vision, and
agen-lokasi; it reports only, BPT takes no retests from machines) is added with "Tambah PC" (below).

## Where

- Page `bengkel` (`/desk/bengkel`, roles System Manager; `bpt/bpt/page/bengkel/`), drawn by
  `public/js/bengkel.bundle.js`. Shown as "Lokasi" (title, Developer sidebar section and link; Abel 2026-12-18: "Bengkel" read as BPT only), the route stays `bengkel`. It sits in the Developer sidebar (group Lokasi & PC, since 2026-11-19;
  `blokir.DEVELOPER_MODE`: sumber only) and opens in mode sumber only (`blokir.HALAMAN_MODE`; `HALAMAN_PERAN` keeps
  it in the boot of Administrator and of a System Manager by its own Has Role rows, `blokir.md`). It no longer keeps
  the Pengguna icon (`blokir.HALAMAN_PENGGUNA`).
- Layout since 2026-12-26: the header's "PT Baru" button, two tabs, "Daftar PT" (count tiles, a filter bar: search,
  Lokasi, MOR, Paket, PC; a sortable paged table, newest PT first, `daftar.js`) and "Rilis PC SPBE" (`?tab=rilis`: the
  releases, Ambil rilis, Jeda semua, and "Ubah jendela" for the nightly update window, `rilis.setelan`), and the PT view
  (`?pt=`). The Rilis tab is missing when `rilis.daftar` refuses.
- Whitelisted: `daftar` (GET), `buat_bengkel`, `buat_spbe`, `tambah_lokasi`, `buat_pemilik`, `reset_pemilik`, `ubah_paket`,
  `aktifkan`, `daftar_spbe`, `atur_daftar_tablet` (POST).
  Nothing else in the module is whitelisted (`_check` asserts the exact set). A PC is added through
  `perangkat.tambah` and cut through `perangkat.cabut` (both whitelisted in `bpt/perangkat.py`, guarded by this
  module's `_jaga`, and `_lantai` for `tambah`).

## Rules

- **Who.** Every method starts with `_jaga(aksi)`: `replikasi.mode() == "sumber"` exactly (a typo closes it), caller
  Administrator or holding System Manager in its own Has Role rows (`akun.peran_user`, never `frappe.get_roles`).
  Refusal: `akun._tidak(aksi, target, alasan)`, one text ("Tidak diizinkan."), the reason only in
  `logs/bpt.akun.log`. On the cloud both sign in only with a verified OTP (never a Setelan Akses switch, Abel
  2026-12-20: `akun.perlu_otp`; `tolak_sesi` ends a session of theirs without the OTP mark) and their tokens are refused
  (`auth.saring_token`), so every call is a cookie session with an OTP behind it. The owners they create sign in by
  password unless Setelan Akses `otp` is on for the owner role; `_pemilik` sends `wajib_otp` per owner (not shown yet).
- **Validation without a dialog.** A refused input is `Salah(field, text)`; the response key `KUNCI_SALAH`
  (`bpt_salah`) names the field, and the bundle (every call `silent`) writes the text right under that field's box
  (above its hint, never below the control, where it read as the next field's; Abel 2026-12-14) and gives the box a red
  border until the field is edited, or into the dialog's or the screen's error line. Every check comes before the first
  write. BPT Baru and SPBE Baru also check Singkatan and Kode against `RE_KODE` in the browser before the call
  (`POLA_KODE`, same texts as the server's), and their hints state the rule up front. Names, abbreviation and code refuse
  `` < > " ' & ` `` (`utils.NAMA_HTML`).
- **Names.** A PT on Pertamina's registered list (`alokasi.terdaftar()`) is picked from it (`dari_daftar` 1, stored
  under exactly the registered spelling). A typed name that folds (`lipat_nama`: trimmed, spaces collapsed, upper case)
  to a registered one is refused "PT ini sudah ada di daftar Pertamina, pilih dari daftar."; to an existing Company or
  Plant Floor "PT ini sudah terdaftar sebagai bengkel.". So a pick and a match land on the same Alokasi row (its link
  set by `alokasi.sinkron`, which matches with the same fold) and BPT Live shows one dot (`peta.js` `lipat`).
  Abbreviation and BPT code `^[A-Z0-9]{2,5}$`, MOR 1-8, coordinates inside Indonesia's box (`LINTANG`, `BUJUR`), package
  Pro or Max. The dialog has one "Koordinat" box (Abel 2026-12-09): the "lat, lon" Google Maps copies on a right
  click, split by `uraiKoordinat` in the bundle (a swapped pair turned round: Indonesia's two boxes don't overlap),
  shown back under the box with a "cek di Google Maps" link; the server API keeps `lintang` and `bujur`, and their
  refusal is shown under Koordinat. Known gap: `lipat_nama` does not fold accents (MariaDB does): a wrong message, nothing left behind.
- **`buat_bengkel`** builds through `setup.pasang_situs(s, contoh=False)`, the seed's own code (Company with no
  accounting, one gudang, Plant Floor with `bpt_data_contoh` 0, the Workstations of its layout, `setup._tata(kode)`: the default 19 of `setup.STATIONS`, each with its role key `bpt_kunci`), then the
  package through the Company document (`peran.ubah`). All of it under one savepoint: any failure half way (ERPNext's
  Company insert, an abbreviation race, fewer Workstations than its layout after `pasang_situs`) rolls everything back, clears
  ERPNext's messages and answers `GAGAL` ("Gagal memproses. Coba lagi.", class name to bpt.akun.log only, never
  `frappe.log_error`); a deadlock that took the savepoint with it falls back to a full rollback, still `GAGAL`. A code
  with a leftover Workstation named `<kode>-…` is refused on `kode` before any write (`pasang_situs` skips a station
  that exists). The Plant Floor's doc_events log
  it and its Workstations for replication and give it its Alokasi row. A real bengkel has no sample retests, stock or
  DOs, and the daily stock closing skips it (`stok.bpt_tutup()`: only `bpt_data_contoh` 1; its sample consumption rates
  would fail every day on an empty gudang).
- **SPBE Baru** (`buat_spbe(nama_pt, singkatan, kode, mor, lintang, bujur, paket, kota="", wilayah="")`, Abel
  2026-12-07: one app for BPT and SPBE, an SPBE-only PT onboarded from Desk too). The same checks as `buat_bengkel`
  (the name is typed: Pertamina's list holds BPTs), plus `kode` free as a gate row name (`TEKS_KODE_SPBE_ADA`). `_pasang`
  is shared with `buat_bengkel`: one savepoint over `pasang_situs` with jenis SPBE (Company, no gudang, the SPBE Plant
  Floor and its 8 stations, `setup.TATA_SPBE`), the station count, the package and the gate row "SPBE" (kode = the
  site's code, `mor` its MOR, linked by `plant_floor`). Answer `{plant_floor, company, spbe}`, audit `bengkel:buat_spbe`.
  A PT that also runs a BPT adds its SPBE to that PT with `tambah_lokasi` (next bullet), not under a second Company, and
  the PT's one owner takes the SPBE role with `akun_lama` (below); two separate PTs of one person still use `akun_lama`.
- **Two sites in one PT** (Abel 2026-12-17, spec `docs/superpowers/specs/2026-12-17-pt-dua-lokasi-design.md`): one Company
  may run one BPT and one SPBE. `tambah_lokasi(company, jenis, kode, lintang=None, bujur=None, kota="", wilayah="")` (POST,
  `_jaga`) adds the other kind to an existing PT: Plant Floor `<PT> - SPBE` / `<PT> - BPT` on the existing Company, through
  `_pasang` (same savepoint, station count, gate row for an SPBE; `pasang_situs` skips only the Company insert), MOR,
  coordinates, city and region from the existing site (a typed value overrides; `lintang`/`bujur`/`kota`/`wilayah` refused
  as in `buat_bengkel`), the package never written (one per PT: `ubah_paket` changes both). The Company row is locked,
  then the PT's sites read with a locking read (`SQL_SITUS_PT`). Refused as `Salah`: `company` "Perusahaan tidak ada." or
  "Lokasi PT ini nonaktif. Aktifkan dulu." (only when the existing site the new one joins is deactivated), `jenis` "PT ini
  sudah punya BPT./SPBE.", `kode` (`RE_KODE`, taken, leftover station, a taken gate row name). Answer `{plant_floor, company,
  spbe, pemilik_ada}` (`pemilik_ada` 1: the PT's owner already holds the new kind's owner role, so the page skips the
  owner step and goes to Tambah PC), audit `bengkel:tambah_lokasi`. `saran_kode(company, jenis, abbr)` = the base (on a card the site's own `bpt_kode`, the PT abbreviation when it has none) + S/B cut to
  5; when that equals the base (a 5-letter one) or is taken (a Plant Floor's `bpt_kode` or a gate row's name) it
  suggests the first 4 letters + S/B, then the first 3 + S/B + a digit 2-9, the first free one. `daftar` cards carry
  `lokasi` (the Plant Floor name), `saudara` (`{plant_floor, jenis, kode}` of the PT's other site or None) and `saran_kode`
  (for the kind a card could add; None when `saudara` is set). A BPT named `<PT> - BPT` takes the PT's Alokasi row (the
  registered one when the PT is registered; `alokasi.sinkron`), so the map keeps one pin.
- **Owner.** One owner account per PT: `buat_pemilik` counts every owner of either kind (`_pemilik_aktif(..., semua=True)`)
  and refuses another e-mail (`TEKS_PEMILIK_PT`, "PT ini sudah punya pemilik ({email}). Pakai akun pemilik PT ini.") when
  that owner is enabled, or disabled by `aktifkan` (marked `bpt_nonaktif_bengkel`: `aktifkan(1)` brings it back, so a second
  one would make two). An owner disabled by hand (unmarked, a departed one) is no dead end (leak hunt 2026-12-17, I1 of the
  final fix wave): it blocks only `akun_lama` of a different existing account (still `TEKS_PEMILIK_PT`: no foreign PT's
  owner is attached), while a brand-new owner account (new e-mail, `akun_lama` 0) is allowed; `reset_pemilik` still works
  for it. The same account takes the other kind's role with `akun_lama` (`_pemilik_lama` judges "already owner here" by the
  site's owner role).
  `buat_pemilik(plant_floor, email, nama="", pwd_sementara=None, akun_lama=0)`: one enabled owner per site
  (refused "Bengkel ini sudah punya pemilik aktif. Pakai Reset OTP Pemilik."), exactly the site's owner role,
  Pemilik BPT for a BPT or Pemilik SPBE for an SPBE (`PEMILIK_JENIS`; Paket Max follows the package through
  `peran.atur`); an e-mail already taken is `TEKS_EMAIL_ADA_PEMILIK`. With `akun_lama` 1 an existing owner of another
  site (one person, two PTs) takes this site too (`_pemilik_lama`, under the Company lock and its User row's lock):
  only an account `_pemilik_sah` accepts (enabled, not owner-created, roles within {Pemilik BPT, Pemilik SPBE, Paket
  Max}, every company an active site), else `TEKS_BUKAN_PEMILIK`; the role is added, the company added by `peran.atur`
  (the union), password and OTP untouched, nothing returned (the dialog's "Pakai akun pemilik yang sudah ada").
  A new owner is a System User, no welcome mail (its reset key would skip the OTP). The temporary
  password is random or typed (`pwd_sementara`, judged by `akun.sandi_lemah` before any write) and set by
  `akun.beri_sandi_sementara(email, pwd)`. The Company row is locked first; the owner, e-mail and deactivation checks
  after it are locking reads (MariaDB's REPEATABLE READ snapshot of a second tab would miss the first tab's commit: two
  owners or a duplicate-key `GAGAL`; `_check_paralel`). `reset_pemilik`: `akun.reset_otp` for an owner `_pemilik_sah`
  accepts (a BPT's, an SPBE's or both: several companies, each with an active site);
  Administrator, System Managers, operators, PC accounts and Pertamina accounts are the one refusal.
- **PCs** (integrasi-lokasi Phase 2, Task 2.2c; they replaced key-only machines). "Tambah PC" in a bengkel card's footer opens
  a dialog with "Jenis PC" (BPT or SPBE; Mesin until 2026-11-17) and, for SPBE, "SPBE" (a Select fed by `daftar().spbe`, labels through
  `esc`: Frappe's Select writes them with `.html()`; Phase 4 Task 2), and "Buat kode" calls
  `bpt.perangkat.tambah(lokasi, jenis)` with `lokasi` the row's Plant Floor for BPT or the picked SPBE for SPBE (none
  picked: the server's "SPBE tidak ada." under the field). A PC SPBE belongs to its SPBE, not a bengkel: it lists on
  its SPBE's card in tab "SPBE" (`daftar().pc_spbe`, the `pc` columns plus `spbe`, newest first, same chip and
  "Cabut"; an SPBE site's card, `situs_spbe`, lists its gate row's PCs). The card's own "Tambah PC" opens the dialog with
  jenis SPBE fixed and that SPBE picked; the section's "Tambah PC SPBE" leaves the pick empty. `perangkat.tambah` refuses
  a deactivated SPBE site's gate row too (`perangkat._lokasi_nonaktif`). The call gives a
  `Perangkat Lokasi` row Menunggu aktivasi and a one-time code, which the bundle shows once as a QR above the text
  (`tampilRahasia({judul, untuk, nilai, qr})`, the QR drawn only when it is base64 characters only, no Unduh). The
  code lives 30 minutes; the PC trades it for its account and certificate (`perangkat.aktivasi`, `replikasi.md`, Site
  PCs). No rotation and no "Ganti kunci": to replace a PC, Cabut it (below) and add another. There is no key-only
  PC account any more (`mesin.buat_mesin`, `bengkel.buat_mesin` and `ganti_kunci` are gone). `perangkat.tambah` refuses a
  deactivated bengkel like every other method here. `perangkat.cabut(nama)` (the "Cabut" button beside the PC's status chip, below)
  marks the row Dicabut and kills the account's key and sessions at once (`replikasi.md`, Site PCs); it works on a
  deactivated bengkel's PC too, and a Dicabut PC is never brought back by `aktifkan(1)`. The row itself is deleted from
  the Perangkat Lokasi list (`replikasi.md`, Site PCs), a test SPBE with its data on the SPBE form or from the Gate SPBE and
  Daftar SPBE lists, the last with its stations and PT (`bpt/hapus.py`, `peran.md`). On the cloud, "Tambah SPBE"
  (Daftar SPBE) and "Tambah BPT" (Daftar BPT) open this page; in other modes they open a new Plant Floor.
- **Secrets.** A temporary password or a PC's activation code (and its QR) is in that one response only: those
  methods run under `akun._tertutup`, typed passwords travel as `pwd_sementara`, no audit line holds one. The bundle shows each once in a
  dialog that only its own button closes (header `pasang.KOP_RAHASIA`, "SIMPAN SEKARANG, tidak ditampilkan lagi"; Salin) and drops it on close (variable, DOM, `frappe.last_response`, `frappe.last_request`);
  a refused submit (a weak typed `pwd_sementara`) clears `frappe.last_request` and `last_response` too.
- **Package.** `ubah_paket(company, paket)` through the Company document, so `peran.ubah` re-scopes and gives or takes
  Paket Max.
- **Deactivate** (per site since 2026-12-17: a PT with a BPT and an SPBE deactivates each alone). `aktifkan(plant_floor, aktif)`
  sets `Plant Floor.bpt_nonaktif` (Check, permlevel 1, read only, replicated; set by this method only) on that one site,
  BPT or SPBE (a Plant Floor with a code and a company, else the one refusal), through the document (the change log records
  it, the copy shows the marker); the PT's other site is untouched (`bengkel.js` sends the card's `lokasi`). 0: the enabled
  operators scoped to that Plant Floor (the SPBE roles of `peran.TERCAKUP` too; a PT's other site's operators stay), the
  PC BPT accounts of the site (found by `User.bpt_mesin_bpt`), the PC SPBE accounts (through the gate row linked to it,
  `SQL_PC_SPBE`; a PC of a gate row with no site follows nothing, only Cabut stops it) and the owners of its company are
  disabled, except an owner that still has another active site of the kind of one of its roles (Pemilik BPT: a BPT, a blank
  kind counts as BPT; Pemilik SPBE: an SPBE; `akun.jenis_pemilik`), the PT's second one or another PT's (a coded site, not
  deactivated, other than this one; a site-less Company permission never counts: `SQL_LOKASI_HIDUP`; a Pemilik BPT only, of a
  PT whose BPT is off and SPBE runs, stops: its scope would be empty, M1 of the final fix wave) (never Administrator or
  a System Manager), marked `User.bpt_nonaktif_bengkel` (Check, permlevel 1, hidden, read only, no_copy; `setup.py`), and
  their sessions ended (`akun._akhiri_sesi`, before and after the saves), and the waiting activation codes of that site's PCs
  (its Plant Floor, or its gate row) are cleared (a code made before Nonaktifkan would else activate later: it answers the
  bad-code 403 anyway). So the owner stops with the last active site and comes back (marked ones only) with the first one
  reactivated. 1: only
  the marked owners (BPT or SPBE) and PC accounts come
  back (an owner only when a site of the kind of its roles runs, the reactivated one or another; else it stays off and keeps
  its mark); a marked operator (BPT or SPBE) or Admin SPBE stays off (the owner or our team brings it back); every mark is cleared. So an owner or PC disabled
  on purpose before (a departed owner, a leaked key, a Cabut PC: `perangkat.cabut` clears its mark) stays off (leak hunt RISK 3). Atomic (RISK 1, 2): the Company row
  is locked first (`buat_pemilik` and `akun_pemilik.simpan_user` take it too, then read the site's `bpt_nonaktif` with a locking
  read, `_status_situs`), the targets and their roles are locking reads (`SQL_AKUN_IZIN`, `SQL_PC_BPT`, `SQL_PERAN_KUNCI`; an
  account another tab committed while this one waited is outside its snapshot), the documents are loaded
  `for_update`, and the saves run with `frappe.local.login_manager` set aside (`_TanpaLogout`: Frappe's
  `User.check_enable_disable` would call `logout`, whose `delete_session` commits mid-request), so a failing save leaves
  nothing half done. While deactivated: `perangkat.jaga` refuses its PC BPTs and its SPBE's PC SPBEs on every device method (`lapor`, `perpanjang`:
  `perangkat:nonaktif`, a still-valid key and certificate included), `akun_pemilik.simpan_user` accepts only `aktif` 0 (audit `nonaktif`), and so do `akun_pemilik.sandi_sementara` and
  `reset_2fa` for the operator of a deactivated site (`_jaga_aktif`: the Company row locked, then a locking read of the mark,
  audit `nonaktif`; a reset is a way back in), `akun.cek_login` and `tolak_sesi`
  refuse its operators (the SPBE roles of `peran.TERCAKUP` included) when any Plant Floor permission of theirs is
  deactivated, and its owners once a site of theirs is deactivated and none of the kind of their roles is active (a site-less company never counts)
  (`akun.bengkel_nonaktif`, audit `tolak:akun-nonaktif`; defense in depth for an
  account that slipped through; an operator holding a Company permission and no Plant Floor permission is fail-closed too:
  `aktifkan(0)` disables it, `bengkel_nonaktif` refuses it while a company of its has a deactivated site, `SQL_OPERATOR_TANPA_LOKASI`).
  The methods that name a deactivated site refuse it (`buat_pemilik`, `perangkat.tambah`, the owner's `simpan_user`
  with `aktif` 1); `aktifkan`, `ubah_paket` and `daftar` stay open, and `tambah_lokasi` refuses only when the existing site it
  joins is deactivated. Records, the Plant Floor
  and its Workstations stay. Marked "Nonaktif": BPT Live's pin and twin (`api.peta`'s `nonaktif`, `twin.md`), SPBE Live's pin (`spbe_laporan.situs`'s `nonaktif`, `twin.md`), the
  Alokasi row (`Alokasi Tabung.nonaktif`, follows its Plant Floor, not replicated, permlevel 1 so a Pertamina user who
  edits the figures can't flip it) and Rekap Harian's Status column (a deactivated bengkel's days; its old days stay).
- `daftar` sends each bengkel's owners, operator count (`operator`) and e-mails (`operator_email`, the PT view's
  "Operator" line, Abel 2026-12-18; same `_pengguna_peran` scope) and PCs (`pc`, newest first: `nama`,
  `jenis`, `status`, `kode_berlaku_sampai`, `sertifikat_sampai`, `terakhir_lapor`, `antrian`, `karantina`,
  `versi_agen`, and the update fields `versi_app`, `versi_tujuan`, `update_otomatis`, `pembaruan_sekarang`,
  `pembaruan_hasil`, `pembaruan_waktu`, `pembaruan_pesan` (2026-12-20), read from `Perangkat Lokasi` by `PC_KOLOM`
  (`KUNCI_PC`); never `kode_hash` or `sidik`, and `_check` asserts no code
  or hash is anywhere in the answer), each with `jenis`; `situs_spbe`, one entry per SPBE site with the same keys plus
  `gerbang` (its gate row, or None) and `daftar_tablet` (0/1, its gate row's switch; 0 with no gate row); the registered PTs not yet a bengkel, the gate rows (`spbe`: `nama`, `nama_spbe`,
  `mor`, `plant_floor`), `lokasi_spbe` (SPBE sites with no gate row) and the SPBE PCs (`pc_spbe`), and `pc_aktif` (whether the device host's gate secret `bpt_perangkat_gerbang` is set and
  `perangkat.ca_siap()`, the device CA usable; never the values). The page warns
  "Aktivasi PC belum aktif di server ini." when it is false.
- **Layout** (Abel 2026-12-18, spec `docs/superpowers/specs/2026-12-18-lokasi-per-pt-design.md`: PT matters and site
  matters no longer mixed; no BPT/SPBE tabs, no "juga punya" chip; since 2026-12-26 the list has the tabs Daftar PT and Rilis PC SPBE). One page, two views, grouped by `company` in the browser
  from `daftar`'s `bengkel` and `situs_spbe` rows; live refresh (`perangkat.kabar`) redraws whichever is open.
  - **PT list** (`/desk/bengkel`): a title card "Lokasi" (2026-12-25; it holds the "Diperbarui otomatis" note and is hidden in the PT view), the count tiles (BPT aktif x/y, SPBE, PC aktif, Menunggu aktivasi, Tidak lapor:
    red above 0), a filter bar (search over PT, code, town and MOR; Lokasi, MOR, Paket and PC dropdowns, which also hide the "Gate SPBE tanpa lokasi" blocks; Hapus saringan) and a sortable, paged table (`public/js/daftar.js`, 25 rows, newest first; a PT is as new as its oldest site, `_kartu`'s `dibuat`), one row per PT: name, Kota, MOR, Paket, PC aktif, Dibuat, and its sites as chips (`BPT UJB`,
    `SPBE UJBS`; a deactivated site greyed), package, PCs active/total. One primary button "PT Baru": its dialog asks
    the first site's kind (BPT or SPBE) first, then runs the BPT Baru flow (`buat_bengkel`, Pertamina's list) or the
    SPBE Baru flow (`buat_spbe`), then the owner, then Tambah PC. The toolbar keeps "Daftar SPBE" (a gate row for an
    SPBE site that has none) and "Tambah PC SPBE"; a gate row with no site and the "Tanpa SPBE" PCs (whose SPBE was
    deleted; they can still be cut) stay reachable from the list.
  - **PT view** (`/desk/bengkel?pt=<Company>`: a refresh or a shared link reopens it; "Semua PT" goes back): a header
    with the PT name, the Paket select (`ubah_paket`) and the owner e-mail(s) with "Reset OTP" or "Tambah Pemilik";
    then one section per site, BPT first: `BPT UJB · kota · MOR n`, a gray "Nonaktif" chip when deactivated,
    "Nonaktifkan" (red-outlined) or "Aktifkan lagi", Operator: their e-mails (`operator_email`) or "Belum ada", its
    PCs and "Tambah PC" (an SPBE site with no gate row: "gate belum terdaftar" and "Daftarkan Gate").
    An SPBE section with a gate row also shows "Daftar dari tablet" (Nyala/Mati chip, a Nyalakan/Matikan button and
    the warning that, while on, what that gate's tablet makes is used by every SPBE of its MOR): `atur_daftar_tablet(spbe,
    aktif)` (2026-12-22, design `2026-12-22-daftar-tablet-design.md`) asks a confirm with the risk, refuses an unknown
    SPBE like the other methods and an `aktif` other than 0/1 or "0"/"1" ("Status tidak valid."), saves
    `SPBE.daftar_tablet` (permlevel 1, so only through this method) with `ignore_permissions`, runs
    `master_spbe.segarkan` when switched on, and writes audit `bengkel:atur_daftar_tablet` with before and after.
    `daftar`'s `situs_spbe` cards carry `daftar_tablet`. Off by default: masters come from the cloud only. Switching
    it off keeps what was shared shared (`dibagi_mor`, replikasi.md SPBE data), its later changes included; the
    Matikan confirm says so. Check
    `_cek_daftar_tablet` in `bengkel._check`.
  The owner dialog has "Pakai akun pemilik yang sudah ada" (`akun_lama`: hides name and password).
  Per PC a dot and a chip: Aktif (green; yellow before its first report, "Lapor terakhir
  belum pernah"), Tidak lapor (red: Aktif, reported once, silent `MENIT_BASI` 5 min or more), Menunggu aktivasi ("kode
  berlaku sampai HH:MM", or "Kode habis, buat PC baru"), Dicabut (greyed, no button); a grid of labelled facts (Lapor
  terakhir, Sertifikat s.d., Antrian, Karantina above 0, Agen; Abel 2026-12-21); "Cabut" (confirm "Cabut
  PC <nama>? Sertifikat dan kuncinya langsung ditolak.", then `bpt.perangkat.cabut`; a refusal goes to the screen's
  error line). Every value through `esc`. The stale or backed-up PC alarm (a Notification Log per System Manager) is
  `perangkat.alarm` (`replikasi.md`, Site PCs); the page's "Tidak lapor" is narrower: a never-reported Aktif PC
  alarms after 5 minutes but is yellow here (`daftar` sends no `modified`).
- **Two sites in one PT on the page** (2026-12-17; PT view since Abel 2026-12-18): both sites are sections of one PT
  view, so no chip links them. A PT with one site (no `saudara`) gets, while that site is active, "Tambah SPBE"
  (its site a BPT) or "Tambah BPT" (an SPBE) below its section: a dialog with Kode (`saran_kode`: the site's own code plus S or B, e.g. UJB -> UJBS, the PT abbreviation only for a site with no code;
  `POLA_KODE` checked in the browser), Koordinat, Kota and Wilayah prefilled from the site, MOR and Paket read-only,
  "Buat" calls `tambah_lokasi`, then the owner dialog opens with `akun_lama` ticked and the PT's owner e-mail (its
  first active owner; "Tambah Pemilik" offers the other site's owner the same way; skipped when the answer's
  `pemilik_ada` is 1: the owner holds this kind's role already), then Tambah PC (SPBE:
  its new gate row picked); the PT view then shows the new site's section. A failure after the dialog closed goes to the
  screen's error line. Nonaktifkan / Aktifkan lagi send the section's `lokasi` (`aktifkan(plant_floor, aktif)`) and the
  confirm names that site: a PT with one site says the owner stops too; with a second active site only that site's
  operators and PCs stop and the owner stays; with the second already off the owner stops too (Aktifkan lagi says
  "Pemilik PT ikut aktif kembali." or "Pemilik PT tetap aktif." by the sibling's state). A Paket change on a PT with
  `saudara` asks "Paket berlaku untuk BPT dan SPBE PT ini." first ("No" puts the old one back). Test
  `node tools/bengkel_dua_desk.mjs`.
- **Daftar SPBE** (rehearsal snags 14 and 6, 2026-11-23; linked to its site in Task 7, 2026-11-24): a dialog (SPBE
  (lokasi), Kode, Nama SPBE, MOR, Kota) that calls `daftar_spbe(kode, nama_spbe, mor, kota, plant_floor)` (POST,
  `_jaga`). "SPBE (lokasi)" is required, a Select of `daftar().lokasi_spbe` (SPBE Plant Floors no gate row links
  yet); picking one fills the MOR, which is a read-only field in the dialog (the bundle shows it from the picked site).
  The gate row's MOR is always its site's `bpt_mor` (leak hunt RISK 2, 2026-11-24): a MOR picked by hand would hand the gate's
  data to that MOR. A blank MOR takes the Plant Floor's on the server. The server
  refuses, as `Salah` on its field: a code not `RE_KODE_SPBE` (`^[A-Z0-9][A-Z0-9-]{1,19}$`, it ends up in the PC's
  e-mail) or taken, a name or city with HTML characters, a Plant Floor that is a BPT, unknown or already linked, a MOR
  outside 1-8 or other than the Plant Floor's; audit `bengkel:daftar_spbe`. Later the tie holds in the document too:
  `SPBE.validate` refuses a `mor` other than its Plant Floor's, a Plant Floor `bpt_mor` change carries the gate row's `mor`
  (`peran.ubah`, through the document so the change log sends it), and a gate row that already has data (any `peran.SPBE_DATA` or `SPBE_LAIN` DocType) cannot be moved to another `plant_floor` or unlinked from it, in every mode (setting it from empty stays allowed: gate rows from before Task 7 get linked once; unlinking closed the step around, clear then set another, 2026-12-01; `flags.bpt_lepas_lokasi` is the checks' rollback only). An SPBE site with a linked gate row keeps its MOR and stays an SPBE: Plant Floor `validate` → `peran.jaga_mor_spbe` ("MOR wajib diisi: …" instead of the gate row's missing-field error, "Jenis lokasi tidak bisa diubah: …"), and is never merged: `before_rename` → `peran.jaga_gabung_spbe` (a merge rewrites `SPBE.plant_floor` by SQL, past `SPBE.validate`; `log.tolak_gabung` covers modes other than tunggal). The link gives that SPBE's owner and operator its gate data
  (`peran.md`, SPBE gate data). Then it opens Tambah PC for that SPBE. A card's "Daftarkan Gate" opens it with its
  site fixed. SPBE Baru makes the gate row itself; this dialog is for SPBE sites made before. On the cloud `SPBE.validate` refuses a new gate
  row without a Plant Floor (Desk's New SPBE too).
- **Live refresh** (snag 15, 2026-11-23): `perangkat.kabar(nama)` publishes Frappe's `list_update` (`{doctype,
  name}` only) on the Perangkat Lokasi room after commit, from `tambah`, `aktivasi`, `lapor`, `perpanjang` and
  `cabut`; only its readers (System Manager) join the room. The page subscribes and refetches `daftar` at most every
  3 s while it shows, with no "Memuat…" flash. A list view calls `realtime.off("list_update")` for every handler, so
  `bengkel.js`'s `on_page_show` calls `wrapper.bengkel.tampil()` to hook it again. A one-minute timer redraws the
  relative times and stale marks without a call. Check: `perangkat._check_umur` asserts lapor's event.
- **Site PC updates** (2026-12-20, `bpt/rilis.py`, `replikasi.md` Site PC updates): `muat` also calls
  `bpt.rilis.daftar`; a refusal there only hides the update parts. The tab "Rilis PC SPBE" (`?tab=rilis`) holds the releases
  (Ubah jendela, the nightly window; Ambil rilis, a dropdown of the signed GitHub releases from `bpt.rilis.daftar_tag` that `tarik` still has work for:
  newer than every stored one, or stored without its bundle; typed by hand when that list fails or nothing is left;
  Jeda semua / Lanjutkan, per release Jadikan Siap, Jadikan bawaan, Terapkan ke semua, Tarik). With 40+ releases
  (Abel 2026-12-23) it shows the newest `RILIS_BARU` (5), the default ("bawaan" chip) and every version a PC runs
  ("terpasang di N PC", their names in the tooltip); the rest sits behind "Tampilkan versi lama (N)". Above 5 releases a
  status filter (Semua / Uji / Siap / Ditarik) and a version search (it shows every match) appear, all in the browser;
  that row is never redrawn, so a minute's tick or a PC's report keeps what is typed. Test `node tools/rilis_desk.mjs`.
  Each PC SPBE that is not Dicabut or Menunggu aktivasi adds Versi (a "terbaru" chip when it is the newest Siap release), Tujuan ("(bawaan)" when it follows the
  default), Update otomatis and Hasil update (the step only when it differs from the result; while `berjalan`
  "memeriksa gate" in the 180 s post-update check, else "memasang (<langkah>)"; a "menunggu update" chip before the PC
  picks it up) to that grid, and Atur and Update sekarang as buttons (Update sekarang only for an Aktif PC with no pending order whose version is below its target: `rilis.atur` never downgrades). The Ambil rilis field is labelled "Versi"
  (Frappe translated "Tag" to "Menandai"); Atur offers no version below the PC's installed one, except its stored target. Those buttons call `bpt.rilis.*`
  (guarded by this page's own `_jaga`), never a method here; a PC BPT gets no update facts or buttons.

## Checks

- `bench --site bpt.localhost execute bpt.bengkel._check`: faked cloud (`konfig_uji`), rolled back, needs `seed_demo`.
  Guards per mode and caller, register (picked, typed, folded names), a half-made bengkel (also a leftover station,
  fewer stations than its layout, a lost savepoint), wrong inputs, one owner and a double click, reset, the exact whitelist,
  SPBE Baru (`_cek_spbe_baru`: site, 8 stations, linked gate row, `situs_spbe`, a Pemilik SPBE, `akun_lama` and its
  refusals, an SPBE's Nonaktif stopping its PC SPBE but not an owner of two PTs, its package),
  `_cek_dua_lokasi` (`tambah_lokasi` both ways: names, inherited MOR and place, the package untouched, stations 8 / 19,
  gudang only on the BPT, gate row, refusals; one owner per PT and the owner taking the second role; the cards' `saudara`;
  a registered PT's BPT on its registered Alokasi row, one map pin; `_cek_nonaktif_lokasi`: `aktifkan` on one site of a
  PT stops that site's operator, PC and waiting code only, the owner stops with the last active site and comes back with
  the first reactivated, `akun.bengkel_nonaktif` follows; a Pemilik BPT only stops with its BPT though the SPBE runs and
  stays off while only the SPBE is back; a departed owner disabled by hand lets a new account in, a marked one does not;
  `saran_kode`'s free alternatives; `tambah_lokasi`'s `pemilik_ada`),
  `daftar`'s row keys and `pc` (a `tambah` row is Menunggu aktivasi, newest first, no code or hash in the answer),
  package, the deactivated bengkel's back doors (PCs activated in process with a throwaway device CA and gate secret
  (`_pc_aktif`: `perangkat.tambah` then `aktivasi` as a Guest); a login-manager stub whose logout commits and a failing
  second save: nothing half done; a hand-disabled owner and PC stay off through 0 and 1; `perangkat.tambah` refuses the
  deactivated bengkel; `cek_login`/`tolak_sesi` refuse an owner enabled again by SQL), no secret in `bpt.akun.log`, `bpt.perangkat.log` (the `tambah` and `ok` lines must be there; no code, `key:secret`, api_secret or password in it) or an Error Log row (`_cek_rahasia`, `_baca_sejak`).
- `bench --site bpt.localhost execute bpt.bengkel._check_paralel`: the two-tab races with a second DB connection, which
  commits throwaway users (and briefly marks SMD deactivated, put back in `finally`) and deletes them: a second owner,
  or e-mail; `aktifkan(0)` disabling an owner, operator and a PC account (one with a `bpt_mesin_bpt`) committed after its snapshot (the old
  "create twice" race is gone: a PC has no name to collide); `tambah_lokasi` of the same kind to one PT while another tab
  committed that site meanwhile (a bare Plant Floor row inserted by the second connection): refused "PT ini sudah punya
  SPBE.", never two sites of a kind;
  `akun_pemilik.simpan_user(aktif=1)` refused after a deactivation committed meanwhile. Tunggal site with an empty Log
  Replikasi only.
- Also replayed elsewhere: `alokasi._check_mode` (Pertamina can't flip `Alokasi Tabung.nonaktif` on a faked copy),
  `akun_pc._check` (`siapkan_pc_bpt`'s refusals),
  `akun._check` (typed temporary password), `akun_pemilik._check` (7b, nonaktif), `peran._cek_nonaktif`,
  `pengiriman._cek_tanpa_contoh`, `setup._check_seed` (`pasang_situs`), `blokir._check` (the page per mode and role),
  `petatest` (`?nyata`, `?nonaktif`).
- Two sites: `tools/e2e_salinan.sh` check 10 (`tools.md`) drives the page in Desk end to end and `crawl` walks the cloud
  as a developer.
