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
---

# Only BPT is used: `setup._sembunyikan_ikon` and `bpt/blokir.py`

No buying, selling, accounting, taxes or HR. ERPNext stays installed (a DO still needs Customer, Company, Price
List) but out of reach, for everyone including Administrator. To make something reachable or blocked, follow the
`/blokir-access` skill. PDFs and the Surat Jalan: `cetak.md`.

- `_sembunyikan_ikon` gives every non-bpt Desktop Icon `roles` = System Manager (server-side for non-admins) and
  `hidden` = 1 (Administrator), except `IKON`. Desktop, in order (`idx` in bpt's own `desktop_icon/*.json`, then
  `setup.URUTAN`): BPT 0 (Max beside a BPT role, and Pertamina), SPBE 1 (Pemilik SPBE, SPBE User), Laporan 2 and
  Alokasi 3 (BPT owners, operators and Pertamina), Manufacturing and Stock (shown as Stasiun and Persediaan; Paket Max
  only), System, Users (CLAUDE.md, Packages). Their sidebars are in `blokir.SIDEBAR_TETAP`.
  It cuts the Manufacturing and Stock sidebars down to `SIDEBAR` (Workstation, Plant Floor, Downtime; Stock Entry,
  DO, stock reports, Item, Warehouse). It also deletes Desktop Layouts. It re-applies on every migrate.
- **SPBE's sidebar (Jesse 2026-10-30)** (`workspace_sidebar/spbe.json`: Plant Floor, then Stasiun: Workstation,
  Downtime) has `module` Manufacturing: Frappe sends a sidebar only to readers of its module, and there is no "SPBE"
  module until Phase 3's first SPBE DocType. So everyone reading Plant Floor got it, and `peran.boot` drops it for
  anyone without an SPBE role (Pertamina too). A Pro SPBE owner sees Plant Floor only (the rest needs Max). Both
  sidebars' Plant Floor items filter on `bpt_jenis` (`frappe-json.md`), and `brand.bundle.js` sets the Plant Floor
  list's `bpt_jenis` filter to the sidebar title on every show (the SPBE tile opened it with the BPT filter a dual
  owner used last). A screen in no sidebar of the user's falls back to BPT's, then Laporan's, then SPBE's.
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
    `TULIS_TOLAK` (new number cards, saved reports, list settings), `frappe.automation.*` and
    `frappe.integrations.oauth2.*` (the OAuth provider: `authorize`, `get_token`, `register_client` are `allow_guest`,
    and BPT is never a provider; the trailing dot spares `oauth2_logins`, the SSO consumer the on-prem copy uses) are
    refused outright.
    It compares names case-insensitively and judges Desk records by what they stand for (Workspace, Workspace
    Sidebar, Report, Number Card, a print's `doc`, the docs in a bulk request's body). `WEB_TOLAK`: ERPNext's
    portal lists and the website pages (/orders, /support, /contact, /about, /me, …) answer Frappe's 404 page for
    everyone.
  - The client hides the Kanban and Dashboard views, Warehouse's and Company's Tree views (one gudang and one
    company per BPT; revisit Warehouse's when an SPBE company keeps its tanks),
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
  - `rapikan_form` hides the parts of kept forms that belong to blocked modules (`SEMBUNYI`, Property Setters).
    It limits Stock Entry to Receipt/Issue (`public/js/stock_entry.js`) and turns off auto-indent and
    two Notification rules.
  - Escape hatch for maintenance: `bench --site bpt.localhost set-config -p bpt_buka_semua 1` plus a migrate lifts all
    of it (including the `frappe.integrations.oauth2.*` refusal, since `tolak` returns early; OAuth Settings stay off,
    they're set in `setup`, not here). Remove the key and migrate to block again. Self-check: `bench --site
    bpt.localhost execute bpt.blokir._check`.
