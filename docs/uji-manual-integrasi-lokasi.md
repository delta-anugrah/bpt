# Manual test guide: site integration (site PCs, SPBE data, Kunjungan Truk)

For Abel. Scope: bpt #41 (v0.0.29), #42 (v0.0.30), #44 (v0.0.31), #43 (hotfix), lokasi-lanjutan (v0.0.32, section 9); agen-lokasi #1, #2, #3, #4; spbe-gate #8.
Time: about 120 to 150 minutes. Sections 1B, 2A and 9A each take 3 to 10 minutes on their own.

**Changed since v0.0.33 (2026-11-17):** BPT no longer accepts retest data from bengkel machines. `bpt.mesin.kirim` and
`tools/mesin_tiruan.py` are removed, the PC type "Mesin" became "BPT", the role "Mesin BPT" became "PC BPT", the device gate became
`perangkat.<domain>` (header `X-BPT-Gerbang-Perangkat`, config `bpt_perangkat_gerbang`, secret file
`gerbang_perangkat`). The steps that send retests from a PC (the PC BPT agent in section 4B, the `mesin.kirim` column in the load
tests of sections 8 and 9) no longer apply on this cloud until agen-lokasi catches up.

Short glossary:

- **Site PC**: a small computer at the workshop (PC BPT: the station camera software nexio-pro-vision plus agen-lokasi) or at
  the SPBE (PC SPBE: the spbe-gate mini server plus agen-lokasi). A PC BPT only reports and renews its certificate; a PC SPBE also
  sends SPBE data to the cloud.
- **Device gate**: a special door on the cloud (`perangkat.<domain>`) that only site PCs may pass. In the local test it is represented by nginx in Docker (port 8445).
- **Activation code**: a one-time code (30 minutes) from the Bengkel page. The PC exchanges it for its own identity.
- **Cabut** (revoke): switch off one PC's identity on the spot.

## 0. Before you start

**Order:** 0, then 1, 2A, 2B, 3, 4, 5, 6, 7, 8, 9, and 10 (cleanup) last. Do not skip around: 2B, 3, 4, 8, 9 use folders and config from earlier sections.

**What must be in place:**

- The bpt repo already contains #41, #42, #44, #43 and lokasi-lanjutan. Safe sign: `/login` shows `v0.0.33` or newer (the PC BPT name and the device gate in this guide).
- Docker Desktop is running (sections 1B, 2A, 4).
- An OTP app on your phone (cloud.localhost asks for an OTP, Administrator included).
- The sites `cloud.localhost` and `onprem.localhost` already exist (from the earlier hybrid test) and are in `/etc/hosts`.
- Python 3.14 (`python3.14`). The macOS built-in `python3` is 3.9, do not use it.
- The folder `$AGEN/.venv` already exists on this laptop (agen-lokasi, containing Python 3.14 and pytest). If it is missing on another machine, ask Claude to set it up.

**Port 8001 (important).** `make dev` of spbe-gate holds `127.0.0.1:8001`, and that covers up the bpt bench. The rules:

| Test | spbe-gate `make dev` |
| --- | --- |
| Sections 1A, 1B (the "echo" nginx, no bench), 4A (pytest only), 7A (`_check` commands), 8A | may be running |
| Sections 2 (2A and 2B), 3, 4B, 5A, 6, 7B (browser), 8B, 9 | **MUST be off** |
| Section 5B (the real spbe-gate) | running, but on port 8011 (`make up EDGE_PROCESS_PORT=8011`) |

The reason: the bench socketio checks login against `127.0.0.1:8001`. If spbe-gate answers, live updates (Kunjungan Truk, BPT Live) die. Two special cases:

| Test | Why spbe-gate must be off |
| --- | --- |
| `tools/uji_perangkat.sh` through nginx (2A) | nginx in Docker forwards to `host.docker.internal:8001`, a fixed address that cannot be changed. If spbe-gate holds it, the answer is 404 at the `siap` step |
| `kendaraan_desk.mjs` (6A, its live part) | the bench socketio checks login against `127.0.0.1:8001`. Two live steps fail if spbe-gate answers |

There is a shortcut through the laptop's LAN IP (`pc_tiruan.py` accepts plain http to the IP set in the env `BPT_HOST_IP`; `spbe_tiruan.py` and `uji_beban.py` accept a LAN IP without env), but live updates still die, so it is safer to just switch spbe-gate off.

Check who holds 8001:

```bash
lsof -nP -iTCP:8001 -sTCP:LISTEN
```

Switch off spbe-gate: Ctrl-C in its `make dev` tab, then:

```bash
cd ~/Desktop/Projects/pertamina/spbe-gate && make down
```

**Variables.** Paste once in each terminal tab:

```bash
export BENCH=~/Desktop/Projects/pertamina/bpt-bench
export REPO=~/Desktop/Projects/pertamina/bpt
export AGEN=~/Desktop/Projects/pertamina/agen-lokasi
export GATE=~/Desktop/Projects/pertamina/spbe-gate
export E=~/bpt-e2e-lanjutan
export BPT_BENCH=$BENCH
```

The folder `$E` must be outside any git repo. Create it:

```bash
mkdir -p $E
```

**Start the bench** in its own tab (from the bpt repo; this stops the old bench first):

```bash
cd $REPO && make dev
```

**Migrate and clear the cache** (hooks.py and the new DocTypes changed). Three sites, one command per site:

```bash
cd $BENCH && bench --site bpt.localhost migrate
```

```bash
cd $BENCH && bench --site cloud.localhost migrate
```

```bash
cd $BENCH && bench --site onprem.localhost migrate
```

```bash
cd $BENCH && bench build --app bpt
```

Then restart `make dev` (Ctrl-C, run it again) and:

```bash
cd $BENCH && bench --site cloud.localhost clear-cache
```

Check the version:

```bash
cd $BENCH && bench --site bpt.localhost execute bpt.versi._check
```

**What you should see:** it finishes without `Traceback`. Open http://bpt.localhost:8001/login: under the card it says `v0.0.32` (or newer).

**Accounts.** Demo accounts on `bpt.localhost` (no password, through a script; this opens BPT Live as that user and replaces the browser session, so use a private window to switch between them):

```bash
$REPO/tools/masuk.sh pertamina@contoh.test
```

Other accounts: `mor3@contoh.test`, `pemilik@sumedang.test`, `operator@sumedang.test`, `operator@mebidangro.test`, `Administrator` (all exist in the seed, `masuk.sh` accepts an e-mail or `Administrator`). A normal login at `/login` uses the username (`pertamina`, `mor3`, `pemilik.smd`, `operator.smd`, `pemilik.mbd`, `operator.mbd`) or the e-mail, but only if `bpt_demo_sandi` has been set on the site; if not, use `masuk.sh`. `cloud.localhost` and `onprem.localhost`: a normal login at `/login` with the Administrator password and OTP (register the OTP through the QR at the first login).

---

## 1. Device gate (bpt #41, v0.0.29)

A special door on the cloud for site PCs. Only 5 paths get through, they must carry a certificate (except activation), and the gate secret.

### 1A. Quick tests (no Docker)

**Account:** no login needed.

**Steps:**

1. Test the device CA (root and intermediate):

```bash
$REPO/tools/uji_ca_perangkat.sh $E/uji-ca
```

2. Test the nginx template:

```bash
cd $REPO && python3.14 deploy/nginx/render.py periksa
```

3. Test layer 0 on the cloud (it creates a temporary user and then deletes it itself):

```bash
cd $BENCH && bench --site cloud.localhost execute bpt.perangkat_gerbang._check
```

4. Test layer 0 of the replication gate (must still pass):

```bash
cd $BENCH && bench --site cloud.localhost execute bpt.replikasi.sumber._check_gerbang
```

**What you should see:** step 1 ends with `uji_ca_perangkat: lulus`. Step 2 `lulus`. Steps 3 and 4 finish without `Traceback` or `AssertionError` (step 4 fails if `make dev` was not restarted after migrate).

### 1B. Real nginx in Docker (special path)

**Account:** no login needed.

**Steps:**

1. Prepare the replication CA (three commands, one at a time):

```bash
$REPO/tools/ca_replikasi.sh init $E/rep
```

```bash
$REPO/tools/ca_replikasi.sh server $E/rep localhost
```

```bash
$REPO/tools/ca_replikasi.sh klien $E/rep onprem
```

2. Prepare the device CA (three commands, one at a time):

```bash
$REPO/tools/ca_perangkat.sh root $E/per
```

```bash
$REPO/tools/ca_perangkat.sh turunan $E/per
```

```bash
$REPO/tools/ca_perangkat.sh uji $E/per
```

3. Start the fake nginx (its answers come from the "echo", not the bench):

```bash
$REPO/tools/nginx_lokal.sh naik $E/rep --gema --perangkat $E/per
```

4. Test the gate (run at most once a minute):

```bash
$REPO/tools/uji_gerbang_perangkat.sh https://localhost:8445 $E/rep $E/per
```

5. Try it yourself without a certificate:

```bash
curl -sk -o /dev/null -w "%{http_code}\n" -X POST https://localhost:8445/api/v1/devices/heartbeats
```

6. Try an unknown path:

```bash
curl -sk -o /dev/null -w "%{http_code}\n" https://localhost:8445/api/method/frappe.ping
```

7. Switch off nginx:

```bash
$REPO/tools/nginx_lokal.sh turun
```

**What you should see:** step 4 ends with `uji_gerbang_perangkat: semua lulus`. Step 5 prints `403` (a certificate is required). Step 6 prints `404` (other paths do not exist). The base address must look like `https://<host>[:port]` without a path (`https://localhost:8445` is valid; `https://127.0.0.1:8445` is also valid and is sent as `localhost`). The arguments are exactly three (address, replication CA folder, device CA folder), `--tanpa-batas` is optional.

---

## 2. Tambah PC, activation, Cabut (bpt #42, v0.0.30)

A PC gets its own identity from the cloud: an account, a token, and a 90-day certificate. "Tambah Mesin" and "Ganti kunci" are gone.

**Spbe-gate `make dev` must be off in this section.**

### 2A. Automatic through the real nginx (run this first)

**Account:** no login needed. The script restores the cloud config itself at the end, so do not run it in the middle of the manual test 2B.

**Steps:**

1. Start the nginx that points to the bench (not the echo):

```bash
$REPO/tools/nginx_lokal.sh naik $E/rep --perangkat $E/per
```

2. Run the test (about 3 minutes; wait a minute if you repeat it):

```bash
$REPO/tools/uji_perangkat.sh $E/rep $E/per
```

3. Switch off nginx:

```bash
$REPO/tools/nginx_lokal.sh turun
```

**What you should see:** the last line is `uji_perangkat: semua lulus`. The steps tested: activation, reusing a code is refused (403), two activations at once (one wins), lapor, renewal not yet due (409), real renewal (200: the certificate's expiry date is moved 10 days, `lapor` says `perpanjang true`, a new certificate, lapor again says `perpanjang false`), PC SPBE, a PC BPT token with an SPBE certificate refused, no certificate refused, Cabut.

### 2B. Manual on the Bengkel page

**Account:** `Administrator` at `http://cloud.localhost:8001` (password and OTP).

**Preparation** (one command per block; this fills the cloud config, then **wait 1 minute** because the server caches config for up to 60 seconds):

```bash
openssl rand -hex 24 > $E/per/gerbang_perangkat
```

```bash
chmod 600 $E/per/gerbang_perangkat
```

```bash
cd $BENCH && bench --site cloud.localhost execute bpt.perangkat._uji_siapkan --args "['$E/per']"
```

```bash
python3.14 $REPO/tools/pc_tiruan.py siap --url http://127.0.0.1:8001 --host cloud.localhost --gerbang-file $E/per/gerbang_perangkat
```

`siap` waits until the cloud is ready (at most 90 seconds). If 127.0.0.1:8001 is held by spbe-gate and you do not want to switch it off: put `BPT_HOST_IP=<laptop LAN IP>` in front of the `pc_tiruan.py` command and change `--url` to `http://<laptop LAN IP>:8001` (the code allows it; never run here, and the bench must listen on all addresses).

**Steps:**

1. Log in as Administrator at `http://cloud.localhost:8001/login`, open `/desk/bengkel`.
2. Make sure there is no warning "Aktivasi PC belum aktif di server ini.".
3. Make sure there are no "Tambah Mesin" and "Ganti kunci" buttons on the bengkel's card.
4. On the PT Sumedang Indah card (footer), click **Tambah PC**. Leave the type at **BPT**, click **Buat kode**.
5. The code appears once: a QR and the text `XXXX-XXXX-XXXX`, with the heading "SIMPAN SEKARANG, tidak ditampilkan lagi".
6. Save the code to a file (type or paste the code, Enter, then Ctrl-D):

```bash
cat > $E/kode
```

```bash
chmod 600 $E/kode
```

7. Click **Tutup**. In the card's PC list, the chip is **Menunggu aktivasi** with "kode berlaku sampai HH:MM".
8. Activate the fake PC:

```bash
python3.14 $REPO/tools/pc_tiruan.py aktivasi --jenis BPT --kode-file $E/kode --dir $E/pc --url http://127.0.0.1:8001 --host cloud.localhost --gerbang-file $E/per/gerbang_perangkat
```

9. Within a few seconds (live; reload if not) the PC chip becomes **Aktif**, with "Lapor terakhir: belum pernah" and "Sertifikat s.d. ...".
10. The PC reports (heartbeat):

```bash
python3.14 $REPO/tools/pc_tiruan.py lapor --dir $E/pc --url http://127.0.0.1:8001 --host cloud.localhost --gerbang-file $E/per/gerbang_perangkat
```

11. The facts under the PC change to "Lapor terakhir: baru saja" and "Antrian: 0" by itself (live; reload if not).
12. (Formerly: send a retest from the PC. Removed 2026-11-17, a PC BPT does not send retests.)
13. Reuse the same code (the code is already used), a new folder:

```bash
python3.14 $REPO/tools/pc_tiruan.py aktivasi --jenis BPT --kode-file $E/kode --dir $E/pc-ulang --url http://127.0.0.1:8001 --host cloud.localhost --gerbang-file $E/per/gerbang_perangkat
```

14. Click **Cabut** next to the PC, confirm "Cabut PC <nama>? Sertifikat dan kuncinya langsung ditolak.".
15. The status becomes **Dicabut** (grey), and the Cabut button disappears.
16. The revoked PC tries to report again (the command from step 10).
17. Open the **SPBE** tab: click **Daftar SPBE** to register one (code, name, MOR, city), or use the SPBE made in section 5A; its card has its own **Tambah PC** (the tab's **Tambah PC SPBE** asks which SPBE).

**What you should see:**

- Step 8: `aktif PL-xxxxx BPT`; the folder `$E/pc` contains `token`, `sertifikat.pem`, `kunci.pem`, `klien.pem`, `rantai.pem`, `nama`, all `-rw-------`.
- Step 10: `perpanjang false waktu_server <waktu>`.
- A code with hyphens (`XXXX-XXXX-XXXX`) does not need to be cleaned up: the server strips `-` and spaces itself.
- Step 13: `gagal 403 ...` (the code is invalid or already used), no new PC.
- Step 16: `gagal 401 ...` (most often: Cabut replaces its account's key, so the old token is refused before the device check) or `gagal 403 ...` (the device check, `Ditolak. ID ...`), both are correct.
- Step 17: the dialog has an **SPBE** field (pick an SPBE). Click Batal, nothing is created.
- The code never appears again after the dialog is closed (open the page again: no code, only the status).
- Optional: wait 30 minutes without activation, and the waiting PC's note changes to "Kode habis, buat PC baru" (no reload needed).

---

## 3. PC alarm (bpt #42)

Every 5 minutes the cloud checks for PCs that have been silent for more than 5 minutes, a queue over 1000, a new quarantine, or oldest data older than 3 days. Notifications go into the System Manager's bell. The scheduler is off in dev, so it is triggered manually.

**Account:** `Administrator` at `http://cloud.localhost:8001` (the bell in the top right corner).

**Steps:**

1. Create a second PC (a new code, saved like 2B step 6 but to `$E/kode2`):

```bash
cd $BENCH && bench --site cloud.localhost execute bpt.perangkat._uji_tambah --args "['SMD', 'BPT', '$E/kode2']"
```

2. Activate it, **do not** report afterwards:

```bash
python3.14 $REPO/tools/pc_tiruan.py aktivasi --jenis BPT --kode-file $E/kode2 --dir $E/pc2 --url http://127.0.0.1:8001 --host cloud.localhost --gerbang-file $E/per/gerbang_perangkat
```

3. Wait 6 minutes.
4. Trigger the alarm:

```bash
cd $BENCH && bench --site cloud.localhost execute bpt.perangkat.alarm
```

5. Check the Administrator's bell.
6. Trigger it again and check the bell again.

**What you should see:**

- Step 5: one notification that reads like `PC PL-xxxxx (BPT, SMD): lapor-basi`. Click it: it opens the PC row.
- Step 6: no new notification (one per PC per hour).
- What the `alarm` command prints: the number of notifications newly created (one per recipient: every active System Manager plus Administrator, so at least `1`). If none is created (step 6), it prints nothing, because `bench execute` only prints a result that is not 0. There must be no `Traceback`.
- The other conditions (queue 1000, quarantine, oldest data 3 days) are tested automatically, not manually:

```bash
cd $BENCH && bench --site bpt.localhost execute bpt.perangkat._check_umur
```

It must finish without `Traceback` or `AssertionError`.

---

## 4. PC BPT agent (agen-lokasi #1 and #2; formerly "PC Mesin")

**4B does not apply since v0.0.33 (2026-11-17):** the cloud no longer accepts retests from a PC (`mesin.kirim` removed,
the type "Mesin" became "BPT"), so an agent that assembles and sends retests would be refused. Step 4B below is the history
of v0.0.32, waiting for agen-lokasi to adjust.

The program on the site PC: activation, an offline queue (SQLite), batch sending through mTLS, reporting every 60 seconds, certificate renewal. Formerly (until 2026-11-17, now removed) the PC Mesin also opened a small server (port 8470) that received readings from the station machines, then assembled one retest per cylinder.

### 4A. Unit tests (no network, spbe-gate may be running)

**Account:** no login needed.

**Steps:**

```bash
cd $AGEN && .venv/bin/python -m pytest -q tests
```

**What you should see:** `178 passed, 2 deselected` (the number is from PR #3; it can differ slightly if there are new tests). No `failed`.

### 4B. The real agent against the local cloud

**Account:** `Administrator` on the cloud (to see the results on the Bengkel page and the Retest Tabung list). **spbe-gate `make dev` must be off.** Docker running.

**Steps:**

1. Start nginx pointing at the bench (same as 2A step 1; the cloud config from 2B must still be installed):

```bash
$REPO/tools/nginx_lokal.sh naik $E/rep --perangkat $E/per
```

2. Create a new code for the agent (`$E/kode3`):

```bash
cd $BENCH && bench --site cloud.localhost execute bpt.perangkat._uji_tambah --args "['SMD', 'Mesin', '$E/kode3']"
```

3. Prepare the secrets folder and the agent's data:

```bash
mkdir -m 700 $E/agen-rahasia $E/agen-data
```

4. Create a token for one fake station machine:

```bash
python3.14 -c "import secrets; print(secrets.token_hex(32))" > $E/token-mesin
```

5. Write `stasiun.json` (the address and 18 stations; the token is taken from the file above):

```bash
cat > $E/agen-rahasia/stasiun.json <<EOF
{"ikat": "127.0.0.1", "port": 8470, "mesin": [{"mesin_id": "tiruan", "token": "$(cat $E/token-mesin)", "stasiun": [1,2,3,4,5,6,7,8,9,10,11,12,13,14,15,16,17,18]}]}
EOF
```

6. Lock the file permissions:

```bash
chmod 600 $E/agen-rahasia/stasiun.json $E/token-mesin
```

7. Activate the agent (the code is asked for, the typing is not shown; the content is from `$E/kode3`):

```bash
cd $AGEN && .venv/bin/python -m agen --rahasia $E/agen-rahasia --data $E/agen-data aktivasi --url https://localhost:8445 --jenis Mesin --ca-server $E/rep/ca.crt
```

8. Run the agent in a new terminal tab (leave it running):

```bash
cd $AGEN && .venv/bin/python -m agen --rahasia $E/agen-rahasia --data $E/agen-data jalan
```

9. In another tab, the fake station machine feeds 20 cylinders, 4 of them afkir:

```bash
cd $AGEN && .venv/bin/python tools/stasiun_tiruan.py --url http://127.0.0.1:8470 --token-file $E/token-mesin --tabung 20 --afkir
```

10. Check the agent's status:

```bash
cd $AGEN && .venv/bin/python -m agen --rahasia $E/agen-rahasia --data $E/agen-data status
```

11. On the cloud open `/desk/retest-tabung` (Administrator), sort by newest.
12. Reload `/desk/bengkel`: the new PC is **Aktif**, "Lapor terakhir ..." and "Antrian 0" (no reload needed).
13. Network drop test: switch off nginx, feed 5 more cylinders, check the status, switch nginx on again:

```bash
$REPO/tools/nginx_lokal.sh turun
```

```bash
cd $AGEN && .venv/bin/python tools/stasiun_tiruan.py --url http://127.0.0.1:8470 --token-file $E/token-mesin --tabung 5 --seed 2
```

```bash
$REPO/tools/nginx_lokal.sh naik $E/rep --perangkat $E/per
```

**What you should see:**

- Step 7: `Aktivasi berhasil. Perangkat PL-xxxxx (Mesin), sertifikat berlaku sampai <tanggal>.`
- Step 9: each reading is answered `diterima`; no errors.
- Step 10: the PC name, the queue dropping to 0 within a few seconds, quarantine 0, the certificate expiry date, `Alarm: tidak ada`.
- Step 11: 20 new retests. Afkir cylinders 1 to 4 have status Afkir (reasons Bocor, Pengembangan, Tebal Plat, Berat), their trail cut off at the afkir station; the rest are Lulus.
- Step 13: while nginx is off the status shows the queue rising (5), no data lost. After nginx is on (wait up to ±5 minutes, backoff 1 second to 5 minutes) the queue returns to 0 and 5 retests appear. Note: a second `naik` is safe (the script deletes the old container first, then reinstalls with the same secret and certificates; the two-site test `GERBANG=nginx` also switches nginx off and on like this). This step 13 has never been run in full together with the agent.
- The agent refuses a second activation without `--ganti`: repeat step 7, and "Perangkat ini sudah diaktivasi (PL-...)" must appear.

The agent's automatic integration test (optional, needs two new codes and the same CA folder; the steps are in `$AGEN/README.md`, section "Tes"). It must end with `passed` without `skipped` because of a missing env.

---

## 5. SPBE data from spbe-gate to the cloud (bpt #44, spbe-gate #8)

A PC SPBE sends truck visits, vehicles, unloading, and so on to `bpt.spbe.kirim`. Sensitive data (face templates, photos, signatures, crew names, license numbers, agent representative names) must not go along.

### 5A. Fake PC SPBE (without spbe-gate)

**Account:** `Administrator` on the cloud. **spbe-gate `make dev` must be off.** The cloud config from 2B must still be installed.

**Steps:**

1. Create a test SPBE (MOR 3) and its PC key (the file must not exist yet):

```bash
cd $BENCH && bench --site cloud.localhost execute bpt.spbe.siapkan_uji --kwargs "{'kode': 'UJI-SPBE1', 'mor': 'MOR 3', 'keluar': '$E/spbe1'}"
```

2. Send 3 visits:

```bash
python3.14 $REPO/tools/spbe_tiruan.py --url http://127.0.0.1:8001 --host cloud.localhost --kunci $E/spbe1 --gerbang-file $E/per/gerbang_perangkat --n 3
```

3. Resend exactly what was just sent:

```bash
python3.14 $REPO/tools/spbe_tiruan.py --url http://127.0.0.1:8001 --host cloud.localhost --kunci $E/spbe1 --gerbang-file $E/per/gerbang_perangkat --n 3 --ulang
```

4. Send the extra "visit finished":

```bash
python3.14 $REPO/tools/spbe_tiruan.py --url http://127.0.0.1:8001 --host cloud.localhost --kunci $E/spbe1 --gerbang-file $E/per/gerbang_perangkat --n 3 --perbarui
```

5. Open on the cloud (Administrator): `/desk/kunjungan-spbe`, `/desk/perusahaan-spbe`, `/desk/kendaraan-spbe`.
6. Open `/desk/spbe`: the SPBE `UJI-SPBE1` is there, MOR 3.

**What you should see:**

- Step 2: `baru` is >0, no `tolak`, exit code 0.
- Step 3: all `sudah`, no duplicates.
- Step 4: the update is accepted (the visit status becomes Selesai) without `tolak`.
- Step 5: company names containing `&` and quotes show as they are, as text, with no broken formatting.
- Automatic test of the contract rules (all `ok`):

```bash
cd $BENCH && bench --site bpt.localhost execute bpt.spbe._check
```

```bash
cd $BENCH && bench --site bpt.localhost execute bpt.spbe._check_kirim
```

### 5B. The real spbe-gate (outbox, handover, dev sender)

**Account:** the spbe-gate web at `http://localhost:8010/` (use `localhost`, not 127.0.0.1). First login: code `SPV-001` with the PIN from `SUPERVISOR_PIN` (4 to 8 digits, your own choice; the spbe-gate seed has no officers). A supervisor may create companies, vehicles, and visits; a regular gate officer may not. `Administrator` on the cloud to see the results. spbe-gate on port 8011, the bench stays on 8001.

**Steps:**

1. Start spbe-gate with edge port 8011 (not 8001):

```bash
cd $GATE && SUPERVISOR_PIN=4321 make up EDGE_PROCESS_PORT=8011
```

2. Open `http://localhost:8010/`, log in as `SPV-001` with the PIN above (change `4321` as you like). Create some data: one company (`/perusahaan`), one vehicle (`/kendaraan`), one visit (through `/gate`).
3. Try typing a company name that contains `<` or `&`.
4. Look at the handover contents (without printing the token to the screen; the `-s` flag hides progress):

```bash
curl -s -H "Authorization: Bearer $(cat $GATE/.devdata/serah-token)" "http://127.0.0.1:8471/v1/outbox/events?limit=5"
```

5. Send to the cloud through the dev sender (a stand-in for the agent):

```bash
cd $GATE/edge && uv run python -m spbe_edge.sync.kirim_bpt --serah http://127.0.0.1:8471 --serah-token-file ../.devdata/serah-token --bpt http://127.0.0.1:8001 --host cloud.localhost --token-file $E/spbe1 --gerbang-file $E/per/gerbang_perangkat --sertifikat-file $E/spbe1.sertifikat --sekali
```

6. Run step 5 once more.
7. Open `/desk/kunjungan-spbe` on the cloud (Administrator).
8. Check the contents of `/desk/awak-spbe` and `/desk/dokumen-spbe`.
9. Switch off spbe-gate:

```bash
cd $GATE && make down
```

**What you should see:**

- Step 3: the spbe-gate web rejects those characters with an Indonesian message (the list of forbidden characters: `< > " ' & \``).
- Step 4: a list of events (JSON) without face data, photos, signatures, crew names, license numbers.
- Step 5: `baru=<n> sudah=0 tolak=0` (in the PR, 16 new). Exit code 0.
- Step 6: `baru=0 sudah=0 tolak=0` (already marked as sent, not sent again).
- Step 7: the visit from the spbe-gate web is in the SPBE `UJI-SPBE1`.
- Step 8: no column with crew names, license numbers, or photos.
- Note: the address `http://127.0.0.1:8001` in step 5 means the bench; spbe-gate is deliberately on 8011 so they do not clash. `make up` needs `make setup` to have been run once in spbe-gate (the face model, dependencies). The spbe-gate web always asks for login (the only public page is `/login`). Exactly which page creates a visit, and whether an event shows up in the outbox for every data type, I have not run; if step 4 is empty, create data in the web first and then repeat.

---

## 6. The Kunjungan Truk page per role (bpt #44)

A new page in Desk: pick one SPBE, see the latest 200 visits and its vehicles, live. It can be opened by System Manager, Pertamina, Pertamina MOR. BPT owners and operators do not have it.

**Spbe-gate `make dev` must be off** (live updates fail if 8001 is held by spbe-gate).

### 6A. Automatic

**Account:** the script creates its own session.

**Steps:**

```bash
cd $REPO/tools && node kendaraan_desk.mjs
```

**What you should see:** the last line is `kendaraan_desk: lulus`. If two live steps fail, it is almost certainly because 8001 is still held by spbe-gate.

### 6B. Manual on bpt.localhost

**Preparation** (fills 2 sample SPBEs; the rows stay, safe to repeat):

```bash
cd $BENCH && bench --site bpt.localhost execute bpt.spbe.isi_uji --kwargs "{'kode': 'SPBE-UJI1', 'mor': 'MOR 1'}"
```

```bash
cd $BENCH && bench --site bpt.localhost execute bpt.spbe.isi_uji --kwargs "{'kode': 'SPBE-UJI3', 'mor': 'MOR 3'}"
```

**Steps and accounts:**

1. Account `pertamina@contoh.test`:

```bash
$REPO/tools/masuk.sh pertamina@contoh.test
```

2. In Desk, click the **Kunjungan Truk** icon, or open `http://bpt.localhost:8001/desk/data-kendaraan`.
3. Pick `SPBE-UJI3`. Look at the visit table and the vehicle list.
4. Leave the page open, and in another terminal add a new visit:

```bash
cd $BENCH && bench --site bpt.localhost execute bpt.spbe.isi_uji --kwargs "{'kode': 'SPBE-UJI3', 'mor': 'MOR 3'}"
```

5. Look at the page (do not reload), wait at most 5 seconds.
6. Change the newest visit to finished:

```bash
cd $BENCH && bench --site bpt.localhost execute bpt.spbe.isi_uji --kwargs "{'kode': 'SPBE-UJI3', 'mor': 'MOR 3', 'perbarui': 1}"
```

7. Account `mor3@contoh.test` (private window):

```bash
$REPO/tools/masuk.sh mor3@contoh.test
```

8. Open Kunjungan Truk, look at the contents of the SPBE choice.
9. Account `pemilik@sumedang.test`:

```bash
$REPO/tools/masuk.sh pemilik@sumedang.test
```

10. Look for the Kunjungan Truk icon, then open `http://bpt.localhost:8001/desk/data-kendaraan`.
11. Repeat 9 and 10 for `operator@sumedang.test`.
12. Account `Administrator` (`masuk.sh Administrator`), open Kunjungan Truk.

**What you should see:**

| Account | Result |
| --- | --- |
| `pertamina` | All SPBEs are in the choice. Columns: Plat, Perusahaan, Jenis, Status (Di dalam / Selesai / Batal), Masuk, Keluar, Dokumen, Ditahan / Diizinkan |
| `pertamina`, step 5 | The new visit appears within 5 seconds without a reload |
| `pertamina`, step 6 | The status of the newest visit changes to **Selesai** within 5 seconds |
| `pertamina`, company name | A name with `&` and quotes shows as plain text |
| `mor3` | The choice has only MOR 3's SPBE (`SPBE-UJI3`), no `SPBE-UJI1` |
| `pemilik@sumedang.test` | No Kunjungan Truk icon. The direct URL goes back to the Desk home |
| `operator@sumedang.test` | Same: no icon, the URL goes back to the Desk home |
| `Administrator` | All SPBEs are there |

- No error dialog on any screen. If data fails to load, all that appears is a small text "Data belum bisa dimuat." on the page.
- If live does not work at all: check `lsof -nP -iTCP:8001 -sTCP:LISTEN` (must be the bench, not spbe-gate) and that the bench `socketio` is running.

### 6C. On the on-prem copy (optional, manual)

**Account:** no login needed for the automatic path. The manual path (Admin Pertamina on `onprem.localhost`, needs OTP and the test gate) follows `docs/panduan-tes-hybrid.md` (I did not check its contents in this guide).

Automatic path: the two-site test uses its own CA folder from `ca_dev.sh` (not `$E/rep`). Three commands, one at a time:

```bash
$REPO/tools/ca_dev.sh $E/dev
```

```bash
$REPO/tools/e2e_salinan.sh siapkan $E/dev
```

```bash
$REPO/tools/e2e_salinan.sh uji $E/dev
```

**What you should see:** twelve checks run in order (slow, several minutes per check; check 11 = SPBE data: the copy holds 3 finished visits from `UJI-E2E11`); the last line is `E2E LULUS: checks 1-13 passed`. To repeat only check 11 after one full pass: `MULAI=11 $REPO/tools/e2e_salinan.sh uji $E/dev`.

---

## 7. Hotfix: child rows do not leak to other BPTs (bpt #43)

Previously an operator or owner of another BPT could read the Jejak Proses Tabung and Tabung Dikirim rows of a different BPT if they guessed the name. Now child rows are judged through their parent, and the single-row read door is locked.

### 7A. Automatic

**Account:** no login needed. All on `bpt.localhost`, no extra migrate.

**Steps (one at a time):**

```bash
cd $BENCH && bench --site bpt.localhost execute bpt.peran._check
```

```bash
cd $BENCH && bench --site bpt.localhost execute bpt.blokir._check
```

```bash
cd $BENCH && bench --site bpt.localhost execute bpt.utils._check
```

```bash
cd $BENCH && bench --site bpt.localhost execute bpt.asisten._check
```

```bash
cd $BENCH && bench --site bpt.localhost execute bpt.pengiriman._check
```

```bash
cd $BENCH && bench --site bpt.localhost execute bpt.cetak._check
```

```bash
cd $BENCH && bench --site bpt.localhost execute bpt.replikasi.log._check
```

**What you should see:** all finish without `Traceback` or `AssertionError` (`asisten` prints `asisten ok`, `cetak` prints `cetak ok`). `asisten._check` and `cetak._check` fail if Pango is missing (`brew install pango`), that is not a code bug.

### 7B. Manual: try to peek at another BPT's data

**Account:** `operator@mebidangro.test` (another BPT) as the intruder; `operator@sumedang.test` and `pemilik@sumedang.test` as comparisons. **Spbe-gate may be running** for this section as long as `bpt.localhost:8001` really answers the bench.

**Steps:**

1. Find the name of the SMD Plant Floor:

```bash
cd $BENCH && bench --site bpt.localhost execute frappe.get_all --kwargs "{'doctype': 'Plant Floor', 'fields': ['name', 'bpt_kode']}"
```

2. Take one SMD Retest Tabung (replace `<nama SMD>` with the name from step 1):

```bash
cd $BENCH && bench --site bpt.localhost execute frappe.db.get_value --args "['Retest Tabung', {'plant_floor': '<nama SMD>'}, 'name']"
```

3. Find the name of one trail row of that retest (replace `<RTB>` with the name from step 2). In the sample data the name is `<RTB>-<2-digit step number>`, for example `<RTB>-01`, but rows from machines or Desk have random names, so just ask the database:

```bash
cd $BENCH && bench --site bpt.localhost execute frappe.db.get_value --args "['Jejak Proses Tabung', {'parent': '<RTB>'}, 'name']"
```

4. Log in as the intruder:

```bash
$REPO/tools/masuk.sh operator@mebidangro.test
```

5. In the same browser open (replace `<nama jejak>`):
   `http://bpt.localhost:8001/api/resource/Jejak%20Proses%20Tabung/<nama jejak>`
6. Also open:
   `http://bpt.localhost:8001/api/method/frappe.client.get?doctype=Jejak%20Proses%20Tabung&name=<nama jejak>`
7. Log in as `operator@sumedang.test` (private window), open one SMD Retest Tabung in Desk (`/desk/retest-tabung`).
8. Log in as `pemilik@sumedang.test`, open one SMD Surat Jalan (Delivery Note) and print its PDF.

**What you should see:**

- Steps 5 and 6: refused (403 or "Tidak diizinkan"; a Desk route goes back to the Desk home), no trail data on screen.
- Step 7: the Retest Tabung form opens normally, the Jejak Proses table holds its steps.
- Step 8: the Surat Jalan PDF prints normally.
- Pertamina comparison: `pertamina@contoh.test` opens any SMD retest and its trail shows (this role reads all BPTs).
- I did not confirm the exact form of the refusal message; what is tested is that the data does not appear.

---

## 8. Load test tool (agen-lokasi #3)

**Partly not applicable since v0.0.33:** the `mesin.kirim` part of this tool is refused by the cloud (that path was removed). The results below
are the v0.0.32 history; rerun after agen-lokasi catches up.

Simulates many PCs (formerly PC Mesin) and PC SPBEs sending data, then computes the speed (p50, p95, p99) and the number of rejections. Not a full-scale load test (600 + 600 PCs need a staging server).

### 8A. Unit tests

**Account:** no login needed.

```bash
cd $AGEN && .venv/bin/python -m pytest -q tests/test_uji_beban.py
```

**What you should see:** all `passed`.

### 8B. Smoke test against the local cloud

**Account:** no login needed. **Spbe-gate `make dev` must be off.** Needs an active PC BPT (`$E/pc2` from section 3, not yet revoked) and a fake PC SPBE (`$E/spbe1` from 5A). The cloud config from 2B is still installed.

**Steps:**

```bash
cd $AGEN && .venv/bin/python tools/uji_beban.py --url http://127.0.0.1:8001 --host cloud.localhost --gerbang-file $E/per/gerbang_perangkat --mesin $E/pc2 --spbe $E/spbe1 --detik 60 --jeda-mesin 5 --isi-mesin 2 --jeda-spbe 5 --isi-spbe 4
```

**What you should see:**

- A per-method table (`bpt.mesin.kirim`, `bpt.spbe.kirim`, `bpt.perangkat.lapor`) with the columns Panggilan, p50, p95, p99, Maks, Item, Bentrok, Tolak, Sibuk, HTTP galat, then a table of counts per answer code (`baru`, `ok`, ...).
- The last line: `Target (p95 kirim < 500 ms, bentrok <= 0.1 %, tolak dan sibuk <= 1 %, tanpa HTTP galat): LULUS`. If `TIDAK LULUS`, the exit code is 1 and the table shows the cause.
- Secrets do not appear on screen: tokens, keys, certificates, data contents are never printed. If any is visible, that is a bug.
- An example result from the PR (3 Mesin + 2 SPBE, 120 seconds): `mesin.kirim` p95 378 ms, `spbe.kirim` p95 112 ms.
- The test retests (`BBN...`) stay on the dev cloud, that is normal.

---

## 9. Lokasi-lanjutan (bpt v0.0.32)

What is in this PR: bulk test PCs for the load test, the PC alarm summary, per-day partitioning of SPBE event data in reconciliation, and a new `created_at` rule in `spbe.kirim`. **Spbe-gate `make dev` must be off** throughout this section.

If a bench command fails with `QueueOverloaded`: the bench's work queue is full (usually leftovers from an earlier PC or SPBE test cleanup). Wait a few minutes until it goes down, then repeat.

### 9A. Bulk PCs, load test, alarm summary

Test PCs are created all at once with a single bench command (without HTTP activation), then agen-lokasi's load test tool uses them. Only for the dev bench (`cloud.localhost`). PC BPTs are only installed at active sample BPTs.

**Account:** no login needed for steps 1 to 6. Steps 7 and 8: `Administrator` at `http://cloud.localhost:8001` (the bell). Step 5 uses the laptop's LAN IP, so the bench must listen on all addresses (the default of `make dev`).

**Steps:**

1. Clean up leftovers of the tests of sections 2 to 8 so the cloud config can be prepared again (safe to repeat, fine if it is already clean):

```bash
cd $BENCH && bench --site cloud.localhost execute bpt.perangkat._uji_bersihkan --args "['$E/per']"
```

2. Prepare the cloud config again (then **wait 1 minute**: the server caches config for up to 60 seconds, and before that all calls are answered 403):

```bash
cd $BENCH && bench --site cloud.localhost execute bpt.perangkat._uji_siapkan --args "['$E/per']"
```

3. Create 70 PC BPTs and 30 PC SPBEs. The destination folder must be **new** and outside `sites/`:

```bash
cd $BENCH && bench --site cloud.localhost execute bpt.perangkat._uji_massal --args "[70, 30, '$E/massal']"
```

4. Find the laptop's LAN IP and save it:

```bash
ipconfig getifaddr en0
```

```bash
export IP=<IP dari perintah di atas>
```

5. Wait about 1 minute after step 2, then run the 5-minute load test:

```bash
cd $AGEN && .venv/bin/python tools/uji_beban.py --url http://$IP:8001 --host cloud.localhost --gerbang-file $E/per/gerbang_perangkat --massal $E/massal --detik 300
```

6. When the load test finishes, **do not clean up yet**. Wait 6 minutes (the test PCs stop reporting, so they count as silent), then trigger the alarm:

```bash
cd $BENCH && bench --site cloud.localhost execute bpt.perangkat.alarm
```

7. Open the Administrator's bell at `http://cloud.localhost:8001`.
8. Trigger the alarm once more, check the bell again:

```bash
cd $BENCH && bench --site cloud.localhost execute bpt.perangkat.alarm
```

9. Clean up the test PCs, the test SPBEs and the cloud config:

```bash
cd $BENCH && bench --site cloud.localhost execute bpt.perangkat._uji_bersihkan --args "['$E/per']"
```

10. Delete the bulk PC folder by hand (it holds the tokens and keys of 100 PCs; `_uji_bersihkan` does not delete it):

```bash
rm -rf $E/massal
```

11. Automatic test of the alarm summary:

```bash
cd $BENCH && bench --site bpt.localhost execute bpt.perangkat._check_umur
```

12. Automatic test of the bulk helper (temporary folder, returns to the original by itself):

```bash
cd $BENCH && bench --site bpt.localhost execute bpt.perangkat._check_massal
```

**What you should see:**

- Step 3: `{'bpt': 70, 'spbe': 30, 'keluar': '.../massal'}` (takes a few seconds). The folder `$E/massal` contains `bpt-001` ... `bpt-070` and `spbe-001` ... `spbe-030`, each folder with six files (`token`, `sertifikat.pem`, `kunci.pem`, `klien.pem`, `rantai.pem`, `nama`), all `-rw-------`.
- Step 5: a per-method table, then the last line `Target (...): LULUS`. If `TIDAK LULUS` with many 403s in the first minute, the config has not been read by the server yet: repeat from step 5 after waiting another minute.
- Steps 6 and 7: **one** notification (not a hundred) that reads like `100 PC bermasalah: lapor-basi 100. PL-xxxxx, PL-xxxxx, ... (+90 lainnya)`. The number can differ slightly if other PCs are also silent. Its contents are a count per reason, then the first 10 names. If clicked, the notification opens the list of Aktif PCs (`/desk/perangkat-lokasi?status=Aktif`), not a single PC row. Up to 20 problem PCs are still one notification per PC; above that it becomes one summary.
- Step 8: no new notification (one per PC per hour), the command prints nothing.
- Step 9: `bersih: 100 PC dihapus, 30 SPBE dihapus, konfig dipulihkan`.
- Steps 11 and 12: finish without `Traceback` or `AssertionError` (print `ok`).

### 9B. Per-day reconciliation for SPBE data

SPBE Kunjungan, Transaksi and Override are now compared copy against cloud per SPBE and per day (from the PC's `created_at`), not per bucket. The old and new keys do not match, so the cloud and the copy must both be this version (migrate was already run in section 0 for all three sites; the date indexes were created along with it).

**Account:** no login needed. Check 11 uses the folder `$E/dev` from 6C (if it does not exist yet, do `ca_dev.sh` and `siapkan` in 6C first).

**Steps (one at a time):**

```bash
cd $BENCH && bench --site bpt.localhost execute bpt.replikasi.cocok._check
```

```bash
cd $BENCH && bench --site bpt.localhost execute bpt.replikasi.cocok._check_salinan
```

```bash
MULAI=11 $REPO/tools/e2e_salinan.sh uji $E/dev
```

**What you should see:** the first two `_check`s finish without `Traceback` or `AssertionError` (print `ok`). Check 11 passes: the copy holds 3 finished visits from `UJI-E2E11` and `cocokkan` today repairs 0 rows, the last line `E2E LULUS`. Check 11 creates one test PC SPBE account. If 9A has just created 100 accounts, Frappe refuses new accounts with "Throttled" (the limit is in 9D), so run 9B before 9A, or wait about an hour.

### 9C. The `created_at` rule in `spbe.kirim`

The new rule: a `created_at` more than 5 minutes ahead of the cloud clock is answered `waktu-depan` (temporary, the PC tries again later). For visits, transactions and overrides: a `created_at` more than 5 minutes after `updated_at`, or older than 10 years, is answered `created_at-rentang` (permanent, this row will never be accepted).

**Account:** no login needed.

**Steps:**

```bash
cd $BENCH && bench --site bpt.localhost execute bpt.spbe._check_kirim
```

**What you should see:** it finishes without `Traceback` or `AssertionError`. This test already covers both codes above for visits, transactions, overrides, and master data (master data has no lower bound).

### 9D. Known limit: about 60 activations per hour

Frappe limits the creation of new accounts (`throttle_user_limit`, 60 per hour per site). A real PC activation creates one account per PC, so the 61st PC in one hour fails with "Gagal memproses. Coba lagi." (the code stays valid, try again an hour later). The bulk helper in 9A bypasses this limit only inside its own process, which is why 100 PCs can be created at once. This is a recorded limit, not a test: for a 600-site rollout, raise `throttle_user_limit` in the cloud site config on rollout day or spread the days (`docs/deploy-prep.md`).

---

## 10. Cleanup (required at the end)

**Steps:**

1. Delete the test PCs, test SPBEs, and restore the cloud config:

```bash
cd $BENCH && bench --site cloud.localhost execute bpt.perangkat._uji_bersihkan --args "['$E/per']"
```

2. Switch off the test nginx (safe even if it is already off):

```bash
$REPO/tools/nginx_lokal.sh turun
```

3. Switch off spbe-gate if it is still running:

```bash
cd $GATE && make down
```

4. Delete the test secret files (codes, tokens, PC keys):

```bash
rm -rf ~/bpt-e2e-lanjutan
```

5. Check that the cloud config is not left filled in (must be `UNSET` or your original value):

```bash
cd $BENCH && bench --site cloud.localhost execute frappe.conf.get --args "['bpt_perangkat_gerbang', 'UNSET']"
```

**What you should see:** step 1 prints something like `bersih: N PC dihapus, N SPBE dihapus, konfig dipulihkan`. Step 5 prints `UNSET`. The fake retests, the test SPBE visits on `bpt.localhost`, and the sample SPBE stay (on purpose). Section 9A already cleaned up its own test PCs, so here this command may print `0 PC dihapus`; that is normal. PCs created through the "Tambah PC" button on the Bengkel page (section 2B) are not deleted because they are not in the script's list; they remain with status Dicabut on `cloud.localhost`, safe to leave.

---

## Final checklist

Fill in the Hasil column: lulus / gagal (note the message) / dilewati (reason).

| No | Test | Section | Needs spbe-gate off | Result |
| --- | --- | --- | --- | --- |
| 1 | `v0.0.33` (or newer) visible on /login | 0 | no | |
| 2 | `uji_ca_perangkat: lulus` | 1A | no | |
| 3 | `render.py periksa` passes | 1A | no | |
| 4 | `perangkat_gerbang._check` and `sumber._check_gerbang` | 1A | no | |
| 5 | `uji_gerbang_perangkat: semua lulus`, curl 403 and 404 | 1B | no | |
| 6 | `uji_perangkat: semua lulus` | 2A | yes | |
| 7 | Tambah PC: the code appears once, status Menunggu aktivasi | 2B | yes | |
| 8 | Activation: Aktif, lapor shows | 2B | yes | |
| 9 | A used code is refused (403) | 2B | yes | |
| 10 | Cabut: Dicabut, lapor refused | 2B | yes | |
| 11 | No "Tambah Mesin" or "Ganti kunci" | 2B | yes | |
| 12 | `lapor-basi` alarm in the bell, not repeated within an hour | 3 | yes | |
| 13 | `_check_umur` passes | 3 | no | |
| 14 | agen-lokasi pytest passes | 4A | no | |
| 15 | Agent: activation, queue 0, 20 retests (4 afkir) reach the cloud | 4B | yes | |
| 16 | Agent: network drop, no data lost, queue drained | 4B | yes | |
| 17 | `spbe_tiruan`: baru, resend `sudah`, perbarui | 5A | yes | |
| 18 | `spbe._check` and `_check_kirim` | 5A | no | |
| 19 | spbe-gate: forbidden characters refused | 5B | no (port 8011) | |
| 20 | spbe-gate to the cloud: `baru=n sudah=0 tolak=0`, repeat `0/0` | 5B | no (port 8011) | |
| 21 | Sensitive data (face, photo, signature, crew names, license) not on the cloud | 5B | no (port 8011) | |
| 22 | `kendaraan_desk: lulus` | 6A | yes | |
| 23 | Pertamina: all SPBEs, live in 5 seconds, "Selesai" | 6B | yes | |
| 24 | mor3: only MOR 3's SPBE | 6B | yes | |
| 25 | Owner and operator: no icon, the URL goes back to the Desk home | 6B | yes | |
| 26 | On-prem copy: Kunjungan Truk filled (optional) | 6C | yes | |
| 27 | The seven hotfix `_check`s pass | 7A | no | |
| 28 | An operator of another BPT cannot read SMD's Jejak | 7B | no | |
| 29 | The SMD retest form and Surat Jalan PDF stay normal | 7B | no | |
| 30 | `uji_beban`: passes, p95 under 500 ms | 8B | yes | |
| 31 | `v0.0.32`: `_uji_massal` 70+30 PCs, `uji_beban` LULUS through `--massal` | 9A | yes | |
| 32 | Alarm: one "N PC bermasalah" summary in the bell, not one per PC | 9A | yes | |
| 33 | `_check_umur` and `_check_massal` pass | 9A | no | |
| 34 | `cocok._check`, `cocok._check_salinan` and e2e check 11 pass | 9B | yes | |
| 35 | `spbe._check_kirim` passes (`waktu-depan`, `created_at-rentang`) | 9C | no | |
| 36 | `_uji_bersihkan`: config restored (`UNSET`) | 10 | no | |
