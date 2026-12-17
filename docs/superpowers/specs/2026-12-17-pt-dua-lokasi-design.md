# One PT, a BPT and an SPBE (design)

Abel 2026-12-17. Status: approved in chat ("udah oke semua", cara 1).

## Why

PT PATRA TRADING UJUNG BERUNG runs a BPT and an SPBE as one legal entity. The app assumes one site per company
(`peran.md`, `bengkel.md`): SPBE Baru refuses an existing PT name and abbreviation, so the team would have to invent a
second, fake PT ("... SPBE") that then shows on reports, the map and Data Kendaraan, and would have to be merged back
later. The fix is to let one Company hold one BPT site and one SPBE site.

## Goals

- One Company may hold one BPT Plant Floor and one SPBE Plant Floor (`bpt_jenis`).
- Onboarding from the Bengkel page with as little typing as possible: "+ Tambah SPBE" on a BPT card, "+ Tambah BPT" on an
  SPBE card. The only required field is the new site's code; coordinates, city, region and MOR come from the existing
  site; the package is the PT's.
- One owner account per PT, holding the owner role of each kind the PT runs.
- Deactivation per site (Abel: "Nonaktifkan per lokasi").
- One package per PT (Abel: option A). Changing it on one card changes both.
- No data leaks across the two sites: an SPBE operator never reads the BPT's stock, gudang, DOs or customers; a BPT
  operator never reads the SPBE's stations; an operator is always on a site of its own kind.

## Non-goals

- Package per site.
- More than one BPT (or one SPBE) per PT: that needs a gudang and a stock closing per site.
- Merging two existing Companies into one (no such pair on the cloud; PT Chunur is a different PT).
- A different owner person per site of one PT (see Decisions).
- MySAP integration (SPA/LO will come from Pertamina's MySAP later; info only).

## Anti-goals

- Any read that crosses the two sites for an operator, or that reaches another company.
- A second code path for "PT with two sites" where the existing one can be widened.

## Approaches considered

1. **One real Company, access narrowed per site** (picked by Abel). Company stays the PT; scope rules learn the site's kind.
2. Two Companies inside, one name on screen. Little scope work, but forms, Excel and reports still show two PTs: a hidden hack.
3. Gudang and stock per site. Most flexible, largest; an SPBE has no gudang today, so wasted work.

## Decisions

Abel's: approach 1; one package per PT; deactivate per site; MySAP is info only.

Claude's calls (made while Abel slept, listed in the final report so he can overrule):

- **One owner account per PT.** A second site's owner step offers only the PT's existing owner (pre-selected, one click);
  another e-mail is refused while the PT has an enabled owner. Why: `peran.atur` gives an owner every site of its
  companies, and storing a per-site owner would be a new concept with its own leak surface; Abel described one owner who
  sees both. The chat proposal "can still be another person" is dropped for that reason.
- **Stock and DOs are BPT-only features.** `akses.TANPA_CAKUPAN` gets `stok` and `kirim` for Pemilik SPBE and SPBE User
  ("SPBE tidak pakai gudang dan DO"): an SPBE has no gudang and `peran.tersimpan` already refuses an SPBE-only DO write.
  This closes the leak through the Company-wide Stock Entry, Stock Ledger, Delivery Note and Customer reads. An owner of
  the PT still holds Pemilik BPT, so keeps them.
- **The gudang's root Warehouse permission only for users with a BPT owner/operator role** (`peran.atur`), and
  `stok.ensure_masters` fills `Plant Floor.warehouse` on BPT sites only.
- **Names.** The first site keeps the PT name as its Plant Floor name (as today). The added site's Plant Floor is named
  `<PT> - SPBE` or `<PT> - BPT`. The gate row of an added SPBE takes the site's code, as `buat_spbe` does.
- **Suggested code**: the PT's abbreviation plus `S` (SPBE) or `B` (BPT), cut to 5 characters; editable; checked free.
- **A BPT added to an SPBE-first PT** must still land on Pertamina's registered Alokasi row when the PT is on the
  registered list (no duplicate map pin): the builder checks `alokasi.sinkron`/`nama_situs` and links by the Company
  name when the Plant Floor name differs.
- **Operators must match the site's kind** in `pengguna.sebelum` (the User form): BPT User only on a BPT site, SPBE User
  only on an SPBE site. `akun_pemilik` already does this.

## How it works (for the builder)

### Bengkel page (`bpt/bengkel.py`, `public/js/bengkel.bundle.js`)

- New whitelisted `tambah_lokasi(company, jenis, kode, lintang=None, bujur=None, kota="", wilayah="")` (POST, `_jaga`):
  refuses an unknown company, a company that already has a site of that kind, and a company whose existing site is
  deactivated (reactivate it first). Builds through the shared `_pasang` path
  (`setup.pasang_situs` with an explicit Plant Floor name, the existing Company, same savepoint, station count check,
  gate row for SPBE). Missing coordinates/city/region/MOR are taken from the existing site. Answer like `buat_spbe` /
  `buat_bengkel`. Audit `bengkel:tambah_lokasi`. Add it to `_check`'s whitelist set.
- `daftar`: each card also carries its Plant Floor name (`plant_floor` is already there; show it when it differs from the
  company) and `saudara` (`{plant_floor, jenis, kode}` of the other site of the same company, or None).
- Card: title = company name; when the PT has two sites the sub line names the site, and a chip "juga punya SPBE UJBS" /
  "juga punya BPT UJB" switches tab and scrolls to that card. Footer adds "+ Tambah SPBE" (BPT card) or "+ Tambah BPT"
  (SPBE card) when the PT has no site of the other kind and the card is active.
- "+ Tambah ..." dialog: Kode (pre-filled suggestion, required), Koordinat, Kota, Wilayah (pre-filled), MOR and Paket shown
  read-only. Then the owner step with the PT's owner pre-selected (the existing `akun_lama` path), then Tambah PC.
- Paket select: changing it refetches `daftar` so the sibling card shows the new value; when the PT has two sites the
  confirm text says it applies to both.
- `buat_pemilik` / `_pemilik_lama`: "already owner of this site" is judged per site kind (the PT's BPT owner may take the
  SPBE role of the same PT); a new or other account is refused while the company has another enabled owner
  (new text naming that owner: use "Pakai akun pemilik PT ini").

### Deactivation per site

- `aktifkan(plant_floor, aktif)` replaces `aktifkan(company, aktif)` (the bundle is its only caller; change both). It sets `bpt_nonaktif` on that one Plant Floor.
- Disabled on 0: that site's operators (users scoped to that Plant Floor; a hand-made operator with only a Company permission too, fail closed), that site's PCs
  (PC BPT by `bpt_mesin_bpt`, PC SPBE through its gate row), its waiting codes; the owner only when it has no active
  site left anywhere (`SQL_PERUSAHAAN_HIDUP` becomes per site). 1 brings back only the marked ones, as today.
- `akun.bengkel_nonaktif`: an operator is refused when any of ITS sites is deactivated (not any site of its company); an
  owner when none of its sites is active.
- `_nonaktif`, `_lantai`, `SQL_NONAKTIF` users (`buat_pemilik`, `akun_pemilik.simpan_user`, `perangkat.tambah`): judged
  on the site in question (for `akun_pemilik.simpan_user`, the operator's site).
- Keep the locking order (Company row first) and the atomicity rules of `bengkel.md`.

### Scope (`bpt/peran.py`, `bpt/akses.py`, `bpt/stok.py`, `bpt/pengguna.py`)

- `atur`: root Warehouse permission only when the user holds Pemilik BPT or BPT User.
- `akses.TANPA_CAKUPAN`: `stok`, `kirim` for both SPBE roles (locked on the Setelan Akses screen, never `boleh`).
- `stok.ensure_masters`: fill `warehouse` on BPT Plant Floors only.
- `pengguna.sebelum`: refuse an operator site whose `bpt_jenis` does not match the picked role.

## Checks the builder adds (replayed, rolled back)

- `bengkel._check`: `tambah_lokasi` both directions (names, code suggestion refused when taken, stations 19 / 8, gate
  row linked, MOR and coordinates inherited, refused for a second site of a kind, refused on unknown company), the owner
  step (same owner takes the second role; another e-mail refused), per-site Nonaktif (SPBE off: its operator and PC off,
  BPT operator, PC and owner on; both off: owner off; reactivation), package change hits both sites.
- `peran._check` (or a new `_cek_dua_lokasi`): in one Max company with a BPT and an SPBE, the SPBE operator lists no Stock
  Entry, Stock Ledger Entry, Delivery Note, Customer, Warehouse or Bin and no BPT Workstation/Downtime; the BPT operator
  no SPBE Workstation; the owner reads both sites; `kondisi_situs` unchanged.
- `akses._check`: the two SPBE roles are locked on `stok`/`kirim`.
- `pengguna._check`: BPT User on an SPBE site refused, and the reverse.
- Run `/run-checks` for what changed, the `leak-hunter` agent on the diff, then `docs-sync`.

## Left to the builder

Exact texts of new messages (Indonesian, short), the dialog layout details and how the chip scrolls.
