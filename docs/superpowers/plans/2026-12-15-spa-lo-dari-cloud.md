# SPA/LO from the cloud (spbe-gate T-54) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** SPA/LO documents are issued in BPT Auto cloud, pulled by each PC SPBE, and checked at the gate by the number the operator types. A document that is not registered can be made by hand at the gate, with a reason, and every such document is visible in the cloud with who made it and why.

**Architecture:** The cloud stays the source of truth for SPA/LO. A PC SPBE pulls its own SPBE's documents through a new device door (`spbe.tarik_dokumen`, cursor paging, POST on `perangkat.<domain>`). agen-lokasi hands each page to spbe-gate's loopback API, and spbe-gate stores the page in its own `documents` table. The tablet never talks to the cloud. A manual document is checked online first, from spbe-gate to agen-lokasi to the new `spbe.cek_dokumen` door. When the PC is offline it is checked against the PC's own copy instead, then pushed through the existing `spbe.kirim`. The cloud flags a clash it finds later ("Bentrok"); it never overwrites one.

**Tech Stack:** bpt (Frappe, Python 3.14, MariaDB), agen-lokasi (Python, SQLite, pytest), spbe-gate (edge: Python, SQLAlchemy, Alembic, Postgres; web: Next.js, `pg`, vitest, Playwright).

**Spec:** the decisions below (Abel 2026-12-15, memory `spa-lo-dari-cloud`), together with spbe-gate `docs/TODO.md` T-54. Contracts this plan changes:
- `docs/superpowers/specs/2026-11-14-kontrak-spbe-v1.md` (§4.8 dokumen; new §4.8a)
- `docs/superpowers/specs/2026-11-14-kontrak-perangkat-v1.md` (table 1.1, rate table)

## Decisions (the spec)

1. Tablet → mini PC only. The cloud is reached through agen-lokasi, never from the tablet or from spbe-gate directly.
2. The operator types the SPA/LO number. No QR for now.
3. Pertamina, Pertamina MOR (its MOR's SPBEs) and Pemilik SPBE (its own SPBEs) create and cancel SPA/LO in the cloud.
   Superseded 2026-12-16 (Abel): only Pertamina MOR (and System Manager) writes; the others view
   (`docs/superpowers/specs/2026-12-16-master-spbe-cloud-design.md`).
4. 1 LO = 1 truck = 1 trip. The status moves OPEN → IN_USE (barrier opens) → CONSUMED (exit). A used document can never be used again.
5. Manual SPA/LO at the gate needs no supervisor PIN. It must carry who made it (staff name) and why (a reason of at least `REASON_MIN` characters), and it reaches the cloud like a log entry.
6. Duplicates: the key is (type, normalised number) across **all** SPBEs. Normalised means trimmed, inner whitespace collapsed to one space, upper-cased (`normalise_number`; identical on both sides).
   - **Online:** a manual document whose number exists in the cloud is refused with a clear message naming where it exists and its status, not who made it.
   - **Offline:** the number is checked against the PC's copy. If it is free there, the document is accepted as "Belum dicek cloud". The cloud flags it **Bentrok** after the push if the number turns out to be taken.
7. The tablet shows "Data dokumen terakhir diperbarui HH:MM" (the last successful pull).
8. No raw codes on any screen: every `OPEN`, `IN_USE`, `LPG_3KG`, `CYL`, `GATE` and so on is shown by its Indonesian label. The cloud's Desk list and form included.
9. `doc_check` is ON by default once this ships, through a new migration in the 0009 style. A site that has the row keeps its value.
10. A document is **edited, never rewritten silently**, from the cloud or the gate, while it is OPEN (not yet used by a truck):
    - Editable: vehicle (plate), company, qty, valid_from, valid_to. Type and number are never editable; a wrong number means cancel and make a new one.
    - Every edit needs a clear reason (at least 2 characters since 2026-12-17, was 10, `ALASAN_EDIT_MIN`; not only spaces or one repeated character).
    - Every edit lands in the document's history: when, who, where (Cloud / Gate), the reason, and each field's old → new value. Both the cloud page and the tablet show it. A gate edit carries the pill "Diubah di gate".
    - An edit made offline at the gate is accepted and reaches the cloud when the PC is back online.
    - When the cloud and the gate edit at once, the newest `updated_at` wins. The losing edit still stays in the history.
11. **Developer controls who may edit** (Abel 2026-12-15).
    - Cloud: Setelan Akses feature `dokumen_spbe_edit`, per role (Pertamina MOR only since 2026-12-16).
    - Gate: spbe-gate's existing Hak Akses menu (Developer) gains **actions** beside VIEW/EDIT for features that need them. Dokumen gets `buat_manual`, `ubah` and `batal`. There is no separate `doc_edit` switch: unticking `ubah` for every role turns editing off.
    - An existing role that held EDIT on `dokumen` gets all three actions in the migration, so nothing changes for a running SPBE.
    - Roles themselves are still made in the existing Peran menu; no new code is needed for that.
12. Cancel or edit of a document that is not OPEN is refused with a clear message:
    - IN_USE: "Dokumen ini sedang dipakai truk {plat} di gate sejak {HH:MM}. Tidak bisa dibatalkan atau diedit."
    - CONSUMED: "Dokumen ini sudah selesai dipakai."
    - CANCELLED: "Dokumen ini sudah dibatalkan."

## Global Constraints

- bpt: repo text is English, screen text Indonesian, no `__()`. DocType JSON is edited by hand with `modified` bumped. Every `<` / `>` is refused in sent text (`teks-tidak-aman`). A new hooked function is never deleted before `bench start` restarts.
- bpt device doors: POST only, `@frappe.whitelist(methods=["POST"])`. Request order: layer 0 → token gate → `perangkat.jaga("SPBE")` → call limit → work. Every door added to `perangkat_gerbang.METODE` is also added to `deploy/nginx/render.py` `METODE_PERANGKAT_SAH`, `bpt-perangkat.conf.in`, `tools/gerbang_dev.py`, the main vhost's 404 list (`bpt-utama.conf.in`), `perangkat.METODE_PERAN["Gate SPBE"]`, contract table 1.1 and `perangkat_gerbang._check`.
- Contract compatibility: every new field in `spbe.kirim`'s dokumen item is **optional**. An agen-lokasi or spbe-gate that does not know the new doors keeps working: a 404 or 403 from a new door counts as "offline".
- Release order: bpt (cloud) → agen-lokasi → spbe-gate. Nothing merges to spbe-gate `dev` before the field test on 2026-12-17 ends.
- Version: bump `bpt.__version__` in the bpt PR itself. PR assignee `marcoabelz`, reviewer `supportusahaai`. No Claude attribution.

## Review Focus

1. **Number typed with different spacing or case** (`lo/2612/00012 `, `LO/2612/00012`): both must be the same document, on the cloud, the PC and the tablet. Pinned by `normalise_number` tests in Tasks 1, 4 and 6.
2. **Cloud cancels while the truck is at the gate.** The PC has the document IN_USE and the cloud sends CANCELLED with a newer `updated_at`. Expected: the barrier decision already made stands, and the visit is not broken. The cloud may only cancel a row that is OPEN in its own copy. A cancel that loses the race leaves the PC's CONSUMED state winning on the next push, because it is newer. Pinned in Task 1 (`batal` refuses non-OPEN) and Task 7 (the pull never moves IN_USE/CONSUMED back).
3. **Pull interrupted halfway** (power cut after spbe-gate stored a page but before agen-lokasi saved the cursor). Expected: the same page is pulled again and applying it twice changes nothing. Pinned in Task 4 (cursor saved only after spbe-gate's 200) and Task 6 (upsert idempotent).
4. **Offline manual document clashes with a cloud document pulled later.** The local unique key must not make the pull fail. Expected: the local manual row is marked conflict, the cloud row is stored, the gate uses the cloud row, and both are visible. Pinned in Task 6.
5. **Old demo data already holds duplicate numbers** (`_demo_kunjungan` draws random 5-digit numbers). Expected: migrate does not fail. Existing duplicates are flagged Bentrok, not deleted. Pinned in Task 1 (patch `dokumen_bentrok_lama`) and Task 2 (`_check_dokumen` seeds two rows with the same number).

---

## Part A: bpt (cloud)

### Task 1: Dokumen SPBE learns its origin, its maker, its reason and its clash

**Files:**
- Modify: `bpt/bpt/doctype/dokumen_spbe/dokumen_spbe.json`: new fields after `status`.
  - `sumber`: Select, options `\nCloud\nManual gate`. Indonesian values are stored as they are shown, so no label map is needed. In the list view and a standard filter.
  - `dibuat_oleh`: Data 140.
  - `alasan`: Small Text.
  - `cek_cloud`: Select, options `\nBelum dicek cloud\nSudah dicek`.
  - `bentrok_dengan`: Link Dokumen SPBE. A standard filter, in the list view.
  - `alasan_batal`: Small Text.
  - `nomor_kunci`: Data, hidden, `search_index` 1.

  Every field is `read_only`. Bump `modified`.
- Modify: `bpt/bpt/doctype/dokumen_spbe/dokumen_spbe.py`
- Modify: `bpt/spbe.py`: `SPEK["dokumen"]` (optional `source` with enum `CLOUD|GATE`, `created_by_name` teks 1..140, `reason` teks 1..500, `cloud_checked` bool); `_tulis` maps them and calls `tandai_bentrok`.
- Modify: `bpt/replikasi/skema.py:145-152`: classify the new fields (`field`, and `nomor_kunci` `tidak`).
- Modify: `bpt/setup.py` `TERJEMAHAN`: Indonesian for the Select values that stay English codes. The values are `OPEN`, `IN_USE`, `CONSUMED`, `CANCELLED`, `LPG_BULK`, `LPG_3KG`, `LPG_5_5KG`, `LPG_12KG`, `LPG_50KG`, `KG` and `CYL`. Use the labels `data_kendaraan.bundle.js:29` and spbe-gate's `id.json` already show ("Terbuka", "Sedang dipakai", "Selesai", "Batal", "LPG curah", "LPG 3 kg", …, "kg", "tabung").
- Create: `bpt/patches/dokumen_bentrok_lama.py`; register it in `bpt/patches.txt`.
- Modify: `docs/superpowers/specs/2026-11-14-kontrak-spbe-v1.md` §4.8 (the four optional fields; `number` compared normalised).

**Interfaces:**
- Produces:
  - `spbe.normalise_number(x: str) -> str`: strip, collapse runs of whitespace to one space, upper-case. The same rule is mirrored in Tasks 4 and 6.
  - `spbe.nomor_kunci(type: str, number: str) -> str`: `f"{type}:{normalise_number(number)}"`.
  - `spbe.tandai_bentrok(doc_name: str) -> str | None`: looks for another live row with the same `nomor_kunci` (`deleted_at` empty, `status` not CANCELLED, not itself). If one exists, it sets `bentrok_dengan` on the **newer** row (by `creation`) and returns the other row's name; otherwise None.
  - `spbe.kunci_dokumen(kunci: str)`: a context manager around `retest._ambil_kunci` / `_lepas_kunci` named `f"{frappe.local.site}:dok:{kunci}"`. It serialises create, kirim and clash-marking for one number. If the lock cannot be taken it raises the same retryable error `_terapkan` already retries.
- The controller's `before_save` fills `nomor_kunci`. The SPEK mapping: `source` CLOUD→"Cloud", GATE→"Manual gate"; `created_by_name`→`dibuat_oleh`; `reason`→`alasan`; `cloud_checked` false→"Belum dicek cloud", true→"Sudah dicek".

- [ ] **Step 1: Write the failing checks** in a new `spbe._uji_dokumen_bentrok()`, called from `_check_kirim` (inside its rollback):
  - `normalise_number("  lo/2612/ 00012 ") == "LO/2612/ 00012"`
  - `normalise_number("lo/2612/00012") == "LO/2612/00012"`
  - Two `dokumen` items from two test SPBEs (`CEK-A`, `CEK-B`) with numbers `"LO/9/1"` and `" lo/9/1"`, both answered `baru`.
  - The second has `bentrok_dengan == <first id>` and the first has none.
  - An item with `source: "GATE"`, `reason: "Truk datang tanpa LO"`, `created_by_name: "Budi"` is stored as `sumber == "Manual gate"`, `alasan`, `dibuat_oleh`.
  - `source: "X"` is refused with `nilai`.
  - `reason` containing `<b>` is refused with `teks-tidak-aman`.
  - An item without the four fields still answers `baru` (backward compatible).
- [ ] **Step 2: Run, expect failure.** Run `bench --site bpt.localhost execute bpt.spbe._check_kirim`. Expected: AttributeError `normalise_number`.
- [ ] **Step 3: Implement** the fields, the SPEK entries, `normalise_number`, `nomor_kunci`, `kunci_dokumen` and `tandai_bentrok`. In `_tulis`, hold `kunci_dokumen` around the insert or update and call `tandai_bentrok` after it.
- [ ] **Step 3b: Check that Desk shows the translations** on the Dokumen SPBE list, its filters and its form. A Translation row is global, so also confirm that no other screen changes its text because of `KG`, `OPEN` or `CYL`. If either check fails, drop those entries from `TERJEMAHAN` and use `frappe.listview_settings` / form formatters in `public/js/dokumen_spbe_list.js` instead.
- [ ] **Step 4: Write patch `dokumen_bentrok_lama`.** It fills `nomor_kunci` for every row (`bulk_update` plus `log.catat_banyak`, because Dokumen SPBE is replicated: `log.TULIS_TERCATAT`). Then it marks existing duplicates with `tandai_bentrok`. It never deletes.
- [ ] **Step 5: Verify.** Run `bench --site bpt.localhost migrate`, then `bench --site bpt.localhost execute bpt.spbe._check_kirim`, `bench --site bpt.localhost execute bpt.spbe._check`, `bench --site bpt.localhost execute bpt.replikasi.skema._check` and `bench --site bpt.localhost execute bpt.replikasi.log._check`. Expected: all pass. `spbe._check` compares the contract table, so §4.8 must already be updated.
- [ ] **Step 6: Commit**: `feat(spbe): record a document's origin, maker, reason and number clashes`.

### Task 2: Cloud users create and cancel SPA/LO (page "Dokumen SPA/LO")

**Files:**
- Create: `bpt/dokumen_spbe.py` (whitelisted methods; kept out of `spbe.py`, which is the device door).
- Create: page `bpt/bpt/page/dokumen_spa_lo/` (`dokumen_spa_lo.json`, `.js`) and `bpt/public/js/dokumen_spa_lo.bundle.js`.
- Modify: `bpt/akses.py` `FITUR`. Add `dokumen_spbe` ("Dokumen SPA/LO: lihat"; defaults Pertamina, Pertamina MOR, Pemilik SPBE, SPBE User) and `dokumen_spbe_ubah` ("Dokumen SPA/LO: buat dan batalkan"; defaults Pertamina, Pertamina MOR, Pemilik SPBE; superseded 2026-12-16: Pertamina MOR only, the others locked in `akses.TANPA_CAKUPAN`, see the master-spbe-cloud spec). Also update `_FITUR_DT`, `IKON_FITUR` and `peran.METODE_FITUR` for the new methods.
- Modify: `workspace_sidebar/spbe.json` (item "Dokumen SPA/LO" after SPBE Live; bump `modified`); `bpt/blokir.py` allow-lists for the page (`HALAMAN_PERAN`).
- Modify: `.claude/rules/replikasi.md` (SPBE data), `.claude/rules/peran.md` (scope of the new methods), `CLAUDE.md` app map (one bullet), and the commands list (the new `_check`).

**Interfaces:**
- Consumes: Task 1's `normalise_number`, `nomor_kunci`, `kunci_dokumen`; `peran.lingkup_spbe(user)`.
- Produces:
  - `dokumen_spbe.daftar(spbe=None, jenis=None, status=None, sumber=None, bentrok=0, dari=None, sampai=None, mulai=0) -> dict`
    - POST. Answers `{"baris": [...], "ada_lagi": bool}`, 100 rows a page, newest first.
    - Each row carries the label fields only, never `company_id`/`vehicle_id` raw ids: name, type, number, spbe, company_name, plate, status, sumber, dibuat_oleh, alasan, cek_cloud, bentrok_dengan, valid_from, valid_to.
    - Scope through `frappe.get_list` (which runs `peran.kondisi_data_spbe`).
  - `dokumen_spbe.buat(spbe, type, number, company_id, product, qty, valid_from, valid_to, vehicle_id=None) -> dict`
    - POST, `akses.wajib("dokumen_spbe_ubah")`.
    - `type` must be SPA or LO. SPA requires `vehicle_id` with `product == "LPG_BULK"` and `uom` KG. LO requires product not LPG_BULK and `uom` CYL. `uom` is derived, never sent.
    - The SPBE must be in `lingkup_spbe`. `company_id` must be a live Perusahaan SPBE row of that SPBE, and `vehicle_id` a live Kendaraan SPBE row of that SPBE and company.
    - `valid_to > valid_from`; `qty >= 0` (empty or 0 = no quantity, Abel 2026-12-16).
    - Under `kunci_dokumen`: if any live row has the same `nomor_kunci`, `frappe.throw` with this message: `"Nomor {type} {number} sudah ada di {nama SPBE} (status {label status}). Dokumen tidak dibuat."`
    - Otherwise insert with `name = str(uuid7())` (the same id format the PC uses), `sumber = "Cloud"`, `cek_cloud = "Sudah dicek"`, `dibuat_oleh = full name of the user`, `created_at = updated_at = now`, `seq = 0`, `status = "OPEN"`. Then `log` it like any write and audit it (`spbe.audit`).
    - Returns `{"name": ...}`.
  - `dokumen_spbe.batal(name, alasan) -> dict`
    - POST, same feature gate.
    - Judges the **stored** row's `spbe` against `lingkup_spbe` (the `peran.tersimpan` lesson).
    - Only `sumber == "Cloud"` and `status == "OPEN"`; otherwise throws `"Hanya dokumen buatan cloud yang masih Terbuka yang bisa dibatalkan."`.
    - `alasan` at least 2 characters (`ALASAN_EDIT_MIN` since 2026-12-17, was 5), no `<`/`>`.
    - Sets CANCELLED, `alasan_batal`, `updated_at = now`.
- The page has filters (SPBE, Jenis, Status, Sumber, "Hanya bentrok") and a table. Every code is shown by its label: one `LABEL` map in the bundle, the same words as `TERJEMAHAN`. A **Buat** dialog has dependent selects: SPBE → Perusahaan → Kendaraan, fed by `dokumen_spbe.pilihan(spbe)`, a POST that returns the companies and vehicles of an in-scope SPBE. A **Batalkan** button asks for the reason. A Bentrok row has a red pill and links to the other row. The table is built with `textContent` only.

- [ ] **Step 1: Write the failing check `dokumen_spbe._check()`** (rolled back, `perangkat._boleh_cek` guard, shape of `spbe._check_kirim`):
  - **pertamina:** `buat` for SPBE `CEK-A` returns a name; the row has `sumber "Cloud"`, `status "OPEN"` and a uuid name.
  - **Duplicate:** a second `buat` with `" lo/…"` of the same number at `CEK-B` throws, and the message contains the first SPBE's name.
  - **mor3** (MOR 3): `buat` at a MOR 1 SPBE throws PermissionError.
  - **Owner of `CEK-A`:** `buat` at `CEK-B` throws.
  - **Missing vehicle:** `type "SPA"` without `vehicle_id` throws.
  - **Bad dates:** `valid_to <= valid_from` throws.
  - **Gate rows can't be cancelled:** `batal` on a `sumber "Manual gate"` row throws.
  - **Cancel:** `batal` on an OPEN cloud row sets CANCELLED and `alasan_batal`.
  - **Cancel twice:** `batal` again throws.
  - **SPBE User:** `daftar` returns rows; `buat` throws (feature off).
  - **Setelan Akses:** with `dokumen_spbe_ubah` switched off for Pertamina MOR, `buat` throws.
  - **No raw ids:** `daftar` rows contain no `company_id` key.
- [ ] **Step 2: Run, expect failure.** Run `bench --site bpt.localhost execute bpt.dokumen_spbe._check`. Expected: ModuleNotFoundError.
- [ ] **Step 3: Implement** the methods, features, page and bundle. Then run `bench build --app bpt`.
- [ ] **Step 4: Verify.** Run these:
  - `bench --site bpt.localhost execute bpt.dokumen_spbe._check`
  - `bench --site bpt.localhost execute bpt.akses._check`
  - `bench --site bpt.localhost execute bpt.peran._check`
  - `bench --site bpt.localhost execute bpt.blokir._check`

  Then do a Playwright pass as `pertamina`, `mor3` and `pemilik.smd`: open the page, create an LO for PT Chunur, cancel it, and see no raw code anywhere on the page or on Desk's `/desk/dokumen-spbe` list and form. Expected: all pass and no error dialog.
- [ ] **Step 5: Commit**: `feat(spbe): issue and cancel SPA/LO from the cloud`.

### Task 2b: Edit with history (cloud), and history built from gate edits

**Files:**
- Create: DocType `Riwayat Dokumen SPBE` (`bpt/bpt/doctype/riwayat_dokumen_spbe/`).
  - Fields: `dokumen` Link Dokumen SPBE (indexed), `waktu` Datetime, `oleh` Data 140, `asal` Select `\nCloud\nGate`, `alasan` Small Text, `perubahan` JSON (`[{"field": label, "lama": str, "baru": str}]`, labels only, never raw codes or ids).
  - System Manager read. Every other role reads through `dokumen_spbe.riwayat`.
  - Not replicated (the copy does not need it); classify it in `replikasi/skema.py` as such.
  - Written only by `dokumen_spbe.py` and `spbe._tulis`; any Desk save or delete is refused, in the style of `arsip.py`.
- Modify: `bpt/dokumen_spbe.py`, `bpt/spbe.py` (`SPEK["dokumen"]` optional `edited_by_name` teks 1..140, `edit_reason` teks 10..500, `edited_at` waktu; `_tulis` appends a history row when `edited_at` is newer than the stored one), `bpt/akses.py` (feature `dokumen_spbe_edit`, defaults Pertamina, Pertamina MOR, Pemilik SPBE; superseded 2026-12-16: Pertamina MOR only), Dokumen SPBE JSON (`diubah_di_gate` Check, read only), the page bundle (an **Ubah** dialog plus a **Riwayat** list per row), contract §4.8.

**Interfaces:**
- Consumes: Task 2's scope checks and `kunci_dokumen`.
- Produces:
  - `dokumen_spbe.alasan_jelas(x: str) -> bool`: `len(x.strip()) >= ALASAN_EDIT_MIN` (2 since 2026-12-17, was 10) and not one repeated character. The same rule is mirrored on the gate in Task 8.
  - `dokumen_spbe.ubah(name, alasan, company_id=None, vehicle_id=None, qty=None, valid_from=None, valid_to=None) -> dict`
    - POST, `akses.wajib("dokumen_spbe_edit")`.
    - Scope is judged on the stored row.
    - Refused when the row is not OPEN, with Decision 12's messages. For IN_USE the plate and the time come from the open visit (Kunjungan SPBE `document_id`).
    - Refused when nothing changes, and when `alasan_jelas` fails. Each new value goes through the same rules as `buat`.
    - Under `kunci_dokumen`: write the fields, `updated_at = now`, and a history row with `asal "Cloud"`.
  - `dokumen_spbe.riwayat(name) -> list[dict]`: POST, the read scope of `daftar`, newest first.
  - In `spbe._tulis`, for a dokumen item whose `edited_at` is newer than the last Gate history row for that document, add a history row: `asal "Gate"`, `oleh = edited_by_name`, `alasan = edit_reason`, `perubahan` computed against the stored row before the write, and set `diubah_di_gate = 1`. The row is added even when the item loses the `(updated_at, seq)` race, so a losing edit stays recorded.
  - `tarik_dokumen` (Task 3) items also carry `riwayat`: the last 20 history rows for the document, so the tablet shows cloud edits.

- [ ] **Step 1: Write failing checks** in `dokumen_spbe._check()`:
  - `ubah` qty 560→600 with a reason of 10+ characters writes one history row with `perubahan [{"field": "Jumlah", "lama": "560", "baru": "600"}]`.
  - Reasons `"aaaaaaaaaa"` and `"salah"` are refused.
  - An edit on an IN_USE row is refused with the message holding the plate.
  - An edit with no change is refused.
  - With `dokumen_spbe_edit` off for Pertamina MOR, `ubah` throws.
  - A `kirim` item with `edited_at`, `edited_by_name` and `edit_reason` adds a Gate history row and sets `diubah_di_gate`.
  - The same item sent twice adds no second row.
  - An older `updated_at` that carries a new `edited_at` still adds the history row.
  - Desk `frappe.get_doc("Riwayat Dokumen SPBE", …).save()` is refused.
- [ ] **Step 2: Run, expect failure.** Run `bench --site bpt.localhost execute bpt.dokumen_spbe._check`.
- [ ] **Step 3: Implement.** Then run `bench build --app bpt`.
- [ ] **Step 4: Verify.** Run the Task 2 commands again, plus `bench --site bpt.localhost execute bpt.spbe._check_kirim` and `bench --site bpt.localhost execute bpt.replikasi.skema._check`. Expected: all pass.
- [ ] **Step 5: Commit** `feat(spbe): edit an open SPA/LO with a reason and keep its history`.

### Task 3: Device doors `tarik_dokumen` and `cek_dokumen`

**Files:**
- Modify: `bpt/spbe.py` (two doors).
- Modify: `bpt/perangkat.py` `METODE_PERAN["Gate SPBE"]`.
- Modify: `bpt/perangkat_gerbang.py` `METODE`. Add `bpt.spbe.tarik_dokumen` and `bpt.spbe.cek_dokumen`, which makes eight methods.
- Modify: `deploy/nginx/render.py` `METODE_PERANGKAT_SAH`, `deploy/nginx/bpt-perangkat.conf.in`, `deploy/nginx/bpt-utama.conf.in` (404 list), `tools/gerbang_dev.py`.
- Modify: contract `kontrak-perangkat-v1.md` (table 1.1, rate table); contract `kontrak-spbe-v1.md`, new §4.8a "Pulling documents".

**Interfaces:**
- Consumes: Task 1's fields and `normalise_number`; `perangkat.jaga("SPBE")`; the call-limit shape of `spbe._jaga` (`_angka_config`, `cache.incrby`, `expire`, 429).
- Produces:
  - `spbe.tarik_dokumen(kursor: str = "", batas: int = 500) -> dict`
    - POST. `kursor` is opaque text `"<modified ISO>|<name>"`, or empty for the start.
    - `batas` is 1..500; outside that the answer is 417 `batas`. A malformed cursor is 417 `kursor`.
    - Returns the rows of **the caller's SPBE only** (`spbe == jaga.spbe`), deleted and cancelled included, ordered by `(modified, name)` strictly after the cursor. It reads `batas + 1` rows to fill `ada_lagi`.
    - Answer: `{"versi": 1, "dokumen": [item...], "kursor": "<last>", "ada_lagi": bool, "waktu_server": iso}`.
    - Each item has exactly the §4.8 item shape (id, created_at, updated_at, deleted_at, type, number, company_id, vehicle_id, qty as decimal string, uom, product, valid_from, valid_to, status, erp_ref, company_code, company_name, plate, source, created_by_name, reason, cloud_checked), plus `conflict: bool` (`bentrok_dengan` set).
    - Call limit `bpt_spbe_batas_tarik`, default 30 per 60 s.
  - `spbe.cek_dokumen(type: str, number: str) -> dict`
    - POST. `type` must be SPA or LO; `number` teks 1..50. Otherwise 417.
    - Answers `{"ada": bool, "di_spbe_ini": bool, "status": "OPEN"|...|None, "spbe_nama": str|None}`, looked up by `nomor_kunci` among live rows of **any** SPBE.
    - `spbe_nama` is the SPBE's display name, and only when `ada`. No company, vehicle or maker data is returned.
    - Call limit `bpt_spbe_batas_cek`, default 30 per 60 s.
    - Audit line (no number in the log, only the type and the result).

- [ ] **Step 1: Write failing checks** `spbe._uji_tarik()` and `spbe._uji_cek()`, called from `_check_kirim`:
  - **Paging:** three rows at `CEK-A` and one at `CEK-B`. A `CEK-A` jaga with `batas=2` answers 2 rows and `ada_lagi` true. The returned `kursor` answers the third row and `ada_lagi` false. A third call with the last cursor answers an empty list.
  - **Scope:** no `CEK-B` row is ever returned.
  - **Deletes:** a soft-deleted row is returned with `deleted_at`.
  - **Bad input:** `batas=0` gives 417; `kursor="x"` gives 417.
  - **Cross-SPBE check:** `cek_dokumen("LO", " lo/9/1")` from `CEK-B` answers `ada` true, `di_spbe_ini` false, `spbe_nama` the name of CEK-A.
  - **Unknown number:** answers `ada` false.
  - **Rate limit:** the 31st call within the window answers 429.
- [ ] **Step 2: Run, expect failure.** Run `bench --site bpt.localhost execute bpt.spbe._check_kirim`.
- [ ] **Step 3: Implement** both doors, the method tables, nginx and the contract text.
- [ ] **Step 4: Verify.** Run `bench --site bpt.localhost execute bpt.spbe._check_kirim`, `bench --site bpt.localhost execute bpt.perangkat._check`, `bench --site cloud.localhost execute bpt.perangkat_gerbang._check` (restart `bench start` first: hooks are cached) and `python3.14 deploy/nginx/render.py --check` (or the render self-test `deploy/nginx` documents). Expected: all pass.
- [ ] **Step 5: Run the leak-hunter agent** on `bpt/spbe.py`, `bpt/dokumen_spbe.py`, `bpt/perangkat*.py`, `bpt/akses.py` and `deploy/nginx/`. Fix every confirmed finding in this task.
- [ ] **Step 6:** Run the `docs-sync` agent. Bump `bpt.__version__`. Commit: `feat(spbe): device doors to pull and check SPA/LO`. Open the bpt PR.

---

## Part B: agen-lokasi

### Task 4: Pull documents into spbe-gate, and answer the gate's number check

**Files:**
- Create: `agen/dokumen.py`
- Modify: `agen/jalan.py` (a `dokumen` task in `_jalankan_spbe`'s `tugas`), `agen/loket.py` (a new route), `agen/antrian.py` (table `kursor(nama TEXT PRIMARY KEY, nilai TEXT, waktu TEXT)` in the schema).
- Test: `tests/test_dokumen.py`. Add `bpt.spbe.tarik_dokumen` and `bpt.spbe.cek_dokumen` to `tests/awan_palsu.py` `METODE`; add `POST /v1/inbox/documents` to `tests/serah_palsu.py`.
- Modify: `README.md` (endpoints, the new task), `docs/runbook-aktivasi.md` (files table, troubleshooting row "Dokumen tidak terbaru").

**Interfaces:**
- Consumes: the Task 3 doors; spbe-gate's `POST /v1/inbox/documents` (Task 6), which answers `{"diterima": n}` with 200 only after commit.
- Produces:
  - `Penarik.putaran() -> float`, the seconds to wait. One page per call:
    1. Read the cursor.
    2. `klien.kirim("bpt.spbe.tarik_dokumen", {"kursor": k, "batas": 500})`.
    3. On 200, POST the `dokumen` list to spbe-gate with `{"dokumen": [...], "waktu_server": ...}`.
    4. Only after spbe-gate's 200, save `kursor` and `waktu` (UTC ISO) in one SQLite transaction.

    It waits 0.5 s while `ada_lagi`, else 60 s. On 401/403/404/495/496 it raises alarm `identitas` and waits 300. On a 404 from an older cloud it logs once a day and waits 3600. On any other failure it backs off with the same `min(300, 2^(k-1))` × 0.5–1.0 jitter `kirim.py` uses. On spbe-gate failure it raises alarm `serah` and keeps the cursor.
  - Loopback route `POST /v1/agent/dokumen/cek`, body `{"type", "number"}`, same bearer as the other agent routes.
    - Calls `bpt.spbe.cek_dokumen` with a **3 s** total timeout (a per-call timeout argument added to `http.Klien.kirim`, default unchanged).
    - Answers `{"online": true, ...cloud answer}` on 200.
    - Answers `{"online": false}` on no answer, timeout, 404 or 5xx. A 429 also counts as offline, so the gate is never blocked by the limit.
    - Answers 400 on a bad body.
  - `normalise_number`: not needed here; the cloud and spbe-gate normalise. agen-lokasi passes the text through unchanged.

- [ ] **Step 1: Write failing tests:**
  - `test_tarik_halaman_disimpan_setelah_serah`: fake cloud answers 2 rows with `ada_lagi` false. `serah_palsu` received exactly those rows, and the cursor is saved.
  - `test_kursor_tidak_maju_kalau_serah_gagal`: serah answers 500, so the cursor is unchanged and the next call resends the same cursor.
  - `test_ada_lagi_cepat`: the wait is ≤ 0.5 while `ada_lagi`.
  - `test_awan_lama_404`: the wait is 3600 and no alarm `identitas` is raised.
  - `test_cek_online` and `test_cek_timeout_offline`: the fake cloud handler sleeps 5 s, so the answer is `{"online": false}` within about 3.5 s.
  - `test_cek_429_offline`.
- [ ] **Step 2: Run, expect failure.** Run `.venv/bin/pytest tests/test_dokumen.py -v`. Expected: ImportError.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Verify.** Run `.venv/bin/pytest -v`. Expected: all pass, the old tests included.
- [ ] **Step 5: Commit** `feat: pull SPA/LO from the cloud and check a number for the gate`. Open the PR to `main`.

---

## Part C: spbe-gate (after the 2026-12-17 field test)

### Task 5: Migration 0012: document origin, conflict, sync state, `doc_check` on

**Files:**
- Create: `edge/migrations/versions/0012_dokumen_cloud.py`
- Modify: `edge/spbe_edge/db/models.py` (`Document`, `SyncState`)
- Test: `edge/tests/test_migration_0012.py`

**Interfaces:**
- Produces, on `documents`:
  - `source` text NOT NULL, default `'GATE'`, CHECK `source IN ('CLOUD','GATE')`
  - `created_by` uuid NULL (staff id)
  - `created_by_name` text NULL
  - `reason` text NULL
  - `cloud_checked` boolean NOT NULL, default `false`
  - `conflict` boolean NOT NULL, default `false`
  - `number_key` text NOT NULL. It is filled by a BEFORE INSERT/UPDATE trigger: `type || ':' || upper(regexp_replace(btrim(number), '\s+', ' ', 'g'))`. This is the same rule as bpt's `normalise_number`.
  - CHECK `source <> 'GATE' OR (reason IS NOT NULL AND char_length(btrim(reason)) >= <REASON_MIN>)`, using the edge's existing REASON_MIN value.
- Drop `uq_documents_type_number`. Create the partial unique index `uq_documents_number_key ON documents(number_key) WHERE NOT conflict AND deleted_at IS NULL AND status <> 'CANCELLED'`.
- Existing rows: `source = 'GATE'` with `reason = 'Data sebelum SPA/LO cloud'`, so the CHECK holds.
- Extend `outbox_data` for `documents` with `source`, `created_by_name`, `reason` and `cloud_checked`. The `ck_outbox_unsent_kind` kinds stay unchanged.
- `sync_state` (already in models, unused): rows `docs_cursor` and `docs_pulled_at`.
- `gate_settings`: insert `doc_check = true` only when the row is missing (pattern 0009).
- Permission actions: table `role_actions(role_id → roles, feature text, action text, PRIMARY KEY(role_id, feature, action))`, next to `role_permissions` (migration 0005).
  - Every role holding EDIT on `dokumen` gets `buat_manual`, `ubah` and `batal`.
  - Developer roles always pass. `lib/features.ts` `Feature` gains `actions?: Record<string, RegExp[]>` (the write routes each action guards). Dokumen's are `buat_manual`: `POST /api/documents`, `ubah`: `/api/documents/[id]/edit`, `batal`: `/api/documents/[id]/cancel`.
  - `server/access.ts` checks the action when a route matches one, else EDIT as today.
- `documents` also gets `edited_by` uuid NULL, `edited_by_name` text NULL, `edit_reason` text NULL and `edited_at` timestamptz NULL. These go into `outbox_data`.
- New table `document_edits(id uuid7, document_id → documents, at, by_staff uuid NULL, by_name, origin 'CLOUD'|'GATE', reason, changes jsonb)`. It is the tablet's local history: gate edits are written by Task 8, and cloud rows arrive with each pulled item's `riwayat` (Task 6). It is not an outbox kind.
- **First, check:** does `outbox_tulis` build the payload when the row is queued, or when agen-lokasi reads it? Two offline edits must reach the cloud as two versions. If the payload is built at read time, store the snapshot at queue time, and pin it with a test (`test_outbox_snapshot_per_update`).

- [ ] **Step 1: Write a failing migration test.** It runs upgrade on a DB holding two documents and checks:
  - Old rows have `source 'GATE'`.
  - `number_key` is `LO:LO/1` for `' lo/1'`.
  - Inserting a GATE row without a reason fails the CHECK.
  - Two live rows with the same key fail the unique index, unless one has `conflict = true` or is CANCELLED.
  - `doc_check` is true on a DB without the row, and kept false on one that had false.
  - Downgrade restores the old unique constraint.
- [ ] **Step 2: Run, expect failure.** Run `make test-edge`.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Verify.** Run `make test-edge`. Expected: all pass.
- [ ] **Step 5: Commit** `feat(edge): document origin, maker, conflict and number key`.

### Task 6: Inbox for pulled documents

**Files:**
- Modify: `edge/spbe_edge/serah.py` (route `POST /v1/inbox/documents`).
- Create: `edge/spbe_edge/sync/inbox_dokumen.py`.
- Test: `edge/tests/test_inbox_dokumen.py`.
- Modify: `docs/ARCHITECTURE.md:37-41` (the downlink now exists), `docs/SPEC-SYNC-BPT.md` (mirror §4.8 and §4.8a; bpt wins).

**Interfaces:**
- Consumes: Task 5's columns; Task 3's item shape.
- Produces `terapkan(tx, items: list[dict], waktu_server: str) -> int`. Per item:
  - **Unknown id:** insert as `source` from the item (`CLOUD` when absent).
  - **Known id:** update only when `(updated_at)` is strictly newer than the stored one. A stored IN_USE or CONSUMED row never moves back to OPEN or CANCELLED. The barrier decision stands; this is Review Focus 2.
  - **Clash with a different live row** (same `number_key`) where the local row is GATE: set the local row's `conflict = true`, then insert the cloud row. Where the local row is CLOUD, take the item as `conflict = true`.
  - Store `conflict` from the item.
  - Upsert each `riwayat` row into `document_edits`, keyed by its cloud history name, so re-applying the same page adds nothing.
  - Writes made by the inbox must **not** queue outbox rows. Set a transaction-local setting `spbe.dari_awan = on` that `outbox_tulis` skips. A GATE row's local conflict flag is an exception: it is queued, so the cloud sees it.

  It writes `sync_state.docs_pulled_at = now()` in the same transaction, and returns the count. The route uses the same bearer as `/v1/outbox`, a 2 MB body cap, and 400 on a bad body.

- [ ] **Step 1: Write failing tests:**
  - insert
  - idempotent re-apply (the same page twice leaves one row and identical values)
  - older `updated_at` ignored
  - IN_USE not reverted by a CANCELLED item
  - clash with a local GATE row (both stored, local `conflict` true)
  - no outbox row for a plain pulled insert
  - `docs_pulled_at` set
  - bad bearer gives 401
- [ ] **Step 2: Run, expect failure.** Run `make test-edge`.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Verify.** Run `make test-edge`. Expected: all pass.
- [ ] **Step 5: Commit** `feat(edge): accept SPA/LO pulled from the cloud`.

### Task 7: Gate checks the typed number

**Files:**
- Modify: `edge/spbe_edge/orchestrator/lane_in.py` (`documents()`, holds), `edge/spbe_edge/orchestrator/controller.py:436-446,478-481`, `edge/spbe_edge/db/repo.py:108-124` (replace `active_documents` with `document_by_number`), `edge/spbe_edge/api/lanes.py` (route `POST /lanes/{id}/document`).
- Test: `edge/tests/test_lane_in.py`, a new scenario `edge/tests/scenarios/doc_typed_number.yaml`.
- Modify: `docs/FLOW-GATE.md`, `docs/SPEC-EDGE.md` §4.1.

**Interfaces:**
- Produces:
  - `repo.document_by_number(tx, type: str, number: str) -> Document | None`. It matches on `number_key` among rows with `NOT conflict` and `deleted_at IS NULL`. If only a conflict row exists, it returns that row, so the reason can say so.
  - Route `POST /lanes/{id}/document {type, number}`. It is allowed only while the lane is in `DOC_CHECK`, and carries `x-staff-id`.
  - Decision order and hold codes (added to `lane_in.py` holds):
    1. `DOC_NOT_FOUND`
    2. `DOC_CANCELLED`
    3. `DOC_USED` (IN_USE or CONSUMED)
    4. `DOC_NOT_YET`
    5. `DOC_EXPIRED`
    6. `DOC_WRONG_TYPE` (SPA needs a skid tank, LO an agent truck)
    7. `DOC_WRONG_VEHICLE` (SPA: `vehicle_id` differs)
    8. `DOC_WRONG_COMPANY` (LO: `company_id` differs from the vehicle's company)

    Then OK. On OK the document is bound to the visit, and OPEN→IN_USE stays where it is today (barrier open). `DOC_MULTIPLE` is removed, since a typed number is unique.
  - With `doc_check` off, nothing changes (step hidden).

- [ ] **Step 1: Write failing tests:** one per hold code above, plus OK. Also:
  - `" lo/1"` finds `LO/1`.
  - A CONSUMED LO typed for a second truck gives `DOC_USED`. This is the 1 LO = 1 truck = 1 trip rule.
  - The YAML scenario: truck in, number typed, barrier opens, exit, then the doc is CONSUMED.
- [ ] **Step 2: Run, expect failure.** Run `make test-edge`.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Verify.** Run `make test-edge`. Expected: all pass.
- [ ] **Step 5: Commit** `feat(edge): check the SPA/LO number the operator types`.

### Task 8: Tablet: type the number, make a manual document, see the sync time

**Files:**
- Modify: `apps/web/src/server/documents.ts` (`documentIn` gains `reason`; `createDocument(tx, input, staff)` stores `source 'GATE'`, `created_by`, `created_by_name`, `reason`, `cloud_checked`).
- Modify: `apps/web/src/app/api/documents/route.ts` and `[id]/cancel/route.ts`, which pass `staffOf(req)`.
- Modify: `apps/web/src/server/agen.ts` (`cekDokumen(type, number): Promise<{online: boolean, ada?, di_spbe_ini?, status?, spbe_nama?}>`, 3.5 s abort).
- Modify the gate step: `apps/web/src/app/gate/_parts/steps.ts`, `details.tsx`, and a new `_parts/document-input.tsx` (number field, Periksa, and on `DOC_NOT_FOUND` a "Buat dokumen manual" form prefilled with the truck's company and vehicle, with a required reason ≥ `REASON_MIN`).
- Modify: `apps/web/src/app/dokumen/` (columns Sumber, Dibuat oleh, Alasan, Status cek; the "Bentrok" pill; the header line "Data dokumen terakhir diperbarui HH:MM" from `sync_state.docs_pulled_at`, or "Belum pernah diperbarui").
- Modify: `apps/web/messages/id.json` and `en.json`. Add every new code: holds `DOC_CANCELLED`, `DOC_USED`, `DOC_NOT_YET`, `DOC_WRONG_TYPE`, `DOC_WRONG_VEHICLE` and `DOC_WRONG_COMPANY`, plus errors `DOCUMENT_TAKEN_CLOUD`, `REASON_REQUIRED` and the source labels `CLOUD` "Cloud" and `GATE` "Manual gate".
- Create: `apps/web/src/i18n/raw-codes.test.ts`.
- Hak Akses page (`app/developer/hak-akses/`, `/api/permissions`): under each feature with `actions`, one checkbox per action, labelled in `id.json`/`en.json` (`actions.dokumen.buat_manual` "Buat manual", `ubah` "Ubah", `batal` "Batalkan"). An action is ticked only while VIEW is held, and it is saved and audited as `GATE_PERMISSIONS`, like today.
- Edit at the gate (when the staff's role holds the `ubah` action on `dokumen`):
  - `apps/web/src/server/documents.ts` `editDocument(tx, id, changes, reason, staff)`. It works only on OPEN rows (Decision 12's messages, as error codes `DOCUMENT_IN_USE`, `DOCUMENT_CONSUMED`, `DOCUMENT_CANCELLED`). It checks `alasanJelas`, the same rule as bpt's `alasan_jelas`, and refuses a no-change edit.
  - It writes the fields plus `edited_*`, and a `document_edits` row with `origin 'GATE'`.
  - Route `app/api/documents/[id]/edit/route.ts` passes `staffOf(req)`.
  - On the Dokumen page: an **Ubah** button (hidden without the `ubah` action; Batalkan and the gate's "Buat dokumen manual" likewise follow `batal` and `buat_manual`), a **Riwayat** panel and the pill "Diubah di gate".
- Test: `apps/web/src/server/documents.int.test.ts`, an e2e spec `e2e/dokumen-gate.spec.ts`; `e2e/fake-agent.ts` gains `/v1/agent/dokumen/cek`.
- Modify: `docs/TODO.md` (close T-54, link this plan), `docs/OPEN_QUESTIONS.md` #2 (answered: SPA/LO issued in BPT Auto cloud, typed by number), `docs/SPEC-DATA.md`, `docs/GLOSSARY.md` (Bentrok, Manual gate), `docs/PROGRESS.md`.

**Interfaces:**
- Consumes: Task 4's loopback route, Task 5's columns, Task 7's route and hold codes.
- Produces: `createDocument` flow:
  1. Validate the input (reason required, no unsafe text).
  2. Run the local `number_key` check. If it is taken, answer 409 `DOCUMENT_TAKEN` (the existing code).
  3. Call `cekDokumen`.
     - **`online` and `ada`:** answer 409 `DOCUMENT_TAKEN_CLOUD` with `{spbe_nama, status}`. The message is "Nomor {type} {number} sudah terdaftar di {spbe_nama} (status {label}). Dokumen tidak dibuat."
     - **`online` and not `ada`:** insert with `cloud_checked = true`.
     - **Offline:** insert with `cloud_checked = false`. The tablet shows "Disimpan. Belum dicek cloud: internet tidak tersambung."
  4. Audit `DOCUMENT_CREATE` with the staff id.

  A race between the online check and the insert is caught by the cloud's `tandai_bentrok` after the push.
- `raw-codes.test.ts` fails when a .tsx renders `{status}`, `{product}`, `{uom}`, `{source}` or `{type}` without `t(`. It also fails when any value of the DB CHECK sets (`OPEN`, `IN_USE`, `CONSUMED`, `CANCELLED`, `LPG_*`, `KG`, `CYL`, `CLOUD`, `GATE`) lacks a label key in either locale.

- [ ] **Step 1: Write failing tests:**
  - int: offline (the agent answers `{online: false}`) gives a row with `cloud_checked` false, `source` GATE, the staff name and the reason.
  - int: online and taken gives a 409 `DOCUMENT_TAKEN_CLOUD` and no row.
  - int: a missing reason gives 400 `REASON_REQUIRED`.
  - int: cancel records the staff.
  - int: `editDocument` on an OPEN row writes `edited_*` and a `document_edits` row with `changes` in labels; on an IN_USE row it answers `DOCUMENT_IN_USE`; the reason "aaaaaaaaaa" answers `REASON_UNCLEAR`; a role without the `ubah` action gets 403 while `buat_manual` still works; a role migrated from EDIT holds all three actions; two edits in a row queue two outbox rows with different payloads.
  - `raw-codes.test.ts`.
  - e2e: type an unknown number, see the "Buat dokumen manual" form, fill in the reason, the barrier opens, and the "Dokumen" page shows Manual gate, the operator name and the reason. Also: type a used LO and see "sudah dipakai".
- [ ] **Step 2: Run, expect failure.** Run `make test`, `make test-web-db` and `make e2e`.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Verify.** Run `make check`. Expected: it passes (docs, comments and i18n checks included).
- [ ] **Step 5: Commit** `feat(web): type the SPA/LO number at the gate and make a manual one with a reason`. Open the PR to `dev`.

### Task 9: End to end on the two-machine rig, then release

- [ ] **Step 1:** Local cloud (`cloud.localhost` with bpt from Task 3) plus the `pc-spbe-paket` VM with agen-lokasi (Task 4) and spbe-gate (Tasks 5–8). Run the bundle `deploy/pc-spbe/bundle.sh`. Then:
  1. Create an LO in the cloud as `pemilik.smd` for PT Chunur. Within 60 s it is on the tablet's Dokumen page with the new "terakhir diperbarui" time.
  2. Type it at the gate: the barrier opens. The cloud shows it IN_USE, then CONSUMED after exit.
  3. Type the same number for a second truck: `DOC_USED`.
  4. Make a manual LO online with a number that exists at another SPBE: refused, with the message.
  5. Cut the VM's network and make a manual LO with a number created in the cloud meanwhile. It is accepted with "Belum dicek cloud". Reconnect: the cloud page shows it **Bentrok** with the operator's name and reason, and the tablet shows the conflict pill.
  6. Kill agen-lokasi mid-pull: no duplicate rows, and the cursor resumes.
  7. Edit an OPEN LO's plate at the gate offline, twice, with reasons. Reconnect: the cloud's Riwayat shows both edits with the operator, time and reason, and the "Diubah di gate" pill. Edit qty in the cloud: within 60 s the tablet's Riwayat shows it. Try to edit or cancel an IN_USE LO from the cloud: the message names the plate and the time.
  8. In Hak Akses, untick `ubah` on Dokumen for the gate keeper role: the Ubah button disappears for that role and the API answers 403, while Buat manual still works. Switch `dokumen_spbe_edit` off for Pertamina MOR in Setelan Akses: the cloud's Ubah is gone for that role.
- [ ] **Step 2:** Run `/run-checks` on bpt (`spbe`, `dokumen_spbe`, `perangkat`, `perangkat_gerbang`, `akses`, `peran`, `blokir`, `replikasi.skema`, `replikasi.log`, the Desk crawl).
- [ ] **Step 3:** Merge and release in order: bpt (tag `v` + `__version__`, playbook cloud, then demo), agen-lokasi `main`, spbe-gate `dev`. Rebuild `setup-pc-spbe.run`. Every server step waits for Abel.
