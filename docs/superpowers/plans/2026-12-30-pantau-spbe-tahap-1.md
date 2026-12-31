# Pantau SPBE, phase 1: plan

Design: `docs/superpowers/specs/2026-12-30-pantau-spbe-design.md`. System Manager only, read only, no schema change.

1. **`bpt/pantau.py`**: `_dasar(spbe, day)` reads every source of one SPBE-day once; `_hari` builds the cards (yesterday
   beside them), flags and the six tabs' rows from it, cached 60 s (`ingatan`, raised by `utils.publish_spbe`).
   `ringkasan` and `daftar` answer from it; `daftar` searches, filters, sorts and pages in Python from fixed keys.
   Guard: mode, own Has Role rows (System Manager), a readable SPBE, 120 calls a minute per user.
   Vehicle figures come from `kejadian._hitung`; per-device outages from `kejadian._rentang_putus`, split out of `_putus`.
2. **Checks per truck**: a row per visit side and per `PASSAGE` without a visit. Evidence is taken by visit id, attempt
   id, or lane + time window + the same plate; a face or a hold without a plate only when no other vehicle could own it.
   Otherwise "Tidak tercatat".
3. **Page** `pantau-spbe` (`pantau_spbe.bundle.js`, `fiori_pantau.bundle.css`) on `daftar.js`, `gate_spbe.js`; the event
   dialog moves from `kejadian_gate.bundle.js` to `kejadian_rinci.js`, shared by both pages.
4. **Download**: `laporan_layar.pantau_spbe`, through `unduh.buat` (its switch, limit and access log), so no method of
   its own (a change from spec 6).
5. **Registration**: Developer sidebar, `blokir.DEVELOPER_MODE` and `HALAMAN_MODE` with their checks, `fiori_spbe` page
   list, `hooks.py` CSS, the Desk tests' lists. Setelan Akses gets its switch in phase 2 with the role.
6. **Tests**: `bpt.pantau._check` (rolled back), `node tools/pantau_desk.mjs`; then `kejadian._check_laporan`,
   `blokir._check`, `laporan_layar._check`, `tools/kejadian_desk.mjs`, `tools/developer_desk.mjs`.
7. Docs, version 0.0.162, `leak-hunter`, `docs-sync`. No push before Abel's OK.
