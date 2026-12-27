# Manual test guide: hybrid cloud + on-prem (branch `feat/bpt-onprem-cloud`)

For Abel. Tomorrow we test together with Claude. This guide is used as a checklist.
Time: about 60 to 100 minutes (part 1 is automatic and takes ±10 minutes, the rest is manual).

Two notes before starting:

- **Restart `bench start` first.** `hooks.py` changed this morning, and the old workers still hold the old hooks in memory.
  Ctrl-C in the `bench start` tab, run it again, then `cd $BENCH && bench --site cloud.localhost clear-cache`
  (repeat for `onprem.localhost` and `bpt.localhost`). If you forget, test results can look strange (the new hooks do not run).
- **The machine path was removed (2026-11-17).** BPT no longer accepts retest data from workshop machines: `mesin.kirim`,
  `tools/mesin_tiruan.py`, check 8 in the automatic test and part 9 of this guide are gone. The on-site PCs (PC BPT,
  PC SPBE) only report and renew certificates; their tests are in `docs/uji-manual-integrasi-lokasi.md`.

## Continuation (next session)

Status 2026-10-28 afternoon: parts 1-10 **passed** (table in part 12). Part 11 (accounts on the cloud, 2026-10-29) is newly written and not yet tested manually. What is left is deciding on the push and the PR.

Before starting:
- [ ] `make dev` from the repo (the old bench Makefile was removed 2026-11-04), then `clear-cache` on the 3 sites (Preparation).
- [ ] Start the dev gateway (0.1). Stop it again before `e2e_salinan.sh uji`: that script uses its own port 8443.
- [ ] On the cloud: set the Status of `SMD-04 Leakage Test` back to **Produksi** (it is still Pemeliharaan from B2).
- [ ] Set up the OTP app on your phone (part 5).

Still open:
- The status on the station card (BPT form) goes back to English after a realtime update, until the page is reloaded (cosmetic).
- Administrator on the copy now also requires OTP (Abel 2026-10-29), and every account registers its OTP through the QR on the login screen the first time (part 0.2).
- After part 10: decide on the push and the PR.

## What is being tested, short version

One BPT can run in two places:

- **Cloud** (`cloud.localhost`, mode `sumber`): the data source. Data is created and changed here.
- **On-prem copy** (`onprem.localhost`, mode `salinan`): a read-only copy owned by Pertamina. Every minute it
  "pulls" changes from the cloud. The only thing that may be written on the copy: the Alokasi figures, and those are sent back to the cloud.
- **Single** (`bpt.localhost`, mode `tunggal`): the normal demo, without replication. It must keep working as before.

Plus: the Admin Pertamina account on the copy (with 2FA).

## Preparation (do this before starting)

1. **Hosts file.** The browser needs to know `cloud.localhost` and `onprem.localhost`. Run once:
   ```bash
   echo "127.0.0.1 cloud.localhost onprem.localhost" | sudo tee -a /etc/hosts
   ```
   (If `bpt.localhost` is also missing from hosts, add it: `127.0.0.1 bpt.localhost`.)
   The addresses used: `http://cloud.localhost:8001`, `http://onprem.localhost:8001`, `http://bpt.localhost:8001`.
2. **OTP app on your phone** (Google Authenticator or similar). The copy requires 2FA through this app.
3. **`bench start`** running in its own terminal tab (port 8001): `make dev` from the repo. Do not close it.
4. **Python 3.14** (`python3.14 --version`). The macOS built-in `python3` is 3.9, do not use it.
5. **Administrator password** of cloud and onprem: the one Abel set at `new-site`. Do not write it in this file.
   On onprem, Administrator also requires OTP: the first login shows a QR code to scan right away (part 0.2).
6. To keep it short, in the same terminal every time:
   ```bash
   export BENCH=~/Desktop/Projects/pertamina/bpt-bench
   export REPO=~/Desktop/Projects/pertamina/bpt
   export E=~/bpt-e2e        # test certificate folder, MUST be outside the git repo
   export BPT_BENCH=$BENCH   # REQUIRED: tools/e2e_salinan.sh otherwise uses ~/Desktop/bpt-bench
   ```
   Every `bench ...` command is run from `$BENCH` (`cd $BENCH`).

Every command and text here has been matched against the code or tried (the ones that only read). A mark **(check first)** would mean it could not be confirmed yet; right now none remain.

Important note: `tools/e2e_salinan.sh siapkan` turns off the scheduler on the cloud and onprem. So the copy does **not**
pull data by itself. In the manual tests, we pull ourselves with the "round" command (see 0.1).

---

## 0. Helpers for the manual tests

### 0.1 Test gateway + pulling data (used in parts 2, 5, 6, 7, 8)

The copy pulls data through a "gateway" (a stand-in for nginx, `tools/gerbang_dev.py`). `e2e_salinan.sh uji` starts it
itself and stops it again. For manual tests, start it yourself in a new terminal tab:

```bash
python3.14 $REPO/tools/gerbang_dev.py --dengar 127.0.0.1:8443 --ke http://127.0.0.1:8001 --host cloud.localhost \
  --ca $E/ca.crt --cert $E/server.crt --key $E/server.key --gerbang-file $E/gerbang
```

Leave it running. Then **pull data** (called a "round", `putaran`) whenever needed:

```bash
cd $BENCH && bench --site onprem.localhost execute bpt.replikasi.salinan.putaran
```

The correct result: a single code word is printed, `ok` (also when nothing is new). Other codes: `sibuk` (another round
is running), `berhenti` (held by the brake, see part 8), `jeda` (waiting after a failure), `ditolak` (just
held by the brake), `gagal`.
The latest status can be seen in the onprem Desk as Administrator: `/desk/status-replikasi` (the Tahap column must be **Normal**).

### 0.2 Register OTP for one account on the copy (used in part 4)

Every account on the copy, `Administrator` too (Abel 2026-10-29), registers its own OTP at the first login.
Not by email (the copy has no outgoing email):

1. Open `http://onprem.localhost:8001/login`, enter the email (or `Administrator`) and password.
2. An account that has not registered yet: the **Verification** screen shows a QR code and the manual key below it.
3. Scan the QR with an OTP app (Google Authenticator or similar). If scanning fails: add an account, choose
   **enter a setup key**, type the key, type **time-based**.
4. Type the 6 digits from the app. Do this within 3 minutes after the password is accepted; after that Frappe says
   "Invalid Login", repeat from step 1 (the QR is the same).
5. A correct code = registered. The next logins only ask for the code, the QR does not appear again.

Who must not get a QR (the screen says "Pendaftaran OTP belum selesai. Hubungi Admin Pertamina."): a temporary password
older than 24 hours, an account with a role that is forbidden on the copy. A password alone (without a code) must be rejected. The code
changes every 30 seconds: if it keeps being rejected, make sure the clock on the phone and the Mac are automatic. Do not paste the key into a file in the repo.

Administrator's phone lost: `bench --site onprem.localhost execute bpt.replikasi.akun.reset_otp`, then log in
again and scan the new QR. Other accounts: Admin Pertamina clicks **Reset OTP** on the Pengguna screen (D10).

---

## 1. Quick path: automatic tests (run first)

If this part is red, stop and tell Claude. Do not continue the manual tests on a broken foundation.

### 1.1 Two-site test: `tools/e2e_salinan.sh`

This script runs 12 automatic checks (checks 1-7 and 9-13; check 8, the machine path, was removed 2026-11-17) between `cloud.localhost` and `onprem.localhost`. Only for `*.localhost` sites,
it refuses `bpt.localhost`. It needs `bench start`, `python3.14`, and `BPT_BENCH` already exported (Preparation number 6). Check 7 uses Playwright, so:

```bash
cd $REPO/tools && npm ci     # once only
npx playwright-core install chromium   # once only: the browser (chromium-1208)
```

Want to use another Chrome or Chromium? Set `BPT_CHROME` to the browser's executable file.

The order (once at the start; if the `$E` folder was already created and `siapkan`-ed, skip to `uji`):

```bash
$REPO/tools/ca_dev.sh $E                 # create the test CA and certificates (refuses if $E already has a CA)
$REPO/tools/e2e_salinan.sh siapkan $E    # fill data, change log, client, config, scheduler turned off
$REPO/tools/e2e_salinan.sh uji $E        # checks 1-7 and 9-13, stops at the first check that fails.
```

Want to go through the real nginx gateway (Docker, not `gerbang_dev.py`)? Use the folder from `tools/ca_replikasi.sh` (not
`ca_dev.sh`), then run `siapkan` and `uji` with `GERBANG=nginx` in front; the full steps are in
`.claude/rules/tools.md` (the `e2e_salinan.sh` part).

The checks that run:

1. Initial load: the number of Workstation Type, Plant Floor, Workstation, Tabung LPG, Retest Tabung and Jejak is the same on both sites; `cocokkan` over 35 days repairs 0.
2. Workstation status, Workstation Type rename (and back), DO submit then cancel: the copy follows.
3. Retest deleted on the cloud: gone from the copy's table, enters Arsip Replikasi.
4. Alokasi changed on the copy: arrives on the cloud, the cloud's `modified` does not change.
5. Gateway turned off: stage Gagal, pause ±60 seconds; gateway on again: back to Normal.
6. BPT owner account on the copy and Pertamina account on the cloud: login refused.
7. BPT Live on the copy as Admin Pertamina: the "Data per" badge appears, the Asisten button is absent.
9. Accounts on the cloud: SMD owner first login (temporary password, QR key, OTP), change password, open `/desk/pengguna-bengkel`; the owner creates an operator, the operator logs in the same way and sees only SMD; `simpan_user` to the MBD BPT is refused (403); a password alone without OTP creates no session.
10. New Bengkel: the cloud developer registers a bengkel at `/desk/bengkel` (owner, PC BPT), the fake PC activates and reports, "Cabut" makes the next `lapor` refused, the copy follows; Nonaktifkan turns off the accounts and the PC, BPT Live on the copy shows the "Nonaktif" badge.
11. SPBE data: the fake PC SPBE (`spbe_tiruan.py`) sends 3 visits with their crews (`baru 18, sudah 3`), resends (`sudah 21`), an old state with a higher seq (`sudah 1`); after `putaran` the copy holds 3 COMPLETED visits and `cocokkan` repairs 0.
12. SPK: Administrator on the copy saves the SMD Surat Perintah Kerja with a private PDF; after `putaran` the cloud has the same SPK (name and `sidik`) with one private File; a fake SMD owner logs in (password + OTP) and downloads its PDF (200, same content), Guest is refused (403/404).

**The correct result:** the last line is `E2E LULUS: checks 1-13 passed`, exit code 0.
If it fails at check N, there is a `GAGAL: ...` line. Repeat from that check: `MULAI=N $REPO/tools/e2e_salinan.sh uji $E` (`MULAI=8` starts at check 9).

Optional, about 5 minutes, to crawl the whole Desk on the copy as Pertamina, Pertamina MOR, Administrator, then on the cloud as the SMD owner and the operator it created:

```bash
$REPO/tools/e2e_salinan.sh crawl $E
```
**The correct result:** a `CRAWL LULUS` line.

### 1.2 `_check` tests on `bpt.localhost`

All from `$BENCH`. One command per test: `bench --site bpt.localhost execute bpt.<module>._check`.
**The correct result** for all of them: finishes without `Traceback` and without `AssertionError`. Many tests print `ok`
at the end (tried for `bpt.replikasi._check` and `skema._check`, and `python3.14 -m bpt.rbs` prints
`RBS rules ok`), but what decides is that there is no error. A failing one usually states how to fix it
(for example "run bpt.setup.seed_demo first").

The ones that commit temporary data (create fake users then delete them themselves) need `bpt.localhost` in mode tunggal and
an empty Log Replikasi: `log`, `sumber`, `auth`, `akun`, `akun_pemilik`. Do not run them on the cloud or onprem.

```bash
cd $BENCH
for m in peran asisten pengiriman blokir cetak utils; do bench --site bpt.localhost execute bpt.$m._check; done
bench --site bpt.localhost execute bpt.setup._check_seed
bench --site bpt.localhost execute bpt.replikasi._check
bench --site bpt.localhost execute bpt.replikasi.skema._check
bench --site bpt.localhost execute bpt.replikasi.simpan._check
bench --site bpt.localhost execute bpt.replikasi.periksa._check
bench --site bpt.localhost execute bpt.replikasi.arsip._check
bench --site bpt.localhost execute bpt.replikasi.cocok._check
bench --site bpt.localhost execute bpt.replikasi.cocok._check_salinan
bench --site bpt.localhost execute bpt.replikasi.salinan._check_terapkan
bench --site bpt.localhost execute bpt.replikasi.salinan._check_putaran
bench --site bpt.localhost execute bpt.replikasi.salinan._check_alokasi
bench --site bpt.localhost execute bpt.replikasi.salinan._check_spk
bench --site bpt.localhost execute bpt.spk._check
bench --site bpt.localhost execute bpt.alokasi._check_mode
bench --site bpt.localhost execute bpt.replikasi.kunci._check
bench --site bpt.localhost execute bpt.replikasi.log._check
bench --site bpt.localhost execute bpt.replikasi.auth._check
bench --site bpt.localhost execute bpt.replikasi.sumber._check
bench --site cloud.localhost execute bpt.replikasi.sumber._check_gerbang
bench --site bpt.localhost execute bpt.replikasi.akun._check
bench --site bpt.localhost execute bpt.replikasi.akun._check_admin
bench --site bpt.localhost execute bpt.replikasi.akun_pemilik._check
bench --site bpt.localhost execute bpt.retest._check
bench --site bpt.localhost execute bpt.akun_pc._check
bench --site bpt.localhost execute bpt.retest_demo._check
cd $REPO && python3.14 -m bpt.rbs
```

Note: `asisten._check` and `cetak._check` fail if Pango is not installed (`brew install pango`); that is not a bug in our code.
The ones that need sample data: first run `bench --site bpt.localhost execute bpt.setup.seed_demo` if a message asks for it.

---

## 2. Modes and fences (cloud vs copy vs single)

**A1. Each site's mode is correct**
- Steps: `cd $BENCH`, then for each site `bench --site <site> execute frappe.conf.get --args "['bpt_mode', 'UNSET']"` (sites: `cloud.localhost`, `onprem.localhost`, `bpt.localhost`).
- Correct result: cloud `sumber`, onprem `salinan`, bpt `UNSET` or `tunggal`.
- If wrong: note the site and the value. Do not continue.

**A2. The copy has no Asisten and no stock/DO screens**
- Steps: open `http://onprem.localhost:8001`, log in as Administrator. Look at the floating Asisten button in the corner and the icons on the Desktop. Open the BPT sidebar. Then open `/desk/delivery-note`, `/desk/stock-entry` and `/desk/query-report/Stock Ledger`.
- Correct result: no Asisten button. Desktop without the Persediaan icon, and only one Pengguna icon. The BPT sidebar without the Persediaan and Pengiriman sections. Those three URLs send you back to the Desk home (no "Mohon Maaf" page, no red error dialog).
- If wrong: take a screenshot, note the URL.

**A3. The Pengguna screen exists only on the copy**
- Steps: open `/desk/pengguna-pertamina` on onprem (Administrator), then on the cloud, then on bpt.localhost.
- Correct result: on the cloud and bpt.localhost the page is refused / there is no "Pengguna" icon. On onprem, the Pengguna icon is decided by the role **Admin Pertamina**. Administrator holds all roles in Frappe, so the icon is also visible and the page opens (the code deliberately allows Administrator, "owned by the bench"); do not use it daily. The actual use is in part 5.
- If wrong: note the site and what appears.

**A4. The cloud has no "read-only" screens and can still be edited**
- Steps: on the cloud as Administrator, open one Workstation (`/desk/workstation`), change the Description, Save. Then put it back. (The Workstation Description is deliberately not replicated, so this does not go to the copy; that is not a problem.)
- Correct result: saved normally without error.
- If wrong: note the error message.

**A5. Single is unchanged**
- Steps: open `http://bpt.localhost:8001`, log in as Administrator (or a demo user, see part 9). Open BPT Live, change one Workstation.
- Correct result: no "Data per" badge, the Asisten is there (for the Max role), the edit is saved.
- If wrong: note what differs from before.

---

## 3. Pulling cloud data to the copy

Requirement: the gateway is running (0.1). Before starting, run one `putaran` so the copy is already in sync.

**B1. Initial load is the same**
- Steps: count on both sites: `bench --site <site> execute frappe.db.count --args "['Retest Tabung']"` (also replace with `'Tabung LPG'`, `'Workstation'`, `'Plant Floor'`).
- Correct result: the numbers on the cloud and onprem are the same for each DocType.
- If wrong: note both numbers. (If the difference is small, check B2 first: it may simply not have been pulled yet.)

**B2. Change a Workstation's status on the cloud**
- Steps: at `http://cloud.localhost:8001/desk/workstation`, open a Workstation that has a Plant Floor (note its name), change Status to **Pemeliharaan** (or **Produksi** if it is already Pemeliharaan), Save. Run `putaran`. Open the same Workstation on onprem.
- Correct result: the status on onprem is the same as on the cloud. `putaran` does not error.
- If wrong: note the Workstation name, the status on both sides, and the contents of onprem's `/desk/status-replikasi` (Tahap, Alasan).

**B3. The status change is visible in the copy's BPT Live**
- Steps: on onprem open `/desk/bpt-live` (as Administrator), open the BPT, find the station from before. Change the status on the cloud again, `putaran`, reload the page.
- Correct result: the same station changes (down/running) in the onprem twin.
- If wrong: note what appears.

**B4. Delivery (DO) follows** (optional, covered by automatic check 2; skip if time is short)
- Steps: on the cloud create a Delivery Note for SMD (item `TBG-3KG`, choose a Siap Kirim cylinder in the Tabung Dikirim table), Submit. `putaran`. Check that cylinder on onprem (`/desk/tabung-lpg`). Then Cancel the DO on the cloud, `putaran`.
- Correct result: after submit, the cylinder's status on onprem is **Beredar**. After cancel, **Siap Kirim** again.
- If wrong: note the DO and the cylinder. (Needs that day's stock to be closed for SMD; `siapkan` does this.)

**B5. A retest deleted on the cloud goes into the archive on the copy**
- Steps: take one retest name: `bench --site cloud.localhost execute frappe.get_all --kwargs "{'doctype': 'Retest Tabung', 'limit': 1, 'order_by': 'creation desc', 'pluck': 'name'}"`. Delete it in the cloud UI (`/desk/retest-tabung/<name>`, the Hapus menu). `putaran`. Check on onprem: `/desk/retest-tabung/<name>` and `/desk/arsip-replikasi`.
- Correct result: the retest is gone from onprem, there is a row in Arsip Replikasi (DocType column = Retest Tabung, Status = **Diarsip**). The onprem Retest Tabung count drops by 1.
- If wrong: note the retest name, whether it is still on onprem, the contents of `/desk/status-replikasi`.

**B6. Workstation Type rename follows**
- Steps: on the cloud rename one Workstation Type (e.g. `Manual` to `Manual TES`) through the title menu > Rename. `putaran`. Check onprem's `/desk/workstation-type`. Then rename it back on the cloud and `putaran` again.
- Correct result: the new name appears on onprem, the Workstations that use it follow. After renaming back, it returns to the original name.
- If wrong: note the name before/after.

**B7. Merging Workstations on the cloud is refused**
- Why: the copy cannot follow a "merge", so the cloud refuses it (`log.tolak_gabung`). If it got through, the copy would be stuck forever.
- Steps: `cd $BENCH && bench --site cloud.localhost console`, then:
  ```python
  a, b = frappe.get_all("Workstation", pluck="name", limit=2)
  print(a, b)
  frappe.rename_doc("Workstation", a, b, merge=True)
  ```
  Then also check through Desk: on the cloud open one Workstation, title menu > Rename, enter the name of another existing Workstation,
  tick the merge box ("Merge with existing"), submit.
- Correct result: both give the error **"Menggabungkan data tidak diizinkan: salinan on-prem tidak bisa mengikutinya. Ganti nama saja."**
  Both Workstations still exist (`frappe.db.exists("Workstation", a)` and `b` are both true). Then `putaran`: still `ok`, stage Normal.
  A plain rename without the tick (B6) still works.
- If wrong (they got merged): a serious bug, note the names of those two Workstations. Do not run `putaran`.

---

## 4. Read-only copy

Log in to `http://onprem.localhost:8001` as Administrator.

**C1. Locked forms**
- Steps: open one Workstation, one Retest Tabung, one Plant Floor.
- Correct result: the forms cannot be edited (no Save button / locked fields). No error dialog.
- If wrong: screenshot, note the doctype.

**C2. Lists cannot create/delete**
- Steps: open `/desk/workstation`, try "Tambah Stasiun" or select a row then Hapus.
- Correct result: the button is absent, or it is refused with a normal message. No error dialog / traceback.
- If wrong: note what appears.

**C3. Writing through bench is refused**
- Steps: `bench --site onprem.localhost execute frappe.client.set_value --kwargs "{'doctype': 'Workstation', 'name': '<Workstation name>', 'fieldname': 'description', 'value': 'tes'}"`
- Correct result: fails with a `PermissionError` that reads **"Data ini salinan dari BPT Auto dan tidak bisa diubah di sini."** (text from `kunci.TOLAK`). The value does not change.
  (The Workstation Description is deliberately not replicated, but the fence refuses all writes to Workstation on the copy, whatever the column.)
- If wrong (it saved): this is a serious bug, note the exact command.

**C4. File attachments on replicated rows are refused**
- Steps: on onprem open one Retest Tabung, try to Attach a file through the sidebar (paperclip icon).
- Correct result: not possible (the button is absent, or it is refused politely).
- If wrong: note it.

**C5. Self sign-up is off**
- Steps: open `http://onprem.localhost:8001/login`, look for the "Sign Up" / "Daftar" link.
- Correct result: there is no sign-up form.
- If wrong: screenshot.

---

## 5. Accounts on the copy: Admin Pertamina and 2FA

Replace `ABEL_ADMIN` below with a test email, e.g. `abel.admin@contoh.test`.

**D1. Create an Admin Pertamina account through bench**
- Steps: `cd $BENCH && bench --site onprem.localhost execute bpt.replikasi.akun.buat_admin --args '["abel.admin@contoh.test"]'`
- Correct result: a temporary password (16 characters) is printed. Note it somewhere safe, do not paste it into the repo. If the account already exists: "Akun sudah ada." (use another email).
- If wrong: note the error message.

**D2. Register OTP**
- Steps: private window, log in with that email + the temporary password (0.2).
- Correct result: the Verification screen shows a QR and a key; after scanning, the OTP app shows a 6-digit code that changes every 30 seconds.
- If wrong: note the step that got stuck.

**D3. First login: temporary password + OTP + forced change**
- Steps: continuing D2: type the OTP code from the app.
- Correct result: you get in, then the **Ganti Sandi** dialog appears (cannot be closed), fields: temporary password, new password, repeat. There is a **Keluar** button.
- If wrong: screenshot. If OTP is not asked at all: note it, that is a hole.

**D4. A wrong old password does not end the session**
- Steps: in that dialog enter the WRONG temporary password, a strong new password, submit.
- Correct result: the message **"Sandi sementara salah."**, the dialog stays, you are not logged out.
- If wrong: note the message shown.

**D5. Password change succeeds**
- Steps: fill in correctly. The new password must be at least 10 characters, different from the old one, strong enough (score 2 or higher).
- Correct result: the page reloads, you enter Desk. The dialog does not appear again.
- If wrong: note the message (too weak / etc.).

**D6. The Pengguna screen opens**
- Steps: as the admin above, open the **Pengguna** icon (or `/desk/pengguna-pertamina`).
- Correct result: there is a table of accounts (role, MOR, Aktif/Nonaktif, last login) and a **Tambah Pengguna** button. The admin account from before is in the list.
- If wrong: screenshot.

**D7. Add Pertamina and Pertamina MOR accounts**
- Steps: **Tambah Pengguna**. First: email `tes.pertamina@contoh.test`, any name, Role **Pertamina Pusat**, Save. Second: `tes.mor3@contoh.test`, Role **Pertamina MOR**, MOR **MOR 3**, Save.
- Correct result: the account enters the list and the **Sandi Sementara** dialog appears right away (active account), so there is no need to click Sandi sementara again. An inactive account: only the alert "Akun dibuat (nonaktif)". For Pertamina MOR, MOR is required (empty is refused).
- If wrong: note the message.

**D8. Temporary password for a new account**
- Steps: create a new password for an existing account: on the test account's row, click **Sandi sementara**, confirm.
- Correct result: the **Sandi Sementara** dialog shows the password once ("hanya tampil sekali, berlaku 24 jam, wajib diganti"). The "Salin dan tutup" button. Click it again: a DIFFERENT password (the old one dies).
- If wrong: note it.

**D9. Pertamina MOR account login + view limits**
- Steps: log in as `tes.mor3@contoh.test` in another private window, scan its QR (0.2), change the password, open BPT Live / Laporan / Alokasi.
- Correct result: sees only the BPT in MOR 3 (SMD). No Pengguna icon. No stock/DO screens.
- If wrong: note the other BPTs that are visible.

**D10. Reset OTP**
- Steps: as the admin, on the row of `tes.mor3@contoh.test` click **Reset OTP**, confirm.
- Correct result: the alert "OTP direset." That account's session ends. Reset OTP sends no email at all (in the code: remove the OTP registration mark, remove the OTP key, close all sessions, forget a half-finished OTP login). That account becomes "not registered for OTP".
- Follow-up: log in again as that account. The Verification screen shows a **new** QR (a different key from the old one). The code from the old entry in the app must be rejected, the code from the new QR must be accepted.
- If wrong: note the behavior.

**D11. The admin cannot manage what is not theirs**
- Steps: on the Pengguna screen, check whether `Administrator` or a System Manager account appears. Try to deactivate the admin's own account.
- Correct result: Administrator and System Manager are not in the list. Deactivating yourself is refused.
- If wrong: note it.

**D12. BPT owner/operator accounts are refused on the copy**
- Steps: `cd $BENCH && bench --site onprem.localhost console`, then:
  ```python
  u = frappe.get_doc({"doctype": "User", "email": "tes.owner@sumedang.test", "first_name": "Tes",
                      "send_welcome_email": 0, "roles": [{"role": "Pemilik BPT"}]})
  u.insert()
  ```
- Correct result: `u.insert()` errors (the role is not allowed in this mode). No user is created: `frappe.db.exists("User", "tes.owner@sumedang.test")` gives `None`.
- If wrong (a user was created): delete it (`frappe.delete_doc("User", "tes.owner@sumedang.test", force=1)`; `frappe.db.commit()`), then note it.

**D13. Pertamina accounts are refused on the cloud**
- Steps: same as D12 but on `cloud.localhost`, role `Pertamina`, email `tes.pertamina@contoh.test`.
- Correct result: an error on insert; no user.
- If wrong: clean up like D12 and note it.

---

## 6. Alokasi

Alokasi = the cylinder quota per day per BPT. The copy holds the figures; the cloud only reads them.

**E1. Edit on the copy**
- Steps: onprem, Administrator, open `/desk/alokasi-tabung` (Report view). Find the **SMD** BPT row. Change **Alokasi (tabung/hari)** in place (e.g. add 7), note the old and new numbers.
- Correct result: saved without error. A number above 100000 is refused.
- If wrong: note the message.

**E2. Sent to the cloud**
- Steps: `putaran` (the alokasi is pushed at the end of a round). Look at `/desk/alokasi-tabung` on the cloud for the SMD row.
- Correct result: the number on the cloud equals the new one. The onprem Status Replikasi `alokasi_terkirim` is filled.
- If wrong: note the numbers on both sides and the Alasan in `/desk/status-replikasi` (e.g. `alokasi-gagal`, `alokasi-tidak-ada`).

**E3. Cloud is read-only for the figures**
- Steps: on the cloud open the SMD row, try to change Alokasi or Annealing. Also try changing it through the Report grid.
- Correct result: the column is locked / cannot be edited. Forcing it through bench (`frappe.client.set_value` on `Alokasi Tabung` `alokasi_harian`) is refused.
- If wrong (the number changes on the cloud): a bug, note it.

**E4. Registered BPT rows stay on the copy**
- Steps: on onprem edit one BPT row that has no Plant Floor (a BPT from Pertamina's list, MOR column filled but not SMD). `putaran`.
- Correct result: the number stays on onprem, no row on the cloud changes. `putaran` does not error.
- If wrong: note it.

**Surat Perintah Kerja (SPK).** One SPK PDF per BPT, uploaded by Pertamina on the copy, sent to the cloud together with its PDF
so the owner can download it. E7 needs the SMD owner and operator on the cloud from part 11 (J1, J4): do it after part 11.

**E5. Upload an SPK on the copy**
- Steps: onprem, log in as Admin Pertamina (part 5, holds the Pertamina role). Alokasi sidebar, **Surat Perintah Kerja**, new: BPT = the SMD row, Nomor SPK, Tanggal SPK, Berlaku dari/sampai, then **Dokumen SPK (PDF)** through the Attach button, save.
- Correct result: saved (name `SPK-2026-…`), MOR filled in automatically, the document cannot be replaced after saving. A non-PDF file is refused "Dokumen SPK harus PDF, paling besar 10 MB."
- If wrong: note the message.

**E6. Sent to the cloud**
- Steps: `putaran`. On the cloud as Administrator open `/desk/surat-perintah-kerja`.
- Correct result: an SPK with the same name is on the cloud, its PDF can be opened. The onprem Status Replikasi `spk_terkirim` is filled, Alasan is not `spk-gagal`. On the cloud, saving a new SPK or changing an SPK is refused "SPK diunggah di server Pertamina; di BPT Auto hanya bisa dilihat."
- If wrong: note the Alasan in `/desk/status-replikasi` and the `dorong_spk` line in the onprem replication log.

**E7. The owner downloads on the cloud, the operator does not**
- Steps: private window, log in as `tes.owner@sumedang.test` (J1) on the cloud, open Surat Perintah Kerja, open the SMD SPK, click its document. Then log in as `tes.operator@sumedang.test` (J4), try to open the same PDF address directly.
- Correct result: the owner sees only the SMD SPK (read only) and the PDF downloads. The operator has no SPK menu, the PDF address answers 403.
- If wrong (the operator can download, or the owner sees another BPT's SPK): a bug, note it.

---

## 7. "Data per" badge and the Asisten on the copy

**F1. The badge appears**
- Steps: onprem, `/desk/bpt-live`. Look at the bottom right corner. Run `putaran` then wait ≤ 60 seconds (the badge is checked every 60 seconds).
- Correct result: the text **Data per HH:MM** (the time of the last applied page). Before any pull: "Data belum tersedia".
- If wrong: screenshot.

**F2. The badge warns when data is stale**
- Steps: do not run `putaran` for more than 10 minutes, leave the BPT Live page open.
- Correct result: it changes to **Data tertunda · Data per HH:MM** (warning style).
- If wrong: note what appears.

**F3. No Asisten and badge on cloud/single**
- Steps: open BPT Live on the cloud and on bpt.localhost.
- Correct result: no "Data per" badge. Asisten button: absent on onprem; present on bpt.localhost for the Max role.
- If wrong: note the site.

---

## 8. Reconciliation and the brake (bench level)

Reconciliation = the copy compares its contents with the cloud and repairs differences. The brake = the copy stops by itself if
what arrives looks suspicious (a huge number of deletes, the cloud looking restored from an old backup).

**G1. Clean reconciliation**
- Steps: `bench --site onprem.localhost console` then:
  ```python
  from frappe.utils import add_days, getdate, nowdate
  from bpt.replikasi import cocok, salinan
  h = cocok.cocokkan(salinan.Klien(), getdate(add_days(nowdate(), -34)), getdate(nowdate()))
  print({k: v for k, v in h.items() if k != "lebih"}, h["lebih"][:5])
  ```
  (the gateway must be running and `putaran` already run.)
- Correct result: `hasil` = `ok`, `selesai` True, `diperbaiki` 0, `ditolak` empty, `lebih` empty.
- If wrong: note the whole result. If `diperbaiki` > 0 for no clear reason, that is important.

**G2. Reconciliation repairs a stray change**
- Steps: in the onprem console, create a difference through SQL (this is the way that is not logged). Use a replicated column, namely `status` (the Workstation `description` column is NOT replicated, do not use it):
  ```python
  nama = "<nama Workstation>"
  print(frappe.db.get_value("Workstation", nama, "status"))   # note the status
  frappe.db.sql("update `tabWorkstation` set status='Off' where name=%s", nama)   # if the status really is Off, use 'Problem'
  frappe.db.commit()
  ```
  then repeat G1.
- Correct result: `diperbaiki` ≥ 1, and that Workstation's `status` returns to the cloud's value (check again with `frappe.db.get_value`).
- If wrong: note the whole result.

**G3. Cursor brake: the cloud is "older" than the copy**
The cursor = the last cloud log number the copy has applied. If the copy's cursor is larger than the cloud's last number,
the cloud is assumed to have been restored from an old backup and the copy stops. The cursor must not be changed through the Status Replikasi form
(refused); the only way is `setel_kursor` through bench.
- First note the original cursor and its mark (this is what gets restored later), on the copy:
  ```bash
  cd $BENCH
  bench --site onprem.localhost execute frappe.db.get_single_value --args "['Status Replikasi', 'kursor']"
  bench --site onprem.localhost execute frappe.db.get_single_value --args "['Status Replikasi', 'tanda_kursor']"
  ```
  Write down the number and the mark (shape `<name>:<date time.microseconds>`).
- Steps: set the cursor far ahead. A fake mark is fine as long as the shape is right (a cursor > 0 must have a mark):
  ```bash
  bench --site onprem.localhost execute bpt.replikasi.salinan.setel_kursor --kwargs "{'kursor': <kursor asli + 1000000>, 'tanda': '999999999:2026-01-01 00:00:00.000000'}"
  bench --site onprem.localhost execute bpt.replikasi.salinan.putaran
  ```
- Correct result: `putaran` prints `ditolak`. Status Replikasi: stage **Berhenti**, reason `kursor-di-depan`. No data is written.
  The next round prints `berhenti`.
- Extra check (`setujui` is for the archive brake only): while still Berhenti like this, run
  `bench --site onprem.localhost execute bpt.replikasi.arsip.setujui --kwargs "{'doctype': 'Workstation', 'jumlah': 5}"`.
  It must be refused with the message "Salinan tidak ditahan rem arsip Workstation (alasan: kursor-di-depan). Perbaiki penyebabnya, lalu salinan.lanjutkan.", and the stop remains.
- Restore (do not skip): get the original cursor mark from the cloud, then set it again on the copy.
  ```bash
  bench --site cloud.localhost execute bpt.replikasi.log.tanda_kursor --kwargs "{'urutan': <kursor asli>}"
  bench --site onprem.localhost execute bpt.replikasi.salinan.setel_kursor --kwargs "{'kursor': <kursor asli>, 'tanda': '<tanda yang dicetak cloud>'}"
  bench --site onprem.localhost execute bpt.replikasi.salinan.putaran
  ```
  `tanda_kursor` on the cloud prints `{'kursor': ..., 'tanda': ...}`; use the values exactly. `setel_kursor` already clears the stop and the pause itself, so `lanjutkan` is not needed. `putaran` must return to `ok`.
- If wrong: note the stage and reason. If you forgot the original cursor: do not guess. Tell Claude (or use `tanda_kursor` with no argument on the cloud for the latest cursor; the copy then pulls again from there, and the G1 `cocokkan` will show the difference).

**G4. Archive brake: a mass delete is held, then approved**
The archive brake applies per DocType, and is **cumulative per day** (all pages of that day are summed, so deleting a little at a time cannot
empty the table). Up to `BATAS_LANTAI` = 2 rows a day always pass. Above that, it stops if more than 5% of that DocType's local contents
(or more than 100 rows in one page). The 5% reference is the number of rows on that day's first page (or the current count
if smaller), so rows added later on the same day do not raise the reference. Workstation Type has only a few rows, so it fits.
- Set up on the cloud (3 fake Workstation Types), then pull so the copy has them:
  ```bash
  cd $BENCH && bench --site cloud.localhost console
  ```
  ```python
  for i in (1, 2, 3):
      frappe.get_doc({"doctype": "Workstation Type", "workstation_type": f"Tes Rem {i}"}).insert()
  frappe.db.commit()
  ```
  `bench --site onprem.localhost execute bpt.replikasi.salinan.putaran` (must be `ok`; those 3 types appear in onprem's `/desk/workstation-type`).
  Important: pull FIRST, BEFORE deleting. Records created then deleted between two pulls are not archived, so they do not trigger the brake.
- Steps: delete all three on the cloud (cloud console):
  ```python
  for i in (1, 2, 3):
      frappe.delete_doc("Workstation Type", f"Tes Rem {i}")
  frappe.db.commit()
  ```
  then `putaran` on the copy.
- Correct result: `ditolak`. Status Replikasi: stage **Berhenti**, reason `batas-arsip:Workstation Type`. Those three types STILL exist on the copy, Arsip Replikasi does not grow. The next round is `berhenti`.
- Approve (only through bench, only that held page, single use):
  ```bash
  bench --site onprem.localhost execute bpt.replikasi.arsip.setujui --kwargs "{'doctype': 'Workstation Type', 'jumlah': 3}"
  bench --site onprem.localhost execute bpt.replikasi.salinan.putaran
  ```
  `setujui` prints `{'kursor': ..., 'sidik': ..., 'doctype': {'Workstation Type': 3}}` and clears the stop itself. The next `putaran` is `ok`.
- Correct result afterwards: the three types are gone from the copy, there are 3 Arsip Replikasi rows (DocType = Workstation Type, Status = Diarsip). A second approval with no stop is refused ("Salinan tidak ditahan rem arsip ...").
- If wrong: note the stage, reason, and the number of types left on both sides. The Arsip rows stay on the copy, that is fine.

**G5. Archive brake, cumulative per day**
- Steps: repeat G4's preparation (3 new types, named `Tes Rem 4`, `5`, `6`, create, commit, `putaran`). Then delete two first on the cloud (console, commit) and `putaran`. Then delete the third (commit) and `putaran` again.
- Correct result: after two deletes, `ok` (two rows always pass). After the third, `ditolak` with reason `batas-arsip:Workstation Type`, because that day's total becomes 3. That is what sets the new brake apart from the old one (which counted per page).
- Restore: `setujui` with `'jumlah': 1`, then `putaran` (`ok`).
- If it passes without being held: a bug (the brake is not cumulative). Note it.
- Note: if G4 and G5 are run on the same day as another test that deletes Workstation Types, that day's count is already used (the approved G4 also counts, so it is cleanest to run G5 on another day or
right after midnight). That day's reference is also already fixed at the number of types on that day's first page. This brake is also already checked automatically by `arsip._check` and `salinan._check_putaran` (part 1.2).

**G6. Gateway off then on**
- Steps: turn off the gateway (Ctrl-C in its tab), `putaran`. Check `/desk/status-replikasi`. Turn it on again, wait for the pause (±60 seconds), `putaran`.
- Correct result: stage **Gagal**, pause ±60 seconds (with ±20% variation); after the gateway is on and the pause has passed: **Normal**.
- If wrong: note it. (This is also automatic check 5.)

---

## 9. Machine path (removed)

**Removed 2026-11-17.** BPT no longer accepts retest data from workshop machines (`mesin.kirim` and
`tools/mesin_tiruan.py` no longer exist). The PC at the workshop (PC BPT) now only activates, reports and renews
certificates: its tests are in `docs/uji-manual-integrasi-lokasi.md` and `tools/uji_perangkat.sh`. The old steps H1-H8 are in
git history (the 2026-10-28 results are still in the table in part 12).

---

## 10. Role regression on `bpt.localhost`

Make sure each role sees only its own BPTs. A single site, unrelated to replication, but the role code
also changed in this branch.

Demo accounts (from CLAUDE.md), log in at `http://bpt.localhost:8001/login` with username or email:

| Account | Email | Should see |
| --- | --- | --- |
| `pertamina` | `pertamina@contoh.test` | All BPTs, without stock/DO/stations |
| `mor3` | `mor3@contoh.test` | Only BPTs in MOR 3 (SMD) |
| `pemilik.smd` | `pemilik@sumedang.test` | All BPTs owned by PT Sumedang Indah |
| `operator.smd` | `operator@sumedang.test` | One BPT: SMD |
| `pemilik.mbd` | `pemilik@mebidangro.test` | Only MBD (PT Mebidangro Gas) |
| `operator.mbd` | `operator@mebidangro.test` | Only MBD |

Demo password: the one set with `bench --site bpt.localhost set-config bpt_demo_sandi <password>` (choose your own,
do not write it in the repo). If it was never set, set it then `bench --site bpt.localhost migrate`: `setup._login_demo`
sets it on every demo account that has no password yet. An account that already has an old password does not change; for that
use `bench --site bpt.localhost set-password <email> <password>`.

Alternative without a password: `tools/masuk.sh <email>`. That script writes the bench path `$HOME/Desktop/bpt-bench` directly
inside it (it does not read `BPT_BENCH`), and that is not Abel's bench path. Do not edit files in the repo; run a local copy
outside the repo with the path replaced:

```bash
sed "s#\$HOME/Desktop/bpt-bench#$BENCH#" $REPO/tools/masuk.sh > $E/masuk.sh
bash $E/masuk.sh pertamina@contoh.test
```

(A new session replaces the browser session currently logged in on `bpt.localhost`; use a private window if you need two sessions.)
Use a private window so the sessions do not collide.

**I1. Pertamina**
- Steps: log in as `pertamina`. Open BPT Live, Laporan, Alokasi. Try `/desk/delivery-note` and `/desk/workstation`.
- Correct result: a map of Indonesia with 8 sample BPTs. Laporan and Alokasi open. Stock, DO, and the station screens are absent / refused.
- If wrong: note what appears.

**I2. Pertamina MOR 3**
- Steps: log in as `mor3`. BPT Live and Alokasi.
- Correct result: only the MOR 3 BPT (PT Sumedang Indah). Alokasi only the MOR 3 rows.
- If wrong: note the other BPTs or rows that are visible.

**I3. SMD owner**
- Steps: log in as `pemilik.smd`. BPT Live, Laporan (Dasbor Proses, Rekap Harian), Retest Tabung.
- Correct result: only SMD data. No other BPT/company name in the BPT filter or anywhere else.
- If wrong: screenshot, note the name that leaked (serious).

**I4. SMD operator**
- Steps: log in as `operator.smd`. Same as I3.
- Correct result: one BPT (SMD). No access to the station settings that are only for Administrator.
- If wrong: note it.

**I5. MBD owner and operator**
- Steps: log in as `pemilik.mbd` then `operator.mbd`. BPT Live and Laporan.
- Correct result: only MBD data, no SMD data.
- If wrong: note it (a leak between companies: serious).

**I6. Hit another BPT's URL**
- Steps: as `operator.smd`, open `/desk/retest-tabung` directly and open one MBD retest if you know its name (look it up as Administrator first).
- Correct result: the MBD retest does not appear in the list; opening it directly is refused (no permission) without a strange error dialog.
- If wrong: note the retest name and what appears.

**I7. Roles do not carry the copy/cloud role limits in single**
- Steps: on bpt.localhost, open the User screen as Administrator, look at the demo user `pertamina`.
- Correct result: single does not limit roles (the per-mode role rules apply only on the cloud and the copy). The user can still log in normally.
- If wrong: note it.

---

## 11. Accounts on the cloud: owner, operator, 2FA

On the cloud, Administrator and every System Manager always need OTP (issuer in the OTP app: **PERTA PAS Cloud**). Owners and
operators sign in by password alone unless Setelan Akses **Wajib OTP (login BPT Auto)** is on for their role (off by default,
2026-12-20). J2, J3, J5 and J6 below expect the OTP: before J1, as a System Manager open Developer > Akun > Setelan Akses
and tick that row for Pemilik BPT and BPT User; untick it after J9. With it off, J2 is: password, forced change, Desk (no QR),
and J3 does not apply.
A bengkel owner manages its own operators on the **Pengguna** screen (`/desk/pengguna-bengkel`). The `bpt.localhost` demo (single)
stays without OTP. Use two private windows (owner and operator) so the sessions do not collide. The temporary password is printed
once, do not paste it into the repo.

**J1. Create the SMD owner through bench**
- Steps: `cd $BENCH && bench --site cloud.localhost console`, then:
  ```python
  from bpt import peran
  pf = frappe.db.get_value("Plant Floor", {"bpt_kode": "SMD"}, ["name", "company"], as_dict=True)
  frappe.get_doc({"doctype": "User", "email": "tes.owner@sumedang.test", "first_name": "Tes Owner",
                  "send_welcome_email": 0, "user_type": "System User", "roles": [{"role": "Pemilik BPT"}]}).insert()
  peran.atur("tes.owner@sumedang.test", pf.company)
  frappe.db.commit()
  ```
  Exit the console, then: `bench --site cloud.localhost execute bpt.replikasi.akun.reset_otp --args '["tes.owner@sumedang.test"]'`
- Correct result: a temporary password (16 characters) is printed. The BPT must already exist before the owner: an owner of a company with no BPT is refused entirely.
- If wrong: note the error message.

**J2. Owner's first login: QR, OTP, forced password change**
- Steps: private window, `http://cloud.localhost:8001/login`, email + temporary password, scan the QR (like 0.2), type the code.
- Correct result: you get in, the **Ganti Sandi** dialog appears and cannot be closed. After changing it, Desk opens; the **Pengguna** icon is there.
- If wrong: screenshot. If OTP is not asked at all: that is a hole.

**J3. A password alone is not enough**
- Steps: in a new private window, log in as the owner with the new password, but do not enter the OTP code; try to open `/desk`.
- Correct result: does not get into Desk without the correct code. A wrong code is refused.
- If wrong: note it.

**J4. The owner creates an operator + temporary password**
- Steps: open Pengguna, **Tambah**: name, email `tes.operator@sumedang.test`, choose the SMD BPT, save.
- Correct result: the operator appears in the list and the temporary password is shown once right away. The BPT list holds only the owner's company's.
- If wrong: note the message.

**J5. The operator logs in and sees only their BPT**
- Steps: another private window, log in as the operator (temporary password, scan QR, change password). Open Retest Tabung.
- Correct result: only SMD. No Pengguna icon. Opening `/desk/pengguna-bengkel` directly: unusable (all its methods refuse "Tidak diizinkan.").
- If wrong: note the other BPTs that are visible.

**J6. The owner manages the operator: new password, reset OTP, deactivate**
- Steps: in Pengguna click **Sandi sementara**, then **Reset OTP** on the operator, then deactivate.
- Correct result: each action gives a one-time temporary password (reset OTP too). The operator's session ends. After the reset, the operator's login shows a new QR, the old code is refused. Deactivated: cannot log in.
- If wrong: note it.

**J7. The owner tries another BPT through the browser console: refused**
- Steps: as the owner, in the browser console (F12), run:
  ```js
  await frappe.call({method: "bpt.replikasi.akun_pemilik.simpan_user", type: "POST",
    args: {email: "tes.operator2@sumedang.test", nama: "Tes", plant_floor: "<nama Plant Floor MBD>"}})
  ```
  (MBD Plant Floor name: `frappe.db.get_value("Plant Floor", {"bpt_kode": "MBD"}, "name")` in the cloud bench console.)
- Correct result: 403 "Tidak diizinkan."; the account `tes.operator2@sumedang.test` is not created. The same for the Administrator's email, a PC account, or another owner: refused with the same text.
- If wrong (an account was created): delete it through the bench console and note it.

**J8. The single demo stays without OTP**
- Steps: log in with a demo account at `http://bpt.localhost:8001/login` (if `bpt_demo_sandi` is set); open `/desk/pengguna-bengkel`.
- Correct result: login with the password only (no OTP); the Pengguna bengkel page is not found; no Pengguna icon.
- If wrong: note it.

**J9. Phone lost: reset OTP from bench**
- Steps: `cd $BENCH && bench --site cloud.localhost execute bpt.replikasi.akun.reset_otp --args '["tes.owner@sumedang.test"]'` (Administrator: no argument, `uri` and `kunci` are printed to scan).
- Correct result: a new temporary password is printed; the owner's session ends; the next login shows a new QR.
- If wrong: note it.

**Cleanup:** delete `tes.owner@...` and `tes.operator@...` through the cloud bench console (`frappe.delete_doc("User", email, force=1)`; `frappe.db.commit()`).

---

## 12. Results table

Fill in **Pass / Fail / Skipped** and notes. If Fail: write what appears, the document name, and the time (so it is easy to find in the log).

| No | Test | Pass/Fail | Notes |
| --- | --- | --- | --- |
| 1.1 | `e2e_salinan.sh uji` (9 checks) | Pass | 9/9, 2026-10-29 (check 9: cloud accounts) |
| 1.1b | `e2e_salinan.sh crawl` (optional) | Pass | 0 findings; 2026-10-29 also the cloud as owner and operator |
| 1.2 | All `_check` on bpt.localhost + `python3.14 -m bpt.rbs` | Pass | 26/26; cocok._check_salinan failed once when the DB had just started (cold cache), the rerun passed |
| A1 | Each site's mode is correct | Pass |  |
| A2 | Copy: no Asisten and no stock/DO screens | Pass | the Stock/Users icons and the stock link were removed (74ff9cc) |
| A3 | Pengguna screen only on the copy | Pass |  |
| A4 | Cloud can still be edited | Pass |  |
| A5 | Single is unchanged | Pass | Asisten only for Max/Pertamina; Abel's account on bpt is not Max |
| B1 | Initial load: same numbers | Pass |  |
| B2 | Workstation status follows | Pass |  |
| B3 | Change visible in the copy's BPT Live | Pass |  |
| B4 | DO submit/cancel follows (optional) | Skipped | covered by automatic check 2 |
| B5 | Retest deleted on the cloud goes into the archive | Pass | archive page opened in 500e0d0 |
| B6 | Workstation Type rename follows | Pass |  |
| B7 | Merging Workstations on the cloud is refused | Pass | through the console; Desk v16 does not show the rename dialog |
| C1 | Copy forms are locked | Pass |  |
| C2 | Lists: cannot create/delete | Pass |  |
| C3 | Writing through bench is refused | Pass |  |
| C4 | File attachments are refused | Pass |  |
| C5 | Self sign-up is off | Pass |  |
| D1 | Create Admin Pertamina (`buat_admin`) | Pass | 16-character password |
| D2 | Register OTP | Pass |  |
| D3 | First login: temporary password + OTP + forced change | Pass | dialog cannot be closed (Esc) |
| D4 | Wrong old password: not logged out | Pass | "Sandi sementara salah.", stays logged in |
| D5 | Password change succeeds | Pass |  |
| D6 | Pengguna screen opens | Pass |  |
| D7 | Add Pertamina and MOR accounts | Pass | empty MOR refused |
| D8 | Temporary password for a new account | Pass | second click: a different password |
| D9 | Pertamina MOR login + view limits | Pass | only SMD; Pengguna/stock/DO "tidak ditemukan"; Alokasi 106 rows = all MOR 3 rows |
| D10 | Reset OTP | Pass | session ended, new key, old code refused |
| D11 | Admin does not manage Administrator / themselves | Pass | the message used to be "Tidak berhasil. Coba lagi." (403 with no body), now "Tidak diizinkan." |
| D12 | BPT owner refused on the copy | Pass | "Peran ini tidak dipakai di server ini." |
| D13 | Pertamina refused on the cloud | Pass | same |
| E1 | Alokasi: edit on the copy | Pass | 1124 → 1131 in the grid; 100001 refused "Alokasi paling banyak 100.000" (dialog in the grid, already accepted in replikasi.md) |
| E2 | Alokasi: sent to the cloud | Pass | cloud 1131, `alokasi_terkirim` filled |
| E3 | Alokasi: cloud read-only | Pass | grid and form locked; `set_value` through bench refused |
| E4 | Registered BPT Alokasi stays on the copy | Pass | PT ADAM JAYA ABADI 0 → 5 on onprem, cloud stays 0 |
| E5 | SPK: upload on the copy |  |  |
| E6 | SPK: sent to the cloud with the PDF |  |  |
| E7 | SPK: owner downloads on the cloud, operator 403 |  |  |
| F1 | "Data per" badge appears | Pass | "Data per 15:23" |
| F2 | "Data tertunda" badge | Pass | "Data tertunda · Data per 14:52" after ±18 minutes without pulling |
| F3 | No badge/Asisten in the right places | Pass | cloud and bpt.localhost without a badge; Asisten absent on onprem, present on bpt (Max owner) and the cloud (Administrator) |
| G1 | Clean reconciliation | Pass | ok, repaired 0 |
| G2 | Reconciliation repairs a difference | Pass | SMD-01 Production → Off through SQL, repaired 1, back to Production |
| G3 | Cursor brake (+ approve refused for another stop) | Pass | refused → berhenti, kursor-di-depan; approve refused; cursor 63717 restored, ok |
| G4 | Archive brake: held, then `setujui` | Pass | held batas-arsip:Workstation Type; approve 3 → ok, Arsip 18 → 21; second approve refused |
| G5 | Archive brake cumulative per day | Pass | adjusted: that day already had 1 archived, so deleting 1 passed (total 2), deleting 1 more was held (total 3); approve 1 → ok |
| G6 | Gateway off then on | Pass | network Gagal, pause 70 s; after the gateway was on and the pause passed: Normal |
| H1 | Create a machine account | Pass | history 2026-10-28 (H1-H8; part 9 removed 2026-11-17); `mesin-smd-tiruan@mesin.invalid`, file 0600 |
| H2 | Send machine data | Pass | baru 20, exit 0 |
| H3 | Resend answered `sudah` | Pass | baru 20, sudah 10; total up by 20 per run |
| H4 | Gateway secret required | Pass | HTTP 403, exit 1, no new retest |
| H5 | Daily cap | Pass | the first attempt passed everything because the server caches site config for 60 s; repeated after 65 s: reject 20 (batas-harian) |
| H6 | The copy receives machine data | Pass | 10862 on both sides (+60), Jejak 17 rows, `id_mesin` empty on the copy |
| H7 | Today's reconciliation is clean | Pass | repaired 0 |
| H8 | Copy's Dasbor Proses matches | Pass | today 358 = SQL (gas 123.3 kg ÷ 0.344; leak 5 = 1.4 %) |
| I1 | Pertamina role | Pass | 8 BPTs; DO, stock, Workstation closed |
| I2 | Pertamina MOR 3 role | Pass | only SMD |
| I3 | SMD owner | Pass | only SMD |
| I4 | SMD operator | Pass | only SMD; Alokasi 1 row |
| I5 | MBD owner and operator | Pass | only MBD (owner and operator) |
| I6 | Hit another BPT's URL | Pass | not in the list; opened directly: "Anda tidak memiliki izin atas Retest Tabung ..." |
| I7 | Single does not limit roles | Pass | the Pertamina account can still log in on single |
| J1 | Create SMD owner + temporary password (`reset_otp`) | Not tested yet |  |
| J2 | Owner's first login: QR, OTP, forced change | Not tested yet |  |
| J3 | A password alone is not enough | Not tested yet |  |
| J4 | Owner creates operator + temporary password | Not tested yet |  |
| J5 | Operator sees only their BPT | Not tested yet |  |
| J6 | New password, reset OTP, deactivate | Not tested yet |  |
| J7 | Owner to another BPT through the console: refused | Not tested yet |  |
| J8 | Single demo stays without OTP | Not tested yet |  |
| J9 | `reset_otp` from bench | Not tested yet |  |

When done: make sure the dev gateway is turned off (Ctrl-C),
and the Status Replikasi cursor has been restored if G3 was run. Also check onprem's Status Replikasi: stage **Normal**, not Berhenti
(if G4/G5 left a stop, run `setujui` or `bench --site onprem.localhost execute bpt.replikasi.salinan.lanjutkan`).
