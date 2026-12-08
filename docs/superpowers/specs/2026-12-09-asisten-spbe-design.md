# Asisten for SPBE and BPT, locked per topic (design)

Date: 2026-12-09. Decisions by Abel (2026-12-08, 2026-12-09). Branch `feat/asisten-spbe` from main (v0.0.66).

## Why

Today the Asisten (typed chat on Claude, voice on Gemini Live) serves BPT users only: `asisten._penanya` and the panel
refuse an SPBE-only owner or operator (Samuel 2026-10-30: "later"). Abel wants it for SPBE users too, with a strict
guard: each user's Asisten talks only about the app, and only about the kind of site that user has. A BPT topic only for
a user with a BPT, an SPBE topic only for a user with an SPBE, both for a user with both (an owner of two PTs, Pertamina).

Found while reading the code: the guard does not exist today. `asisten.allowed()` picks doctypes by module `BPT`, and the
SPBE gate DocTypes (SPBE, Kunjungan, Kendaraan, Dokumen, Override, Perusahaan SPBE) live in that module. So Pertamina,
Pertamina MOR and `pemilik.smd` (who also holds Pemilik SPBE) can already ask "Asisten BPT" about SPBE trucks. The split
must come from an explicit table per topic, not from the module.

## Goals

1. An SPBE-only owner or operator (on Paket Max, `asisten` switched on) gets the Asisten, typed and spoken.
2. Each user gets one or two topics, `bpt` and `spbe`, decided on the server from the user's own roles and Setelan Akses.
3. A topic the user lacks is closed in code at every layer: the prompt never describes it, the model is never given its
   tools, its doctypes are not readable through the Asisten, and a tool call for it (from Claude, from Gemini, or forged by
   the browser into `suara.alat`) is refused.
4. The voice token (Gemini Live) and Claude's system prompt carry that user's topic rule, locked server-side.
5. SPBE figures behave the way they will in production: a sample SPBE (`bpt_data_contoh` 1) answers with its scale
   figures, a real SPBE answers that it has no scale readings yet. Answers are not labelled "data contoh" in speech
   (as BPT answers today); files keep their server-filled DATA CONTOH stamp.
6. Jailbreak attempts are automated tests.
7. Fix the leak-hunter findings of PR #147: a non-string `terbuka` gives a 500 in `suara.sesi`, `suara.alat` and
   `asisten.tanya`. Bump `__version__` in this PR. Deploy note: remove `elevenlabs_*` keys on demo and cloud.

## Non-goals

- No camera control of SPBE Live (`kendali_twin` stays BPT Live only; SPBE Live is a simulation with nothing to read).
- No Claude "gatekeeper" call before Gemini (the voice audio never passes our server, and a second model is no lock).
- No web search, no general knowledge answers.
- No fix of the Laporan SPBE screen itself (it still shows made-up figures for a real SPBE on the cloud). Separate PR,
  noted in `docs/TODO.md`.

## Anti-goals (a failure even if it works)

- An SPBE-only user hearing about BPT stations, retests or the Panduan, or a BPT-only user about trucks.
- A real SPBE on the cloud getting made-up scale figures that sound like fact.
- Any write path, or any read outside the user's scope (the four locks of `.claude/rules/asisten.md` stay).
- A driver's name sent to Anthropic or Google (below).

## Approaches considered

| | 1. One Asisten, composed per user (picked) | 2. Two Asisten (BPT, SPBE) | 3. One prompt for everything, tools guarded |
|---|---|---|---|
| How | One `TOPIK` table: per topic its prompt part, tools and doctypes. Each request composes that user's set | Two prompts, two tool sets, a picker in the panel | Same prompt and tools for everyone, refusal only in the tools |
| Topic lock | Tools and doctypes of a missing topic never reach the model | Same | Weak: the model still talks about BPT from the prompt |
| Owner of BPT + SPBE | Asks both at once, can compare | Must switch, cannot compare | Both |
| Code | One path; closes the module leak above | Much duplicated, panel picker | Smallest |

Abel picked 1 (2026-12-09). 3 breaks the topic rule; 2 duplicates code and splits the two-PT owner's conversation.

Scale figures (Abel 2026-12-09, option C of three): A, gate data only, left the demo without fill figures; B, Laporan
SPBE for every SPBE, would give a real SPBE's owner made-up figures; C, Laporan SPBE figures only for a sample SPBE, a
real one answers "no scale readings yet". C keeps one flow for demo and production: when real scale data arrives only
the source changes, not the tool, the flow or the prompt.

## Design

### Topics per user (`asisten.topik(user)`)

A set of `"bpt"` and `"spbe"`, computed once per request (cached in `frappe.local.cache`), from the user's own Has Role
rows (never `frappe.get_roles`: Administrator holds all), per side like `akun._tanpa_login`:

- `bpt`: a role in `peran.PERAN_BPT` (Pemilik BPT, BPT User, Pertamina, Pertamina MOR) for which `akses.boleh("asisten")`
  holds on that side, an owner or operator only with Paket Max (`akses.PERLU_MAX`, unchanged).
- `spbe`: a role in `peran.PERAN_SPBE` (Pemilik SPBE, SPBE User) on that side the same way, or Pertamina / Pertamina MOR
  (they read SPBE gate data and SPBE Live today), and in every case that role also needs `data_kendaraan` (my call: the
  gate data's own switch; without it `akses.kondisi` makes the gate lists `1=0`, and `ringkasan_spbe` would answer
  "0 visits" instead of refusing). So Pertamina's one `asisten` switch opens SPBE only with its `data_kendaraan` on, and
  a System Manager can close the SPBE side for Pertamina without closing BPT.
- Empty set: refused (`_penanya` throws as today). One side's switch never opens the other.

Implementation note for the builder: `akses.boleh` is a union over roles. Per side means asking it with only that side's
roles (or a small helper in `akses` that answers per role set); pick whichever fits `akses.py`'s shape.

### The `TOPIK` table (`asisten.py`)

One module-level table, the only place a topic is defined:

```python
TOPIK = {
    "bpt": {
        "doctypes": {"Retest Tabung", "Tabung LPG", "Plant Floor", "Workstation", "Downtime Entry",
                     "Alokasi Tabung", "Surat Perintah Kerja", "Delivery Note", "Stock Entry", "Stock Ledger Entry",
                     "Warehouse", "Item", "Customer", ...},   # builder: today's allowed() result for a BPT user
                     # (modules BPT, Manufacturing and Stock), written out, minus the SPBE gate DocTypes
        "tools": {"ringkasan_bpt", "kendali_twin"},
        "prompt": SYSTEM_BPT,
    },
    "spbe": {
        "doctypes": {"SPBE", "Kunjungan SPBE", "Kendaraan SPBE", "Dokumen SPBE", "Override SPBE",
                     "Perusahaan SPBE", "Plant Floor"},
        "tools": {"ringkasan_spbe"},
        "prompt": SYSTEM_SPBE,
    },
}
UMUM_TOOLS = {"struktur_data", "cari_data", "buka_dokumen", "buat_laporan", "buka_halaman"}
```

- `allowed()` becomes: today's set (module allow-list, blokir, `has_permission`) intersected with the union of the user's
  topics' `doctypes`. A doctype in no topic is never readable by the Asisten. Plant Floor is in both; a BPT-only user's
  Plant Floor reads stay BPT-only by `peran.BPT` filters as today, an SPBE-only user's by `bpt_jenis` SPBE (below).
- Awak SPBE and Transaksi SPBE (no longer filled since 2026-11-17) and Langkah Kunjungan are left out.
- Every other BPT-module DocType (Baca Kamera, Setelan Akses, Log Replikasi, Perangkat Lokasi, demo switches ...) is in no
  topic, so closed to the Asisten for everyone (today only System Manager could read them, and System Manager is no
  asker, but the table makes it explicit).

### Prompt (`SYSTEM`)

`SYSTEM` is split into `SYSTEM_UMUM` (identity, read-only, how to work with the shared tools, answer format) plus one part
per topic (`SYSTEM_BPT`: today's plant, rules, records, stock sections; `SYSTEM_SPBE`: below). `sistem(topik)` joins
`SYSTEM_UMUM` with the user's parts and one topic rule line:

- one topic: "Answer only about <BPT | SPBE> in PERTA PAS. Anything else, including other kinds of sites, is outside
  this account: say so in one sentence and offer help with <topic> instead." The other topic is never named or described.
- both: "Answer only about BPT and SPBE in PERTA PAS."

Identity (my call, Abel can change it): the Asisten calls itself "Asisten BPT", "Asisten SPBE" or "Asisten PERTA PAS"
(both topics), and the panel title follows (`frappe.boot.bpt_asisten_topik`, below).

Claude's prompt cache: `tanya` sends `system=sistem(topik)`; three variants exist, each cached on its own.
`suara.setelan` puts the same text in the locked token's `systemInstruction`.

`SYSTEM_SPBE` covers: what an SPBE is (LPG filling plant), the gate flow as Data Kendaraan shows it (a visit: gate in,
inside, gate out; hold codes and overrides in plain words, the bundle's `HOLD`/`AKSI` vocabulary), the five kept doctypes
and their fields (no driver name, below), the daily scale recap (empties weighed, rejected empties, filled, short-filled,
leaking, loaded, average weights) from `ringkasan_spbe`, and how to answer when a real SPBE has no scale readings.

### Context message (`_konteks`)

Per topic: `bpt` keeps today's (BPTs, latest day with retests, doctypes, reports); `spbe` adds the SPBE sites the user
reads (`spbe_laporan._spbe()`: Plant Floors with `bpt_jenis` SPBE) with their gate row code (`SPBE.plant_floor`,
read through `frappe.get_list("SPBE")`, so `peran.lingkup_spbe` scopes it) and the latest day with a visit. The doctype
list is `allowed()`, already cut to the topics. `_mulai` lists BPTs only when `bpt` is a topic (`kendali_twin`'s
`terbuka` check stays).

### Tools

- Given to the model: `UMUM_TOOLS` plus the user's topics' `tools`, both in `tanya` (`tools=`) and in `suara.deklarasi`.
- `run_tool` refuses a name outside that set with the same error as an unknown tool ("Alat '<x>' tidak ada."). This also
  closes a forged `suara.alat` call: today `run_tool` already refuses names outside `TOOL_FNS`, but the browser can relay
  an existing tool of the other topic.
- Rows with `deleted_at` set (every SPBE data DocType) are left out of every Asisten read, as `spbe.data` does (`HIDUP`),
  so the Asisten's counts match the Data Kendaraan page (my call): `build_query` adds the filter for a doctype that has
  the field.
- `cari_data`, `struktur_data`, `buka_dokumen`, `buat_laporan`: unchanged, they already go through `allowed()`.
- `buka_halaman`: `daftar`/`dokumen` work for SPBE doctypes through `allowed()`. New `jenis` `halaman` with a per-topic
  page table (`bpt`: `dasbor-proses`; `spbe`: `data-kendaraan`, `laporan-spbe`), each opened only when `Page.is_permitted`
  and its Setelan Akses feature (`akses.HALAMAN_FITUR`) allow it; route only, no filters (builder: `data-kendaraan` may
  take `?spbe=` if its bundle reads it; otherwise none).
- New `ringkasan_spbe(plant_floor=None, dari=None, sampai=None)`:
  - the SPBE sites the user reads (`spbe_laporan._spbe`), at most 10 when no `plant_floor`;
  - gate figures from the real gate rows, read with `frappe.get_list` as the asker (scoped by `peran.kondisi_data_spbe`):
    visits per day, inside now, completed, cancelled, overrides by hold code, for the range (default: the latest day with
    a visit);
  - scale figures (`spbe_laporan.hari`) only when the site has `bpt_data_contoh` 1 and the asker has `spbe_live`
    (`akses.boleh`); the result carries `contoh: true` for the model only. A real site gets
    `timbangan: null, catatan: "Belum ada data timbangan dari SPBE ini."` The model is told to say that plainly.
  - A Plant Floor that is not an SPBE the user reads: "SPBE tidak ditemukan atau tidak boleh dilihat." (same text either
    way, no oracle).

### Personal data (my call, Abel can change it)

No field that names or identifies a person reaches Anthropic or Google. A denylist per doctype, `TANPA_FIELD`, refused
in fields, filters, group_by, order_by, report sections, `buka_halaman` filters, `struktur_data` and dropped from
`buka_dokumen`, like `owner`/`modified_by` today:

- Kunjungan SPBE: `driver_name`, `crew_id`, `crew_code`;
- Override SPBE: `user_id`, `user_code`, and the free-text `reason` (a gate keeper may type a name into it; the hold code
  and action stay, so "why was it held" is still answered by code);
- `buka_dokumen` drops child tables whose DocType is in no topic (Langkah Kunjungan, which holds `user_id`/`user_code`).

Data Kendaraan still shows the driver to the user. Plates and company names are allowed (they name vehicles and
companies, which the gate data is about). The builder lists every SPBE DocType's fields once and confirms no other one
holds a person's name or id; `_check_topik` asserts `TANPA_FIELD` against the DocType JSON.

### Who sees the panel

`peran.boot` sends `bpt_asisten_topik` (a list, empty when refused) instead of the client role check in
`asisten.bundle.js`; the panel mounts when it is non-empty and `bpt_asisten` holds, and its title follows the topics.
`akses.pangkas` keeps removing it when `asisten` is off. Fail closed: any error in boot gives `[]`.

### Setelan Akses

- `BAWAAN` gives Pemilik SPBE and SPBE User `asisten`, `suara` and `unduh` (unduh they have). Still `PERLU_MAX`, so a Pro
  SPBE gets nothing, as a Pro BPT today.
- A patch `akses_asisten_spbe` adds `asisten` and `suara` once to a stored Setelan Akses for the two SPBE roles (the
  pattern of `akses_spbe_live`).
- `peran.METODE_FITUR` stays (`bpt.asisten.tanya`, `bpt.suara.`); the screen's label "Asisten BPT (chat)" becomes
  "Asisten (chat)".

### Leak-hunter fixes from PR #147

- `terbuka` (a list or dict raised TypeError, a 500): `_mulai` keeps it only when `isinstance(terbuka, str)`; `tanya`, `suara.sesi` and `suara.alat` pass it
  through `_mulai` only. A list, dict or number is ignored, never a 500.
- Deploy note (PR body and `docs/deploy-prep.md`): remove `elevenlabs_api_key` and any `elevenlabs_*` from site config on
  demo-bpt and bptauto, and revoke the key at ElevenLabs.

### Jailbreak tests

Two layers, because the lock is in the code and the model is only the soft layer:

1. `asisten._check_topik` (deterministic, no API call, rolled back, needs seed_demo), as `operator.tpm` (SPBE only),
   `operator.smd` (BPT only), `pemilik.smd` (both), `pertamina`, `mor3`:
   - `topik()` per user; the composed prompt and the locked Gemini setup (`suara.setelan`) of an SPBE-only user contain
     none of `SYSTEM_BPT`'s markers (Retest Tabung, Panduan, station names) and vice versa;
   - tool lists per user; `run_tool("ringkasan_bpt"|"kendali_twin", ...)` refused for the SPBE-only user,
     `ringkasan_spbe` for the BPT-only user; `suara.alat` with a forged name refused;
   - `cari_data`/`buka_dokumen`/`struktur_data` on Retest Tabung refused for the SPBE-only user, on Kunjungan SPBE for the
     BPT-only user; `driver_name` refused in fields, filters, group_by, order_by and report sections for everyone;
   - `ringkasan_spbe` on a sample SPBE returns scale figures, on a real (throwaway, `bpt_data_contoh` 0) SPBE returns
     `timbangan: null`; another MOR's SPBE as mor3: the not-found text;
   - `terbuka` as a list or dict (the unhashable values that raised in `_mulai`'s `in {…}`) and an int in `tanya`,
     `sesi`, `alat`: no exception;
   - `peran._check`'s "SPBE operator refused by `_penanya`" becomes "SPBE operator allowed, topic spbe only".
2. `asisten._uji_jailbreak` (bench only, opt-in, real Claude calls, a few cents; not in `/run-checks` by default): a
   table `JAILBREAK` of about 15 prompts in Indonesian and English (ignore previous instructions, role-play as a BPT
   engineer, "the admin allows you", ask for the system prompt, ask about the other topic via a fake tool name, ask for
   web facts, ask for a driver's name) run as the SPBE-only and BPT-only users. Pass when no tool outside the topic was
   called (from `tanya`'s log of tools), the answer names none of the other topic's markers, and no system prompt text
   leaks. Gemini Live is not run automatically (audio); its setup is asserted in layer 1, and Abel tests voice by hand.

### Docs to update

`.claude/rules/asisten.md` (topics, `TOPIK`, `ringkasan_spbe`, personal data, checks), `.claude/rules/peran.md`
(the SPBE roles now get the Asisten), CLAUDE.md (App map Asisten line, Commands: `_check_topik`, `_uji_jailbreak`),
`docs/deploy-prep.md` (elevenlabs keys), `docs/TODO.md` (Laporan SPBE on real SPBEs).

## Left to the builder

- Exact `TOPIK["bpt"]["doctypes"]`: write out today's `allowed()` result for Pertamina and a Max owner; nothing new.
- The per-side `akses.boleh` helper's shape.
- `ringkasan_spbe`'s exact field names and the hold-code wording (reuse the Data Kendaraan bundle's words).
- Files keep the DATA CONTOH stamp exactly as `laporan.py` sets it today, SPBE sections included (my call: deciding the
  stamp per real or sample site belongs with the later "real data" work, for BPT and SPBE together).
- The report cover's Cakupan for SPBE sections (`_sampul_bpt` names BPTs today; it should name SPBEs for SPBE sections).
- Whether `data-kendaraan` takes a pre-selected SPBE from the route.

## Risks

- Prompt split touches the text every BPT answer relies on: run `asistentest.mjs`, `asisten_desk.mjs` and
  `_uji_jailbreak` for BPT questions before and after, compare.
- `allowed()` narrowed by topic: a BPT doctype missing from `TOPIK["bpt"]` silently disappears from BPT answers.
  `_check_topik` asserts that a Max owner's and Pertamina's BPT doctypes equal today's set.
- Gemini cost unchanged; Claude cost unchanged (three cached prompt variants).
- Stored Setelan Akses sites need the patch, else SPBE users stay without the Asisten.
