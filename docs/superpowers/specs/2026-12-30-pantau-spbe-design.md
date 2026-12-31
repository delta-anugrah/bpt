# Pantau SPBE: one site's whole day on one page

Status: **approved by Abel, 2026-12-30**. Abel took every recommendation of the discussion (six parts, the
timeline, the red flags, the download; the monitor role reads chosen SPBEs only; staff names shown; no automatic daily
report yet).

## 1. What it answers

Pertamina's central office watches an SPBE without being there. For one SPBE and one day the page answers:

1. Did they use the application at all, and who signed in when?
2. Which data did they make: companies, trucks, crews, tags, SPA/LO?
3. Was each truck checked at the gate: RFID, plate, face, document, barrier?
4. How many vehicles went through without the process, opened by the remote or by hand, with a picture as proof?
5. Which devices were down, so a quiet day is told apart from a blind one?

Rule above all: **no data is never shown as zero.** A part whose source is missing or was down says so.

## 2. What exists and is reused

| Need | Source | State |
|---|---|---|
| Vehicles with and without the process, how the barrier opened, outages | `Kejadian Gate SPBE`, `kejadian.laporan`, `lewat`, `semua`, `rinci` | on the cloud since v0.0.159; empty until the site PC runs v0.1.56 with `event_log` on |
| Visits, driver, document, photos | `Kunjungan SPBE` | live |
| Overrides, nonconformities, barrier actions with a name | `Override SPBE`, `Ketidaksesuaian SPBE`, `Event Palang SPBE` | live |
| Companies, trucks, crews, tags, SPA/LO, SPA/LO edits | the masters, `Dokumen SPBE`, `Riwayat Dokumen SPBE` | live |
| Cloud sign-ins | Frappe's `Activity Log` (kept 90 days) | live |
| PC online, version, unsent queue | `Perangkat Lokasi`, `cctv._pc` | live |
| Tablet sign-ins and use | nothing leaves the PC | **phase 3** |

No second counter: the vehicle figures come from `kejadian`'s own functions, so this page and Kejadian Gate can never
disagree.

## 3. The page

Page `pantau-spbe`, title "Pantau SPBE", Developer sidebar, section "Lokasi & PC" in phase 1; also last under "Pantau"
in the SPBE sidebar for the monitor role in phase 2. Fiori look (`body.bpt-fiori`), the app's own dropdown with search
and date picker (`bpt.tanggal()`), tablet and phone widths.

```text
Pantau SPBE                                   [SPBE v] [< 30-12-2026 >] [Hari ini]  [Unduh v]
-------------------------------------------------------------------------------------------
! 3 kendaraan lewat tanpa proses   ! Tidak ada yang login hari ini   ! Relay putus 40 menit
-------------------------------------------------------------------------------------------
Akun yang login | Kendaraan lewat | Tanpa proses | Truk di dalam | Data dibuat | Alat putus
-------------------------------------------------------------------------------------------
Garis waktu | Pemeriksaan | Tanpa proses | Data dibuat | Pemakaian | Alat
```

- **Filter**: SPBE (only those the user reads) and one day; both kept in the URL. Today refreshes live
  (`publish_spbe`, else every 60 s while the tab is visible).
- **Red flags** (section 5), each a link to its tab with the filter set.
- **Cards**: six figures, each with yesterday beside it, or "Belum ada data" with the reason.

### Tabs

1. **Garis waktu**: everything of the day in one list by hour, newest first: sign-ins, data made, vehicles, checks,
   barrier actions, devices down and up. Icon, time, one plain sentence, who. Filter by kind. A click opens the detail
   with its photos (`kejadian.rinci` for a gate event).
2. **Pemeriksaan**: one row per truck: time, way, plate, company, driver, then RFID, Plat, Face ID, Dokumen, Palang.
   Each cell is one of: Lolos, Gagal, Diizinkan petugas (with name and reason), Tidak tercatat; Palang also "Dibuka petugas" and "Bukan dari aplikasi". "Dilewati" is shown
   only where a source says so; a missing row is "Tidak tercatat", never "Dilewati". Since 2026-12-31 also "Tag tidak terdaftar", "Terbaca dari rekaman",
   "Tidak dicek" (the exit asks for the tag only) and "Tidak pasti".
3. **Tanpa proses**: `kejadian.lewat` with `process=NO`: time, way, plate or "Plat tidak terbaca", opened by (Remote,
   Tombol tablet, Palang Darurat, Tidak diketahui), CCTV and plate photo.
4. **Data dibuat**: kind, name, made or changed, by whom, where (Cloud, Tablet, Import Excel, Simulasi mySAP), time.
5. **Pemakaian**: per account: role, first sign-in, last sign-in, count, failed count. Phase 3 adds the tablet.
6. **Alat**: PC, relay, plate cameras, tag readers, face cameras: state now, minutes down, each outage; the PC's
   version, last report and unsent queue.

Every table: search, sort and pagination over all rows, on the server (`standar-tampilan`); filters on all but Pemakaian
and Alat.

**Unduh**: Excel (one sheet per tab) and PDF (cards, flags, tables without photos), under the switch `unduh`.

## 4. Known limits of the sources, and what the page does

- **A master made on the tablet carries the PC's account**, not the person. Shown "Lewat tablet (<PC>)" until phase 3.
- **An edit of a company, truck or crew keeps no history** (`track_changes` 0). Phase 1 shows created rows and rows
  whose last change falls on the day ("Diubah", last editor), no before and after.
- **A pass that never became a visit** has events without `visit_id`. Its row is built from the events of its lane up
  to the `PASSAGE`; when two vehicles could own an event the cell is "Tidak tercatat", never guessed.
- **`NOT_APP` means "not opened by the application"**, not proof of the remote: a stuck or hand-lifted barrier looks the
  same. Label: "Bukan dari aplikasi (kemungkinan remote)".
- **A dead relay board hides vehicles.** Minutes when nobody was looking come from `kejadian._lengkapi` (`buta`), and
  the vehicle card says "minimal 12, 40 menit tidak terpantau".
- **Cloud sign-ins**: only new sign-ins are logged; a session left open since yesterday is not.

## 5. Red flags

| Flag | Rule |
|---|---|
| Kendaraan lewat tanpa proses | `process` NO, 1 or more (not one still "Sedang dicek") |
| Truk lewat, tidak ada yang login | vehicles over 0, no sign-in by an account of the site or on the gate tablet; while the gate has sent no tablet sign-in the text says only "ke BPT Auto" |
| Tidak ada kunjungan tercatat | vehicles over 0, no visit made that day |
| Palang Darurat atau tombol tablet dipakai | `opened_by` EMERGENCY or HAND |
| Pemeriksaan banyak diizinkan manual | overrides on 3 or more trucks and over 20 % of the visits |
| Alat putus | 15 minutes or more in all, or down now |
| PC tidak lapor | `cctv._pc` not online |
| Data tertahan di PC | `karantina` over 0, or `tertua` over 60 minutes old |
| Belum ada data gate | the site never sent an event, or `event_log` was off |

Thresholds are constants in `bpt/pantau.py`; no settings screen until someone needs one.

## 6. Server

New module `bpt/pantau.py`, all GET, read only:

- `ringkasan(spbe, tanggal)`: the readable SPBEs, the picked one, the day, cards, flags, the PCs and the gate's state (`ada`, `belum`
  or `putus`). Cached 60 s by SPBE and day
  (`ingatan`), scope judged before the cache.
- `daftar(bagian, spbe, tanggal, cari, saring, urut, turun, mulai, per)`: one tab's page; `bagian` and every sort key
  from a fixed list.
- The download is the report `pantau_spbe` in `bpt/laporan_layar.py` through the shared `unduh.buat` (as built: its limit,
  audit row and cell escaping are already there), not a method of its own.

Guard of both methods and the report (`pantau._jaga`), in this order: mode tunggal or sumber (`kejadian.jaga_salinan`),
Setelan Akses `pantau_spbe` by own Has Role rows (System Manager, Pemantau SPBE), the per-user call limit, then the SPBE within
`frappe.get_list("SPBE")`, scoped by `peran.lingkup_spbe`. A foreign SPBE and an unknown one get
the same empty answer. A gate photo follows `cctv.boleh_lihat` alone.

**Never sent to the page:** the text or user name of a failed sign-in. Frappe logs whatever was typed, and people type
their password in the e-mail field. Failed tries are only counted, for accounts of the
site that exist. Also never: IP addresses, a tag's EPC, `baris_excel`, face scores.

Which accounts belong to a site: users whose Plant Floor permission is the site's, by their own Has Role rows. The MOR's
and our own accounts are listed apart, only when they changed this SPBE's data that day.

## 7. The monitor role (phase 2)

Role **Pemantau SPBE**: reads the SPBEs a System Manager picked, nothing else; no writes, no Asisten, no BPT screen.

- Cloud role, made on the User form, one or more SPBE sites; scope in Plant Floor User Permissions
  (`peran.atur_pantau`, like `atur_mor`), so `lingkup_spbe` covers it. No site: refused, fail closed. Not in
  `TERCAKUP`: no company, no Paket Max.
- Setelan Akses: feature `pantau_spbe`, on for System Manager and this role, off for the rest and locked for the owner,
  operator and Admin SPBE roles: the watched must not see the flags raised on them.
- OTP required by default for this role: it reads names and gate photos of several sites.
- Sees gate photos of its own SPBEs only: `cctv` rules gain this role with a list scope (today they know "all" or one
  MOR), and the File list and download rules follow. The live camera stays Pertamina's and the MOR's.
- Side doors to close and test: list view, report, search, export, `frappe.client`, File, docinfo, socket rooms.
- leak-hunter before the PR, and a `_check` with a user of one SPBE against another's rows.

## 8. Tablet use (phase 3)

New event codes on the existing door; contract v1 allows them ("a new `code` is not a change"):

- `SIGN_IN`: `who` (staff code), `name`, `role`, `result`.
- `SIGN_OUT`: the same three.
- `STAFF_ACTION`: `who`, `what` (company, vehicle, crew, tag, document made or changed; scan started; pass reset).

No page views and no idle timing: signed in, and what was done, answers the question; more is surveillance of a person.
A failed sign-in sends no typed text. Work in spbe-gate and in bpt; agen-lokasi carries unknown codes already (to be
confirmed by a test).

Built 2026-12-30, with three things left out on purpose: `device` (a tablet's browser may call itself a computer), a
`timeout` sign-out (the 8 h session just expires, nothing sees it), and tries the lock-out refused (429).
The rows sit in Kejadian Gate SPBE, whose readers include the watched, so they are hidden from anyone without `pantau_spbe`.

## 9. Personal data (UU PDP)

Staff and driver names, sign-in times and photos of people. Before phase 2 is opened to anyone outside our team:
staff are told in writing, and Pertamina's data officer confirms purpose and retention. Nothing new is stored in
phases 1 and 2. Events live 365 days, their photos 90, sign-ins 90.

## 10. Phases

| Phase | Content | Depends on |
|---|---|---|
| 0 | Install v0.1.56 at UJBS, site test, switch `event_log` on (T-120, T-121) | Abel, a quiet gate, the relay board's link fixed |
| 1 | Page, six tabs, flags, download; System Manager only | nothing: parts without data say so |
| 2 | Role Pemantau SPBE | phase 1 |
| 3 | Tablet use | spbe-gate release |
| later | Automatic daily report; several SPBEs side by side | the figures proven right on site |

## 11. Tests

- `bench --site bpt.localhost execute bpt.pantau._check`: figures against SQL and against `kejadian.laporan`; no source
  gives "belum", not 0; an outage gives "minimal"; midnight (00:00 and 23:59:59 WIB); a visit across two days; every
  flag on and off at its threshold; a failed sign-in whose user name holds a password never appears in any answer or
  file; scope per role; bad parameters.
- `node tools/pantau_desk.mjs`: every tab, search, sort, pages, photo, empty day, phone and tablet widths, no error
  dialog, download opens.
- Dates: a visit belongs to the day it entered; an event to its `at`.

## 12. Risks

- **The figures are used to judge people.** A wrong "tanpa proses" is an accusation: night and rain are not measured
  yet, so until T-121 passes the tab carries "Masih diuji, cek fotonya".
- Load: one SPBE-day is small; the 92-day reads stay in Kejadian Gate.
- Rollback: a page and a read-only module; phase 2 adds a role, a child table and a User field (`docs/deploy-prep.md`).
