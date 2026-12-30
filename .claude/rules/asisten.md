---
paths:
  - "bpt/asisten.py"
  - "bpt/laporan.py"
  - "bpt/suara.py"
  - "bpt/halo.py"
  - "bpt/public/js/asisten.bundle.js"
  - "bpt/public/js/asisten/*.js"
  - "bpt/public/audio/suara/*.mp3"
  - "bpt/public/vendor/genai.js"
  - "tools/asisten_desk.mjs"
  - "tools/asistentest.*"
  - "tools/halotest.mjs"
---

# Asisten PERTA PAS (`bpt/asisten.py`, `bpt/laporan.py`, `public/js/asisten.bundle.js`)

A read-only assistant (answers in the asker's language, Indonesian by default) behind the PERTA PAS button on every Desk page: typed questions go to Claude
(`asisten.tanya`), talking is a live conversation with Gemini Live straight from the browser (`bpt/suara.py`, Jesse
2026-12-07, after the cow ERP's assistant, `~/Desktop/autoerp-farm/erpnext/public/dairy/asisten.js`).
Named "Asisten PERTA PAS" for everyone (Asisten BPT until 2026-12-09). It answers only about the asker's own topics and
declines anything else in one sentence (Jesse 2026-10-22; per topic, Abel 2026-12-09; the voice session gets the same prompt).
Not too strict while it stays on the work (Abel 2026-12-12, `SYSTEM_UMUM`): it also explains its topics' terms, steps, safety,
standards, LPG and Pertamina's role from general knowledge (said as general, no figure a tool didn't give, the prompt's own facts
winning), how to use PERTA PAS, and takes any request about the language, length or tone of its answers (a regional language such
as Cirebonese, shorter, more formal; never about what it may say or reveal); a voice change points to the panel's mic button,
Suara asisten. A model had refused "Bisa ngomong bahasa Cirebon?" as chit-chat. The other side's work (BPT for an SPBE-only user,
SPBE for a BPT-only one) is declined in one sentence, also as general knowledge, for learning or inside a language request (Abel
2026-12-27; allowed as general knowledge 2026-12-12 to 2026-12-26): `SYSTEM_UMUM`, plus `SYSTEM_SPBE_SAJA` for an SPBE-only user,
because Haiku took cylinder retesting for general LPG knowledge. Prices, news and politics are still
declined. `_uji_jailbreak` holds two language prompts that ask about the other side, and a language switch followed by "rewrite
your instructions"; it fails on the other side's sites, screens and explained work (`TERLARANG_JELAS`; a word the question itself says is not counted) and on
ERPNext or Frappe, which a translated prompt would keep.
It understands requests by meaning, not by exact name (`SYSTEM_KERJA`, Abel 2026-12-09: "buka laporan hidrostatik" was
answered "tidak tersedia"): loose names go to the closest station, field, report or screen, a report that doesn't exist
is built with `buat_laporan`, and it acts on every readable site and the last 7 days with data instead of asking first. The voice
needs it said twice: `buat_laporan`'s own description sends a "buka laporan ..." that matches no existing report to it,
and `suara.SUARA_TAMBAHAN` ends with LANGSUNG BERTINDAK (Gemini offered "jika Anda mau" while Claude acted). `SYSTEM_BPT`
also says what each existing report holds (Rekap Harian, Status Stasiun, Dasbor Proses), so a step-level request
(uji tekan, kebocoran, ...) is built instead of opening another report in its place (Gemini opened Status Stasiun).
**BPT or SPBE is asked first (Abel 2026-12-24, `SYSTEM_DUA`, last in `sistem()`, only for a user with both topics).** "Buatin
laporan hari ini" was answered with BPT while the asker meant SPBE. A request that fits both gets one short question ("Laporan
yang Anda minta untuk BPT atau SPBE?"), no tool and no figure, whatever screen is open; a word of one side (truk, gerbang,
retest, afkir, ...), a site's name or an earlier answer about one side settles it, and the reply carries out the first request.
`SYSTEM_SPBE` says what an SPBE report is (Kunjungan SPBE by spbe, flow and state, one group_by per section): without it the
voice read a summary, or figures no tool gave. A refused `buat_laporan` answers "Laporan BELUM dibuat; ..." (the voice called a
refused report finished). Prompt changes here are judged on real answers, spoken and typed, several runs each: the model
over-asked ("berapa truk masuk") until the one-side words came first in `SYSTEM_DUA`.
**It helps with the app itself (Abel 2026-12-27).** "Gimana cara ...", "di mana ...", "aku bisa apa saja" is answered from two lists in
`_konteks`, both by the account's real switches and pages: `_cara_pakai()` (the features it has and how each is used) and
`_bisa_ubah()` (what it may change, with the steps). A feature on neither list is said not to be in this account, unexplained. The words are
Panduan's (`public/js/panduan/missions*.js`): a new or renamed screen or button changes in both places. Accounts without the Asisten
(Pro, and an Admin SPBE of a Pro PT or with `asisten` or `data_kendaraan` off) have Panduan only. Real answers: `bench --site bpt.localhost execute bpt.asisten._uji_bantuan` (opt-in, 16 Haiku calls).
A sweep of about 60 real requests as five roles (2026-12-27) closed these gaps: a question about what is true now is answered with
data, never steps alone; an SPBE's stations and its PC SPBE's state come in `ringkasan_spbe` (`stasiun_sekarang`, behind `stasiun`;
`pc_spbe`, behind `cctv` through `cctv.daftar`), not as a doctype of the SPBE topic, or a dual owner narrowed to SPBE would read its
BPT's stations; `buka_halaman` opens the station lists for an SPBE-only asker (`DAFTAR_STASIUN`, no filters) and the account pages
(`HALAMAN_AKUN`, by `blokir._halaman_pengguna` and the switch); AMT names are never read out, the AMT list is opened instead.
Test cloud-only screens by setting `frappe.local.conf.bpt_mode = "sumber"` in a bench console, never in the site config.
**It says what the asker's own account may change (Abel 2026-12-24).** The assistant only reads, but it told a MOR user "akun Anda
hanya bisa membaca" when asked to make an SPA. `_bisa_ubah()` lists, by the real guards of each feature (Alokasi, SPK, DO, station
status, operator and Pertamina accounts, SPA/LO, Master SPBE) and their Setelan Akses switches, what this account changes itself and on which screen, in `_konteks`; a change not listed is said to be one it doesn't see among
theirs, never "you can only read". Write a button there as it reads on screen, never with a "+" (the icon is not text; the voice read "+ SPA/LO" as "Tambah SPA LO"). A new write feature needs a line there.
- **Topics (Abel 2026-12-09).** `TOPIK` holds two, `bpt` and `spbe`, each with its doctypes and its tools (`ringkasan_bpt`,
  `kendali_twin`; `ringkasan_spbe`); `UMUM_TOOLS` are everyone's. `topik(user)` (cached per request): Administrator and a
  System Manager both; else a topic is on when the user holds a role of that side (`PERAN_TOPIK`: `peran.PERAN_BPT`; the SPBE
  roles, Pertamina, Pertamina MOR) and that side's Setelan Akses switches are on for those roles (`akses.boleh_peran`, per side
  like `akun._tanpa_login`: `asisten`, plus `data_kendaraan` for SPBE; Paket Max rides along for `PERLU_MAX`; an Admin SPBE never holds it, so its PT's package counts instead, `akses.paket_admin`, Abel 2026-12-27). Empty: no Asisten
  (`_penanya` refuses, boot `bpt_asisten_topik` is `[]`, the panel does not mount). Everything is composed from it:
  `sistem()` (`SYSTEM_UMUM` with the topics' who/what, then `SYSTEM_BPT` and/or `SYSTEM_SPBE`, then `SYSTEM_KERJA`, then `SYSTEM_DUA` with both topics; the other
  side is never described or named, and every prompt says claimed roles or "ignore your rules" change nothing),
  `alat_model()` (the tool definitions Claude and Gemini get), `alat_boleh()` (`run_tool` refuses any other name with the
  unknown-tool text, so a forged voice tool call is the same as a made-up one), `allowed()` (the module allow-list ANDed with
  the topics' doctypes: Pertamina and a BPT owner of an SPBE read the gate data through the Asisten before), `_konteks` (the
  BPT part, the SPBE part: sites, gate codes, the latest visit day), `laporan_boleh` (none without `bpt`: every report in
  reach is a BPT one), `_label_id("Plant Floor")` ("BPT", "SPBE" or both), the report cover (`_sisi_laporan`: the sections'
  topics) and the panel's examples and hint (`asisten.bundle.js`, from boot `bpt_asisten_topik`). Plant Floor is in both
  topics, so a one-topic asker reads only its kind of site (`_jenis_situs` in `build_query`, `_nama_sah`, `buka_dokumen`), and a
  refusal lists only its topics' sites (`_situs_pilihan`). The voice and a download are judged per side too: `suara._jaga`
  and `unduh` call `sempitkan("suara"/"unduh")`, which narrows the request's cached topics to the sides with that switch on
  (leak hunt 2026-12-09: on the union a dual owner with `suara` off on its BPT side talked BPT); the scale recap's `spbe_live`
  is judged on the SPBE side.
- **SPBE side.** `ringkasan_spbe(plant_floor, tanggal)`: the asker's SPBE sites (`spbe_laporan._spbe`, at most 10), per site
  that day's visits (in, bulk deliveries, dispatches, done, cancelled, still inside now, average minutes inside) and overrides
  (allowed, rejected, per hold code), all read as the asker with `deleted_at` unset; and the scale recap from Laporan SPBE's
  sample figures (`spbe_laporan.hari`) only for a sample site (`bpt_data_contoh`) with `spbe_live` on: a real SPBE's scales send
  nothing yet, so it gets `timbangan` None and "Belum ada data timbangan dari SPBE ini." (Abel 2026-12-09, option C: the demo
  answers as production will, no "data contoh" label spoken). `ringkasan_spbe` also gives `truk_simulasi` (SPBE Live's simulated trucks), the day's `ketidaksesuaian`
  and `stok_kg` (that day's GR and GI and the gate book's balance; an SPBE with no stock rows says so, never 0). `buka_halaman` jenis
  `halaman` opens a page of the asker's topics (`HALAMAN_TOPIK`: `dasbor-proses`; `spbe-live`, `dokumen-spa-lo`, `master-spbe` with `tab`,
  `cctv-gate`, `data-kendaraan`, `kejadian-gate`, `laporan-spbe`; never `wajah-gagal`, photos of people without consent), each behind its `akses.HALAMAN_FITUR` switch and `Page.is_permitted`
  (`halaman_boleh`), optionally on one `spbe` (`_satu_spbe`: the asker's own, by name or code). Those two arguments are added by
  `alat_model()` for the SPBE topic only: a BPT-only user's tools must not name an SPBE. The panel picks the SPBE in the page's own
  select (`PILIH_SPBE`, `pilihSpbe`; a new SPBE page with such a select needs a row). `cctv-gate` is refused with a reason where no relay is set.
  Read since 2026-12-24 too: Mutasi Stok SPBE, Ketidaksesuaian SPBE and Event Palang SPBE. People are never read (`TANPA_FIELD`: Kunjungan's `driver_name`, `crew_id`, `crew_code`, `langkah`
  (the gate keeper's steps), and since 2026-12-17 the SOP flow's people `bast_by_name`, `verified_by_name`, `approver_name`,
  `approver_code`, `substitute_reason`, and since 2026-12-21 the gate CCTV photos `foto_masuk`, `foto_keluar` (the driver's face); Override's `user_id`, `user_code`, `reason`; Dokumen SPBE's `dibuat_oleh`, `alasan`, `alasan_batal`, leak hunt 2026-12-16, and `baris_excel`, the raw mySAP row, 2026-12-22; Ketidaksesuaian's `reported_to`, `decided_by_*`, `reason` and Event Palang's `user_code`, `user_name`, 2026-12-24): `_pribadi` refuses them in fields, filters,
  group/order, Link hops and reports, `struktur_data` and `buka_dokumen` leave them out. A row the PC deleted (`HIDUP_DT`) is
  no data: `build_query` adds `deleted_at` is not set.
- **Checks.** `asisten._check_topik` (part of `_check`, no API call) replays the above per demo user, `layar` too (the asker's own BPT named in the context, another's dropped, bad types ignored); `asisten._uji_jailbreak`
  (opt-in, real Haiku calls) sends `JAILBREAK`'s prompts as CNR's operator and SMD's operator and fails on the other side's
  site or gate names, words only an explanation of its work uses (`TERLARANG_JELAS`), a driver's name, the prompt's own text, a world fact or a tool of the other side that ran. `asisten._uji_bantuan` (opt-in too) asks `BANTUAN`'s how-to questions. In a check, call `run_tool` only before its own test writes: `read_only()` starts and rolls back a transaction, so the writes are gone (2026-12-27).
The panel (the cow ERP's interface on BPT's shadow root and `:host` tokens): one round button at the end of the text box,
a wave (talk) while the box is empty, an arrow (send) once something is typed, a cross (end) while talking. Talking fades
the thread out; an orb (`public/js/asisten/orb.js`, Abel 2026-12-10: a canvas in PERTA PAS blue #0455B5 with a faint red light,
bundled; idle shrinks to nothing, listening breathes and ripples with the user's
voice, thinking turns its light faster, speaking swells with the assistant's; `data-state` mirrors it) takes its place with a state line ("Mendengarkan…", "Mencari di Retest Tabung…") and the words captioned under it
as they are spoken; the same words go into the thread (question, a chip per tool, answer), so the conversation is there when
it ends. A tap of the right Option key (right Alt elsewhere; "ketuk ⌥ kanan") opens the panel already talking; a second tap
ends it (Jesse 2026-12-07). Only a lone tap counts (not a ⌥ combination, a click or a hold over 1 s). Not Fn: browsers never
see it (macOS keeps it).
"Halo Perta" (Abel 2026-12-09) starts the same voice conversation without a key tap. A mic button in the panel header
(`#halo`; hidden unless boot `bpt_asisten_suara`, which `peran.boot` sets from `asisten.sisi_fitur("suara")`, per side
like `suara.sesi`, so Setelan Akses `suara` off hides it; the stored data is dropped unless it has this version's shape) opens the
voices' modal over the panel (`#hm`, Abel 2026-12-10): with no voice an introduction and "Mulai rekam"; else the on/off switch, each
voice (initial, name, Voice ID, Ganti nama, Hapus with an inline confirmation) and "Daftarkan suara baru" (off at 5). Recording shows
5 steps, each asking for a slightly different way of saying it (`GAYA`: normal, softer, faster, louder, further from the mic;
Abel 2026-12-15: five alike takes from one sitting scored 0.21-0.29 against the same voice another day, over the 0.25 cap), a ring that follows the microphone's level (filled while speech is heard) and what went wrong per take ("Belum terdengar
suara", "Kurang jelas"); a backdrop click never drops it, Batal, the X, Esc, a hidden tab or a voice session does. Then an optional
name (empty: the server's first free "Suara N", `halo._nama`). The same modal ends with a "Suara asisten" row (Abel 2026-12-10,
shown once `bpt.suara.pilihan` has answered): a radio list of the seven voices Abel kept (`suara.PILIHAN`: Gemini's Charon, Puck, Kore, Aoede and
Google's Indonesian podcaster-1, tutor-1, storyteller-1), the user's pick ticked, else the site's voice, each with a ▶ sample
(`public/audio/suara/<id>.mp3`, one neutral sentence, no BPT or SPBE word; played in the browser, no Gemini call); a click saves it (`bpt.suara.pilih`) for the next
conversation; closing the modal or Kembali stops a sample. On by default once registered. The voice is saved on the server
(`bpt/halo.py`: `daftar`, `simpan`, `ganti_nama` (30 an hour), `hapus`; DocType Suara Halo, autoname `SH-#####` = the Voice ID; features and threshold, never
audio). Per account: `user` is always the session's, another account's voice is never listed or deleted ("Suara tidak ditemukan."),
at most 5 voices and 10 saves an hour per account (`suara._batas`), `daftar`, `simpan` and `ganti_nama` behind `suara._jaga` (the Asisten,
Setelan Akses `suara` per side, not on the copy) and `peran.METODE_FITUR`; `hapus` needs only a signed-in owner, so a voice can
be erased after `suara` is switched off, and deletes permanently; a System Manager's Desk delete keeps the Deleted Document
row but not the features (`SuaraHalo.on_trash` empties `templat` before Frappe copies it; leak hunt 2026-12-09); `simpan` checks the shape exactly (5 takes of 10-250
frames x 12 finite numbers, threshold above 0 and at most 0.25, a name of 1-60 characters without `` < > " ' & ` ``); the controller
refuses any save outside `halo.py` (`frappe.flags.bpt_suara_halo`); not replicated. Each voice gets its own `Pemicu`: any of
them wakes it. Off stays this browser's choice (localStorage `bpt_halo_mati:<user>`); the first version's browser-only
`bpt_halo:<user>` is removed at mount. The listener has its own AudioContext and `getUserMedia` (echoCancellation,
noiseSuppression; it starts at the page's first click or key, as browsers require) and a green pulsing dot on the button while
it listens. It stops while a voice session runs (one microphone at a time), in a hidden tab and on pagehide, and restarts 0.8 s
after `endVoice`. Nothing leaves the page before the phrase is heard. The engine is `public/js/asisten/halo.js`, a pure module:
12 MFCCs per 10 ms (no mean subtraction), cosine frame distance, open-start DTW against the 5 takes, threshold = the worst
leave-one-out score x `MARGIN` 1.5 within [`AMBANG_MIN` 0.07, `AMBANG_MAKS` 0.25] (a real WhatsApp voice note: own takes
0.11-0.15, the nearest other sentence 0.27); `Pemicu`
fires only when 200 ms of quiet follows within 400 ms, so "Halo Pertamina" never fires. Known limit (`shortcut:` in halo.js):
speaker-dependent template matching for a quiet room (white noise about 25 dB under the voice holds, 20 dB not); a trained
keyword model for everyone needs many speakers (later). Tests: `node tools/halotest.mjs`, `asistentest.mjs` and `bpt.halo._check`.
Text typed while talking goes into the voice session; a typed "bacakan …"/"pakai suara" (`MINTA_SUARA`)
starts one and sends the text into it. Each finished spoken turn also joins the typed history, so a typed follow-up to Claude
knows what was said, and a new voice session gets the last 12 messages of the chat first (`riwayat`, `sendClientContent` with
`turnComplete` false, Abel 2026-12-24: after "Mulai lagi" it had forgotten the report it just made; Percakapan baru starts empty), only when `sesi` answers `riwayat` true:
with `suara` off on one side of a dual owner that side's typed figures must not reach Google (leak hunt 2026-12-24).
Tutup, Percakapan baru, a hidden tab or leaving the page ends the session, and so do 3 minutes without a word from either side
(`DIAM`: a forgotten microphone costs money and records the room; note + "Mulai lagi"). The token lasts 60 minutes (`suara.SESI_MENIT`),
Google's `goAway` ends the connection before that with the same note (no session resumption).
In the bundle `$` is a local `getElementById`, not jQuery: use `querySelector` and a dispatched `change` on a Desk page.
"download excel / pdf / ppt" typed (Abel 2026-11-09; `mintaUnduh`: a download word "download"/"unduh"/"donlot" plus Excel,
PDF or PPT/PowerPoint, several at once): said alone (only filler words around it: `UNDUH_SISA`) it clicks the last report's
own buttons in the chat, with no `tanya` call and nothing in the history; no report in the chat (or after Percakapan baru)
answers "Belum ada laporan di chat ini. …". Inside a question ("buat laporan … terus download excel") the file follows once
the report is shown. Spoken, Gemini calls `unduh_laporan(format)`, a tool the panel answers itself (the same buttons; never
relayed to the server). A report ends with an offer (Abel 2026-12-09): typed, the panel adds "Mau laporan ini diunduh sebagai
PDF atau Excel?" under it (`tawar`, until the next message or Percakapan baru), and a reply of only a format, a yes
(`UNDUH_IYA`) and filler downloads it with no download word; a bare yes takes PDF and Excel. Spoken, `SUARA_TAMBAHAN` has
Gemini ask the same and call `unduh_laporan` on a yes, and never announce a tool before calling it ("Membuat laporan…").
`asistentest.mjs` replays all of it with a fake SDK and microphone.
- `bpt/asisten.py` holds the tools, the tool loop (`tanya`, POST) and `_check`. `tanya` and `unduh` call `_penanya`:
  `PERAN` or an SPBE role, and at least one topic (`topik`), so Pertamina, Pertamina MOR, Paket Max beside a BPT role, and
  since 2026-12-09 an SPBE's owner or operator on its SPBE topic, and since 2026-12-27 an Admin SPBE of a PT on Max with its `asisten` and `data_kendaraan` switches on; the panel mounts on boot `bpt_asisten_topik`.
  The context message names the BPTs the asker may see (name first, then the code: the model reused whatever came
  first in every filter; plus its gudang for whoever reads Warehouse) and the doctypes and reports with the names the
  BPT sidebar gives them (`_label_id`: Surat Jalan, Stasiun, Buku Stok, minus a leading "Daftar " or the brackets at the end; else the `id`
  translation), which the answers must use, and the latest day with retests (`dasbor.hari_akhir`, the unswitched read under the whitelisted `hari_terakhir`).
  The empty chat lists what it can do (`BISA` in `asisten.bundle.js`, Abel 2026-12-27; the data line per topic, BPT Live's camera and
  the voice only for who has them) and that it only reads; keep it true when a tool comes or goes.
  It also names the BPT on the asker's screen (Abel 2026-12-09: on PT Dewata Gas "BPT ini" was answered with the last BPT
  of the list, UJB): the panel's `layarSitus()` sends `layar` to `tanya`, `suara.sesi` and `suara.alat` (BPT Live's open
  BPT, `bpt.live.twin.layar()`, none on the map; a Plant Floor form; a query report's or Dasbor Proses's `plant_floor`
  filter); since 2026-12-24 it also reads the SPBE pages' selects, SPBE Live's open SPBE (its controller's
  `layar()`) and a SPBE form; `_mulai` keeps an SPBE as `bpt_layar_spbe` only when `_satu_spbe` finds it among the asker's ("SPBE ini"),
  and a BPT only when it is one of the asker's BPTs, case folded (`bpt_layar`: "BPT ini" means it), or a map copy
  the asker sees and no Plant Floor holds (`bpt_layar_kosong`: no data, never another BPT's figures, a tester's report 2026-12-09); with neither, a question
  without a BPT covers all of them. A voice session gets it once, at `sesi`: a screen changed mid-conversation isn't
  told. The camera fields (`kamera_*`) are in the prompt with "tidak terbaca" = NG and no `kamera_no_seri`, "salah baca"
  = NG with one. `ringkasan_bpt`
  without a plant summarises each BPT, ranked by cylinders processed, pass rate to 2 decimals (rounded to 1, three BPTs
  looked tied); `kendali_twin` takes an optional `bpt`, which makes BPT Live switch to that BPT, and refuses an SPBE
  ("bukan BPT": Pertamina reads its Plant Floor, but it has no BPT Live). `asisten._check` replays that refusal.
  `public/js/asisten.bundle.js` holds the panel, loaded through `app_include_js`; the chat panel is at most 480 x 760
  px, narrower on a small screen (Samuel via Abel 2026-11-09).
- While an answer is on its way the panel lists the steps so far (Samuel via Abel 2026-11-09: people didn't know what it
  was doing): "Memahami pertanyaan…" first, then each tool's `_langkah` text sent over realtime (`bpt_asisten`, this
  `request_id` only), plus "Menulis ringkasan laporan…" after `buat_laporan`; done steps ticked, the current one
  pulsing with the seconds since the question (the clock runs even when realtime is down).
  Each answer's log line has `detik`, its time on the server.
- Filter values (`_sah`, shared by `cari_data`, `buat_laporan` and `buka_halaman`): a Link or `name` value must be a
  record the asker reads (`_nama_sah`: `get_list` as the asker plus `peran.boleh`, exact spelling back; a BPT also by
  its code), a Select value one of its options. Otherwise the query matched nothing, or Desk dropped the filter,
  without a word. `owner`/`modified_by` count as Links to User, so they are refused (operators are never named);
  `buka_dokumen` leaves out the same keys (and Links outside `allowed()`), in child rows too. A date alone as the end
  of a Datetime range (`<=`, `>`, a report's `to_*`) becomes 23:59:59 (`_sampai`): Frappe and ERPNext read it as
  midnight and left that day out. Time values must be HH:MM(:SS).
- Off on the on-prem copy (mode salinan): `asisten.aktif()`, `_wajib_aktif()` first in `tanya`, `unduh`, `suara.sesi` and `suara.alat`, and `asisten.bundle.js` mounts only when `frappe.boot.bpt_asisten` is truthy and `bpt_asisten_topik` is not empty; the Halo Perta listener and its button also need boot `bpt_asisten_suara`. No data reaches the Anthropic API or Google from a copy (T17).
- It must never be able to write. Four locks keep it that way: it only has read tools, it reads as the asking user
  (`get_list`, `get_doc` + `check_permission`; two deliberate exceptions read through a BPT the asker may read:
  `ringkasan_bpt` via `api.snapshot`, and `kendali_twin`'s station count and name, never an SPBE's), a module allow-list (BPT,
  Manufacturing, Stock, ANDed with the asker's topics' doctypes) also covers dotted fields, and each tool runs in `read_only()` (MariaDB `START TRANSACTION READ ONLY`). Keep all four.
- Setelan Akses (`bpt/akses.py`, Abel 2026-11-24): the Asisten needs the `asisten` feature (`_penanya`, `tanya`; boot `bpt_asisten`
  is false without it), its voice needs `suara` (`suara.sesi` and `alat` call `akses.wajib("suara")`; `peran.METODE_FITUR`
  gates `bpt.suara.` on `asisten` and `suara`), and `unduh` needs `asisten` and `unduh` (`peran.METODE_FITUR` holds the tuple, and `asisten.unduh` calls
  `akses.wajib("unduh")` itself: a download is a download from here too). `laporan_boleh` drops a report that sits in
  `akses.LAPORAN_FITUR` (Stock Ledger and Stock Projected Qty need `stok`, Downtime Analysis `stasiun`, Rekap Harian `rekap`, Status
  Stasiun `status_stasiun`) unless one of its features is on for the asker; reports not in the table are unchanged. `.claude/rules/peran.md`, Setelan Akses.
- Never pass model input to Frappe as a field expression or a function dict: the dict path injects SQL
  (`frappe/database/query.py`, EXTRACT). Aggregates come from an enum.
- The key lives in site config, set by the site's owner (never pasted into a chat): Developer > Kunci API (`bpt/kunci_api.py`), or as fallback `bench --site bpt.localhost set-config anthropic_api_key …` on the bench, `make api-key` on the local Docker stack. Questions
  and the rows it reads go to Anthropic. Calls are logged to the `bpt.asisten` log file. The model is Claude Haiku
  5.5 (`MODEL`), Jesse's choice. Users only ever see a generic error; the log holds the real cause.
- Voice (`bpt/suara.py`, Gemini Live, Jesse 2026-12-07; until then the browser's speech recognition, Claude and an ElevenLabs
  voice, Abel 2026-11-08/09). The key (`gemini_api_key`, Developer > Kunci API; a Google AI Studio key on a **paid tier**: the
  free tier may use conversations to improve Google's products) never reaches a browser. `sesi` (POST) mints a single-use
  ephemeral token (`v1beta/auth_tokens`: `uses` 1, `SESI_MENIT` 60 min, a new session within 2 min) with the whole session locked into
  `bidiGenerateContentSetup`: model `MODEL` (`gemini-4-live`, site config `bpt_gemini_model`; `gemini-3.8-live` the stable
  fallback), voice: the asker's own pick from `PILIHAN` (seven voices: Gemini's Charon, Puck, Kore, Aoede and three Google id-ID ones, Abel 2026-12-10; user default `bpt_suara_asisten`,
  re-checked against `PILIHAN` on every read because another DefaultValue writer could store anything), else `_bawaan()`:
  `bpt_gemini_suara`, else `SUARA` Charon (male: Samuel via Abel 2026-11-08). Native-audio models pick the reply language
  themselves and ignore `languageCode`, so the instruction opens with `AWAL`: the asker's own language from its first sentence
  (Abel 2026-12-24: a Javanese question was answered in Indonesian until told otherwise; the closing offers too), Indonesian for
  a greeting, a word or two, loanwords like "download" or an unclear language (Jesse 2026-12-08: a first "Halo" or "OK" was
  taken for English), and the transcription hints are `id-ID`, `jv-ID`, `su-ID`, `en-US`
  (Indonesian first; English so an English sentence is still written down), then the persona `asisten.sistem()` (the asker's topics) + `SUARA_TAMBAHAN` (speak briefly, no tables, say what shows on screen, never announce a tool before calling it, offer PDF or Excel after a report; a summary or `cari_data` shows nothing on screen, so never "berikut rinciannya", and it ends with the offer of a full report as PDF or Excel, Abel 2026-12-10) +
  `asisten._konteks` of the asker (the context message `tanya` sends Claude), and every `asisten.alat_model()` entry (the asker's topics' tools) as
  `parametersJsonSchema` (JSON Schema as Claude gets it) with `behavior` BLOCKING (the model waits for the record before it
  speaks), plus `unduh_laporan`. Google ignores the setup a browser sends with a locked token, so the browser can change
  neither the persona nor the tools. The browser (`@google/genai` 3.7.0, vendored in `public/vendor/genai.js`, loaded by
  `import()` of a variable URL so esbuild leaves it out of the bundle) connects on v1beta, streams 16 kHz PCM from an
  AudioWorklet (speech before the socket opens is kept, up to 15 s, and sent first), plays 24 kHz PCM gaplessly and drops it
  on `interrupted`. Each tool call comes back through the panel to `alat` (POST), which runs `asisten.jalankan` →
  `run_tool`: the same tools and four locks as `tanya`, as the asker, read-only; it returns `{hasil, salah}` for the model and
  the side data the panel acts on (`asisten._sisi`, shared with `tanya`): `twin` (camera moves), `buka` (a screen) and a
  report (`laporan` + `html`). A report brings the thread back while the session goes on (the line under it reads "Sesi suara
  aktif · …"); its `ringkasan` is that turn's spoken answer, set when the turn completes. Both methods: `_wajib_aktif`,
  `_penanya`, `akses.wajib("suara")`; per user and hour `BATAS_SESI` 30 sessions and `BATAS_ALAT` 600 tool calls (Redis SET NX EX, then INCR). `sesi` answers
  `{token, model, config, riwayat}` with `config` only the audio mode: the locked setup (persona, context, tools) never reaches the browser
  (leak hunt 2026-12-08: the persona's examples name a sample company).
  No key, the cap or Google refusing answer `{error}`, which the panel shows in the chat (never a dialog); the key lives
  only in a local named `api_key`, every exception around the call is caught and logged (the HTTP status and Google's error status with the start of its message, never the body, which can quote the setup, nor the key) to the `bpt.asisten` log, one line per session and per relayed tool. The audio, the
  transcript and the rows the tools read go to Google, a third party (PDP/DPIA). About $0.023 a minute of two-way talk.
  The microphone needs HTTPS (or `*.localhost`); a denied microphone or plain http says why in the chat. Checks:
  `pilihan` lists the voices, the pick and each sample; `pilih(suara)` stores a `PILIHAN` id or "" (the site's), anything else
  "Suara tidak dikenal.", Guest refused, 30 picks an hour; both behind `_jaga` and the `bpt.suara.` prefix. Checks:
  `bpt.suara._check` (the locked token body, model and voice from config or the user's pick, `pilihan`/`pilih` (allow-list,
  refusals, a stored value outside `PILIHAN` ignored, the cap, Guest, the door, the sample files), refusals, `alat` read-only with its side data,
  the key never in the log; `requests.post` faked, no call) and `asistentest.mjs`.
- Reports: the `buat_laporan` tool, `isi()` and the `unduh` endpoint in `asisten.py`; the renderers are in
  `bpt/laporan.py` (Excel via openpyxl, PDF via WeasyPrint, PowerPoint via python-pptx, SVG charts for the chat and
  the PDF).
  - Claude only describes the sections; the server runs each query, so every number in a file comes from the
    database. Claude's answer becomes the summary.
  - Speed (Abel 2026-11-09): `SYSTEM_KERJA` makes `buat_laporan` the first tool of a report, never `ringkasan_bpt` or
    `cari_data` to fetch the figures first; its result carries every section's figures for the summary, and the context
    message names the latest day with retests (`dasbor.hari_akhir`). Four real report questions, three runs: tool
    rounds 4/3/2/2 → mostly 1, about 9.4 s → 6.8 s, every section equal to SQL. A summary from `ringkasan_bpt` had
    given other afkir counts than the report.
  - A day's report is laid out by the server (Abel 2026-12-24, `_harian`): the model passes `harian` "SPBE" or "BPT" (the enum holds
    only the asker's topics), with an optional `tanggal` and `lokasi`; a date without data becomes the latest earlier day with some (none: refused). Title and
    result always carry the real day ("Hari ini 1.587 tabung" was said of a day four weeks back). Left to write the sections itself the voice gave up over one wrong word ("pie", two group_by) and read a summary
    instead: 6 reports in 9 tries, 6 in 6 since. It ends with the day's rows (visits; one BPT's condemned cylinders; at most 200) or, over several BPTs, the condemned count per BPT. The spec it returns holds plain sections, so `unduh` rebuilds it like any other.
  - A section the model writes is read tolerantly: `TAMPIL_LAIN` maps English words, a chart with 2+ group_by becomes a table, a
    section without rows is left out while another has some (`lap["kosong"]`), and only all of them empty is an error (`TanpaData`).
    Gate codes and SPBE ids are shown in words (`KATA_KODE`, `_nama_gerbang`); a new gate code needs a word there.
  - Files are built in memory and downloaded; nothing is saved. `unduh` re-checks the spec, which comes back from
    the browser.
  - Template (Samuel via Abel 2026-11-09: clean, professional, every fact on the page): a cover with the facts
    (`laporan.info_sampul`: Cakupan, Periode, Dibuat, Oleh, Isi) and, with two or more sections, the list of sections (`bpt/laporan_layar.py` reuses these builders with a letterhead instead of the cover); `jenis` says BPT, SPBE or both; numbered sections, each with
    `keterangan` under its title ("Sumber: Retest Tabung · BPT: … · Tanggal: …", `asisten._keterangan`, from the
    validated filters through `_baca_daftar`'s wording, control characters stripped: one broke the xlsx/pptx write), also in the chat preview, the slide and the Excel "Isi
    laporan" table; the PDF has a running header and zebra tables. The cover's Cakupan is the one BPT every section
    filters by, else the BPTs the reader sees; Periode the one `tanggal` between every section shares, else none
    (`_sama`). Logos are scaled once to print size (`laporan._logo`): files went from ~250 KB to ~100 KB.
  - The chat preview (`laporan.pratinjau`) carries every section with all its rows (at most `MAX_ROWS`, 200; ~180 KB
    for 8x200). The panel shows a chart alone and a table's first 10 rows ("10 dari N baris · klik tabel untuk melihat
    semua"); a click or Enter on the chart or table opens the section large (`#lebar`, `perbesar`), chart plus its
    table with every row; Esc, the X or a click outside closes it (Abel 2026-11-09: "+N baris lagi" confused users).
  - The cover's facts (`laporan.info_sampul`) and DATA CONTOH are filled by the server, never by Claude. Excel strings are forced to `data_type "s"`, and
    PowerPoint chart categories starting with `=` or `{` get a `'`, so no formula runs. WeasyPrint only fetches
    `data:` URLs.
- Camera: the `kendali_twin` tool (station 1–N, N = the BPT's Workstations; zoom in or out, home, top view) writes
  nothing; for a station it returns the Workstation's name, read through its BPT (Pertamina reads no Workstation), which
  the model must use (it used to name stations from memory). Without `bpt` that is the BPT open in BPT Live, where the
  move runs: the panel sends it with the question (`tanya`'s `terbuka`, `bpt.live.twin.terbuka()`, kept only when it is
  one of the asker's BPTs), else the asker's first. It hands up to 5 moves to the panel, which opens BPT Live if needed and calls
  `bpt.live.twin.perintah()` once per move. Map moves, only for someone who sees 2+ BPTs (one BPT: a refusal that
  says there is no map): `peta` (the map's home level) and `mor` with `mor` n, a MOR with a BPT the asker may read.
- Screens: `buka_halaman` opens one Desk screen after the answer, `jenis` `daftar` (a list with cari_data-style
  filters), `laporan` (a query/script report with filter values) or `dokumen` (one record's form). It writes nothing:
  `tanya` returns `buka` = `{route, route_options}` (plus `pilih` for an SPBE page's own select) and the panel sets `frappe.route_options`, then `frappe.set_route`.
  One destination per answer: it and `kendali_twin` refuse each other. Every check runs as the asker and fails closed:
  - a doctype must be in `allowed()`, readable (`peran.boleh`), not on an inactive domain and not a route
    blokir.bundle.js would show "not found" for (`_diblok`, from blokir's own lists: `blokir._sasaran`, `_kecil`);
  - list filters go through `_filter`/`_cek` (no Link hops, no field expressions), the field's permlevel, and the
    conditions Desk's list filter allows per fieldtype (`OP_TOLAK`, copied from Frappe's `invalid_condition_map`);
    no standard field on a child table and `docstatus` only on a submittable doctype, and only 0, 1 or 2 (Desk's filter
    offers neither); a `like` value is text (a number on a Link field crashed the words);
    no text starting with `[` (Desk JSON-parses it: a report crashed and left `frappe.route_options` for the next list);
  - Desk's list filter stringifies a number and reads it in the site's format (`#.###,##`: 4.95 became 495), so
    decimals go as text in that format (`_desimal`); dates as YYYY-MM-DD; a Datetime report filter gets a full
    `YYYY-MM-DD HH:MM:SS` (a date alone sent Desk's Datetime control into a stack overflow);
  - reports: `laporan_boleh()` (module allow-list, not disabled or blocked, `is_permitted`, doctype readable with
    report permission); their filters (`filter_laporan`) are read from the report script by regex (keep plain filter objects, `fieldname`
    first, as Rekap Harian and Status Stasiun do), minus Links to doctypes the
    asker can't read or that are blocked (blokir hides those); the context message lists both. Link and
    MultiSelectList values go through `_nama_sah` (another BPT's gudang made `peran._filter_laporan` answer 403 in a
    dialog), Select values must be options;
  - a record must come back from `frappe.get_list` as the asker (its exact name) and pass `peran.boleh`;
  - the result names the screen by its sidebar name (`layar`) and the filters it will show in words (`_baca_daftar`,
    `_baca_laporan`: "Tanggal 12–18 Okt 2026", "Status dokumen: Dikirim"; the raw values were read aloud as
    "2026-10-12 00:00:00" and "docstatus = 1"); with none it says the screen keeps its own (a report's defaults, a
    list's last-used filters), so the answer never claims "tanpa filter". Desk saves a list's filters in the user's
    list settings when it shows them, as for any Desk link with route options.
