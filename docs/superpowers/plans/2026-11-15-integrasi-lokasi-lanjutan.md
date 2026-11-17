# Integrasi lokasi: follow-ups (2026-11-15)

Follow-ups of the integrasi-lokasi phases (PRs bpt #41 -> #42 -> #44, agen-lokasi #1 -> #2 -> #3). bpt work on branch
`feat/lokasi-lanjutan` (from `feat/spbe-kirim`), one PR, `__version__` 0.0.32. agen-lokasi work on `feat/uji-massal`
(from `feat/pilot-runbook`).

## Global Constraints

- bpt rules: CLAUDE.md and `.claude/rules/` (read `replikasi.md` and `code-style.md` before coding). Python 3.14, tabs,
  ruff, Indonesian names, English comments/docstrings. A guarding module has a `_check`; a fixed gap is replayed there.
- Bench: `/Users/nexiomacbookpro/Desktop/Projects/pertamina/bpt-bench` (apps/bpt -> this repo, `bench start` running).
  Sites: `bpt.localhost` (tunggal), `cloud.localhost` (sumber), `onprem.localhost` (salinan). Never `bench new-site`
  or `drop-site`. 127.0.0.1:8001 is held by another app (spbe-gate); HTTP tools reach the bench at
  `192.168.100.207:8001` (`BPT_HOST_IP=192.168.100.207`).
- Shell: one simple command per call; no `$(...)`, backticks, loops or subshells in read commands; edit files with
  Edit/Write; no `rm -rf`.
- Never `git push`, merge or deploy; commit with explicit paths (`git add <files>`; another agent may be committing in
  the same tree on other files). Conventional Commits, no Claude attribution lines.
- No docs edits except where a task says so (a docs pass runs at the end).
- Secrets (tokens, keys, codes) never printed or logged; files 0600, new paths only (`O_EXCL|O_NOFOLLOW`).

### Task 1: bulk PC activation helper (bpt, bench only)

Goal: a load test needs 50-1200 activated PCs; today each PC needs `perangkat._uji_tambah` + `tools/pc_tiruan.py
aktivasi` over HTTP (aktivasi's failure counters and limits make that slow at scale).

Add `perangkat._uji_massal(jumlah_mesin, jumlah_spbe, keluar)` in `bpt/perangkat.py` (near `_uji_tambah`):
- Guard exactly like `_uji_tambah`: `_uji_boleh()` first, and `_uji_siapkan` must have run (`LAMA_UJI` beside the
  bundle). Never whitelisted. `jumlah_*` ints 0..1200 each, sum >= 1.
- `keluar` a NEW directory (refuse an existing path), created 0700. For each PC a subfolder `mesin-NNN` / `spbe-NNN`
  (NNN zero-padded from 001) holding exactly the files `uji_beban.muat_pc` reads: `token` (`key:secret`),
  `sertifikat.pem` (the leaf PEM), `kunci.pem` (the PC's private key, PKCS#8 PEM), `klien.pem` (leaf + intermediate,
  for mTLS through nginx); each file 0600 via `_tulis_baru`.
- Activation in process, reusing the real path so it cannot drift: per PC `tambah(lokasi, jenis)` then the same core
  that `aktivasi` runs (`_aktivasi` or what it calls: account via `mesin.siapkan_mesin`/`siapkan_spbe`, `terbitkan`,
  row Aktif with `sidik`), with a fresh EC P-256 key + CSR made with `cryptography`. Skip only the HTTP-level parts
  (gate header, IP failure counters). If calling `_aktivasi` needs a request context, factor the minimum.
- Mesin PCs spread round-robin over the site's Plant Floors that have a `bpt_kode` and are not `bpt_nonaktif`
  (daily cap per BPT is 4000). SPBE PCs: one test SPBE each, codes `UJI-B0001`.. (made by `_spbe_uji`, listed in
  `SPBE_UJI`). Every row name appended to `BARIS_UJI`, so the existing `_uji_bersihkan(folder)` removes rows,
  accounts, test SPBEs and their data.
- Commit every 50 PCs (a crash leaves a cleanable partial run; the BARIS_UJI line is written before each commit).
- Return `{"mesin": n, "spbe": m, "keluar": path}`; print nothing secret. Time 100 PCs and record it in the report.
- Test: a `_check_massal()` (or a case in `_check_aktivasi`) that, on the faked sumber with the throwaway CA the
  other checks use, makes 2 Mesin + 2 SPBE PCs into a temp folder, asserts file modes and that each leaf's SHA-256
  equals the row's `sidik`, `jaga` passes for one of each kind when its certificate is presented, then rolls back and
  removes the folder. Also run the real flow once on `cloud.localhost`: `_uji_siapkan` (folder from
  `tools/ca_perangkat.sh`, see `.claude/rules/tools.md` and `tools/uji_perangkat.sh` for how), `_uji_massal(3, 2, ...)`,
  one `tools/pc_tiruan.py` or `mesin_tiruan.py` call per kind with a made PC, then `_uji_bersihkan`. Leave the cloud as
  found. List the new check in CLAUDE.md Commands (one line; that edit is allowed).

### Task 2: date partitions for the SPBE event DocTypes in replikasi.cocok

Goal: close the shortcut at `bpt/replikasi/cocok.py` (`PARTISI`, comment "shortcut: ember partitions cap a DocType at
64 x DAFTAR_MAKS rows (320k)"). Kunjungan SPBE and Transaksi SPBE (and any other SPBE data DocType that grows per
event, e.g. Override SPBE; decide from the DocType JSON) grow without bound; 64 buckets cap them at ~320k rows before
`daftar` answers `partisi-besar`.

- Partition those DocTypes by `"<spbe>|<YYYY-MM-DD>"` from a date that never changes after creation (pick the field:
  the visit's/transaction's own event time from the PC, else `creation`; justify in the report). Keep master-like
  SPBE DocTypes (SPBE, Perusahaan, Kendaraan, Awak, Dokumen) as they are.
- Follow the Retest Tabung pattern end to end: `ringkasan(dari, sampai)` restricts the date-partitioned DocTypes to the
  range, `urai` parses and validates the key (`%s` only; ValueError on a bad shape), `_ringkasan_lokal`, `cocokkan`'s
  checks of the cloud's summary (days inside the asked range), `malam`/`penuh` windows (`jendela_penuh`,
  `JENDELA_KOSONG` must consider these DocTypes too, not Retest Tabung alone), and `cocokkan(utuh=False)`. Rows with a
  NULL date: put them in a partition that is still reconciled (do not repeat Retest Tabung's NULL `tanggal` gap).
- Hash formula per row unchanged; partition keys change, so cloud and copy upgrade together (already true; say it in
  the docstring).
- Tests: extend `cocok._check` and `cocok._check_salinan` (both rolled back) with SPBE rows on two days: the keys,
  `urai` refusals, a drift repaired in a date partition, a summary day outside the range refused. Run
  `bench --site bpt.localhost execute bpt.replikasi.cocok._check`, `..._check_salinan`, `bpt.replikasi.skema._check`,
  `bpt.replikasi.sumber._check` (if it touches ringkasan) and `bpt.spbe._check`.
- Then run e2e check 11 if feasible: `tools/e2e_salinan.sh` (read `.claude/rules/tools.md`; cloud.localhost +
  onprem.localhost; needs `BPT_HOST_IP=192.168.100.207` style access). If it cannot run, say why in the report.

### Task 3: deferred minors from the phase ledgers

Verify each against the current code first; some may already be done. Fix the real ones, or record a one-line
ruling for skipping. Items:
1. `bengkel._cek_rahasia` does not scan `bpt.perangkat.log` (only `perangkat._check` covers it): add it.
2. Alarm aggregation before pilot scale: `perangkat.alarm()` writes one Notification Log per stale PC per admin; a
   mass outage (hundreds of PCs) floods the bell. Above a threshold (e.g. 20 PCs in one run) write one summary log per
   admin listing counts per reason (plus at most N names), keep the per-PC hour keys so it does not repeat every 5 min.
   Replay in `_check_umur`.
3. Fault-injection check for `perangkat._tanpa_galat`'s 417 wrapper (an unexpected exception in `_aktivasi` rolls
   back, answers 417 "Gagal memproses. Coba lagi.", audits `galat` with the class name only, no Error Log row).
4. Comment at the `perangkat.py` race fix (around the `sidik_lama` clear in `jaga`) that it relies on
   `utils.relax_snapshot_isolation`.
5. `tools/pc_tiruan.py` perpanjang 200 path untested (uji_perangkat covers 409 only): add a way to exercise it (e.g.
   the check issues a short leaf / `sertifikat_sampai` moved into the 30-day window in a test, then pc_tiruan renews
   and writes the new leaf). Keep it a dev tool.
6. `spbe.siapkan_uji` write order (deferred in fase4 Task 3): make files written before the commit so a bad path
   leaves no row (the `_uji_tambah` pattern).
7. Copy publishes the OLD SPBE on archive/move (freshness only): when a SPBE data row moves to another SPBE or is
   archived, `salinan.terapkan`'s `spbe` set should hold both old and new SPBE (like `plant_floor`).
8. `peran` string-path `has_permission` on SPBE child rows (exists-only oracle, low): confirm `saring`'s child-table
   refusal covers Langkah Kunjungan on every door; add a `_cek_spbe_pintu` case if missing.
9. Skip with ruling: counter read/incr not atomic in aktivasi (harmless). 
Run the affected checks (`perangkat._check_aktivasi`, `_check_umur`, `bengkel._check`, `spbe._check_kirim`,
`salinan._check_terapkan`, `peran._check`) and `tools/uji_perangkat.sh` if item 5 touches pc_tiruan.

### Task 4: agen-lokasi load test with bulk PCs

In `/Users/nexiomacbookpro/Desktop/Projects/pertamina/agen-lokasi`, branch `feat/uji-massal`. `tools/uji_beban.py`:
add `--massal DIR` (repeatable) that loads every `DIR/mesin-*` as a PC Mesin and `DIR/spbe-*` as a PC SPBE (the folder
layout of bpt's `perangkat._uji_massal`, Task 1), sorted, in addition to `--mesin`/`--spbe`. Unit test the loader.
Update `docs/runbook-aktivasi.md`'s load-test appendix with the bulk path (`_uji_siapkan`, `_uji_massal`, run,
`_uji_bersihkan`). Then run a local 100-PC run (70 Mesin + 30 SPBE, 300 s) against cloud.localhost through the bench
at `http://192.168.100.207:8001 --host cloud.localhost --gerbang-file <the run's gerbang_mesin>`, report the summary
(p50/p95 per method, codes), and clean up with `_uji_bersihkan`. Commit; no push.
