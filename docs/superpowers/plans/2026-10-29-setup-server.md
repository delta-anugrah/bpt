# First-time server setup (`make setup-cloud`, `make setup-onprem`) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** One command sets up a fresh cloud (mode sumber) or on-prem (mode salinan) site: mode, migrate, the first
accounts, the replication client, the checks. A rerun changes nothing and recreates nothing.

**Architecture:** A bench-only Python module `bpt/pasang.py` holds every decision and every write (guards, accounts,
replication client, final state check); it is never whitelisted. A shell script `tools/pasang_server.sh` runs the
bench commands in order (set-config, migrate, scheduler, `bench execute bpt.pasang.*`, the `_check`s) through one
variable `BENCH_CMD` (plain `bench` from `$BPT_BENCH`, or `docker compose exec backend bench`). A root `Makefile`
exposes `setup-cloud` and `setup-onprem`. Secrets (OTP key, temporary passwords) are printed once to the terminal by
the Python, never returned to bench's output, never written to a log.

**Tech Stack:** Frappe (bench execute), bash, make.

**Spec:** `docs/superpowers/specs/2026-10-23-bpt-onprem-cloud-design.md` §7.1 ("Urutan akun") and §7.2 A; to-do in
`docs/deploy-prep.md` "Data and users".

Superseded 2026-10-31: Administrator's and the developer's passwords are typed in `pasang.sandi_akhir`; the developer gets no temporary password; the cloud developer's OTP comes from `akun.daftar_otp_bench`.

Superseded 2026-10-31: Administrator's and the developer's passwords are typed in `pasang.sandi_akhir`; the developer gets no temporary password; the cloud developer's OTP comes from `akun.daftar_otp_bench`.

## Global Constraints

- Bench only: nothing in `bpt/pasang.py` is `@frappe.whitelist`. Its `_check` asserts that.
- Test only on `cloud.localhost` (bpt_mode sumber) and `onprem.localhost` (salinan). The script refuses `bpt.localhost`.
  Never a remote server, never the demo, no tag, no push.
- A secret is shown once: to stdout only when stdout is a TTY, else to the 0600 file named by `SANDI_KE` (created
  0600 with `os.open(..., 0o600)` + `fchmod`, like `sumber.buat_klien`). Neither available and something would be
  created → refuse before any write. Never in a return value, an exception text, `logs/*`, or `akun.audit`.
- Idempotent: every step reads state first; an existing correct account is "sudah" and untouched (no new password,
  no new OTP key, no new API key). An existing account that is not what the step would make is refused, never
  promoted or taken over.
- Mode switch: set only when the site's `bpt_mode` is unset/`tunggal` or already the target. Any other value (another
  mode, a typo) refuses. On-prem additionally refuses switching a site that already holds rows of any
  `skema.REPLIKA` DocType (a copy starts empty and fills from the cloud).
- Reuse, don't duplicate: `akun.reset_otp("Administrator")` (cloud OTP), `akun.beri_sandi_sementara`, `akun.buat_admin`,
  `peran.atur`, `sumber.buat_klien`, `log.catat_banyak`, `salinan.Klien()` (config validation).
- Indonesian user-facing text; code comments in English like the surrounding code; tabs.
- nginx, mTLS certificates, the gate secret (`bpt_replikasi_gerbang`) and `bpt_replikasi_klien` are P4: not set
  here, only reported as missing.

## Rulings (Abel asleep; defaults from the brief, plus these)

1. One variable `BENCH_CMD` (default `bench`, run inside `BPT_BENCH`); Docker: `BENCH_CMD="docker compose -f <yml> exec backend bench"`.
2. Developer email `DEV_EMAIL` is required (no default; spec §7.1 names `marcoabel25@gmail.com`, docs show it as the example).
3. Owners file `PEMILIK=<csv>` (header `company,bpt,email[,nama]`) is optional: a fresh cloud has no BPT yet
   (Administrator creates companies and Plant Floors in Desk), so the first run skips owners and says so; rerun after.
   The script reads the CSV on the host and passes rows as kwargs, so Docker mode needs no file inside the container.
   Every row is checked before anything is written: company exists, `bpt` is a Plant Floor of that company, email
   valid, a company at most once in the file. The owner gets the whole company (`peran.atur(user, company)`).
4. The cloud also creates the replication user (`sumber.buat_klien`) when no user holds `replikasi.PERAN`; email
   `REPLIKASI_EMAIL` (default `replikasi@<site>`), token to `TOKEN_KE` (default `<site>/private/bpt_replikasi.token`,
   0600). An existing replication user is never rotated.
5. Initial change-log fill: on the cloud, records of `skema.REPLIKA` with no Log Replikasi row get one
   (`log.catat_banyak`, set difference per DocType), then default `bpt_isi_awal` is set; with it set the step is skipped.
6. On-prem replication client config: each `SALINAN_*` variable given is written to site config; a key not given
   keeps its value; then `salinan.Klien()` must construct. Broken or missing → fail, unless `SALINAN_NANTI=1` (P4 not
   ready), which reports "belum" in the summary.
7. Scheduler: `bench enable-scheduler` unless `JADWAL=0` (the local test sites keep it off: e2e requires that).
8. Checks run at the end (no seed needed, no commits): both `bpt.replikasi._check`, `bpt.replikasi.skema._check`,
   `bpt.utils._check`, `bpt.blokir._check`; cloud `bpt.alokasi._check_mode`; on-prem none of its own (amended: `bpt.blokir._check` asserts tunggal's open screens and `bpt.replikasi.kunci._check` needs demo users, which `seed_demo` never makes on a copy);
   then `bpt.pasang.periksa`. A check that cannot pass on a real sumber/salinan site for environment reasons is
   dropped from the list with the reason in the final report.
9. A temporary password expires after 24 h (`akun` gate). A rerun does not re-issue it; the docs point to
   `bpt.replikasi.akun.reset_otp <email>` for a new one.

## Review Focus

- A rerun after a crash halfway (mode set, migrate done, developer made, owners not): finishes the rest, prints only
  the new secrets. Test: `_check` runs `cloud()` twice in one rolled-back transaction; the second returns all "sudah".
- Stdout piped to a file (`make setup-cloud | tee log`): must not write a password into that file. Test: `_check`
  fakes a non-TTY stdout with no `sandi_ke` and asserts the refusal happens before any user exists.
- An email in the CSV that belongs to an existing operator, System Manager or Administrator: refused, account
  unchanged. Test in `_check` (operator, `Administrator`).
- A CSV value with quotes or a newline: the kwargs built by the script stay a literal (Python `repr`), and `pasang`
  refuses the bad email. Test: Task 3 step with a crafted CSV.
- Site already in the other mode, or a typo'd mode: refused before set-config. Test in `_check` (`konfig_uji`) and a
  live run of `setup-onprem` against `cloud.localhost` in Task 3 (must exit non-zero, config unchanged).

---

### Task 1: `bpt/pasang.py` — guards, secrets, cloud accounts

**Files:**
- Create: `bpt/pasang.py`

**Interfaces:**
- Produces (all bench-only, return values contain no secret):
  - `awal(peran: str) -> dict`: `peran` is `"cloud"` or `"onprem"`. Refuses (`frappe.ValidationError`) per Global
    Constraints "Mode switch". Returns `{"mode": <current or "">, "target": "sumber"|"salinan", "ubah": bool}`.
  - `cloud(developer: str, pemilik: list | None = None, replikasi_email: str | None = None, token_ke: str | None = None, sandi_ke: str | None = None) -> dict`
    Requires `mode() == "sumber"`. Order: validate all input → plan → output target check → log fill (ruling 5) →
    Administrator OTP (only when `frappe.db.get_default("Administrator_otplogin")` is unset: `akun.reset_otp("Administrator")`)
    → developer (System Manager, `send_welcome_email` 0, `beri_sandi_sementara`) → owners (role `peran.PEMILIK`,
    `peran.atur(user, company)`, `beri_sandi_sementara`) → replication user (ruling 4). Returns
    `{"langkah": [{"langkah": str, "target": str, "hasil": "dibuat"|"sudah"|"dilewati", "catatan": str}]}`.
  - `_rahasia(sandi_ke) -> Keluaran`: collects `(label, nilai)` pairs; `tulis()` prints once at the end in one block
    headed "SIMPAN SEKARANG, tidak ditampilkan lagi", or writes the 0600 file.
  - `periksa(peran: str) -> dict`: state assertions (mode exact, `akun.setelan_2fa` applied, developer exists with
    System Manager, cloud: Administrator enrolled, replication user exists, each owner scoped to its company;
    on-prem: an Admin Pertamina exists, `Klien()` constructs or `SALINAN_NANTI`). Raises with the list of failures;
    returns `{"ok": [...], "belum": [...]}` (`belum` = P4 items: gate secret, `bpt_replikasi_klien`).
- Consumes: `bpt.replikasi.mode`, `konfig_uji`, `akun.*`, `peran.atur`, `sumber.buat_klien`, `log.catat_banyak`, `skema.REPLIKA`.

- [ ] **Step 1: Write `_check()` (rolled back, `konfig_uji(bpt_mode="sumber")`)** asserting:
  - `awal("cloud")` with mode `salinan` and `"Salinan "` → ValidationError; with `tunggal` → `ubah` True; with `sumber` → `ubah` False.
  - `cloud("dev.cek@contoh.invalid", pemilik=[{"company": <SMD company>, "bpt": <SMD pf>, "email": "pemilik.cek@contoh.invalid"}], sandi_ke=<tmp 0600>)`
    returns "dibuat" for developer and owner; the file holds two passwords and is mode 0600; the owner has a Company
    User Permission for SMD's company only; the developer has System Manager.
  - The same call again → every step "sudah", the file is not rewritten (mtime unchanged), password hashes unchanged.
  - Owner email of an existing operator / `Administrator` → ValidationError, roles unchanged.
  - BPT of another company, a company twice, an invalid email → ValidationError and `frappe.db.exists("User", ...)` False for every row (validated before writing).
  - Non-TTY stdout (patch `sys.stdout.isatty` to False) and no `sandi_ke` with a new account to make → ValidationError, user not created.
  - Nothing in `bpt.pasang` is whitelisted (`frappe.whitelisted` contains no `bpt.pasang.` function).
  - `frappe.db.rollback()` in `finally`; delete the tmp file.

- [ ] **Step 2: Run it, expect failure** — `cd $BPT_BENCH && bench --site cloud.localhost execute bpt.pasang._check` → ImportError/AttributeError.

- [ ] **Step 3: Implement `awal`, `cloud`, `Keluaran`, `periksa("cloud")`.** `_check` must not commit; `akun.reset_otp`
  and `buat_klien` commit, so `_check` skips the Administrator and replication steps by asserting the planner marks them
  ("sudah" on cloud.localhost, whose Administrator and replication user exist; if Administrator is not enrolled there,
  `_check` asserts the plan says "dibuat" without running it: split `_rencana_cloud(...) -> list[dict]` (reads only)
  from `_jalankan`).

- [ ] **Step 4: Run** `bench --site cloud.localhost execute bpt.pasang._check` → prints `pasang._check: ok`.
  Also `bench --site cloud.localhost execute bpt.replikasi.log._check` must not report a new untracked write.

- [ ] **Step 5: Commit** `feat(pasang): bench-only first-time setup of the cloud's accounts`.

### Task 2: `bpt/pasang.py` — on-prem

**Interfaces:**
- Produces: `onprem(developer: str, admin: str, sandi_ke: str | None = None, salinan_nanti: int = 0) -> dict`
  (requires `mode() == "salinan"`; developer as on the cloud; first Admin Pertamina via `akun.buat_admin(admin)` when
  no user holds `akun.ADMIN` with that email, "sudah" when it does, refused when the email is another account;
  then `salinan.Klien()` → "ok", `ConfigSalinan` → fail unless `salinan_nanti`); `periksa("onprem")`.

- [ ] **Step 1: Extend `_check`** with an on-prem part under `konfig_uji(bpt_mode="salinan")`, run on onprem.localhost:
  `awal("onprem")` refuses mode `sumber`, refuses `tunggal` when a Plant Floor exists; `onprem(dev, admin, sandi_ke)`
  twice → "dibuat" then "sudah"; the admin holds Admin Pertamina and Pertamina; an admin email of an existing
  System Manager is refused. `_check` dispatches on the real mode: on a sumber site the cloud part, on salinan the
  on-prem part.
- [ ] **Step 2: Run, expect failure** on `onprem.localhost`.
- [ ] **Step 3: Implement.** `buat_admin` and the 2FA settings write through the copy's fence the way they already
  do; do not add `frappe.flags.bpt_replikasi` (User is not replicated).
- [ ] **Step 4: Run** `bench --site onprem.localhost execute bpt.pasang._check` and the cloud one again → both ok.
- [ ] **Step 5: Commit** `feat(pasang): on-prem developer, first Admin Pertamina, client config check`.

### Task 3: `tools/pasang_server.sh` + `Makefile` + live runs

**Files:**
- Create: `tools/pasang_server.sh`, `Makefile`, `deploy/pemilik.contoh.csv` (header + one commented example row, `*.invalid` email)

**Interfaces:**
- `make setup-cloud SITE=<site> DEV_EMAIL=<email> [PEMILIK=<csv>] [REPLIKASI_EMAIL=] [TOKEN_KE=] [SANDI_KE=] [JADWAL=0] [BENCH_CMD=] [BPT_BENCH=]`
- `make setup-onprem SITE=<site> DEV_EMAIL=<email> ADMIN_EMAIL=<email> [SALINAN_URL= SALINAN_TOKEN= SALINAN_SERTIFIKAT= SALINAN_KUNCI= SALINAN_CA= SALINAN_PROXY=] [SALINAN_NANTI=1] [SANDI_KE=] [JADWAL=0] [BENCH_CMD=] [BPT_BENCH=]`
- Script steps, `set -euo pipefail`, each printed as `== <n>. <langkah>`: refuse `bpt.localhost` and an empty SITE →
  `execute bpt.pasang.awal` → `set-config bpt_mode` (only when `ubah`) → `migrate` → cloud: nothing more; on-prem:
  `set-config` each given `SALINAN_*` key (`bpt_salinan_url`, `_token_file`, `_sertifikat`, `_kunci_privat`, `_ca`,
  `_proxy`) → `enable-scheduler` unless `JADWAL=0` → `execute bpt.pasang.cloud|onprem --kwargs <repr-built>` →
  the checks of ruling 8 → `execute bpt.pasang.periksa`. kwargs built by `python3 -c` with `repr()` of each value
  (CSV parsed with `csv.DictReader`). Exit non-zero at the first failure. No `tee`, no log file.

- [ ] **Step 1: Write the script and Makefile.** `bash -n tools/pasang_server.sh` clean; `make -n setup-cloud SITE=x DEV_EMAIL=y` shows the call.
- [ ] **Step 2: Refusals live:** `make setup-cloud SITE=bpt.localhost DEV_EMAIL=a@b.invalid` → exit 2, nothing run;
  `make setup-onprem SITE=cloud.localhost ...` → `awal` refuses, `bpt_mode` of cloud.localhost still `sumber`; a CSV
  with `"x@y.invalid"",'` style quoting → refused by `pasang`, no user made.
- [ ] **Step 3: Cloud live (twice):** `make setup-cloud SITE=cloud.localhost DEV_EMAIL=dev.setup@contoh.invalid PEMILIK=<scratch csv: SMD company, SMD pf, pemilik.setup@contoh.invalid> SANDI_KE=<scratch>/sandi.txt JADWAL=0`
  → exit 0, secrets in the 0600 file only, the terminal output holds none (grep the captured stdout for the passwords: 0 hits).
  Second run → every step "sudah", no new file content.
- [ ] **Step 4: TTY path:** with `script -q /dev/null make setup-cloud ...` and a new owner row (MBD) → the password
  appears in the TTY output once, no `SANDI_KE` file.
- [ ] **Step 5: On-prem live (twice):** `make setup-onprem SITE=onprem.localhost DEV_EMAIL=dev.setup@contoh.invalid ADMIN_EMAIL=admin.setup@contoh.invalid SANDI_KE=... JADWAL=0`
  (the `SALINAN_*` keys already set by e2e `siapkan`) → exit 0; rerun → "sudah".
- [ ] **Step 6: e2e still passes:** `tools/e2e_salinan.sh uji <e2e folder>` → all 9 checks pass.
- [ ] **Step 7: Clean the test accounts** made on both sites (dev, owners, admin) with a `bench execute` one-off so
  the sites are as before, except Administrator's enrolment if this run made it (record which).
- [ ] **Step 8: Commit** `feat: make setup-cloud / setup-onprem`.

### Task 4: Docs, leak-hunter, docs-sync

- [ ] **Step 1:** `docs/deploy-prep.md` "Data and users": replace the to-do with how to run both targets, the
  variables, the rerun rule, the 24 h temporary password, and where P4 plugs in (certificates → `SALINAN_*` and
  cloud `bpt_replikasi_gerbang`/`bpt_replikasi_klien`; nginx before sumber goes internet-facing).
  `CLAUDE.md` Commands: the two make targets and `bpt.pasang._check`. `.claude/rules/tools.md`: `pasang_server.sh`.
  `.claude/rules/replikasi.md`: one bullet for `pasang.py`. `deploy/droplet/README.md`: the Docker form of `BENCH_CMD`.
- [ ] **Step 2:** `leak-hunter` on `bpt/pasang.py`, `tools/pasang_server.sh`, `Makefile`; fix every finding in this task.
- [ ] **Step 3:** `docs-sync` agent with the changed files; apply its findings.
- [ ] **Step 4:** rerun both `_check`s and `e2e_salinan.sh uji` after the fixes; commit `docs: first-time server setup`.
