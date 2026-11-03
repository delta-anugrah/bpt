---
name: run-checks
description: Runs the bpt self-checks and browser tests that cover what changed (RBS rules, peran, blokir, replikasi.auth, cetak, pengiriman, utils, asisten, seed trails, twintest, petatest, asistentest, the Desk crawls) and reports each result with its output. Use before saying a change is done, after a migrate or seed, or when asked to test or verify the app.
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
- Desk not answering 200: the Desk tests can't run. `bench start` is the developer's, in their own terminal; ask
  them to start it rather than starting it yourself.
- The Desk tests also need the tools' machine paths (Chromium `chromium-1228`, `~/Desktop/bpt-bench`): see
  `.claude/rules/tools.md`. If they are missing, those tests are "not run".

## 2. Choose

`$ARGUMENTS`: `all` runs every row; an area name runs its row; empty or `changed` picks the rows that match the
changed files.

| Changed | Run |
|---|---|
| `bpt/rbs.py` | RBS |
| `bpt/peran.py`, `bpt/api.py`, `bpt/hooks.py`, `setup._siapkan_perusahaan`, `setup._isi_kunci`, a whitelisted method, permissions in DocType JSON | `peran`, `blokir`, `replikasi.auth`, `peta_desk` |
| `bpt/blokir.py`, `blokir.bundle.js`, sidebars, workspaces, desktop icons, `setup.py` lists | `blokir`, `desk_crawl`, `peran` |
| `bpt/cetak.py`, `bpt/templates/` | `cetak` |
| `bpt/pengiriman.py`, `bpt/stok.py`, `bpt/utils.py`, `public/js/delivery_note.js`, `stock_entry.js` | `pengiriman`, `utils`, `peran` (it replays `stok.ensure_masters`) |
| `bpt/replikasi/`, `auth_hooks`, OAuth/traceback in `setup._ensure_brand` | `replikasi.auth`, `blokir` |
| `bpt/asisten.py`, `bpt/laporan.py` | `asisten`; `asisten_desk` only when the developer asks (it calls the Claude API) |
| `public/js/asisten.bundle.js` | build, `asistentest` |
| `setup.py` seed, `STATIONS`, `STATIONS_SMD`, `STATIONS_CYM`, `STATIONS_SPBE`, `TATA`, `TATA_SPBE`, `KUNCI*`, `SITUS`, `rbs.TANPA`, `rbs.LANGKAH_AFKIR`, `stok.PEMAKAIAN`, the DocTypes | `seed`, `peran`, `peta_desk` |
| `bpt/public/js/bpt_live*`, `bpt/bpt/page/bpt_live/`, `tools/port_twin*.py`, `tools/bpt_live_14.html`, `tools/bpt_live_cym.html` | build, `twintest`, `petatest`, `peta_desk` |
| `bpt/alokasi.py`, `bpt/terdaftar.json`, `bpt/dasbor.py`, the Alokasi Tabung JSON | `peran`, `asisten`, build, `petatest` |
| any other `.py` | that module's `_check` if it has one, plus `peran` |
| after a `migrate` or `seed_demo` | `blokir`, `peran`, `seed`, `pengiriman`, `replikasi.auth` |

## 3. Commands

| Check | Command |
|---|---|
| RBS | `python3.14 -m bpt.rbs` from the repo root (any Python 3.10+; macOS's own `python3` is 3.9 and fails) |
| `peran`, `asisten`, `pengiriman`, `blokir`, `cetak`, `utils` | `cd "$BENCH" && bench --site bpt.localhost execute bpt.<check>._check` |
| `replikasi.auth` | `cd "$BENCH" && bench --site bpt.localhost execute bpt.replikasi.auth._check` (in-process WSGI, no web server needed; commits a throwaway user and cleans it up) |
| `seed` | `cd "$BENCH" && bench --site bpt.localhost execute bpt.setup._check_seed` |
| build | `cd "$BENCH" && bench build --app bpt` (before any test of `bpt/public/`) |
| `twintest`, `petatest`, `asistentest` | `node tools/<name>.mjs` (built bundle, no bench needed) |
| `peta_desk`, `desk_crawl`, `asisten_desk` | `node tools/<name>.mjs` (needs `bench start` and the seeded demo users; `desk_crawl` takes users as arguments: its defaults have no SPBE-only user, so for an SPBE change pass `operator@tampomas.test pemilik@sumedang.test`) |

A `_check` passes when the command exits 0 with no traceback; a failure ends in an `AssertionError` whose message
says what is wrong (often "run bpt.setup.seed_demo first"). `peran` also replays a throwaway SPBE company (an owner
of two PTs), the seeded sample SPBE (TPM; skipped with a note when unseeded), a Max SPBE operator with no station
yet and an owner holding both owner roles; it rolls back, then deletes its throwaway records' `__global_search` rows and clears the cache. Don't
edit `.py` files while a Desk test runs: the dev server restarts and drops its requests.

## 4. Report

A table: check, result (pass / FAIL / not run), and for a failure or skip the first relevant line of output. If a
failure comes from this session's change, fix it and run that check again; otherwise report it and say what it
points at.
