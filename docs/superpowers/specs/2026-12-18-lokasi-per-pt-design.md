# Lokasi page by PT (design, approved by Abel 2026-12-18)

## Why

The Lokasi page (route `bengkel`, `bpt/bengkel.py` + `bpt/public/js/bengkel.bundle.js`) shows one card per site under
tabs BPT and SPBE. Each card mixes PT matters (package, owner, "+ Tambah SPBE/BPT") with site matters (PCs,
deactivation), and a PT with two sites shows two cards joined by a "juga punya ..." chip. Abel finds it mixed and hard
to read. Goal: easy to understand, nothing mixed.

## Design

One page, two views. No second page: monitoring PCs is the existing PC Lokasi list (Perangkat Lokasi).

1. **PT list** (`/desk/bengkel`): no tabs. One row per PT: name, its sites (`BPT UJB`, `SPBE UJBS`; a deactivated
   site greyed), package, PCs active/total. Search over PT name, code, town. The count tiles may stay. One primary
   button **PT Baru**, whose dialog first asks the first site's kind (BPT or SPBE) and then runs today's BPT Baru or
   SPBE Baru flow (`buat_bengkel` / `buat_spbe`). "+ Daftar SPBE" and "Tambah PC SPBE" (old gate rows without a site)
   stay reachable from the list's toolbar.
2. **PT view** (`/desk/bengkel?pt=<Company>`, a refresh or a shared link reopens it; "← Semua PT" goes back):
   - Header: PT name, Paket select (`ubah_paket`), owner e-mail(s) with Reset OTP or + Tambah Pemilik.
   - One section per site (BPT first): `BPT UJB · Kota Bandung · MOR 3`, Nonaktifkan / Aktifkan lagi (per site,
     `aktifkan(plant_floor)`), Operator: their e-mails (or "Belum ada"), PCs with today's rows and "+ Tambah PC"
     (an SPBE site without a gate row: "+ Daftarkan Gerbang").
   - A PT with one site gets "+ Tambah SPBE" / "+ Tambah BPT" below its section (`tambah_lokasi`, today's dialog).
3. Remove the "juga punya ..." chip and the BPT/SPBE tabs.

## Server

`daftar` stays the one read. Add the operators' e-mails per site (today only a count: `operator`), e.g. `operator_email`
list, from the same `_pengguna_peran` scope; keep the count. Update `KUNCI_BARIS` and `bengkel._check`. Nothing else
changes: the one-BPT-one-SPBE rule, every whitelisted method, the dialogs (Tambah PC, Pemilik, Tambah SPBE/BPT).

## Left to the builder

Grouping the cards by `company` in the browser from `daftar`'s `bengkel` + `situs_spbe` rows; layout and styling within
the page's existing CSS; live refresh (`perangkat.kabar`) keeps working on both views.

## Tests

`bench --site bpt.localhost execute bpt.bengkel._check`, `tools/bengkel_dua_desk.mjs` rewritten for the PT list and PT
view (CRAWL_SITE=cloud.localhost), `tools/developer_desk.mjs`, `tools/e2e_salinan.sh` check 10 selectors. Docs:
`.claude/rules/bengkel.md` (Layout, Two sites), CLAUDE.md line on page `bengkel`. Version 0.0.108.
