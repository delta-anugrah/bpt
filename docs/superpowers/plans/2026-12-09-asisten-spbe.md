# Asisten PERTA PAS for SPBE and BPT Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans. Steps use checkbox (`- [ ]`) syntax.

**Goal:** One Asisten (renamed Asisten PERTA PAS) that serves BPT and SPBE users, each user locked to its own topics in
code, prompt and the voice token.

**Architecture:** A `TOPIK` table in `bpt/asisten.py` decides per topic its doctypes, tools and prompt part;
`topik(user)` picks the user's topics from its own roles and Setelan Akses; `allowed()`, the tool list, `run_tool`,
the system prompt and the context message are all cut to those topics. A new `ringkasan_spbe` tool reads gate data as
the user and the Laporan SPBE figures only for sample SPBEs.

**Tech Stack:** Frappe (bench `bpt-bench`, site bpt.localhost), Anthropic SDK (Claude Haiku), Gemini Live token.

**Spec:** `docs/superpowers/specs/2026-12-09-asisten-spbe-design.md`

## Global Constraints

- UI text Indonesian, repo text English, no em dash, Indonesian code names.
- The four locks of `.claude/rules/asisten.md` stay (read tools only, as the asker, module allow-list, `read_only()`).
- Boot never fails; no error dialog on a kept screen.
- Name: "Asisten PERTA PAS" for everyone (Abel 2026-12-09).
- `__version__` 0.0.66 -> 0.0.67 in this PR.

## Review Focus

1. A user holding BPT and SPBE roles where only one side's `asisten` is on: only that topic (`_check_topik`).
2. Administrator / System Manager (checks, our team): both topics, nothing refused that worked before (`_check`).
3. A forged `suara.alat` with the other topic's tool name: refused (`_check_topik`).
4. `terbuka` as list/dict/int in `tanya`, `sesi`, `alat`: no exception (`_check_topik`).
5. An SPBE whose gate row is not linked to its Plant Floor (`SPBE.plant_floor` empty): `ringkasan_spbe` gives site
   figures without gate figures, never another SPBE's (`_check_topik`).

---

### Task 1: Topics, the doctype lock, personal fields, `terbuka`

**Files:** Modify `bpt/asisten.py` (constants near `PERAN`, `_penanya`, `allowed`, `_cek`, `_link_boleh`,
`build_query`, `buka_dokumen`, `struktur_data`, `run_tool`, `laporan_boleh`, `_mulai`, `isi`); `bpt/akses.py` (helper).

**Interfaces (produces):**
- `TOPIK: dict[str, dict]` keys `bpt`, `spbe`; each `{"doctypes": frozenset, "tools": frozenset}`.
- `UMUM_TOOLS: frozenset`; `TANPA_FIELD: dict[str, frozenset]`; `HIDUP_DT` doctypes with `deleted_at`.
- `topik(user=None) -> frozenset[str]` (cached per request in `frappe.local.cache["bpt_asisten_topik"]`).
- `alat_boleh() -> frozenset[str]` (tool names for the session user).
- `akses.boleh_peran(fitur, roles, user=None) -> bool`: `boleh` over a given role subset.

- [ ] Step 1: `akses.boleh_peran`; `topik()`: Administrator or own System Manager row -> both; `bpt` when
  `boleh_peran("asisten", roles & PERAN_BPT_SET)`; `spbe` when `boleh_peran("asisten", r)` and
  `boleh_peran("data_kendaraan", r)` with r = own roles & {Pemilik SPBE, SPBE User, Pertamina, Pertamina MOR} (owner/operator
  still need Paket Max through PERLU_MAX).
- [ ] Step 2: `_penanya`: refuse (PermissionError, generic text) when `topik()` is empty; keep `_wajib_aktif` order.
- [ ] Step 3: `allowed()` intersect with the union of the topics' doctypes; `_cek` and `_link_boleh` refuse
  `TANPA_FIELD`; `buka_dokumen` drops them; `struktur_data` leaves them out; `build_query` adds
  `["deleted_at", "is", "not set"]` for `HIDUP_DT`; `laporan_boleh` empty without `bpt`.
- [ ] Step 4: `run_tool` refuses names outside `alat_boleh()`; `_mulai` keeps `terbuka` only if `str`, lists BPTs only
  with `bpt`.
- [ ] Step 5: `isi()` cover: sites by topic (BPT Plant Floors with `bpt`, SPBE ones with `spbe`), title default
  "Laporan PERTA PAS".

### Task 2: Prompt per topic, context, tools to the models

**Files:** `bpt/asisten.py` (`SYSTEM` -> `SYSTEM_UMUM` + `SYSTEM_BPT` + `SYSTEM_SPBE`, `sistem()`, `alat_model()`,
`_konteks`, `tanya`), `bpt/suara.py` (`deklarasi`, `setelan`).

**Interfaces:** `sistem(topik: frozenset) -> str`; `alat_model() -> list[dict]` (TOOLS filtered by `alat_boleh()`).

- [ ] Step 1: split the prompt; topic rule line; identity "Asisten PERTA PAS".
- [ ] Step 2: `tanya` sends `system=sistem(topik())`, `tools=alat_model()`; `suara` the same.
- [ ] Step 3: `_konteks`: BPT part only with `bpt`; SPBE part (sites, gate codes, latest visit day) with `spbe`.

### Task 3: `ringkasan_spbe` and opening SPBE pages

**Files:** `bpt/asisten.py` (`ringkasan_spbe`, `TOOLS`, `TOOL_FNS`, `_langkah`, `buka_halaman` `halaman`).

**Interfaces:** `ringkasan_spbe(plant_floor=None, dari=None, sampai=None) -> dict`; `HALAMAN_TOPIK`.

- [ ] Step 1: sites from `spbe_laporan._spbe()`, gate rows by `frappe.get_list("SPBE", {"plant_floor": ...})`, visit and
  override counts with `frappe.get_list` + HIDUP; scale only when `bpt_data_contoh` and `akses.boleh("spbe_live")`.
- [ ] Step 2: `buka_halaman(jenis="halaman", halaman=...)`: `HALAMAN_TOPIK`, `Page.is_permitted`, `akses.HALAMAN_FITUR`.

### Task 4: Setelan Akses, boot and the panel

**Files:** `bpt/akses.py` (`_SPBE` + asisten, suara; label), `bpt/patches/akses_asisten_spbe.py`, `bpt/patches.txt`,
`bpt/peran.py` (boot `bpt_asisten_topik`), `bpt/public/js/asisten.bundle.js` (mount on the boot list, title).

- [ ] Step 1: defaults + patch (pattern of `akses_spbe_live`).
- [ ] Step 2: boot list (fail closed `[]`), panel mounts on it, title "Asisten PERTA PAS".

### Task 5: Checks, docs, version, review

- [ ] `_check_topik` (Review Focus 1-5, personal fields, sample vs real SPBE, prompt markers per user, locked Gemini
  setup per user); update `asisten._check`, `peran._check`, `suara._check`, `akses._check` where they assert the old
  refusal or the old label.
- [ ] Run: `asisten._check`, `asisten._check_topik`, `suara._check`, `akses._check`, `peran._check`, `blokir._check`,
  `kunci_api._check`, `node tools/asistentest.mjs`, `node tools/asisten_desk.mjs`; `_uji_jailbreak` (real Claude, if
  the key is set).
- [ ] Docs (`asisten.md`, `peran.md`, CLAUDE.md, `deploy-prep.md`, TODO), version 0.0.67, `docs-sync`, `leak-hunter`.
