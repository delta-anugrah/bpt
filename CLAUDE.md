# CLAUDE.md

BPT = Bengkel Pemeliharaan Tabung, the LPG 3 kg cylinder retest workshop. This repo is the `bpt` Frappe app: the BPT records
plus **BPT Live**, a 3D digital twin of a BPT, built for the PERTA PAS pitch to Pertamina. Every figure is sample data (DATA CONTOH).
It runs on a clean AutoERP (our ERPNext fork, branch `main`) in its own bench and site.

## Where things are

| Path | What |
|---|---|
| `~/Desktop/bpt` | This repo, the app code. Commit here. |
| `~/Desktop/bpt-bench` | The bench that runs it (not a git repo). Frappe `develop` 2231252; `apps/erpnext` → `~/Desktop/autoerp-main`, `apps/bpt` → this repo. Site `bpt.localhost` at http://bpt.localhost:8001 (socketio 9001, redis 11001/13001). |
| `~/Desktop/autoerp-main` | Detached worktree of AutoERP `main`; shares its git database with `~/Desktop/autoerp`. Read it, never edit it. |
| `~/Desktop/MotionClone/bpt-live/` | The standalone demo `index.html` (one file, three@0.160.0 from the CDN) and the pitch videos. |
| `~/Desktop/MotionClone/spbe-live/` | SPBE Live, a second standalone twin: the LPG filling plant, built on BPT Live's framework (copied, not shared). Standalone only; not in Desk. |
| `~/Desktop/MotionClone/pertamina-live/` | Pertamina's view: a map of Jawa Barat with two BPTs (PT Sumedang Indah, PT Ciayumajakuning Gas, both DATA CONTOH) and a CoC-style cloud zoom between them. It never edits `bpt-live/index.html`: each BPT is a srcdoc copy with text replacements on `<head>`, `const PLANT = {…};`, `<title>`, `let seed = N;` and `renderer.setAnimationLoop(() => {`, plus a hook that needs `camera`, `controls`, `flyTo`, `fly`, `CENTER`, `SITE_OFF`, `resize`, `bpt.done/afkir` and `.tools`. Needs http: `python3 -m http.server 8766` in `MotionClone`, then `/pertamina-live/`. Outlines © OpenStreetMap contributors (ODbL) via geoBoundaries. Standalone only. |
| MariaDB 12.2.2 | 127.0.0.1:3307 via `/tmp/mariadb.sock`. Port 3306 on this Mac is an unrelated Oracle MySQL. |

## Rules

- **Pertamina's Panduan BPT 2025 is the standard** (Jesse 2026-10-20) for process order, station names, numbers, PPE
  and signage. Reference: `~/Desktop/MotionClone/_library/pertamina/STANDARD.md` (citations `§x.y p.N`, N = PDF page;
  the scanned PDF and page renders sit beside it). The 18-station layout on the twin's building is
  `~/Desktop/MotionClone/bpt-overhaul/research/standard_relayout.md`. When a fact isn't in either, open the page
  render; don't guess.

- **Never mix BPT with Palm Mill (sawit).** Someone else owns sawit. Don't touch `~/Desktop/frappe-bench`, `~/Desktop/autoerp`
  (branch `feat/palm-mill-module`), the sites `pks.localhost` and `autoerp.localhost`, or the crontab.
- BPT code goes only in this repo. Extend ERPNext through hooks, `bpt_` custom fields (`bpt/setup.py`) and our own DocTypes.
- No `developer_mode` on bpt.localhost; it would export ERPNext JSON into the `autoerp-main` worktree. DocType and workspace
  JSON is therefore edited by hand: bump `modified` on every edit, or migrate skips it.
- Jesse runs anything that asks for the MariaDB root password (`bench new-site`, `drop-site`) himself, in his own terminal.
- Indonesian UI only, no `__()`. Keep the twin's process story; fix bugs and wrong numbers only.

## Commands

From `~/Desktop/bpt-bench`:

```bash
bench start                                               # long-running; Jesse keeps it in a terminal tab. Restart it after
                                                          # editing hooks.py: its workers keep the old hooks in memory and
                                                          # can write them back into the cache, which silently drops
                                                          # peran.saring and the permission overrides. Then clear-cache.
                                                          # Never delete a hooked function before that: the cached hooks
                                                          # still call it and every request answers 500
bench --site bpt.localhost migrate
bench build --app bpt                                     # utils.assets_segar (before_request) re-reads the bundle
                                                          # list when assets.json changes; before it, Desk linked
                                                          # deleted CSS for up to 10 minutes after every build
bench --site bpt.localhost execute bpt.setup.seed_demo    # sample BPTs (setup.SITUS); seeds only a BPT with no records
bench --site bpt.localhost browse --user Administrator    # logged-in browser (other users need developer_mode: tools/masuk.sh)
bench --site bpt.localhost execute bpt.peran._check       # each role sees only its BPTs (lists, reports, APIs); rolled back
bench --site bpt.localhost execute bpt.asisten._check     # Asisten BPT's read-only locks; no API call
bench --site bpt.localhost execute bpt.pengiriman._check  # DO per tabung, downtime log, stock closing; rolled back
bench --site bpt.localhost execute bpt.blokir._check      # unused modules unreachable; no writes
bench --site bpt.localhost execute bpt.cetak._check       # PDFs: the fetcher's limits, form, bulk and report PDFs
bench --site bpt.localhost execute bpt.setup._check_seed  # §7 sample trails; no writes
```

From this repo: `python3 -m bpt.rbs` self-checks the RBS rules.

## App map

- `bpt/hooks.py`:
  - `after_install` and `after_migrate` → `setup.ensure_setup`.
  - `before_request` and `before_job` → `utils.relax_snapshot_isolation`. MariaDB 11.6+ raises error 1020, which Frappe shows as "Deadlock Occurred".
  - Workstation and Plant Floor `doc_events` publish the realtime event `bpt_twin`.
  - Delivery Note `doc_events` → `pengiriman`; `doctype_js` adds the DO button; daily `stok.tutup_kemarin`.
- `bpt/setup.py`:
  - `ensure_setup` adds the custom fields, the Workstation Types Otomatis/Manual and the role permissions: BPT User and
    Pemilik BPT read (plus report on the stock views), Pertamina reads operations only (`BACA_PERTAMINA`). It sets up
    every BPT company's gudang and turns its accounting off, then runs `peran.sinkron`.
  - **Only BPT is used.** No buying, selling, accounting, taxes or HR. ERPNext stays installed (a DO still needs
    Customer, Company, Price List) but out of reach, for everyone including Administrator:
    - `_sembunyikan_ikon` gives every non-bpt Desktop Icon `roles` = System Manager (server-side for non-admins) and
      `hidden` = 1 (Administrator), except `IKON`. Desktop: BPT, Manufacturing, Stock (also for BPT User), System,
      Users. It cuts the Manufacturing and Stock sidebars down to `SIDEBAR` (Workstation, Plant Floor, Downtime;
      Stock Entry, DO, stock reports, Item, Warehouse). It also deletes Desktop Layouts. It re-applies on every migrate.
    - **`bpt/blokir.py`** makes everything else unreachable, in three layers:
      - **Data.** Blocked doctypes get `restrict_to_domain` = the inactive Domain "BPT Nonaktif". That drops them from
        every boot list (search bar, New, link "create", Connections, notifications). Blocked reports get `disabled`.
      - **Gate.** `tolak` in `before_request` answers 403 to Desk views and writes of a blocked doctype, report, page or
        workspace. `getdoctype`, link search and `get_value` stay open, because ERPNext forms need them.
      - **Client.** `blokir.bundle.js` shows "not found" for blocked routes and never adds a button or menu item named
        after one. `boot` prunes the boot lists. `boot` must never fail: an error there takes Desk down for everyone.
      - What's blocked is computed on every migrate from `MODUL`, the hidden sidebars and `ADMIN` (Frappe admin tools
        outside any sidebar), minus `BOLEH`. To keep something reachable, add it to `BOLEH`, `LAPORAN_BOLEH` or
        `HALAMAN_BOLEH`.
      - Both gates (`blokir.tolak`, `peran.saring`) judge a request by `blokir.panggilan`, which resolves it the way
        Frappe will run it: `cmd` first, then Frappe's own API URL map (v1 drops anything after a `/` in a method name,
        v2 turns `/method/<doctype>/<method>` into the controller's module), and a method an override points to counts
        as the one it overrides (calling `bpt.peran.laporan` directly is `query_report.run`). A method is judged by
        where its function is defined (`blokir.kanonik`), so its aliases are the same method (`frappe.client.search_widget`
        is `frappe.desk.search.search_widget`); an alias of an overridden method would run the original without our
        checks, so it is refused. The mapper (`PERANTARA`) calls the method named in the request: that one is judged
        too. Never match paths or names by hand again: the sweeps of 2026-10-21 found trailing slashes, v2 doctype
        routes, direct override calls, 246 aliases and the mapper slipping past.
      - It refuses the Desk views, prints, exports and writes of blocked things, and every method that lives under a
        blocked doctype, page or report (`…doctype.kanban_board.…`, `…page.sales_funnel.…`), except `METODE_BOLEH`
        (what kept screens call; add to it when a crawl shows a kept screen getting "Modul ini tidak dipakai").
        `TULIS_TOLAK` (new number cards, saved reports, list settings) and `frappe.automation.*` are refused outright.
        It compares names case-insensitively and judges Desk records by what they stand for (Workspace, Workspace
        Sidebar, Report, Number Card, a print's `doc`, the docs in a bulk request's body). `WEB_TOLAK`: ERPNext's
        portal lists and the website pages (/orders, /support, /contact, /about, /me, …) answer 403 for everyone.
      - The client hides the Kanban and Dashboard views, Warehouse's and Company's Tree views (one gudang, one company),
        and the list/report menu items of blocked tools (Import, Export, List Settings, Save As, Apply Assignment
        Rule, …), and the search bar and full search offer no blocked screen: options are filtered by the same route
        check, plus "New <blocked>" and hidden icons.
      - **No error dialog on a kept screen, ever** (Jesse 2026-10-21). What would show one is removed instead:
        - filters (report and list) on a doctype the user can't read aren't shown, and a link search on one answers an
          empty list (`blokir.cari_tautan`, override of `search_link`, with exactly its signature: Frappe passes an
          override every request argument its signature names);
        - links to a screen the user can't open (a timeline change's Version, another user's record) are plain text;
        - create_menu dropdowns (sidebar header, Desktop avatar) drop Session Defaults, Reset/Edit Layout and, for
          non-System-Managers, System Health; Frappe's `has_role` answers false, not undefined, so role-gated menu
          items (a report's Edit, User Permissions) really hide; read-only roles get no bulk Edit/Assign/Tag;
        - a route Frappe would hand to a Page the user doesn't have (a typed /desk/company for Pertamina) and every
          blocked route show "not found"; refused website pages answer Frappe's 404 page, not a 403 with a traceback;
        - the System and Users sidebars are only for System Managers; Show Links filters blocked and LAYAR doctypes
          before querying; a form's Connections drop LAYAR doctypes; exports offer no "Export in Background".
        Check after a change: a browser crawl of every kept list, report and form per role, typing into every filter
        and clicking every editable link field, must show no dialog and no 4xx/5xx.
      - `LAYAR`: Frappe infrastructure behind the kept forms (File, ToDo, Comment, Version, Tag, Letter Head, …) has
        no screens (list, form, print, calendar), but its data and methods stay, so timelines, attachments,
        assignments and the navigation history keep working. `reportview.get_list` is a data read, not a screen:
        every list's Saved Filters menu reads List Filter through it, and a workspace chart Dashboard Settings.
      - Charts are dropped from kept workspaces (`rapikan_form`; Users had "Login"): a chart loads a Dashboard Chart,
        which stays blocked.
      - "Show Links" goes through `blokir.terhubung` (`override_whitelisted_methods`). Email from forms is off
        (`frappe.model.can_email`), because Email Account is blocked. Portal web forms of blocked doctypes are
        unpublished, and the "BPT Nonaktif" domain is never left ticked in Domain Settings.
      - Console/API reads (`frappe.client.get_list`, `get_value`, link search) stay open on purpose: ERPNext's own
        forms use them.
      - Every PDF goes through WeasyPrint, `bpt/cetak.py` (overrides of `download_pdf`, `download_multi_pdf`, its
        `_async` "Background Print", `report_to_pdf` and `is_wkhtmltopdf_valid`). wkhtmltopdf isn't installed, and
        Frappe's Chrome generator shares one browser in the web process: a dead request left every later PDF an empty
        reply (sweep 2026-10-21), bulk print crashed on the merge, and each job left a Chrome running. It renders
        Frappe's own print HTML and reads only data: URIs and this site's /assets and public /files, from disk (a
        report's HTML comes from the browser). Background Print is built in the request and its link comes back in a
        dialog (the realtime notice needs socket.io). Self-check: `bench --site bpt.localhost execute bpt.cetak._check`.
      - A DO prints as "Surat Jalan BPT" (`bpt/templates/surat_jalan.html`, installed by `setup._cetak`, the DO's
        default format): its cylinders 90 to a page in blocks (72 under the header), because WeasyPrint re-lays out a
        table it splits across pages (one 1,100-row table took a minute; now ~14 pages in seconds); every page's top
        margin reads "<DO> · Halaman n dari N". ERPNext's money columns are print_hide, report_hide and off the list
        (`setup.CETAK_SEMBUNYI`), its DN formats and sample letterheads (they print `doc.company`) disabled, no Report
        pre-fills a letterhead ("Gadgets International"), the print
        font Inter (Frappe's "Default" stack has a stray quote). Print Settings' repeat header/footer is off.
      - `rapikan_form` hides the parts of kept forms that belong to blocked modules (`SEMBUNYI`, Property Setters).
        It limits Stock Entry to Receipt/Issue/Transfer (`public/js/stock_entry.js`) and turns off auto-indent and
        two Notification rules.
      - Escape hatch for maintenance: `bench --site bpt.localhost set-config -p bpt_buka_semua 1` plus a migrate lifts all
        of it. Remove the key and migrate to block again. Self-check: `bench --site bpt.localhost execute bpt.blokir._check`.
    - Perpetual inventory is off, so stock posts no GL.
    - Everything BPT uses sits in the BPT sidebar (Produksi, Mesin, Persediaan, Pengiriman). Frappe keeps that
      sidebar while the target is in it; a direct URL to a stock doctype shows ERPNext's Stock sidebar.
      Manufacturing and Stock use the BPT sidebar's names and icons (`LABEL`, `IKON_MENU`; keep them in step with
      `workspace_sidebar/bpt.json`). Frappe's `set_sidebar_for_page` jumped to the first sidebar for Tree views
      (Gudang), so `brand.bundle.js` keeps the current one when it lists the route.
    - Downtime Entry `operator` (Employee) is optional and hidden. Operators are only counted
      (`bpt_jumlah_operator`, `bpt_operator_keliling`), never named.
  - `seed_demo` creates every BPT in `SITUS` (company, Plant Floor with MOR and map coordinates, 18 Workstations,
    about 7 days of retests, bulk-inserted, each BPT a share `bagian` of the daily volume, stock and DOs) and the demo
    users.
- `bpt/peran.py`: who sees which BPT (Jesse 2026-10-20). Roles:
  - **Pertamina** reads every BPT, operations only (retests, cylinders, stations, downtime, BPT Live, Asisten); no stock,
    DOs or customers.
  - **Pertamina MOR** reads the same for one of Pertamina's 8 regions (`MOR`): `User.bpt_mor` names the region,
    `Plant Floor.bpt_mor` each BPT's; `atur_mor` writes Plant Floor and Workstation permissions for that MOR's BPTs.
  - **Pemilik BPT** (owner) reads all of its company's BPTs, like BPT User.
  - **BPT User** (operator) reads one BPT.
  - Scope is native User Permissions that only `peran.atur` writes: Company, the company's root Warehouse, its BPT
    Plant Floor(s) and their Workstations. Frappe filters on a doc's own Link fields only, so all four are needed (Retest
    Tabung and Tabung LPG link a Plant Floor, Downtime Entry a Workstation, the stock reports a Warehouse).
    `sinkron` re-derives them on migrate, on a new or moved Workstation/Plant Floor, and when a Company permission is
    added in Desk (doc_events → `peran.ubah`). Pertamina has none.
  - A BPT User or Pemilik BPT with no Company permission, or a Pertamina MOR user with no BPT permission, sees every
    BPT (Frappe's default); `_check` fails on one.
  - Demo users (no passwords; open BPT Live as one with `tools/masuk.sh <email>`, since `bench browse --user` needs
    developer_mode): `pertamina@contoh.test`,
    `mor3@contoh.test` (MOR 3), `pemilik@sumedang.test`, `operator@sumedang.test`, `pemilik@mebidangro.test`,
    `operator@mebidangro.test`.
  - One BPT per company: `stok.tutup_hari`'s closed-day check and the gudang are per company.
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
- `bpt/rbs.py`: weight rules ported from `~/Desktop/gtm-os/lib/lpg/retest.py` (target 5,000 g; 50 g plates, at most 4;
  pass at 4,950–5,050 g), everything else from the standard: leak 8 kg/cm², valve 12, uji tekan 18,6 kg/cm² for 30 s
  with ≤ 10 % expansion, plate ≥ 1,905 mm, paint ≥ 40 µm, torque 11 Nm, stamp +5 years. Afkir at the first failed
  check in §7 order: Bocor (4), Pengembangan (8), Tebal Plat (10), Berat (12). Job class R1–R4 (`TANPA`: R1 isn't
  blasted, R2 skips uji tekan and stamping; no R4 without an annealing zone).
- `bpt/api.py`: `default_plant_floor`, `twin_snapshot(plant_floor)`, `find(q)`.
- `bpt/stok.py`: stock at zero value (`allow_zero_valuation_rate`). Item `TBG-3KG`, consumables, spare parts.
  - **One BPT, one gudang** ("Gudang BPT - SMD", Jesse 2026-10-20). `ensure_masters` deletes every other warehouse
    without stock ledger (ERPNext's defaults). Stock Settings has no site-wide default gudang: it pointed every company at
    one BPT's, and other companies' users couldn't read Stock Settings (a Link outside their User Permissions). Stock only says how many cylinders are on site; passed, afkir or
    shipped is the Tabung LPG status. Stock Entry offers only Receipt and Issue. Gudang opens as a list
    (`default_view` Property Setter, `public/js/warehouse_list.js` hides the root folder).
  - `tutup_hari(plant_floor, tanggal)` posts one day once (`Stock Entry.bpt_tanggal`) from its Retest Tabung records:
    the day's cylinders received, consumables issued (`PEMAKAIAN`, sample rates). The scheduler closes yesterday;
    today stays open.
  - A spare-part Material Issue names its machine in `Stock Entry.bpt_workstation`.
- `bpt/pengiriman.py`: DO per tabung.
  - Delivery Note `bpt_tabung` (child **Tabung Dikirim**) must match the TBG-3KG qty, ship from the gudang, and every
    cylinder must be Siap Kirim.
  - Submit → Tabung `Beredar` + `do_terakhir`, DO Completed (nothing to bill). Cancel → back to Siap Kirim.
  - Tabung status: Siap Kirim (passed, `RetestTabung.after_insert`) → Beredar (shipped); Afkir.
- Downtime (`utils.catat_downtime`): a Workstation going into Problem or Maintenance stamps `bpt_mati_sejak`. Leaving it
  files a Downtime Entry. The twin shows the same status as down.
- **Whitelabel "PERTA PAS"** (PT Perta Solusi Energi), no Frappe/ERPNext/AutoERP names or logos in the UI:
  - `setup._ensure_brand` (every migrate) sets Website, Navbar and System Settings, hides Help → About and Frappe
    Support, turns off the "Sent via" email footer, and adds `id` Translation rows for labels that name Frappe/AutoERP.
  - `bpt/translations/id.csv`: Indonesian for Frappe strings its own `id` file leaves English or translates
    literally (menus, theme dialog, list/report menus, login, 403/404). bpt loads last, so its rows win; a row with a
    third column only matches calls with that context. Needs `bench clear-cache`. `brand.bahasa_tamu`
    (`before_request`) gives guests the site language instead of their browser's.
  - `bpt/brand.py`: `extend_bootinfo` (sidebar titles and logo) and `welcome_email`. `public/js/brand.bundle.js` drops
    About/Frappe Support from every menu (the Desktop page hard-codes them) and the docs help links, and makes
    `frappe.utils.get_desktop_icon` look in bpt first: `public/icons/desktop_icons/{solid,subtle}/<label>.svg` are
    zinc tiles with Lucide glyphs replacing Frappe/ERPNext's blue ones; Manufacturing, Stock, System and Users are PERTA blue like BPT.
    `python3 tools/desktop_icons.py` regenerates them (`BLUE` picks the blue ones); new files need `bench clear-cache`.
    Tile URLs end in `?v=` + the icons' newest mtime (`bpt_ikon_versi` in boot), because `/assets` is cached for 12 h.
  - Logos: `public/images/perta-pas-mark.svg` (the P; Desk, favicon, splash) and `perta-pas-logo.svg` (P + PAS, black
    letters, light surfaces only: login, website, email). Don't set `app_logo_url` in hooks: with three apps,
    `get_app_logo()` falls back to Frappe's logo.
  - Theme: `public/css/bpt_theme.bundle.css`, shadcn/ui zinc colours, radius and shadows on Frappe's CSS variables only,
    for Desk and /login, light and dark. Its selectors are stronger than Frappe's on purpose (login.bundle.css loads
    after it). Fields are white with an inset 1px ring (`--bpt-input-bg`), grid cells keep Frappe's look. The twin
    keeps its own palette.
  - Asisten's panel CSS follows shadcn's chat components (Message, Bubble, Marker, InputGroup) on `:host`
    variables mapped to the Desk tokens; new panel styling should use those variables, never fixed colours.
- **Asisten BPT**: a read-only Claude assistant (chat + voice, Indonesian), behind a floating button on every Desk page.
  Alt+J (Option+J on a Mac, labelled "⌥+J" like Desk's shortcut list) asks by voice with the chat closed (a pill beside the button shows what's heard); the chat opens with the answer.
  Voice input: Chrome, or Safari with Siri or Dictation on (Safari sends no "end" after an error, and may never mark a result
  final; the panel handles both). Firefox has none yet.
  - `bpt/asisten.py` holds the tools, the tool loop (`tanya`, POST, BPT User, Pemilik BPT or Pertamina) and `_check`.
    The context message names the BPTs the asker may see; `ringkasan_bpt` without a plant summarises each of them,
    and `kendali_twin` takes an optional `bpt`, which makes BPT Live switch to that BPT. `public/js/asisten.bundle.js`
    holds the panel, loaded through `app_include_js`.
  - It must never be able to write. Four locks keep it that way: it only has read tools, it reads as the asking user
    (`get_list`, `get_doc` + `check_permission`), a module allow-list (BPT, Manufacturing, Stock) also covers
    dotted fields, and each tool runs in `read_only()` (MariaDB `START TRANSACTION READ ONLY`). Keep all four.
  - Never pass model input to Frappe as a field expression or a function dict: the dict path injects SQL
    (`frappe/database/query.py`, EXTRACT). Aggregates come from an enum.
  - The key lives in site config, set by Jesse: `bench --site bpt.localhost set-config anthropic_api_key …`. Questions
    and the rows it reads go to Anthropic. Calls are logged to the `bpt.asisten` log file. The model is Claude Haiku
    5.5 (`MODEL`), Jesse's choice. Users only ever see a generic error; the log holds the real cause.
  - Reports: the `buat_laporan` tool, `isi()` and the `unduh` endpoint in `asisten.py`; the renderers are in
    `bpt/laporan.py` (Excel via openpyxl, PDF via WeasyPrint, PowerPoint via python-pptx, SVG charts for the chat and
    the PDF).
    - Claude only describes the sections; the server runs each query, so every number in a file comes from the
      database. Claude's answer becomes the summary.
    - Files are built in memory and downloaded; nothing is saved. `unduh` re-checks the spec, which comes back from
      the browser.
    - The cover (who, when, DATA CONTOH) is filled by the server. Excel strings are forced to `data_type "s"`, and
      PowerPoint chart categories starting with `=` or `{` get a `'`, so no formula runs. WeasyPrint only fetches
      `data:` URLs.
  - Camera: the `kendali_twin` tool (station 1–N, N = the BPT's Workstations; zoom in or out, home, top view) writes
    nothing; for a station it returns the Workstation's name, read as the asker, which the model must use (it used to
    name stations from memory). It hands up to 5 moves to the panel, which opens BPT Live if needed and calls
    `bpt.live.twin.perintah()` once per move.
- DocTypes in `bpt/bpt/doctype/`, ported from `~/Desktop/gtm-os` (`lpg_02_schema.py`, `rbs_01_build.py`, `rbs_03_jejak.py`):
  - **Tabung LPG**.
  - **Retest Tabung**, named `RTB-.#######`. The controller derives status, plates and lane; `after_insert` updates the Tabung and publishes.
  - **Jejak Proses Tabung**, a child table of steps 1–18 (§7; a job class skips some, `rbs.TANPA`).
- Plant Floor and Workstation:
  - A factory is a Plant Floor; a station is a Workstation (`bpt_stasiun` 1–18).
  - Never set a Workstation `disabled`: ERPNext's status broadcast crashes on it. Use the status Off, Problem or Maintenance instead.
- Page `bpt_live` (`/desk/bpt-live`) → `public/js/bpt_live.bundle.js` → `public/js/bpt_live/twin.js`. The page calls
  `doc_subscribe` twice, 1.1 s apart, because subscribes are throttled.
- Navigation:
  - `desktop_icon/bpt.json` and `workspace_sidebar/bpt.json`. BPT Live is first in the sidebar because the icon opens the first item.
  - Workspace `bpt` and 3 number cards.
  - Keep those folders JSON-only; migrate parses every file in them.
- Every Select gets a leading blank option; otherwise a new doc gets the first option server-side.

## The twin

`twin.js` is generated. `python3 tools/port_twin.py` ports the standalone demo into it, adding the Shadow DOM, data mode
(from `twin_snapshot`), escaping, a per-BPT sim `seed`, `onPeta` (three wheel notches past the zoom-out limit, as in
`MotionClone/pertamina-live`) and, in data mode, a name board drawn with the BPT's own name and area (`board_bpt.png` is
painted for SMD). The twin's textures are copied into `public/images/`; copy them again when the standalone's change.
Make changes in the standalone and re-port; a hand edit to `twin.js` is lost on the next port.

**PT Sumedang Indah keeps the 14-station twin (Jesse 2026-10-21).** `twin14.js` is generated by `python3
tools/port_twin14.py` from `tools/bpt_live_14.html`, the standalone as it was before the 18-station overhaul. That script is
port_twin.py with only the 18-station substitutions put back to their 14-station form, so it keeps the mount API,
`perintah`, `seed`, `onPeta` and the Desk layout. `bpt_live.bundle.js` mounts it for the BPT codes in `TWIN_14` (SMD) and
`twin.js` for every other BPT. When Sumedang moves to 18 stations, delete `twin14.js`, `port_twin14.py`,
`bpt_live_14.html` and `TWIN_14`.

`port_twin.py` also writes the mount API: `update`, `pause`, `resume`, `dispose`, and `perintah({aksi, stasiun, kali})`.
`perintah` is the camera control Asisten BPT uses; it reuses the twin's own `select` and `flyTo` and the button
handlers. `bpt.live.mount` registers the last mounted twin as `bpt.live.twin` (twintest relies on that).

**Several BPTs (`bpt.live.halaman` in `bpt_live.bundle.js`, the map in `bpt_live/peta.js`).** The page shows every
BPT the user may read (`api.peta`). With 2 or more and no `route_options.plant_floor` it opens on a three.js map of
Indonesia: every province coloured by its MOR, a sea card per MOR (colour edge, BPTs and totals, a leader line to the
region) and the network total; no pins at this level (about 600 BPTs would bury the map). Tapping a MOR (card or region,
or zooming in) flies the camera into it: other regions mute, a Pertamina-blue lollipop pin with its code appears at each
of its BPTs (`bpt_lintang`/`bpt_bujur`) with its card; Beranda or scrolling out flies back. Tapping a pin or card dives into that BPT through the PERTA PAS mark
(the view zooms and blurs into white, the mark breathes while it loads, then the mark and the white fade out together
as the BPT sharpens); Beranda (from a twin or a MOR straight to the home level, Indonesia or a MOR user's region; from there to the Desk home, `frappe.set_route()`) is its own component in the controller's overlay: a house card at the
top-left, the height of the headers, on the map and on a twin. The twin gets no `onBack` (so no ← of its own), and the
controller adds `.top{left:78px}` to its shadow root on mount so its header bar starts beside Beranda; the map's
header sits beside it too and copies that bar (card, height, red-to-blue rule, code tag box, yellow DATA CONTOH). A "Peta" pill at the bottom (2+ BPTs;
or scrolling out past the limit) comes back out over its MOR and pulls back to Indonesia. A Pertamina MOR
user (`api.peta` → `mor`) starts in its MOR and can't leave it. One twin at a
time: the old one is disposed before the next mounts, so there are at most two WebGL contexts (map + twin). The
twin's own intro is the dive. `bpt.live.twin` is then a proxy that queues Asisten's moves and switches BPT for a
move with `bpt`. Each BPT's sim seed comes from its name (`bpt_live.bundle.js`). Province outlines © OpenStreetMap contributors (ODbL)
via geoBoundaries, credited on the map.

In Desk, Asisten BPT's chat sits bottom-right. Above 760 px wide, `port_twin.py` mirrors the twin's layout (side
panel, zoom tools and table on the left, KPIs on the right) and biases the camera centre left (`CENTER`). The
standalone demo and its films keep the original layout. Also Desk-only: the station table's name column wraps
(Panduan 2025's long names), a wheel over a station pin is passed to the canvas (pins take pointer events), the KPIs
start right of the zoom tools (fewer at 761–1000 and 1101–1160 px), and on phones the overview (`ikhtisar`) frames
the whole plant and the site sheet starts folded to its heading.

Desk caches page scripts (`bpt_live.js`) in the browser's localStorage until `bench clear-cache`, and a hard reload
doesn't clear them. Bundles are hashed and reload fresh. So hooks other code depends on go in a bundle, never in the
page script. The page script resets `frappe.route_options` to `{}`, never `null`: Frappe's sidebar reads
`route_options.sidebar` on every route change.

Jesse's layout rules:
- **Sites and stations.** Eight sample BPTs, one per Pertamina MOR and one company each (`setup.SITUS`): MOR 1 PT
  Mebidangro Gas (MBD), 2 PT Patungraya Gas (PTR), 3 PT Sumedang Indah (SMD, the original), 4 PT Kedungsepur Gas (KDS),
  5 PT Gerbangkertosusila Gas (GKS), 6 PT Mahakam Gas (MHK), 7 PT Mamminasata Gas (MMS), 8 PT Ambon Manise Gas (AMB).
  The 18 stations of Panduan BPT 2025 §7 (`setup.STATIONS`) on the twin's existing building (`standard_relayout.md`):
  1 Membongkar dan Memuat Tabung, 2 Seleksi, 3 Evakuasi Gas, 4 Leakage Test, 5 Pelepasan Valve, 6 Test Valve Awal
  (bench, off the line), 7 Perbaikan Handguard dan Footring, 8 Uji Tekan (CAM 1), 9 Sandblasting, 10 Tebal Plat,
  11 Bagian Dalam, 12 Penimbangan (PERTA PAS, CAM 2), 13 Plat Balancer (gudang las), 14 Stamping, 15 Pengecatan dan
  Penyablonan, 16 Pasangan Valve, 17 Leakage Test Akhir, 18 Penimbangan Akhir · Uji Kualitas Cat.
- **Conveyors and rejects.** Straight conveyors with 90° corners, as short as possible: line A (1–12, through the blast),
  from the PAS the OK lane (stamping, then the paint chain) and the spine south to PLAT and AFKIR, the overhead paint
  chain, then line F (16–18) to the keluar dock. Rejects leave at the uji tekan (8) and the PAS (12), each on its own
  short lane into one afkir cage. The cage never sits on a conveyor.
- **Operators.** 17, never identified, all counted at their stations (`ST.ops` = `setup.STATIONS`). One troli operator
  (counted at station 13) does one loop: PLAT lane end → gudang las → welded cylinders onto the OK lane → back.
  `bpt_operator_keliling` is 0.
- **Display.** Auto stations are green `#7ef09b`, manual stations yellow `#ffd23f`. Pin labels start collapsed.
  There is no tracked-cylinder card.
- **What is real.** The cylinders on the conveyors are simulated. Plant, stations, status and daily totals come from records.

## Tools (`tools/`)

All of these use the Playwright Chromium in `~/Library/Caches/ms-playwright/chromium-1228`.

- `node probe.mjs [minutes]`: a headless sim run of the standalone on a fake clock. Reports errors, flow, queues, rejects and collisions.
- `node probe2.mjs`: checks hand-off jumps, counts along the line and truck loading.
- `node pertamina_probe.mjs`: the Pertamina view: both BPT copies load with their own identity, the hidden one is paused,
  Peta button → map → BPT 2 → scroll-out → map → tap base 1, and the map total equals the sum of the cards. Stills to `out/pertamina_*.jpg`.
- `node spbe_probe.mjs [minutes]`: the same kind of run for SPBE Live, plus picking. It checks spacing, conservation (every
  cylinder accounted for), the reject lanes, trucks against each other and the deck, and writes stills to `out/spbe_*.jpg`.
- `node stills.mjs [prefix]`: close-up stills into `tools/out/`.
- `node rec.mjs [t]`: the frames for the 43 s voiceover film, or one still at t seconds. The ffmpeg line that adds the voiceover is in its header.
- `node twintest.mjs`: tests the built bundle outside Frappe (data mode, escaping, CSS isolation, pause/resume/dispose,
  `perintah` camera commands). Run `bench build --app bpt` first.
- `node asisten_desk.mjs`: Asisten BPT end to end in real Desk; needs `bench start` and costs a few Haiku calls.
  - It logs in the way `bench browse` does, with a throwaway session it deletes at the end.
  - It checks that "tunjukkan stasiun 5" from a list page opens BPT Live on Cek Berat, and that a report's PDF
    downloads through `unduh`.
  - Set `USER_UJI=operator@sumedang.test` to run it as a plain BPT User.
- `node petatest.mjs`: tests the built BPT Live map/switcher outside Frappe with stubs (Indonesia → MOR → BPT → Peta →
  Indonesia, a MOR user kept in its MOR, Asisten moves with `bpt`, one BPT → no map, at most 2 WebGL canvases, the transition
  end open). Run `bench build --app bpt` first.
- `node peta_desk.mjs`: the roles in real Desk (needs `bench start`, no API calls): Pertamina from Indonesia through MOR 1
  into PT Mebidangro Gas and back, stock/DOs refused; `mor3` only MOR 3; Pemilik MBD straight into its BPT; Operator
  SMD; then every path the leak hunt found, replayed over HTTP as Pemilik SMD and Pertamina. Stills to
  `out/peta_desk_*.jpg`.
- `node asistentest.mjs`: tests the built Asisten panel outside Frappe with stubs (role gate, CSS and key isolation, history,
  errors, faked voice in and out, mute, BPT Live placement, phone width). Run `bench build --app bpt` first.
- `node desk_crawl.mjs [user ...]`: every screen each role can reach in real Desk (needs `bench start`; read-only): every
  sidebar item, Saved Filters, the filter popover, the report view, the first record (every tab, its PDF), the new
  form where the user may create (never saved), every report and its PDF, Pencarian and Pemberitahuan. Fails on any
  API error, error dialog or alert, JS error, server traceback or new Error Log row; the list is in
  `out/desk_crawl.json`. Don't edit `.py` files while it runs: the dev server restarts and drops its requests.
- `python3 port_twin.py`: see "The twin" above.

## Status (2026-10-16; delete when done)

0. **Switch to Panduan BPT 2025 (Jesse approved the twin 2026-10-20).** Code, port (`twintest` passes), CLAUDE.md
   and the removal of `kembar_*`/`hapus_bpt` are done; backup `20261020_220215-bpt_localhost-database.sql.gz`.
   Left: the site still holds the 14-station records. Wipe them with `/private/tmp/claude-501/-Users-jesse-Desktop-bpt/1f940983-8da0-40d6-80f4-6118b83ed01a/scratchpad/wipe18.py` (every BPT's
   DATA CONTOH retests, cylinders, trails, stock, DOs, downtime and the 112 old Workstations; sets
   `bpt_operator_keliling` 0), then `migrate`, `seed_demo`, every `_check` (incl. `peran._check`),
   `node tools/peta_desk.mjs`, `node tools/asisten_desk.mjs` (its station question was written for 14 stations) and
   a look at BPT Live, a Retest Tabung and the Jejak Proses.

1. **Jesse:**
   - Done 2026-10-16: site created, setup wizard completed, `seed_demo` run, migrate and build clean.
   - Add `127.0.0.1 bpt.localhost` to `/etc/hosts` (sudo). Node can't resolve `*.localhost` on macOS, so socket.io's
     auth fetch fails ("Unauthorized: TypeError: fetch failed") and the twin gets no live updates.
   - Done 2026-10-16: the Asisten BPT key, a workspace-scoped key, is in site config. Set a spend limit on that
     workspace in the Anthropic Console if you haven't.
2. **Then:**
   - Playwright checks in Desk:
     - the BPT icon opens BPT Live;
     - renaming a Workstation, or setting it to Problem, updates the twin live;
     - the KPIs equal the Retest Tabung counts;
     - leaving and coming back 5 times keeps one WebGL context;
     - no CSS bleeds into Desk;
     - `git -C ~/Desktop/autoerp-main status` stays clean.
   - Asisten BPT:
     - Done 2026-10-16: `_check`, including the reports, passes; real questions and a real report work on Haiku 5.5,
       with the prompt cache reading.
     - Jesse opens a downloaded `.pptx` in PowerPoint or Keynote to confirm the pie colours. macOS Quick Look draws pies
       in one colour.
     - Done 2026-10-16: `tools/asisten_desk.mjs` passes as Administrator and as `operator@sumedang.test`.
     - Jesse tests voice by hand in Chrome.
3. **Optional:**
   - Re-render both videos; they show the twin from before the audit fixes.
   - Replace the `autoerp-main` worktree with an independent clone of `main`.
   - Push this repo, only when asked.

History: the approved plan is `~/.claude/plans/https-www-youtube-com-watch-v-cv5rsflfps-unified-waterfall.md`.
