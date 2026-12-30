---
name: bersihkan-spbe
description: Wipes one SPBE's gate test data (SPA/LO documents, visits, overrides, nonconformities, barrier events, gate events, failed face scans, stock book) on the cloud and on its PC SPBE together, without reinstalling the PC and without touching its setup, accounts, masters, RFID tags or registered driver faces. Use when a trial at an SPBE is over and the user asks to empty its data but keep the site running (first case SPBE Ujung Berung, UJBS, Abel 2026-12-21). Never for a PC moving to another SPBE (that is a fresh database, setup-pc-spbe skill in spbe-gate).
argument-hint: "<SPBE code, e.g. UJBS>"
disable-model-invocation: true
---

# Empty an SPBE's test data, keep the site

It deletes data on the cloud and on a PC SPBE. Run it only when the user asked for it, name the SPBE first, and get
an explicit yes after showing the dry-run counts. The user runs every `sudo` step on the PC and every server step;
Claude prepares the commands and reads the output.

## What goes, what stays

| Where | Deleted | Kept |
| --- | --- | --- |
| Cloud (`bpt/bersihkan_spbe.py`) | Dokumen SPBE and their Riwayat Dokumen SPBE, Kunjungan SPBE (with Langkah Kunjungan), Transaksi, Override, Ketidaksesuaian, Event Palang SPBE, Kejadian Gate SPBE and Wajah Gagal SPBE (with their photos), Mutasi Stok SPBE of that SPBE | the SPBE gate row, Plant Floor, accounts, Perangkat Lokasi, Riwayat Pembaruan PC, Perusahaan/Kendaraan/Awak SPBE, Tag RFID SPBE |
| PC SPBE, database `spbe_edge` | `documents`, `document_edits`, `attempts`, `visits`, `gate_events`, `checklists`, `overrides`, `nonconformities`, `unloading_params`, `qc_samplings`, `transactions`, `outbox`, `device_heartbeats` | `face_templates` (faces exist only on the PC), `rfid_tags`, `companies`, `vehicles`, `crews`, `users`, `roles`, settings and device tables, `sync_state`, `audit_akses` |
| PC SPBE, files | `/var/lib/spbe-gate/data/frames/` (pass photos, and in `face-failures/` the failed scans' pictures), `signatures/` if present | everything else, certificates, the app |
| PC SPBE, agen-lokasi `/var/lib/perta-pas/antrian.sqlite` | unsent rows of `antrian`, all of `karantina` | `kursor` (the SPA/LO and master pull cursors), sent rows |

Test masters (PT NEXIO, TESTING ...) are not deleted: the user deactivates them on the Data SPBE page.

## Steps

1. **Check the code is live.** `curl -s https://<cloud>/login | grep -o 'v0\.[0-9.]*'` must be at least v0.0.125.
   With an on-prem copy connected (`bpt_replikasi_klien` set), expect a `batas-arsip` stop on the copy afterwards
   and approve it (`.claude/rules/replikasi.md`, archive).
2. **Stop the gate** (PC, `sudo -i`): `systemctl stop agen-lokasi spbe-edge spbe-web`. Nothing may write while
   both sides are emptied, or the PC is wiped under a running app (the cloud answers late copies of deleted rows `sudah`).
3. **Back up both.**
   - PC: `sudo -u postgres pg_dump -Fc spbe_edge > /root/cadangan/spbe_edge-sebelum-bersih-$(date +%Y%m%d%H%M).dump`
     and `cp /var/lib/perta-pas/antrian.sqlite /root/cadangan/antrian-sebelum-bersih.sqlite`.
   - Cloud: `sudo systemctl start bpt-cadangan.service`, then check its journal for the new snapshot.
4. **Dry run on the cloud** (backend container, `deploy/ansible/README.md`):
   `bench --site <site> execute bpt.bersihkan_spbe.rencana --kwargs "{'kode': '<KODE>'}"`. Show the counts; ask
   for the yes.
5. **Wipe the cloud:**
   `bench --site <site> execute bpt.bersihkan_spbe.jalankan --kwargs "{'kode': '<KODE>', 'yakin': '<KODE>'}"`.
   The gate events and failed face scans go first, 200 at a time, each round committed; everything else is one transaction after them. It
   answers the counts deleted and writes an audit line to `bpt.spbe.log`. If it stops in between, run it again: only
   those are gone and it takes what is left.
6. **Wipe the PC database** (one statement, no CASCADE, so Postgres refuses if a kept table still points at a row):
   ```sql
   -- sudo -u postgres psql -d spbe_edge
   TRUNCATE documents, document_edits, attempts, visits, gate_events, checklists, overrides, nonconformities,
     unloading_params, qc_samplings, transactions, outbox, device_heartbeats, gate_photos,
     site_events, event_photos;
   ```
   `site_events` and `event_photos` exist from migration 0039 on: leave them out on an older PC, else the statement
   fails (nothing is deleted then).
   No `RESTART IDENTITY`: agen-lokasi takes the outbox by `seq`, which must keep counting up.
7. **Wipe the PC files and queue:** `ls /var/lib/spbe-gate/data` first, then
   `find /var/lib/spbe-gate/data/frames -type f -delete` (and `signatures/`, `foto-gate/` and `foto-kejadian/` the same way if they exist:
   the last two hold unsent photos), and
   `python3 -c "import sqlite3; c=sqlite3.connect('/var/lib/perta-pas/antrian.sqlite'); c.execute('DELETE FROM antrian WHERE nasib IS NULL'); c.execute('DELETE FROM karantina'); c.commit()"`.
8. **Start:** `systemctl start spbe-edge spbe-web agen-lokasi`, then `spbe-gate cek`.
9. **Verify:** on the PC `SELECT count(*) FROM documents` and `FROM visits` are 0, `FROM face_templates` and
   `FROM rfid_tags` unchanged; the cloud's Dokumen SPA/LO and Kunjungan Truk show nothing for the SPBE; a fresh
   Simulasi mySAP document reaches the tablet; `journalctl -u agen-lokasi --since -10min` has no refusals.

Rollback: `pg_restore --clean -d spbe_edge` from step 3's dump and the queue copy on the PC; the cloud from the
restic snapshot (`deploy/ansible/README.md`, Restore).

## Before the real SPBE

Run it once on a test VM PC SPBE with sample data (gladi, `testing/PANDUAN.md` in spbe-gate) and on a dev site:
`bench --site bpt.localhost execute bpt.bersihkan_spbe._check` (rolled back).

## Mistakes already made

- 2026-12-23: a hand-written SQL soft delete of masters stamped `modified` with MariaDB `now()` (UTC) while Frappe stores Asia/Jakarta, so the PCs' `tarik` cursors were already past it and nothing reached the PC. Stamp with `frappe.utils.now()` (print both clocks first). Check: the PC's active companies/vehicles count after one pull.
- 2026-12-23: a deleted master of another gate that was never shared (`dibagi_mor` 0, its `daftar_tablet` off) is hidden from the PC by `master_spbe._milik`, so its delete never arrives. Soft-delete it on the PC by hand (`companies.deleted_at`). Check: list the PC's active companies by name.
