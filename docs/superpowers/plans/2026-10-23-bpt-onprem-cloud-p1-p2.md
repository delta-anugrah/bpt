# BPT Hybrid P1 (remainder) + P2: Implementation Plan

> **Status: done (2026-10-23/24).** The P1 remainder and P2 were built and tested on branch `feat/bpt-onprem-cloud`.
> The boxes below are not re-ticked; read this as the original plan. Where it differs from the code, the code and
> `.claude/rules/replikasi.md` win.

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** The replication foundation (mode switch, the `REPLIKA` allowlist table, save as-is) plus the whole cloud side (a
commit-ordered change log, the `tarik` endpoint with guard layers 4 and 5, the audit log). All of it stays off while the site
config `bpt_mode` is not set.

**Architecture:** Package `bpt/replikasi/`: `__init__` (mode, config, audit), `skema` (`REPLIKA` and the SQL readers
generated from it), `simpan` (upsert without controllers), `log` (DocType `Log Replikasi`, the recorder through doc_events
`"*"`, the `GET_LOCK` sequencer, initial fill, cleanup), `sumber` (the `tarik` endpoint, layer 5, clients), `auth` (layer 4).
Sites without `bpt_mode` (dev, demo) run as they do now. Every module has a `_check()`; whatever concerns authentication
is tested through real WSGI requests.

**Tech Stack:** Frappe `2231252`, ERPNext `83f5c03`, MariaDB 11.8.9 (Abel's bench) / 12.2.2 (Jesse's), Python 3.14,
mysqlclient, `cryptography` 46 (already shipped with Frappe), werkzeug test `Client`.

**Spec:** `docs/superpowers/specs/2026-10-23-bpt-onprem-cloud-design.md` (revision 2). P1 remainder = §12 row P1 minus
§15 no. 7, 9, 10, 11, 13 (done, `913c049`): the replication foundation and no. 12. P2 = §12 row P2.

**Differences from the spec** (decided here, written back to the spec in Task 13):

1. The log recorder uses doc_events `"*"`: `on_change`, `after_delete`, `after_rename` (spec: `after_insert`,
   `on_update`, `on_trash`, `after_rename` per DocType). In Frappe 2231252 `on_change` also runs on insert and
   `doc.db_set`, `after_delete` still runs when `on_trash` is skipped, and `"*"` makes `REPLIKA` the only list.
2. `ringkasan` and `daftar` (reconciliation) move to the P3 plan, built together with their user. The shape of the partitions
   depends on how the matching is done, and its cost is only measured in P4. In P2 `METODE` is just `tarik`.
3. Clients are registered per user in one key `bpt_replikasi_klien` (certificate fingerprint + IP), not a flat
   `bpt_replikasi_ip`, because every copy (central, MOR) has its own IP.
4. The replication user has no password at all (spec: a random password that is not stored). The effect is the same, and layer 4
   refuses that user's cookie sessions.
5. The confirmed cursor is kept in Redis, not the DB: `frappe.db.set_default` clears the whole site cache
   (`frappe/defaults.py` `_clear_cache`), and this is written every minute. If Redis is empty, cleanup only waits
   until the next pull.
6. Addition: cleanup never deletes the row with the newest number (the `urutan` number must never go backwards), and
   `tarik` refuses a cursor larger than the source's last number (a sign the cloud was restored from an old backup).
7. Addition: `log.isi_awal()` records every record that already exists when the cloud enters mode sumber, so the on-prem
   initial load (§6.5) goes through `tarik` alone.

## Global Constraints

- Off by default: without `bpt_mode`, the site behaves exactly as it does now. The only visible change:
  `_pindah` raises `modified`/`modified_by` of Tabung LPG (spec §15 no. 1).
- `bpt_mode` is only `tunggal` (or empty), `sumber`, `salinan`. Any other value fails closed: every check is written
  as exactly `mode() == "<value>"`, and migrate refuses an unknown mode.
- Allowlist: what is not listed in `REPLIKA` is not sent. SQL columns come only from `REPLIKA` (backticked), values
  only through `%s` parameters, no `select *`.
- Never sent: `owner`, `modified_by`, `_comments`, `_assign`, `_liked_by`, `_user_tags`, `_seen`,
  `do_terakhir`, `warehouse`, costs (`hour_rate`, `workstation_costs`), `operator`.
- Errors to the client are generic: HTTP status + request id. The real reason is only in the `bpt.replikasi` log. The log holds
  counts, document names, durations; never record contents, secrets or PEM.
- Test authentication through real HTTP requests (`frappe.app.application` + werkzeug `Client`), not by calling the hook
  directly. The pattern is `bpt/replikasi/auth.py::_check`: commit before each request, a throwaway user, cleanup in
  `finally`. Other `_check`s are rolled back.
- `konfig_uji()` is used only in `_check`, never in running code. The parts of a `_check` that commit only run on a
  tunggal site with an empty `Log Replikasi` table, so real data is never numbered.
- Indonesian names, English comments and docstrings, Indonesian UI text without `__()`. Python 3.14, ruff, tabs, lines
  ≤ 110. A new module opens with a docstring saying why the module exists (`.claude/rules/code-style.md`).
- No `developer_mode`: DocType JSON is written by hand, `modified` is bumped, Select starts with a blank option
  (`.claude/rules/frappe-json.md`).
- After editing `hooks.py`: ask Abel to restart `bench start` in his terminal, then `bench --site bpt.localhost
  clear-cache`, then run the checks. Do not delete a hooked function before that.
- No `bench new-site`/`drop-site`; do not touch sawit (`~/Desktop/frappe-bench`, `pks.localhost`,
  `autoerp.localhost`).
- This machine's bench: `$BPT_BENCH` = `~/Desktop/Projects/pertamina/bpt-bench`, site `bpt.localhost`. Every `bench`
  command runs from that folder. Lint: `uvx ruff check <changed files>` and `uvx ruff format --check
  <changed files>`.
- Conventional Commits in English, no Claude attribution line. No push.

## Review Focus

1. The sequencer waits for or skips transactions that have not committed (a big DO, the seed). It should run at once,
   number only what has committed, and whatever commits late gets a larger number. Tested in Task 9 Step 1 (second
   connection).
2. Administrator has every role, including `Replikasi BPT` (`frappe.get_roles("Administrator")`). Layer 4 must not
   treat it as a replication user; if it does, Administrator's Desk dies. Tested in Task 11 Step 1 item 6.
3. A rename that crosses a page boundary. An old name that no longer exists on this page because it is renamed on the next
   page must not be sent as `hapus` (on-prem would archive it, and then the rename fails). Tested in
   Task 12 Step 1.
4. A GET in Frappe is rolled back at the end of the request (`frappe/app.py` `sync_database`). The numbers from the sequencer must be committed
   explicitly, otherwise they are lost and the on-prem cursor jumps. Tested in Task 12 Step 2.
5. Log cleanup removes the row with the largest number, `max(urutan)` goes backwards, then a number is reused below the on-prem
   cursor: new data is never pulled. Tested in Task 10 Step 1.

---

## Phase P1 (remainder)

### Task 1: Mode switch; `bpt_buka_semua` only in mode tunggal

Spec §15 no. 12, T22.

**Files:**
- Modify: `bpt/replikasi/__init__.py` (now empty)
- Modify: `bpt/blokir.py` (`buka`, `_check`), `bpt/setup.py` (`ensure_setup`, first line)
- Docs: `.claude/rules/blokir.md` (escape hatch), `.claude/skills/blokir-access/SKILL.md:62`

**Interfaces:**
- Produces:
  - `bpt.replikasi.MODE = ("tunggal", "sumber", "salinan")`
  - `konfig(kunci: str, bawaan=None)`: the value from `_UJI` if the key is there (`None` = treated as not
    set), otherwise `frappe.conf.get(kunci, bawaan)`.
  - `mode() -> str`: `konfig("bpt_mode") or "tunggal"`; an unknown value is returned as it is.
  - `pastikan_mode() -> None`: `frappe.throw(..., frappe.ValidationError)` if `mode()` is not a member of `MODE`.
  - `konfig_uji(**nilai)`: a context manager, may be nested, puts `_UJI` back as it was in `finally`.

- [ ] **Step 1: Write the failing check** in `bpt/replikasi/__init__.py`, after the module docstring (why: one
  image, three roles, spec §4):

```python
def _check():
	"""Self-check, no writes: `bench --site bpt.localhost execute bpt.replikasi._check`."""
	from bpt import blokir

	assert mode() in MODE, f"bpt_mode {mode()!r} is not one of {MODE}: fix site_config.json"
	with konfig_uji(bpt_mode=None):
		assert mode() == "tunggal"
		with konfig_uji(bpt_mode="sumber"):
			assert mode() == "sumber"
		assert mode() == "tunggal"  # a nested value comes back
	with konfig_uji(bpt_mode="sumbr"):
		assert not blokir.buka()  # a typo fails closed
		try:
			pastikan_mode()
			raise AssertionError("an unknown bpt_mode passed pastikan_mode")
		except frappe.ValidationError:
			frappe.clear_messages()
	with konfig_uji(bpt_buka_semua=1, bpt_mode=None):
		assert blokir.buka()
		for m in ("sumber", "salinan"):
			with konfig_uji(bpt_mode=m):
				assert not blokir.buka(), f"bpt_buka_semua lifted the blocks in mode {m}"
	return "ok"
```

- [ ] **Step 2: Run** `bench --site bpt.localhost execute bpt.replikasi._check`. It must fail (`NameError`).
- [ ] **Step 3: Implement.** `konfig`, `mode`, `pastikan_mode`, `konfig_uji`. `blokir.buka()` becomes
  `bool(konfig("bpt_buka_semua")) and mode() == "tunggal"` (comment: on the cloud or a copy, one config key would
  open every block, §15 no. 12). `setup.ensure_setup()` calls `pastikan_mode()` first of all, so migrate
  fails hard before writing anything. `blokir._check`, before `if buka()`: assert `not (konfig("bpt_buka_semua")
  and mode() != "tunggal")` with the message "bpt_buka_semua has no effect in mode …: remove it from site_config.json".
- [ ] **Step 4: Run** `bpt.replikasi._check` → `ok`, `bpt.blokir._check` → finishes without error.
- [ ] **Step 5: Docs.** `blokir.md` and `blokir-access/SKILL.md:62`: the escape hatch only works in mode tunggal; in
  sumber/salinan it is ignored and `blokir._check` fails if the key is there.
- [ ] **Step 6: Commit**

```bash
git add bpt/replikasi/__init__.py bpt/blokir.py bpt/setup.py .claude/rules/blokir.md .claude/skills/blokir-access/SKILL.md
git commit -m "feat(replikasi): bpt_mode switch; bpt_buka_semua only on a standalone site"
```

### Task 2: Remaining P1 checks (old names, security settings)

T18 ("old names not yet scanned") and T21 ("no `_check` asserts").

**Files:**
- Modify: `bpt/utils.py` (new function + `_check`), `bpt/replikasi/auth.py` (`_check`)

**Interfaces:**
- Produces: `utils.nama_tidak_aman() -> list[tuple[str, str]]`: (doctype, name) of Workstations, Plant Floors and
  Workstation Types whose `name` or name fields (`NAMA_FIELD`) hold a character from `NAMA_HTML`.

- [ ] **Step 1: Write the check.** In `utils._check`, before `return`:

```python
	assert not nama_tidak_aman(), f"stored names with HTML characters: {nama_tidak_aman()[:5]}; rename them"
	# the scan bites: a name written past validate, as data stored before nama_aman would be
	wt = frappe.get_all("Workstation Type", limit=1, pluck="name")[0]
	frappe.db.sql("update `tabWorkstation Type` set workstation_type = %s where name = %s", ("A<b>", wt))
	assert ("Workstation Type", wt) in nama_tidak_aman()
	frappe.db.rollback()
```

  At the start of `replikasi.auth._check`: assert System Settings `allow_error_traceback` and OAuth Settings
  `enable_dynamic_client_registration` are 0, message "run migrate: setup._ensure_brand turns it off".
- [ ] **Step 2: Run** `bpt.utils._check` → fails (`NameError`). `bpt.replikasi.auth._check` → `ok` (the settings
  are already 0; this is a guard so it does not come back).
- [ ] **Step 3: Implement** `nama_tidak_aman()`.
- [ ] **Step 4: Run** both → `ok`.
- [ ] **Step 5: Commit** `test(security): scan stored station/BPT names; assert tracebacks and OAuth registration stay off`

### Task 3: The `REPLIKA` allowlist table (`bpt/replikasi/skema.py`)

Spec §5.

**Files:**
- Create: `bpt/replikasi/skema.py`

**Interfaces:**
- Produces:
  - `STANDAR = ("name", "creation", "modified", "docstatus", "idx")`
  - `REPLIKA: dict[str, dict]`, in dependency order. Per DocType: `field` (sent), `tidak` (deliberately not sent),
    optional `anak` (`{fieldname: child DocType}`).
  - `ANAK: dict[str, dict]`: child DocTypes with `field` and `tidak`.
  - `TERLARANG: tuple[str, ...]`: keys that must never appear anywhere.
  - `kolom(doctype: str) -> tuple[str, ...]`: `STANDAR + field` (parent or child).
  - `baca(doctype: str, nama: list[str]) -> list[dict]`: the current state of parent documents, ordered by `name`. Children
    are nested in their fieldname, ordered by `idx`, with keys `kolom(anak)`. A name that does not exist is skipped. Values as they are
    from the DB (datetime, Decimal, timedelta); JSON serialization is the caller's job. A DocType outside `REPLIKA` or a child
    DocType → `frappe.ValidationError`.

The table contents, copied exactly. Workstation `description` and `total_working_hours` are not mentioned in the spec, so they go into
`tidak` (free text and working hours, not used by BPT Live):

```python
REPLIKA = {
	"Workstation Type": {"field": ("workstation_type", "description"), "tidak": ("hour_rate", "workstation_costs")},
	"Plant Floor": {
		"field": ("floor_name", "company", "bpt_kode", "bpt_kota", "bpt_wilayah", "bpt_target_harian",
			"bpt_operator_keliling", "bpt_data_contoh", "bpt_lintang", "bpt_bujur", "bpt_mor"),
		"tidak": ("warehouse",),
	},
	"Workstation": {
		"field": ("workstation_name", "workstation_type", "plant_floor", "status", "production_capacity", "bpt_stasiun",
			"bpt_jumlah_operator", "bpt_mati_sejak"),
		"tidak": ("description", "hour_rate", "working_hours", "holiday_list", "on_status_image", "off_status_image",
			"warehouse", "total_working_hours", "disabled", "workstation_costs"),
	},
	"Tabung LPG": {
		"field": ("tabung_code", "kode_pabrikan", "no_seri", "tahun_pembuatan", "berat_tertulis", "status",
			"retest_terakhir", "bpt_terakhir", "retest_berikutnya", "jumlah_retest"),
		"tidak": ("do_terakhir",),
	},
	"Retest Tabung": {
		"field": ("tabung", "plant_floor", "waktu_baca", "tanggal", "retest_ke", "kelas", "status", "alasan_afkir",
			"jalur_pas", "source", "bocor_awal", "valve_diganti", "p1", "p2", "persen_pengembangan", "tebal_plat",
			"berat_tertulis", "berat_aktual", "jumlah_plat", "berat_akhir", "kode_stempel", "stempel_terbaca",
			"tebal_cat", "torsi_valve"),
		"anak": {"jejak_proses": "Jejak Proses Tabung"},
		"tidak": (),
	},
	"Downtime Entry": {
		"field": ("naming_series", "workstation", "from_time", "to_time", "downtime", "stop_reason", "remarks"),
		"tidak": ("operator",),
	},
}
ANAK = {"Jejak Proses Tabung": {"field": ("langkah", "stasiun", "waktu", "sumber", "hasil", "status", "bukti"), "tidak": ()}}
TERLARANG = ("owner", "modified_by", "_comments", "_assign", "_liked_by", "_user_tags", "_seen", "do_terakhir",
	"warehouse", "hour_rate", "workstation_costs", "operator")
```

- [ ] **Step 1: Write the failing check.** `skema._check()`, no writes:
  - per DocType in `REPLIKA` and `ANAK`: every `field` exists in `frappe.get_meta(dt)`; `field` and `tidak` do not
    overlap; every meta field whose fieldtype is not in `frappe.model.display_fieldtypes` is in `field`, `anak`
    or `tidak` (message "classify <dt>.<field> in skema.REPLIKA (field or tidak)"); every `anak` is a field
    `Table` whose `options` = a DocType in `ANAK`;
  - no member of `TERLARANG` in any `kolom()`;
  - `baca("Retest Tabung", [r])` (r from the seed; if none: "run bpt.setup.seed_demo first"): one dict,
    keys = `set(kolom("Retest Tabung")) | {"jejak_proses"}`, each child's keys = `set(kolom("Jejak Proses Tabung"))`,
    the child's `idx` rising, `tanggal` equal to `frappe.db.get_value`;
  - `baca("Retest Tabung", ["RTB-TIDAK-ADA"]) == []`; `baca("User", ...)` and `baca("Jejak Proses Tabung", ...)`
    raise `frappe.ValidationError`.
- [ ] **Step 2: Run** `bench --site bpt.localhost execute bpt.replikasi.skema._check` → fails.
- [ ] **Step 3: Implement** the table, `kolom`, `baca`: one SELECT per table, columns from `kolom()`, `name in %s`; children
  `parenttype = %s and parentfield = %s and parent in %s order by parent, idx`.
- [ ] **Step 4: Run** → `ok`. If there is an ERPNext or custom field on the site that is not classified yet, put it
  in `tidak` (safe by default) and write the reason in a comment.
- [ ] **Step 5: Commit** `feat(replikasi): REPLIKA allowlist and generated reader`

### Task 4: Save as-is (`bpt/replikasi/simpan.py`)

Spec §6.3 "Save as-is", §15 no. 4.

**Files:**
- Create: `bpt/replikasi/simpan.py`

**Interfaces:**
- Consumes: `skema.REPLIKA`, `skema.ANAK`, `skema.kolom`, `skema.baca` (Task 3).
- Produces: `simpan(doctype: str, rekaman: list[dict], oleh: str) -> list[str]`. Upserts parent rows (the shape of
  `skema.baca` after going through JSON), returns the names written. The rules:
  - columns are only `kolom(doctype)` plus `owner` and `modified_by` (both = `oleh`); other keys in the input are ignored
    (validation and logging of them are P3);
  - `creation`, `modified`, `docstatus`, `idx` from the input are kept;
  - `None` in a column of type `Int`, `Long Int`, `Float`, `Currency`, `Percent`, `Check` becomes `0` (the column is NOT NULL,
    see the comment in `setup._buat_retest`);
  - children are replaced whole per parent: delete `parent in %s` + `parenttype` + `parentfield`, then insert; `parent`,
    `parenttype`, `parentfield` are filled by simpan, not from the input;
  - SQL `insert … on duplicate key update`, chunks of 500 rows;
  - no controller, doc_events, `frappe.get_doc`, cache, or commit is called;
  - a DocType outside `REPLIKA`, a child DocType, or a row without `name` → `frappe.ValidationError`.

- [ ] **Step 1: Write the failing check.** `simpan._check()`, rollback in `finally`, needs the seed:
  1. Round trip: `asli = frappe.parse_json(frappe.as_json(skema.baca("Retest Tabung", [r])))[0]`; change `name`
     to `"RTB-9999990"` (assert it does not exist yet) and the child names to `f"RTB-9999990-{idx:02d}"`; `simpan(...,
     oleh="cek-simpan@contoh.invalid")`; the `baca` result (through the same JSON) must equal exactly what was sent;
     `owner` and `modified_by` in the table = `cek-simpan@contoh.invalid`.
  2. No retest side effects: `jumlah_retest`, `status`, `modified` of its Tabung LPG do not change.
  3. No station side effects: a seeded Workstation (Production) is saved with `status = "Problem"`,
     `bpt_mati_sejak = None`, its old `modified`. The number of Downtime Entries and User Permissions is the same, `bpt_mati_sejak`
     stays empty, `modified` equals what was sent.
  4. Save RTB-9999990 again with 2 children → only 2 child rows remain.
  5. A Tabung LPG with extra keys `"do_terakhir": "DN-PALSU"` and `"owner": "orang@luar.invalid"` →
     `do_terakhir` in the table does not change, `owner` = `oleh`.
  6. `"jumlah_plat": None` in Retest Tabung → stored as `0`.
  7. `simpan("User", ...)`, `simpan("Jejak Proses Tabung", ...)`, a row without `name` → `frappe.ValidationError`.
- [ ] **Step 2: Run** `bench --site bpt.localhost execute bpt.replikasi.simpan._check` → fails.
- [ ] **Step 3: Implement** `simpan`. Column types from `frappe.get_meta(doctype)`; `docstatus` and `idx` are integers.
- [ ] **Step 4: Run** `simpan._check` and `skema._check` → `ok`.
- [ ] **Step 5: Commit** `feat(replikasi): simpan, upsert as-is without controllers`

### Task 5: `_pindah` raises `modified`

Spec §15 no. 1, the P1 part. Its log recording is in Task 8.

**Files:**
- Modify: `bpt/pengiriman.py` (`_pindah`, `_check`)

- [ ] **Step 1: Write the failing check.** In `pengiriman._check`, before `dn.submit()`:
  `sebelum = dict(frappe.get_all("Tabung LPG", filters={"name": ("in", siap)}, fields=["name", "modified"],
  as_list=True))`. After it:

```python
		for name, modified, oleh in frappe.get_all("Tabung LPG", filters={"name": ("in", siap)},
				fields=["name", "modified", "modified_by"], as_list=True):
			assert modified > sebelum[name] and oleh == "Administrator", "shipping must touch modified (design §15 item 1)"
```

- [ ] **Step 2: Run** `bpt.pengiriman._check` → `AssertionError: shipping must touch modified`.
- [ ] **Step 3: Implement.** The UPDATE in `_pindah` also sets `modified = %s, modified_by = %s` with
  `frappe.utils.now()` and `frappe.session.user`. Comment: without it, sync and reconciliation do not see
  DO shipments and cancellations.
- [ ] **Step 4: Run** → `ok`.
- [ ] **Step 5: Commit** `fix(pengiriman): moving cylinders on a DO updates modified`

### Task 6: Close phase P1

**Files:**
- Create: `.claude/rules/replikasi.md` (frontmatter `paths: ["bpt/replikasi/**"]`)
- Modify: `CLAUDE.md` (Commands, App map `bpt/replikasi/`), `.claude/skills/run-checks/SKILL.md`,
  `.claude/agents/docs-sync.md` (map: `bpt/replikasi/` → `replikasi.md`), spec (Status)

- [ ] **Step 1: Docs.** `replikasi.md`: `bpt_mode` and failing closed, `konfig_uji` only in `_check`, the `REPLIKA`
  rules (allowlist, mandatory classification, generated SQL, `TERLARANG`), the `simpan` rules. CLAUDE.md Commands:
  `bpt.replikasi._check`, `bpt.replikasi.skema._check`, `bpt.replikasi.simpan._check`. run-checks: `bpt/replikasi/`
  → `replikasi`, `replikasi.skema`, `replikasi.simpan`, `replikasi.auth`, `blokir`. Spec Status: P1 done.
- [ ] **Step 2: Agent `docs-sync`** with the file list of Tasks 1–5; fix its findings.
- [ ] **Step 3: Lint** the Python files changed in Tasks 1–5 (Global Constraints).
- [ ] **Step 4: `/run-checks changed`.** Must pass: `replikasi`, `replikasi.skema`, `replikasi.simpan`,
  `replikasi.auth`, `blokir`, `peran`, `pengiriman`, `utils`, `seed`. Report the table.
- [ ] **Step 5: Commit** `docs: replikasi rules and P1 checks`

---

## Phase P2

### Task 7: DocType `Log Replikasi` and its recorder

Spec §6.1.

**Files:**
- Create: `bpt/bpt/doctype/log_replikasi/__init__.py`, `log_replikasi.json`, `log_replikasi.py` (an empty class
  like `tabung_lpg.py`)
- Create: `bpt/replikasi/log.py`
- Modify: `bpt/hooks.py` (`doc_events`)

**Interfaces:**
- Consumes: `replikasi.mode()` (Task 1), `skema.REPLIKA` (Task 3).
- Produces:
  - DocType `Log Replikasi`: module BPT, `autoname: "autoincrement"` (column `name` bigint + sequence
    `log_replikasi_id_seq`, `frappe/database/sequence.py`), `read_only: 1`, `in_create: 1`, no permissions
    (only Administrator can open it), not in the sidebar. Fields: `ref_doctype` (Data), `nama` (Data), `jenis`
    (Select `"\nsimpan\nhapus\nganti_nama\ngabung"`), `nama_lama` (Data, `search_index`), `urutan` (Long Int,
    `search_index`). An example of the JSON structure is `bpt/bpt/doctype/tabung_lpg/tabung_lpg.json`.
  - `log.JENIS = ("simpan", "hapus", "ganti_nama", "gabung")`; `gabung` = a rename with merge.
  - `catat(doctype: str, nama: str, jenis: str = "simpan", nama_lama: str | None = None) -> None`: a no-op unless
    `mode() == "sumber"` and `doctype` is in `REPLIKA` (not a child). One INSERT with
    `` nextval(`log_replikasi_id_seq`) ``, `urutan` empty, in the caller's transaction.
  - `catat_banyak(doctype: str, nama: Iterable[str], jenis: str = "simpan") -> None`: the same, a multi-row INSERT per
    1,000.
  - `catat_doc(doc, method=None, *args) -> None`: the doc_events `"*"` handler. `on_change` → `simpan` (skipped if
    `doc.flags.in_delete`); `after_delete` → `hapus`; `after_rename` (`args` = old, new, merge) → `ganti_nama` or
    `gabung`, `nama` = new, `nama_lama` = old. A child document is recorded as a `simpan` of its parent.

- [ ] **Step 1: Write the failing check.** `log._check()` part 1 (rollback):
  - mode tunggal: save a seeded Workstation again → `max(name)` of Log Replikasi does not change;
  - inside `konfig_uji(bpt_mode="sumber")`:
    - a Workstation status changed → there is a row (`Workstation`, name, `simpan`);
    - a new Retest Tabung (`frappe.get_doc`, measurement values copied from one seeded result) → a row for that Retest Tabung
      and for its Tabung LPG (`after_insert` saves it);
    - Workstation Type `"Cek Log A"` created, renamed (`force=True`) to `"Cek Log B"`, then deleted → rows `simpan`
      A, `ganti_nama` (name B, nama_lama A), `hapus` B;
    - `rt.jejak_proses[0].db_set("hasil", "x")` → a `simpan` row for the parent Retest Tabung;
    - a new ToDo → no row;
    - `catat_banyak("Tabung LPG", <3 names>)` → 3 rows; `catat_banyak("Jejak Proses Tabung", ...)` and
      `catat_banyak("User", ...)` → 0 rows.
- [ ] **Step 2: Run** `bench --site bpt.localhost execute bpt.replikasi.log._check` → fails.
- [ ] **Step 3: Implement** the DocType (hand-written JSON, `creation`/`modified` the time of writing), `log.py` (docstring: why the
  log is commit-ordered, §6.1), and the hooks:

```python
doc_events = {
	# the change log of the hybrid split (bpt/replikasi/log.py): REPLIKA doctypes only, mode sumber only.
	# on_change also fires on insert and doc.db_set; after_delete also when on_trash is skipped
	"*": {
		"on_change": "bpt.replikasi.log.catat_doc",
		"after_delete": "bpt.replikasi.log.catat_doc",
		"after_rename": "bpt.replikasi.log.catat_doc",
	},
	# ... the existing entries stay as they are
```

- [ ] **Step 4: Migrate and restart.** `bench --site bpt.localhost migrate`; ask Abel to restart `bench start`;
  `bench --site bpt.localhost clear-cache`.
- [ ] **Step 5: Run** `log._check` → `ok`; `blokir._check` and `peran._check` still pass.
- [ ] **Step 6: Commit** `feat(replikasi): Log Replikasi and the change recorder`

### Task 8: Write paths that skip hooks

Spec §6.1 "explicitly on the paths that skip hooks", §15 no. 1.

**Files:**
- Modify: `bpt/pengiriman.py` (`_pindah`), `bpt/setup.py` (`_bulk`, `_seed_stok`, `_pastikan_situs`),
  `bpt/stok.py` (`ensure_masters`), `bpt/replikasi/simpan.py` (`simpan`), `bpt/replikasi/log.py`

**Interfaces:**
- Consumes: `log.catat`, `log.catat_banyak` (Task 7).
- Produces:
  - `log.TULIS_TERCATAT: dict[tuple[str, str], str]`: (path relative to the repo, matching text) → the reason it is safe.
  - `log._pindai(teks: str) -> list[str]`: snippets in `teks` that write to a `REPLIKA`/`ANAK` DocType. Patterns
    (case-insensitive): SQL `update|insert into|delete from|replace into` + `` `tab<DocType>` ``;
    `frappe.db.set_value|delete|bulk_insert("<DocType>"`; `_bulk("<DocType>"`; write SQL to `` `tab{ `` (a dynamic
    table name); `frappe.qb.update(`.
  - `log.tulis_tak_tercatat() -> list[str]`: `_pindai` over `bpt/**/*.py` and `deploy/**/*.py`, minus
    `TULIS_TERCATAT`, in the form `"path: text"`.

- [ ] **Step 1: Write the failing check.** Additions to `log._check` part 1 (sumber through `konfig_uji`, rollback):
  - `pengiriman._pindah(frappe._dict(bpt_tabung=[<2 Tabung Siap Kirim>]), ("Siap Kirim", None), ("Beredar",
    "DN-CEK"))` → 2 Tabung LPG rows;
  - `setup._bulk("Workstation Type", [{"name": "Cek Bulk", "workstation_type": "Cek Bulk", "creation": now,
    "modified": now, "owner": "Administrator", "modified_by": "Administrator", "docstatus": 0}])` → 1 row;
  - `simpan.simpan("Workstation Type", [...], "Administrator")` → 1 row;
  - `_pindai("frappe.db.sql('update `tabRetest Tabung` set a = 1')")` → 1 snippet (the scanner bites);
  - `assert not tulis_tak_tercatat()`, message "log it with log.catat/catat_banyak, then add it to TULIS_TERCATAT
    with the reason".
- [ ] **Step 2: Run** `log._check` → fails.
- [ ] **Step 3: Implement.**
  - `_pindah`: `log.catat_banyak("Tabung LPG", ada)` after the UPDATE.
  - `_bulk`: `log.catat_banyak(doctype, [r["name"] for r in rows])`. Children are ignored by `catat_banyak`; their parent is
    recorded through the parent's `_bulk`. This also covers `deploy/droplet/seed_panjang.py` (through `_seed_situs`).
  - `_seed_stok`: pick the names first, UPDATE per name, `catat_banyak`.
  - `_pastikan_situs` and `stok.ensure_masters`: `log.catat("Plant Floor", pf)` after `set_value` (its `modified`
    changes too).
  - `simpan`: `log.catat_banyak(doctype, nama)` at the end (a no-op on a copy; on the source, an import of old data is also
    recorded).
  - `TULIS_TERCATAT` holds every scanner finding with its reason. Expected: the UPDATE in `_pindah` (logged) and
    two `set_value`s in `pengiriman._check` (rollback); three `_bulk`s, the UPDATE in `_seed_stok` and the Plant Floor `set_value`
    in `setup.py` (logged); the Plant Floor `set_value` in `stok.py` (logged); the key 4 probe in `asisten.py`
    (refused/rollback); the Task 2 probe in `utils.py` (rollback); the dynamic SQL in `simpan.py` (logged); `frappe.qb.update`
    in `blokir.py` (a DocType table, not REPLIKA); the scanner probe in `log.py` itself (a test string). Any other finding
    is moved to a logged path; do not add to the table without a reason.
- [ ] **Step 4: Run** `log._check`, `pengiriman._check`, `setup._check_seed` → `ok`.
- [ ] **Step 5: Commit** `feat(replikasi): log the writes that skip doc_events; scan for new ones`

### Task 9: The sequencer

Spec §6.1 "Sequencer".

**Files:**
- Modify: `bpt/replikasi/log.py`

**Interfaces:**
- Produces:
  - `log.KUNCI = "bpt_replikasi_urutan"` (the `GET_LOCK` name).
  - `log.urutan_terakhir() -> int`: `coalesce(max(urutan), 0)`.
  - `log._beri_urutan(maks: int = 50_000) -> int`: in the running transaction, read (consistent read, no lock) the names
    of rows with `urutan is null` ordered by `name`, at most `maks`; give them numbers `urutan_terakhir() + 1 …` through an
    UPDATE per primary key (chunks of 1,000, `case name when … end where name in …`). **Never** UPDATE
    with `where urutan is null`: that range scan waits for the row locks of other transactions that have not committed. Returns
    the number of rows numbered.
  - `log.urutkan(maks: int = 50_000) -> int`: `select get_lock(KUNCI, 0)`; if busy return 0 without waiting;
    if acquired: `frappe.db.commit()` (a new snapshot), `_beri_urutan`, `frappe.db.commit()`, `release_lock` in
    `finally`.

- [ ] **Step 1: Write the failing check.** `log._check` part 2, **commit**. Precondition: a tunggal site (the real
  config) and an empty Log Replikasi table, message "Log Replikasi has rows or the site is not tunggal: look before
  running the check". `finally`: delete every log row with `name >= awal` on both connections, commit, close the
  second connection.
  - Rollback first: `catat` 3 rows (sumber through `konfig_uji`) → `_beri_urutan() == 3`, the numbers consecutive from
    `urutan_terakhir() + 1` following `name`; the second call `== 0`; rollback.
  - A second connection with the site credentials: `db2 = frappe.database.get_db(host=frappe.conf.db_host,
    port=frappe.conf.db_port, user=frappe.conf.db_user, password=frappe.conf.db_password,
    cur_db_name=frappe.conf.db_name)`. db2 inserts one log row like `catat`, **not yet committed**.
  - Main connection: `catat` one row, commit, `set session innodb_lock_wait_timeout = 1`, then:

```python
		mulai = time.monotonic()
		assert urutkan() == 1, "only the committed row gets a number"
		assert time.monotonic() - mulai < 1, "the sequencer waited for an open transaction"
```

  - db2 commits → `urutkan() == 1`, and the number of db2's row is larger than the main row's number.
  - db2 `select get_lock(KUNCI, 0)` → `urutkan() == 0` without waiting; db2 `release_lock`.
- [ ] **Step 2: Run** `log._check` → fails (`AttributeError: urutkan`).
- [ ] **Step 3: Implement** `urutan_terakhir`, `_beri_urutan`, `urutkan`. Comments: why PK only, why commit
  first, why `get_lock(…, 0)`.
- [ ] **Step 4: Run** `log._check` twice in a row → `ok` both times (proof that the cleanup is right).
- [ ] **Step 5: Commit** `feat(replikasi): commit-order sequencer for the change log`

### Task 10: Initial fill, cursor confirmation, cleanup

Spec §6.1 (cleaned after 30 days, below the confirmed cursor), §6.5.

**Files:**
- Modify: `bpt/replikasi/log.py`, `bpt/hooks.py` (`scheduler_events`)

**Interfaces:**
- Consumes: `replikasi.konfig("bpt_replikasi_klien")` (a dict email → client entry; its contents are used by Task 11).
- Produces:
  - `log.RETENSI_HARI = 30`
  - `log.isi_awal(doctype: tuple[str, ...] | None = None) -> dict[str, int]`: only in mode sumber (otherwise
    `frappe.throw`). Per `REPLIKA` DocType (table order; `doctype` restricts it, for `_check`) records `simpan` for every
    name ordered by `creation`, chunks of 10,000, a commit per chunk. Returns the count per DocType. Run once
    when the cloud enters mode sumber.
  - `log.konfirmasi(user: str, kursor: int) -> None`: Redis `frappe.cache.set_value("bpt_replikasi_kursor:" + user,
    max(old, kursor))`.
  - `log.bersihkan() -> int`: daily scheduler, 0 except in mode sumber. The limit = the minimum confirmed cursor of all
    users in `bpt_replikasi_klien`; no clients, or a client without a confirmation → 0. Deletes rows with
    `urutan <= limit`, `urutan < urutan_terakhir()` (the row with the newest number always stays) and `creation` older
    than `RETENSI_HARI` days; chunks of 10,000 + commit. Returns the number deleted.

- [ ] **Step 1: Write the failing check.** Additions to `log._check` part 2 (commit), inside `konfig_uji(bpt_mode=
  "sumber", bpt_replikasi_klien={"cek-a@contoh.invalid": {}, "cek-b@contoh.invalid": {}})`; `finally` also deletes the
  Redis keys `bpt_replikasi_kursor:cek-*`:
  - `isi_awal(("Workstation Type", "Plant Floor"))` → the counts = `frappe.db.count` of each, and every
    Workstation Type row has a smaller `name` than the Plant Floor rows; in mode tunggal → `frappe.ValidationError`.
  - `konfirmasi(a, 5)` then `konfirmasi(a, 3)` → the value stays 5.
  - `catat` 3 rows, `urutkan()`, push the `creation` of all three back 40 days (a direct UPDATE to the test rows). Confirm
    `a` = the largest number, `b` not yet → `bersihkan() == 0`. Confirm `b` too → `bersihkan() == 2` (the newest
    stays). `catat` one more + `urutkan()` → its number is larger than the previous largest number (Review Focus 5).
  - mode tunggal → `bersihkan() == 0`.
- [ ] **Step 2: Run** → fails.
- [ ] **Step 3: Implement**, plus `scheduler_events = {"daily": ["bpt.stok.tutup_kemarin",
  "bpt.replikasi.log.bersihkan"]}`.
- [ ] **Step 4: Restart and run.** Ask Abel to restart `bench start`, `clear-cache`, then `log._check` → `ok`.
- [ ] **Step 5: Commit** `feat(replikasi): initial log fill, confirmed cursors, log retention`

### Task 11: Who may call (clients, layers 4b and 5, audit)

Spec §6.2 table of guard layers 4 and 5, T1, T4, T9, T10, T11.

**Files:**
- Modify: `bpt/replikasi/__init__.py`, `bpt/replikasi/auth.py`
- Create: `bpt/replikasi/sumber.py`

**Interfaces:**
- Consumes: `konfig`, `mode`, `konfig_uji` (Task 1).
- Produces:
  - `replikasi.PERAN = "Replikasi BPT"`.
  - `replikasi.pengguna_replikasi(user: str) -> bool`: `False` for `Administrator` (it has every role), otherwise
    `PERAN in frappe.get_roles(user)`.
  - `replikasi.audit(**isi) -> None`: one JSON line (`separators=(",", ":")`) to `frappe.logger("bpt.replikasi")`
    at level INFO, file `sites/<site>/logs/bpt.replikasi.log`.
  - `replikasi.tolak(alasan: str, **info) -> NoReturn`: `id = secrets.token_hex(8)`, `audit(hasil=f"tolak:{alasan}",
    id=id, **info)`, then `frappe.throw(f"Ditolak. ID {id}", frappe.PermissionError)`. One text for every reason,
    used by layers 4b and 5.
  - `sumber.METODE = ("bpt.replikasi.sumber.tarik",)`, `sumber.VERSI = 1`, `sumber.BATAS_PANGGIL = 120` per 60 seconds
    per fingerprint (config `bpt_replikasi_batas_panggil` overrides).
  - Site config: `bpt_replikasi_gerbang` (a secret shared with nginx, at least 32 characters) and
    `bpt_replikasi_klien = {email: {"sidik": [sha256 hex], "ip": [address or CIDR]}}`. Broken config = refused.
  - Headers overwritten by nginx (layer 3, built in P4): `X-BPT-Gerbang`, `X-BPT-Sertifikat`
    (`$ssl_client_escaped_cert`), `X-BPT-IP` (`$remote_addr`).
  - `sumber.sidik(pem_escaped: str | None) -> str`: `urllib.parse.unquote` → `ssl.PEM_cert_to_DER_cert` →
    `hashlib.sha256(...).hexdigest()`; broken input → `""`.
  - `sumber._jaga() -> frappe._dict` (`user`, `sidik`, `ip`, `id`). Order of checks: `mode() == "sumber"`; the gate in the
    config exists (≥ 32) and matches through `hmac.compare_digest`; `pengguna_replikasi(user)` and the user is registered in
    `bpt_replikasi_klien`; the header fingerprint is in that user's list; `X-BPT-IP` is valid and inside one of its networks
    (`ipaddress`); then a Redis rate limit per fingerprint (pattern `frappe/rate_limiter.py`: `make_key`, `setex`, `incrby`) →
    `frappe.RateLimitExceededError` (429). Any failure → `tolak("<reason>", user=…, ip=…)`; a successful `id` is also
    `secrets.token_hex(8)`.
  - `sumber.tarik(versi: int, kursor: int, batas: int = 500) -> dict`, `@frappe.whitelist(methods=["GET"])`. In this
    task it only does `_jaga()` then `{"versi": VERSI, "id": …}`; Task 12 fills it in.
  - `sumber.buat_klien(email: str, keluar: str) -> str`: only in mode sumber. Creates the Role `PERAN` if it is not there
    (`desk_access` 0). Creates or updates the Website User `email` without a password, without a welcome email, its Has Role only
    `PERAN`. A new API key `secrets.token_hex(16)` and secret `secrets.token_hex(32)` (running it again = rotation, the old
    key dies). Writes `key:secret` to `keluar` with mode 0600 from creation (pattern `deploy/droplet/akun_demo.py`).
    Commits. Returns: a reminder to fill in `bpt_replikasi_klien`.
  - `auth.saring_token()` layer 4b: if `pengguna_replikasi(user)`, `tolak(…)` unless the `Authorization` header
    has scheme `token`, `mode() == "sumber"`, and `blokir.panggilan()` is `("method", m, …)` with `m` in
    `sumber.METODE` (imported inside the function). Other users: the old behavior (`TOLAK`), plus
    `audit(hasil="tolak:token", user=…, path=…)` on every refusal.

- [ ] **Step 1: Write the failing check.** `sumber._check()`, commit, WSGI like `auth._check`. The same precondition
  as `log._check` part 2. A throwaway user `cek-sumber@contoh.invalid` through `buat_klien` into a temporary file. Two
  self-signed certificates created in-process with `cryptography` (A registered, B not). All inside
  `konfig_uji(bpt_mode="sumber", bpt_replikasi_gerbang=secrets.token_hex(32), bpt_replikasi_klien={user: {"sidik":
  [sidik(A)], "ip": ["203.0.113.0/24"]}})`. The complete headers = token + gate + `quote(PEM A)` + `X-BPT-IP:
  203.0.113.7`. `finally`: delete the user, the key file, the rate limit keys; commit. Assert:
  1. `sidik(quote(pem_A)) == A.fingerprint(hashes.SHA256()).hex()` (an independent implementation); `sidik("rusak") == ""`.
  2. Complete headers → 200 and `message.versi == 1`.
  3. 403 for: no gate; wrong gate; certificate B; no certificate; `X-BPT-IP: 198.51.100.1`;
     `X-Forwarded-For: 203.0.113.9` with a wrong `X-BPT-IP`; `konfig_uji(bpt_mode=None)`. The response body of all these cases
     is exactly the same once the id is removed.
  4. The replication token to `/api/method/frappe.client.get_list` (Retest Tabung) and `/api/resource/Retest Tabung` →
     403; to `/api/v2/method/bpt.replikasi.sumber.tarik` with the complete headers → 200.
  5. A cookie session of the replication user: give a special random password in this check only, `POST /api/method/login`, then `GET
     /api/method/frappe.auth.get_logged_user` with its `sid` cookie (one `Client`) → 403.
  6. `pengguna_replikasi("Administrator") is False`, and `saring_token()` as Administrator without headers
     (a fake request through `EnvironBuilder`, like `blokir._check`; Administrator's API key is not tampered with in the
     check) does not raise (Review Focus 2).
  7. Rate limit: clear its key, `konfig_uji(bpt_replikasi_batas_panggil=6)`, 6 calls → 200, the 7th → 429.
  8. `buat_klien` a second time → the old key is refused (401/403), the new key 200; the user's Has Role = `[PERAN]`, `user_type ==
     "Website User"`; the key file mode `0o600`.
  9. `sites/<site>/logs/bpt.replikasi.log` holds the id of one successful call and one refusal, each with
     `"hasil"`, and holds neither the gate value nor `BEGIN CERTIFICATE`.
- [ ] **Step 2: Run** `bench --site bpt.localhost execute bpt.replikasi.sumber._check` → fails.
- [ ] **Step 3: Implement** per Interfaces. Docstring of `sumber.py`: the five layers and the reason for each layer (§6.2,
  including "Frappe compares the API secret with `==`").
- [ ] **Step 4: Run** `sumber._check`, `replikasi.auth._check`, `peran._check`, `blokir._check` → pass.
- [ ] **Step 5: Commit** `feat(replikasi): replication client, auth layers 4-5, audit log`

### Task 12: The body of `tarik`

Spec §6.2 `tarik`, §6.1 cursor.

**Files:**
- Modify: `bpt/replikasi/sumber.py`

**Interfaces:**
- Consumes: `log.urutkan`, `log.urutan_terakhir`, `log._beri_urutan`, `log.konfirmasi` (Tasks 9–10); `skema.REPLIKA`,
  `skema.baca`, `skema.kolom`, `skema.TERLARANG` (Task 3); `_jaga` (Task 11).
- Produces:
  - `sumber.BATAS_HALAMAN = 1000`
  - `sumber.halaman(kursor: int, batas: int) -> dict`: read only, one snapshot, no auth (called by `tarik`,
    tested directly). Log rows with `urutan > kursor` ordered by `urutan`, take `batas + 1` for `ada_lagi`; rows for a
    DocType outside `REPLIKA` are skipped (the allowlist also applies when reading). Returns:
    - `rekaman: {doctype: [skema.baca rows]}` in `REPLIKA` order (on-prem applies in that order);
    - `hapus: [{"doctype", "nama"}]`;
    - `ganti_nama: [{"doctype", "lama", "baru", "gabung"}]` ordered by `urutan` (on-prem applies these first);
    - `urutan_terakhir`: the `urutan` of the page's last row, or `kursor` if the page is empty;
    - `ada_lagi: bool`.

    The names touched = the `nama` of each row (for `ganti_nama`/`gabung` that is the new name). If the document exists
    now → `rekaman`. If it does not exist and there is a `ganti_nama`/`gabung` row of the same DocType whose `nama_lama` =
    that name and whose `urutan` is larger than the last touch on this page, or is still empty → skipped
    (the page that holds that rename carries its new state). Otherwise → `hapus`.
  - the full `tarik(versi, kursor, batas=500)`: `_jaga()`; parameters (`int()`; `versi == VERSI`, `kursor >= 0`,
    `1 <= batas <= BATAS_HALAMAN`) failing → `frappe.ValidationError(f"Parameter tidak valid. ID {id}")`; `set session
    max_statement_time = 30`; `log.urutkan()` (commits itself: a GET is rolled back by Frappe at the end of the request);
    `log.konfirmasi(user, kursor)`; if `kursor > log.urutan_terakhir()` → `audit(hasil="kursor_di_depan")` +
    `frappe.ValidationError(f"Kursor di depan sumber. ID {id}")` (the cloud was restored from an old backup: on-prem must
    alarm, then do a full resync); then `halaman()`. Returns `{"versi", "id", "waktu_server", **halaman}`.
    `audit(hasil="ok", kursor, batas, baris, rekaman, hapus, ganti_nama, ms)`.

- [ ] **Step 1: Write the failing check (pages, rollback).** The first part of `sumber._check`, before the WSGI part,
  inside `konfig_uji(bpt_mode="sumber")`: `k0 = log.urutan_terakhir()`; Workstation Type `"Cek Halaman A"` created
  then renamed to `"Cek Halaman B"`; `"Cek Halaman C"` created then deleted; `log.catat("Retest Tabung", r)` (r from the
  seed); `log._beri_urutan()`. Then:

```python
		h = halaman(k0, 1)  # only "simpan A": A is gone, renamed on a later page
		assert h["ganti_nama"] == [] and h["hapus"] == [] and h["rekaman"] == {}, h
		assert h["ada_lagi"] and h["urutan_terakhir"] == k0 + 1
		h = halaman(k0, 1000)
		assert h["ganti_nama"] == [{"doctype": "Workstation Type", "lama": "Cek Halaman A", "baru": "Cek Halaman B", "gabung": False}]
		assert [d["name"] for d in h["rekaman"]["Workstation Type"]] == ["Cek Halaman B"]
		assert h["hapus"] == [{"doctype": "Workstation Type", "nama": "Cek Halaman C"}] and not h["ada_lagi"]
```

  Plus: Retest Tabung r carries `jejak_proses` with child keys = `set(kolom("Jejak Proses Tabung"))`; no
  `TERLARANG` key anywhere (walk recursively); `halaman(log.urutan_terakhir(), 10)` is empty with the same
  `urutan_terakhir`. Rollback.
- [ ] **Step 2: Write the failing check (tarik through WSGI, commit).** Additions to the WSGI part: `log.catat` two rows
  (one seeded Workstation Type and one Plant Floor) + commit, then:
  - `tarik(versi=1, kursor=k0)` → 200 with `rekaman` holding both; `urutan_terakhir` in the response ==
    `log.urutan_terakhir()` read after `frappe.db.rollback()` (the numbers are committed, Review Focus 4);
  - `tarik(kursor=<the urutan_terakhir from before>)` → `rekaman == {}`, the same `urutan_terakhir`;
  - `kursor = urutan_terakhir + 1000` → 417, the message holds "Kursor di depan sumber";
  - `versi=2`, `batas=5000`, `kursor=-1` → 417, the message holds "Parameter tidak valid";
  - the Redis key `bpt_replikasi_kursor:<user>` = the largest valid cursor sent;
  - `finally` also deletes the test log rows and the cursor key.
- [ ] **Step 3: Run** `sumber._check` → fails (`AttributeError: halaman`).
- [ ] **Step 4: Implement** `halaman` and `tarik`.
- [ ] **Step 5: Run** `sumber._check` twice, `log._check`, `skema._check` → all pass.
- [ ] **Step 6: Commit** `feat(replikasi): tarik serves the change log as pages of current records`

### Task 13: Close phase P2

**Files:**
- Modify: `CLAUDE.md`, `.claude/rules/replikasi.md`, `.claude/rules/peran.md`, `.claude/agents/leak-hunter.md`,
  `.claude/skills/run-checks/SKILL.md`, `docs/deploy-prep.md`, spec

- [ ] **Step 1: Docs.**
  - CLAUDE.md: Commands `bpt.replikasi.log._check` and `bpt.replikasi.sumber._check` (both commit and
    clean up after themselves, only on a tunggal site); App map: module `bpt/replikasi/`, DocType Log Replikasi, doc_events
    `"*"`, scheduler `log.bersihkan`, `auth_hooks` allows the replication user for `METODE`.
  - `replikasi.md`: the log rules (every write to a `REPLIKA` DocType outside doc_events must `log.catat`/`catat_banyak`
    and be in `TULIS_TERCATAT`); the sequencer invariants (PK only, `get_lock(…, 0)`, an explicit commit in a GET, the newest
    row is not cleaned up); a rename is repeated on the copy so local Links follow the change; the five layers and their config.
  - `peran.md`: the token exception for the replication user.
  - `leak-hunter.md`: new bypass classes (the `tarik` endpoint, the `REPLIKA` allowlist, `X-BPT-*` headers, the replication user
    through a cookie or another method).
  - run-checks: rows `log` and `sumber`.
  - `deploy-prep.md`: the config keys (`bpt_mode`, `bpt_replikasi_gerbang`, `bpt_replikasi_klien`,
    `bpt_replikasi_batas_panggil`). The order for turning the cloud on: deploy → migrate → `set-config bpt_mode sumber` (+
    gate) → `log.isi_awal` → `sumber.buat_klien` → fill in `bpt_replikasi_klien`. **Do not turn on mode sumber on a
    host facing the internet before the replication nginx server block (P4/P5) exists**: without layers 1–3, the
    `X-BPT-*` headers can be forged and the only protection left is the API key + gate.
  - Spec: "Differences from the spec" 1–7 into §6.1, §6.2, §6.5, §12, §14; Status: P1 and P2 done.
- [ ] **Step 2: Agent `docs-sync`** with the file list of Tasks 7–12; fix.
- [ ] **Step 3: Agent `leak-hunter`** over `git diff main...HEAD` (the auth hook, endpoint, new DocType, doc_events
  `"*"`). Fix its findings and add every bypass to the relevant `_check`.
- [ ] **Step 4: Lint** the Python files changed in Tasks 7–12.
- [ ] **Step 5: `/run-checks all`.** Ask Abel to restart `bench start`, `clear-cache` first. Must pass: every old and new
  `_check`, `twintest`, `petatest`, `peta_desk`, `desk_crawl` per role (proof that mode tunggal did not change).
- [ ] **Step 6: Commit** `docs: replikasi change log and source endpoint`

---

## Outside this plan

- P3: the on-prem puller, full validation, the archive, the read-only mode salinan, `ringkasan`/`daftar` + reconciliation,
  `Status Replikasi`, the BPT Live badge, `peran.sinkron` + `publish` after every page.
- P4: the nginx server block (layers 1–3, response gzip), two local sites with mTLS, load test.
- P5–P7: 2FA, security headers, overwrite `X-Forwarded-For` in the main vhost, cosign/SBOM/trivy, secrets through files,
  runbook, alarms, SIEM format.
- T19 (neutralize `= + - @` on CSV/Excel export): needs an override of Frappe's export endpoint, goes in P6. Today only
  Administrator can write that free text.
- Escaping names in `bpt_live.bundle.js` (T18): names can no longer carry HTML, so it is not urgent.
