---
name: run-checks
description: Runs the bpt self-checks and browser tests that cover what changed (RBS rules, pasang, peran, blokir, replikasi, replikasi.skema, replikasi.simpan, replikasi.periksa, replikasi.arsip, replikasi.cocok, replikasi.salinan, alokasi, spk, replikasi.log, replikasi.sumber, replikasi.auth, mesin, mesin_demo, kamera, bengkel, pengguna, cetak, pengiriman, utils, asisten, suara, versi, tembolok, seed trails, twintest, petatest, asistentest, the Desk crawls, make setup/up/akun/api-key/dev) and reports each result with its output. Use before saying a change is done, after a migrate or seed, or when asked to test or verify the app.
argument-hint: "[changed | all | <area>]"
---

# Run the checks

Pick the checks from what changed, run them, report what they printed. A check you could not run is "not run",
with the reason, never "passed".

## 1. Where things are

From the repo root:

```bash
BENCH="${BPT_BENCH:-$HOME/Desktop/bpt-bench}"
test -d "$BENCH/sites/bpt.localhost" && echo "bench: $BENCH" || echo "no bench at $BENCH"
curl -s -o /dev/null -w "desk: %{http_code}\n" -H "Host: bpt.localhost" http://127.0.0.1:8001/api/method/ping
git status --porcelain; git diff --name-only HEAD
```

- No bench: say so, run only what needs none (RBS, and the built-bundle tests if `bpt/public/dist` exists), and
  point to `/setup-bench`.
- Desk not answering 200: the Desk tests can't run. `bench start` is the developer's, in their own terminal (`make
  dev` from the repo); ask them to start it, unless they have said you may: then run `make dev` from the repo as a
  background command (it stops only that bench's `bench start` processes, never a bench command or check running
  meanwhile; `tools/lokal.sh sisa` lists them first) and restart it
  the same way after a `hooks.py` change. Never create or edit a `.py` file under `bpt/` while a Desk test runs: the
  dev server reloads on a new file too, and the crawl fails with "server restarted mid-run".
- The Desk tests also need the tools' machine paths (playwright-core's Chromium, `~/Desktop/bpt-bench`): see
  `.claude/rules/tools.md`. If they are missing, those tests are "not run".

## 2. Choose

`$ARGUMENTS`: `all` runs every row; an area name runs its row; empty or `changed` picks the rows that match the
changed files.

| Changed | Run |
|---|---|
| `bpt/rbs.py` | RBS |
| `bpt/peran.py`, `bpt/api.py`, `bpt/hooks.py`, `setup._siapkan_perusahaan`, `setup._isi_kunci`, a whitelisted method, permissions in DocType JSON | `peran`, `blokir`, `replikasi.kunci`, `replikasi.auth`, `mesin`, `replikasi.akun`, `replikasi.akun._check_admin`, `replikasi.akun_pemilik`, `peta_desk`, `petatest` (`api.py`: `peta`'s fields, also `alokasi._check_otomasi`); `bpt/hooks.py` also `replikasi.log`, `alokasi._check_mode`, `versi` (it fails when the cached hooks lack `update_website_context`), `tembolok` (it fails when the hook isn't loaded) and `replikasi.sumber._check_gerbang` (it fails when the cached hooks lack layer 0), `mesin_demo` (cron and `SIDEBAR_ADMIN`), `kamera` (the File list hook) |
| `bpt/blokir.py`, `blokir.bundle.js`, sidebars, workspaces, desktop icons, `setup.py` lists | `blokir`, `desk_crawl`, `peran`; `blokir.py` also `mesin`, `bengkel` (the Pengguna pages per mode and role) and `replikasi.sumber._check_gerbang` (layer 0 judges with `blokir.panggilan()`); `setup.py` also `replikasi.log` |
| `bpt/cetak.py`, `bpt/templates/` | `cetak` |
| `bpt/tembolok.py`, a Frappe update | `tembolok` (it fails when Frappe's `redis_cache` wrapper changed shape or stopped racing), `desk_crawl` |
| `bpt/versi.py`, `bpt/__init__.py`, `update_website_context`, the version lines in `brand.bundle.js` | `versi` (after restarting `bench start` and `clear-cache` when `hooks.py` changed), build, `desk_crawl`, and a look at /login and both user menus (the sidebar's, the Desktop avatar's) |
| `tools/lokal.sh`, `tools/tanya.sh`, `tools/akun_lokal.py`, `make setup`/`up`/`akun`/`api-key`/`api-keys`/`down`/`update`/`dev`, `deploy/Containerfile`, `deploy/check_image.sh`, `.dockerignore`, `deploy/droplet/docker-compose.yml` | manual, only when the developer asks (`all` skips it: `make dev` restarts their `bench start`, `make setup` builds for 30-60 min and needs a terminal for its questions): `make dev` once (it must stop the running `bench start` of this bench and start a new one that answers 200); with Docker in a fresh clone, `make up` first (must refuse: "jalankan make setup dulu"), then `make setup` in the developer's terminal (30-60 min: the site must answer on `http://bpt-docker.localhost:8090`, each typed account must sign in, `.local/.env` must hold no `ADMIN_PASSWORD`, the site's company is the one typed (default PT Sumedang Indah / SMD; PT Sumedang Indah with another code, or another name with one of the 35 sample codes of `setup.SITUS`, `tanya.sh` `KODE_CONTOH`, is refused at the prompt)), `make down`, `make up` again (only starts), and after a code change `make update`; `make api-keys` (no terminal needed: `kosong` or `terisi (...xxxx)`), then in the developer's terminal `make api-key` (asks which key, then the value) with their key, once with the stack up and once after `make down` (`api-keys` shows its last 4; `NAME=bogus` refused "tidak dikenal"; an empty paste says "Batal"; the key never in `.local/.env` or a log). `deploy/check_image.sh bpt:local` runs inside `make setup`. Without a terminal: `bash -n` and `shellcheck` on the scripts, and `tools/akun_lokal.py` on bpt.localhost with its commit swapped for a rollback |
| `bpt/pasang.py`, `tools/pasang_server.sh`, the Makefile's `setup-*`, `deploy/pemilik.contoh.csv` | `pasang` and `replikasi.akun`, on a cloud or on-prem test site (never bpt.localhost; no test sites: "not run: no test sites"), plus `replikasi`. Its self-checks pass `--kwargs "{'kosong': True}"` to `skema._check`, `blokir._check` and `alokasi._check_mode` (no seed needed); on a seeded dev site run those three without it, or the sample-data parts are skipped. For `pasang_server.sh` also run it once with no variables from a terminal (or under a pty with typed answers) and once with stdin not a TTY (`</dev/null`: exit 2, no prompt); a variable given must not be asked |
| `bpt/pengiriman.py`, `bpt/stok.py`, `bpt/utils.py`, `public/js/delivery_note.js`, `stock_entry.js` | `pengiriman`, `utils`, `peran` (it replays `stok.ensure_masters`), `replikasi.kunci` (stok); `pengiriman.py`/`stok.py` also `replikasi.log` (they call `log.catat`) |
| `bpt/replikasi/`, `auth_hooks`, OAuth/traceback in `setup._ensure_brand` | `replikasi`, `replikasi.skema`, `replikasi.simpan`, `replikasi.periksa`, `replikasi.arsip`, `replikasi.cocok`, `replikasi.kunci`, `replikasi.cocok._check_salinan`, `replikasi.salinan._check_terapkan`, `replikasi.salinan._check_putaran`, `replikasi.salinan._check_alokasi`, `replikasi.salinan._check_spk`, `replikasi.log`, `replikasi.sumber`, `replikasi.sumber._check_gerbang`, `replikasi.auth`, `replikasi.akun`, `replikasi.akun._check_admin`, `replikasi.akun_pemilik`, `mesin`, `blokir`, `bengkel`, `bengkel._check_paralel` |
| `bpt/mesin.py` (machine accounts, `siapkan_mesin`, `kirim`), `retest_tabung.py` | `mesin`, `mesin._check_kirim`, `bengkel` (`mesin.py`), `replikasi.auth`, `replikasi.sumber`, `replikasi.sumber._check_gerbang`, `replikasi.akun`, `replikasi.kunci`, `peran`, `replikasi.skema`, `replikasi.log` |
| `bpt/bengkel.py`, `public/js/bengkel.bundle.js`, `bpt/bpt/page/bengkel/`, `Plant Floor.bpt_nonaktif` | `bengkel`, `bengkel._check_paralel`, `mesin`, `mesin._check_kirim`, `replikasi.akun`, `replikasi.akun_pemilik`, `alokasi._check_mode` (Alokasi `nonaktif`), `peran` (its `_cek_nonaktif`: `api.peta`, Alokasi, Rekap Harian Status), `blokir`, `pengiriman` (its `_cek_tanpa_contoh`: a real bengkel skips the stock closing), `seed` (`pasang_situs`), `replikasi.skema`, `replikasi.log`, build, `petatest`; with the test sites also `tools/e2e_salinan.sh uji <folder>` (check 10, `MULAI=10` alone) and `crawl` |
| `bpt/pengguna.py`, `public/js/user.js`, the User custom fields and Property Setters in `setup.py`, `bpt/patches/tanda_pemilik_salah.py` | `pengguna`, `peran`, `replikasi.akun`, `replikasi.akun_pemilik`, `replikasi.log`, build, and in tunggal /desk/user/new by hand (one "Peran BPT" section with Kata Sandi and Konfirmasi Kata Sandi, no Roles & Permissions tab, no Pengaturan tab on a new account; a System Manager saves) |
| `bpt/mesin_demo.py`, `bpt/tiruan.py`, `bpt/bpt/doctype/mesin_demo/` | `mesin_demo`, `mesin`, `mesin._check_kirim`, `kamera` (`pinjam_foto`), `seed` (it asserts `tiruan.KUNCI`/`MENIT` equal the default layout's); in the browser as Administrator: BPT sidebar, Mesin Demo, Aktif (Semua BPT contoh, then one sample BPT), BPT Live counts up within a minute, one by one, without a reload, off again |
| `tools/mesin_tiruan.py`, `bpt/tiruan.py` | manual only (it commits real rows): run it against the dev site per `.claude/rules/tools.md` (`--n 5 --ulang 0.5`, expect `baru` then `sudah`; `--tata` with the BPT's own layout for SMD, CMG or UJB), then its docstring's cleanup commands |
| `bpt/replikasi/**`, `tools/ca_dev.sh`, `tools/gerbang_dev.py`, `tools/e2e_salinan.sh`, `public/js/bpt_live.bundle.js` badge | manual, only when the two test sites `cloud.localhost` and `onprem.localhost` exist (never bpt.localhost; it writes on both): `tools/e2e_salinan.sh uji <folder>` per `.claude/rules/tools.md`; else "not run: no test sites" |
| `tools/ca_replikasi.sh` | `tools/ca_replikasi.sh periksa <new scratch folder>` (ends `periksa: lulus`; needs openssl, no Docker, no bench; the folder must not exist) |
| `deploy/nginx/**` (templates, `render.py`, `cloudflare-ips.txt`), `bpt/replikasi/sumber.py` `METODE` or a `@frappe.whitelist(methods=...)` line of it, `tools/gerbang_dev.py` | `python3 deploy/nginx/render.py periksa` (the allowlist equals `METODE` and the dev gate's, each `limit_except` the endpoint's HTTP method, each location's `client_max_body_size` (`spk` 12m, the rest 2m), the cmd/sid query pattern, the secret only through `$bpt_gerbang`), `python3 deploy/droplet/nginx_bpt.py periksa`; then with Docker running the local gate: `tools/nginx_lokal.sh naik <ca folder> --gema` and `tools/uji_gerbang.sh https://127.0.0.1:8443 <ca folder> --gema --utama http://127.0.0.1:8444` (every line `ok`), then `tools/nginx_lokal.sh turun`; without Docker "not run: no Docker" |
| `deploy/droplet/nginx-bpt.sh`, `deploy/droplet/nginx_bpt.py`, `deploy/droplet/uji/` | `python3 deploy/droplet/nginx_bpt.py periksa` (the smagri.conf editor keeps sawit's bytes), `bash -n` and `shellcheck` on `nginx-bpt.sh`, and its local dry run per its header (never sudo, never the droplet: the real run is Abel's, `deploy/droplet/README.md`) |
| `tools/nginx_lokal.sh`, `tools/uji_gerbang.sh` | as the `deploy/nginx/**` row (with `--gema --utama`), plus `tools/nginx_lokal.sh uji-kosong <ca folder>` (the gate refuses an empty secret include) |
| `tools/e2e_salinan.sh` `GERBANG=nginx` path | manual, same condition as the e2e row above plus Docker and `bench start` with its Redis cache: `ca_replikasi.sh init/server/klien` on a fresh folder, then `GERBANG=nginx tools/e2e_salinan.sh siapkan <f>` and `GERBANG=nginx tools/e2e_salinan.sh uji <f>` per `.claude/rules/tools.md` (a `cabut` run spoils the folder's `klien-onprem`); else "not run: no test sites" |
| `bpt/patches/**`, `bpt/patches.txt` | `bench migrate` on a test or cloned site (not the developer's bpt.localhost unless they ask), then `seed`, `replikasi.skema` (it fails on stored `<`/`>` in replicated text) and `replikasi.log` (a patch's SQL write needs its `log.TULIS_TERCATAT` entry) |
| `bpt/asisten.py`, `bpt/laporan.py`, `bpt/suara.py` | `asisten`, `suara`, `replikasi.kunci`, `asistentest`, `leak-hunter`; `asisten_desk` only when the developer asks (it calls the Claude API) |
| `public/js/asisten.bundle.js` | build, `asistentest` |
| `setup.py` seed, `STATIONS`, `STATIONS_SMD`, `STATIONS_CMG`, `STATIONS_UJB`, `STATIONS_SPBE`, `TATA`, `TATA_SPBE`, `KUNCI*`, `SITUS`, `rbs.TANPA`, `rbs.LANGKAH_AFKIR`, `stok.PEMAKAIAN`, the DocTypes | `seed`, `peran`, `peta_desk`, `mesin_demo`, `mesin._check_kirim`, `replikasi`, `replikasi.skema`, `replikasi.simpan`, `replikasi.periksa`, `replikasi.arsip`, `replikasi.cocok`, `replikasi.kunci`, `replikasi.cocok._check_salinan`, `replikasi.salinan._check_terapkan`, `replikasi.salinan._check_putaran`, `replikasi.salinan._check_alokasi`, `replikasi.salinan._check_spk`, `replikasi.log`, `replikasi.akun`, `replikasi.akun._check_admin`, `replikasi.akun_pemilik`, `bengkel`, `bengkel._check_paralel` (`pasang_situs`, the User custom fields) |
| `bpt/public/js/bpt_live*`, `bpt/bpt/page/bpt_live/`, `tools/port_twin*.py`, `tools/bpt_live_14.html`, `tools/bpt_live_cym.html` | build, `twintest`, `petatest` (also real vs sample BPTs for the map copies and the Nonaktif pin and badge: `?nyata`, `?nonaktif`), `peta_desk` |
| `bpt/alokasi.py`, `bpt/terdaftar.json`, `bpt/dasbor.py`, `bpt/bpt/report/`, `bpt/bpt/page/dasbor_proses/`, `public/js/dasbor.bundle.js`, the Alokasi Tabung JSON, `Company.bpt_paket` / `peran.boot` | `peran`, `alokasi._check_mode`, `alokasi._check_otomasi`, `replikasi.salinan._check_alokasi`, `replikasi.salinan._check_spk`, `replikasi.sumber`, `asisten`, `replikasi.log`, build, `petatest`, `desk_crawl` |
| `bpt/spk.py`, `bpt/bpt/doctype/surat_perintah_kerja/`, `public/js/surat_perintah_kerja*.js`, `replikasi/kunci.py` `jaga_url`, `salinan.dorong_spk`, `sumber.spk`, `tools/spk_desk.mjs` | `spk`, `replikasi.salinan._check_spk`, `replikasi.sumber`, `replikasi.kunci`, `peran`, `blokir`, `replikasi.log`, build, `spk_desk`, `leak-hunter`; with the test sites also `tools/e2e_salinan.sh uji <folder>` (check 12, `MULAI=12` alone) |
| any other `.py` | that module's `_check` if it has one, plus `peran` and `replikasi.log` (its scanner reads every `bpt/**/*.py`) |
| after a `migrate` or `seed_demo` | `blokir`, `peran`, `seed`, `pengiriman`, `utils`, `versi`, `tembolok`, `replikasi`, `replikasi.skema`, `replikasi.simpan`, `replikasi.periksa`, `replikasi.arsip`, `replikasi.cocok`, `replikasi.kunci`, `replikasi.cocok._check_salinan`, `replikasi.salinan._check_terapkan`, `replikasi.salinan._check_putaran`, `replikasi.salinan._check_alokasi`, `replikasi.salinan._check_spk`, `replikasi.log`, `replikasi.sumber`, `replikasi.auth`, `replikasi.akun`, `replikasi.akun._check_admin`, `replikasi.akun_pemilik`, `alokasi._check_mode`, `alokasi._check_otomasi`, `mesin`, `mesin._check_kirim`, `mesin_demo`, `kamera`, `bengkel`, `bengkel._check_paralel` (needs the seeded demo: SMD and a second BPT) |

## 3. Commands

| Check | Command |
|---|---|
| RBS | `python3.14 -m bpt.rbs` from the repo root (any Python 3.10+; macOS's own `python3` is 3.9 and fails) |
| `peran`, `asisten`, `suara`, `pengiriman`, `blokir`, `cetak`, `utils`, `replikasi`, `replikasi.skema`, `replikasi.simpan` (no HTTP; `replikasi.skema`, `replikasi.simpan`, `replikasi.periksa`, `replikasi.arsip` and `replikasi.cocok` need the seeded demo, as do `replikasi.log` and `replikasi.sumber`) | `cd "$BENCH" && bench --site bpt.localhost execute bpt.<check>._check` |
| `replikasi.log`, `replikasi.sumber`, `replikasi.akun`, `replikasi.akun_pemilik` | `cd "$BENCH" && bench --site bpt.localhost execute bpt.replikasi.<log, sumber, akun or akun_pemilik>._check` (no web server needed; they commit and clean up after themselves; they refuse to run unless the real config is mode tunggal and Log Replikasi is empty, so never on a site that has run in sumber; `akun` also switches 2FA on briefly and restores it) |
| `replikasi.sumber._check_gerbang` | `cd "$BENCH" && bench --site cloud.localhost execute bpt.replikasi.sumber._check_gerbang` (layer 0; in-process WSGI on a faked mode sumber: commits two throwaway users, a session and maybe the role Replikasi BPT, cleans them up; a tunggal or sumber dev site named `*.localhost`, never bpt.localhost (refused unless the site's config holds `bpt_cek_gerbang: 1`), no seed needed; fails until `bench start` is restarted after a `hooks.py` change) |
| `mesin` | `cd "$BENCH" && bench --site bpt.localhost execute bpt.mesin._check` (part 1 read only, part 2 rolled back, part 3 in-process WSGI: commits throwaway machine accounts, a private file and maybe the role Replikasi BPT, cleans them up; refuses unless the real config is mode tunggal and Log Replikasi is empty; needs `migrate` and the seeded demo) |
| `bengkel` (rolled back, faked cloud; needs `migrate` and the seeded demo) | `cd "$BENCH" && bench --site bpt.localhost execute bpt.bengkel._check` |
| `pengguna` (rolled back; fakes mode tunggal; needs `migrate` and the seeded demo) | `cd "$BENCH" && bench --site bpt.localhost execute bpt.pengguna._check` |
| `bengkel._check_paralel` (function name; a second DB connection commits throwaway users and deletes them; refuses unless the real config is mode tunggal and Log Replikasi is empty) | `cd "$BENCH" && bench --site bpt.localhost execute bpt.bengkel._check_paralel` |
| `mesin._check_kirim` (function name, not `._check`; rolled back, frappe.db.commit a no-op inside it; needs `migrate` and the seeded demo: SMD, a second BPT and SMD's Alokasi row) | `cd "$BENCH" && bench --site bpt.localhost execute bpt.mesin._check_kirim` |
| `replikasi.akun._check_admin` (function name, not `._check`; rolled back; needs `migrate` and the seeded demo) | `cd "$BENCH" && bench --site bpt.localhost execute bpt.replikasi.akun._check_admin` |
| `replikasi.auth` | `cd "$BENCH" && bench --site bpt.localhost execute bpt.replikasi.auth._check` (in-process WSGI, no web server needed; commits a throwaway user and cleans it up) |
| `replikasi.kunci`, `replikasi.cocok._check_salinan`, `replikasi.salinan._check_terapkan`, `replikasi.salinan._check_putaran`, `replikasi.salinan._check_alokasi`, `replikasi.salinan._check_spk` (functions with these names, not `._check`; need the seeded demo; rolled back) | `cd "$BENCH" && bench --site bpt.localhost execute bpt.replikasi.<cocok._check_salinan, salinan._check_terapkan, salinan._check_putaran, salinan._check_alokasi or salinan._check_spk>` |
| `spk` (rolled back; needs `migrate`, the seeded demo and `bench start` restarted after a `hooks.py` change: it asserts the cached hooks) | `cd "$BENCH" && bench --site bpt.localhost execute bpt.spk._check` |
| `kamera` (rolled back; needs `migrate`, the seeded demo and `bench start` restarted after a `hooks.py` change: it asserts the cached hooks) | `cd "$BENCH" && bench --site bpt.localhost execute bpt.kamera._check` |
| `alokasi._check_mode` (rolled back; the cloud's read-only Alokasi figures under a faked mode sumber) | `cd "$BENCH" && bench --site bpt.localhost execute bpt.alokasi._check_mode` |
| `alokasi._check_otomasi` (function name; rolled back; needs `migrate` and the seeded demo: the map's automation levels) | `cd "$BENCH" && bench --site bpt.localhost execute bpt.alokasi._check_otomasi` |
| `pasang` (rolled back; runs the part for the site's own `bpt_mode`, a tunggal site is refused) | `cd "$BENCH" && bench --site <cloud.localhost or onprem.localhost> execute bpt.pasang._check` |
| `seed` | `cd "$BENCH" && bench --site bpt.localhost execute bpt.setup._check_seed` |
| build | `cd "$BENCH" && bench build --app bpt` (before any test of `bpt/public/`) |
| `twintest`, `petatest`, `asistentest` | `node tools/<name>.mjs` (built bundle, no bench needed) |
| `peta_desk`, `desk_crawl`, `asisten_desk`, `spk_desk` | `node tools/<name>.mjs` (needs `bench start` and the seeded demo users; `desk_crawl` takes users as arguments: its defaults have no SPBE-only user, so for an SPBE change pass `operator@tampomas.test pemilik@sumedang.test`) |
| `versi` (no writes; renders /login through the WSGI app) | `cd "$BENCH" && bench --site bpt.localhost execute bpt.versi._check` |
| `tembolok` (writes and deletes its own throwaway Redis keys only) | `cd "$BENCH" && bench --site bpt.localhost execute bpt.tembolok._check` |

A `_check` passes when the command exits 0 with no traceback; a failure ends in an `AssertionError` whose message
says what is wrong (often "run bpt.setup.seed_demo first"). `peran` also replays a throwaway SPBE company (an owner
of two PTs), the seeded sample SPBE (TPM; skipped with a note when unseeded), a Max SPBE operator with no station
yet and an owner holding both owner roles; it rolls back, then deletes its throwaway records' `__global_search` rows and clears the cache. Don't
edit `.py` files while a Desk test runs: the dev server restarts and drops its requests.

## 4. Report

A table: check, result (pass / FAIL / not run), and for a failure or skip the first relevant line of output. If a
failure comes from this session's change, fix it and run that check again; otherwise report it and say what it
points at.
