---
paths:
  - "bpt/replikasi/**"
---

# Replication (hybrid cloud / on-prem)

Design: `docs/superpowers/specs/2026-10-23-bpt-onprem-cloud-design.md`. Off by default: a site without `bpt_mode`
behaves as before. Built so far: the mode switch, the `REPLIKA` allowlist, `simpan`, the token gate (`auth.py`)
(P1); the change log (`log.py`: recorder, write scanner, sequencer, initial fill, retention) (P2).

- **Modes.** Site config `bpt_mode` is `tunggal` (or unset), `sumber` or `salinan`. Anything else fails closed:
  `pastikan_mode` (first in `setup.ensure_setup`) refuses migrate, and every check is written `mode() == "<value>"`.
- Read config only through `replikasi.konfig()` and `mode()`, never `frappe.conf`, so `konfig_uji` can override it.
  Use `konfig_uji` only inside a `_check`, never in running code.
- **`skema.REPLIKA` / `ANAK`** is the only fence between a record and the wire (permlevel does not apply to raw SQL).
  Not listed means not sent. Every field of a replicated DocType is classified `field` (sent) or `tidak` (not sent);
  a new field fails `skema._check` until classified. When unsure, `tidak`. `TERLARANG` keys (owner, modified_by,
  `_comments`, `do_terakhir`, `warehouse`, costs, `operator`, ...) can never appear in `kolom()`.
- SQL is generated: column names only from `kolom()` (backticked), values only as `%s` parameters, no `select *`.
  `REPLIKA` is in dependency order (links exist before the record).
- **`simpan(doctype, rekaman, oleh)`** is the on-prem writer: parameterised SQL upsert, never a Document. A controller
  or doc_event would repeat what the cloud already did (`RetestTabung.after_insert`, `utils.workstation_changed` ->
  `catat_downtime`, `peran.ubah`). It keeps the source's `creation`/`modified`, sets `owner`/`modified_by` to `oleh`,
  ignores keys outside `kolom()`, stores None in a numeric column as 0, and replaces children whole.
- `simpan` raises `ValidationError` for: a DocType not in `REPLIKA`, a row without `name`, a parent row missing a
  declared child key, a child row without `name`, duplicate names in one call, and (for `field:<x>` DocTypes) a `name`
  that differs from `<x>`. Child rows are plain INSERTs, so a child name owned by another parent fails at the DB.
- `simpan` does not commit or validate. The caller owns the transaction and must roll back all of it on any
  exception: the parent may already be written while its children are deleted.
- `pengiriman._pindah` must bump `modified`/`modified_by` of the Tabung LPG, or sync would miss a DO.
- Checks: `bpt.replikasi._check`, `.skema._check`, `.simpan._check` (rolled back, needs `seed_demo`), `.auth._check`
  (real HTTP, commits a throwaway user), `.log._check` (part 1 rolled back, part 2 commits). Any `_check` that
  commits runs only on a standalone site with an empty log.
- **Writes that skip doc_events** (`db.set_value`, `bulk_insert`, raw SQL on a replicated DocType) must call
  `log.catat`/`catat_banyak` right after. `log.tulis_tak_tercatat()` scans `bpt/**` and `deploy/**` and `log._check`
  fails on a new one; once logged (or proven safe), add it to `log.TULIS_TERCATAT` with the reason.
- **Sequencer** `log.urutkan()` numbers committed log rows (`urutan`) under a per-database `GET_LOCK(log._kunci(), 0)`:
  busy returns 0 without waiting. It commits the caller's transaction (twice), so call it only at the start of
  `tarik`; it refuses inside a doc_event (commit is a no-op there) and rolls back before releasing the lock on any
  error. It commits first for a fresh snapshot, reads unnumbered rows without locks, and updates them by
  primary key only. Never `update ... where urutan is null`: that range scan waits on an open transaction's rows.
  `log._check` part 2 proves it with a second DB connection and commits (standalone site, empty log; it deletes
  its rows in `finally`).
- **Initial fill and retention.** `log.isi_awal()` (mode sumber only) logs a `simpan` for every existing record in
  `REPLIKA` order; run it once when the cloud switches to sumber. `log.konfirmasi(user, kursor)` keeps a client's
  confirmed cursor in Redis (`bpt_replikasi_kursor:<user>`, never goes back; not `set_default`, which clears the whole
  site cache). Daily `log.bersihkan()` deletes rows at or below the lowest confirmed cursor of every client in
  `bpt_replikasi_klien` and older than `RETENSI_HARI` (30). No clients, or one without a confirmation, deletes
  nothing. The newest numbered row is never deleted, so numbering cannot restart. It skips when the sequencer lock is busy.
