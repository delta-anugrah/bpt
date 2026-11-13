# Demo: 4 BPT per MOR and a fake machine (Implementation Plan)

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** For the client demo on demo-bpt.smagri.id: every MOR has 4 sample BPTs with their own records (not only map
copies of Sumedang), and today's data visibly grows during the demo through a fake machine. Fast: the new BPTs are
added on top of today's data (~1 h), no full refresh.

**Architecture:** (1) 24 more entries in `setup.SITUS`; the existing seed (`_seed_situs`, `seed_panjang.py`) builds
them, and MOR 3's three take names from `bpt/terdaftar.json`, so they replace their map copies by name fold
(`peta.js` `lipat`, `alokasi.sinkron`). (2) A droplet script runs `tools/mesin_tiruan.py` against the backend inside
the stack (the public vhost 404s `bpt.mesin.kirim`, `deploy/nginx/bpt-utama.conf.in:33`).

**Change (Abel 2026-11-09 16:07, "switch dari Administrator … yang proper"):** Task 2's droplet script was replaced by
a Desk switch, Single DocType **Mesin Demo** (`bpt/mesin_demo.py`): a cron job stores the retests through
`mesin.periksa_retest`/`mesin._simpan` inside the site, 4 bursts a minute, auto-off after `durasi_jam`. No
`mesin-demo.sh`, no machine account, no `bpt_mesin` config. The retest builder moved to `bpt/tiruan.py`. The refresh
guard (Task 2 step 1) stays. Superseded 2026-11-09/10 (PR #35-#37): retests go one by one over 56 s, not in 4 bursts,
and Durasi (30/60/120/180 min or Custom 10-720) replaced `durasi_jam`; CLAUDE.md App map has the current rules.

**Tech Stack:** Frappe/ERPNext app `bpt` (Python 3.14), `asisten.bundle.js`, bash on the droplet (`docker compose`).

**Spec:** this conversation, Abel 2026-11-09 15:33-15:37 (client "Nf": "data dummynya km banyakin aja jadi tiap bpt
beda", "buatin dummynya dlu deh buat mesin"). Decisions: 4 BPT per MOR, fake machine on one MOR 3 BPT at 20 retests a
minute, no 2.5 h refresh now; voice lag left to the other session; one PR.

## Global Constraints

- Indonesian UI text, no `__()`; English comments; tabs; ruff line 110 (`.claude/rules/code-style.md`).
- Bump `bpt/__init__.py` `__version__` one patch in this PR (memory `versi-di-pr-fitur`).
- No sample value with `<` or `>` (`setup._check_seed`).
- Demo droplet is the sawit team's production server: every long container runs with `--rm`, and after any
  `docker compose up -d` run `docker compose rm -f configurator` (memory `deploy-demo-smagri`).
- Machine path stays off the internet: no nginx change; `bpt_mesin` back to 0 after the demo.
- Shell rule for subagents: one simple command per Bash call, no `$(...)`, loops or subshells; Read/Grep for files.

## Review Focus

1. Pertamina with 32 BPTs: Dasbor Proses' per-BPT charts and Rekap Harian must stay readable (labels not cut) — Task 1 step 6.
2. The Asisten's `ringkasan_bpt` without a plant now ranks 32 BPTs: answer time and tokens must not grow past the
   current ~7 s — measured in Task 1 step 7.
3. A refresh that crosses midnight leaves early BPTs a day behind (seen 2026-11-09 on SMD): `refresh-demo.sh` must
   refuse to start after 20:00 — Task 2 step 1.
4. The fake machine's retests use `waktu_baca` now; after `mati` and the next refresh none may remain (`TIRUAN`
   rows are gone with the restore) — Task 2 step 4.
5. The add-on seed runs while the demo is open: the twin and lists must keep answering (no full restore, RAM guard
   as in `refresh-demo.sh`) — Task 3 step 3.

---

### Task 1: 24 more sample BPTs

**Files:**
- Modify: `bpt/setup.py:25-35` (`SITUS`), `bpt/setup.py:817` (`_check_seed`)
- Modify: `deploy/droplet/README.md` (refresh duration), `CLAUDE.md` (App map "Sites and stations": 32 BPTs, 4 per MOR)

**Interfaces:**
- Produces: `setup.SITUS` with 32 `_S(...)` entries; nothing else changes shape.

- [ ] **Step 1: Add the assertions to `_check_seed` (they run before any DB read)**

```python
kode = [s["kode"] for s in SITUS]
assert len(set(kode)) == len(kode) == 32, "SITUS codes must be 32 and unique"
assert len({s["company"].upper() for s in SITUS}) == 32, "SITUS companies must be unique"
assert all(sum(s["mor"] == m for s in SITUS) == 4 for m in range(1, 9)), "4 BPTs per MOR"
daftar = {bengkel.lipat_nama(t["nama"]) for t in alokasi.terdaftar()}
assert sum(bengkel.lipat_nama(s["pf"]) in daftar for s in SITUS) == 3, "MOR 3's new BPTs come from terdaftar.json"
assert all(0.2 <= s["bagian"] <= 1 for s in SITUS)
assert all(s["mor"] == 3 or not s["pf"].isupper() for s in SITUS), "invented names are not upper case"
```

- [ ] **Step 2: Run it, expect FAIL** `bench --site bpt.localhost execute bpt.setup._check_seed` → "SITUS codes must be 32".

- [ ] **Step 3: Add the 24 entries** after the 8 existing (keep those unchanged, owners/operators none). `seed` 40-63 in
  order, `bagian` cycling 0.20, 0.25, 0.30 (small bengkel: 24 x 0.25 = 6 units against the 8's 7.2, so the
  add-on seed takes ~1 h at the measured ~11 min per unit; Abel 2026-11-09 "butuh cepet").

| MOR | pf / company | kode | kota | wilayah | lintang, bujur |
|---|---|---|---|---|---|
| 1 | PT Serambi Gas Aceh | SRB | Kab. Aceh Besar | Aceh | 5.45, 95.48 |
| 1 | PT Lancang Kuning Gas | LKG | Kab. Kampar | Riau | 0.33, 101.15 |
| 1 | PT Ranah Minang Gas | RMG | Kab. Padang Pariaman | Sumatera Barat | -0.62, 100.25 |
| 2 | PT Batanghari Gas | BHG | Kab. Muaro Jambi | Jambi | -1.60, 103.70 |
| 2 | PT Sang Bumi Gas | SBG | Kab. Lampung Selatan | Lampung | -5.55, 105.35 |
| 2 | PT Rafflesia Gas | RFG | Kab. Bengkulu Tengah | Bengkulu | -3.75, 102.40 |
| 3 | PT BUDI GAS UTAMA | BGU | Kab. Bandung | Jawa Barat | -7.009956, 107.721371 |
| 3 | PT ADHI PETROGAS SARANA | APS | Kab. Bogor | Jawa Barat | -6.509142, 106.855803 |
| 3 | PT ANDALAS KRISNA UTAMA | AKU | Kab. Bekasi | Jawa Barat | -6.280812, 107.126316 |
| 4 | PT Merapi Gas | MRP | Kab. Sleman | DI Yogyakarta | -7.72, 110.36 |
| 4 | PT Pekalongan Raya Gas | PKR | Kab. Pekalongan | Jawa Tengah | -6.95, 109.65 |
| 4 | PT Banyumas Gas | BYM | Kab. Banyumas | Jawa Tengah | -7.45, 109.20 |
| 5 | PT Brantas Gas | BRT | Kab. Malang | Jawa Timur | -8.05, 112.65 |
| 5 | PT Dewata Gas | DWT | Kab. Badung | Bali | -8.60, 115.18 |
| 5 | PT Rinjani Gas | RNJ | Kab. Lombok Barat | Nusa Tenggara Barat | -8.65, 116.15 |
| 6 | PT Barito Gas | BRO | Kab. Banjar | Kalimantan Selatan | -3.35, 114.80 |
| 6 | PT Kapuas Gas | KPS | Kab. Kubu Raya | Kalimantan Barat | -0.10, 109.40 |
| 6 | PT Kahayan Gas | KHY | Kab. Pulang Pisau | Kalimantan Tengah | -2.75, 114.10 |
| 7 | PT Minahasa Gas | MNH | Kab. Minahasa Utara | Sulawesi Utara | 1.45, 124.95 |
| 7 | PT Palu Lore Gas | PLG | Kab. Sigi | Sulawesi Tengah | -1.00, 119.90 |
| 7 | PT Kendari Bahari Gas | KDB | Kab. Konawe Selatan | Sulawesi Tenggara | -4.10, 122.45 |
| 8 | PT Cenderawasih Gas | CDW | Kab. Jayapura | Papua | -2.58, 140.50 |
| 8 | PT Halmahera Gas | HLM | Kota Ternate | Maluku Utara | 0.80, 127.38 |
| 8 | PT Sorong Raya Gas | SRG | Kab. Sorong | Papua Barat Daya | -0.88, 131.30 |

  MOR 3's names are copied exactly as in `terdaftar.json` (upper case): the fold match makes their Alokasi row and
  map pin the same BPT. Note for Abel in the PR: these are real registered companies with invented figures, as the
  map copies already are (Jesse 2026-10-22, "no mark").

- [ ] **Step 4: Run `_check_seed` again, expect PASS** (the DB part still sees only the 8 seeded BPTs until step 5).

- [ ] **Step 5: Seed locally** `bench --site bpt.localhost execute bpt.setup.seed_demo` (7 days), then
  `_check_seed`, `peran._check`, `alokasi._check_mode`, `utils._check`, `blokir._check`: all pass. Expected:
  32 Plant Floors with `bpt_kode`; `select count(*) from tabAlokasi Tabung where plant_floor in (BGU/APS/AKU names)` = 3
  and no second row with the same folded name.

- [ ] **Step 6: Look at it** (`tools/masuk.sh pertamina@contoh.test`, Playwright): the map shows 4 pins in every MOR,
  MOR 3's three new pins replace their glass copies, entering BGU shows its own figures; Dasbor Proses and Rekap
  Harian with no BPT filter: per-BPT charts readable (Review Focus 1; if labels are cut, raise the chart height in
  `dasbor.py` for > 10 BPTs, nothing else).

- [ ] **Step 7: Asisten timing** (Review Focus 2): ask "ringkasan semua BPT kemarin" and "BPT mana yang paling banyak
  afkir minggu ini" as pertamina, three runs each; read `detik` from `logs/bpt.asisten.log`. Over 9 s: cap
  `ringkasan_bpt`'s no-plant list at the top 10 plus a total line; otherwise leave it.

- [ ] **Step 8: Docs + commit**

```bash
git add bpt/setup.py CLAUDE.md deploy/droplet/README.md
git commit -m "feat(seed): 4 sample BPTs per MOR, MOR 3's from the registered list"
```

### Task 2: refresh guard and the fake machine on the droplet

**Files:**
- Modify: `deploy/droplet/refresh-demo.sh` (time guard)
- Create: `deploy/droplet/mesin-demo.sh` (`nyala` / `mati` / `status`)
- Modify: `deploy/droplet/README.md` (section "Mesin tiruan saat demo"), `.claude/rules/tools.md` (one line)

**Interfaces:**
- Consumes: `bpt.mesin.buat_mesin(plant_floor, nama, keluar)` (bench only), `tools/mesin_tiruan.py` flags
  `--url --host --kunci --gerbang-file --n --terus --jeda --seed`.
- Produces: `./mesin-demo.sh nyala [plant_floor]` (default `PT Sumedang Indah`), `./mesin-demo.sh mati`, `status`.

- [ ] **Step 1: Guard** at the top of `refresh-demo.sh`: refuse (exit 2, message "Mulai sebelum 20:00 supaya semua
  BPT berakhir di hari yang sama.") when the hour is 20-23, unless `PAKSA=1`. Test: `PAKSA= bash -n` plus a run with
  `date` faked via `JAM=21 ./refresh-demo.sh 1` (the guard reads `${JAM:-$(date +%H)}`) prints the refusal and exits 2.

- [ ] **Step 2: `mesin-demo.sh nyala`**, idempotent, run as `deploy` in `~/bpt`:
  1. secret file `mesin/gerbang` (0600, `openssl rand -hex 24`) if missing;
  2. `bench --site $SITE set-config bpt_mesin 1` and `set-config bpt_mesin_gerbang <secret>` (read from the file inside
     the container, never on argv of the host: pass the file through a `-v` mount and `bash -c 'K=$(cat /m/gerbang) …'`);
  3. machine account if `mesin/mesin.key` is missing: `bench --site $SITE execute bpt.mesin.buat_mesin --kwargs
     "{'plant_floor': '<pf>', 'nama': 'demo', 'keluar': '/m/mesin.key'}"`;
  4. `docker compose run -d --rm --name bpt-mesin -v $PWD/mesin:/m -v $PWD:/out tools python3 /out/mesin_tiruan.py
     --url http://frontend:8080 --host $SITE --kunci /m/mesin.key --gerbang-file /m/gerbang --n 5 --terus --jeda 15
     --seed <epoch day>` (20 retests a minute, so BPT Live's counter visibly moves, Abel 2026-11-09; ~1,200 an hour,
     under `BATAS_HARIAN` 4000 for a 3-hour demo; `N` and `JEDA` env override; check the frontend service name and
     port in `deploy/droplet/docker-compose.yml` first).
  `mati`: `docker stop bpt-mesin`, `set-config bpt_mesin 0`. `status`: container state plus the last 5 lines of
  `docker logs bpt-mesin`. Copy `tools/mesin_tiruan.py` beside it at deploy time (README).

- [ ] **Step 3: Local dry run** against the Docker stack (`make up`, `http://bpt-docker.localhost:8090`) with
  `SITE=bpt-docker.localhost`: `nyala` → after 2 minutes `docker logs bpt-mesin` shows `baru 3` twice, BPT Live of
  SMD shows today's tabung count rising every 15 s without reload; `mati` → container gone, `bpt_mesin` 0.

- [ ] **Step 4: Cleanup check** (Review Focus 4): README states the `TIRUAN` rows disappear at the next
  `refresh-demo.sh` (it restores `dasar/`), and `mati` keeps them for the rest of the day on purpose.

- [ ] **Step 5: Commit**

```bash
git add deploy/droplet/refresh-demo.sh deploy/droplet/mesin-demo.sh deploy/droplet/README.md .claude/rules/tools.md
git commit -m "feat(demo): fake machine script for the droplet, refresh refuses to cross midnight"
```

### Task 3: release, add the 24 BPTs without a full refresh

Voice lag (text first, MP3 ~7 s later: demo log 2026-11-09 08:12:49 → 08:12:56) is another session's work: out of
this plan.

- [ ] Bump `__version__` one patch; `docs-sync` agent on the branch, `leak-hunter` on `setup.py`, `/run-checks`; PR
  (assignee marcoabelz, reviewer supportusahaai), merge after Abel's approval, tag `v` + `__version__`.
- [ ] On the droplet (README "New version"): backup `.env` and DB, new image, migrate, copy `seed_panjang.py`,
  `refresh-demo.sh`, `mesin-demo.sh`, `tools/mesin_tiruan.py`.
- [ ] **Add-on seed, no restore, demo stays up** (Abel 2026-11-09 "butuh cepet"): `_seed_situs` skips a BPT that has
  retests, so `docker compose run --rm -T -v $PWD:/out tools bash -c "cd sites && ../env/bin/python
  /out/seed_panjang.py 30"` seeds only the 24 new ones (~1 h, RAM watched as in `refresh-demo.sh`), then
  `clear-cache`. Check: 32 Plant Floors, every new BPT's `max(tanggal)` today, sawit apps 200/200/307. Note it in
  README as "Tambah BPT tanpa refresh".
- [ ] **H-1 of the demo**: the full `./refresh-demo.sh 30` (~2.5 h) unattended by a one-off cron at 01:00, so it
  ends the same day; Abel sets the date. Day of the demo: `./mesin-demo.sh nyala` before, `mati` after.
