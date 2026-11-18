# Menu Developer Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** One System Manager desktop icon "Developer" gathering our team's tools, plus a Setelan Kamera form that replaces `bench set-config` for the camera's non-secret settings.

**Architecture:** New Single DocType `Setelan Kamera` read by `baca_manual._conf` before site config; new `desktop_icon/developer.json` + `workspace_sidebar/developer.json`; `blokir._pangkas` prunes the Developer sidebar per mode from one table, replacing `SIDEBAR_ADMIN`/`SIDEBAR_DEMO`.

**Tech Stack:** Frappe (develop 2231252), Python 3.14, Desk JS, bench `_check` self-checks.

**Spec:** `docs/superpowers/specs/2026-11-19-menu-developer-design.md`

## Global Constraints

- Work in worktree `~/Desktop/Projects/pertamina/bpt-developer`, branch `feat/menu-developer`. The bench's `apps/bpt` symlink points at `~/Desktop/Projects/pertamina/bpt` and bpt.localhost is in use by the bpt-satu session: write code first; run bench checks only once Abel says the bench is free (then point the symlink at this worktree or check the branch out there, and restart `bench start` since hooks/boot change).
- No secret (bot token, `bpt_telegram_rahasia`, `bpt_kamera_kunci`) in the DocType, a method's answer, a log or the screen.
- No error dialog on a kept screen: the new methods answer `{ok, pesan}` and never throw to the client except the role/mode guard.
- Hand-edited Frappe JSON: bump `modified`, Selects get a leading blank option (`.claude/rules/frappe-json.md`).
- UI text Indonesian, no `__()`; names Indonesian, comments English; tabs (`.claude/rules/code-style.md`).
- Bump `bpt/__init__.py` `__version__` from `0.0.38` to `0.0.39` in this branch.
- Shell rule for every agent: one simple command per call, no `$(...)`, loops or chained greps; use Read/Grep/Edit tools.

## Review Focus

- Empty form on an existing site (the droplet): every setting must fall back to site config, then the module default; `baca_manual._check` asserts it.
- A blank number field: Frappe stores an empty Int/Float as 0, but `batas_harian` 0 means "Claude off". So the four numbers are `Data` fields validated as numbers by the controller: blank stays blank (= default), "0" is a real 0.
- `aktif` unticked must stop new sends and Claude calls at once (`aktif()` false), while held rows already sent can still be answered (webhook keeps working).
- Telegram unreachable or the token wrong: the status box and buttons show text, no dialog, no traceback, no token.
- Mode salinan or a typo'd mode: Developer keeps only the Replikasi items (salinan) or nothing (unknown), and the icon disappears when nothing is left.

---

### Task 1: Setelan Kamera DocType and `baca_manual` reading it

**Files:**
- Create: `bpt/bpt/doctype/setelan_kamera/__init__.py`, `setelan_kamera.json`, `setelan_kamera.py`
- Modify: `bpt/baca_manual.py` (`_conf`, `aktif`, `_check`; new `SETELAN`, `status`, `tes_kirim`, `pasang`)

**Interfaces:**
- Produces: DocType `Setelan Kamera` (Single, module BPT, `issingle` 1, DocPerm System Manager read/write only, `track_changes` 1). Fields: `aktif` Check default 1 label "Aktif"; `grup` Data "ID Grup Telegram"; `batas_menit`, `yakin_min`, `batas_harian`, `acak_harian` Data (blank = default; labels "Batas jawab (menit)", "Yakin minimum Pro Vision (%)", "Batas Claude per hari", "Cek acak per hari"); `awasi_sampai` Date "Awasi Claude sampai"; `model` Data "Model Claude"; `status_html` HTML (filled by Task 2). Each field's `description` names its default (1, 90, 2000, 20, -, `claude-sonnet-5-5`).
- Produces: `baca_manual.SETELAN: dict[str, str]` = `{"bpt_telegram_grup": "grup", "bpt_kamera_batas_menit": "batas_menit", "bpt_kamera_yakin_min": "yakin_min", "bpt_kamera_batas_harian": "batas_harian", "bpt_kamera_acak_harian": "acak_harian", "bpt_kamera_awasi_sampai": "awasi_sampai", "bpt_kamera_model": "model"}`.
- Produces: `baca_manual.status() -> dict` (GET), `baca_manual.tes_kirim() -> dict`, `baca_manual.pasang() -> dict` (POST), all `{ok: bool, pesan: str, ...}`.

- [ ] **Step 1: Write the failing checks** in `baca_manual._check` (new section `setelan`, rolled back like the rest):
  - with the form empty, `_conf("bpt_kamera_model")` equals the site config value (set one with `konfig_uji(bpt_kamera_model="x")`) and `_angka("bpt_kamera_batas_menit", BATAS_MENIT) == BATAS_MENIT` without config;
  - after `frappe.db.set_single_value("Setelan Kamera", "batas_harian", "0")`, `_angka("bpt_kamera_batas_harian", 2000) == 0` (0 is real) and with `"7"` it is 7 even when config holds 5;
  - `_conf("bpt_telegram_token")` never reads the DocType (not in `SETELAN`);
  - `aktif` 0 with all three Telegram keys set (konfig_uji): `aktif()` is False; 1: True;
  - the controller refuses `batas_menit = "abc"` and `"-1"` (ValidationError, text "Harus angka 0 atau lebih.");
  - `status()` as Administrator with `_tg` faked to raise `RuntimeError`: `ok` True, `bot` None, `tg_galat` "RuntimeError", and `json.dumps(status())` contains neither the faked token nor the secret;
  - `status()` as a non-System-Manager (`setup.PERTAMINA_USER`): `frappe.PermissionError`;
  - `tes_kirim()` with `_tg` raising: `{"ok": False, ...}`, no exception.

- [ ] **Step 2: Run, expect FAIL** (bench free only): `bench --site bpt.localhost execute bpt.baca_manual._check` → fails at the `setelan` section (DocType missing).

- [ ] **Step 3: Implement.**
  - DocType JSON as in Interfaces; controller `SetelanKamera.validate` checks the four number fields: blank or a number >= 0 (`batas_menit` and `yakin_min` float, the other two int), else `frappe.throw("Harus angka 0 atau lebih.")` naming the field label.
  - `_conf(kunci, bawaan=None)`: if `kunci in SETELAN`, read `frappe.get_cached_doc("Setelan Kamera").get(SETELAN[kunci])` inside `try` (DocType missing before migrate: fall through); a value not `None`/`""` wins (dates as `str`); else `replikasi.konfig(kunci, bawaan)`.
  - `aktif()`: also `frappe.get_cached_doc("Setelan Kamera").aktif` truthy (missing DocType counts as 1).
  - Grep `bpt/` for other readers of the `SETELAN` keys (e.g. `kamera.py`) and route them through `baca_manual._conf`.
  - `_jaga_dev()`: mode in (`tunggal`, `sumber`) and `"System Manager" in frappe.get_roles()`, else `frappe.throw("Tidak diizinkan.", frappe.PermissionError)`.
  - `status()` `@frappe.whitelist(methods=["GET"])`: `_jaga_dev()`, then `{ok, aktif: aktif(), kunci_claude: bool, token: bool, rahasia: bool, grup: bool, bot: getMe username or None, webhook: {"host": urlparse(url).hostname, "galat": last_error_message, "tunggu": pending_update_count} or None, tg_galat: exception class name or None, claude_hari_ini: count of today's Baca Kamera rows with claude_token_masuk > 0, biaya_usd: round(tokens x HARGA[model], 4), menunggu: count status Menunggu}`. `HARGA = {model: (input, output) USD per MTok}` copied from `~/Desktop/Projects/pertamina/uji-banding/pemakaian.py`; unknown model: `biaya_usd` None. Telegram calls only when `token` is set.
  - `tes_kirim()` / `pasang()` `@frappe.whitelist(methods=["POST"])`: `_jaga_dev()`, then `uji_grup()` / `pasang_webhook()` in `try`; success `{ok: True, pesan: <their return>}`, failure `{ok: False, pesan: "Gagal: " + class name or the frappe.throw message}`; `frappe.clear_messages()` after a caught throw so no dialog follows.

- [ ] **Step 4: Run, expect PASS:** `bench --site bpt.localhost migrate` then `bench --site bpt.localhost execute bpt.baca_manual._check` → ends with its OK line.

- [ ] **Step 5: Commit** `feat(kamera): Setelan Kamera form overrides site config`.

### Task 2: Setelan Kamera screen (status box and buttons)

**Files:**
- Create: `bpt/bpt/doctype/setelan_kamera/setelan_kamera.js`

**Interfaces:**
- Consumes: `bpt.baca_manual.status`, `tes_kirim`, `pasang` (Task 1).

- [ ] **Step 1: Implement** `frappe.ui.form.on("Setelan Kamera", {refresh})`: call `status` with `freeze: false`, write the box into `status_html` with DOM nodes and `textContent` only (lines: Fitur (Aktif/Mati, and why: "kunci Claude belum diisi", "token bot belum diisi", "webhook belum dipasang"), Bot (@username or the error class), Webhook (host, last error), Hari ini (panggilan Claude, perkiraan biaya US$), Menunggu jawaban). A failed call writes "Status belum bisa dimuat." in the box (`error` callback; no dialog). Buttons `frm.add_custom_button("Tes kirim ke grup")` and `("Pasang webhook")` calling the POST methods, result via `frappe.show_alert({message, indicator: ok ? "green" : "orange"})`, then refresh the box. A line under the form: "Token bot dan kunci Claude diatur lewat make api-key."
- [ ] **Step 2: Verify in Desk** (bench free): `bench build --app bpt`, open `/desk/setelan-kamera` as Administrator: box shows, both buttons give an alert, no dialog; save a bad `batas_menit` shows the validation message (a form save message is the accepted Frappe behaviour).
- [ ] **Step 3: Commit** `feat(kamera): Setelan Kamera status box and buttons`.

### Task 3: Developer icon, sidebar and per-mode pruning

**Files:**
- Create: `bpt/desktop_icon/developer.json`, `bpt/workspace_sidebar/developer.json`, `bpt/public/icons/desktop_icons/{solid,subtle}/Developer.svg` (via `tools/desktop_icons.py`)
- Modify: `bpt/peran.py` (`SIDEBAR_ADMIN`, `SIDEBAR_DEMO` removed; new `DEVELOPER_MODE`; `boot`; `_check`), `bpt/blokir.py` (`SIDEBAR_TETAP`; `_check` if it asserts Pengguna for System Manager on the cloud), `bpt/setup.py` (`SISTEM_DEMO`, `_sidebar_sistem` now removes), `bpt/workspace_sidebar/bpt.json` (drop "Perusahaan (Paket)"), `bpt/workspace_sidebar/pengguna.json` (drop Bengkel), `tools/desktop_icons.py` (`MAP["Developer"] = "code"`, add to `BLUE`)

**Interfaces:**
- Produces: `peran.DEVELOPER_MODE: dict[str, tuple[str, ...]]` = `{"Setelan Kamera": ("tunggal", "sumber"), "Baca Kamera": ("tunggal", "sumber"), "Retest Demo": ("tunggal",), "SPBE Demo": ("tunggal",), "bengkel": ("sumber",), "Company": ("tunggal",), "Perangkat Lokasi": ("tunggal", "sumber"), "Status Replikasi": ("salinan",), "Arsip Replikasi": ("salinan",)}`.
- Sidebar `Developer` (`header_icon` "code", module BPT), in this order: Section "Kamera" (Setelan Kamera, Baca Kamera), "Demo" (Retest Demo, SPBE Demo), "Bengkel" (Bengkel page `bengkel`, Company labelled "Perusahaan (Paket)"), "Perangkat" (Perangkat Lokasi), "Replikasi" (Status Replikasi, Arsip Replikasi). Icon idx 10, roles System Manager, `link_type` Workspace Sidebar, label "Developer".

- [ ] **Step 1: Write the failing checks** in `peran._check`, replacing `sidebar_bpt`/`sidebar_sistem`'s Administrator asserts: a `sidebar_dev(mode)` helper builds a boot dict with the full Developer item list (sections included) as Administrator and returns the kept labels/links. Assert per mode: tunggal = Kamera(2), Demo(2), Bengkel(Company only), Perangkat; sumber = Kamera(2), Bengkel(bengkel only), Perangkat; salinan = Replikasi(2); "Salinan" (typo) = nothing and the `Developer` desktop icon removed from `desktop_icons`. Keep: owner and operator never see Company in BPT's sidebar (now simply absent), the System sidebar holds no "Retest Demo"/"SPBE Demo" after `setup._sidebar_sistem()`, the Pengguna sidebar JSON has no `bengkel` link.
- [ ] **Step 2: Run, expect FAIL:** `bench --site bpt.localhost execute bpt.peran._check`.
- [ ] **Step 3: Implement.** JSON files as in Interfaces (fresh `creation`/`modified` `2026-11-19 12:00:00.000000`; bump `modified` of `bpt.json` and `pengguna.json`). `boot`: in the second try, for key `"developer"` keep a Link only when `mode()` is in `DEVELOPER_MODE.get(link_to, ())` (a link not in the table stays: only listed items are mode-bound), then drop Section Breaks with no Link after them; when no Link is left pop the sidebar and drop the `Developer` desktop icon. Keep "an item of another shape is left alone". `_sidebar_sistem` removes the Demo section and the two links from the System sidebar when present (runs every migrate; Frappe re-syncs `system.json`, which no longer gets them). Add "Developer" to `SIDEBAR_TETAP`. Run `python3 tools/desktop_icons.py` (needs network) for the SVGs.
- [ ] **Step 4: Run, expect PASS:** `bench --site bpt.localhost migrate`, `bench --site bpt.localhost clear-cache`, then `bench --site bpt.localhost execute bpt.peran._check` and `bench --site bpt.localhost execute bpt.blokir._check` (both end with their OK lines).
- [ ] **Step 5: Commit** `feat: Developer menu for our team's tools`.

### Task 4: Docs, version, review

**Files:**
- Modify: `bpt/__init__.py` (0.0.39), `CLAUDE.md` (Navigation, App map `_sidebar_sistem`/`SIDEBAR_ADMIN`/Retest Demo sidebar lines, Packages' "Perusahaan (Paket)" path), `.claude/rules/kamera.md` (Setup: the form, the keys that stay in `make api-key`), `.claude/rules/blokir.md`, `.claude/rules/peran.md` (boot paragraph), `.claude/rules/bengkel.md` (where the page is)

- [ ] **Step 1:** Run agent `docs-sync` with the changed files; apply its findings.
- [ ] **Step 2:** Run agent `leak-hunter` on the branch diff (new whitelisted methods `status`, `tes_kirim`, `pasang`; boot pruning); fix and add replays to `_check`.
- [ ] **Step 3 (bench free):** `/run-checks` for peran, blokir, baca_manual, kamera, retest_demo, spbe_demo, bengkel; Desk crawl as Administrator (tunggal): Developer icon opens Setelan Kamera, every item opens with no dialog and no 4xx/5xx. Then `make up` locally in Docker (demo path) before any deploy.
- [ ] **Step 4:** Commit `docs: menu Developer`, push, open the PR (assignee marcoabelz, reviewer supportusahaai, no Claude attribution).
