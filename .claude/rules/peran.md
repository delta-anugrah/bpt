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
  ada BPT yang bisa Anda lihat." as another company's BPT; SPBE Live is Phase 3), `alokasi.sinkron`,
  `stok.tutup_kemarin`, `bpt_dari` (`pengiriman`), the Asisten's lists (`isi`, `kendali_twin` and its `bpt` argument,
  `tanya`), Laporan's and Dasbor's `plant_floor` link search (`get_query` on `bpt_jenis`; an SPBE typed in gives the
  empty state), `setup._isi_kunci` (an SPBE's "Uji Kebocoran" would get the BPT's `leak` key; an SPBE's stations get
  `setup.KUNCI_SPBE` at seed) and `setup._siapkan_perusahaan`'s gudang. Pertamina's Plant Floor read covers SPBE
  sites too, while no BPT screen shows them; `_check` replays both.
- **The SPBE roles (Jesse 2026-10-30).** Pemilik SPBE and SPBE User (`PERAN_SPBE`) are an SPBE's owner and operator,
  scoped like a BPT's: `ensure_setup` creates them and gives them `BACA_PRO` (Plant Floor, Company), Paket Max adds
  `BACA`, and their sidebar is SPBE's. They get no Retest Tabung, Tabung LPG, Laporan, Alokasi, Dasbor, BPT Live or
  Asisten. Scope checks use `TERCAKUP` (all four owner and operator roles); BPT screens need a BPT role (`PERAN_BPT`:
  Pemilik BPT, BPT User, Pertamina, Pertamina MOR): `peran.boot`, `alokasi._lingkup`, `asisten._penanya`.
- `peran.boot` and the sidebars: Frappe lists a module's sidebar for anyone reading one doctype in it, and a page opens
  in the first sidebar that lists it (Plant Floor's form opened in a one-item Manufacturing sidebar). So without Max
  `boot` drops Manufacturing and Stock, and BPT's for Pro owners and operators (Pertamina keeps BPT Live alone). Paket Max
  alone is no BPT's: `boot` drops BPT's icon, sidebar, BPT Live (`page_info`) and Beranda workspace for a user with no
  BPT role, and "spbe" for anyone with no SPBE role, Pertamina included (its SPBE Live comes in Phase 3).
- Scope is native User Permissions that only `peran` writes (`atur`, and `atur_mor` for a MOR, both through
  `_tulis`): Company, the company's root Warehouse, its sites' Plant Floors (`LOKASI`) and their Workstations. Frappe
  filters on a doc's own Link fields only, so all four are needed (Retest Tabung and Tabung LPG link a Plant Floor,
  Downtime Entry a Workstation, the stock reports a Warehouse). Pertamina has none. `atur_mor` covers every site of
  the MOR.
- **Downtime Entry by site (Jesse 2026-10-30).** Through its Workstation alone, a Max user whose site has no station
  yet (no Workstation permission) read every company's downtime. `Downtime Entry.bpt_plant_floor` (Lokasi: `fetch_from`
  the workstation, so `utils.catat_downtime`'s insert fills it; `ensure_setup` backfills older rows) is scoped by the
  hooks `peran.kondisi_downtime` (permission_query_conditions) and `boleh_downtime` (has_permission), from the user's
  Plant Floor permissions (`_situs_saya`; fail closed: a scoped user with none reads none, `1=0`). The field is
  `ignore_user_permissions=1`, not a User Permission link: Frappe's report row filter ORs a doctype's permission
  doctypes (`query_report.has_match`) and Downtime Analysis has no Plant Floor column, so the link let every row through.
- **Several companies per owner (Jesse 2026-10-30).** An owner usually runs a BPT and an SPBE as two PTs and reads the
  union of their scopes. `atur(user, company | [companies], plant_floor=None)` adds an owner's existing Company
  permissions to the given companies, so a one-company call (`seed_demo`, `deploy/droplet/akun_demo.py`, the CLI) never
  drops the other PT; an operator gets the given site(s), else every site of its companies. It throws if a company
  doesn't exist, writes everything in one `_tulis`, and gives Paket Max if any of the companies isn't Pro (one tier
  per owner). `_tulis` takes an ordered list and keeps exactly one `is_default` each for Company and Plant Floor:
  the current apply-to-all one if it stays, else the first (Frappe refuses a second; a row Desk limited to one doctype
  never becomes it, which broke migrate). One site per company still holds.
- `TERCAKUP` (`PEMILIK`, `OPERATOR`, `PEMILIK_SPBE`, `OPERATOR_SPBE`) are the roles `atur` scopes; `PEMILIK_SEMUA`
  (`PEMILIK`, `PEMILIK_SPBE`) are the owners, whose existing companies `atur` keeps and whom `sinkron` scopes to the
  union (an operator keeps its site(s)). `sinkron` calls `atur`
  once per user over all its Company permissions and skips a user with no `TERCAKUP` role (a Company permission alone
  made anyone Paket Max), and takes Paket Max from such a user (`_paket`: its owner or operator role was taken away).
- `sinkron` re-derives the scope on migrate and through doc_events → `peran.ubah` (which also gives a new or moved BPT
  its Alokasi row: `alokasi.sinkron`):
  - a Company User Permission added, edited or removed in Desk (`on_update` and `after_delete`; an edit also
    re-scopes the row's old user). The last one removed wipes the scope of a user peran scopes (a `TERCAKUP` or Max
    role, not a Pertamina MOR user); anyone else's hand-set restrictions stay;
  - a User saved with a `TERCAKUP`, Max or Pertamina MOR role, or a MOR, so "the permission, then the role" works;
  - a Workstation inserted (`flags.in_insert`: `utils.catat_downtime`'s `db_set` hid a new station from
    `has_value_changed`) or moved; a Plant Floor inserted or its company, code, `bpt_jenis` or MOR changed; a
    Company's package.
  `ubah` reloads the doc that fired it when `sinkron` saved it again (Desk's next save was "modified after you have
  opened it"). After editing these hooks, restart `bench start` (CLAUDE.md, Commands).
- Fail closed: a `TERCAKUP` or Max holder needs both a Company and a Plant Floor permission (a Company permission
  alone, say of a company with no site yet, filters no Plant Floor link, so every retest shows); a Pertamina MOR user
  with none of those roles needs a Plant Floor. Anyone short of that would see every BPT (Frappe's default), so
  `saring` refuses them outright (`_tanpa_cakupan_saya`), `tanpa_cakupan` lists them and `_check` fails on one.
- `_filter_laporan`: a stock report with no company gets the user's default company (refusing an owner of several PTs
  was an error dialog); another company is still refused.
- `peran._check` replays the owner side (`_cek_spbe`) on a throwaway SPBE, "PT Uji SPBE (cek)" (UJS) with a "Tangki
  LPG": an owner of two PTs (the union, one default each, a second `sinkron` changes nothing), `after_delete`, an
  edited permission, the tier, Pertamina, Alokasi, `_isi_kunci`, `_siapkan_perusahaan` and ERPNext's default
  warehouses. Then `_cek_spbe_contoh` (the seeded TPM, skipped with a note when unseeded: its owner reads both PTs and
  BPT screens SMD only, its Max operator its 8 stations and nothing of BPT's, Laporan and BPT Live refuse an SPBE, an
  MBD owner and Pertamina get no SPBE sidebar or icon), `_cek_spbe_kosong` (a Max operator whose site has no station
  yet: Downtime by site, lists, Downtime Analysis and its export, then its first station's downtime), `_cek_dua_pemilik`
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
    unchecked `get_stock_summary`, `get_bin_details`, `get_workstations`. `has_website_permission` for Delivery Note
    follows Desk permission (ERPNext's allows any DO of a readable customer, and the sample customer is shared).
  - Tabung LPG `do_terakhir` is permlevel 1 (not Pertamina); Asisten refuses a Link column to a doctype the asker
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
    runs with read (`BACA_SAJA`), so its form opens for read-only roles. Owners and operators print their own DOs.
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
    Administrator/System Manager, who are outside the scope anyway (the hybrid branch later allows the replication
    user). The OAuth provider that could mint such a bearer is off: `setup` sets `enable_dynamic_client_registration`
    = 0 and `blokir` refuses `frappe.integrations.oauth2.*` (not `oauth2_logins`, the SSO consumer). Self-check:
    `bpt.replikasi.auth._check` (real HTTP, not a direct hook call). Design:
    `docs/superpowers/specs/2026-10-23-bpt-onprem-cloud-design.md` §15 items 9-10.
  - **Owner-to-Pertamina stored XSS.** BPT Live draws a station's or BPT's name into `innerHTML`, and some `twin.js`
    sinks don't escape it (`.claude/rules/twin.md`). So `utils.nama_aman` refuses `< > " ' & \`` in Workstation,
    Plant Floor and Workstation Type names, on both `validate` and `before_rename` (Frappe's own `validate_name`
    blocks only `< >`). Don't remove it; names stored before it aren't re-checked. Self-check: `bpt.utils._check`.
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
    - `DILARANG` refuses `make_prepared_report` besides `frappe.desk.treeview.*`: a background report runs as the user
      with no hold on its filters, every company's stock and downtime in a file the user may download. `LAPORAN` lost
      `background_enqueue_run`, which doesn't exist in this Frappe.
    - `_filter_laporan` empties Downtime Analysis (its range starts after any) for a user with no Workstation
      permission, which also covers `export_query` (it runs Frappe's report, not `laporan`).
    - Tabung LPG's Paket Max level-0 row is select-only (modified 2026-10-30): Frappe needs a level-0 row beside the
      level-1 `do_terakhir`, and `read` let an SPBE-only Max user read the doctype.
    - BPT Live's page roles and the BPT workspace still list Paket Max. For an SPBE-only user the "not found" is
      client-side (`peran.boot` drops `page_info["bpt-live"]` and the BPT workspace); the data stays behind
      `twin_snapshot`'s refusal.
