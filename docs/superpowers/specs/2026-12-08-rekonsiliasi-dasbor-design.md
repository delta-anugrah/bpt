# Rekonsiliasi on Dasbor Proses (design, small change)

Abel 2026-12-08. The PETRAS pilot proposal (`pertamina/docs/Digitalisasi BPT PETRAS.pdf`, pages 12-13) shows "tabung
masuk" (cylinders identified by OptiTrace) against "siklus mesin" (cycles the machines counted), compared per day, the
gap flagged for checking. The demo must show it. Focus is the demo (mode tunggal, sample data), not the real machine path
(`sumber_mesin`, jalur retest spec section 4.1, still waiting on questions B1).

## Goals

- Dasbor Proses shows the proposal's page 12 and 13: four cards (Design, below), a
  cumulative per-hour line of the last day, and per day per machine (Evakuasi gas, Uji tekan) the gap.
- Nothing stored, fixed figures per BPT, day and machine (the Laporan SPBE pattern, `spbe_laporan._acak`).

## Non-goals and anti-goals

- No machine counter, DocType or device method. No change to BPT Live (generated twin files).
- Anti-goal: invented machine figures on a real BPT. Only sample BPTs (`Plant Floor.bpt_data_contoh` 1) get them; with
  none in scope the cards and charts are left out. Every keterangan says DATA CONTOH.

## Approaches

1. **Dasbor Proses section "Rekonsiliasi" (picked).** Two chart functions (`rekon_jam`, `rekon_hari`) in `dasbor.GRAFIK` and four cards, no bundle
   logic change (the dashboard already draws whatever `dasbor.data` sends); CSS only, the card row in 5 columns
   (3 below 1200 px, 2 below 576 px), so the ten cards sit in two rows of 5. `peran._cek_dasbor` checks the cards,
   the daily gaps and the hourly line against SQL, and that a real BPT gets none.
2. A panel in BPT Live: the twin is generated (`/port-twin`), heavy for a demo figure.
3. A new page: more code (page JSON, bundle, Setelan Akses entry) for the same charts.

## Design

- Tabung masuk = the retests (`count(*)`). Expected machine cycles: Evakuasi gas every retest; Uji tekan the retests
  with `p1 > 0` (`api`'s functional test: R2 and a Bocor afkir skip it), so a legitimate skip is never a gap.
- Machine cycles = expected + a delta per (BPT, day, machine) from `random.Random(crc32(...))`: mostly 0, sometimes 1 to 3
  missing, rarely 1 extra; never below 0.
- Cards (first in the row): "Tabung masuk (BPT contoh)" (it counts sample BPTs only, unlike the cards beside it),
  "Siklus mesin evakuasi", "Selisih evakuasi", "Selisih uji tekan"; a selisih is Red when not 0, else Green. Four, not
  three: one "Selisih" over two machines would not add up on screen.
- Chart "Tabung masuk vs siklus mesin, dd-MM-yyyy": the last day of the range, cumulative by `hour(waktu_baca)`, two lines;
  the day's evakuasi delta spread over that day's hours by the same seed, so the line ends at the card's figure for
  that day.
- Chart "Selisih per hari per mesin": bars per day, Evakuasi gas and Uji tekan, the absolute gap.
- Same scope and cache as the rest of `dasbor.data` (`bpt_terlihat`, `ingatan`). The cache key holds no
  `bpt_data_contoh`, so a BPT that stops being sample data keeps its Rekonsiliasi figures up to the cache's 10 minutes.

## Left to the builder

Colours (existing `BIRU`/`MERAH`), the delta distribution, the check in `peran._cek_dasbor`.
