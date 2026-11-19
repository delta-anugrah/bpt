# BPT Cloud Accounts: Mandatory 2FA + Owner Users Screen Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** On the cloud (`bpt_mode = sumber`) every Desk login requires an OTP as on the copy, and the Pemilik BPT has its own
"Pengguna" screen to manage its company's operators (create, change, activate/deactivate, temporary password, reset 2FA).

**Architecture:** Part A widens the 2FA regime in `bpt/replikasi/akun.py` from "salinan or an unknown mode" to "not
tunggal" through one new function `replikasi.wajib_2fa()`; the token path (`auth.saring_token`) is not touched. Part B
adds the module `bpt/replikasi/akun_pemilik.py` (the owner screen's methods), which reuses the Admin Pertamina machinery in
`akun.py` (temporary password + marker + the `tolak_sesi` gate, audit `bpt.akun.log`, `_tertutup`, validators), the Page
`pengguna-bengkel`, and the bundle `pengguna.bundle.js` made into two kinds of screen. The same "Pengguna" icon/sidebar
is used by both modes, gated per mode in `blokir.py`.

**Tech Stack:** Frappe `2231252` (bench `/Users/nexiomacbookpro/Desktop/Projects/pertamina/bpt-bench`, `BPT_BENCH`),
upstream ERPNext, MariaDB 11.8, Python 3.14, `pyotp` (shipped with Frappe), werkzeug test `Client`, Playwright (e2e).

**Spec:** `docs/superpowers/specs/2026-10-23-bpt-onprem-cloud-design.md` §7.2 (revision 4), with §7.1 as the pattern
imitated. The existing code rules: `.claude/rules/replikasi.md` (Accounts per mode and 2FA, Admin Pertamina
screen), `.claude/rules/peran.md`, `.claude/rules/blokir.md`.

## Global Constraints

- The Global Constraints of the P3 plan (`docs/superpowers/plans/2026-10-27-bpt-onprem-p3.md`) still apply: checks
  exactly `mode() == "<value>"` for what runs, `konfig_uji` only in `_check`, authentication tested through real WSGI,
  Indonesian names + English comments + Indonesian UI without `__()`, ruff + tabs + lines ≤ 110, JSON written by hand with
  `modified` bumped, restart `bench start` after editing `hooks.py` (this plan does not change `hooks.py`), English
  Conventional Commits **without a Claude attribution line**, no push.
- **Mode `tunggal` does not change at all** (the demo `demo-bpt.smagri.id`): no mandatory 2FA, no new screen, no
  new icon, `pastikan()` does not touch System Settings. Every task that touches `akun.py` or `blokir.py`
  asserts this in its check.
- **An unknown mode (a typo) fails closed:** 2FA is mandatory (`wajib_2fa()` True), the owner screen and the Admin Pertamina screen are closed.
- **Tokens do not change:** machine accounts (`bpt/mesin.py`) and the replication user come in through a token, never face an OTP;
  `auth.saring_token` is not edited. A machine's password login stays refused in every mode (already there).
- The owner screen has a single refusal text: `akun.TIDAK` = "Tidak diizinkan." (PermissionError), the reason is only in
  `logs/bpt.akun.log` through `akun._tidak` (throttled). A refused login answers with Frappe's generic text
  (`akun.GENERIK`).
- Passwords never enter a log, audit, Error Log, or an argument not named `pwd_*`; methods that hold a password
  are wrapped in `akun._tertutup`.
- No error dialog on a screen in use: the owner screen shows errors inside the screen (the pattern of
  `pengguna.bundle.js`), and the icon/sidebar only appear for those who can use the screen.
- Test sites: `bpt.localhost` (tunggal; other modes only through `konfig_uji` + rollback or a committing check that
  cleans up), `cloud.localhost` (sumber) and `onprem.localhost` (salinan) for `tools/e2e_salinan.sh`. All
  commands run from `$BPT_BENCH`.
- **Security per task:** a task that touches a whitelist, auth, boot, permissions, or `replikasi/` runs the `leak-hunter`
  agent over that task's diff before the commit; findings are patched in that task with an assert in its check.

## Review Focus

1. **A "strange" operator of the owner's company**: a BPT User who has the owner's Company permission but the Plant
   Floor permission of another company's BPT, or two Company permissions, or a System Manager written through SQL.
   Must be refused in all owner methods and must not appear in `daftar`. Tested in Task 2 Step 1.
2. **Another company's BPT in the request** (`simpan_user(..., plant_floor=<BPT MBD>)` by owner SMD, a direct POST).
   Must be refused and no User, Has Role, or User Permission is written. Tested in Task 2 Step 1.
3. **Tokens while cloud 2FA is on**: the replication user's `tarik` and the machine's `kirim` with System Settings 2FA active (role
   `All` flagged for 2FA). Must still be 200. Tested in Task 1 Step 1 (`sumber._check`, `mesin._check`).
4. **Mode tunggal**: an owner logs in with a password only, `pastikan()` runs, the icon and Page `pengguna-bengkel`. Must be
   exactly as before this plan (login works, settings do not change, the icon/Page are not there). Tested in Task 1 and
   Task 3.
5. **Old sessions and side doors on the cloud**: an owner session opened with a password before 2FA was turned on, then a key reset
   / `login_via_key` afterwards. The old session ends when `pastikan()` turns 2FA on; a side door does not
   make a session. Tested in Task 1 Step 1 (`akun._check_http` part 4).

---

### Task 1: Mandatory 2FA on the cloud (mode sumber)

Spec §7.2 A. One task because another check (`sumber._check`) breaks as soon as the cloud requires an OTP: its fix comes along here
so every commit stays green.

**Files:**
- Modify: `bpt/replikasi/__init__.py` (`wajib_2fa`, `_check`), `bpt/replikasi/akun.py` (2FA regime, `reset_otp`,
  test helpers, `_check`, `_check_http`, `_check_admin`), `bpt/replikasi/sumber.py` (`_check` only),
  `bpt/mesin.py` (`_check` only), `bpt/public/js/bpt_login.bundle.js` (text), `bpt/peran.py` (a comment in `saring`),
  `tools/e2e_salinan.sh` (check 6, the cloud control)

**Interfaces:**
- Produces:
  - `replikasi.wajib_2fa() -> bool`: `mode() != "tunggal"` (sumber, salinan, and an unknown mode).
  - `akun.PERLU_2FA: dict[str, tuple[str, ...]]` = `{"salinan": (*PERAN_SALINAN, SYSMAN, SEMUA), "sumber":
    (peran.PEMILIK, peran.OPERATOR, peran.MAX, SYSMAN, SEMUA)}` (formerly a tuple; its users in the checks change too).
  - `akun.PENERBIT_OTP = {"salinan": "PERTA PAS", "sumber": "PERTA PAS Cloud"}`; `otp_issuer_name` leaves
    `DUA_FAKTOR` and is filled by `pastikan()` per mode.
  - `akun.reset_otp(email: str = "Administrator") -> None`: bench only (not whitelisted), `_tertutup("reset_otp")`,
    mode exactly `sumber` or `salinan` (others `_tidak(..., "mode")`), `Administrator` accepted as it is, others
    through `_email`; Guest and a user that does not exist are refused ("Akun tidak ada.", ValidationError). Calls
    `akun.lupakan_otp(user)`; audit `reset_otp`. `reset_otp_admin()` stays, its body is `reset_otp("Administrator")`.
  - `akun.lupakan_otp(user: str) -> None`: delete `<user>_otplogin`, `<user>_otpsecret`, the QR image, the sessions
    (`_akhiri_sesi([user])`) and an OTP login in progress (`_lupa_login_otp`). Used by `reset_2fa`, `reset_otp`,
    and Task 2.
  - Helpers for checks only (not called by running code): `akun.dua_faktor_uji(mode_uji: str = "sumber")` (a contextmanager:
    writes the `pastikan()` settings for that mode, System Settings and `Role.two_factor_auth`, commit, `clear_cache`;
    in `finally` it restores the initial values, commit, `clear_cache`; it does not end anyone's session) and
    `akun.daftar_otp_uji(email: str) -> str` (set `<email>_otplogin` = 1, return `get_otpsecret_for_(email)`;
    commit).

- [ ] **Step 1: Write the failing check**
  - `replikasi._check`: `wajib_2fa()` False for `None`, `""`, `"tunggal"`; True for `"sumber"`, `"salinan"`,
    `"Salinan"`, `"sumbr"`.
  - `akun._check` part 1, replace the old assert "pastikan changed 2FA on the cloud" with a `konfig_uji(sumber)` block:
    - `pastikan()` with a recorder on `_akhiri_sesi`: called exactly once, the second call zero;
      `_pengaturan()` = `DUA_FAKTOR` + `otp_issuer_name == "PERTA PAS Cloud"`; `Role.two_factor_auth` 1 for
      `PERLU_2FA["sumber"]`; the Pertamina role flags are not changed.
    - `two_factor_is_enabled_for_` True for the test users Pemilik BPT, BPT User, System Manager, and Administrator.
    - `cek_login` of an owner: without a request, `/api/method/login` with a password only, and the key reset path are refused with
      the generic text (`_ditolak(..., login=True)`); a login request with `otp` + `tmp_id` passes. Administrator: the same cases
      as the existing salinan block (the `bpt_2fa_admin` note included).
    - `frappe.flags.bpt_sesi_bench = True`: the owner and Administrator pass without an OTP; the machine (role Mesin BPT through
      `_peran_sql`) is still refused.
    - `_qr_login`: an owner who has not registered gets `qrcode.kunci`; an expired temporary password does not.
    - `perlu_ganti` True and `tolak_sesi` refuses `frappe.client.get_list` for a marked owner; `ganti_sandi`
      is accepted by the gate.
  - `akun._check` part 1, tunggal block (Review Focus 4): `pastikan()` changes neither `_pengaturan()` nor the role
    flags; `cek_login` of an owner without a request passes; `get_verification_obj` returns Frappe's real answer (without
    `qrcode`); `perlu_ganti` False even if the marker is filled; `tolak_sesi()` a no-op.
  - `akun._check_http` part 4 (new, committing; `AKUN_UJI` extended to `"abcdefghij"`), Review Focus 5:
    owner `i` logs in with a password on tunggal (control: a session exists) → `pastikan()` in `konfig_uji(sumber)` with a recorder
    that only ends `AKUN_UJI` → the old session is gone; password-only login → 200 with `tmp_id`, without a session, and
    `qrcode.kunci` is there (not registered yet); the OTP step with `pyotp.TOTP(kunci)` → a session; key reset
    (`update_password` with a key) and `login_via_key` → no session. `finally` restores the settings and the flags of both
    sets `PERLU_2FA` and `otp_issuer_name`.
  - `akun._check_admin`: `reset_otp` and `reset_otp_admin` are not in `frappe.whitelisted`; on the copy `reset_otp(c)`
    deletes `<c>_otplogin`/`_otpsecret` and `c`'s sessions; on tunggal it is refused (`PermissionError`).
  - `sumber._check`: the whole block `konfig_uji(bpt_mode="sumber", ...)` runs inside `akun.dua_faktor_uji()`
    (a real cloud). Step 2 (`tarik` with a token 200) now proves Review Focus 3. Part 5: password login of the
    replication user → no session (`cek_login`); the OTP step (`daftar_otp_uji`) → gate 4b still refuses with a 403
    that holds "Replikasi BPT", and its cookie is 403 too. Parts 5b (`AKUN_DESK`) and 13 (`AKUN_PEMILIK`): a two-step
    login with `daftar_otp_uji` → 200.
  - `mesin._check` part 3: the `kirim` control in `konfig_uji(bpt_mode="sumber", bpt_mesin_gerbang=...)` runs inside
    `akun.dua_faktor_uji()` and is still `sampai(code)` (Review Focus 3).
- [ ] **Step 2: Run the failing checks**
  Run: `bench --site bpt.localhost execute bpt.replikasi._check` then `... bpt.replikasi.akun._check`
  Expected: FAIL (`wajib_2fa` does not exist yet; `pastikan` does not turn on 2FA on sumber yet).
- [ ] **Step 3: Implementation in `akun.py` and `replikasi/__init__.py`**
  - `wajib_2fa()` in `replikasi/__init__.py` with a docstring explaining how it differs from `salinan_atau_asing()`.
  - `akun.py`: `_2fa_admin`, `_qr_login`, `cek_login` (the Administrator branch, the OTP branch, the expired branch),
    `tolak_sesi` (the password gate), `perlu_ganti`, `ganti_sandi` use `wajib_2fa()` instead of
    `salinan_atau_asing()`. `cek_login`: `frappe.flags.bpt_sesi_bench` waives the OTP requirement for any user,
    not for forbidden roles or the machine. `pastikan()`: `if mode() not in ("salinan", "sumber"): return`, then
    `DUA_FAKTOR`, `otp_issuer_name = PENERBIT_OTP[mode()]`, the flags `PERLU_2FA[mode()]`, and `_akhiri_sesi()` if anything
    changed. `reset_2fa` uses `lupakan_otp`. Module and function docstrings that say "copy" for 2FA
    are updated ("copy and cloud").
  - `bpt_login.bundle.js`: "Pendaftaran OTP belum selesai. Hubungi admin akun Anda." (applies in both modes).
  - `peran.saring`: the `ganti_sandi` comment becomes "works wherever 2FA is required (sumber, salinan)".
- [ ] **Step 4: Update `tools/e2e_salinan.sh` check 6** (the `py "$CLOUD"` block): the control user without a role registers an OTP
  (`set_default(f"{EMAIL}_otplogin", 1)`, the secret from `get_otpsecret_for_`, cleaned in `finally` like the
  salinan block) and logs in with `login(site, EMAIL, PW, secret)`; add an assert that a password-only login on the cloud → no session.
  File header: the description of check 6 mentions the cloud OTP.
- [ ] **Step 5: Run all the checks touched**
  Run (from `$BPT_BENCH`): `bench --site bpt.localhost execute` for `bpt.replikasi._check`,
  `bpt.replikasi.akun._check`, `bpt.replikasi.akun._check_admin`, `bpt.replikasi.sumber._check`,
  `bpt.replikasi.auth._check`, `bpt.mesin._check`, `bpt.replikasi.kunci._check`, `bpt.peran._check`
  Expected: all `ok`. `auth._check` is not changed and still passes (its login is on tunggal; the System Manager token on
  sumber is still 200, as the spec says).
  Then `bench --site cloud.localhost migrate` (2FA on, all cloud sessions end) and
  `MULAI=6 tools/e2e_salinan.sh uji <folder>` → checks 6 to 8 pass.
- [ ] **Step 6: leak-hunter** over this task's diff (focus: a side door to a session without an OTP on sumber, `bpt_sesi_bench`
  cannot be set from a request, tokens keep working, tunggal does not change). Patch findings + an assert in `akun._check`.
- [ ] **Step 7: Commit**

```bash
git add bpt/replikasi/__init__.py bpt/replikasi/akun.py bpt/replikasi/sumber.py bpt/mesin.py \
  bpt/public/js/bpt_login.bundle.js bpt/peran.py tools/e2e_salinan.sh
git commit -m "feat(akun): require OTP sign-in on the cloud too; general bench OTP reset"
```

### Task 2: Owner screen methods (`akun_pemilik.py`)

Spec §7.2 B (server). A new module because `akun.py` is already 2280 lines and the owner's target rules (company, BPT) differ
from Admin Pertamina's; its machinery is reused from `akun.py`, not copied.

**Files:**
- Create: `bpt/replikasi/akun_pemilik.py`
- Modify: `bpt/replikasi/akun.py` (extract `beri_sandi_sementara`, no behavior change), `bpt/peran.py` (`atur`)

**Interfaces:**
- Consumes (from `akun.py`, as they are): `peran_user`, `audit`, `_tidak`, `_tertutup`, `_email`, `_nama`, `_aktif`,
  `_kunci_user`, `_akhiri_sesi`, `STATUS_SANDI`, `BEBAS`, `lupakan_otp` (Task 1); `peran.atur(user, company,
  plant_floor)`, `peran.bpt_dari(company)`, `peran.PEMILIK`, `peran.OPERATOR`, `peran.MAX`.
- Produces:
  - `akun.beri_sandi_sementara(email: str) -> str`: the old `_sementara` body + delete `<email>_otpsecret` if not yet
    registered (moved out of `sandi_sementara`). Used by `akun.sandi_sementara`, `akun.buat_admin`, and Tasks 2/4.
  - `peran.atur`: `u.flags.ignore_permissions = True` before `add_roles`/`remove_roles` (Paket Max), so `atur`
    runs in an owner's session. `atur` is not whitelisted; its caller checks.
  - `akun_pemilik.PERAN_OPERATOR = {peran.OPERATOR, peran.MAX}`; `HALAMAN = "pengguna-bengkel"`.
  - `akun_pemilik._jaga(aksi: str, target="") -> tuple[str, str]` → `(owner, company)`: mode exactly `sumber` (else
    `mode`), not Guest (`tamu`), `peran.PEMILIK` is in the user's own Has Role and is not Administrator
    (`bukan-pemilik`), exactly one `Company` User Permission (`tanpa-perusahaan`). All through `akun._tidak` with
    `aksi` prefixed `pemilik:`.
  - `akun_pemilik.kelola(user: str, company: str) -> bool`: not `BEBAS`; Has Role ⊆ `PERAN_OPERATOR` and holds
    `peran.OPERATOR`; `Company` User Permission exactly `[company]`; `Plant Floor` User Permission not empty and
    all in `peran.bpt_dari(company)`.
  - `@frappe.whitelist(methods=["GET"]) akun_pemilik.daftar() -> dict`: `{"bpt": [{"nama": pf, "kode": bpt_kode}]`
    (the owner company's BPTs), `"pengguna": [{"email", "nama", "bpt", "aktif", "otp": bool (<user>_otplogin),
    "login_terakhir"}]}` only for users that `kelola`, at most `akun.DAFTAR_MAKS`.
  - `@frappe.whitelist(methods=["POST"]) akun_pemilik.simpan_user(email: str, nama: str, plant_floor: str, aktif: int
    = 1) -> dict` (`{email, nama, bpt, aktif, baru}`): `plant_floor` must be in `peran.bpt_dari(company)` (else
    `_tidak(..., "bpt")`, before writing anything); an existing account must be `kelola` (else `target`); a new account:
    System User, `send_welcome_email = 0`, roles exactly `[peran.OPERATOR]`, `flags.ignore_permissions` only here;
    an old account: lock the row, `STATUS_SANDI` restored from the DB before `save()` (pattern `akun.simpan_user`), roles not
    touched; then `peran.atur(email, company, plant_floor)` (Paket Max follows the package). Inactive → `_akhiri_sesi`. Audit
    `pemilik:simpan_user` with `perusahaan`, `sebelum`, `berubah`, `baru_akun`.
  - `@frappe.whitelist(methods=["POST"]) @akun._tertutup("pemilik:sandi_sementara") akun_pemilik.sandi_sementara(email:
    str) -> str`: the target is `kelola`, then `akun.beri_sandi_sementara`; audit without the password.
  - `@frappe.whitelist(methods=["POST"]) @akun._tertutup("pemilik:reset_2fa") akun_pemilik.reset_2fa(email: str) ->
    None`: the target is `kelola`, then `akun.lupakan_otp`; audit.
  - An operator's password change uses the existing `akun.ganti_sandi` (its gate has been active on sumber since Task 1).

- [ ] **Step 1: Write the failing check** `akun_pemilik._check()` (rollback; `konfig_uji(bpt_mode="sumber")`;
  needs `seed_demo` with SMD and MBD; assert the message "run bpt.setup.seed_demo first" if they are missing; the row counts of
  `User`, `Has Role`, `User Permission`, `DefaultValue`, `Sessions`, `Email Queue` are equal before and after):
  - Whitelist: `daftar` GET, the other three POST; `akun.reset_otp` is not whitelisted.
  - Mode: on `tunggal`, `salinan`, `sumbr` all four methods `PermissionError` "Tidak diizinkan." (Review Focus 4).
  - Callers refused: an SMD operator, a test System Manager, Administrator, a test owner without a Company permission, a test owner
    with two Company permissions.
  - Create (as the SMD test owner, `frappe.set_user`): `simpan_user(new, "Operator Satu", pf_smd)` → Has Role exactly
    `{BPT User, Paket Max}` if SMD's `bpt_paket` is not Pro; User Permission Company SMD, Plant Floor `pf_smd`, root
    warehouse, SMD Workstation; no new `Email Queue`. Set SMD to Pro (`db.set_value`), `simpan_user` again →
    `Paket Max` is gone.
  - Review Focus 2: `simpan_user(new2, "X", pf_mbd)` → refused; `frappe.db.exists("User", new2)` False, no
    User Permission for `new2`.
  - Review Focus 1, all four methods refused and `daftar` does not hold them, the target's state does not change: an MBD operator;
    another SMD owner and that owner themself; Administrator; System Manager; a machine account (Mesin BPT); the replication user;
    an SMD operator + System Manager through `akun._peran_sql`; an operator with Company SMD but a Plant Floor of MBD; an operator
    with two Company permissions; a user without roles; the emails `administrator`/`guest`.
  - `daftar`: `pengguna` = exactly the SMD operators (demo + test), keys exactly as in Interfaces; `bpt` =
    `peran.bpt_dari(company SMD)`.
  - Change: name and BPT (a second test Plant Floor in company SMD with a `bpt_kode`, created in the check) → the Plant Floor User Permission
    moves; inactive → the operator's fake `Sessions` row is gone.
  - `sandi_sementara` → 16 characters, `check_password` passes, the `bpt_sandi_sementara` marker is filled; `reset_2fa` →
    `_otplogin`/`_otpsecret` gone.
  - Extra arguments through `frappe.call(simpan_user, ..., roles=[{"role": "System Manager"}], peran="System Manager")`
    do not give another role.
  - `logs/bpt.akun.log` gains a `pemilik:simpan_user` line holding `perusahaan`; no password that was returned
    appears anywhere in the log text.
- [ ] **Step 2: Run** `bench --site bpt.localhost execute bpt.replikasi.akun_pemilik._check` → FAIL (the module does not
  exist yet).
- [ ] **Step 3: Implementation** of `akun.beri_sandi_sementara`, `peran.atur` (the flag), and `akun_pemilik.py` per
  Interfaces. Module docstring: what it is for and why (the target rules, why a separate module, what is reused).
- [ ] **Step 4: Run** `akun_pemilik._check`, `akun._check_admin`, `akun._check`, `peran._check`,
  `bpt.replikasi.sumber._check` → all `ok`.
- [ ] **Step 5: leak-hunter** over the diff (focus: an owner touching accounts outside its company's operators, `atur` with
  `ignore_permissions`, an oracle for whether an account exists, extra roles). Patch + an assert in `akun_pemilik._check`.
- [ ] **Step 6: Commit**

```bash
git add bpt/replikasi/akun_pemilik.py bpt/replikasi/akun.py bpt/peran.py
git commit -m "feat(akun): owners manage their company's operators on the cloud"
```

### Task 3: The owner's Pengguna screen (Page, icon, sidebar, blokir)

Spec §7.2 B (screen). The icon pattern and the mode gate are the same as `pengguna-pertamina`.

**Files:**
- Create: `bpt/bpt/page/pengguna_bengkel/{__init__.py,pengguna_bengkel.json,pengguna_bengkel.js}`
- Modify: `bpt/desktop_icon/pengguna.json` (role `Pemilik BPT`, `modified`), `bpt/workspace_sidebar/pengguna.json`
  (a second item, `modified`), `bpt/blokir.py` (the per-mode gate, `_pangkas`, `_check`),
  `bpt/public/js/pengguna.bundle.js` (two kinds of screen), `bpt/bpt/page/pengguna_pertamina/pengguna_pertamina.js`

**Interfaces:**
- Consumes: Task 2 (`akun_pemilik.daftar/simpan_user/sandi_sementara/reset_2fa`, the shape of `daftar`).
- Produces:
  - Page `pengguna-bengkel`, title "Pengguna Bengkel", role `Pemilik BPT`; its JS calls
    `bpt.pengguna.pasang(page, "bengkel")`.
  - Sidebar "Pengguna": item 1 "Pengguna Pertamina" → `pengguna-pertamina` (stays), item 2 "Pengguna Bengkel" →
    `pengguna-bengkel`. Icon "Pengguna": roles `Admin Pertamina`, `Pemilik BPT`.
  - `blokir.HALAMAN_MODE = {"pengguna-pertamina": "salinan", "pengguna-bengkel": "sumber"}` (a Page is blocked if
    `mode()` is not its mode), `blokir.MODE_PENGGUNA = ("salinan", "sumber")` (the "Pengguna" sidebar and icon only in
    those modes), replacing `HALAMAN_SALINAN`/`SIDEBAR_SALINAN`/`IKON_SALINAN`. `_pangkas` in mode sumber also
    removes the "Pengguna" icon and sidebar if the user is not Administrator and their Has Role does not hold
    `Pemilik BPT` (a System Manager uses Frappe's built-in Users; no screen refuses in front of their eyes).
  - `bpt.pengguna.pasang(page, jenis = "pertamina")`, with a table `JENIS` in the bundle: `pertamina` (the current behavior,
    `bpt.replikasi.akun.`) and `bengkel` (`bpt.replikasi.akun_pemilik.`; columns Nama+email, BPT (code), Status, OTP
    "Terdaftar"/"Belum", Login terakhir; form Surel / Email, Nama, BPT (a Select from `daftar.bpt`, filled automatically if
    there is only one), Aktif; button "Tambah Operator"; empty: "Belum ada operator."; the temporary password shows right away
    after an active account is created, the same as now).

- [ ] **Step 1: Write the failing check** in `blokir._check`:
  - `getpage` `pengguna-bengkel` is refused on `tunggal`, `salinan`, `sumbr`; open on `sumber`.
    `pengguna-pertamina` stays open only on `salinan`.
  - `_pangkas` of icons (labels `Pengguna`, `BPT`, `Stock`, `Users`): tunggal → without Pengguna (Review Focus 4); sumber
    as `pemilik@sumedang.test` → Pengguna is there; sumber as Administrator → Pengguna is not there; salinan
    as Administrator → as now; `Salinan` → without Pengguna.
  - The "Pengguna" sidebar on sumber as an owner: the item `pengguna-pertamina` is removed (`_tanpa_tertutup`), only
    `pengguna-bengkel` is left; on salinan the reverse.
- [ ] **Step 2: Run** `bench --site bpt.localhost execute bpt.blokir._check` → FAIL.
- [ ] **Step 3: Implementation** of the Page, the icon/sidebar JSON (bump `modified`), `blokir.py`, the bundle. Follow the skill
  `/blokir-access` to open the Page and methods.
- [ ] **Step 4: Run** `bench --site bpt.localhost migrate`, `bench build --app bpt`, then `blokir._check`,
  `peran._check`, `akun._check_admin`, `akun_pemilik._check`, `bpt.replikasi.kunci._check` → `ok`. Migrate and
  build on `cloud.localhost`/`onprem.localhost` too (one bench, build once).
- [ ] **Step 5: See it yourself on the cloud** (bench session: `frappe.flags.bpt_sesi_bench`, Task 1): `CRAWL_SITE=cloud.localhost
  node tools/desk_crawl.mjs pemilik@sumedang.test operator@sumedang.test` → no error dialog, "not found", or 403
  on a screen in use; the owner sees the Pengguna icon and its table of operators; the operator does not see the icon. On
  `onprem.localhost`, the Admin Pertamina screen does not change (`tools/e2e_salinan.sh crawl <folder>`).
- [ ] **Step 6: leak-hunter** over the diff (boot, blokir, Page roles). Patch + an assert in `blokir._check`.
- [ ] **Step 7: Commit**

```bash
git add bpt/bpt/page/pengguna_bengkel bpt/bpt/page/pengguna_pertamina/pengguna_pertamina.js \
  bpt/desktop_icon/pengguna.json bpt/workspace_sidebar/pengguna.json bpt/blokir.py bpt/public/js/pengguna.bundle.js
git commit -m "feat(pengguna): owner's Pengguna screen on the cloud"
```

### Task 4: End-to-end test on a real cloud

Spec §7.2 (Goal: "every account that signs in to Desk on the cloud must use an OTP"; the owner manages operators). Proof on a
source site that was really migrated, not `konfig_uji`.

**Files:**
- Modify: `tools/e2e_salinan.sh` (new check 9, header, final summary "checks %s-9"; `crawl` also explores the cloud
  as an owner and an operator)

**Interfaces:**
- Consumes: Task 1 (the QR at step 1 of a login on sumber, the password gate on sumber, `akun.ganti_sandi`), Task 2
  (`akun.beri_sandi_sementara`, the owner methods), Task 3 (the owner Page).

- [ ] **Step 1: Write check 9** (the pattern of check 7: Playwright, secrets in a 0600 file in `<folder>`, accounts deleted in
  `finally` even on failure). On `cloud.localhost`:
  1. A test owner `pemilik.e2e@contoh.invalid` (Pemilik BPT, `peran.atur` to company SMD), a temporary password through
     `akun.beri_sandi_sementara`.
  2. Browser: password login → the step 1 response holds `qrcode.kunci` → an OTP from that key → Desk; the change-password dialog
     → `ganti_sandi` 200.
  3. `/desk/pengguna-bengkel` opens without a dialog; the table shows.
  4. POST `akun_pemilik.simpan_user` of a new operator at BPT SMD → `sandi_sementara` → the operator logs in in a new context
     (QR, OTP, `ganti_sandi`), then `frappe.client.get_list` Retest Tabung only holds the SMD `plant_floor`.
  5. The owner POSTs `simpan_user` with an MBD Plant Floor → 403, the user does not exist.
  6. The owner's password-only login (a new session) → no session.
- [ ] **Step 2: Run** `MULAI=9 tools/e2e_salinan.sh uji <folder>` → check 9 passes; then without `MULAI` → all
  checks 1-9 pass, and `tools/e2e_salinan.sh crawl <folder>` is clean on both sites.
- [ ] **Step 3: Commit**

```bash
git add tools/e2e_salinan.sh
git commit -m "test(e2e): cloud OTP sign-in and the owner's Pengguna screen on a real source site"
```

### Task 5: Docs, a thorough security review, the full check

**Files:**
- Modify: `CLAUDE.md` (App map: `before_login`/`cek_login` apply on sumber; Page `pengguna-bengkel`; the role
  Pemilik BPT; Commands: `bpt.replikasi.akun_pemilik._check`; `akun.reset_otp`), `.claude/rules/replikasi.md`
  (Accounts per mode and 2FA: sumber, `wajib_2fa`, issuer per mode, `bpt_sesi_bench` for all users, `reset_otp`;
  a new section "Owner screen"), `.claude/rules/peran.md` (Roles per mode, the owner manages operators), `.claude/rules/
  blokir.md` (Pengguna per mode), `.claude/rules/tools.md` (`bpt_sesi_bench`, check 9, crawl of the cloud),
  `docs/panduan-tes-hybrid.md` (a new section "Accounts on the cloud": an owner's first login with a QR, password only
  refused, the owner creates an operator + temporary password + reset 2FA, the operator changes the password, the owner tries another BPT through the
  browser console → refused, the tunggal demo stays without an OTP, `reset_otp` from bench; plus a row in the results table),
  `docs/deploy-prep.md` (`reset_otp` replaces `reset_otp_admin`, the cloud requires an OTP and all sessions end at the first
  migrate, issuer "PERTA PAS Cloud"), spec §7.2 ("built" note, the names chosen).

- [ ] **Step 1: Write the docs** above.
- [ ] **Step 2: Run the `docs-sync` agent** with the list of files changed on this branch; fix its findings.
- [ ] **Step 3: Run the `leak-hunter` agent** over this plan's whole diff (`git diff da9da19..HEAD`); patch the findings
  with an assert in the owning check.
- [ ] **Step 4: Run `/run-checks`** (every `_check` in CLAUDE.md Commands on `bpt.localhost`, plus
  `tools/e2e_salinan.sh uji <folder>` and `crawl`). Expected: all pass.
- [ ] **Step 5: Commit**

```bash
git add CLAUDE.md .claude/rules docs
git commit -m "docs: cloud OTP and the owner's Pengguna screen"
```

Before pushing (later, if asked): `git log --format=%B main..HEAD | grep -i co-authored` must be empty.
