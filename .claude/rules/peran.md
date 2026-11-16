---
paths:
  - "bpt/**/*.py"
  - "bpt/bpt/doctype/**/*.json"
  - "bpt/public/js/**"
  - "tools/peta_desk.mjs"
  - "tools/desk_crawl.mjs"
  - "tools/masuk.sh"
---

# Who sees which BPT: scope and hardening (`bpt/peran.py`)

The roles are in CLAUDE.md (App map, `bpt/peran.py`). Before you change a whitelisted method, an override, a
report, a print or a permission, read this, then run `peran._check`, `blokir._check` and the `leak-hunter` agent
on the diff.

- Scope is native User Permissions that only `peran` writes (`atur`, and `atur_mor` for a MOR, both through
  `_tulis`; `pengguna.sesudah` calls `atur` and `_tulis`, never writes a permission itself): Company, the company's root Warehouse, its BPT
  Plant Floor(s) and their Workstations. Frappe filters on a doc's own Link fields only, so all four are needed (Retest
  Tabung and Tabung LPG link a Plant Floor, Downtime Entry a Workstation, the stock reports a Warehouse).
  `sinkron` re-derives them on migrate, on a new or moved Workstation/Plant Floor, when a Company or Plant Floor
  permission is added or edited in Desk (User Permission `on_update`; an edit that moves the row re-scopes the old user
  too), and when a company's package (`Company.bpt_paket`) changes, which also gives or takes Paket Max
  (doc_events → `peran.ubah`, which also gives a new or moved BPT its Alokasi row: `alokasi.sinkron`; a change of
  `Plant Floor.bpt_nonaktif` alone runs only `alokasi.sinkron`, for the row's `nonaktif` mark, no re-scope;
  `peran._cek_nonaktif` replays it with `api.peta` and Rekap Harian's Status). Paket Max
  needs at least one BPT, owners included: without Workstation permissions its downtime list would be every BPT's.
  Pertamina has none.
- Mesin BPT (a BPT machine's Website User, token only, no Desk, no scope: its BPT is `User.bpt_mesin_bpt`) is not a
  reading role: `.claude/rules/replikasi.md`, Machine ingestion. The retests it stores are scoped like any other
  (by `plant_floor`); the end-to-end test (`tools/e2e_salinan.sh` check 8) shows the copy receives them.
- Who creates owners and machines (Bengkel Baru, Abel 2026-11-06): on the cloud our team, from the Bengkel page
  (`bpt/bengkel.py`, System Manager or Administrator by its own Has Role rows, mode sumber only; `bengkel.md`): first
  the bengkel (Company and BPT), then one enabled owner per bengkel (exactly Pemilik BPT, scope from `peran.atur`, Paket
  Max by the package) and its machines. Owners create their operators on their own screen (`akun_pemilik`). `make
  setup-cloud`'s owners CSV (`pasang.cloud`) and `seed_demo` are the only other paths, besides mode tunggal's User
  form (`bpt/pengguna.py`, Abel 2026-11-09): a System Manager picks one role of Pertamina, Pertamina MOR, Pemilik BPT,
  BPT User, System Manager, plus Company (and BPT, or MOR); the scope comes from `atur`/`atur_mor`. Its fields
  (`bpt_peran`, `bpt_mor`, `bpt_perusahaan`, `bpt_bpt`, `bpt_sandi`, `bpt_sandi_ulang`) are permlevel 1 and `pengguna._aktif` checks
  System Manager again; Paket Max, Mesin BPT and Admin Pertamina are never chosen there, and an account already
  holding Mesin BPT or Admin Pertamina is refused; `pengguna.sebelum` acts only when `bpt_peran`, `bpt_perusahaan`,
  `bpt_bpt` or `bpt_mor` changed in that save (a stale stored choice, e.g. scope moved by User Permissions, must not
  come back on a list toggle or an `add_roles` save, leak hunt 2026-11-09); `bpt_sandi` (must equal `bpt_sandi_ulang`) feeds
  `new_password` and is never stored; Administrator, Guest and every mode but tunggal are skipped. A deactivated bengkel
  (`Plant Floor.bpt_nonaktif`, `bengkel.aktifkan`) keeps its scope rows, but its owner, operators and machines are
  disabled (marked `User.bpt_nonaktif_bengkel`; reactivation brings back only the marked owners and machines) and
  refused at sign-in and per request (`akun.bengkel_nonaktif`).
- Roles per mode (Task 9, `replikasi/akun.py`): on the cloud (`sumber`) no user may hold Pertamina, Pertamina MOR or
  Admin Pertamina, and on the copy (`salinan`) none may hold Pemilik BPT, BPT User, Paket Max or Mesin BPT: not saved,
  not signed in, an open session ended. `peran.atur` leaves the Paket Max of such a user alone (migrate must not fail). Tunggal
  has no limit.
- Owner writes (cloud only, spec §7.2 B, `replikasi/akun_pemilik.py`, `.claude/rules/replikasi.md`): a Pemilik BPT is the one scoped role that writes accounts, through the Pengguna screen's four methods and nowhere else (no User write by Desk permission). It may create and change only operators of its own company (BPT User, plus Paket Max by the package): `kelola` judges the target from its own Has Role and User Permission rows, and a refused one is the generic "Tidak diizinkan.". A created account is marked `User.bpt_dibuat_pemilik` (the field keeps `ignore_user_permissions`: without it Frappe's new User form filled it with the creator's default company and marked every Desk-made account; patch `tanda_pemilik_salah` cleared the marks on accounts whose `owner` is Administrator or a System Manager and not a Pemilik BPT; an owner-made mark stays even if its owner was deleted or demoted, else H1 would come back, demo and leak hunt 2026-11-09) and stays that company's operator (`akun.cek_user`, `cek_peran_baru` and `peran.atur` refuse another role or company, `peran.jaga_izin` refuses a permission outside the company, inserted or edited). Process note (leak hunt N3): an existing unmarked operator that an owner can manage (`kelola`) is just as owner-controlled, since the owner could have reset its 2FA and set its password; to make such an account an owner, System Manager or Pertamina user, treat it as a fresh account: `akun.reset_otp` it (new OTP and temporary password handed over by our team) or create a new one. Scope comes only from `peran.atur`; it needs exactly one Company permission and the BPTs' Plant Floor permissions. Per-owner limits: 10 new accounts and 10 temporary passwords or 2FA resets per hour.
- Admin Pertamina (Task 10, `replikasi/akun.py`) also holds Pertamina, so it reads every BPT like Pertamina (not scoped to one); on the Pengguna screen it manages
  Pertamina, Pertamina MOR and Admin Pertamina accounts on the copy only (`.claude/rules/replikasi.md`); `simpan_user` clears a user's
  `peran._tulis` scope when it leaves Pertamina MOR, and `peran.ubah` writes the MOR's scope on save.
- A BPT User, Pemilik BPT or Paket Max holder with no Company or no Plant Floor permission (an owner too: onboarded
  before its BPT exists, or its only BPT moved away; Retest Tabung and Tabung LPG link only a Plant Floor), or a
  Pertamina MOR user with no BPT permission, would see every BPT (Frappe's default), so `saring` refuses them outright
  (fail closed); `_check` fails on one.
- `pengiriman.isi`/`validate` only list and ship cylinders last retested at the DO company's BPTs.
- Hardening from a tenant leak hunt (2026-10-20), for everyone but Administrator and System Manager:
  - `peran.saring` (before_request) strips `ignore_user_permissions` (reportview, link search), a link search's
    custom `query` (ERPNext's run raw SQL) and a report's `user`. It holds a report's company/warehouse filter to
    the user's own (stock reports have no Company column, so Frappe's row filter lets other companies through) and
    refuses ERPNext portal pages, prints of records the user can't read, and doc methods without write permission.
  - Overrides: `query_report.run` (Downtime Analysis' chart rebuilt from the user's own rows), and ERPNext's
    unchecked `get_stock_summary`, `get_bin_details`, `get_workstations` (`stasiun_lantai`: an unsaved Plant Floor
    form's `new-plant-floor-…` name answers an empty board, not a 404 dialog; found by the cloud crawl as a System
    Manager, 2026-11-06). `has_website_permission` for Delivery Note
    follows Desk permission (ERPNext's allows any DO of a readable customer, and the sample customer is shared).
  - Tabung LPG `do_terakhir` is permlevel 1 (read only by Paket Max and System Manager: not Pertamina, not the Pro
    package); Asisten refuses a Link column to a doctype the asker
    can't read.
  - Second round, after the MOR role (2026-10-20): only the `erpnext.*` methods in `peran.ERPNEXT_BOLEH` (what BPT's
    screens call, crawled per role) are allowed, because many ERPNext stock helpers have no permission check;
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
    runs with read (`BACA_SAJA`), so its form opens for read-only roles. Owners and operators on Max print their own DOs (Delivery Note is in `BACA`).
    A report call with no top-level `report_name` (export_query's `form_params`) is a 403, not Frappe's 500.
  - Accepted, low: every Desk user can list User and Item names (Frappe's Desk User select), and Connections counts
    on the shared Item/Customer count every company. The User list is "not found" for non-System-Managers (search bar
    too); only their own User form opens.
  - A permission check that may say no without throwing goes through `peran.boleh`: `frappe.has_permission` with a
    doc shows the user Frappe's reason in a dialog even when nobody throws (permissions.py asks again for the
    doctype with print_logs on).
  - **`saring`'s hardening only covers cookie-session requests.** `before_request` runs inside `init_request`, before
    `validate_auth` turns an API key or OAuth bearer into a user, so a token request is still Guest when `saring` runs
    and `_bebas` lets it through: saring's extra hardening is skipped for token/bearer callers (native User Permissions
    still filter lists, and `blokir.tolak` never looks at the user, so the module block still applies). `bpt/replikasi/auth.py`
    `saring_token` (an `auth_hook`, runs after the user is set) closes this by refusing token auth for everyone but
    Administrator/System Manager, who are outside the scope anyway, in standalone (tunggal) only; on the cloud (sumber)
    for everyone but the replication user and machine accounts, Administrator and System Manager included (audit
    `tolak:token-sumber`, OAuth bearer included: the cloud wants every Desk user's OTP, ruling R3); on the copy (or an
    unknown mode) for everyone, Administrator included, since a token skips the copy's 2FA. The replication user (role `Replikasi BPT`)
    may use a token too, but only for `replikasi.sumber.METODE`, only in mode sumber; any other request of it,
    cookie session included, is refused (layer 4b). A machine account (role `Mesin BPT`, `bpt/mesin.py`) likewise
    may call only `bpt.mesin.kirim`, by its own token, in tunggal or sumber (`auth._saring_mesin`). The OAuth provider that could mint such a bearer is off: `setup` sets `enable_dynamic_client_registration`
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
  - `peran.boot` sets `bpt_mode`, `bpt_hanya_baca` and `bpt_asisten` first, for every user, in a try block that never fails (its error log is guarded too; on failure no Asisten).
    The rest of boot (the `_bebas` check, roles, the sidebar pruning, the `:Company` filter through `boleh`) is in a second try.
    Its first step, before the `_bebas` return: `SIDEBAR_ADMIN` (`Company`, the BPT sidebar's "Perusahaan (Paket)", and `Mesin Demo`, the demo switch, `bpt/mesin_demo.py`) leaves the
    BPT sidebar for everyone but `_bebas` users (owners read Company, `BACA_PRO`), and for everyone, Administrator included,
    when `mode() != "tunggal"` (the cloud sets the package on the Bengkel page, `bengkel.ubah_paket`; the copy has no package).
    An item of another shape is left in place, so an admin's Desk never falls to `_boot_tertutup` over it. `peran._check`
    asserts it (owner and operator never, Administrator in tunggal only, not in sumber, salinan or a typo'd mode; the
    owner's Company list holds its own company, read only; Pertamina and MOR read no Company). In that try,
    on any exception `_boot_tertutup` drops the BPT, Manufacturing and Stock sidebars and every `:Company` doc (fail closed),
    with a guarded error log; a BPT sidebar without `items` is tolerated. `peran._check` asserts a missing `items`, an item of
    another shape and a failing Company permission check.
  - Private Files on a scoped record (leak hunt 2026-11-15, the station 12 camera's `foto_kamera`): Frappe's File list
    condition checks only that the user reads the attached DOCTYPE, so owners listed every BPT's camera photos by
    `frappe.client.get_list("File")`. `hooks.py` `permission_query_conditions` File → `kamera.kondisi_file` (a list with
    `spk.kondisi_berkas`, each ANDed with Frappe's own) keeps a Retest Tabung attachment only when its retest is in the
    user's own Retest Tabung list; a user without Retest Tabung read (Guest, a PC account) lists none, and Administrator
    and System Manager get no extra condition. The image itself (`/private/files/...`) already follows the retest's
    read; exception, Mesin Demo (Abel 2026-11-16): `kamera.pinjam_foto` attaches one file to many sample retests (a File
    row each, `db_insert`), and Frappe lets anyone who reads one of them download the URL. Accepted: sample BPTs in mode
    tunggal only; `kamera.terima`'s photos stay one file per retest. Restart `bench start` after editing `hooks.py`.
    `kamera._check` replays it with two operators.
  - Alokasi Tabung's scope is two hooks of its own (`hooks.py`: `permission_query_conditions` → `alokasi.kondisi`,
    `has_permission` → `alokasi.boleh`): Frappe's User Permission filter lets a row with an empty `plant_floor`
    through, and Pertamina's registered BPTs have none, so without them owners and operators would list those rows.
    Pertamina reads and writes every row, a MOR user its MOR's, an owner or operator reads its own BPT's row only
    (`alokasi._lingkup`). On the cloud (mode sumber) nobody writes the figures: the copy pushes them (`replikasi.md`, Alokasi push). After editing `hooks.py` restart `bench start` (stale workers drop them). `peran._check`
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
    in one save, and make a row public only when no other row shares its file; Administrator, System Managers and
    `frappe.flags.bpt_replikasi` pass. `spk.jaga_berkas` (File doc_events, `BerkasKunci.on_trash`): no new File, nor a
    `file_url`/`is_private` change, on an SPK's URL or content, System Managers included; a saved SPK's PDF is never
    changed or deleted; on the cloud no File attached to an SPK without the flag. `peran.saring` filters
    `get_open_count`'s `items` through `_hitung_boleh` (the client's list or the form dashboard's own, minus DocTypes the
    user may not read): an operator learned its BPT's SPK count from the Alokasi form. `spk.ikut_alokasi` (end of
    `alokasi.sinkron`, Alokasi Tabung `on_update`) keeps every SPK's `plant_floor` and `mor` equal to its Alokasi row's
    (one SQL update, `modified` bumped so the push sends it), so the scope follows a moved BPT. Restart `bench start`
    after editing `hooks.py`. Checks: `bpt.spk._check`, `node tools/spk_desk.mjs`.
  - A child row is judged by its parent (leak hunt 2026-11-14). Frappe's `has_child_permission` reads `parent_doc`,
    which a row loaded on its own lacked, so `frappe.client.get` of another BPT's Jejak Proses Tabung or another
    company's Tabung Dikirim passed on the parent DocType's read alone; both controllers' `load_from_db` now set it
    (`utils.muat_induk`). For every other child table (ERPNext's Delivery Note Item, Packed Item, Stock Entry
    Detail, ...) and for a name passed as `doc` (Frappe turns it into a `_dict`, whose missing `parent_doc` is None,
    so `frappe.client.has_permission`/`frappe.realtime.has_permission` were an oracle), `saring` refuses a request
    whose candidate DocType (`doctype`, or any `doc`'s, as `get_docinfo` judges `doc`) is a table (`frappe.is_table`)
    on the single-record doors `ANAK_METODE` (`frappe.client.get`, `has_permission`, `get_doc_permissions`,
    `load.getdoc`, `get_docinfo`, `realtime.has_permission`) and `ANAK_API` (v1 `/api/resource/<child>/<name>`, v2
    `/api/v2/document/<child>/<name>` and `/copy`), for every user but `_bebas` ones. Desk reads child rows only
    through the parent form, and lists with `parent=` stay open. The print doors too: `saring`'s print block refuses
    any table DocType a print request names (`_dt_cetak`: `doctype`, `doc`, a JSON doc's `doctype` and every key of
    download_multi_pdf's `{doctype: [names]}`; `/printview` answers Frappe's 404 page, the methods `TOLAK`), and
    `cetak._bukan_anak` refuses a table in `cetak.pdf` and `_banyak` as a second layer (a Paket Max owner printed
    another company's Delivery Note Item). `peran._cek_anak` replays it.
