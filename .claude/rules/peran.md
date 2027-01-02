---
paths:
  - "bpt/**/*.py"
  - "bpt/bpt/doctype/**/*.json"
  - "bpt/public/js/**"
  - "tools/peta_desk.mjs"
  - "tools/desk_crawl.mjs"
  - "tools/masuk.sh"
---

# Who sees which site: scope and hardening (`bpt/peran.py`)

The roles are in CLAUDE.md (App map, `bpt/peran.py`). Before you change a whitelisted method, an override, a
report, a print or a permission, read this, then run `peran._check`, `blokir._check` and the `leak-hunter` agent
on the diff.

- **Sites (Jesse 2026-10-30).** A site is a Plant Floor with a code, a BPT or an SPBE (`Plant Floor.bpt_jenis`), one per
  company. Two filters at the top of `peran.py`: `LOKASI` (every site) for scope, `BPT` (`LOKASI` and `bpt_jenis` =
  BPT) for what only a BPT has: `api.bpt_terlihat` (so `default_plant_floor`, Dasbor, Rekap Harian, Status Stasiun),
  `api.peta` (the bundle's `TWIN_SENDIRI` and map copies know no SPBE), `api.twin_snapshot` (an SPBE gets the same "Belum
  ada BPT yang bisa Anda lihat." as another company's BPT; SPBE Live is its own page, `spbe-live`), `alokasi.sinkron`,
  `stok.tutup_kemarin`, `bpt_dari` (`pengiriman`), the Asisten's lists (`isi`, `kendali_twin` and its `bpt` argument,
  `tanya`), Laporan's and Dasbor's `plant_floor` link search (`get_query` on `bpt_jenis`; an SPBE typed in gives the
  empty state), `setup._isi_kunci` (an SPBE's "Uji Kebocoran" would get the BPT's `leak` key; an SPBE's stations get
  `setup.KUNCI_SPBE` at seed) and `setup._siapkan_perusahaan`'s gudang (`stok.ensure_masters` gives it to BPT Plant Floors only, `bpt_jenis != SPBE`: a PT's SPBE site has none). Pertamina's Plant Floor read covers SPBE
  sites too, while no BPT screen shows them; `_check` replays both.
- **The SPBE roles (Jesse 2026-10-30).** Pemilik SPBE and SPBE User (`PERAN_SPBE`) are an SPBE's owner and operator,
  scoped like a BPT's: `ensure_setup` creates them; they read Company (`akses.DASAR`) and Plant Floor (Setelan Akses's
  `spbe`, projected by `akses.terapkan`), Paket Max adds `BACA` and `TULIS` (its stations' status; a DO only beside a BPT role, `peran.tersimpan`), and their sidebar is SPBE's. They never get stock, DOs, customers or a gudang (2026-12-17): `akses._SPBE` has no `stok`/`kirim`, `TANPA_CAKUPAN` refuses a stored "on" row, and `atur` gives them no Warehouse permission (`PERAN_GUDANG`), because in a PT that also runs a BPT their Company permission would read the Company-wide stock. They get no Retest Tabung,
  Tabung LPG, Laporan, Alokasi, Dasbor or BPT Live (the Asisten since 2026-12-09 on their SPBE topic only, `asisten.topik`, `.claude/rules/asisten.md`); since 2026-11-24 they hold the Data Kendaraan page and
  the SPBE gate DocTypes' read (`data_kendaraan`), scoped to the gate rows linked to their own SPBE site (SPBE gate
  data, below; Task 7), and since 2026-11-30 the SPBE Live page (`spbe_live`, first in SPBE's sidebar; Laporan SPBE on the same switch: page `laporan-spbe`, `bpt.spbe_laporan.data` and `situs` (SPBE Live's list, with `nonaktif`) and the prefix `bpt.spbe_live.` (the real-visit feed and Simulasi truk, `bpt/spbe_live.py`, 2026-12-21) in `METODE_FITUR`, sample figures; a simulation, no DocPerm: the page lists only the SPBE Plant
  Floors the user already reads, so the switch hides a screen and is no data switch; if the twin ever reads the stations, it
  goes through a scoped method behind `stasiun`, like `api.twin_snapshot`). Scope checks use `TERCAKUP` (the four owner and operator roles plus Admin SPBE); BPT screens need a BPT role (`PERAN_BPT`:
  Pemilik BPT, BPT User, Pertamina, Pertamina MOR): `peran.boot`, `alokasi._lingkup`, the Asisten's BPT topic (`asisten.PERAN_TOPIK`).
- **Admin SPBE (Abel 2026-12-22, spec `docs/superpowers/specs/2026-12-22-admin-spbe-design.md`).** One SPBE site's own
  admin: in `TERCAKUP` and `PERAN_SPBE` (scoped by `atur` like SPBE User, fail closed, `lingkup_spbe` its linked gate
  row, the stock/DO lock, cloud only by `akun.PERAN_CLOUD`), never Paket Max (`atur` gives Max only to `PERAN_PAKET`).
  Its Asisten (Abel 2026-12-27) is the one thing that follows the PT's package without that role: `akses.paket_admin(user)`
  (an Admin SPBE whose Company permission is a PT not on Pro) satisfies `PERLU_MAX` for `akses.ADMIN_IKUT_PAKET`
  (`asisten`, `suara`) alone, and only with the switch on (off by default). Its `bpt_live`, `beranda` and `stasiun`
  switches are locked (`TANPA_CAKUPAN`): they did nothing for it. `peran.ubah` clears its boot cache when the package
  changes, since no role moves. Check: `peran._cek_asisten_admin`.
  Setelan Akses: the eighth `ATUR` role, defaults `login`, `unduh`, `dokumen_spbe`, `dokumen_spbe_ubah`,
  `dokumen_spbe_edit` (patch `akses_admin_spbe` adds them once to a stored site), `cctv` off until a System Manager switches it on; `data_kendaraan`
  (off by default) opens Kunjungan Truk and its download for its own SPBE (403 until v0.0.155). Desk: by default its DocPerms are
  `dokumen_spbe`'s four DocTypes, no Plant Floor or Company read; its one tile is SPBE (2026-12-25), its sidebar
  Dokumen SPA/LO and the three Master SPBE items: `boot` prunes SPBE's sidebar for it like Pertamina's (`PERAN_SPBE_SIDEBAR` holds only the
  SPBE owner, operator and Pemantau SPBE). Writes: its own SPBE's SPA/LO (`dokumen_spbe._boleh_tulis`; not `simulasi`) and Master SPBE rows
  (below). Made on the User form only (an SPBE site, `TOLAK_LOKASI`; a temporary password on the cloud, `SANDI_CLOUD`), and
  only as a new account: `pengguna.sebelum` refuses making Admin SPBE of any existing account that is not already one
  (`TOLAK_ADMIN_OPERATOR`, "Akun yang sudah ada tidak bisa dijadikan Admin SPBE. Buat akun baru."; an owner may have
  reset its 2FA and password, leak hunt N3 and 2026-12-22; judged on the stored roles, so changing the role in between
  launders nothing);
  an owner never manages it (`akun_pemilik.PERAN_OPERATOR`). Accepted: a company code new to the MOR is checked against
  every gate's codes, so the refusal tells it a code is taken. Checks `peran._cek_admin_spbe`, `master_spbe._uji_admin`,
  `dokumen_spbe._uji_admin_spbe`, `pengguna._check`, `akses._check`.
- `peran.boot` and the sidebars: Frappe lists a module's sidebar for anyone reading one doctype in it, and a page opens
  in the first sidebar that lists it (Plant Floor's form opened in a one-item Manufacturing sidebar). So without Max
  `boot` drops Manufacturing and Stock, and BPT's for Pro owners and operators (Pertamina keeps BPT Live alone). Paket Max
  alone is no BPT's: `boot` drops BPT's icon, sidebar, BPT Live (`page_info`) and Beranda workspace for a user with no
  BPT role, and "spbe" for anyone with no SPBE role, except who holds Setelan Akses `spbe_live` (SPBE Live, Laporan
  SPBE), `dokumen_spbe` (Dokumen SPA/LO, the three Master SPBE items), `cctv` (CCTV Gate), `data_kendaraan` (Kunjungan Truk, Kejadian Gate, Gate SPBE) or `pantau_spbe` (Pantau SPBE) or `wajah_gagal` (Wajah Gagal), who keeps it with those links alone (Pertamina and Pertamina MOR by default, an Admin SPBE; a Pemantau SPBE keeps the whole sidebar). The sidebar's module is
  Desk since 2026-12-25, so no Plant Floor read is needed; with no link left the sidebar and the SPBE tile go. The tile follows
  `spbe` and those five switches (`akses.IKON_FITUR`).
- Scope is native User Permissions that only `peran` writes (`atur`, and `atur_mor` for a MOR, both through
  `_tulis`; `pengguna.sesudah` calls `atur` and `_tulis`, never writes a permission itself): Company, the company's
  root Warehouse (only for a user holding a `PERAN_GUDANG` role, Pemilik BPT or BPT User: an SPBE has no gudang, so
  SPBE-only roles get none), its sites' Plant Floors (`LOKASI`) and their Workstations. Frappe filters on a doc's own
  Link fields only, so all four are needed (Retest Tabung and Tabung LPG link a Plant Floor, Downtime Entry a Workstation, the
  stock reports a Warehouse). Pertamina has none. `atur_mor` covers every site of the MOR, and gives no Company or
  Warehouse permission, so Setelan Akses never lets a MOR user have `stok` or `kirim` (`akses.TANPA_CAKUPAN`, which also keeps `alokasi_ubah` and `spk_ubah` from every owner and operator role: locked
  on the screen, refused by `simpan`, never projected, never `boleh`): those DocTypes would read every company's.
  The same lock now holds for Pemilik SPBE and SPBE User (`akses._SPBE_TANPA`, 2026-12-17): in a PT that runs a BPT and
  an SPBE, the Company permission alone would let them read the Company-wide stock, DOs and customers. A stored "on"
  row for them is refused; the owner of both kinds keeps `stok` and `kirim` through Pemilik BPT.
- **Downtime Entry by site (Jesse 2026-10-30).** Through its Workstation alone, a Max user whose site has no station
  yet (no Workstation permission) read every company's downtime. `Downtime Entry.bpt_plant_floor` (Lokasi: `fetch_from`
  the workstation, so `utils.catat_downtime`'s insert fills it; `ensure_setup` backfills older rows) is scoped by the
  hooks `peran.kondisi_downtime` (permission_query_conditions) and `boleh_downtime` (has_permission), from the user's
  Plant Floor permissions (`_situs_saya`; fail closed: a scoped user with none reads none, `1=0`). The field is
  `ignore_user_permissions=1`, not a User Permission link: Frappe's report row filter ORs a doctype's permission
  doctypes (`query_report.has_match`) and Downtime Analysis has no Plant Floor column, so the link let every row through.
- **Customers by company (leak hunt 2026-12-09).** Customer had no scope: every company's Max user read every customer,
  and the DO form's Address bypass (ERPNEXT_DO) would have shown their addresses and contacts. `Customer.bpt_perusahaan`
  (Link Company, `ignore_user_permissions=1` for the same reason as Downtime's) names its company; `peran.kondisi_pelanggan`
  and `boleh_pelanggan` (from the user's Company permissions, `_pt_saya`; fail closed) let a scoped user read its own
  companies' customers and the shared samples (`bpt_data_contoh`, permlevel 1, set only by `setup.buat_pelanggan`), and
  change none but its own (judged on the stored row; Max has no Customer write in Desk: its own PT's customers go through `bpt.pelanggan`, below). `pengiriman.cek_pelanggan`
  refuses a customer without a company unless it is a sample (and returns early while Customer has no `bpt_perusahaan`
  yet: a migrate from before v0.0.80 runs patch `do_pelanggan_beragam` before `ensure_setup` adds it); `setup._pelanggan_perusahaan` (every migrate) marks the
  samples and gives an older customer the company of its DOs when there is one; any other stays empty, which no scoped
  user reads, until our team sets it.
  The same hunt: Frappe's whitelisted `get_default_address` (any party's address name, no check) is refused unless the
  user reads that party, and `get_open_count` on a record every company reads (an Item, a sample or company-less
  Customer) drops every DocType with a `company` field, which Frappe counted with `get_all` across companies.
- **Tambah Pelanggan (Abel 2026-12-27, `bpt/pelanggan.py`).** `bpt.pelanggan.` is in `METODE_FITUR` (`kirim`); `_perusahaan` also
  asks a BPT owner or operator role, Paket Max and not the copy, and returns the caller's own PTs. A foreign, missing or
  sample customer gets one answer. A Contact or Address our team shares with another record is unlinked, never changed.
  `boleh_alamat` (Address and Contact `has_permission`): reading as Frappe judges it, writing only for our team, because Frappe's
  role All may create and edit its own, and could hang an address on another PT's customer. `get_link_title` of a
  Customer is judged by `_cek_nilai` (Frappe answers titles unchecked). A new customer's Contact is checked by the DO form like
  its Address (below).
- **Lists by site, fast (load test 2026-11-19).** Frappe filters Retest Tabung and Tabung LPG by a User Permission as
  `(ifnull(<link>, '') = '' OR <link> IN (...))`, and the OR keeps MariaDB off the link's index: an owner's Retest Tabung
  list read every retest (0.96 s, its count 0.49 s). `hooks.py` `permission_query_conditions` → `peran.kondisi_situs`
  ANDs `<link> IN (...)` (`KOLOM_SITUS`: `plant_floor`, `bpt_terakhir`) from the same Plant Floor permissions Frappe uses
  (applicable to that DocType or to all), so it only narrows: a row with an empty link is hidden from scoped users (the
  link is required or always set). No permission (Pertamina, Administrator, System Manager): no condition. With
  `retest.INDEKS_DAFTAR` (each list's `sort_field`, alone and after the link) both lists take 5-8 ms.
  `_check` replays it (`_cek_situs`, and per role: the condition equals the user's whole Plant Floor scope, an owner of two PTs listing both sites, and the Retest Tabung and Tabung LPG counts equal that scope's; `_cek_tembolok`: Dasbor and Rekap Harian through the cache, first of all, before any write). The screens' cache (`bpt/ingatan.py`)
  keys Dasbor and Rekap Harian on `api.bpt_terlihat()`, so their cached answers are shared only by users with the same
  BPTs; a BPT's latest day (`api._hari_singgah`, `_per_stasiun`) is keyed by that BPT and read only after `peta`'s
  scoped list or `twin_snapshot`'s own refusal.
- **Several companies per owner (Jesse 2026-10-30).** An owner usually runs a BPT and an SPBE as two PTs and reads the
  union of their scopes. `atur(user, company | [companies], plant_floor=None)` adds an owner's existing Company
  permissions to the given companies, so a one-company call (`seed_demo`, `deploy/droplet/akun_demo.py`, the CLI) never
  drops the other PT; an operator gets the given site(s) (an empty list is none, never all: fix round 2 I5), else
  (`plant_floor` None) every site of its companies. An owner gets the sites of its roles' kind only (leak hunt
  2026-12-17): Pemilik BPT the BPT sites (a blank `bpt_jenis` counts as BPT), Pemilik SPBE the SPBE sites, both roles
  both; so a BPT-only owner of a PT that also runs an SPBE reads none of the SPBE's stations or downtime (and the other
  way round), and an owner with no site of its kind is refused as before (fail closed; adding the other owner role
  re-scopes it through `ubah`). It throws if a company doesn't exist, refuses an account an owner
  created (`User.bpt_dibuat_pemilik`) any other company (leak hunt H1), writes everything in one `_tulis`, and gives
  Paket Max if any of the companies isn't Pro (one tier per owner) and the user has at least one site (J4, K1: without
  Workstation permissions its downtime list would be every site's). `_tulis` takes an ordered list and keeps exactly
  one `is_default` each for Company and Plant Floor: the current apply-to-all one if it stays, else the first (Frappe
  refuses a second; a row Desk limited to one doctype never becomes it, which broke migrate). A PT may own one BPT
  and at most one SPBE (`bengkel.tambah_lokasi`, 2026-12-17); an owner is scoped by its roles' kind (above).
- `TERCAKUP` (`PEMILIK`, `OPERATOR`, `PEMILIK_SPBE`, `OPERATOR_SPBE`, `ADMIN_SPBE`) are the roles `atur` scopes; `PEMILIK_SEMUA`
  (`PEMILIK`, `PEMILIK_SPBE`) are the owners, whose existing companies `atur` keeps and whom `sinkron` scopes to the
  union (an operator keeps its site(s)). `sinkron` calls `atur`
  once per user over all its Company permissions and skips a user with no `TERCAKUP` role (a Company permission alone
  made anyone Paket Max), and takes Paket Max from such a user (`_paket`: its owner or operator role was taken away).
  An owner-created account holding a Company permission of another company (written past `atur`) gets no scope at all
  (fail closed, H1).
- `sinkron` re-derives the scope on migrate and through doc_events → `peran.ubah` (which also gives a new or moved BPT
  its Alokasi row: `alokasi.sinkron`):
  - a Company or Plant Floor User Permission added, edited so the row changes (`on_update`, K2) or removed
    (`after_delete`); an edit also re-scopes the row's old user. The last Company one removed wipes the scope of a
    user peran scopes (a `TERCAKUP` or Max role, not a Pertamina MOR user); anyone else's hand-set restrictions stay.
    A Company permission of another company on an owner-created account is refused in Desk (H1; `jaga_izin` refuses
    any scope permission outside its company, inserted or edited);
  - a User saved with a `TERCAKUP`, Max or Pertamina MOR role, or a MOR, so "the permission, then the role" works;
  - a Workstation inserted (`flags.in_insert`: `utils.catat_downtime`'s `db_set` hid a new station from
    `has_value_changed`) or moved; a Plant Floor inserted or its company, code, `bpt_jenis` or MOR changed (a change of
    `Plant Floor.bpt_nonaktif` alone runs only `alokasi.sinkron`, for the row's `nonaktif` mark, no re-scope;
    `peran._cek_nonaktif` replays it with `api.peta` and Rekap Harian's Status); a Company's package
    (`Company.bpt_paket`), which also gives or takes Paket Max.
  `ubah` reloads the doc that fired it when `sinkron` saved it again (Desk's next save was "modified after you have
  opened it"). After editing these hooks, restart `bench start` (CLAUDE.md, Commands).
- PC BPT (a bengkel PC's Website User, token only, no Desk, no scope: its BPT is `User.bpt_mesin_bpt`, a stored name)
  and Gate SPBE (a SPBE gate PC's Website User, same shape, `akun.PERAN_PC` holds both) are not reading roles. A PC BPT
  posts its own BPT's finished retests and their photos (`retest.kirim`, `kamera.unggah`, since 2026-12-02), always as
  the BPT of its Perangkat Lokasi row (`perangkat.jaga("BPT")`, never a payload field), plus `lapor`/`perpanjang`/`unduh`; a Gate
  SPBE only `spbe.kirim`, `spbe.tarik_dokumen`, `spbe.cek_dokumen`, `spbe.tarik_master`, `spbe.cari`, `spbe.daftar_tag`, `spbe.gi`, `spbe.unggah_foto`, `kejadian.terima`, `wajah_gagal.terima`, `lapor`, `perpanjang`, `unduh` (only its own effective target release, else 409): `.claude/rules/replikasi.md`, PC accounts and Site PCs. A photo is a
  private File on its retest, so `kamera.kondisi_file` and the retest's read cover it (Private Files, below). A PC BPT belongs to a BPT, never an SPBE Plant Floor (`akun_pc._alamat`). The retest core's records
  (Retest Demo, the camera demo) are scoped like any other (by `plant_floor`), their trail steps that BPT's own station
  numbers (`retest._tata`: `setup._tata` by its code).
- Who creates owners and PCs (Bengkel Baru, Abel 2026-11-06): on the cloud our team, from the Bengkel page
  (`bpt/bengkel.py`, System Manager or Administrator by its own Has Role rows, mode sumber only; `bengkel.md`): first
  the bengkel (Company and BPT), then one enabled owner per bengkel (exactly Pemilik BPT, scope from `peran.atur`, Paket
  Max by the package) and its PCs (Tambah PC: a one-time activation code, the PC makes its own account at `aktivasi`). Owners create their operators on their own screen (`akun_pemilik`). `make
  setup-cloud`'s owners CSV (`pasang.cloud`) and `seed_demo` are the only other paths, besides the User
  form (`bpt/pengguna.py`, Abel 2026-11-09, mode tunggal; the cloud too since 2026-12-16): a System Manager picks one role of Pertamina (shown as "Pertamina Pusat", `setup.TERJEMAHAN`; a screen that
  draws a role itself uses `__(role)`), Pertamina MOR, Pemilik BPT,
  BPT User, Pemilik SPBE, SPBE User, Admin SPBE, Pemantau SPBE, System Manager (not the two owner roles on the cloud), plus Company (and the site for an operator, or MOR) or the watched SPBEs; the scope
  comes from `atur`/`atur_mor`/`atur_pantau`. Its fields
  (`bpt_peran`, `bpt_mor`, `bpt_perusahaan`, `bpt_bpt`, `bpt_pantau`, `bpt_sandi`, `bpt_sandi_ulang`) are permlevel 1 and `pengguna._aktif` checks
  System Manager again; Paket Max, PC BPT, Gate SPBE and Admin Pertamina are never chosen there, and an account
  already holding a PC role (`akun.PERAN_PC`: PC BPT, Gate SPBE) or Admin Pertamina is refused ("Akun PC BPT, akun PC
  SPBE dan Admin Pertamina tidak diatur dari form ini."); `pengguna.sebelum` also refuses an operator role that does not
  match the site's kind (`TOLAK_LOKASI`, "Lokasi tidak cocok dengan peran: BPT User di BPT, SPBE User dan Admin SPBE di SPBE."; a blank
  `bpt_jenis` counts as BPT) and making Admin SPBE of an existing account that is not already one (`TOLAK_ADMIN_OPERATOR`,
  "Akun yang sudah ada tidak bisa dijadikan Admin SPBE. Buat akun baru.", judged on the stored roles, an account without any included; Abel 2026-12-22; Pemantau SPBE likewise, `TOLAK_PEMANTAU`), and acts only when `bpt_peran`, `bpt_perusahaan`,
  `bpt_bpt`, `bpt_mor` or the watched SPBEs changed in that save (a stale stored choice, e.g. scope moved by User Permissions, must not
  come back on a list toggle or an `add_roles` save, leak hunt 2026-11-09); `bpt_sandi` (must equal `bpt_sandi_ulang`) feeds
  `new_password` in tunggal and is never stored. In every mode `pengguna.cek_zona` (first in `sebelum`, every save
  path) gives an empty Zona Waktu Asia/Jakarta and refuses a new or changed zone outside `pengguna.ZONA` (WIB, WITA,
  WIT; "Zona waktu hanya WIB, WITA atau WIT.", Abel 2026-12-22); an old account keeping another stored zone still
  saves, and `user.js` offers only those three. On the cloud (sumber, Abel 2026-12-16) it becomes a temporary password
  after the save (`pengguna._cek_sandi_cloud` judges it by `akun.sandi_lemah` and refuses PC, Admin Pertamina and
  replication accounts first; `sesudah` calls `akun.beri_sandi_sementara`: 24 h, changed at the first sign-in, which shows
  the OTP QR only for a role that needs the OTP (System Manager always, others by Setelan Akses `otp`); audit `pengguna:sandi_sementara` after commit, never the password). Whoever types it enrols the phone, so
  (leak hunt 2026-12-16) an existing account gets one only when its STORED and sent roles are all in
  `pengguna.SANDI_CLOUD` (Pertamina, Pertamina MOR, BPT User, SPBE User, Admin SPBE, Pemantau SPBE, Paket Max; a new account also System Manager),
  never an owner-made account or the caller itself, and Frappe's web "Reset OTP Secret" is refused outside tunggal
  (`blokir.TUNGGAL_METODE`): together they let a System Manager take over a peer. The PC and Admin Pertamina refusal
  judges the stored roles too. An existing owner's form saves (its role is held, nothing re-scoped); the owner roles are refused as a new pick ("Pemilik dibuat dari
  halaman Lokasi (menu Developer).": one owner per bengkel, `bengkel.md`), Administrator's password is never set there
  (bench only, `akun.reset_otp`) and `akun.cek_user` still refuses a role whose Setelan Akses `login` is off. Guest
  and the copy (salinan) are skipped. The User list's Peran ("Peran BPT" until 2026-12-27, like the form's section, now "Peran & Akses"),
  Perusahaan / MOR and Paket columns (Abel 2026-12-09, `public/js/user_list.js`, every mode) come from `pengguna.daftar` (POST,
  `frappe.only_for("System Manager")`, at most `BATAS_DAFTAR` names): it reads Has Role, the Company User Permissions (a Pemantau SPBE's Plant Floor ones) and
  `User.bpt_mor` with `frappe.get_all`, so the System Manager check is its only guard. Its permlevel-1 fields `bpt_kolom_*`
  are never written, so the columns neither filter nor sort; Paket is Max or Pro only for a `TERCAKUP` holder. A deactivated bengkel
  (`Plant Floor.bpt_nonaktif`, `bengkel.aktifkan`) keeps its scope rows, but its owner, operators and PC BPT accounts are
  disabled (marked `User.bpt_nonaktif_bengkel`; reactivation brings back only the marked owners and PC BPT accounts;
  a PC SPBE follows its gate row's SPBE site (`SPBE.plant_floor`, `perangkat._lokasi_nonaktif`, Abel 2026-12-07); deactivation
  is per site (2026-12-17: a PT's BPT and SPBE are switched alone, `aktifkan(plant_floor, aktif)`); an owner stays enabled
  while one of its sites is active, i.e. a coded site not deactivated (the PT's other one, or another PT's);
  `akun.bengkel_nonaktif` refuses an owner only when a site of its is deactivated and none is active, an operator when any
  Plant Floor permission of its is deactivated) and
  refused at sign-in and per request (`akun.bengkel_nonaktif`).
- Roles per mode (Task 9, `replikasi/akun.py`): on the cloud (`sumber`) no user may hold Pertamina, Pertamina MOR or
  Admin Pertamina while that role's Setelan Akses `login` is off, or a copy is connected (`akses.ada_salinan`: site config
  `bpt_replikasi_klien` set; `akun._tanpa_login` refuses Pertamina's three then whatever is stored, so the hand-over needs no manual
  switch; `akses.BAWAAN_ONPREM` is the seeded table there; Abel 2026-11-24: on by default while on-prem is pending, the
  cloud keeps them and signs them in by password alone unless their Setelan Akses `otp` is on, off by default since
  2026-12-20; an owner or operator role with `login` off is refused the same way),
  and on the copy (`salinan`) none may hold an owner or operator role (`TERCAKUP`: the SPBE's too),
  Paket Max, PC BPT or Gate SPBE (`akun.PERAN_CLOUD`): not saved, not signed in, an open session ended. `peran._paket` leaves
  the Paket Max of such a user alone (migrate must not fail). Tunggal has no limit.
- Owner writes (cloud only, spec §7.2 B, `replikasi/akun_pemilik.py`, `.claude/rules/replikasi.md`): a Pemilik BPT or Pemilik SPBE (since 2026-12-07) is the one scoped role that writes accounts, through the Pengguna screen's four methods and nowhere else (no User write by Desk permission). It may create and change only operators of its own company (BPT User or SPBE User by the site's kind, plus Paket Max by the package): `kelola` judges the target from its own Has Role and User Permission rows, and a refused one is the generic "Tidak diizinkan.". A created account is marked `User.bpt_dibuat_pemilik` (the field keeps `ignore_user_permissions`: without it Frappe's new User form filled it with the creator's default company and marked every Desk-made account; patch `tanda_pemilik_salah` cleared the marks on accounts whose `owner` is Administrator or a System Manager and not a Pemilik BPT; an owner-made mark stays even if its owner was deleted or demoted, else H1 would come back, demo and leak hunt 2026-11-09) and stays that company's operator (`akun.cek_user`, `cek_peran_baru` and `peran.atur` refuse another role or company, `peran.jaga_izin` refuses a permission outside the company's sites, BPT or SPBE, inserted or edited). Process note (leak hunt N3): an existing unmarked operator that an owner can manage (`kelola`) is just as owner-controlled, since the owner could have reset its 2FA and set its password; to make such an account an owner, System Manager or Pertamina user, treat it as a fresh account: `akun.reset_otp` it (new OTP and temporary password handed over by our team) or create a new one. Scope comes only from `peran.atur`; an operator needs exactly one Company permission and its sites' Plant Floor permissions. Per-owner limits: 10 new accounts and 10 temporary passwords or 2FA resets per hour. Since 2026-12-07 an owner may hold several companies (a BPT and an SPBE as two PTs, `bengkel.buat_pemilik(akun_lama=1)`): it manages BPT User on its BPTs if it holds Pemilik BPT and SPBE User on its SPBEs if it holds Pemilik SPBE, each only while that role's Setelan Akses `pengguna_bengkel` is on (`_jaga`'s `jenis`, per side); `kelola(user, companies, jenis)` returns the operator's one company, and an operator never moves across companies or kinds.
- Admin Pertamina (Task 10, `replikasi/akun.py`) also holds Pertamina, so it reads every BPT like Pertamina (not scoped to one); on the Pengguna screen it manages
  Pertamina, Pertamina MOR and Admin Pertamina accounts on the copy, and on the cloud while its Setelan Akses `login`
  is on (Abel 2026-11-24; `.claude/rules/replikasi.md`); `simpan_user` clears a user's
  `peran._tulis` scope when it leaves Pertamina MOR, and `peran.ubah` writes the MOR's scope on save.
- Fail closed: a `TERCAKUP` or Max holder needs both a Company and a Plant Floor permission (a Company permission
  alone, say of a company with no site yet, or an owner whose only BPT moved away, L1, filters no Plant Floor link,
  so every retest shows); a Pertamina MOR user with none of those roles needs a Plant Floor. Anyone short of that would
  see every BPT (Frappe's default), so `saring` refuses them outright (`_tanpa_cakupan_saya`), `tanpa_cakupan` lists
  them and `_check` fails on one.
- `_filter_laporan`: a stock report with no company gets the user's default company (refusing an owner of several PTs
  was an error dialog); another company is still refused.
- `peran._check` replays the owner side (`_cek_spbe`) on a throwaway SPBE, "PT Uji SPBE (cek)" (UJS) with a "Tangki
  LPG": an owner of two PTs (the union, one default each, a second `sinkron` changes nothing), `after_delete`, an
  edited permission, the tier, Pertamina, Alokasi, `_isi_kunci`, `_siapkan_perusahaan` and ERPNext's default
  warehouses. Then `_cek_spbe_contoh` (the seeded CNR, skipped with a note when unseeded: its owner reads both PTs and
  BPT screens SMD only, its Max operator its 8 stations and nothing of BPT's, Laporan and BPT Live refuse an SPBE, an
  MBD owner gets no SPBE sidebar or icon, Pertamina gets them with the SPBE pages and Gate SPBE only), `_cek_spbe_kosong` (a Max operator whose site has no station
  yet: Downtime by site, lists, Downtime Analysis and its export, then its first station's downtime; before that, another company's station sent with its own `plant_floor` is
  refused, `peran.tersimpan`), `_cek_tulis_max` (Paket Max's writes and the 2026-12-09 bypasses, below, including the DO form's `ERPNEXT_DO`/`DOK_DO` calls with own and foreign values, a Supplier party, the address overrides (`detail_pihak` and `cek_tautan` without `saring`'s mark, a client's `ignore_permissions`, MBD's address on SMD's DO, the Item search's `customer` filter), `savedocs`/`bulk_update` of a child row, a station's discard, a decoy `method` field and a station with no site; `_cek_spbe_kosong` replays that an SPBE-only Max gets no DO), `_cek_dua_pemilik`
  (an owner holding both owner roles: the union, one default each, Max while either PT is Max), all through the
  `_boot` helper (the boot lists as Desk builds them). Its throwaway records: `UJI_SPBE`, `UJI_PEMILIK`,
  `UJI_OPERATOR`, `UJI_DUA`, `UJI_STASIUN`. It writes inside its rollback, but `__global_search` is MyISAM and redis
  outlives it, so it turns global search off while it runs, then deletes its throwaway records' search rows and
  clears the cache.
- `pengiriman.isi`/`validate` only list and ship cylinders last retested at the DO company's BPTs.
- Hardening from a tenant leak hunt (2026-10-20), for everyone but Administrator and System Manager:
  - `peran.saring` (before_request) strips `ignore_user_permissions` (reportview, link search), a link search's
    custom `query` (ERPNext's run raw SQL) and a report's `user`. It holds a report's company/warehouse filter to
    the user's own (stock reports have no Company column, so Frappe's row filter lets other companies through) and
    refuses ERPNext portal pages, prints of records the user can't read, and doc methods without write permission.
  - Overrides: `query_report.run` (Downtime Analysis' chart rebuilt from the user's own rows), and ERPNext's
    unchecked `get_stock_summary`, `get_bin_details`, `get_workstations` (`stasiun_lantai`: an unsaved Plant Floor
    form's `new-plant-floor-…` name answers an empty board, not a 404 dialog; found by the cloud crawl as a System
    Manager, 2026-11-06; the form's Stasiun and Ringkasan Persediaan tabs are also hidden client-side, cosmetic only,
    from a user without Workstation or Item read, `public/js/plant_floor.js`, demo 2026-12-09). `has_website_permission` for Delivery Note
    follows Desk permission (ERPNext's allows any DO of a readable customer, and the sample customers are shared).
  - Tabung LPG `do_terakhir` is permlevel 1 (read only by Paket Max and System Manager: not Pertamina, not the Pro
    package); Asisten refuses a Link column to a doctype the asker
    can't read. Retest Tabung `kamera_yakin` (nexio's confidence) is permlevel 1 and hidden: System Manager only.
  - The camera's second reader (`bpt/baca_manual.py`, `.claude/rules/kamera.md`): Baca Kamera is System Manager read
    only and never replicated; two Guest doors, `telegram` (POST, secret header, the group's replies and taps on the
    bot's own messages only) and `panorama` (GET, 24 h hashed token, 30 a minute, the image alone).
  - Second round, after the MOR role (2026-10-20): only the `erpnext.*` methods in `peran.ERPNEXT_BOLEH` (what BPT's
    screens call, crawled per role) are allowed, because many ERPNext stock helpers have no permission check (since 2026-12-09 the Delivery Note form's own calls are the exception: `ERPNEXT_DO`/`DOK_DO`, below);
    `frappe.desk.treeview.*` is refused; `get_user_permissions` is pinned to the caller; the cancel-all tree needs
    cancel permission; scoped users get no doctype-wide realtime room (their lists don't live-refresh); boot drops
    the companies a user can't read; a scoped role with no scope is refused outright (fail closed); the Plant
    Floor form's stock summary comes back empty for a warehouse the user can't read.
  - Third round, a 5-angle sweep (2026-10-21): `User.bpt_mor` is permlevel 1 like `User.roles` (a MOR user could
    re-scope itself from User Settings); `_tulis` clears the cached User Permissions again after commit (a request
    running during a re-scope cached the old scope); a document's methods need write permission through every
    route (`run_doc_method`, `/api/v2/document/…/method/…`, v1 `run_method`); the report override applies the
    company/warehouse hold itself too; the mapper's method meets the same `ERPNEXT_BOLEH`. A recheck replayed all
    22 findings and crawled every kept screen per role (no other company's name in any page or boot); `_check`
    replays every bypass found.
  - Final sweep (2026-10-21): the search bar's global search (`peran.cari_global`, an override) keeps only records
    the user may read (Frappe checked the doctype only: owners saw other BPTs' DOs and gudang) and that still exist;
    `get_open_count` on an unreadable record is a 403, not Frappe's 500; Company's `check_if_transactions_exist`
    runs with read (`BACA_SAJA`), so its form opens for read-only roles. Owners and operators on Max print their own DOs (Delivery Note is in `BACA`), and since 2026-12-09 make, submit and cancel them and change their own stations' `status` (`setup.TULIS`; every other Workstation field is permlevel 1, `setup._kunci_stasiun`; replayed by `_cek_tulis_max`). Its leak hunt (2026-12-09) closed what that write opened:
    - a write is judged on the stored record (`peran.tersimpan`, first in Workstation's and Delivery Note's `has_permission`; Alokasi's `boleh` judges the stored and the sent `mor`): Frappe checks the values sent, so a sent `company`/`plant_floor`/`mor` of the user's own passed and permlevel 1 put the stored one back (another company's DO cancelled and taken over, another company's station status set by a Max user with no Workstation permission, another MOR's Alokasi figure);
    - a DO is written only beside a BPT role (`tersimpan`);
    - `saring` refuses, for every scoped user: `rename` and `discard` as document methods (`DOK_TOLAK`; `rename(validate_rename=False)` skips `before_rename`, the permission check and `validate_name`, so HTML landed in a station name), `frappe.desk.form.save.discard` for any doctype but Delivery Note (docstatus 2 by `db_set` hid a station; a draft DO goes on to `Document.discard`'s write check), `GANTI_NAMA` (`update_document_title`, `client.rename_doc`), every document method on `TANPA_METODE` (Workstation, Delivery Note), and a child row written on its own (`ANAK_TULIS_METODE`, which holds `savedocs` and `bulk_update`, and `ANAK_TULIS_API`); the document method Frappe runs is read from the path (v2) or `run_method` (v1), so a `method` field sent beside it is ignored;
    - `pengiriman.sebelum` (before_validate) refuses a `return_against` or `amended_from` of another company's or an unreadable DO, before ERPNext's return checks name its customer and items.
    - `pengiriman.sebelum` also refuses a DO row against a Sales Order, Sales Invoice or Pick List (`TANPA_ACUAN`): a BPT sells nothing, and those references pull in any company's document; `pengiriman.validate` answers a missing and another company's cylinder with one message ("Tabung tidak ditemukan di BPT …"), so serials are no oracle;
    - `tersimpan` refuses a Workstation write whose stored `plant_floor` is not one of the user's sites (Frappe lets an empty link through);
    - `peran.boot` drops Delivery Note from an SPBE-only Max user's `can_create`/`can_write`/`can_submit`/`can_cancel` (no New button);
    - `setup.PILIH`: Paket Max selects (no read) Customer Group and Territory, for the DO form's `validate_link_and_fetch`; System Manager and Manufacturing User keep write on Workstation permlevel 1 (`_kunci_stasiun`).
    The DO form's own `erpnext.*` calls are not in `ERPNEXT_BOLEH`: they sit in `peran.ERPNEXT_DO` (value: `(allowed arguments, fixed values, the argument naming the company when it isn't company)`) and `DOK_DO` (`Delivery Note.process_item_selection`, value: its own allowed arguments). `_cek_do` lets them through only for a user who may create a DO beside a BPT role, with only the arguments Desk sends (each entry's allow-list; anything else is refused) and its fixed values (`doctype` Delivery Note, `party_type` Customer, `master_doctype` Sales Taxes and Charges Template). Anywhere in the arguments (JSON strings, nested rows): every `company`, `customer`, `party` and warehouse one the user reads, an Address linked to a Company or Customer it reads (`ALAMAT_DO`), a `doctype`/`parenttype` of the DO's own tables (`DT_DO`), a `*_date` as `YYYY-MM-DD` and a `*_time` as `HH:MM[:SS]`, no POS profile or account (`KOSONG_DO`; `tax_template` passes only as a Sales Taxes and Charges Template of the `company` sent beside it), a string that does not parse as JSON or a document that is not an object refused, `transaction_type` selling only (buying read every company's last purchase rate), and a stored DO named (as a `name` or `parent`, at any level, with or without a `doctype` beside it) only if the user reads it. Why: `get_party_details`' `posting_date` went into `tax_rule.get_tax_template`'s SQL as is (an injection), and a purchase `doctype` rendered any `company_address` (leak hunt 2026-12-09). A missing and a foreign value get the same refusal. Address (demo 2026-12-09): no scoped role reads Address (Frappe's own Address rule would show every address), and `get_party_details`' `render_address` and the DO's validate both check Address read, so a customer with an address was refused. After `_cek_do` passed a `get_party_details` call, `saring` sets `frappe.flags.bpt_pihak_dicek`; the override `pengiriman.detail_pihak` (hooks.py; Frappe drops an `ignore_permissions` argument, and a client's is refused) calls ERPNext's with `ignore_permissions` only on that flag. The form then checks the address by `frappe.client.validate_link_and_fetch`: for doctype Address or Contact `saring` runs `_cek_alamat` (linked to a Company or Customer the user reads; a missing one gets the same refusal), sets `bpt_alamat_dicek` to (doctype, name), and `pengiriman.cek_tautan` answers `{"name": ...}` only for that pair; every other call is Frappe's. A DO save: `pengiriman._alamat` requires the customer be readable and each of `customer_address`, `shipping_address_name`, `company_address`, `dispatch_address_name` be linked to the DO's own customer or company, then runs ERPNext's validate with `doc.flags.ignore_permissions` (`validate` resets it). An Item link search drops `customer`/`supplier` from its `filters` (`_tanpa_saringan_pihak`, as ERPNext's popped `item_query` does), or TBG-3KG vanished once a customer was chosen. `saring` judges `run_doc_method` by `dt`/`dn` when sent, as Frappe runs it (a `docs` beside it is a decoy). Add a call there only after reading the method and replaying an own and a foreign value in `_cek_tulis_max`; anything else goes into `ERPNEXT_BOLEH` only after a scope check.
    A report call with no top-level `report_name` (export_query's `form_params`) is a 403, not Frappe's 500.
  - Accepted, low: every Desk user can list User and Item names (Frappe's Desk User select), and Connections counts
    on the shared Item/Customer count every company. The User list is "not found" for non-System-Managers (search bar
    too); only their own User form opens, as the short profile (`user.js` `ringkas`, cosmetic, Abel 2026-12-20), and
    another user's form typed as a URL goes to the Desk home (`blokir.bundle.js` `diblok`). Server permissions are unchanged.
  - A permission check that may say no without throwing goes through `peran.boleh`: `frappe.has_permission` with a
    doc shows the user Frappe's reason in a dialog even when nobody throws (permissions.py asks again for the
    doctype with print_logs on).
  - **`saring`'s hardening only covers cookie-session requests.** `before_request` runs inside `init_request`, before
    `validate_auth` turns an API key or OAuth bearer into a user, so a token request is still Guest when `saring` runs
    and `_bebas` lets it through: saring's extra hardening is skipped for token/bearer callers (native User Permissions
    still filter lists, and `blokir.tolak` never looks at the user, so the module block still applies). `bpt/replikasi/auth.py`
    `saring_token` (an `auth_hook`, runs after the user is set) closes this by refusing token auth for everyone but
    Administrator/System Manager, who are outside the scope anyway, in standalone (tunggal) only; on the cloud (sumber)
    for everyone but the replication user and PC accounts, Administrator and System Manager included (audit
    `tolak:token-sumber`, OAuth bearer included, ruling R3: a token skips the cloud's sign-in rules, the OTP of whoever `akun.perlu_otp`
    names and the password POST of a password-only account); on the copy (or an
    unknown mode) for everyone, Administrator included, since a token skips the copy's 2FA. The replication user (role `Replikasi BPT`)
    may use a token too, but only for `replikasi.sumber.METODE`, only in mode sumber; any other request of it,
    cookie session included, is refused (layer 4b). A PC account (exactly one of `PC BPT` and `Gate SPBE`; the copy refuses both, `akun.PERAN_CLOUD`) likewise
    may call only its role's methods in `perangkat.METODE_PERAN` (PC BPT: `bpt.retest.kirim`, `bpt.kamera.unggah`, `lapor`, `perpanjang`, `unduh`;
    Gate SPBE: `bpt.spbe.kirim`, `bpt.spbe.tarik_dokumen`, `bpt.spbe.cek_dokumen`, `bpt.spbe.tarik_master`, `bpt.spbe.cari`,
    `bpt.spbe.daftar_tag`, `bpt.spbe.gi`, `bpt.spbe.unggah_foto`, `bpt.kejadian.terima`, `bpt.wajah_gagal.terima`, `lapor`, `perpanjang`, `unduh`), by its own token, in tunggal or sumber (`auth._saring_pc`),
    and on the cloud only with the device gate secret and behind the device check `perangkat.jaga`. The OAuth provider that could mint such a bearer is off: `setup` sets `enable_dynamic_client_registration`
    = 0 and `blokir` refuses `frappe.integrations.oauth2.*` (not `oauth2_logins`, the SSO consumer). Self-check:
    `bpt.replikasi.auth._check` (real HTTP, not a direct hook call). Design:
    `docs/superpowers/specs/2026-10-23-bpt-onprem-cloud-design.md` §15 items 9-10.
  - **Owner-to-Pertamina stored XSS.** BPT Live draws a station's or BPT's name into `innerHTML`, and some `twin.js`
    sinks don't escape it (`.claude/rules/twin.md`). So `utils.nama_aman` refuses `` < > " ' & ` `` in Workstation,
    Plant Floor and Workstation Type names, on both `validate` and `before_rename` (Frappe's own `validate_name`
    blocks only `< >`). The same refusal covers `Plant Floor.bpt_kode` on save (`utils.TEKS_FIELD`): the owner's Pengguna
    screen draws it as a Select label, which Frappe writes with `.html()` (the bundle escapes it too). Don't remove it; `utils.nama_tidak_aman` scans the stored names and `bpt.utils._check` fails if any has one.
  - Pre-PR audit (2026-10-26): Pertamina's registered BPT list was in the public bundle (`/assets` is readable by anyone,
    the role check was client-side); it is `bpt/terdaftar.json`, sent only by `api.peta` (`alokasi.terdaftar_terlihat`:
    Pertamina and System Managers, a MOR user its MOR's, never Guest). BPT Live put `?plant_floor=` into `show_alert`
    unescaped (reflected XSS). Alokasi's BPT and MOR are permlevel 1 with `read_only_depends_on` (a validate that threw
    was a dialog on a kept screen). `kendali_twin` reads station counts and names without the asker's permissions,
    through a BPT from `_nama_sah`, this answer's moves or `tanya`'s `terbuka` (checked against the asker's BPTs), and
    refuses when there is none. Replayed by `peran._check`, `asisten._check` and `petatest`.
  - Leak hunt 2026-10-31 (Phase 2), replayed by `peran._check`:
    - `_nama_laporan`: MariaDB finds a Report by its name in any case, so "downtime analysis" ran Downtime Analysis
      past every exact-case check; `_filter_laporan` and `laporan` resolve the name first, and a Custom Report to its
      reference.
    - `DILARANG` refuses `make_prepared_report` besides `frappe.desk.treeview.*` and `frappe.model.mapper.*` (the mapper calls any whitelisted method with positional arguments no rule sees: it listed every company's customers, leak hunt 2026-12-27): a background report runs as the user
      with no hold on its filters, every company's stock and downtime in a file the user may download. `LAPORAN` lost
      `background_enqueue_run`, which doesn't exist in this Frappe.
    - `_filter_laporan` empties Downtime Analysis (its range starts after any) for a user with no Workstation
      permission, which also covers `export_query` (it runs Frappe's report, not `laporan`).
    - Tabung LPG's Paket Max level-0 row is select-only (modified 2026-10-30): Frappe needs a level-0 row beside the
      level-1 `do_terakhir`, and `read` let an SPBE-only Max user read the doctype.
    - BPT Live's page roles and the BPT workspace still list Paket Max. For an SPBE-only user the "not found" is
      client-side (`peran.boot` drops `page_info["bpt-live"]` and the BPT workspace); the data stays behind
      `twin_snapshot`'s refusal.
  - `peran.boot` sets `bpt_mode`, `bpt_hanya_baca`, `bpt_asisten`, `bpt_asisten_topik` (`asisten.topik`) and `bpt_asisten_suara` (`asisten.sisi_fitur("suara")`, per side: the "Halo Perta" listener, `asisten.md`) first, for every user, in a try block that never fails (its error log is guarded too; on failure no Asisten).
    The rest of boot (the `_bebas` check, roles, the sidebar pruning, the `:Company` filter through `boleh`) is in a second try.
    "Perusahaan (Paket)" (Company) and the demo switches live in the Developer sidebar since 2026-11-19 (System Manager
    only, by mode: `blokir.DEVELOPER_MODE`, `blokir.md`); the BPT and System sidebars no longer carry them. As a second
    layer under `blokir._pangkas` (skipped by `bpt_buka_semua` or its own error; leak hunt 2026-11-19), boot drops the
    Developer sidebar and any BPT-sidebar Company link (a row not yet migrated) for every non-`_bebas` user (owners read
    Company, `akses.DASAR`). `peran._check` asserts it for the MBD owner and operator, that the BPT and System sidebars lost
    those links, the owner's Company list holds its own company, read only, and Pertamina and MOR read no Company. In that try,
    on any exception `_boot_tertutup` drops the BPT, Manufacturing, Stock, SPBE and Developer sidebars and every `:Company` doc (fail closed),
    with a guarded error log; a BPT sidebar without `items` is tolerated. `peran._check` asserts a missing `items`, an item of
    another shape and a failing Company permission check.
  - Private Files on a scoped record (leak hunt 2026-11-15, the station 12 camera's `foto_kamera`): Frappe's File list
    condition checks only that the user reads the attached DOCTYPE, so owners listed every BPT's camera photos by
    `frappe.client.get_list("File")`. `hooks.py` `permission_query_conditions` File → `kamera.kondisi_file` (a list with
    `spk.kondisi_berkas`, each ANDed with Frappe's own) keeps a Retest Tabung attachment only when its retest is in the
    user's own Retest Tabung list; a user without Retest Tabung read (Guest, a PC account) lists none, and Administrator
    and System Manager get no extra condition. The image itself (`/private/files/...`) already follows the retest's
    read; exception, Retest Demo (Abel 2026-11-16): `kamera.pinjam_foto` attaches one file to many sample retests (a File
    row each, `db_insert`; also `isi_contoh`'s `_buang_contoh_lama` re-pointing old sample retests), and Frappe lets anyone who reads one of them download the URL. Accepted: sample BPTs in mode
    tunggal only; `kamera.terima`'s photos stay one file per retest. Restart `bench start` after editing `hooks.py`.
    `kamera._check` replays it with two operators. A third case, the gate CCTV photos (2026-12-21): `cctv.kondisi_foto`
    in the same list keeps a Kunjungan SPBE or Kejadian Gate SPBE attachment to who passes the CCTV Gate rule (below).
  - Alokasi Tabung's scope is two hooks of its own (`hooks.py`: `permission_query_conditions` → `alokasi.kondisi`,
    `has_permission` → `alokasi.boleh`): Frappe's User Permission filter lets a row with an empty `plant_floor`
    through, and Pertamina's registered BPTs have none, so without them owners and operators would list those rows.
    Pertamina reads and writes every row, a MOR user its MOR's, an owner or operator reads its own BPT's row only
    (`alokasi._lingkup`); `boleh` judges a stored row by both its stored and its sent `mor`/`plant_floor` (own row moved to another MOR: refused; another MOR's row sent with its own: refused) (leak
    hunt 2026-12-09; unlike `spk._baris`, which judges the stored row alone). On the cloud (mode sumber) with a copy connected nobody writes the figures: the copy pushes them (`replikasi.md`, Alokasi push); while none is (`akses.ada_salinan`, on-prem pending) a user with Setelan Akses `alokasi_ubah` writes them there, a MOR user its own MOR's rows only (SPK the same by `spk_ubah`). After editing `hooks.py` restart `bench start` (stale workers drop them). `peran._check`
    replays it.
  - **SPK scope** (Surat Perintah Kerja, `bpt/spk.py`, Abel 2026-11-15; spec `docs/superpowers/specs/2026-11-15-spk-alokasi.md`):
    the same two-hook shape (`spk.kondisi`, `spk.boleh`) on `spk._lingkup`, which is `alokasi._lingkup` minus operators:
    Pertamina and System Managers every SPK, a MOR user its MOR's (read, write, create), an owner reads, reports,
    prints and exports its own BPTs' SPKs (by `plant_floor`, never write), a BPT User (no DocPerm either) and Guest
    nothing. `boleh` judges a saved SPK by its stored `mor`/`plant_floor` and a new one by its Alokasi row's, never the
    values the client sent; the controller (`spk.periksa`) checks the scope again after `mor`/`plant_floor` come from
    the Alokasi row (`Document.insert` checks create before the name is set: an own-MOR SPK's `name` could carry
    another MOR's `alokasi`). The PDF is a private File attached to the SPK: Frappe serves it only to who may read that
    SPK, so `boleh` is the download fence. File list: `spk.kondisi_berkas` (File `permission_query_conditions`, a list with `kamera.kondisi_file` (Private Files, above), each ANDed
    with Frappe's, which lets every row attached to a readable DocType through) lists an SPK's File only to who may read
    that SPK. `kunci.jaga_url` (File `before_insert`, and `validate` of a saved row, through `kunci.BerkasKunci`; every
    File, not only SPK, leak hunt 2026-11-15): a File row is a download key (owner == user), so a caller may point a row
    at a local `file_url` only when it can already download it (percent-decoded first, then only a
    normalised path: no `..` or `.` segments, and flat: directly under `/files` or `/private/files`, since Frappe's
    `handle_is_private_changed` moves the file named by the URL's last part), never change `file_url` and `is_private`
    in one save, point a row at a gate photo's or failed face scan's URL (`kunci._foto_gate`: it would outlive the `cctv`
    switch and the age limit, leak hunt 2027-01-01), and make a row public only when no other row shares its file; Administrator, System Managers and
    `frappe.flags.bpt_replikasi` pass. `spk.jaga_berkas` (File doc_events, `BerkasKunci.on_trash`): no new File, nor a
    `file_url`/`is_private` change, on an SPK's URL or content, System Managers included; a saved SPK's PDF is never
    changed or deleted; on the cloud no File attached to an SPK without the flag. `peran.saring` filters
    `get_open_count`'s `items` through `_hitung_boleh` (the client's list or the form dashboard's own, minus DocTypes the
    user may not read, and since 2026-12-17 those whose Setelan Akses feature is off for it, `akses._boleh_dt`: Paket
    Max's own DocPerms, never projected, passed `boleh` alone, so an SPBE operator of a PT that also runs a BPT counted
    the BPT's DOs and stock from the Company form): an operator learned its BPT's SPK count from the Alokasi form.
    `peran._cek_dua_lokasi` replays it, and that the item dashboard, `stok_lantai`, `stok_bin` and the Stock Ledger
    report (refused by `saring`'s `_fitur_metode`; run in process it filters by Warehouse permission only) give an SPBE
    operator nothing. `spk.ikut_alokasi` (end of
    `alokasi.sinkron`, Alokasi Tabung `on_update`) keeps every SPK's `plant_floor` and `mor` equal to its Alokasi row's
    (one SQL update, `modified` bumped so the push sends it), so the scope follows a moved BPT. Restart `bench start`
    after editing `hooks.py`. Checks: `bpt.spk._check`, `node tools/spk_desk.mjs`.
  - SPBE Gate data (Phase 4; the DocType "SPBE" and its data DocTypes, not the SPBE Plant Floor) is scoped by MOR, not
    by User Permissions (Frappe's filter knows no MOR): `hooks.py` `permission_query_conditions` SPBE → `kondisi_spbe`,
    the nine `SPBE_DATA` DocTypes (Ketidaksesuaian and Event Palang SPBE added 2026-12-17) and Mutasi Stok SPBE and Kejadian Gate SPBE (`SPBE_LAIN`, not replicated) → `kondisi_data_spbe` (a subquery on `tabSPBE.mor`, so each `spbe` Link carries
    `search_index`); the masters and Tag RFID SPBE (`MASTER_MOR`: Perusahaan, Kendaraan, Awak, Tag RFID SPBE) by their
    own `mor` instead, through the same two hooks (`mor_lingkup`: an SPBE's owner and operator read their SPBEs' MORs'
    masters, an Awak SPBE only under `awak_terbagi`: MOR-made, its own gate's, `dibagi_mor`, or its gate's `daftar_tablet` on; Tag RFID SPBE has System Manager's DocPerm only, the scope a second layer), Langkah Kunjungan → `kondisi_langkah`, and `has_permission` → `boleh_spbe` for all of them
    (`lingkup_spbe`: None for Administrator, System Manager and Pertamina, the user's `bpt_mor` for Pertamina MOR, for
    Pemilik SPBE and SPBE User the list of gate rows whose `SPBE.plant_floor` is one of the user's Plant Floor
    permissions (escaped `in (...)`, an empty list `1=0`), "" for everyone else, a BPT-only owner or operator
    included; Task 7, 2026-11-24). A gate row without `plant_floor` is read by Pertamina, its MOR and System Manager
    only. The boundary is never a Setelan Akses switch: `data_kendaraan` (`akses.kondisi`/`boleh_doc`, hooked after
    these) only narrows it. `SPBE.plant_floor` is unique, an SPBE Plant Floor only, never moved or unlinked once the row has data (`SPBE.validate`, `bengkel.md`), and on the
    cloud required for a new row (Daftar SPBE, `bengkel.daftar_spbe`; test SPBEs from `perangkat._spbe_uji` and `utils._check` set
    `flags.tanpa_lokasi`). Checks: `spbe._check_data` (`_cek_data_spbe`: CNR's operator, owner and an Admin SPBE, page and download), `peran._check`. Keep `hooks._SPBE_DATA` in step with `peran.SPBE_DATA` plus `SPBE_LAIN`. Langkah Kunjungan's rows are
    judged by their Kunjungan (next item); its own `has_permission` entry is a second layer Frappe does not call today.
  - A child row is judged by its parent (leak hunt 2026-11-14). Frappe's `has_child_permission` reads `parent_doc`,
    which a row loaded on its own lacked, so `frappe.client.get` of another BPT's Jejak Proses Tabung, another MOR's
    Langkah Kunjungan or another company's Tabung Dikirim passed on the parent DocType's read alone; the three
    controllers' `load_from_db` now set it (`utils.muat_induk`). For every other child table (ERPNext's Delivery Note Item, Packed Item, Stock Entry
    Detail, ...) and for a name passed as `doc` (Frappe turns it into a `_dict`, whose missing `parent_doc` is None,
    so `frappe.client.has_permission`/`frappe.realtime.has_permission` were an oracle), `saring` refuses a request
    whose candidate DocType (`doctype`, or any `doc`'s, as `get_docinfo` judges `doc`) is a table (`frappe.is_table`)
    on the single-record doors `ANAK_METODE` (`frappe.client.get`, `has_permission`, `get_doc_permissions`,
    `load.getdoc`, `get_docinfo`, `realtime.has_permission`) and `ANAK_API` (v1 `/api/resource/<child>/<name>`, v2
    `/api/v2/document/<child>/<name>` and `/copy`), for every user but `_bebas` ones. Desk reads child rows only
    through the parent form, and lists with `parent=` stay open. A child row written on its own is refused the same
    way (`ANAK_TULIS_METODE`, `ANAK_TULIS_API`): the parent's permlevel-1 reset reloads from the database, so a row
    saved alone kept its change (2026-12-09). The print doors too: `saring`'s print block refuses
    any table DocType a print request names (`_dt_cetak`: `doctype`, `doc`, a JSON doc's `doctype` and every key of
    download_multi_pdf's `{doctype: [names]}`; `/printview` answers Frappe's 404 page, the methods `TOLAK`), and
    `cetak._bukan_anak` refuses a table in `cetak.pdf` and `_banyak` as a second layer (a Paket Max owner printed
    another company's Delivery Note Item). `peran._cek_anak` replays it (leak hunt 2026-11-14), the prints as the MBD
    operator and owner, and Pertamina's Jejak row by `frappe.client.get`. The gate data's `peran._cek_spbe_gerbang` and
    `_cek_spbe_pintu` replay lists, counts, get_value, the doc rooms, `frappe.has_permission` and `frappe.client.get`.
    `_cek_spbe_pintu` also replays every single-record door on Langkah Kunjungan as mor3 (has_permission,
    get_doc_permissions, realtime.has_permission, getdoc, get_docinfo by `doctype` and by `doc`, client.get,
    /api/resource, /api/v2/document and `/copy`): each refused.

- **Dokumen SPA/LO methods** (`bpt/dokumen_spbe.py`, Abel 2026-12-15; page `dokumen-spa-lo`): `daftar` and `pilihan` need Setelan Akses `dokumen_spbe` (Pertamina's three, the SPBE roles), `buat`, `batal`, `simulasi`, `impor_pratinjau` and `impor` (Import Excel, 2026-12-22) also `dokumen_spbe_ubah` and `ubah` `dokumen_spbe_edit` (on by default for Pertamina MOR alone since Abel 2026-12-16, and for Admin SPBE at its own SPBE since 2026-12-22; since 2026-12-31 a System Manager may switch each on for Pertamina and Admin Pertamina, who then write at every SPBE, `_pusat_tulis`; locked for the owner and operator roles and Pemantau SPBE in `akses.TANPA_CAKUPAN`, so a stored "on" is refused; System Manager passes as everywhere), all in `METODE_FITUR` (the prefix `bpt.dokumen_spbe.` plus the writes `buat`, `batal`, `simulasi`, `ubah`, `impor_pratinjau`, `impor`) and first in the method (`akses.wajib`). Scope is `lingkup_spbe` (`daftar` through `frappe.get_list`; `buat` on the sent SPBE, `batal` on the STORED row's SPBE; a missing and a foreign document get the same "Tidak diizinkan."; `buat`, `batal`, `simulasi` and `ubah` also by `_boleh_tulis`: a non-System Manager writes only at its own `bpt_mor`, unless its Pertamina or Admin Pertamina role itself holds the switch, judged per role and per feature (`ubah` asks `dokumen_spbe_edit`, the rest `dokumen_spbe_ubah`), so a hand-made Pertamina + Pertamina MOR mix never writes outside its MOR on the MOR's switch, leak hunt 2026-12-16; `simulasi` stays the MOR's and System Manager's). No DocPerm write: the two writes are documents saved with `ignore_permissions` after those checks. `ubah` edits an OPEN row of any origin (Cloud, Manual gate or Simulasi mySAP) with a reason (`alasan_jelas`) under `kunci_dokumen`, a locking read of the state, and a history row (`Riwayat Dokumen SPBE`, uuid7 name, System Manager read, no Desk save or delete; `riwayat` reads it through the row's scope); IN_USE, CONSUMED and CANCELLED refuse `ubah` and `batal` with Decision 12's texts. `simulasi` (Simulasi mySAP, Abel 2026-12-21) refuses any SPBE outside `dokumen_spbe.SIMULASI_SPBE` ("Simulasi mySAP tidak dibuka untuk SPBE ini.", after the scope check, so no oracle), takes JSON `{"SPA": n, "LO": m}` of 0..10 each, is capped at `SIMULASI_PER_JAM` 30 presses an hour per user (a cache counter after the checks: Frappe's `rate_limit` keys by IP) and picks company and truck only from the SPBE's own MOR's Master SPBE; its rows are real passes at the gate, so the list holds test SPBEs only (UJBS) and is emptied before go-live. `impor_pratinjau`/`impor` judge the sent SPBE like `buat` (`_wajib_spbe(tulis=True)`, `_boleh_tulis`), cap a file at 2 MB and 1000 rows (an .xls, a zip bomb or bad base64 refused), take companies and vehicles only from that SPBE's MOR's Master SPBE, check every cell with `_teks`, and are capped at `IMPOR_PER_JAM` 60 calls an hour per user (a cache counter); a draft is completed through `ubah` (`dokumen_spbe_edit`; `type` and `product` only on a draft). For an Admin SPBE (anyone but the SPBE's MOR writer, `master_spbe.penulis_mor`, and a Pertamina writer), `pilihan`, `buat`, `ubah` and the import offer and accept only the companies and trucks its gate's PC may read (`dokumen_spbe._terlihat`, `master_spbe._boleh_baca`; Abel 2026-12-22): another gate's unshared company or truck answers "Perusahaan tidak ada di MOR SPBE ini." / "Kendaraan tidak ada di MOR dan perusahaan ini.", and `pilihan` sends only `name`, `nama`, `code` (companies) and `name`, `plate_display`, `company_id` (vehicles). `baris_excel` (the raw mySAP row) is permlevel 1, hidden, and in the Asisten's `TANPA_FIELD`, since unmapped cells may hold people's data. An import cell (number, typed company) starting with `=`, `+`, `-`, `@`, a tab or a CR is refused (`dokumen_spbe.RUMUS`): Desk's list export would write it as a formula. `daftar`'s `cari` (number, company or plate, at most 100 characters) and `belum` filter within the same scope, and `urut` (`dokumen_spbe.URUT`: `baru` creation desc, the default, `lama` creation asc, `az`/`za` by number; a non-string or unknown key is refused "Urutan tidak dikenal.", Abel 2026-12-22) picks the order on the server, since the list is paged. Refused in mode salinan. Pertamina's boot keeps SPBE's sidebar with SPBE Live and this page (`peran.boot`). Check `bpt.dokumen_spbe._check`, `node tools/dokumen_desk.mjs`.
- **Pantau SPBE** (`bpt/pantau.py`, page `pantau-spbe`, 2026-12-30): `ringkasan` and `daftar` (GET) and the report
  `pantau_spbe` start with `_jaga`: not the copy (`kejadian.jaga_salinan`), Setelan Akses `pantau_spbe` by the user's own Has Role
  rows (System Manager and Pemantau SPBE; a System Manager may switch it on for Pertamina's three; locked for every `TERCAKUP`
  role, `akses._PANTAU`, and for an account that holds one beside another role, `boleh_peran`: the watched never see the flags raised on them), 120 calls a minute per user; the SPBE must be one of `frappe.get_list("SPBE")`, an unknown one answers the empty
  shape (the report refuses with "Pilih SPBE dulu."); photos are sent only when `cctv.boleh_lihat(spbe)` says yes. The rows are then read with `get_all` for that one SPBE, so the list in `_jaga` is the scope.
  Never sent: what was typed in a failed sign-in (people type passwords there; only counted, for accounts of the site), IP
  addresses, a tag's EPC, `baris_excel`, face scores. The cache is read after the guard.
  The flags and the devices (card Alat putus, tab Alat, the PC, their timeline rows, the report's summary and section) are ours only:
  `pantau._untuk` takes them out for anyone but Administrator and a System Manager (Abel 2026-12-31), and `akses._kode_tutup` keeps the
  DEVICE and SYSTEM rows of Kejadian Gate SPBE (`kejadian.AWALAN_ALAT`) from who lacks `data_kendaraan` (list, form, `rinci`'s events around); the cards keep "tidak terpantau",
  and a barrier command the relay did not answer stays in the timeline ("Perintah palang: palang tidak menjawab"): it is what happened at the gate.
  Tab Kendaraan's words (Abel 2026-12-31, `pantau._sel`, `_dari_lewat`): a tag of no registered truck is "Tag tidak terdaftar", never Lolos; a plate the
  PC read from its recording is "Terbaca dari rekaman" ("dibaca kamera", never which model: below); at the exit only the tag is asked, so a
  plate, face or document cell with nothing recorded is "Tidak dicek", and the visit's flags (`penanda`, the entry's) are not repeated there
  except `QTY_MISMATCH`; "Belum pasti" carries its reason.
  The tablet's staff events (`kejadian.PETUGAS`: `SIGN_IN`, `SIGN_OUT`, `STAFF_ACTION`, with a staff's code and name) are rows of
  Kejadian Gate SPBE, which an SPBE's owner and operator, a MOR and Pertamina read: `akses.kondisi`/`boleh_doc` hide those codes, by prefix
  (`AWALAN_PETUGAS`: every staff code starts with `SIGN_` or `STAFF_`, so a newer gate's is hidden before this cloud knows it),
  from anyone without `pantau_spbe` on every door (list, form, `kejadian.semua`, `rinci`), and `kejadian._daftar` drops their labels.
- **Pemantau SPBE** (Abel 2026-12-30, `peran.PEMANTAU_SPBE`): scope is Plant Floor User Permissions alone (`atur_pantau`, SPBE sites only),
  read by `lingkup_spbe` like an SPBE's owner; none left is refused (`tanpa_cakupan`, `_tanpa_cakupan_saya`). It is NOT in
  `TERCAKUP` or `PERAN_SPBE`, so nothing of an owner's or operator's code path applies. Since 2026-12-31 (Abel: our own developers
  hold it) it views SPBE's whole sidebar (`PERAN_SPBE_SIDEBAR`), always for its picked SPBEs only and without writing: on by default
  are `login`, `otp`, `unduh`, `pantau_spbe`, `spbe`, `stasiun`, `data_kendaraan`, `spbe_live`, `cctv`, `wajah_gagal` and
  `dokumen_spbe` (patch `akses_pemantau_menu` adds them once to a stored site); `akses.TANPA_CAKUPAN` locks the rest.
  `atur_pantau` also writes the picked sites' Workstation permissions and `sinkron` re-derives them, never a Company one, so
  `_filter_laporan` empties Downtime Analysis for it. `kode_situs(user)` gives its gate codes to `lingkup_spbe`, `cctv` and
  `wajah_gagal`; never beside another
  Setelan Akses role or Paket Max (`akun.TOLAK_CAMPUR`, on a User save and a bare Has Role row; an old mix may be disabled, saved with nothing added, or saved by a package change under `frappe.flags.bpt_peran`), and in an
  old mix `akses.tanpa_campur` drops its switches (`boleh_peran`; `cctv` and `wajah_gagal` ask it before narrowing the roles to one side's; leak hunts 2026-12-31, 2027-01-01). A deactivated SPBE stays visible to it. The live camera of its SPBEs:
  `cctv._lingkup_lihat` (needs `cctv`); their stored photos: `cctv._lingkup_foto`, which `pantau_spbe` alone opens too. Made on the User form as a new account only
  (`pengguna.TOLAK_PEMANTAU`), a cloud role (`akun.PERAN_CLOUD`), `otp` on by default. Replayed in `peran._cek_pemantau`,
  `pengguna._uji_pemantau`, `spbe._check_foto_lihat`. The seeded photos are shared files: a photo test for a scope needs its own
  File, or another SPBE's row on the same file makes a true answer look like a leak.
- **Deleting SPBE data** (`bpt/hapus.py`, Abel 2026-12-24): `hapus(jenis, nama)`, `rencana_spbe(kode)` and `spbe(kode, yakin)`, POST, Administrator and System Manager by own Has Role rows (`boleh`), modes tunggal and sumber; no Setelan Akses switch, no other role ever. Masters and SPA/LO are marked `deleted_at` (a hard delete would leave them valid on the tablets; the PCs pull the mark), a company with its vehicles and crews of the same MOR, a vehicle's active tags retired REPLACED; a gate-made master keeps its `spbe` (so an unshared crew's name stays hidden from other gates, leak hunt 2026-12-24), and `spbe._tulis` answers a later copy of any deleted master, document or visit `sudah`. A visit is really deleted with its stock, override, nonconformity and barrier rows; its gate events stay, without `visit_id`. `spbe` deletes the gate row with its PCs, its gate data (gate events and failed face scans with their photos included) and the masters its gate made (with their trucks' tags) once its code is typed: the gate events and failed face scans first, in committed rounds (`_kejadian`, after the live-PC refusal), then the rest all or nothing, so a later refusal has lost those only and deleting again goes on; a shared master (`dibagi_mor`) or a company other rows use stays and becomes the MOR's (`tetap` in `rencana_spbe` and `spbe`); refused while one of its Aktif PCs reported within a day (one that never reported counts from `modified`). The pages Data Kendaraan (visits only), Master SPBE and Dokumen SPA/LO draw checkboxes and "Hapus (n)" (`public/js/hapus.js`) only when their method answers `bisa_hapus`; the SPBE form has "Hapus SPBE beserta datanya" (`public/js/spbe.js`). An SPBE **site** (Abel 2026-12-27): `rencana_lokasi(plant_floor)` and `lokasi(plant_floor, yakin)`, the same guard, jenis SPBE only (a BPT is refused), the site's code typed, a new transaction that starts with the Company lock (a site or account another tab committed meanwhile is seen, `_check_paralel`), refused while an account without a scoped role is limited by hand to the site, one of its stations or the PT that goes too (`_dibatasi_tangan`: it would read every site after), or while SPBE Demo's Lokasi SPBE is this site: its gate rows through `spbe`'s own steps, its accounts (`bengkel._akun_bengkel`) switched off with their sessions (never deleted, marked `bpt_nonaktif_bengkel`), its User Permissions and SPBE Dipantau rows, downtime, stations and Plant Floor, then every touched account re-scoped (`peran.sinkron`; one with no company left gets no scope and no Paket Max). Its PT goes too when no other site, ledger row, employee or linked record uses it and it is not the default company, so the name can be registered again; else it stays. With the PT goes the owner-made mark (`bpt_dibuat_pemilik`), so every account that carried it, already disabled or not, also loses its password and OTP enrolment: the owner's credentials must not open it if our team ever revives it. All or nothing but the gate events and failed face scans, which go first (`_kejadian`): any other record pointing at the site makes Frappe refuse. In the lists Daftar SPBE and Gate SPBE the Hapus action runs these (`public/js/hapus_spbe.js`, one row at a time); Frappe's own Delete stopped at the stations and permissions. Check `bpt.hapus._check`; test `node tools/hapus_desk.mjs`.
- **Master SPBE** (`bpt/master_spbe.py`, page `master-spbe`, 2026-12-17): companies, vehicles, crews (a crew belongs to its company, not a truck: any active crew drives any of its company's trucks, Abel 2026-12-17; an old row's `vehicle_id`/`plate` are cleared on its next save) and RFID tags per MOR. Every method `akses.wajib("dokumen_spbe")` (`METODE_FITUR` prefix `bpt.master_spbe.` → `dokumen_spbe`; `akses.HALAMAN_FITUR` `master-spbe` the same switch). Reads by `lingkup_spbe` turned into MORs (`mor_baca`, `peran.mor_lingkup`: Pertamina and System Manager every MOR, a MOR user its own, an SPBE's owner and operator their SPBEs' MORs). Writes (`simpan_perusahaan`, `simpan_kendaraan`, `simpan_awak`, `simpan_paket` (Tambah Data: one company plus up to 50 vehicles and 50 crews in one transaction, the single saves' own checks, all or nothing), `lepas_tag`) only by `boleh_tulis`: System Manager (and Administrator) any MOR, a Pertamina MOR user its own `bpt_mor` alone whatever else it holds (`penulis_mor`); an Admin SPBE (Abel 2026-12-22) creates in its gate's MOR only, each row stamped with its gate (`gerbang_admin`, like a tablet's, `tandai_dibagi` when the gate's `daftar_tablet` is on), edits only a row whose STORED `spbe` is its gate (an edit keeps it), picks only a company its gate's PC may read (`_pt`, `_boleh_baca`), never a tag (`lepas_tag`, `daftar`'s `bisa_tag`); `daftar` gives each row its own `bisa_ubah`; an edit is judged on the STORED row's MOR (`_tersimpan`), a missing and a foreign row get the same "Tidak diizinkan."; refused in mode salinan (`_jaga_mode`); `ignore_permissions` saves after those checks. A company's code is unique per MOR (case-blind), checked only when it is new or changed: tablet-made companies may already share one, and checking an unchanged code left them uneditable, even to deactivate (Abel 2026-12-22). Tags are bound only by the PC's `spbe.daftar_tag` (our team), at most `MAKS_TAG` (2) active per truck (Abel 2026-12-22: either one passes the gate; Tandai hilang/diganti retires one by its row, the other stays); Tag RFID SPBE has System Manager's DocPerm only, and the page never gets a tag's EPC (`daftar` sends the active tags as `<side>: <TID>` joined by ", ", oldest first, side "Sisi Sopir", "Sisi Kenek" or "Sisi belum diisi", "Tanpa TID" for a tag without one; `riwayat_tag` drops `epc` and carries `sisi`). Rows a gate's tablet made (`spbe` set, sent through `spbe.kirim`) show a "Dari tablet" pill: `daftar` turns `spbe` and `seq` into the bool `dari_tablet` and never sends the SPBE's name (2026-12-22); an Admin SPBE's own row has the gate but no `seq`, so no pill (2026-12-27; the copy receives no `seq` and shows it on both). A crew is personal data: an SPBE's owner and operator see another gate's crew only once it is shared (MOR-made, its own gate's, `dibagi_mor`, or the maker's switch on now: `peran.awak_terbagi` in `kondisi_data_spbe`, `awak_boleh` in `boleh_spbe` and `daftar`; leak hunt 2026-12-22), Pertamina, the MOR and System Manager every crew of their MORs. A crew's Face ID status (`wajah_di`, permlevel 1) reaches the page only as `wajah` (`master_spbe._status_wajah`), over the user's own gates for an SPBE role; gate codes never leave the server. Which PCs receive such a row is the device side's rule (`SPBE.daftar_tablet`, same MOR only, `.claude/rules/replikasi.md`, SPBE data). `peran.boot` keeps `master-spbe` in SPBE's sidebar for a user with `dokumen_spbe`. Checks `bpt.master_spbe._check`, `node tools/master_desk.mjs`.
  Bench-only `master_spbe.serahkan(kode, yakin)` hands a MOR's MOR-made rows to one SPBE (its Admin SPBE may then edit them); it marks them shared, so who reads them does not change.
- **CCTV Gate** (`bpt/cctv.py`, page `cctv-gate`, 2026-12-20): an SPBE gate camera live, drivers' faces (UU PDP). Reached from SPBE's sidebar, group Pantau (its own tile until 2026-12-25; `peran._check` asserts Pertamina has the link and an SPBE operator has not). Setelan Akses `cctv`, on by default for Pertamina's three and Pemantau SPBE (patches `akses_cctv`, `akses_pemantau_menu`), switchable for the SPBE roles since 2026-12-31; `METODE_FITUR` prefix `bpt.cctv.` → `cctv` (`jwks` is Guest's, which the switches never judge), `akses.HALAMAN_FITUR` `cctv-gate` the same switch; page roles System Manager, Pertamina, Pertamina MOR in the JSON, the others whose `cctv` is on projected by `akses.terapkan`; `daftar` and `tiket` judge each role that holds the switch by its own scope (`cctv._lingkup_lihat`: Pertamina every SPBE, a MOR user its MOR's, an SPBE role or Pemantau SPBE its own SPBEs', `PERAN_SITUS`), so a mix never borrows a wider one; `cctv` is locked for the BPT owner and operator (`TANPA_CAKUPAN`, "kamera gate hanya ada di SPBE"), so `simpan` refuses it and a stored "on" counts for nothing. Switching it on for an SPBE role also shows it that SPBE's stored gate photos (below). `daftar` leaves out a gate code not `[A-Z0-9-]{1,32}` and a camera not `[a-z0-9_-]{1,32}` (they form the relay path), and gives each listed SPBE its PC SPBE's state `pc: {status, terakhir}` (`cctv._pc`, Abel 2026-12-21: `online` when a Perangkat Lokasi row of jenis SPBE is Aktif and reported within `perangkat.MENIT_BASI`, the Bengkel page's and the alarm's "Tidak lapor" rule; `offline` for any other row but Dicabut; `tidak-ada` with none; `terakhir` the newest report); the page shows "PC SPBE sedang tidak terhubung. Terakhir terhubung …" (or "PC SPBE belum terpasang di SPBE ini.") instead of connecting, asks `daftar` again every 30 s and starts the video once the PC is online (a video still playing is left alone; a stream that fails while the PC is online keeps "Kamera tidak terjangkau" and "Coba lagi"); `tiket` writes its audit line before signing. `peran.boot` keeps `cctv-gate` in Pertamina's SPBE sidebar with `cctv` on; `blokir.HALAMAN_MODE` opens it in sumber and tunggal only (not a Pengguna page: no `HALAMAN_PERAN` row), and the server (`cctv._terbuka`) serves tunggal only on a dev `*.localhost` site, so the demo droplet (tunggal) lists nothing and signs nothing; `pastikan` makes no key on the copy. Boot's `bpt_cctv` (`cctv._terbuka`) tells the page whether a relay URL is set (site config `bpt_cctv_url`, a string; cameras `bpt_cctv_kamera`, `{KODE: [kamera]}`). Signing key `bpt_cctv_kunci` (site config, made once on migrate); a missing or broken key: `jwks` answers no keys, `tiket` refuses, one error line a minute in `bpt.cctv.log`. The page (`public/js/cctv_gate.bundle.js`, hls.js pinned in `package.json`) sends the token as a Bearer header, renews it a minute before expiry and swaps in a second player on the new token (MediaMTX checks a token once per HLS session and ends the session at its exp); a warm-up player that fails is tried again after 10 s while the old one plays; it stops when hidden. Its look (Abel 2026-12-21, Fiori, `fiori_cctv.bundle.css`): the SPBE pick in the header (with one SPBE listed no pick: its camera opens by itself, 2026-12-28), until a pick only a light card with "Pilih SPBE dulu untuk melihat kameranya." (no black stage or toolbar, Abel 2026-12-25), the video full card width (16:9, never taller than the window), the PERTA PAS mark over the stage until the first frame plays, a small "Memperbarui sambungan…" badge while a renewed player warms up, a "Langsung" status while playing, and a "Layar penuh" button (the card goes full screen with its toolbar, so the same button leaves it; iOS: the video's own full screen; a double click toggles it); a dev `*.localhost` site may shorten the token with site config `bpt_cctv_berlaku_uji` (30-600 s, ignored elsewhere); plain states, never a dialog. Checks `bpt.cctv._check`, `bpt.cctv._check_halaman`, `node tools/cctv_desk.mjs`.
  A Kejadian Gate SPBE's `foto_cctv`/`foto_plat`/`photo_note` follow the same rule as the next paragraph (`cctv.FOTO_DT` holds both DocTypes; Setelan Akses `cctv` also projects its level 1 read; `form_muat`/`form_info` and `BerkasKunci` cover both). The page's reads `bpt.kejadian.lewat`/`semua`/`laporan` need `data_kendaraan` in `METODE_FITUR`, `rinci` either `data_kendaraan` or `pantau_spbe` (`terima`, the PC's door, is not listed).
  **Who read a plate** (Claude or the PC's own model) is for our developers only (Abel 2027-01-03): `kejadian._data` stores the neutral
  word of `kejadian.NETRAL` in `data` (`plate_by`, `by`, `camera_by`), which Pertamina and a MOR read raw, and the truth in `plate_reader`,
  permlevel 2, a level no role has; only `rinci` tells it, as `pembaca`, to a System Manager. A new key that names the reader goes
  into `NETRAL`. Everyone sees "dari RFID" or "dari kamera" beside Plat and the camera's own read under Kamera plat (`kejadian_rinci.js`).
  **Failed face scans** (`bpt/wajah_gagal.py`, page `wajah-gagal`, Abel 2026-12-30): photos of whoever failed the face check, taken without consent. Setelan Akses `wajah_gagal` is on by default for Pemantau SPBE alone (its picked SPBEs, Abel 2026-12-31) and OFF for every other role; a System Manager may switch it on for Pertamina and Pertamina MOR (Admin Pertamina follows Pertamina's), and it is locked for every owner, operator and Admin SPBE (`TANPA_CAKUPAN`). Wajah Gagal SPBE has System Manager's DocPerm only (read and report), so no list, link search, report or File route serves another role: they read through `daftar` and `foto` alone, scoped by `_cakupan`, judged per role that holds the switch (Pertamina every SPBE, a MOR user its `bpt_mor`, a Pemantau SPBE its picked ones), and every page read is an audit line. Refused on the copy, not replicated, unknown to the Asisten. Check `bpt.wajah_gagal._check`.
  **Stored gate photos** (2026-12-21, `spbe.unggah_foto`, `replikasi.md` Gate photo door): a visit's `foto_masuk`/`foto_keluar` show the driver's face, so they follow the same rule, `cctv.boleh_lihat(spbe)` (who may watch that SPBE's camera, plus a Pemantau SPBE with `pantau_spbe` for its picked SPBEs even with its `cctv` off: `cctv._lingkup_foto`), not the visit's read: an SPBE's owner and operator read the visit but its photos only with `cctv` switched on for their role. Layers: the two fields are permlevel 1 (Setelan Akses `cctv` projects only `Kunjungan SPBE` level 1 read, never the visits); File `permission_query_conditions` `cctv.kondisi_foto` and `has_permission` `cctv.boleh_foto`; `kunci.BerkasKunci.is_downloadable` asks `boleh_foto` (Frappe's private-file download calls the controller, never the hooks); `spbe.data` blanks both fields for anyone else; `spbe.form_muat`/`form_info` (overrides of `getdoc`/`get_docinfo`) empty a visit's docinfo attachments; `BerkasKunci.create_attachment_record` writes no "Attachment" comment for a Kunjungan SPBE (its realtime carried the URL to the visit's doc room); `blokir.TULIS_TOLAK` refuses `zip_files` (both paths) and `communication.email.make`; the Asisten's `TANPA_FIELD` holds both fields. Check `bpt.spbe._check_foto_lihat`.

## Setelan Akses (`bpt/akses.py`, Abel 2026-11-24)

Which features each role has, switched from Desk (Developer > Akun > Setelan Akses, page `setelan-akses`, System Manager,
modes tunggal and sumber). The roles and packages above are its defaults; a switch never widens whose data a role
reads, but a few give a right beyond the default (`cctv` for the SPBE roles, SPA/LO writes for Pertamina and Admin Pertamina, `otp`). Read this before changing a whitelisted method, a list hook, a role grant in `setup.py` or a `BAWAAN` row.

- **Tables.** `FITUR`: 29 features (the screen's rows, `GRUP` in screen order; `pantau_spbe` since 2026-12-30; `otp` since 2026-12-20; `spbe_live` since 2026-11-30, `cctv` since 2026-12-20, `dokumen_spbe`, `dokumen_spbe_ubah` and `dokumen_spbe_edit` since 2026-12-15/16; since 2026-12-17 `dokumen_spbe` also gates the page `master-spbe` and `data_kendaraan` also reads Mutasi Stok, Ketidaksesuaian and Event Palang SPBE). `ATUR`: the nine roles a System Manager can
  switch (Pertamina, Pertamina MOR, Admin Pertamina, Pemilik BPT, BPT User, Pemilik SPBE, SPBE User, Admin SPBE, Pemantau SPBE). `KUNCI`: four roles
  shown locked, never stored or projected (System Manager all on, Paket Max set in Perusahaan (Paket), PC BPT and Gate SPBE
  all off: their device rights stay `perangkat.METODE_PERAN`). Storage: Single **Setelan Akses** (`terisi`) with child
  **Akses Peran** (`peran`, `fitur`; one row = a feature on for a role). Never a switch: the data boundary (own site, own MOR, own
  companies, `akses.DASAR`), the Developer menu, Administrator, Administrator's and System Manager's OTP, and the copy's.
  `otp` ("Wajib OTP (login cloud)", group Akun, Abel 2026-12-20): off by default in `BAWAAN` and `BAWAAN_ONPREM` but for Pemantau SPBE; on
  for a role, the cloud asks that role's users for the OTP at sign-in (`akun.perlu_otp`, `.claude/rules/replikasi.md`,
  Accounts per mode and 2FA). It gates no DocType, page, report or icon and means nothing in tunggal or on the copy.
  Switching it on ends, at their next request, the sessions of that role's users that were opened by password alone
  (`akun.tolak_sesi`); a user not enrolled yet then needs a fresh temporary password (Reset OTP) to see the QR.
  That reset must come from a manager whose own session passed the OTP: a password-only Admin Pertamina or owner is
  refused a temporary password, an OTP reset or a role/switch-on change of an account that needs the OTP
  (`akun.jaga_otp_pengelola`), so switch `otp` on for the managing role (Admin Pertamina, Pemilik BPT/SPBE) too, or
  let a System Manager do it.
  What users see: the page has two tabs since 2026-12-26: "Per peran" (one role's features as switches, "x dari y
  fitur" beside each role, a line naming what that role can never have and why) and "Semua peran" (the matrix); one save
  bar counts the unsaved changes of both. A locked box shows no tick even with a stored row, and a click on it in the matrix says why (Abel 2026-12-31). `CATATAN` in the bundle says what `login` and `otp` do beside the switch, and
  ticking `otp` for a role shows an orange alert that its
  accounts without an OTP yet need a new temporary password (Reset OTP) to scan the QR (`setelan_akses.bundle.js`);
  the owner's Pengguna screen shows "Tidak wajib" in the OTP column for an account the cloud lets in by password
  (`akun_pemilik.daftar` `otp_wajib` false); the Bengkel page's owner rows carry `wajib_otp`, and its OTP reset note
  promises the QR only when the owner's role needs the OTP.
- **Defaults.** `BAWAAN` is what every role had before plus (2026-11-24) `login` for Pertamina's three while on-prem is pending, Admin
  Pertamina = Pertamina + `pengguna_pertamina`, `data_kendaraan` for the SPBE roles, and (2026-11-30) `spbe_live` for Pertamina's three and the SPBE roles, and (2026-12-07) `pengguna_bengkel` for Pemilik SPBE (patch `akses_pengguna_spbe` adds it once to a stored site), and (2026-12-09) `asisten` and `suara` for the SPBE roles (patch `akses_asisten_spbe`; the Asisten's SPBE topic, Paket Max still needed), and (2026-12-20) `cctv` for Pertamina's three (locked for the BPT owner and operator, off but switchable for the SPBE roles since 2026-12-31), and (2026-12-31) Pemantau SPBE's SPBE menus (patch `akses_pemantau_menu`); `boleh_peran(fitur, roles)` answers the same for a given set of the user's roles (the Asisten's per-side topics); every ATUR role has `unduh` (the SPBE roles too,
  final review I1: list export, DO and stock PDFs were theirs on main; since 2026-12-17 the DO and stock PDFs are moot for them, as they hold no `stok` or `kirim`: `TANPA_CAKUPAN`). `BAWAAN_ONPREM` is `BAWAAN` minus Pertamina's three `login`
  (the rule from before Setelan Akses). `bawaan()` gives `BAWAAN_ONPREM` on a cloud with a copy connected (`ada_salinan()`), else
  `BAWAAN`; an unreadable mode or config counts as connected (fail closed). Rows are read by `baris()`: the stored ones once `terisi`
  (a role with no rows is all off), else `bawaan()`; any error gives `bawaan()`, so boot never fails.
  `pastikan` (in `ensure_setup`) seeds `bawaan()` once and never touches rows a person saved: a site stored before a default changed
  (the SPBE `unduh`, Pertamina's `login`) keeps its rows. Patch `akses_login_pertamina` adds Pertamina's three `login` rows once to a
  stored site, and does nothing on a cloud with a copy connected; patch `akses_spbe_live` adds the `spbe_live` rows once, and patch `akses_asisten_spbe` (2026-12-09) adds `asisten` and `suara`
  for Pemilik SPBE and SPBE User once, and patch `akses_cctv` (2026-12-20) adds the `cctv` rows once to a stored site; other new
  defaults on a stored site are set by hand on the screen.
- **`boleh(fitur, user)`**: the union over the user's own Has Role rows in `ATUR` (never `frappe.get_roles`: Administrator holds
  them all); Administrator and System Manager always, a PC account never. `PERLU_MAX` features (`bpt_live`, `asisten`, `suara`, `beranda`,
  `stasiun`, `stok`, `kirim`) count for a `TERCAKUP` role only with Paket Max (an Admin SPBE never holds it: its `ADMIN_IKUT_PAKET`, `asisten` and `suara`, follow its PT's package); `TANPA_CAKUPAN` features never
  count for that role (stock and DOs for a MOR user: no Company or Warehouse scope, so they would read every company's; and, since a PT may run a BPT and an SPBE (2026-12-17), `stok` and `kirim` for Pemilik SPBE and SPBE User too (`_SPBE_TANPA`, an SPBE has no gudang: with the PT's Company permission they would read the Company-wide stock, DOs and customers; the owner of both kinds keeps them through Pemilik BPT); `alokasi_ubah`
  and `spk_ubah` for every owner and operator role: they never write those; `dokumen_spbe_ubah` and `dokumen_spbe_edit`
  for every role but Pertamina MOR and Admin SPBE, `_HANYA_MOR`: only the SPBE's MOR writes SPA/LO, Abel 2026-12-16). `TERKUNCI_SUMBER`: `alokasi_ubah` and `spk_ubah` cannot be
  turned on for anyone while a copy is connected (the copy owns them and pushes them every minute). `terkunci_peran()` adds, on
  a cloud with a copy connected, `login` for Pertamina's three (`TERKUNCI_SALINAN`, "login di server Pertamina"): the screen locks it,
  `simpan` refuses turning it on (keeping a stored "on" is accepted, it is not enforced), and `akun._tanpa_login` refuses those roles
  at the sign-in, the per-request gate and `cek_user`/`cek_peran_baru` whatever is stored (leak hunt RISK 1). A disabled user may be
  saved on the cloud only when every refused role was held before the save (`cek_user`, RISK 4).
- **Three server layers** (all fail closed by `_lolos`/`_boleh_dt`, which judge a user holding no ATUR role as not Setelan Akses's):
  1. `peran.METODE_FITUR`, checked last in `peran.saring` by `_fitur_metode`: a method (or a prefix ending in ".") to the feature it
     needs (a set: any one; a tuple: every one, e.g. `bpt.asisten.unduh` needs `asisten` and `unduh`), and every route to it (v1, v2,
     `cmd`) because it resolves through `blokir.panggilan`; a report run or export by name through `LAPORAN_FITUR`. A refusal is a
     403 with `akses.TOLAK`. `akses.wajib(fitur)` is the same refusal first in the method itself: `cetak.pdf`, `_banyak` and `laporan`
     (`unduh`), `unduh.buat` (`unduh`, then the screen's own switch in `laporan_layar`; the visit report also holds the gate's typed reasons, BAST/GI and stock totals, which Data Kendaraan does not draw but its roles read by DocPerm; boot `bpt_unduh` only hides the button), `suara` (`suara`), `asisten._penanya` and `unduh` (`asisten`, `unduh`), `dasbor.data` (`dasbor`), `api.twin_snapshot`
     and `peta` (`bpt_live`). The Asisten's `laporan_boleh` offers a report in `LAPORAN_FITUR` only with one of its features on, and
     `suara.sesi`, `alat`, `pilihan` and `pilih` refuse with `suara` off (`akses.wajib("suara")`; `bpt.suara.` needs `asisten` and `suara` in `METODE_FITUR`).
     `bpt.beranda.angka` (Desk home's figures) is not in `METODE_FITUR`: it checks `akses.boleh` per figure inside, so a feature that
     is off shows no figure.
  2. List hooks: `hooks._AKSES` DocTypes carry `akses.kondisi` (`1=0` when every feature that reads the DocType is off) and
     `akses.boleh_doc` after their scope hook. `akses._FITUR_DT` is derived from `DOCTYPE_FITUR` and `JUGA`; keep `hooks._AKSES` in
     step (`_check` asserts it). `DASAR` DocTypes are never gated. Paket Max's own DocPerms (a KUNCI role, never projected) would
     keep a switched-off Max feature open, which is why this layer exists. Its write rows too (`setup.TULIS`): `boleh_doc`
     judges every ptype, so `stasiun` off refuses a station status change and `kirim` off a DO create, submit or cancel
     (no separate write switch). Restart `bench start` after editing the hooks.
  3. `akses.pangkas`, called from `peran.boot` in its own try: the screens of a feature that is off leave the user's boot (pages,
     reports, the Beranda workspace, sidebar links and a sidebar left empty, desktop icons, `bpt_asisten`, and since 2026-12-01 the
     DocTypes every feature of which is off from the user's `can_*` lists: Paket Max's own DocPerm kept Stock Entry in `can_read`
     with `stok` off, so its typed list URL opened blank; `blokir.bundle.js` `dtAsing` sends a list or tree of a DocType outside
     `can_read` to the Desk home). Navigation only; with an error boot falls back to `BAWAAN`.
- **Desk's own tables.** `akses.terapkan` (last in `ensure_setup`, after migrate synced the JSON roles back, and on every `simpan`)
  makes the DocPerm (Custom DocPerm where Desk needs one), Page, Report and Desktop Icon roles of the nine ATUR roles what the
  switches say (`DOCTYPE_FITUR`, `DASAR`, `HALAMAN_FITUR`, `LAPORAN_FITUR`, `IKON_FITUR`): DB rows only, idempotent, rights per
  (DocType, permlevel) unioned over a role's features, a row without `read` is no row. `stasiun` projects Workstation level 0
  `read export` and level 1 `read`: every field but `status` is permlevel 1 (`setup._kunci_stasiun`), and without that row the
  station fields read empty. Admin Pertamina projects only its own screen
  (`HANYA`: it also holds Pertamina). `simpan` clears the affected users' boot and ends the sessions of users that lost `login` (judged
  per side by `akun._tanpa_login`, not by the union, so a user holding Pertamina and Pemilik BPT is signed out when Pertamina's `login` goes).
- **`daftar`/`simpan`** (`_jaga`: modes tunggal and sumber; Administrator or a System Manager by its own Has Role rows; `simpan` POST, rate
  limited 10 per 5 minutes): the posted `{peran: [fitur]}` is checked whole (a role outside ATUR or a feature outside FITUR refuses all of
  it), a locked feature cannot be turned on, one audit line per save in `bpt.akun.log` (what turned on and off per role, never a value).
- **Checks.** `bpt.akses._check` (rolled back; tables, `baris`/`boleh`, `terapkan` against the baseline, `simpan`, the gates as
  seed_demo's users), `node tools/developer_desk.mjs` for the screen. Run `leak-hunter` after touching it.
