---
paths:
  - "bpt/blokir.py"
  - "bpt/setup.py"
  - "bpt/hooks.py"
  - "bpt/public/js/**"
  - "bpt/workspace_sidebar/**"
  - "bpt/desktop_icon/**"
  - "bpt/bpt/workspace/**"
  - "tools/desk_crawl.mjs"
  - "bpt/akses.py"
  - "bpt/bpt/page/setelan_akses/**"
  - "bpt/kunci_api.py"
  - "bpt/bpt/page/kunci_api/**"
  - "bpt/uji_model.py"
  - "bpt/bpt/page/uji_model/**"
---

# Only BPT is used: `setup._sembunyikan_ikon` and `bpt/blokir.py`

No buying, selling, accounting, taxes or HR. ERPNext stays installed (a DO still needs Customer, Company, Price
List) but out of reach, for everyone including Administrator. To make something reachable or blocked, follow the
`/blokir-access` skill. PDFs and the Surat Jalan: `cetak.md`.

- `_sembunyikan_ikon` gives every non-bpt Desktop Icon `roles` = System Manager (server-side for non-admins) and
  `hidden` = 1 (Administrator), except `IKON`. Desktop, in order (`idx` in bpt's own `desktop_icon/*.json`, then
  `setup.URUTAN`): BPT 0 (Max beside a BPT role, and Pertamina), SPBE 1 (Pemilik SPBE, SPBE User; since 2026-11-30 also
  Pertamina and Pertamina MOR, and since 2026-12-25 an Admin SPBE: Setelan Akses `spbe`, `spbe_live`, `dokumen_spbe`, `cctv`, `data_kendaraan` or `wajah_gagal`, `akses.IKON_FITUR`; since 2026-12-30 also a Pemantau SPBE, since 2026-12-31 with the whole sidebar like an SPBE's owner (`peran.PERAN_SPBE_SIDEBAR`); the one SPBE tile, below), Laporan 2,
  Alokasi 3 (BPT owners, operators and Pertamina), Pengguna 4, Manufacturing 5 and Stock 6 (shown as Stasiun and
  Persediaan; Paket Max only), and Developer 10 (bpt's own, System
  Manager only: our team's tools by mode, below). Their sidebars (BPT, SPBE, Laporan,
  Alokasi, Pengguna, Developer, Manufacturing, Stock) are in `blokir.SIDEBAR_TETAP`; Frappe's System and Users are too, so their
  screens stay open, but their tiles are hidden and `_pangkas` drops both sidebars for everyone (2026-12-26).
  It cuts the Manufacturing and Stock sidebars down to `SIDEBAR` (labels in `setup.LABEL`: Workstation, Plant Floor, Downtime; Stock Entry,
  DO, Pelanggan (Customer, missing from ERPNext's Stock sidebar: `setup.TAMBAH_SIDEBAR`, Abel 2026-12-09), stock reports, Item, Warehouse). It also deletes Desktop Layouts. It re-applies on every migrate. Never put a "/" in the name of an icon or sidebar: migrate's orphan cleanup deletes it.
- **SPBE's sidebar (Jesse 2026-10-30)** (`workspace_sidebar/spbe.json`, in groups since 2026-12-25, when the four tiles Laporan SPBE, Dokumen SPA LO, Data Kendaraan and CCTV Gate were merged into SPBE's: Pantau: SPBE Live, CCTV Gate, Kunjungan Truk, Kejadian Gate, Wajah Gagal, Laporan SPBE, Pantau SPBE (2026-12-30, for a Pemantau SPBE); Dokumen: Dokumen SPA/LO; Data Master: Transportir & Agen, Kendaraan, AMT; Lokasi: Daftar SPBE, Gate SPBE, Daftar Stasiun, Stasiun Berhenti (Plant Floor; the gate DocType "SPBE"; Workstation; Downtime Entry). The three Data Master items are the page `master-spbe`, each a Page link with `route_options` `{"tab": ...}` (one page several times in a sidebar: Frappe marks the active item by path only (the last link won, so the highlight jumped to AMT), so `brand.bundle.js` patches `Sidebar.is_route_in_sidebar` to prefer the link on the same path whose `?query` matches the URL plus `frappe.route_options` (in a try/catch: a highlight must never blank the page, Abel 2026-12-20), and `tandaiSidebar` in `master_spbe.bundle.js` marks it again after 100 ms). Its `module` is Desk (Manufacturing until 2026-12-25): Frappe sends a sidebar only to readers of its
  module, and an Admin SPBE reads no Plant Floor. Every Desk user is sent it, so `peran.boot` decides: Pemilik SPBE, SPBE User and Pemantau SPBE
  (`peran.PERAN_SPBE_SIDEBAR`) also keep Plant Floor, stations and downtime, anyone else (Pertamina, Pertamina MOR, an Admin SPBE, any role a System Manager gave a
  switch) keeps the links of its own features only (`spbe_live`: SPBE Live and Laporan SPBE; `dokumen_spbe`: Dokumen SPA/LO and Data
  Master; `cctv`; `data_kendaraan`: Kunjungan Truk, Kejadian Gate and Gate SPBE; `pantau_spbe`: Pantau SPBE; `wajah_gagal`: Wajah Gagal), never Plant Floor or stations, an empty group is dropped
  (`blokir._tanpa_tertutup`), and with no link left the sidebar and the SPBE tile go; `_boot_tertutup` drops the sidebar.
  `_pangkas` blanks its `module` in the boot: Frappe opens a module's first sidebar for a DocType no sidebar lists, so the
  bell's list jumped to SPBE's menu. A Pro SPBE owner sees SPBE Live and Plant Floor (the stations need Max). Both
  sidebars' Plant Floor items filter on `bpt_jenis` (`frappe-json.md`), and `brand.bundle.js` sets the Plant Floor
  list's `bpt_jenis` filter to the sidebar title on every show (the SPBE tile opened it with the BPT filter a dual
  owner used last). A screen in no sidebar of the user's falls back to BPT's, then Laporan's, then SPBE's.
- **`bpt/blokir.py`** makes everything else unreachable, in three layers:
  - **Data.** Blocked doctypes get `restrict_to_domain` = the inactive Domain "BPT Nonaktif". That drops them from
    every boot list (search bar, New, link "create", Connections, notifications). Blocked reports get `disabled`.
  - **Roles (Abel 2026-11-19).** ERPNext's own roles (Accounts, Delivery, Analytics, Auditor, ...) read as if BPT
    used them, so `_sembunyikan_peran` (in `terapkan`) gives the same inactive Domain to every role outside
    `PERAN_TETAP` (Frappe's core roles and bpt's) that no user holds besides Administrator and System Managers (the
    setup wizard gives its first System Manager every ERPNext role). Permission Manager and the User form's role
    list (`get_all_roles`) then skip them; DocPerms and Has Role rows stay. Never delete them: Frappe recreates a role
    named in a DocType's permissions on every DocType sync. A new bpt role goes into `PERAN_TETAP` (`_check` asserts the constants).
  - **Gate.** `tolak` in `before_request` answers 403 to Desk views and writes of a blocked doctype, report, page or
    workspace. `getdoctype`, link search and `get_value` stay open, because ERPNext forms need them.
  - **Beranda on the copy.** `blokir.beranda` (override of `get_desktop_page`) leaves out the workspace shortcuts to the
    doctypes a copy shuts (stock, DOs): Desk counts a doctype shortcut with a call the gate refuses, which put an error
    dialog on Beranda for Administrator (found by the copy's Desk crawl, `tools/e2e_salinan.sh crawl`).
  - **Client.** `blokir.bundle.js` treats blocked routes as "not found" and never adds a button or menu item named
    after one. Since 2026-12-01 (Abel) Desk shows no "not found" or "not permitted" page at all: `frappe.show_not_found`
    and `show_not_permitted` are wrapped to send the user to the Desk home (`/desk`, replaceState, so Back skips the
    refused route); only on the home itself does Frappe's own page stay, else it would loop. A list or tree of a DocType
    outside `boot.user.can_read` counts as refused too (`dtAsing`; forms are Frappe's, a user's own User form stays). `boot` prunes the boot lists. `boot` must never fail: an error there takes Desk down for everyone.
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
    `TULIS_TOLAK` (new number cards, saved reports, list settings; since 2026-12-25 Frappe's `new_page`, `save_page`, `update_page` and `add_sidebar_items`: the menus are fixtures, and Frappe saves them with no permission check. `blokir.boleh_menu`, the `has_permission` hook of Workspace, Workspace Sidebar and Desktop Icon, refuses every other write but a System Manager's: Frappe's DocPerm gives them to any Desk user; since 2026-12-21 `zip_files` by both paths,
    `frappe.core.doctype.file.file.zip_files` and `frappe.core.api.file.zip_files`, and `communication.email.make`:
    they hand out file bytes by File name past the File permission hooks, `cctv.boleh_foto`, and BPT uses neither), `frappe.automation.*` and
    `frappe.integrations.oauth2.*` (the OAuth provider: `authorize`, `get_token`, `register_client` are `allow_guest`,
    and BPT is never a provider; the trailing dot spares `oauth2_logins`, the SSO consumer the on-prem copy uses) are
    refused outright. First of all, before the escape hatch and in every mode, a `Frappe-Authorization-Source`
    header other than `User` is refused (Frappe would look an API key up in another DocType and take its `user`, or
    answer 500 for one without `api_key`; `bpt.mesin._check` replayed it until 2026-11-17, no check does now).
    It compares names case-insensitively and judges Desk records by what they stand for (Workspace, Workspace
    Sidebar, Report, Number Card, a print's `doc`, the docs in a bulk request's body). `WEB_TOLAK`: ERPNext's
    portal lists and the website pages (/orders, /support, /contact, /about, /me, …) answer Frappe's 404 page for
    everyone.
  - The client hides the Kanban and Dashboard views, Warehouse's and Company's Tree views (one gudang and one
    company per BPT, revisit Warehouse's when an SPBE company keeps its tanks; both open as a list instead,
    `setup.ensure_setup`'s `default_view` Property Setters),
    and the list/report menu items of blocked tools (Import, Export, List Settings, Save As, Apply Assignment
    Rule, …), and the search bar and full search offer no blocked screen: options are filtered by the same route
    check, plus "New <blocked>" and hidden icons.
  - **No error dialog on a kept screen, ever** (Jesse 2026-10-21). What would show one is removed instead:
    - filters (report and list) on a doctype the user can't read aren't shown, and a link search on one answers an
      empty list (`blokir.cari_tautan`, override of `search_link`, with exactly its signature: Frappe passes an
      override every request argument its signature names);
    - a filter with one choice isn't shown (Abel 2026-12-28): boot `bpt_satu` (`peran.satu_pilihan`: `Lokasi` every site,
      `BPT` the BPTs alone, `SPBE`, `MOR`, `Company`, `Warehouse`, `Alokasi Tabung`, each with its only value; `MOR` never for
      Pertamina or System Manager) and `blokir.bundle.js`'s `add_field`: a list leaves the field out, so a value from a link
      shows as a filter the user can clear; a report or Dasbor keeps it hidden, a required one filled with the only choice.
      It narrows nothing. A page with its own select (Kunjungan Truk, Dokumen SPA/LO and its dialogs, Laporan SPBE, CCTV
      Gate, Data SPBE, Akun Operator) hides it by the rows it got, `.toggle(n > 1)`; a dialog's title then names the SPBE,
      and CCTV Gate opens the only SPBE's camera by itself. A new site filter follows the same rule; the Panduan's text asks
      `c.one(kind)`. Test: `node tools/satu_desk.mjs`;
    - links to a screen the user can't open (a timeline change's Version, another user's record) are plain text,
      and another user's form typed as a URL (`/desk/user/Administrator`) is a blocked route for a non-System-Manager
      (`diblok`; the server refused it with a permission dialog, Abel 2026-12-20); the own form stays;
    - create_menu dropdowns (sidebar header, Desktop avatar) drop Session Defaults, Reset/Edit Layout and, for
      non-System-Managers, System Health; Frappe's `has_role` answers false, not undefined, so role-gated menu
      items (a report's Edit, User Permissions) really hide; read-only roles get no bulk Edit/Assign/Tag;
    - a route Frappe would hand to a Page the user doesn't have (a typed /desk/company for Pertamina), a query
      report not in `boot.user.all_reports` (`laporanAsing`: Frappe's get_script answered 403 with a blank page)
      and every blocked route go to "not found", which sends the user to the Desk home (Client, above); refused website pages answer Frappe's 404 page, not a 403 with a traceback;
    - the Developer sidebar is only for System Managers, and Frappe's System and Users menus (tile and sidebar) are gone
      for everyone since 2026-12-26 (their screens stay open, the useful ones linked from Developer); Show Links filters blocked and LAYAR doctypes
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
  - `rapikan_form` hides the parts of kept forms that belong to blocked modules (`SEMBUNYI`, Property Setters; the DO's `scan_barcode` too: a BPT has no item barcodes and it called a refused method, 2026-12-09). It also sets Customer `show_title_field_in_link`: `bpt.pelanggan`'s IDs are random.
    Company keeps its name, abbreviation, currency, country, contact and package, with placeholders
    (`setup.CONTOH_PERUSAHAAN`); `SEMBUNYI["Company"]` hides the rest (is_group, holiday list, letter head, tax id,
    domain, parent company, reporting currency, the establishment/incorporation/commencement dates, fax, description,
    registration, the other tabs). No "New Company" (Abel 2026-11-19): setup sets Company `in_create` (the form's
    menu) and `_pangkas` moves Company from boot `user.can_create` to `in_create` (Frappe's boot reads tabDocType, not
    the Property Setter); the Bengkel page and the seed still insert companies (`blokir._check` asserts it).
    It limits Stock Entry to Receipt/Issue (`public/js/stock_entry.js`) and turns off auto-indent and
    two Notification rules.
  - Mode salinan (the on-prem copy) shuts more: `SALINAN_TUTUP` (Delivery Note, Stock Entry, Warehouse, Customer, Item, Bin, Stock Ledger Entry) and `SALINAN_METODE` (`sign_up`; and in every mode but tunggal `TUNGGAL_METODE`, Frappe's web `reset_otp_secret`: an OTP reset is bench only or on a screen that judges its target, leak hunt 2026-12-16, `peran.md` User form), laid over the cached set by `_salinan()` so a mode change needs no cache clear. It also shuts the stock reports (`SALINAN_LAPORAN`: the copy pulls no stock, so they are always empty) and drops the Stock and Users desktop icons (`SALINAN_IKON`; Users read "Pengguna" beside Admin Pertamina's own) and the Stock sidebar from boot (an unknown mode too, fail closed). In every mode `_pangkas` drops sidebar links to a blocked doctype, report or page, and a Section Break left with no link (`_tanpa_tertutup`). `blokir.bundle.js` has a second block driven by `frappe.boot.bpt_hanya_baca`: `can_create/write/delete/submit/cancel/import` are false for those doctypes and their forms disable (`replikasi.md`, read-only fence).
  - The Pengguna screens (sidebar and icon "Pengguna", in `SIDEBAR_TETAP`; icon roles Admin Pertamina, Pemilik BPT, System Manager), each in its own modes (`HALAMAN_MODE`, a tuple per page): Admin Pertamina's page `pengguna-pertamina` on the copy (salinan) and, since 2026-11-24, the cloud (sumber: an Admin Pertamina whose Setelan Akses `login` is on keeps the Pengguna icon there; Administrator opens it on the copy only, `HALAMAN_PERAN`'s modes), the owner's page `pengguna-bengkel` (roles Pemilik BPT and Pemilik SPBE since 2026-12-07, its operators; `HALAMAN_PERAN` holds a tuple of roles per page, `replikasi/akun_pemilik.py`; both in `pengguna.bundle.js` `JENIS`) and our team's page `bengkel` (role System Manager, `bpt/bengkel.py`, `bengkel.bundle.js`, Abel 2026-11-06) on the cloud (sumber). `_salinan()` adds a page to the blocked set in every mode but its own (a typo'd mode blocks all three, tunggal all three) and the sidebar outside `MODE_PENGGUNA`; `_pangkas` drops the sidebar's links to the pages this user may not open (`_halaman_pengguna`: `HALAMAN_PERAN` gives each page its role, judged by the user's own Has Role rows, and whether Administrator opens it: the copy's page and `bengkel` yes, the owner's screen no, since Administrator holds every role and would land on a refusal) and, through `_pengguna_terlihat`, the icon and sidebar when none is left (outside `MODE_PENGGUNA` always; on the cloud only an owner keeps it (`pengguna-bengkel`; only `HALAMAN_PENGGUNA` count, so `bengkel`, linked from Developer since 2026-11-19, keeps no Pengguna icon); on the copy a System Manager without Admin Pertamina keeps nothing; any error hides them). The methods refuse by mode themselves (`akun._jaga_admin`, `akun_pemilik._jaga`). `HALAMAN_MODE` also holds three pages that are not Pengguna screens, `cctv-gate`, `kejadian-gate` and `pantau-spbe` (2026-12-20), `kejadian-gate` and `wajah-gagal` (sumber and tunggal): blocked in the other modes the same way, but with no `HALAMAN_PERAN` row, so `_pangkas` leaves their sidebar links to the page roles and Setelan Akses (`cctv`, `data_kendaraan`, `wajah_gagal`; Pantau SPBE by `pantau_spbe`: System Manager and Pemantau SPBE). A user with a temporary password is further gated in `akun.tolak_sesi` (only the password change, logout and the Desk shell).
  - **The Developer menu (Abel 2026-11-19)**: icon and sidebar "Developer" (`desktop_icon/developer.json`,
    `workspace_sidebar/developer.json`), System Manager only, the one admin menu since 2026-12-26 (Abel: it took over
    what was worth a link in Frappe's System and Users menus). Groups: Akun (User "Pengguna", the page `setelan-akses`,
    Activity Log "Riwayat Masuk"), "Lokasi & PC" (the `bengkel` page, Perangkat Lokasi "PC Lokasi", Company as
    "Perusahaan (Paket)", the page `pantau-spbe`, `bpt/pantau.py`), Kamera (Setelan Kamera, Baca Kamera shown "Log Baca Kamera", the page `uji-model`,
    `bpt/uji_model.py`, `kamera.md`), Demo (Retest Demo, SPBE Demo), Replikasi (Status and Arsip Replikasi) and Sistem
    (System Health Report "Kesehatan Sistem", Error Log "Log Error", RQ Job "Tugas Latar", Scheduled Job Type "Jadwal
    Tugas", and first the page `kunci-api`). Setelan Rilis ("Jadwal Update PC", `bpt/rilis.py`) has no link any more: its
    window, pause and default sit in the Lokasi page's tab Rilis PC SPBE; the form still opens by the search.
    `kunci-api` (Kunci API, `bpt/kunci_api.py`: our
    team replaces the API keys in `site_config.json` from Desk, write-only, the caller's own password again, 5 wrong
    passwords lock it for an hour, audit in `bpt.akun.log` without the value; one card per service, `KUNCI`'s section
    (Asisten PERTA PAS, Kamera penimbangan, Pembaruan PC); Tes semua and a Tes per key (`kunci_api.tes`: one cheap call
    per provider from the stored value, Anthropic's model list, OpenRouter's key info, Gemini's model list,
    Telegram getMe, GitHub's release repo (`rilis.repo`); a fixed text per status, never the provider's body or an exception's text), run
    again after every save; check `bpt.kunci_api._check`, which
    writes and removes a throwaway key in the real site_config.json). `DEVELOPER_MODE` maps each `link_to` to its modes (kamera: tunggal, sumber; demo:
    tunggal; Company: tunggal, and sumber since Abel 2026-12-27; `bengkel` and Perangkat Lokasi: sumber, a PC registers on the cloud only, Abel 2026-11-19;
    replikasi: salinan; `kunci-api`, `uji-model`, `pantau-spbe` and `setelan-akses` (`bpt/akses.py`): tunggal, sumber; User, Activity Log and the four Sistem screens: every mode); `_pangkas` keeps a Link only in its modes
    (`_menurut_mode`; a link not listed stays, an unknown mode keeps none), drops a Section Break left empty, and drops
    the sidebar and the icon when no Link is left. Frappe sends the sidebar (module BPT) to any BPT reader, so a user
    without System Manager loses it here and again in `peran.boot` (second layer). Navigation only: every page and
    method keeps its own guard. `blokir._check` compares the table with `developer.json` and replays each mode, a typo'd
    one and an owner; `node tools/developer_desk.mjs` in Desk.
  - Escape hatch for maintenance: `bench --site bpt.localhost set-config -p bpt_buka_semua 1` plus a migrate lifts
    all of it (including the `frappe.integrations.oauth2.*` refusal, since `tolak` returns early; OAuth Settings
    stay off, they're set in `setup`, not here). It works only in mode tunggal (`bpt_mode` unset): in
    sumber/salinan it is ignored and `blokir._check` fails while the key is set. Remove the key and migrate to
    block again. Self-check: `bench --site bpt.localhost execute bpt.blokir._check`; it also asserts Perangkat Lokasi
    and Notification Log stay reachable (a System Manager opens a PC row from the alarm on the bell).
