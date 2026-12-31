---
paths:
  - "bpt/public/js/ikon_tombol.bundle.js"
  - "bpt/public/js/tanggal.bundle.js"
  - "tools/ikon_desk.mjs"
  - "bpt/brand.py"
  - "bpt/setup.py"
  - "bpt/public/css/**"
  - "bpt/public/js/brand.bundle.js"
  - "bpt/public/js/asisten.bundle.js"
  - "bpt/public/js/dasbor.bundle.js"
  - "bpt/public/icons/**"
  - "bpt/public/images/**"
  - "bpt/translations/**"
  - "bpt/templates/**"
  - "tools/desktop_icons.py"
  - "bpt/public/js/fiori_spbe.bundle.js"  - "bpt/public/js/daftar.js"
  - "bpt/public/js/gate_spbe.js"
  - "bpt/public/js/kejadian_*.js"
  - "bpt/public/js/pantau_spbe.bundle.js"
  - "bpt/public/fonts/**"
  - "tools/fiori_desk.mjs"
---

# Whitelabel "PERTA PAS" (PT Perta Solusi Energi)

No Frappe/ERPNext/AutoERP names or logos in the UI:

- `setup._ensure_brand` (every migrate) sets Website, Navbar and System Settings, hides the Help items in
  `BANTUAN_SEMBUNYI` (About, Frappe Support, and the four upstream ERPNext adds), turns off the "Sent via" email
  footer, and adds `id` Translation rows for labels that name Frappe/AutoERP/ERPNext. It also writes three security settings, not
  brand: System Settings `allow_error_traceback` = 0 (Frappe's default 1 shows a full traceback to any Desk user on a
  500), `enable_telemetry` = 0 (with `FRAPPE_SENTRY_DSN` set, `capture_exception` would send the request body and the
  X-BPT-* gate headers; `replikasi.auth._check` asserts it), and OAuth Settings `enable_dynamic_client_registration` = 0 in a separate save (`.claude/rules/peran.md`, token auth). It also sets the `time_zone` default to System Settings' (a new User form takes the default: a demo account got Asia/Kolkata, 2026-12-09), or Asia/Jakarta when System Settings holds a zone other than WIB, WITA or WIT (`pengguna.ZONA`, 2026-12-22). `TERJEMAHAN` also holds the Address form's labels in Indonesian (Judul Alamat, Kota/Kabupaten, Alamat Baru, ...) and Dokumen SPBE's and Kunjungan SPBE's Select codes (OPEN, IN_USE, CONSUMED, CANCELLED, IN_SITE, COMPLETED, LPG_*, KG, CYL), the same labels as Data Kendaraan's (Abel 2026-12-15), the stored `sumber` values Cloud and Manual gate, and the shown names of tiles and lists (Words on screen, below). `setup.LABEL` renames the links of the Manufacturing and Stock sidebars; `TERJEMAHAN` is global (`__()` without a context), so check who else uses a word before adding it.
- bpt runs on AutoERP or on upstream ERPNext at AutoERP's base (`83f5c03`, 2026-02-17): AutoERP only renames
  ERPNext's brand (desktop folder "ERPNext" → "AutoERP", "ERPNext Settings", help links). `setup.IKON` and
  `TERJEMAHAN` carry both names, so a desk looks the same on either.
- `bpt/translations/id.csv`: Indonesian for Frappe strings its own `id` file leaves English or translates
  literally (menus, theme dialog, list/report menus, login, 403/404, the station and BPT form labels, the station statuses Off/Idle/Problem). The Plant Floor
  station board prints a status without `__()`, so `peran.stasiun_lantai` translates it server-side. bpt loads last, so its rows win; a row with a
  third column only matches calls with that context. Needs `bench clear-cache`. `brand.bahasa_tamu`
  (`before_request`) gives guests the site language instead of their browser's.
- **List Filter** (Abel 2026-12-27): Frappe's Field / Condition / Value popover is for our team; `bpt_theme.bundle.css` hides its
  button unless `brand.bundle.js` put `bpt-tim` on the body (System Manager) or a filter is active, so it can be cleared (Frappe opens a big list such as Tabung LPG with its own "last 90 days" filter: the button shows there).
  Cosmetic only. Its words are in `setup.TERJEMAHAN` (Frappe's id file had "Aku S" for Is, "Suka" for Like).
- `bpt/brand.py`: `extend_bootinfo` (sidebar titles and logo) and `welcome_email`. `public/js/brand.bundle.js` drops
  About/Frappe Support from every menu (the Desktop page hard-codes them) and the docs help links, and makes
  `frappe.utils.get_desktop_icon` look in bpt first: `public/icons/desktop_icons/{solid,subtle}/<label>.svg` are
  zinc tiles with Lucide glyphs replacing Frappe/ERPNext's blue ones; Manufacturing, Stock, System and Users (both hidden since 2026-12-26), Laporan, Alokasi and SPBE are PERTA blue like BPT (SPBE's glyph: `fuel`, in `MAP`).
  An icon's label must equal its sidebar's name: Frappe finds the sidebar by the label, and "Vehicle Data" was hidden from
  everyone (patch `ikon_data_kendaraan`, for a tile that existed until 2026-12-25).
  `python3 tools/desktop_icons.py` regenerates them (`BLUE` picks the blue ones); new files need `bench clear-cache`.
  Tile URLs end in `?v=` + the icons' newest mtime (`bpt_ikon_versi` in boot), because `/assets` is cached for 12 h.
  `brand.bundle.js` also keeps one live chart per element (`frappe.Chart` destroys the last): a report page never
  destroyed the old chart, whose ResizeObserver threw "removeChild" when two chart reports were switched quickly.
  Desk's home wears mySAP's "My Home" look (Abel 2026-12-20; `brand.bundle.js` puts `.bpt-beranda` on Frappe's
  `.desktop-container`, off in Edit Layout; theme CSS): a greeting ("Selamat pagi/siang/sore/malam, <full name>") with
  the date, Horizon's grey page, the 72 font, and every tile a white rounded card (title and a line from `KETERANGAN`
  on top, icon bottom left, figure bottom right; two a row on a phone, overriding Frappe's fixed 117 px tiles). The SPBE card's line names only
  what the user's Setelan Akses opens (`ISI_SPBE`, Abel 2026-12-27: it promised CCTV to an owner without it). The
  figures come from `bpt.beranda.angka` (POST, silent: a failing figure is just not shown): BPT's visible BPTs; on the SPBE card
  SPBE Live's sites (`spbe_laporan._spbe`), then a line each for the trucks inside (Kunjungan IN_SITE) and the open SPA/LO (OPEN), each behind its
  own Setelan Akses feature (the first one the user has is the big number) and read through `frappe.get_list` (scope and list hooks); no read right means no figure and no Error Log row; `beranda._check`.
  Desk's home is grouped under the headings BPT, SPBE and Lainnya (`SEKSI_BERANDA`, on Frappe's `desktop_screen` event:
  its one grid of tiles split into one grid per group, `.bpt-seksi-beranda`/`.bpt-seksi-grid` in the theme CSS; Abel
  2026-11-30), only when the user has a tile in both BPT (BPT, Laporan, Alokasi)
  and SPBE (the one SPBE tile since 2026-12-25): Pertamina, Pertamina MOR, an owner of both, a System
  Manager; every other tile goes under Lainnya. Manufacturing and Stock (Stasiun, Persediaan) sit in the BPT group but
  don't count as a BPT tile (`BERSAMA`: Paket Max gives them on either side; an SPBE-only Max owner saw them under "BPT",
  Abel 2026-12-09). Not in Edit Layout. A new desktop icon belongs in `SEKSI_BERANDA` (by label)
  or it lands under Lainnya; keep it in step with `tools/spbe_live_desk.mjs`'s `beranda` expectations.
  It also makes Desk open full width (`localStorage.container_fullwidth` defaults to true; "Lebar Penuh" still
  toggles it per browser). `TERJEMAHAN` turns the sidebar's "Collapse" into "Tutup sidebar". It also overrides the Sidebar's `set_sidebar_for_page` (keep the current sidebar when it lists the route) and `set_workspace_sidebar`: a one-part (Page) route takes a sidebar that lists the page (Frappe read `route[1]` and fell to the page's module, so Data Kendaraan from the Workspaces menu kept BPT's; Abel 2026-11-16), and with no sidebar left it falls back to BPT's, or Laporan's on Pro.
- The app version (Abel 2026-11-04, as in erp-internal): `v` + `bpt.__version__` (e.g. `v0.0.8`), a muted line `.bpt-versi`
  (theme CSS) under /login's card (`bpt/versi.py`, `update_website_context`) and at the foot of Desk's two user
  menus (`brand.bundle.js`, from `frappe.boot.versions.bpt`): the sidebar's user dropdown (`#toolbar-user`, with My
  Settings and Log out; added when it opens) and the Desktop page's avatar menu (its `create_menu`). This Frappe has
  no Settings dialog, erp-internal's place for it. Only an X.Y.Z version is ever written, as text.
- Logos: `public/images/perta-pas-mark.svg` (the P; Desk, favicon, splash) and `perta-pas-logo.svg` (P + PAS, black
  letters, light surfaces only: login, website, email). Don't set `app_logo_url` in hooks: with three apps,
  `get_app_logo()` falls back to Frappe's logo.
- Theme: `public/css/bpt_theme.bundle.css`, shadcn/ui zinc colours, radius and shadows on Frappe's CSS variables only,
  for Desk and /login, light and dark. Its selectors are stronger than Frappe's on purpose (login.bundle.css loads
  after it). Fields are white with an inset 1px ring (`--bpt-input-bg`), grid cells keep Frappe's look. The twin
  keeps its own palette. SPBE and BPT screens: the Fiori look below.
- SPBE, BPT and Developer screens in the SAP Fiori Horizon look (Abel 2026-12-19 for SPBE: Pertamina's staff use mySAP every
  day; BPT's since 2026-12-20, the Developer menu's since 2026-12-25): `public/js/fiori_spbe.bundle.js` (app_include_js; file name kept) sets
  `body.bpt-fiori` on the pages `spbe-live`, `dokumen-spa-lo`, `master-spbe`, `data-kendaraan`, `kejadian-gate`, `pantau-spbe`, `wajah-gagal`, `laporan-spbe`,
  `dasbor-proses`, `cctv-gate`, `bengkel`, `uji-model`, `setelan-akses`, `kunci-api`, `pengguna-pertamina`, `pengguna-bengkel` (these two
  since 2026-12-26) and on any route under the SPBE, BPT,
  Laporan, Alokasi, Manufacturing (Stasiun), Stock (Persediaan) or Developer sidebar (`bpt.fiori.aktif`, checked again at 150 and
  600 ms because the sidebar settles after the route), never on Desk home, BPT Live (its own dark 3D look; its panels
  are not in a shadow root, so the Fiori rules would reach them). BPT's query reports' summary
  row becomes tiles (`.report-summary` in `fiori_laporan.bundle.css`); a list filter's empty Select placeholder sits
  below its label (`fiori_shell.bundle.css`). The home's own `.bpt-beranda` rules in the theme borrow only the 72 font and
  the page grey. The look is the ten
  `public/css/fiori_{dasar,shell,dokumen,master,kendaraan,laporan,cctv,developer,kejadian,pantau}.bundle.css` (app_include_css), all scoped under
  `body.bpt-fiori`: `dasar` holds the Horizon tokens (SAP's `@sap-theming/theming-base-content`, Apache-2.0), the
  shared `fio-` blocks and the 72 font (`public/fonts/72`, with its `LICENSE.txt`); the others are per screen (`cctv`'s
  video stage rules are not under `body.bpt-fiori`, so they hold in full screen).
  The active sidebar item is a selected background only, no blue left bar (Abel 2026-12-20). One select style covers
  every `select.form-control` on these screens, page filters and dialogs alike: a drawn chevron as far from the right edge as the text from the left (8 px; Frappe's `.select-icon`
  hidden), pale grey placeholders (`--fio-placeholder`), rounded fields, cards and dialogs (the `--fio-radius-*`
  tokens, rounder than Horizon's own). The open list is `fiori_spbe.bundle.js`'s `.fio-pilihan` (Abel 2026-12-20): a
  rounded popover with a search box always on top (Abel 2026-12-25; before, only above 7 options), opened by mouse or Space/Enter/arrows, Escape closing the list only, the native select keeping its value
  and change event (plus Frappe's `select-change`); placed inside a `.modal` when in one (Bootstrap's focus trap), and
  touch screens (`hover: none`) keep the native list. A `.fio-filter` select whose first option is the empty "Semua"
  turns blue while it holds another value, a ticked filter checkbox too (CSS `:has`). Dialogs sit in the middle of the
  window; KPI tiles (`.fio-ubin-baris`, `auto-fit`) fill their row. A list's create action is an emphasized
  button in its table toolbar (Dokumen SPA/LO's "Buat SPA/LO", `.buat`, no longer Frappe's page primary action;
  Master SPBE's "Tambah …", `.tambah`), and a new company's Kode is suggested from its name and kind
  (`bpt.master.kode_dari`: TRP-/AGN- plus initials, -2 on a clash) until the user types one. `fiori_spbe.bundle.js` also patches
  `frappe.views.QueryReport.prototype.render_datatable` (every script report's columns share the spare width, so the table fills its card,
  again when the window or sidebar changes; a narrow screen keeps the columns' own widths and scrolls, Abel 2026-12-26) and
  `frappe.ui.FieldGroup.prototype.make`: a dialog field on a Fiori screen without a `placeholder` gets one from its label
  (`bpt.fiori.placeholder`: "Pilih …" Select, "Cari …" Link, "Tulis …" text, "Ketik …" typed, fixed texts for dates;
  a "(…)" note dropped; read-only fields left alone). `brand.bundle.js` also patches `Sidebar.is_route_in_sidebar`
  (blokir.md, SPBE's sidebar; a Single's link too, such as Setelan Kamera, which Frappe never marked active).
  A `.fio-gulir` table scrolls in its own box (at most `100vh - 8rem`) with a sticky header, so the sideways scrollbar stays
  on screen (Abel 2026-12-23). The "Unduh" button is `unduh.bundle.js` (`bpt.unduh.pasang`).
  Our own list pages share `public/js/daftar.js` (Abel 2026-12-26, an ES module, not a bundle: import it): `tabelDaftar`
  (sortable headers with `aria-sort`, "1 sampai 25 dari N", rows per page) and `saringDaftar` (search box, dropdowns,
  Hapus saringan), over rows that arrive whole; used by Lokasi and the two Pengguna screens; `tabelServer` is the same table for a list the server sorts and pages (Kejadian Gate, Pantau SPBE, Wajah Gagal). The Developer menu's
  settings forms (`SETELAN` in `brand.bundle.js`) hide the side panel, comments and timeline (`.bpt-setelan`).
  Colours apply in the light theme only; in dark mode these screens keep the shadcn colours. Never SAP's logo or name
  in the UI: PERTA PAS stays the brand. A new SPBE, BPT or Developer page or sidebar goes in `HALAMAN`/`SIDEBAR`; its title card is
  `bpt.fiori.kepala(judul, teks)`. A relative `@import`
  in a bundle CSS fails Frappe's build (postcss plugin), hence one bundle per file. Test: `node tools/fiori_desk.mjs`.
- Loading states (Abel 2026-11-19): every one shows the PERTA PAS mark (`perta-pas-mark.svg`, the splash's) breathing
  (`bpt-denyut`, theme CSS; `prefers-reduced-motion` stops it): Frappe's freeze overlay (`#freeze .freeze-message`), a
  list's `.frappe-list .freeze`, a query report's loading `.msg-box` (found by its `#icon-table` svg, which is hidden),
  and our pages' class `bpt-memuat` (the "Memuat…" div of the `dasbor`, `bengkel` and `pengguna` bundles, Data
  Kendaraan until its first answer and on a switch of SPBE, the Setelan Kamera status box until its first answer). A new
  page's loading text takes `bpt-memuat`; no JS draws the mark.
- Motion and the report footer (Abel 2026-12-09): the theme sets smooth scroll for jumps (`html`, CSS only, wheel
  scrolling untouched, off under `prefers-reduced-motion`); Dasbor Proses chart cards fade up when `dasbor.bundle.js`
  adds `.muncul` as they scroll into view, and each chart grows from zero then; a query report's whole footer
  `.col-md-12` (the comparison tip and "Waktu Eksekusi") is hidden, its tree buttons stay. Technical text (code paths,
  method names, contract names) never goes into a field or DocType description users see.
- One date picker (Abel 2026-12-27): `public/js/tanggal.bundle.js` and `public/css/tanggal.bundle.css` (both app_include, last)
  set up Frappe's own air-datepicker once for every Date, Datetime, Time and DateRange field, filter and dialog:
  Indonesian months and days, the week from Monday, keys (Up/Down open and walk it, Enter picks, Escape closes only the
  calendar), one look in both themes with and without Fiori, the calendar icon as far from the right edge as the text is
  from the left. A page of ours calls `bpt.tanggal(parent, {nama, label, ubah})` (a Frappe Date control; Laporan SPBE),
  never `<input type="date">`. It also patches `ControlDatetime.update_datepicker_position`: Frappe never told a
  Datetime's calendar the field's first value, so opening it emptied the field (Buat SPA/LO's "Berlaku sampai").
  Test `node tools/tanggal_desk.mjs`.
- A Float box leaves out empty decimals (`brand.bundle.js`, `ControlFloat.format_for_input`, Abel 2026-12-27): 560 showed as
  "560,000", which reads as 560 thousand. Real decimals stay. Test `node tools/dokumen_desk.mjs` (the quantity box).
- A list Desk shows under two sidebars is titled by the sidebar's own item (`brand.bundle.js`, Plant Floor: Daftar SPBE or
  Daftar BPT; Abel 2026-12-27). The gate DocType SPBE's list is titled "Gate SPBE" and hides the name column (its Kode). Under
  either sidebar the Jenis filter is hidden and an empty list reads "Belum ada SPBE yang bisa Anda lihat." (or BPT; Abel 2026-12-27).
- Badge colours (Abel 2026-12-14): `public/js/warna.bundle.js` (app_include_js, loaded first) holds `bpt.warna.WARNA`, one
  colour per value for every Desk screen, since Frappe colours a Select pill only for English words and every Indonesian
  value was gray. Status: green normal, orange waiting, red a problem to act on, gray done or no longer used (Dicabut,
  Nonaktif, Batal), blue information. Sides and roles: Pertamina blue, BPT purple, SPBE cyan, System Manager pink, PC
  accounts gray. `pil` (HTML, escaped, optional list filter), `pil_banyak` (one pill per ", " part), `elemen` (a DOM
  node, for pages that build no HTML from data; unused since the Fiori SPBE pages), `kosong` ("-" for an empty cell). Used by the list
  scripts of Perangkat Lokasi, Baca Kamera and User (Peran), Plant Floor's Jenis column (`bpt_jenis` `in_list_view`;
  its formatter sits in `brand.bundle.js`'s Plant Floor settings, which a list script of its own would replace), and by the Pengguna page (on the Fiori SPBE pages the colour from `bpt.warna.warna` feeds a `.fio-status`, not a pill); the Bengkel page's own chips follow the same rule. A new status
  value gets its row in `WARNA`, else it shows gray.
- Asisten's panel CSS follows shadcn's chat components (Message, Bubble, Marker, InputGroup) on `:host`
  variables mapped to the Desk tokens; new panel styling should use those variables, never fixed colours.

## Icons on buttons (Abel 2026-12-25)

`public/js/ikon_tombol.bundle.js` puts a small Lucide icon before the label of every Desk button, Frappe's own included:
its `IKON` table reads the label's first word (Tambah = plus, Ubah = pencil, Unduh = download), and an observer redoes
buttons drawn later. So write a new button as plain text with a verb first and no typed "+" or arrow; a new verb needs a
row in `IKON`. Tabs, two-way choices (`.saklar`), menu items and the list's page sizes get none (`LEWATI`). In a shadow
root (BPT Live, SPBE Live) call `bpt.ikon.pasang(root, selector)` after drawing. Icons widen a button: Dokumen SPA/LO's
row actions wrap onto a second line. Test `node tools/ikon_desk.mjs`.

## Words on screen (Abel 2026-12-25)

One thing has one name on every screen. Only the shown text changed: record names, routes, `data-id`s, Setelan Akses
keys, fieldnames, stored values and the wire contracts keep the old words, and these docs and the code's comments use
them as internal names (Data Kendaraan, Master SPBE). A Desktop Icon or sidebar is never renamed (a new name is a new
record and migrate deletes the old one): its shown name is a `setup.TERJEMAHAN` row.

| On screen | Was | Stored or internal name, kept |
|---|---|---|
| Kunjungan Truk | Data Kendaraan | page `data-kendaraan` |
| PC Lokasi | Perangkat Lokasi | DocType Perangkat Lokasi |
| Log Baca Kamera | Baca Kamera | DocType Baca Kamera |
| Rilis PC SPBE (the Lokasi page's tab); Jadwal Update PC (the form) | Setelan Rilis | DocType Setelan Rilis |
| Riwayat Masuk, Kesehatan Sistem, Log Error, Tugas Latar, Jadwal Tugas | Frappe's System and Users menus | Activity Log, System Health Report, Error Log, RQ Job, Scheduled Job Type |
| Data SPBE (the page's title) | Master SPBE | page `master-spbe` |
| AMT | Awak, driver, crew | tab and jenis `awak`, DocType Awak SPBE, role codes AMT and DRIVER |
| Pertamina Pusat (Abel 2026-12-27; the role only, "Pertamina" stays the company) | Pertamina | role `Pertamina` |
| Akun Operator, Akun Pertamina | Pengguna Bengkel, Pengguna Pertamina | pages `pengguna-bengkel`, `pengguna-pertamina` |
| Daftar BPT, Daftar SPBE | BPT (Plant Floor), SPBE (Plant Floor) | Plant Floor |
| Daftar Stasiun (menu), Stasiun (list) | Stasiun (Workstation) | Workstation |
| Stasiun Berhenti, Analisis Stasiun Berhenti | Downtime, Analisis Downtime | Downtime Entry, Downtime Analysis |
| Stok Masuk & Keluar | Stock Entry, Entri Persediaan | Stock Entry |
| Surat Jalan (DO) (menu), Surat Jalan (list) | DO (Delivery Note), Nota Pengiriman | Delivery Note |
| Truk Ditahan SPBE; column Ditahan / Diizinkan | Override SPBE; Hold/Override | Override SPBE |
| Catatan Palang SPBE | Event Palang SPBE | Event Palang SPBE |
| Belum dipakai | Terbuka | Dokumen SPBE `status` OPEN |
| Nomor ganda | Bentrok | `bentrok_dengan` |
| BPT Auto | Cloud, server pusat | `sumber` "Cloud", mode sumber |
| Dibuat di gate | Manual gate | `sumber` "Manual gate" |
| Gate (the place), Palang (the barrier) | Gerbang | `gerbang` keys, `X-BPT-Gerbang` |
| Plat | Pelat | `plate`, `pelat` |
| Reset OTP | Reset 2FA | methods `reset_2fa` |
| server Pertamina | on-prem, salinan | mode salinan |
| tidak terhubung (CCTV) | offline | PC status `offline` |
| Lulus (reports and Dasbor Proses) | Lolos | `lolos`; BPT Live still shows Lolos (`twin.md`) |

Event Palang SPBE's `action` shares the code OPEN, so `public/js/event_palang.js` (`doctype_js` and `doctype_list_js`)
shows it as Dibuka / Ditutup; the list's filter dropdown still offers the shared words.
