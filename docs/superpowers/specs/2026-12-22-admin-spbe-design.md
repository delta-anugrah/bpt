# Admin SPBE, the master-data wizard and the SPA/LO Excel import (design)

Abel 2026-12-22. First site: SPBE Ujung Berung (UJBS, MOR 3).

## Why

SPBE Ujung Berung needs one person of its own who keeps its agents, trucks and drivers and its SPA/LO numbers in
the cloud, so the gate tablet can use them. Today only Pertamina MOR and System Manager write Master SPBE and
Dokumen SPA/LO, and a MOR account reads every SPBE of the MOR and its CCTV: too wide for one SPBE's staff. RFID
tags and Face ID stay on the tablet (the reader and the camera are there).

## Goals

1. A role **Admin SPBE**, scoped to one SPBE site, that writes its own SPBE's masters and SPA/LO and nothing else.
2. A **"Tambah Data" modal** on Master SPBE: step by step Perusahaan, Kendaraan, Driver, Ringkasan, one save.
3. **Import Excel** on Dokumen SPA/LO: every row of a mySAP export lands in the cloud; missing fields are filled
   later, never blocking the import.
4. Search on every list and every picker the admin uses.
5. Time zones offered on the User form: only Indonesia's three, WIB (Asia/Jakarta), WITA (Asia/Makassar),
   WIT (Asia/Jayapura).

Non-goals: RFID and Face ID registration in the cloud; editing on the tablet (spbe-gate is another repo: its
GATE_KEEPER role cannot edit a document by default, SITE_SUPERVISOR can; changing that is a separate ask);
changing the cloud's System Settings time zone (stored datetimes are naive in that zone; a change needs a plan).

Anti-goals: an Admin SPBE that reads or writes another SPBE's data, another MOR's masters, CCTV or any BPT screen;
a document that reaches the PC half-filled and is dropped there without a word.

## Decisions

### Role Admin SPBE (Abel 2026-12-22: "proper")
- New role "Admin SPBE", made by `ensure_setup`, Desk access, cloud only (`akun.PERAN_CLOUD`: the copy refuses it).
- Scope like SPBE User: one SPBE Plant Floor (Company + Plant Floor User Permissions by `peran.atur`), so
  `peran.lingkup_spbe` gives its linked gate row. It is one of the roles `TERCAKUP`/`PERAN_SPBE` treat as an SPBE
  operator for scope (fail closed without a site), without Paket Max rules that would give it stations or DOs.
- Setelan Akses: an eighth ATUR role. Defaults: `dokumen_spbe`, `dokumen_spbe_ubah`, `dokumen_spbe_edit` (the
  `_HANYA_MOR` lock becomes "Pertamina MOR and Admin SPBE"), `login`, `unduh`. Locked off: `cctv` and everything
  `TANPA_CAKUPAN` holds for SPBE roles; `otp` is a switch like the others.
- Master SPBE writes (`master_spbe.boleh_tulis` and friends): an Admin SPBE creates rows stamped with its own
  gate row (`spbe`) and that row's MOR, exactly like a tablet-made row (so `dibagi_mor` and "Daftar dari tablet"
  sharing apply unchanged), and edits or deactivates only rows whose stored `spbe` is its own. MOR-made rows and
  other gates' rows are read only for it. No tag actions (`lepas_tag` stays MOR and System Manager).
- Dokumen SPA/LO writes (`dokumen_spbe._boleh_tulis`): `buat`, `ubah`, `batal`, the import, at its own SPBE only.
  Not `simulasi` (test feature, MOR only).
- A document names only masters its gate's PC may read (`dokumen_spbe._terlihat`, built 2026-12-22): for anyone
  but the SPBE's MOR writer, `pilihan`, `buat`, `ubah` and the import offer and accept only MOR-made rows, its own
  gate's and shared ones (`master_spbe._boleh_baca`); another gate's unshared company or truck is answered as not in
  the MOR.
- Made from the User form (`pengguna.py`, cloud and tunggal): role "Admin SPBE" with Perusahaan and its SPBE site
  (an SPBE site only, `TOLAK_LOKASI`), temporary password on the cloud, and never from an existing account
  (`pengguna.TOLAK_ADMIN_OPERATOR`: an owner may have reset its 2FA and password). Not by owners (`akun_pemilik`).
- Desk (as built): one tile "Master SPBE" (the Dokumen SPA LO sidebar: Dokumen SPA/LO and the three Master SPBE
  items); no SPBE tile (`akses.IKON_TANPA`), so no SPBE Live, CCTV or Data Kendaraan.

### "Tambah Data" modal (Master SPBE page)
- Button "Tambah Data" in the page header, shown only when `daftar` says the user may write.
- Step 1 Perusahaan: pick an existing one (searchable) or new (Agen/Transportir, nama, kode).
- Step 2 Kendaraan: one or more rows: plat, jenis (Skid tank / Truk agen / Milik sendiri), kapasitas kg or tabung
  (optional). Step 3 Driver: one or more rows: nama, peran (Driver / AMT). Both steps may be skipped.
- Step 4 Ringkasan, then one server call that saves all of it in one transaction with the same checks as the
  single saves (new method, e.g. `master_spbe.simpan_paket`). Clear errors per field, never a raw traceback.
- Plain Indonesian, a step indicator, Kembali / Lanjut / Simpan.

### Excel import (Dokumen SPA/LO page)
- Button "Import Excel": a modal takes .xlsx (and .csv), picks the SPBE (the admin's own is fixed), reads the
  header row, maps columns by known names (nomor, jenis, perusahaan/agen, plat/kendaraan, produk, qty, berlaku
  dari/sampai), shows a preview with each row's state, then imports.
- Every row is stored, its whole original row kept as JSON on the document (reference only, not replicated if
  personal). A number already live at any SPBE is skipped and reported "sudah ada" (the existing rule).
- Companies match Master SPBE by code or name, vehicles by plate, within the SPBE's MOR; no match leaves it empty.
- A row is **Belum lengkap** while it has no company, product or validity (the PC drops such a row without
  notice: spbe-gate `inbox_dokumen.py` requires them). Such rows are stored in the cloud, shown with a clear
  orange message ("Isi Perusahaan dan Masa berlaku supaya bisa dipakai di gate") and a Lengkapi action, and are
  **not sent** by `spbe.tarik_dokumen` until complete. A row missing only the vehicle or qty is sent; the tablet
  fills it.
- An unknown type (not SPA or LO, e.g. a DO number) is stored Belum lengkap with "Pilih jenis SPA atau LO".

### Time zones
- The User form's Zona Waktu offers only Asia/Jakarta (WIB), Asia/Makassar (WITA), Asia/Jayapura (WIT); a new
  user gets Asia/Jakarta; a save with any other zone is refused with a plain message. Existing users keep theirs
  until edited.

## Approaches considered (role)
- Pertamina MOR account for the SPBE staff: no code, but reads every MOR 3 SPBE and its CCTV. Rejected.
- SPBE User plus a write switch: mixes an operator with a writer, and SPBE User is given by owners. Rejected.
- A new role scoped to one SPBE (chosen): the most code, the tightest scope.

## Left to the builder
Field names, the exact header synonyms, the modal's look within the Fiori theme (`brand.md`), how `_check`s
replay the new rules. Every new write path gets a `_check` and a leak-hunter pass.
