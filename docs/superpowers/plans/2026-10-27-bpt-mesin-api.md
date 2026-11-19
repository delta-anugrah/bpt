# BPT Machine Path (Incoming API + Fake Machine) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A BPT machine can send retest results to the cloud through `bpt.mesin.kirim` (a token per machine, the BPT taken from the account,
idempotent), and the fake machine `tools/mesin_tiruan.py` proves the machine → cloud → on-prem flow end to end.

**Architecture:** A new module `bpt/mesin.py`: machine accounts (`buat_mesin`), validation of the submission, Retest Tabung insert through the normal
controller (the `rbs` rules and `after_insert` run, doc_events record the replication log), rate limit and audit.
The token gate (`replikasi.auth.saring_token`) gets a branch for the role `Mesin BPT`, the layer 4b pattern. Off unless the site
config `bpt_mesin = 1`; mode salinan always refuses.

**Tech Stack:** Frappe `2231252`, Python 3.14 (server), Python stdlib only (the fake machine), werkzeug test `Client`.

**Spec:** `docs/superpowers/specs/2026-10-23-bpt-onprem-cloud-design.md` revision 3 §6.7, A8, T24; §5 (field
`id_mesin` in `tidak`).

## Global Constraints

- The Global Constraints of the P3 plan (`docs/superpowers/plans/2026-10-27-bpt-onprem-p3.md`) apply, including the per-task
  security rule (leak-hunter before the commit of every task here, because all of them touch auth or a whitelist).
- Not decided yet (waiting for Mas Samuel's answer): a per-retest seal from the machine so on-prem can prove the data was not
  changed in the cloud. This plan does not close that road: `kirim` accepts extra unknown keys only if
  the submission version adds them later.
- Off by default: without `bpt_mesin = 1` the endpoint refuses (403 "Ditolak. ID <id>"); mode salinan always refuses.
  A site without machine accounts does not change behavior.
- Role `mesin.PERAN = "Mesin BPT"`: a Website User, no Desk, no DocType permissions. Field `User.bpt_mesin_bpt` (Link
  Plant Floor, permlevel 1, read_only) through a `bpt_` custom field in `setup.py`.
- **The BPT never comes from the submission**: `plant_floor = User.bpt_mesin_bpt`. A `plant_floor` or `bpt` key in the submission is
  ignored.
- Derived values are not accepted from the machine (status, alasan_afkir, jumlah_plat, berat_akhir, jalur_pas,
  persen_pengembangan, tanggal, retest_ke, source): those keys in a submission → that retest is `tolak` with reason
  `field-turunan`, so the vendor knows.
- Limits: 200 retests per submission, body 1 MB, `id_mesin` 1-64 characters `[A-Za-z0-9._:-]`, 18 trail rows, `BATAS_PANGGIL_MESIN
  = 60` per 60 seconds per account (config `bpt_mesin_batas_panggil`).
- Value ranges (outside → `tolak` with code `<field>-rentang`): `waktu_baca` within the last 30 days and ≤ now + 5
  minutes; `kelas` R1-R4 (R4 is refused if the BPT has no annealing: `Alokasi Tabung.annealing` = 0); `gas_dibuang`
  0-3 kg; `p1` 1-100 and `p2` 0-100 integers with `p2 <= p1` (units as in the seed: `p1` 30-36, `p2` 0-5), both may be empty for R2 and Bocor; `tebal_plat` 0-5 mm; `berat_aktual` 3-7 kg;
  `tebal_cat` 0-500 µm; `torsi_valve` 0-30 Nm; `tahun_pembuatan` 1970-this year; `berat_tertulis` 4-6 kg; text ≤ 140
  without `` < > " ' & ` ``; `bukti` pattern `periksa.POLA_BUKTI`; `langkah` 1-18 unique, `status` Lulus/Gagal, `waktu`
  `HH:MM:SS`.
- Responses and logs never hold a traceback, retest contents, or a token.

## Review Focus

1. The machine resends the same submission after a timeout (the first answer was lost). It must be `sudah` with the same retest
   name, no duplicate, the cylinder's `jumlah_retest` not raised twice. Tested in Task 3 Step 1.
2. One broken retest in the middle of a submission of 200. The others still go in, the broken one is `tolak`, no half retest (a parent
   without its trail). Tested in Task 3 Step 1.
3. A machine token used on `/api/resource/Retest Tabung`, `frappe.client.insert`, or with a cookie. Must be 403. Tested
   in Task 2 Step 1.
4. Two machines at two BPTs send the same `id_mesin`. Both must go in (the idempotency key is per account). Tested in
   Task 3 Step 1.
5. The same cylinder arrives from two retests in one submission (a retest again the same day). Must be ordered by `waktu_baca`,
   `retest_ke` 1 then 2. Tested in Task 3 Step 1.

---

### Task 1: Fields and role

Spec §6.7 (machine accounts, idempotency), §5.

**Files:**
- Modify: `bpt/bpt/doctype/retest_tabung/retest_tabung.json`, `bpt/replikasi/skema.py`, `bpt/setup.py`
- Create: `bpt/mesin.py` (constants and an initial `_check`)

**Interfaces:**
- Produces:
  - `Retest Tabung.id_mesin`: Data 140, `unique: 1`, `read_only: 1`, `no_copy: 1`, in the last section; `skema.REPLIKA
    ["Retest Tabung"]["tidak"] = ("id_mesin",)`.
  - Custom field `User.bpt_mesin_bpt` (Link Plant Floor, permlevel 1, read_only, below `bpt_mor`).
  - Role `Mesin BPT` created by `ensure_setup` (`desk_access` 0).
  - `mesin.PERAN = "Mesin BPT"`, `mesin.METODE = ("bpt.mesin.kirim",)`, `mesin.VERSI = 1`, `mesin.BATAS_RETEST = 200`,
    `mesin.BATAS_PANGGIL_MESIN = 60`.
  - `mesin.pengguna_mesin(user: str) -> bool` (False for Administrator/Guest, pattern `replikasi.pengguna_replikasi`).

- [ ] **Step 1: Write the failing check** `mesin._check()` part 1 (no writes): `frappe.get_meta("Retest
  Tabung").get_field("id_mesin").unique == 1`; `"id_mesin" in skema.REPLIKA["Retest Tabung"]["tidak"]`;
  `frappe.db.exists("Role", PERAN)`; `pengguna_mesin("Administrator") is False`.
- [ ] **Step 2: Run** `bench --site bpt.localhost execute bpt.mesin._check` → fails.
- [ ] **Step 3: Implement**; bump `modified` in the Retest Tabung JSON; migrate.
- [ ] **Step 4: Run** migrate, `mesin._check`, `skema._check`, `setup._check_seed` → pass.
- [ ] **Step 5: Commit** `feat(mesin): machine role, its BPT field and the idempotency key on Retest Tabung`

### Task 2: Machine accounts and the token gate

Spec §6.7 (machine accounts, token gate), T24, Review Focus 3.

**Files:**
- Modify: `bpt/mesin.py`, `bpt/replikasi/auth.py`

**Interfaces:**
- Consumes: `mesin.PERAN`, `mesin.METODE`, `replikasi.tolak`, `replikasi.audit_terbatas`, `blokir.panggilan`.
- Produces:
  - `mesin.buat_mesin(plant_floor: str, nama: str, keluar: str, ip: str | None = None) -> str`: mode tunggal or
    sumber; the Plant Floor must exist with a `bpt_kode`; email `mesin-<bpt_kode lower>-<nama slug>@mesin.invalid`; pattern
    `sumber.buat_klien` (a Website User without a password, exactly the role `PERAN`, refuses a user who has other roles, key rotation,
    file 0600, commit); sets `bpt_mesin_bpt`; `ip` (CIDR, optional) is stored in the site config `bpt_mesin_ip = {email:
    [CIDR]}` by our team, this function only prints the reminder.
  - `auth._saring_mesin(user: str) -> None`, called by `saring_token` for `mesin.pengguna_mesin(user)` before the other
    branches: the same as `_saring_replikasi` (the `token` header exactly `key:secret` of that user, no cookie session or
    `sid`), then `mode() in ("tunggal", "sumber")` and `blokir.panggilan()` is a method in `mesin.METODE`; if
    `bpt_mesin_ip` has an entry for that user, `X-BPT-IP` (overwritten by nginx `mesin.<domain>`, P4) must be inside it. A refusal →
    `replikasi.tolak("mesin:<reason>", user=..., path=replikasi.jalur())`.

- [ ] **Step 1: Write the failing check** `mesin._check()` WSGI part (commit, pattern `replikasi.auth._check`; a throwaway
  account through `buat_mesin` for the seed SMD BPT into a temporary file; `finally` deletes the user, the file, the rate limit keys):
  `kirim` with a token → not 403 (in this task 417/200 is fine per the stub); a token to `/api/resource/Retest Tabung`,
  `/api/method/frappe.client.insert`, `/api/method/bpt.replikasi.sumber.tarik` → 403; a cookie login (a random password in the
  check) then `kirim` with the cookie → 403; a token with another user's `key` → 403; `konfig_uji(bpt_mode="salinan")` → 403;
  `bpt_mesin_ip` holding `203.0.113.0/24` and `X-BPT-IP: 198.51.100.1` → 403; `buat_mesin` a second time → the old key 401/403;
  `buat_mesin` for the email of a demo owner user (monkeypatch the slug) → `ValidationError`.
- [ ] **Step 2: Run** `mesin._check` → fails.
- [ ] **Step 3: Implement**; `kirim` for now: `_jaga_mesin()` then `{"versi": VERSI}` (Task 3 fills it in).
- [ ] **Step 4: Run** `mesin._check`, `replikasi.auth._check`, `sumber._check`, `peran._check` → pass.
- [ ] **Step 5: Commit** `feat(mesin): per-machine accounts limited to the machine endpoint by the token gate`

### Task 3: The body of `kirim`

Spec §6.7 (in the cloud, idempotency, the answer, limits), Review Focus 1, 2, 4, 5.

**Files:**
- Modify: `bpt/mesin.py`

**Interfaces:**
- Consumes: `rbs`, `setup.STATIONS`, `setup.SUMBER` (the station name and source per step as a fallback if
  that BPT's Workstation has no `bpt_stasiun` = the step), `periksa.POLA_BUKTI` (P3 plan Task 3; if P3 is not yet
  done, define the same pattern in `mesin.py` and switch to an import when P3 lands).
- Produces:
  - `mesin._jaga_mesin() -> frappe._dict` (`user`, `plant_floor`, `id`): `bpt_mesin == 1` else `tolak("mesin:mati")`;
    mode salinan → `tolak`; `pengguna_mesin`; `bpt_mesin_bpt` filled and the Plant Floor exists; a Redis rate limit per user
    (pattern `sumber._jaga`, `incrby` then `expire`) → 429.
  - `mesin.periksa_retest(r: dict, plant_floor: str) -> tuple[dict | None, str | None]`: data ready to insert or a reason
    code (Global Constraints).
  - `mesin.kirim(versi, retest)` `@frappe.whitelist(methods=["POST"])`: `_jaga_mesin()`; `versi == VERSI`, `retest` a
    list of 1..200 (else 417 "Parameter tidak valid. ID"); ordered by `waktu_baca`; per retest: key `f"{user}:{id_mesin}"`
    already exists → `sudah` + name; else savepoint → create the Tabung LPG if it is not there (status `Dalam Retest`, fields from
    `tabung`) → `frappe.get_doc({"doctype": "Retest Tabung", ...}).insert(ignore_permissions=True)` with
    `plant_floor`, `source "Mesin"`, `retest_ke = jumlah_retest + 1`, `id_mesin`, the trail (`stasiun` from that BPT's
    Workstation, `sumber` from `setup.SUMBER`) → `baru` + name; a validation error or `UniqueValidationError` (a race of two
    identical submissions) → rollback to the savepoint → `sudah` if the key now exists, else `tolak` with the code. Returns
    `{"versi", "id", "hasil": [{"id_mesin", "hasil", "nama"|"alasan"}]}`. One audit line `logs/bpt.mesin.log`
    (logger `bpt.mesin`): user, plant_floor, count per result, ms.

- [ ] **Step 1: Write the failing check** `mesin._check_kirim()` (rollback, calls `kirim` directly with
  `frappe.set_user(<the test machine account>)` and a fake `frappe.local.request` like `blokir._check`; the account is created in the check):
  1. One valid retest (class R3, `berat_aktual` 4.88, `p1` 35, `p2` 2) → `baru`; the Retest is stored with the account's
     `plant_floor` (even if the submission holds another BPT's `plant_floor`), `status Lulus`, `jalur_pas "T2"`, `jumlah_plat 2`, `source
     "Mesin"`; the new Tabung `Siap Kirim`, `jumlah_retest 1`; there are `Log Replikasi` rows for the Retest and the Tabung in
     `konfig_uji(bpt_mode="sumber")`.
  2. Send exactly the same again → `sudah` with the same name; the number of Retests and `jumlah_retest` do not change (Review Focus 1).
  3. A submission of 3 retests with the middle one `p1 = "x"` → `baru`, `tolak` (`p1-tipe`), `baru`; the refused retest leaves
     neither a Retest nor a Trail (Review Focus 2).
  4. A submission holding `status: "Lulus"` → `tolak` (`field-turunan`).
  5. A second machine account at another BPT with the same `id_mesin` → `baru` (Review Focus 4).
  6. Two retests of the same cylinder, `waktu_baca` reversed in the submission → `retest_ke` 1 then 2 by time (Review Focus 5).
  7. Class R4 at a BPT without annealing → `tolak` (`kelas-annealing`); `bocor_awal` 1 → `status Afkir`, `alasan_afkir
     Bocor`; `waktu_baca` 31 days ago → `tolak` (`waktu_baca-rentang`); 201 retests → 417.
  8. `bpt_mesin` not set → `PermissionError` with text "Ditolak. ID".
- [ ] **Step 2: Run** `bench --site bpt.localhost execute bpt.mesin._check_kirim` → fails.
- [ ] **Step 3: Implement**.
- [ ] **Step 4: Run** `mesin._check_kirim`, `mesin._check`, `log._check` (the insert goes through Document, so there is no new
  unlogged write), `skema._check` → pass.
- [ ] **Step 5: Commit** `feat(mesin): kirim stores machine retests through the RBS rules, idempotently`

### Task 4: Fake machine

Spec §6.7 (fake machine).

**Files:**
- Create: `tools/mesin_tiruan.py`
- Modify: `.claude/rules/tools.md`

**Interfaces:**
- Produces: `python3 tools/mesin_tiruan.py --url <https://host> --kunci <file key:secret> [--n 20] [--terus --jeda 30]
  [--ulang 0.2] [--seed 1] [--ca <file>] [--host <Host header>]`. Python stdlib only (`urllib.request`, `ssl`,
  `json`, `random`, `argparse`), does not import `bpt` (imitates a real machine). Generates retests with a spread
  like `setup._buat_retest` (class, leak ~0.5 %, expansion ~0.65 %, weight 4.64-5.04 kg, trail 1-18 following the
  class and afkir), `id_mesin` `TIRUAN-<seed>-<number>`, `waktu_baca` now with zone `+07:00`. `--ulang` = the share of the
  previous submission that is sent again. Prints a summary per submission (`baru`, `sudah`, `tolak` per reason) and exits
  1 if there is an unintended `tolak` or HTTP ≠ 200.

- [ ] **Step 1: Write the failing test**: run `python3 tools/mesin_tiruan.py --url http://bpt.localhost:8001 --kunci
  <file from buat_mesin> --n 20 --ulang 0.5` on the tunggal site with `bench --site bpt.localhost set-config bpt_mesin 1`
  (remove it again afterwards) → it must fail because the file does not exist yet.
- [ ] **Step 2: Implement** the script.
- [ ] **Step 3: Run** the Step 1 command twice → the first time `baru 20`, the second time `baru 20, sudah 10`, exit 0;
  the number of Retests of that BPT rises by exactly 40. Then `bench --site bpt.localhost set-config bpt_mesin 0` and delete the test account
  and the `TIRUAN-*` retests (the cleanup commands are in the script's docstring).
- [ ] **Step 4: Commit** `feat(tools): fake machine that posts sample retests to bpt.mesin.kirim`

### Task 5: End to end and close

Done 2026-10-27 (fded1a4, 043a776; fix round: 158cbce, 1fcda6c, 4c6929f).

Spec §6.7 (end-to-end test). Needs P3 Task 13 (two sites, `gerbang_dev.py`).

**Files:**
- Modify: `tools/e2e_salinan.sh`, `CLAUDE.md`, `.claude/rules/replikasi.md`, `.claude/rules/peran.md`,
  `docs/deploy-prep.md` (hostname `mesin.<domain>`, a one-path server block, `bpt_mesin`)

- [ ] **Step 1:** On `cloud.localhost`: `set-config bpt_mesin 1`, `buat_mesin` for one BPT. Add a step to
  `tools/e2e_salinan.sh`: `mesin_tiruan.py --n 50 --ulang 0.2` to the cloud → `salinan.putaran` on on-prem → 50 `TIRUAN-*`
  retests exist on on-prem with the same `REPLIKA` contents (`cocok.cocokkan` today → `diperbaiki 0`), and on-prem's Dasbor Proses
  counts them.
- [ ] **Step 2: Run** `tools/e2e_salinan.sh` → every step passes (P3 + machine).
- [ ] **Step 3:** `/run-checks`, agent `leak-hunter` (focus `mesin.py`, `auth._saring_mesin`), `docs-sync`, `docs-sweep`;
  fix the findings and docs (CLAUDE.md: `bpt.mesin._check`, `_check_kirim`, App map `bpt/mesin.py`, role Mesin BPT).
- [ ] **Step 4: Commit** `docs: machine ingestion path and its end-to-end test`

## Outside this plan

- nginx `mesin.<domain>` and negative tests through nginx (P4). mTLS per machine and the final shape of the submission: after the
  machine vendor is clear (spec §14, A8).
