---
paths:
  - "bpt/public/js/panduan/**"
  - "bpt/public/js/panduan.bundle.js"
  - "bpt/public/css/panduan.bundle.css"
  - "tools/panduan*"
---

# Panduan: the tutorial on the real screens (Abel 2026-12-26)

Missions with a light on one part of the real screen and a card beside it, as on SPBE Gate's tablet (its `lib/learn` and
`app/belajar/latihan/_parts`, ported to plain JS). No page, role, DocType or server method of its own.

- **Ways in** (`panduan.bundle.js`): a card in Desk's home greeting until it is used or put away ("Nanti saja"), a "Panduan"
  button beside the greeting, a "Panduan" link at the foot of the sidebar. It never opens by itself. Finished missions are
  kept in the browser per user (`localStorage` `bpt-panduan:<user>`).
- **The list** (Abel 2026-12-27): one `<details>` per product (Mulai dari sini, SPBE, BPT, Akun) with its "2 dari 9 selesai". Open at
  first: the next mission's group, the group just practised, and an account's only group beside Kenalan. The dialog fades and a
  group folds in height (`still`, `fold`, `leave`; 2026-12-27), reversible midway; none of it with reduced motion.
- **Which missions an account gets** (`when(c)`): by `frappe.boot.bpt_fitur` (`peran.boot`: the Setelan Akses features the
  user has, `akses.boleh`, less those the cloud locks while a copy is connected; it grants nothing, the SPK form's lock
  reads it too) and `boot.page_info`, not by role name, so a switch, the package or a second
  role changes the guide by itself. A role is asked only where the server asks it too (`tambah-data`, `blokir-truk`, `tag-rfid`, `stasiun`).
  `stasiun` and `stasiun-spbe` are one mission under two groups: an account with a BPT role gets the first, an SPBE-only one the second.
- **Files:** `missions.js` (Kenalan, the accounts screens, the context `c`), `missions_spbe.js`, `missions_bpt.js`; `lesson.js`
  (cards, key and scroll guard), `stage.js` (the light, frame by frame), `sight.js` (finding a part, "is the page loading", `inTable`: a wide table's part scrolled into sight sideways),
  `spot.js` (geometry). A step: `{id, route?, query?, target?, act?: "tap", done?, optional?, leave?, title, body}`; `target` and
  `done` are a CSS selector, `host >>> inner` for a shadow root, or a function.
- **Nothing shows before the page is ready** (Abel): no shade, light or card while a request, Desk's freeze, a skeleton, a
  "Memuat…" line or the twins' logo is up, nor before the part itself is drawn and stands still. The wait ends anyway
  after 8 s with the part drawn (a page that keeps polling), or 30 s without it. A page with a new
  way of saying "loading" goes into `sight.js` `LOADING`, `LOGO` or `SAYS`.
- **Scrolling** (`sight.js` `scrollTo`): a table that scrolls inside a page that scrolls (a phone: `.fio-gulir` starts below the
  window) gets the page moved first, then itself; moving only the inner one left the light under the window's edge and the
  lesson stuck (2026-12-27; `panduan_desk` at 390 catches it).
- **Accounts missions** open "Kelola" in a row (not a save) and light its Aktif, sandi and OTP parts.
- **Practice never writes.** A step may open a list, a row, a tab or an empty form; a button that saves, sends, uploads,
  downloads or simulates is lit and explained, never `act: "tap"`. Keys do not reach
  the page (but Tab, and Enter or Space on the card or the lit part). A mission closes the dialogs it opened; a new full-page
  form (Surat Jalan, SPK) stays open, unsaved.
- **Words:** short, everyday Indonesian, no "Anda", the names of `brand.md`'s Words on screen. A renamed menu or button changes
  its missions too, and `asisten._cara_pakai` and `_bisa_ubah`, which repeat these words.
- The Asisten's button is hidden during a lesson (but in the step that shows it): on a phone it covered the lit button.
- A part that may be missing (an empty list, a one-BPT account) is `optional`: skipped after about a second, or 4 s after
  a new screen opened, and, once passed over, left out of the card's "Langkah 2 dari 9" (the total can shrink on the way). Kenalan lights only the tiles the home has, in its order. So a report that Frappe turned into a prepared one (over 15 s once, `CLAUDE.md`, Laporan) loses its
  steps without a failure: `panduan_desk`'s `laporan` line must name `rekap-*` and `status-*`. Any other missing part ends in "Panduan terhenti" after 20 s, so a screen whose markup changes needs `panduan_desk`.
- Tests: `node tools/panduantest.mjs` (no server), `node tools/panduan_desk.mjs` (every mission per account in real Desk;
  it makes and deletes throwaway `@panduan.test` accounts for the roles seed_demo has none for: Admin SPBE, Pemantau SPBE, Pemilik SPBE, and a Pro
  owner and operator of each side; a run makes only the accounts its user-part names, so runs may go side by side; on a mode sumber site, `CRAWL_SITE=cloud2.localhost`, it makes Admin Pertamina and a cloud MOR user instead).
