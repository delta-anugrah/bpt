# Deploy prep: what a server needs

Notes gathered while setting up a second machine (2026-10-22), for the day bpt goes onto a server. Each item says what
breaks without it. The local setup steps are in `.claude/skills/setup-bench/SKILL.md`. A new bptauto cloud server is
built by the Ansible playbook in `deploy/ansible/` (host hardening, the stack, nginx, the device host `perangkat.<domain>`, restic
backups and a monthly restore test), which applies the items below: `deploy/ansible/README.md`.

## Versions (pin them)

- **Frappe** `2231252fe8caf420e89914b2209d510d6de5aa9f` and **ERPNext** `83f5c0349474ed26b067097b749ee05fe4e59209`
  (AutoERP's upstream base), or AutoERP at a commit before the Palm Mill merge. AutoERP `main` carries the sawit
  module since 2026-09-12; never deploy it under bpt. A newer ERPNext `develop` doesn't build on this Frappe.
- **MariaDB 11.8 LTS** (or 12.2.x). Not 12.3+: `TO_DATE` is reserved there and ERPNext's tax rules fail (error
  1064), so every DO breaks. Pin the image or package so an OS update can't move it.
- **Python 3.14**, Node 24 at **24.22.1 or newer** on a host (CVE-2026-111497, 2026-10-21); the image is pinned to
  exactly 24.22.1 in `deploy/Containerfile`, and `deploy/check_image.sh` fails on any other version. Redis.
- **bpt** itself: a release tag `vX.Y.Z` must equal `bpt.__version__` (shown on /login and in Desk's user menus,
  `bpt/versi.py`). `.github/workflows/image.yml` refuses a tag that differs and `check_image.sh` checks the image, so
  the release's PR bumps it first (`deploy/droplet/README.md`, New version).

## Database

- utf8mb4: `character-set-server=utf8mb4`, `collation-server=utf8mb4_unicode_ci`,
  `character-set-client-handshake=FALSE`.
- Reachable from the app host only, never the internet. Root password in a secret store, not in the repo.
- Backups: `bench --site <site> backup --with-files` on a schedule, copied off the server, and a restore tested once.
  On a server built with `deploy/ansible/`: restic, daily, with a monthly restore test (`deploy/ansible/README.md`, Backups).
  The Surat Perintah Kerja PDFs are private files, so only `--with-files` keeps them; a cloud restored from an old
  backup gets missing SPKs and their PDFs back from the copy's daily full SPK push.

## System packages

- **Pango** (and its GLib deps) for WeasyPrint. Without it every PDF fails: Surat Jalan, prints, Asisten reports
  (`cetak._check`, `asisten._check`).

## Site setup order

1. `bench new-site <site> --install-app erpnext` (not bpt yet: its install needs the wizard's language and time zone).
2. Setup wizard **in Indonesian**. The browser wizard only lists enabled Languages and `id` is off by default, so run
   it from `bench console` (snippet in the setup-bench skill; `tools/lokal.sh` runs the same from Python for
   `make setup`, or turns `id` on first when the developer picks the wizard by hand). An English wizard names the roots in English ("All Departments") and BPT companies created later fail
   on "Semua Departemen".
3. `bench --site <site> install-app bpt`, then `migrate` and `bench build --app bpt`.
4. Never turn on `developer_mode`.
5. On a hybrid server run `make setup-cloud` / `make setup-onprem` (Data and users, below): mode, first accounts, checks.
   Run every `_check` (CLAUDE.md, Commands) and `node tools/desk_crawl.mjs` before opening it to users.

## Production processes

- `bench setup production` (nginx + supervisor) instead of `bench start`, which is a dev server (Werkzeug debugger,
  auto-reload).
- Restart the workers after any `hooks.py` change, then `clear-cache`: old workers write the old hooks back into the
  cache and silently drop `peran.saring`, `auth_hooks` (the token gate reopens), Alokasi Tabung's scope hooks (owners
  and operators would list Pertamina's registered rows), the permission overrides (Frappe's forgot-password and
  `update_password` overrides included: stale, they reopen the reset path on the cloud and the copy), the User
  Permission `validate`/`on_update` hooks (`peran.jaga_izin`, `peran.ubah`: the owner-made account's fence and the
  re-scope on edit silently drop), the Surat Perintah Kerja hooks (`spk.kondisi`/`boleh`, File's `spk.kondisi_berkas`,
  `spk.cek_tulis`, File's `spk.jaga_berkas`, Alokasi Tabung's `on_update` `spk.ikut_alokasi`: stale, an owner or
  operator lists or downloads another BPT's SPK, and the cloud accepts SPK writes) and the sign-in hooks (CLAUDE.md,
  Commands).
- Scheduler on (`bench --site <site> enable-scheduler`): `stok.tutup_kemarin` closes each day's stock at night.

## Live update (BPT Live without refresh)

- The twin updates when a station's status or a retest changes, over socket.io. socket.io's Node process must reach
  the site by its hostname. On a Mac, `*.localhost` doesn't resolve in Node, hence `127.0.0.1 bpt.localhost` in
  `/etc/hosts`. On a server, use a real domain with DNS, and let nginx proxy `/socket.io` (`bench setup production`
  does it). Without it the twin still loads, but only shows changes after a refresh.

## Asisten PERTA PAS (Claude)

- Developer > Kunci API in Desk (or `bench --site <site> set-config anthropic_api_key <key>`). A workspace-scoped key, with a spend limit set on that
  workspace in the Anthropic Console. Without it the app works but the assistant can't answer.
- It reads only (four locks, `.claude/rules/asisten.md`); keep `asisten._check` green after any change near it.
- Voice (optional, Jesse 2026-12-07): Developer > Kunci API, or `bench --site <site> set-config gemini_api_key <key>` (`make api-key` locally), a
  Google AI Studio key on a **paid tier** (the free tier may use conversations to improve Google's products). The browser talks to Gemini Live
  over a WebSocket with a single-use token from `bpt.suara.sesi`, so it needs HTTPS (the microphone) and egress from the user's browser to
  `generativelanguage.googleapis.com`; the key stays on the server. The conversation's audio, its transcript and the rows the tools read go to
  Google, a third party: list it in the PDP/DPIA material. Off on the on-prem copy. Without the key every screen works and the voice button answers
  "Asisten sedang tidak tersedia." About $0.023 a minute of two-way talk; at most 30 sessions per user an hour (`suara.BATAS_SESI`).
  "Halo Perta" (Abel 2026-12-09) keeps the user's microphone open in the browser while the panel listens for the phrase: the audio is
  analysed in the page and never sent or stored, but list it in the PDP/DPIA material too; the switch in the mic button's modal turns it off, and
  Setelan Akses `suara` off removes it. A registered voice (the phrase's MFCC features, never audio) is a Suara Halo row on the server
  (`bpt/halo.py`, Voice ID `SH-#####`, per account, at most 5, not replicated): personal data, so it belongs in the DPIA's retention
  section; a System Manager can delete rows in Desk, the owner from the mic button's modal in the panel (Hapus). A false wake starts a real Gemini session.
  A user's own voice pick (Abel 2026-12-10) is a user default `bpt_suara_asisten` (only a voice name); the samples ship as assets in
  `public/audio/suara/`. `bpt_gemini_suara` stays the site default for everyone who picked none.
- The ElevenLabs voice is gone since PR #147 (Gemini Live, merged 2026-12-08): remove any leftover `elevenlabs_api_key` and other `elevenlabs_*`
  keys from the site config of the demo and the cloud (nothing reads them; a stale secret is one more thing to leak).
- Since v0.0.71 `migrate` sets permlevel 1 on every Workstation field but `status` (Property Setters,
  `setup._kunci_stasiun`) and gives Paket Max write on Workstation and Delivery Note (`setup.TULIS`): Max owners and
  operators record a station breakdown and make DOs themselves (the DO form's ERPNext calls scoped, `peran.ERPNEXT_DO`; Max selects Customer Group and Territory; System Manager and Manufacturing User get permlevel 1 write on Workstation). Tell the team; run `peran._check` on a dev site first.
  hooks.py changed (`peran.tersimpan` on Workstation and Delivery Note, `pengiriman.sebelum`): restart the backend and
  workers after the update, or the cached hooks keep judging writes on the values sent.
- Since v0.0.67 an SPBE's owner and operator use the Asisten too, on their SPBE topic only (`asisten.topik`): after the
  migrate, patch `akses_asisten_spbe` switches `asisten` and `suara` on for Pemilik SPBE and SPBE User on a stored Setelan
  Akses, on every site, the cloud included, without asking (the SPBE roles still need Paket Max and `data_kendaraan`; turn
  them off on Setelan Akses per role if the client wants it opt-in). The gate rows it reads (plates, transport and agent
  companies, document numbers, visits, overrides, stock in and out, failed checks, barrier events) then go to Anthropic or Google like BPT's do;
  drivers' and gate keepers' names never do (`asisten.TANPA_FIELD`). A new voice session also sends Google
  the chat's last 12 messages, typed ones included (Abel 2026-12-24). List it in the PDP/DPIA material.
- Camera second reader (optional, `.claude/rules/kamera.md`): Developer > Kunci API or `set-config bpt_kamera_kunci` (a separate Anthropic key with its
  own spend limit; `bpt_openrouter_kunci` too when Setelan Kamera picks a vendor/model), `bpt_telegram_token`, `bpt_telegram_grup`, then `bench --site <site> execute bpt.baca_manual.pasang_webhook`
  once (Telegram posts only to HTTPS on 443, 80, 88 or 8443; nginx must pass `POST /api/method/bpt.baca_manual.telegram` and
  `GET /api/method/bpt.baca_manual.panorama`). Egress: api.anthropic.com, api.telegram.org and, for an OpenRouter model, openrouter.ai. The doubtful panoramas (the
  cylinder only, Abel 2026-11-17) go to Anthropic and Telegram (with an OpenRouter model also OpenRouter and that model's vendor): list them in the PDP/DPIA material. Off on the on-prem copy. Since v0.0.60 a PC BPT's
  first-station photo (`kamera.unggah`) also feeds it on the cloud, so those panoramas go to the same parties, and each
  BPT holds at most `bpt_kamera_tahan_harian` (default 400) a day. Since v0.0.60 the hourly spot checks
  (`bpt_kamera_acak_harian`, default 20 a day) also post the photo of a confident PC read to the Telegram group, not
  only doubtful ones; list that in the PDP/DPIA material too.
  From v0.0.40 the non-secret settings are the Setelan Kamera form (Developer icon) with a Pasang webhook button; keep the
  site's `host_name` set on the cloud, since `pasang_webhook` registers `get_url()`. From v0.0.43 Developer > Kamera >
  Uji Model sends up to 10 uploaded panoramas to every model ticked there (real calls that cost; the same providers as above).
  Needs the scheduler and a worker on `default` that is not busy: job `jaga` ticks every 10 s for up to ~55 s a minute while
  a read is held (reminders, the 1-minute deadline); give the camera path a worker of its own where other long jobs run.

## Data and users

- `seed_demo` is DATA CONTOH: 121 sample BPTs (four per MOR, six in MOR 3, plus every other registered MOR 3 BPT with a location under its registered name; demo users only on SMD and MBD), two sample SPBEs (CNR, and UJBS, SPBE Ujung Berung, no demo users) and demo users without passwords (a dev site may give them one shared password with its own site
  config key `bpt_demo_sandi`, never a deployed site; on the demo server `deploy/droplet/akun_demo.py` recreates them as
  `@example.test` with the passwords in `akun-demo.txt`: random, or chosen with `atur-sandi.sh`). Don't run it on a real site, or
  delete the sample sites (the 121 BPTs, PT Chunur and SPBE Ujung Berung; a real bengkel registered under a registered BPT's name before the seed would get sample records) and the `*.test` users before go-live.
- After its trial, empty UJBS's test data with `/bersihkan-spbe UJBS` (cloud and its PC SPBE together; keeps setup,
  accounts, masters, RFID tags and faces; with an on-prem copy connected expect a `batas-arsip` stop on the copy).
- Simulasi mySAP (`dokumen_spbe.SIMULASI_SPBE`, now `("UJBS",)`): a simulated SPA/LO is a real pass at the gate.
  Empty the tuple before go-live and cancel any Simulasi mySAP rows left on the real cloud (Dokumen SPA/LO, filter
  Sumber "Simulasi mySAP"). Remove the feature once mySAP is connected.
- `seed_demo` (and `seed_panjang.py`) also writes sample allocations (`alokasi.contoh`, DATA CONTOH) onto every
  Alokasi Tabung row, including the 106 real BPTs of Pertamina's registered list (`bpt/terdaftar.json`), whose rows
  `alokasi.sinkron` creates on every migrate of every site. On a seeded site, reset `alokasi_harian` and `annealing`
  before go-live, or never seed it. In mode sumber (the cloud) `alokasi.contoh` is refused and `seed_demo` skips it:
  there the figures come from the on-prem copy.
- Real users get roles and scope through `bpt/peran.py` (`.claude/rules/peran.md`); run `peran._check` after
  loading them.
- First accounts on a new server (Abel 2026-10-29, spec §7.1): we create only the top accounts, the customers add
  their own. One command per server does it, `make setup-cloud` or `make setup-onprem` (`bpt/pasang.py`,
  `tools/pasang_server.sh`; variables in the script's header, `make help`). From a terminal the bare command is
  enough: it asks for each missing value one at a time, shows a summary and waits for "y"; without a terminal
  give them as below:
  - **Cloud:** `make setup-cloud SITE=<site> DEV_EMAIL=<developer email> [PEMILIK=<csv>] [SANDI_KE=<file>]`. It sets
    `bpt_mode sumber`, migrates, fills the change log once for existing records (then default `bpt_isi_awal`),
    enrols Administrator's OTP, makes the developer (System Manager), the owners of the CSV (`company,bpt,email[,nama]`,
    example `deploy/pemilik.contoh.csv`) and the replication user (`sumber.buat_klien`; token to `TOKEN_KE`, default
    `<site>/private/bpt_replikasi.token`, 0600, never over an existing file or inside `sites/<site>/public`), then runs the self-checks (skema, blokir and alokasi with `kosong=True`, since a new server has no records yet) and
    `pasang.periksa`. `PEMILIK` is optional: a fresh cloud has no BPT yet, so the first run skips owners and says so.
    Onboard bengkels afterwards on the Bengkel page instead (below); the CSV stays for a batch of owners whose BPTs exist.
  - **Onboarding a bengkel (Bengkel Baru, Abel 2026-11-06), from Desk on the cloud, never the terminal:** the developer
    (or Administrator) signs in with its OTP and opens Developer › Lokasi (`/desk/bengkel`, System Manager, mode sumber
    only). "BPT Baru": pick the PT from Pertamina's registered list (MOR, town and coordinates fill in; a PT not on the
    list: "PT lain (ketik)"), type the abbreviation (2-5 capitals or digits; the BPT code follows it), check the package
    (Max by default). It makes the Company (no accounting), its gudang, the Plant Floor and the Workstations of its layout (19 by default, `setup._tata`), with no
    sample data (`bpt_data_contoh` 0: no daily stock closing). The wizard then asks for the owner (name, e-mail, a
    temporary password random or typed) and a PC ("Jenis PC": BPT, the PC running the station camera software and agen-lokasi, or SPBE, which needs an existing SPBE: "Daftar SPBE"
    on the Bengkel page first (code, name, MOR, city), then its card's "Tambah PC"); each secret shows once in a dialog headed
    "SIMPAN SEKARANG, tidak ditampilkan lagi" (Salin; no Unduh): the owner's temporary password, and the PC's one-time
    activation code (text and QR, valid 30 minutes). Give the password to the owner and the code to whoever installs the
    PC, over a safe channel; the PC trades the code for its own account, key and certificate. "Lewati" skips either; the
    card's "Tambah Pemilik" / "Tambah PC" add them later. At its first sign-in (within 24 h) the owner changes the temporary
    password; /login shows the OTP QR only if Setelan Akses `otp` is on for Pemilik BPT or Pemilik SPBE (off by default,
    Abel 2026-12-20). It then
    adds its operators on its own
    Pengguna screen. An SPBE-only PT: tab SPBE › "SPBE Baru" (the same form without Pertamina's list; site, 8 stations
    and gate row in one go, then its owner and its PC SPBE). A PT running a BPT and an SPBE: register one of them, then
    its card's "Tambah SPBE" / "Tambah BPT" (`tambah_lokasi`) adds the other to the same PT, with its one owner (the
    owner dialog offers the PT's account with "Pakai akun pemilik yang sudah ada" ticked, and is skipped when that owner
    already holds the role); "Pakai akun pemilik yang sudah ada" otherwise serves one person with two separate PTs. Later on the card: "Reset OTP Pemilik" (a lost phone or a new person: new temporary password, new
    QR), "Cabut" on a PC (its key and certificate are refused at once; there is no key rotation: replace a PC with Cabut
    and a new code), the package, and "Nonaktifkan" (per site, `aktifkan(plant_floor, aktif)`: that site's operators and PC
    accounts disabled and signed out, its PCs refused, the BPT marked Nonaktif on BPT Live, Alokasi and Rekap Harian
    on the cloud and the copy; its records stay; the PT's other site is untouched; the owner is disabled only when no site
    of the kind of its roles is left active, so an owner who also runs another active site or PT stays enabled) / "Aktifkan" (only the
    owners and PC BPT accounts Nonaktifkan switched off come
    back; one disabled by hand or Cabut stays off; operators stay off for the owner to switch on). The page warns
    "Aktivasi PC belum aktif di server ini." when the gate secret `bpt_perangkat_gerbang` is missing or
    the device CA bundle (`bpt_ca_perangkat`) is not usable, `perangkat.ca_siap()` (Site PCs, below).
  - **On-prem:** `make setup-onprem SITE=<site> DEV_EMAIL=<email> ADMIN_EMAIL=<email> [SALINAN_URL= SALINAN_TOKEN=
    SALINAN_SERTIFIKAT= SALINAN_KUNCI= SALINAN_CA= SALINAN_PROXY=] [SALINAN_NANTI=1]`. It sets `bpt_mode salinan` (refused
    on a site that already holds BPT data: a copy starts empty), migrates, writes the `bpt_salinan_*` keys given,
    makes the developer and the first Admin Pertamina; that admin adds the other Pertamina accounts. Without
    working client config the run fails, unless `SALINAN_NANTI=1` (P4's certificates are not ready): then it is
    reported as "belum".
  - **Rerun rule:** every step reads the state first. What exists is "sudah" and untouched: no new password, OTP
    key or API key; an existing account that is not what the step would make is refused, never promoted. So a run
    that stopped halfway is simply run again with the same variables. The scheduler is enabled unless `JADWAL=0`.
  - **Administrator's and the developer's passwords are typed, never stored (Abel 2026-10-31).** The last step of the run asks
    for each with a hidden prompt (`pasang.sandi_akhir`): not on a command line, in the environment, in `.env` or in a log. Empty skips
    it; a rerun asks only for what is missing. The developer has no password until then, so it cannot sign in. An account left without one (a pipe
    such as `| tee`, CI, `exec -T`, a skip, Ctrl-C) is printed as BELUM and the run exits 3: rerun from a terminal. The developer's OTP key
    is shown right after its password, on both servers (a typed password must not open the QR). Owners
    and the first Admin Pertamina keep temporary passwords, so our team never knows them. `ADMIN_PASSWORD` in the
    script's environment or with a value in the compose `.env` is refused, and `pasang.periksa` fails on it inside the bench process.
  - **Secrets** (temporary passwords, OTP keys) are shown once: to `SANDI_KE` (a 0600 file, appended,
    never inside `sites/<site>/public` or `sites/assets`) or to the terminal. A piped run (`| tee`, CI, `docker compose exec -T`) with no
    `SANDI_KE` is refused before anything is written when one of them would be made; the terminal is judged on the host. Save them, then delete the file.
    On the terminal each OTP key also gets its QR code (`pasang._qr_teks`), to scan with the OTP app instead of typing the key.
  - **Temporary password:** 24 h to sign in and change it. A rerun does not issue a new one; use
    `bench --site <site> execute bpt.replikasi.akun.reset_otp --args '["<email>"]'` (a new temporary password, and a new OTP
    enrolment; Administrator's returns the OTP key instead).
  - **Recovery of a lost secret:** the accounts are committed before the secrets are written (and before the
    replication user's token). If the run dies in that window (a full disk, a killed shell), the accounts exist, a rerun says "sudah" and
    shows nothing: run `akun.reset_otp` for each of them (developer, owners, the first admin) to get new ones; Administrator's OTP key too: `bench --site <site> execute bpt.replikasi.akun.reset_otp` with no
    argument (it defaults to Administrator). A
    replication user whose token was lost is rotated by hand: `sumber.buat_klien` with a NEW file path (it refuses
    an existing file or a symlink, before any write, and removes the file again if its commit fails).
  - **A forgotten typed password:** a rerun does not ask again (the account is marked typed). Developer: `akun.reset_otp` with its email (a temporary
    password and a new OTP enrolment, replacing the typed password). Administrator: `bench --site <site> set-admin-password` asks for it when given no value; never put it on the command line.
  - **Docker `.env`:** a cloud or on-prem stack has no `ADMIN_PASSWORD` line (only the demo stack does, for `akun_demo.py`). `bench new-site` still
    needs a value, so give it a throwaway that is never saved, inside the container: `--admin-password "$(openssl rand -hex 24)"`. The typed one replaces it.
  - **Docker:** `BENCH_CMD="docker compose -f <yml> exec backend bench"` (the yml of `deploy/droplet/README.md` is
    `deploy/droplet/docker-compose.yml`). Run it from the folder the `-f` path is relative to (the repo root for that yml): a `BENCH_CMD` other than `bench` runs from your current folder, `BPT_BENCH` is ignored. `SANDI_KE`, `TOKEN_KE` and the `SALINAN_*` paths are then paths inside the
    container, absolute. With no host terminal, `SANDI_KE` on a mounted volume is required. A server built by Ansible
    has no repo or make: scp `tools/pasang_server.sh` there and run it with `-f /opt/bpt/docker-compose.yml` through
    `ssh -t` and `sudo env` (`deploy/ansible/README.md`, step 6).
  - **Where P4 plugs in:** the certificates become `SALINAN_*` on the on-prem run (rerun with them), and the cloud's
    `bpt_replikasi_gerbang` and `bpt_replikasi_klien` are set by hand; `pasang.periksa` lists both as "belum" until
    then. The nginx replication block comes before the cloud is internet-facing (below).
  - Test it on `cloud.localhost` / `onprem.localhost` only (`bpt.localhost` is refused; `bench --site <test site> execute
    bpt.pasang._check`, rolled back).

## Security

- HTTPS only (`bench setup lets-encrypt` or the host's certificate).
- Secrets (DB root password, Anthropic key, site `encryption_key`) outside git; site_config.json is per server.
- Run `leak-hunter` (`.claude/agents/`) on any change to permissions, APIs, Asisten or reports before deploying it.
- Header auth (API key, OAuth bearer, Basic) is refused for everyone but Administrator and System Manager, plus the
  replication user for `replikasi.sumber.METODE` in mode sumber (Replication, below) and PC accounts (PC BPT, Gate
  SPBE) for their own `perangkat.METODE_PERAN` methods in tunggal or sumber (Site PCs, below)
  (`replikasi.auth.saring_token`),
  and the OAuth provider is off. A `Frappe-Authorization-Source` header other than `User` is refused for everyone
  (`blokir.tolak`). On the on-prem copy header auth is refused for everyone, Administrator included (a
  token skips the copy's 2FA): automate the copy with `bench execute`, never an API key. `bpt.replikasi.auth._check`
  confirms that gate (a Guest `register_client` creates nothing; a non-admin token request is refused; a System
  Manager's key works in tunggal and sumber and is refused on the copy). Migrate also sets
  `allow_error_traceback` 0 and `enable_telemetry` 0 (`bpt.replikasi.auth._check` asserts both).

## CCTV Gate (live view of an SPBE gate camera)

- Site config: `bpt_cctv_url`, the relay (MediaMTX) the browser plays HLS from, and `bpt_cctv_kamera`, the cameras
  per SPBE code, e.g. `{"UJBS": ["gate"]}`. Without both the page lists no camera.
- `bpt_cctv_kunci`, the ES256 signing key, is made once on migrate by `cctv.pastikan`; it is not in Kunci API
  (`KUNCI_API`). Keep it with the site config backups; a new key logs every viewer out of the stream at the next renewal.
- The relay checks each token against `/api/method/bpt.cctv.jwks` (Guest, public key only); it must reach the cloud.
  The relay is `deploy/ansible` role `live` (`live_aktif: true`; `deploy/ansible/README.md`, CCTV relay): it fetches
  the JWKS from Desk's public name, through Cloudflare, as `Go-http-client`. Before its first run add a Cloudflare
  WAF custom rule (Security > WAF > Custom rules), action Skip, for `http.request.uri.path eq
  "/api/method/bpt.cctv.jwks"`, skipping the managed rules, Bot Fight Mode / Super Bot Fight Mode, Browser Integrity Check and rate limiting:
  a challenge there makes every token answer 401 (on the Free plan a rule cannot skip Bot Fight Mode: keep it off). Also before its first run: a DNS-only record for `live_domain`, and the Headscale user `relay`'s one-time key in the
  vault. The cameras come in a second run, once each PC SPBE has the relay's tailnet IP the first run prints
  (`relay_ip`): then each PC's read password goes in the vault's `live_kamera_pass` and its tailnet IP in
  `live_kamera` (`deploy/ansible/README.md`, CCTV relay, Order). Set `bpt_cctv_url` to `https://<live_domain>`.
- UU PDP: the stream shows drivers' faces (personal data). By default System Manager, Pertamina's three roles and
  Pemantau SPBE (our developers, its picked SPBEs) may open it; a System Manager may switch it on for the SPBE roles, own SPBE only, stored gate photos included (BPT owners and
  operators are locked in Setelan Akses; on the demo, mode tunggal, the server serves no live view), and every token issued is a line (user, SPBE, camera, expiry; never the token) in `logs/bpt.cctv.log`; keep that
  log under the same retention as the other audit logs.
- The page needs hls.js from `package.json`: `bench setup requirements --node` (yarn), then `bench build --app bpt`.

## Site PCs (PC BPT, PC SPBE)

BPT takes no retest data from bengkel machines (2026-11-17: `mesin.kirim`, `buat_mesin` and `tools/mesin_tiruan.py`
removed). A site PC only reports and renews: a **PC BPT** is the PC at a BPT running the station camera software
(nexio-pro-vision) and agen-lokasi (`lapor`, `perpanjang`); a **PC SPBE** is the spbe-gate mini server with agen-lokasi
(also `spbe.kirim`, since 2026-12-16 `spbe.tarik_dokumen` and `spbe.cek_dokumen`, the SPA/LO the cloud issues, and since v0.0.102 `spbe.tarik_master`, `spbe.cari`, `spbe.daftar_tag` and `spbe.gi`, and since 2026-12-21 `spbe.unggah_foto`, the gate CCTV photos, and since v0.0.159 `kejadian.terima`, the gate events, and since v0.0.161 `wajah_gagal.terima`, the failed face scans). Rules: `.claude/rules/replikasi.md` (Site PCs; PC accounts and the retest core).

- Accounts: on the cloud, the Bengkel page's "Tambah PC" (a one-time activation code; the PC makes its own account and
  key, never a key file or a rotation) and "Cabut" (above, Onboarding a bengkel). There is no bench command for a PC
  account any more.
- Site PCs on the cloud (`aktivasi`, `lapor`, `perpanjang`, `spbe.kirim`, `spbe.tarik_dokumen`, `spbe.cek_dokumen`, and since v0.0.102 `spbe.tarik_master`, `spbe.cari`, `spbe.daftar_tag` and `spbe.gi`, since v0.0.116 `unduh`, since 2026-12-21 `spbe.unggah_foto`, since v0.0.159 `kejadian.terima`, since v0.0.161 `wajah_gagal.terima`; Phase 2 and 4) need mode sumber,
  `bpt_perangkat_gerbang` and `bpt_ca_perangkat` (the device intermediate's bundle, a 0600 file: key, intermediate
  certificate, root; the CA ceremony is in `deploy/droplet/README.md`, "CA perangkat"). `spbe.kirim` is up whenever
  mode sumber, the device gate and the CA are. A key-only account (made before Phase 2, no PC row) is refused on the
  cloud (`perangkat:tidak-ada`): add its PC. Runbook: a thief with a PC's token, its old certificate and
  its old key can renew inside the 7-day overlap after a renewal, so retire old keys with the disk, and "Cabut" ends it.
  Activations are capped at about 60 new PC accounts an hour per site by Frappe's `throttle_user_limit`; for a 600-site
  rollout raise it in site config for the rollout day or spread the days.
- Release note (v0.0.32): the new reconciliation key shapes (`"<spbe>|<YYYY-MM-DD>"` for Kunjungan, Transaksi and
  Override SPBE) need cloud and copy upgraded together (an old copy stops pulling, tahap Berhenti, `ringkasan-bentuk`);
  run `migrate` on both (the date indexes of `cocok.pastikan`). After both sites are migrated, if the copy shows tahap
  Berhenti with alasan `ringkasan-bentuk`, run `bench --site <copy> execute bpt.replikasi.salinan.lanjutkan`.
- Release note (v0.0.39, load test 2026-11-19): `migrate` adds four list indexes (`retest.INDEKS_DAFTAR`:
  `bpt_waktu_baca`, `bpt_pf_waktu_baca` on Retest Tabung, `bpt_retest_terakhir`, `bpt_pf_retest_terakhir` on Tabung LPG;
  seconds on 150k rows, longer on the demo's 620k). `hooks.py` changed (`before_login`, two
  `permission_query_conditions`, two Plant Floor events): restart the backend and workers, then frontend, then `clear-cache`. The
  compose sizes are env-tunable (`deploy/droplet/README.md`, Server size); unset they stay as before.
- Release note (v0.0.34, Abel 2026-11-17): `spbe.kirim` keeps five jenis; `awak`, `transaksi`, `bongkar`, `qc` are
  answered `sudah` and not stored; a visit carries optional `driver_name` (new field Kunjungan SPBE.driver_name,
  replicated). Migrate cloud and copy (the copy's page check refuses a field it lacks). Ship it before spbe-gate's
  migration 0004 reaches a PC SPBE: an older cloud answers `field-asing` for every visit with `driver_name`. Rows
  already stored (Awak, Transaksi, Langkah Kunjungan) stay.
- Release note (v0.0.131, Abel 2026-12-22, "Daftar dari tablet"): `migrate` adds SPBE.daftar_tablet (off by
  default, not replicated); `bench build --app bpt` for the Bengkel and Master SPBE bundles; `hooks.py` unchanged.
  `spbe.kirim` stores `awak` again (with the crew's name) and `tarik_master` answers `setelan`. Deploy the cloud before
  spbe-gate sends crews: an older cloud answers `sudah` and drops them. Sharing a gate's tablet-made masters reaches
  only the SPBEs of its own MOR: what that gate had made when our team switched it on (Bengkel page), and what it
  saves while on; those rows stay shared after it goes off (`dibagi_mor` on the three masters, also added by
  `migrate`), and rows it makes after switching off stay its own.
- Release note (v0.0.134, Abel 2026-12-22, "Admin SPBE", Tambah Data, Import Excel): `migrate` adds the role Admin
  SPBE, Dokumen SPBE `belum_lengkap` and `baris_excel` (neither replicated) and Admin SPBE's Setelan Akses rows (patch
  `akses_admin_spbe`); `bench build --app bpt` for the Master SPBE, Dokumen SPA/LO and User form bundles; `hooks.py`
  unchanged. The User form's Zona Waktu offers only WIB, WITA and WIT; existing accounts keep their stored zone until
  edited. Upgrade the cloud and the on-prem copy together: a copy older than this refuses a page holding `sumber`
  "Import Excel" if it checks the Select's options. Deploy the cloud before spbe-gate PR #154 (migration 0030) reaches
  a PC SPBE.
- Release note (v0.0.169, plate source on Kejadian Gate, 2027-01-03): `migrate` adds the column `Kejadian Gate SPBE.plate_reader` and runs patch `plat_pembaca` (stored `claude` in `data` becomes `camera`/`local`, the truth moves to `plate_reader`; a passing with only a tag plate gets its truck and company); `bench build --app bpt`, restart the backend and workers; `hooks.py` unchanged, no config. Deploy the cloud before the spbe-gate release that sends `camera_by`: an older cloud stores `claude` in `data`, which Pertamina and a MOR can read. Rollback: the earlier image; patched rows stay neutral, but events sent afterwards store `claude` in `data` again, and the patch does not run twice: after going forward once more, `bench --site <site> execute bpt.patches.plat_pembaca.execute`.
- Release note (v0.0.167, Setelan Akses, 2026-12-31): `migrate` runs patch `akses_pemantau_menu`: every Pemantau SPBE account
  views SPBE's whole sidebar for its picked SPBEs from then on, live camera and failed face scans included. So review who holds the
  role first; anyone outside our team should not, or a System Manager switches those features off for it. `cctv` for the SPBE
  roles and SPA/LO writing for Pertamina and Admin Pertamina become switchable and stay off. `bench build --app bpt`; `hooks.py`
  unchanged; restart the backend and workers, then `clear-cache`. Rollback: the earlier image; the extra rows then count for nothing
  (that role's features are locked there). No account may hold Pemantau SPBE beside another role any more: check the User list's
  Peran BPT column first and give such a person two accounts.
- Release note (v0.0.166, AMT Face ID status, 2026-12-31; the tag v0.0.165 was cut before it and does not hold it): `migrate` adds the column `Awak SPBE.wajah_di`; `bench build --app bpt`, restart the backend and workers; no `hooks.py` change or config. Every status reads "Belum diketahui" until a gate sends it. Deploy the cloud before spbe-gate's migration 0040 reaches a PC SPBE: an older cloud refuses `face_registered`/`face_at` as `field-asing`, which parks the crew on the PC. For the same reason, do not roll the cloud back once a gate sends them.
- Release note (v0.0.165, 2026-12-31): Kejadian Gate and Pantau SPBE leave "Tidak ada kendaraan", "Motor" and "Sedang dicek" passings out of every figure; `bench build --app bpt`, restart the backend and workers, no migrate step or config. Deploy the cloud before the spbe-gate release that sends these reasons: an older cloud shows them as "Belum pasti" with the raw reason. Rollback: the earlier image (same effect).
- Release note (v0.0.164, 2026-12-31): Pantau SPBE and Kejadian Gate wording and check results only; `bench build --app bpt`, restart the backend and workers, no migrate step or config. Rollback: the earlier image.
- Release note (v0.0.163, 2026-12-31): Pantau SPBE's flags and devices for System Managers only; `bench build --app bpt`, no migrate step or config. Rollback: the earlier image.
- Release note (v0.0.162, Pantau SPBE, 2026-12-30): `migrate` adds the page `pantau-spbe` and its Developer and SPBE sidebar links;
  `bench build --app bpt`; `hooks.py` changed (CSS `fiori_pantau`): restart the backend and workers, then `clear-cache`.
  It also adds the role Pemantau SPBE, the child table SPBE Dipantau, the User field `bpt_pantau` and that
  role's Setelan Akses row (patch `akses_pemantau_spbe`). No new config. Rollback: the earlier image; disable any Pemantau SPBE account
  first, since the older code neither scopes nor hides that role. Deploy the cloud before the spbe-gate release that writes
  `SIGN_IN`, `SIGN_OUT` and `STAFF_ACTION`: an older cloud shows them to every reader of Kejadian Gate. Before such an account goes
  to anyone outside our team, and before `event_log` records the tablets: the staff told in writing, and Pertamina's data officer's yes.
- Release note (v0.0.161, Wajah Gagal, 2026-12-30): `migrate` adds Wajah Gagal SPBE, its indexes and the page;
  `bench build --app bpt`; `hooks.py` changed (daily_long `wajah_gagal.bersihkan`, which needs a worker on the long queue, else photos are never deleted): restart the backend and workers, then
  `clear-cache`. Render nginx again (bptauto: role `app`), else `/api/v1/spbe/face-failures` answers 404. Deploy the cloud
  before agen-lokasi and spbe-gate. Optional site config `bpt_spbe_batas_wajah` (30), `bpt_spbe_wajah_harian` (500); a
  malformed one refuses. Nobody but System Manager sees the photos until Setelan Akses `wajah_gagal` is on. The cloud deletes
  them after 30 days. The restic backup leaves `wajah-*.webp` out: run role `app` before the first photo arrives, else older
  snapshots keep some for months. A restored site has these rows without photos.
- Release note (v0.0.159, Kejadian Gate, 2026-12-29): `migrate` adds Kejadian Gate SPBE, its indexes and the page;
  `bench build --app bpt`; `hooks.py` changed (scope hooks, daily_long `kejadian.bersihkan`, which needs a worker on the
  long queue): restart the backend and workers, then `clear-cache`. Render nginx again (bptauto: role `app`), else
  `/api/v1/spbe/site-events` answers 404. Deploy the cloud before spbe-gate and agen-lokasi send events. Optional site
  config `bpt_spbe_batas_kejadian` (20), `bpt_spbe_harian_kejadian` (5000), `bpt_spbe_foto_kejadian_harian` (500),
  `bpt_spbe_batas_foto_kejadian` (60); a malformed one refuses, and so does a malformed `bpt_spbe_batas_harian`. Events are kept 365 days, photos 90, deleted
  without a Deleted Document. Rolling the app back: the older `unggah_foto` knows no `event_id` and answers `tolak`
  (`parameter`), so every event photo a PC sends meanwhile is dropped for good; stop agen-lokasi first or accept the loss.
- Release note (v0.0.154, Abel 2026-12-27): needs `migrate` (User form section "Peran & Akses", list column "Peran"),
  `build`, a restart of the backend and workers, then `clear-cache`. On the cloud the Developer sidebar gains "Perusahaan
  (Paket)", and merging two companies is refused. An Admin SPBE's Asisten stays off until Setelan Akses switches on
  `asisten`, `data_kendaraan` (which also opens Kunjungan Truk) and, for the voice, `suara`, and its PT is on Max.
  Rollback: the earlier image; no data changes.
- Release note (v0.0.147, Abel 2026-12-26, simpler Developer, Pengguna and Lokasi screens): needs `migrate` (Developer
  sidebar, the hidden System and Users tiles, Setelan Kamera's field order), `build`, a restart of the backend and
  workers, then `clear-cache`. No data changes: Setelan Akses rows, accounts and releases stay. A System Manager finds
  the User list and Setelan Akses under Developer > Akun, and the PC update window in Lokasi > Rilis PC SPBE.
  Rollback: the earlier image plus `migrate` puts both tiles back.
- Release note (v0.0.145, Abel 2026-12-25, one SPBE tile, Developer look): `migrate` deletes the four SPBE icons and
  sidebars (Laporan SPBE, Dokumen SPA LO, Data Kendaraan, CCTV Gate) and projects Setelan Akses again (an Admin SPBE gets
  the SPBE tile). New CSS and JS bundles, so `bench build --app bpt`. `hooks.py` changed (the menus' write fence): restart
  the backend and the workers, then `clear-cache`.
- Release note (v0.0.137, Abel 2026-12-22, the tag side): `migrate` adds Tag RFID SPBE `sisi` (SOPIR/KENEK, not
  replicated); `bench build --app bpt` for the Master SPBE bundle; `hooks.py` unchanged. Deploy the cloud before
  spbe-gate sends `sisi`: an older cloud drops it and stores the tag without a side. Old tags stay blank ("Sisi belum
  diisi" on Master SPBE, null in `tarik_master`).
- Release note (v0.0.102-v0.0.105, Abel 2026-12-17): `migrate` adds Ketidaksesuaian SPBE, Event Palang SPBE, Mutasi
  Stok SPBE and Tag RFID SPBE, the `mor` fields, and runs patches `master_spbe_mor` and `akses_spa_hanya_mor`;
  `hooks.py` changed, so restart the backend and workers, then `clear-cache`. Deploy the cloud before spbe-gate's
  matching version reaches a PC SPBE: an older cloud refuses the new visit fields and the doors `tarik_master`, `cari`,
  `daftar_tag` and `gi`, and before v0.0.104 a 2-character reason is answered `reason-rentang` (the item stays in the
  gate's queue). v0.0.105 has nothing to migrate.
- Release note (v0.0.106, Abel 2026-12-17, one PT with a BPT and an SPBE): `hooks.py` is unchanged, so no backend restart
  is needed; run `bench build --app bpt` for `bengkel.bundle.js`. `migrate` runs `peran.sinkron`, which re-scopes the
  owners by their roles' site kind (a Pemilik BPT-only owner of a PT that also has an SPBE loses the SPBE's stations and
  downtime; an owner whose only owner role does not match its only site's kind is refused: fail closed) and drops the
  Warehouse permission of SPBE-only users. Stored Setelan Akses `stok` and `kirim` rows for the SPBE roles stay but are
  refused (`TANPA_CAKUPAN`); SPBE-only Max users lose the stock sidebar and DOs. Check the real owners' roles against their
  sites' kind before deploying (`docs/TODO.md`). On the Bengkel page: a PT whose only owner was disabled by hand (a
  departed one) takes a brand-new owner account (a deactivation-marked one still blocks it); an owner stops only when no
  site of the kind of its roles is active (a Pemilik BPT only stops with its BPT though the PT's SPBE runs);
  "Tambah SPBE/BPT" skips the owner step when the PT's owner holds the role already; the suggested code moves on to a
  free one when abbreviation + S/B is the abbreviation itself or taken.
- `bpt_perangkat_ip` (optional): `{"<PC email>": ["<CIDR>", ...]}`. A PC with an entry must call from inside it,
  read from `X-BPT-IP`. That header is trusted only together with `bpt_perangkat_gerbang`.
- `bpt_perangkat_gerbang` (a random secret, at least 32 characters; **always required in mode sumber, with no
  opt-out**, else every PC call is refused `pc:gerbang-config`): nginx's `perangkat.<domain>` server block must overwrite
  `X-BPT-Gerbang-Perangkat` with it and `X-BPT-IP` with `$remote_addr` (the config source and local harness are built,
  `deploy/nginx/bpt-perangkat.conf.in`; not installed on the droplet yet, `deploy/droplet/README.md` "Host perangkat",
  `.claude/rules/replikasi.md` P4 Still open). In tunggal it is needed only when set or when a PC has an IP list; a
  malformed one (not a string of 32+) refuses (fail closed). The app's device layer 0 (`bpt/perangkat_gerbang.py`)
  judges it first and answers `0m:gerbang-config` or `0m:gerbang`, before the PC token gate's own `pc:gerbang-config` /
  `pc:gerbang`. The main vhost must not forward either header, and must keep refusing `Authorization`.
- nginx (config source built, droplet install open, `.claude/rules/replikasi.md` P4 Still open): its own hostname
  `perangkat.<domain>` and a server block (`deploy/nginx/bpt-perangkat.conf.in`, `render.py perangkat`) that forwards
  the sixteen device methods only, POST only, each under two paths (`/api/v1/...`, `render.py` `JALUR_V1`, and the old
  `/api/method/<method>` for a PC with agen-lokasi older than 1.6.0), both to the fixed upstream `/api/method/<method>`:
  `bpt.spbe.kirim`, `bpt.spbe.tarik_dokumen`, `bpt.spbe.cek_dokumen`,
  `bpt.spbe.tarik_master`, `bpt.spbe.cari`, `bpt.spbe.daftar_tag`, `bpt.spbe.gi`, `bpt.spbe.unggah_foto`, `bpt.kejadian.terima`, `bpt.wajah_gagal.terima`, `bpt.retest.kirim`, `bpt.kamera.unggah`,
  `bpt.perangkat.lapor`, `bpt.perangkat.perpanjang`, `bpt.perangkat.aktivasi`, `bpt.perangkat.unduh` (a release bundle
  up to 1 GiB, `proxy_buffering off`; the cloud answers with `X-Accel-Redirect: /protected/...`, so the frappe_docker
  frontend must keep serving `/protected`) (everything else 404), with the two
  overwritten headers above plus `X-BPT-Sertifikat` (the verified client certificate from the device CA; all but
  `aktivasi` are refused by layer 0 without a PEM-shaped one, `0m:sertifikat`), TLS 1.3, and `client_max_body_size 1m`
  (12m on `kamera.unggah`: one WebP panorama of up to 10 MB). The main vhost never serves the PC's device doors (it 404s
  `spbe.kirim`, `spbe.tarik_dokumen`, `spbe.cek_dokumen`, `spbe.tarik_master`, `spbe.cari`, `spbe.daftar_tag`, `spbe.gi`, `spbe.unggah_foto`, `kejadian.terima`, `wajah_gagal.terima`, `retest.kirim`, `kamera.unggah` and `perangkat.aktivasi`/`lapor`/`perpanjang`/`unduh` by path; Desk's own `perangkat.tambah`
  and `cabut`, the Bengkel page, reach the app), and still 404s the retired `bpt.mesin.kirim`. The
  `/api/v1` paths (v0.0.138) exist only once nginx is rendered again (bptauto: the Ansible role `app`); a new image alone does
  not add them, and until then agen-lokasi 1.6.0 uses the old paths. Dev checks: `tools/uji_perangkat.sh` and
  `tools/e2e_salinan.sh uji` checks 10 and 11 (straight to the bench, also with `GERBANG=nginx`).
- `bpt_spbe_batas_panggil` (optional, default 60): `spbe.kirim` calls per 60 s per SPBE PC account; `bpt_spbe_batas_harian`
  (optional, default 20000): `baru` items per SPBE per day; `bpt_spbe_batas_tarik` and `bpt_spbe_batas_cek` (optional, default 30 each): `spbe.tarik_dokumen` and
  `spbe.cek_dokumen` calls per 60 s per SPBE PC account; since v0.0.102 `bpt_spbe_batas_master` (default 30),
  `bpt_spbe_batas_cari` (60), `bpt_spbe_batas_tag` (30) and `bpt_spbe_batas_gi` (60): `spbe.tarik_master`, `spbe.cari`,
  `spbe.daftar_tag` and `spbe.gi` calls per 60 s per account, plus the daily caps per PC account `bpt_spbe_harian_cari`
  (default 3000) and `bpt_spbe_harian_tag` (default 50), 429 past them. A malformed value refuses every call (fail closed).
- Gate CCTV photos (2026-12-21, `spbe.unggah_foto`): `bpt_spbe_batas_foto` (optional, default 60) calls per 60 s per
  SPBE PC account; `bpt_spbe_foto_harian` (optional, default 2000, `spbe.FOTO_HARIAN`) photos stored per SPBE per day,
  past it `tunda`. A malformed value refuses (fail closed). The photos are private Files on the cloud only, never
  replicated (`foto_masuk`/`foto_keluar` are `tidak` in `skema`): back up the cloud's `private/files`. Deploy the cloud
  before the spbe-gate version that sends photos (an older cloud has no such door), and re-render the device host's nginx config (`render.py perangkat`) for its new location.
- Jalur retest (v0.0.58, second reader on it v0.0.60, contract `docs/superpowers/specs/2026-12-02-kontrak-retest-v1.md`): `bpt_retest_batas_panggil`
  (optional, default 60) `retest.kirim` calls per 60 s per PC BPT account; `bpt_kamera_batas_unggah` (optional, default
  120) `kamera.unggah` calls per 60 s per PC BPT account; `bpt_kamera_foto_harian` (optional, default 8000) photos
  stored per BPT per day; `bpt_kamera_tahan_harian` (optional, default 400) doubtful reads the second reader may hold
  per BPT per day, counted from today's Baca Kamera rows (past it the read stays as sent). A malformed value refuses
  every call (fail closed; for `bpt_kamera_tahan_harian` it holds nothing). Deploy the cloud first, then the copy and
  the agent: `Jejak Proses Tabung.asal`/`alasan_manual` change the replicated row hash, and an older cloud answers
  `field-asing` and 404 to the agent. Photos take disk (about 2.9 MB each); object storage is plan C4.
- `bpt_retest_batas_harian` (optional, default 4000): retests stored per BPT and per insertion day by the retest core
  (Retest Demo, the station 12 camera demo and the PC BPT's door `retest.kirim`), also per claimed day (`tanggal`), below the copy's reconciliation limit
  of 5000 rows per BPT-day. `migrate` keeps two composite indexes on `tabRetest Tabung` for the counts. A bad value
  (not a positive integer or its digits) or one above 4000 (`cocok.DAFTAR_MAKS` minus 1000) refuses; Retest Demo
  switches itself off on it.
- A refused PC call writes at most one audit line per account, reason and minute to `bpt.replikasi.log` (the next line
  of that reason says `ditahan`: how many were held back). The retest core logs to `bpt.retest.log` (counts only).
- **Upgrade note (2026-11-17, v0.0.33).** Rename on every cloud or tunggal site that set them: `bpt_mesin_gerbang` ->
  `bpt_perangkat_gerbang`, `bpt_mesin_ip` -> `bpt_perangkat_ip`, `bpt_mesin_batas_harian` -> `bpt_retest_batas_harian`;
  drop `bpt_mesin` and `bpt_mesin_batas_panggil`. A leftover `bpt_mesin_ip` or `bpt_mesin_gerbang` refuses every PC token
  (`pc:konfig-lama`, `auth.KONFIG_LAMA`: else the IP list would be silently dropped). On the cloud a missing
  `bpt_perangkat_gerbang` refuses every PC token (fail closed), so set the new key before the PCs need it. nginx: the
  device host is now `perangkat.<domain>` (DNS name, certificate `perangkat-server.{crt,key}`, include
  `perangkat-gerbang.conf` with `$bpt_gerbang_perangkat`, header `X-BPT-Gerbang-Perangkat`); re-render the utama,
  replikasi and perangkat blocks together (an old block empties only `X-BPT-Gerbang-Mesin`). `migrate` runs the
  patches `peran_pc_bpt` (role Mesin BPT -> PC BPT, its Has Role rows moved), `retest_demo` (DocType Mesin Demo ->
  Retest Demo, settings and sidebar link kept, the old cron row removed) and `jenis_pc_bpt` (Perangkat Lokasi `jenis`
  Mesin -> BPT). PC accounts made before keep their `@mesin.invalid` e-mails (`mesin-...`, `spbe-...`) (new ones are
  `pc-...@pc-bpt.invalid`, `spbe-...@pc-spbe.invalid`). Restart `bench start` (or the stack) after pulling: `hooks.py`
  now names `bpt.retest_demo.jalan`.
- Site PC updates (v0.0.116, `bpt/rilis.py`, `.claude/rules/replikasi.md` Site PC updates). `rilis.KUNCI_PUBLIK`
  holds Abel's Ed25519 release key (2026-12-20). On the cloud: `bpt_github_rilis_token` (Developer > Kunci API;
  fine-grained, Contents: Read, `delta-anugrah/perta-pas-rilis` only). `bpt_rilis_repo` is needed only to use another
  release repo than `rilis.REPO`'s private `delta-anugrah/perta-pas-rilis` (spbe-gate's own CI makes only drafts). Bundles land in `sites/<site>/private/rilis/` (up to 1 GiB each, on the sites volume; not in
  the restic paths, which cover `private/files`, `public/files` and the dump: a lost bundle is pulled again with Ambil
  rilis). The download job runs on the long queue. `unduh` answers with `X-Accel-Redirect: /protected/...`: the
  frappe_docker frontend's `/protected` location must stay.

## Replication (hybrid cloud / on-prem, P2 cloud side)

Off unless site config `bpt_mode` is set; a site without it behaves as before. Design and rules:
`docs/superpowers/specs/2026-10-23-bpt-onprem-cloud-design.md`, `.claude/rules/replikasi.md`.

- Config keys: `bpt_mode` (`sumber`, `salinan` or unset = tunggal; anything else makes migrate fail, and at runtime every fence treats an unknown value as the copy),
  `bpt_replikasi_gerbang` (shared secret, at least 32 characters, nginx sends it as `X-BPT-Gerbang`),
  `bpt_replikasi_klien` (`{email: {"sidik": [sha256 hex of the client certificate DER], "ip": [CIDR]}}`),
  `bpt_replikasi_batas_panggil` (optional, calls per minute per certificate, default 120; must be an integer).
- Order to turn the cloud on:
  1. Deploy this code, restart the workers (the new `doc_events`, the scheduler entry and the logger settings load
     at start), then `migrate`. The first migrate creates the table `tabLog Replikasi`; switch to sumber only after
     a migrate with this code.
  2. `set-config bpt_mode sumber` and `set-config bpt_replikasi_gerbang <random 32+ chars>`, then `migrate` again
     (it reapplies the `blokir` data layer for the new mode). Then wait 60 s or restart the workers: Frappe caches
     site_config for 60 s (`frappe/config.py`), and a worker still reading the old mode writes no log rows. While no
     copy is connected (`bpt_replikasi_klien` unset, on-prem pending, Abel 2026-11-24) Pertamina, Pertamina MOR and
     Admin Pertamina sign in on the cloud and Pertamina/MOR fill Alokasi and SPKs there (Setelan Akses `login`,
     `alokasi_ubah`, `spk_ubah`, on by default).
  3. `bench --site <site> execute bpt.replikasi.log.isi_awal` (logs every existing record, so the first on-prem
     load can go through `tarik`).
  4. `bench --site <site> execute bpt.replikasi.sumber.buat_klien --kwargs "{'email': '<email>', 'keluar': '<file>'}"` (creates the
     replication user and writes its `key:secret` to a NEW 0600 file; `make setup-cloud` does steps 2-4 and the accounts).
  5. Fill `bpt_replikasi_klien` for that user, but only as part of the on-prem hand-over below.
- **Hand-over when on-prem arrives (required, in this order).** Until then the cloud owns Alokasi and SPK; once
  `bpt_replikasi_klien` is set the copy owns them and pushes them every minute, and the cloud refuses those writes
  (`akses.ada_salinan`, `alokasi.TOLAK_CLOUD`, `spk.TOLAK_CLOUD`).
  1. Before the copy's first `dorong_alokasi` / `dorong_spk` (its first puller round with `bpt_mode salinan`), fill
     the copy's Alokasi rows (figures and annealing) and its SPKs with their PDFs from the cloud, once. Otherwise the
     copy's empty figures (zeros from `alokasi.sinkron`) overwrite the cloud's, and SPKs uploaded on the cloud never
     reach the copy (the push only goes copy to cloud). There is no import tool yet (out of scope of the Setelan Akses
     plan): build or do it by hand before go-live, and check the counts on both sides. The import must also move the
     copy's naming-series counter for `SPK-.YYYY.-.#####` past the highest cloud-made SPK of each year (`tabSeries`,
     key `SPK-<YYYY>-`), else the copy's next SPK reuses a cloud name and `sumber.spk` answers `tolak` for it.
  2. Set `bpt_replikasi_klien` on the cloud and, in the same step (required: `sumber.buat_klien` does not write the
     config, so nothing does it for you), `bench --site <cloud> execute bpt.alokasi.baca_saja_cloud` (or `migrate`):
     the refusals hold at once, but the screens offer the figures as editable, and answer with a dialog, until it runs.
  3. Nothing to switch for Pertamina's sign-in (automatic since 2026-11-24, leak hunt RISK 1): with
     `bpt_replikasi_klien` set the cloud refuses Pertamina, Pertamina MOR and Admin Pertamina whatever Setelan Akses
     says (`akun._tanpa_login`), ends their open cloud sessions at their next request (`tolak_sesi`), and locks their
     `login` on the Setelan Akses screen. They sign in on the copy.
- **Do not turn on sumber on an internet-facing host before the nginx replication server block exists (P4/P5).**
  The block, its installer and the runbook are built (`deploy/droplet/README.md`, "Gerbang replikasi (P4)"), but the
  rule stays in force until the droplet rollout (P4 plan Task 7) is done and `tools/uji_gerbang.sh` passes against it.
  Rollout status (2026-11-07): the gate is installed on the droplet (`sinkron-bpt.smagri.id:8443`, port open in
  ufw and the Cloud Firewall `autoerp-prod-fw` for the laptop's IP only, the laptop resolves the name through
  `/etc/hosts`), demo-bpt runs v0.0.9 with layer 0 (a valid certificate gets 403 `Ditolak` while it is tunggal), and
  hand probes pass (no certificate 400, other paths and `cmd` 404, main vhost `tarik` 404 and `Authorization` 403).
  The full `uji_gerbang.sh` run is still open, so the rule holds.
  Without layers 1-3 the `X-BPT-*` headers can be forged and the only guard left is the API key plus the gerbang.
  The gate secret's include is `set $bpt_gerbang "<48 hex>";`; the cloud's `bpt_replikasi_gerbang` holds the same value.
  The nginx `location =` allow-list must hold every method of `replikasi.sumber.METODE`: `tarik`, `ringkasan`,
  `daftar`, `ambil`, `alokasi` and `spk` (both POST: the copy's Alokasi and SPK pushes, the only writes into the
  cloud). `spk`'s location takes a body up to 12m (one SPK PDF of at most 10 MB plus its rows); the others 2m.
- After a cloud database restore from a backup, delete the Redis keys `bpt_replikasi_kursor:*` and plan a full
  on-prem resync: the log numbers go back, and `tarik` answers 417 "Kursor di depan sumber" to a cursor ahead or to
  a cursor whose log row has another fingerprint (`tanda`: the copy echoes the name and `creation` of the row at its
  cursor on every pull, so a restored cloud that numbered past it is caught too). Recovery (also for "Kursor terlalu
  lama"): back up the copy; on the cloud `bench --site <cloud> execute bpt.replikasi.log.tanda_kursor` (prints
  `{kursor, tanda}`), then `bench --site <cloud> execute bpt.replikasi.log.isi_awal`; on the copy
  `bench --site <copy> execute bpt.replikasi.salinan.setel_kursor --kwargs "{'kursor': K, 'tanda': 'T'}"`
  (System Manager, audited; it clears the stop). Runbook: `.claude/rules/replikasi.md` (Puller).
- Upgrading a copy that already pulls to this version: its stored cursor has no fingerprint yet, so its first pull
  stops with "Kursor di depan sumber". Run the same pair once (`log.tanda_kursor --kwargs "{'urutan': <copy's
  kursor>}"` on the cloud, `salinan.setel_kursor` on the copy); no `isi_awal` is needed.
- The copy's archive brake (more than 100 rows in a page, or over 5 % of a DocType counted over the day; up to 2 a
  day always pass) stops the puller (`batas-arsip:<doctype>`); after checking what the cloud deleted, approve that
  one held page with `bench --site <copy> execute bpt.replikasi.arsip.setujui --kwargs "{'doctype': '<doctype>',
  'jumlah': <n>}"`. The approval is bound to that page's deletes and renames; `setujui` refuses any other stop (use
  `salinan.lanjutkan` after fixing it). Status Replikasi cannot be edited from Desk or `frappe.client`.
- A merge (rename with "merge with existing") of a Workstation, Workstation Type, Plant Floor or any replicated
  record is refused on the cloud: the copy could never follow it. Rename only.
- **Never set `FRAPPE_SENTRY_DSN`** (or enable telemetry): `setup` keeps System Settings `enable_telemetry` at 0 on
  every site. With both on, Frappe's `capture_exception` would send request bodies (a PC SPBE batch) and the
  `X-BPT-Gerbang`, `X-BPT-Gerbang-Perangkat`, `X-BPT-Sertifikat` and `X-BPT-IP` headers (the gate secrets) to Sentry.
- After changing `bpt_mode` (either way), run `migrate` (it reapplies the `blokir` data layer for the new mode),
  then wait 60 s or restart the workers (site_config is cached for 60 s).
- Adding a client after the first purge (`log.bersihkan`, rows older than 30 days): note
  `log.tanda_kursor()` (number and fingerprint), run `log.isi_awal()` again, and set the new client to them with
  `salinan.setel_kursor`, not 0.
  `tarik` answers 417 "Kursor terlalu lama" to a cursor below the purge line, because that page would miss rows.
- `bpt_buka_semua` is ignored in sumber and salinan.
- **Copy (salinan) config keys** (paths only, in site config): `bpt_mode` `salinan`; `bpt_salinan_url` (https only);
  `bpt_salinan_token_file` (file with `key:secret`, mode 0400/0600); `bpt_salinan_sertifikat` (client certificate);
  `bpt_salinan_kunci_privat` (its private key, 0400/0600); `bpt_salinan_ca` (our private CA, the only trust anchor);
  optional `bpt_salinan_proxy` (`http(s)://host:port`). A missing or loose-permission file stops the puller ("config-salinan").
- **Certificates (found by the two-site test, Task 13):** the copy's Python (3.13+) verifies with
  `VERIFY_X509_STRICT`: the cloud's server certificate must carry an Authority Key Identifier (and the CA proper
  extensions), or every pull fails as `jaringan` with "Missing Authority Key Identifier" in a manual `Klien()` call.
  Check Pertamina's or our CA's certificates before go-live (`openssl x509 -noout -text | grep "Authority Key"`).
  The dev stand-in for the whole chain is `tools/ca_dev.sh` + `tools/gerbang_dev.py` + `tools/e2e_salinan.sh`
  (`.claude/rules/tools.md`).
- **Data the copy refuses:** `periksa` stops the puller (tahap Berhenti) on any `<` or `>` in a replicated value. The
  seed's Tebal Plat afkir text had one ("< 1,905"); `bpt.patches.jejak_tanpa_sudut` rewrites it on `migrate`, so
  migrate the cloud before `isi_awal`. A System Manager typing `<` or `>` into a replicated field on the cloud stops
  the copy the same way (fix the value on the cloud, then `salinan.lanjutkan` on the copy).
- **Setup wizard and modes:** the wizard's own user gets every role, and the cloud refuses a role whose Setelan Akses
  `login` is off on save (Pertamina's three once on-prem is installed); run the wizard without a user (Administrator
  only), or create users afterwards with the roles of their mode.
- **Copy processes:** the scheduler must run (`putaran_terjadwal` fires every minute) and a worker must serve the
  `long` queue (`cocok.malam` daily, `cocok.penuh` weekly).
- **Copy egress:** the only outbound traffic is mTLS HTTPS to the cloud replication host (through the optional proxy), which
  must allow exactly the 6 methods `tarik`, `ringkasan`, `daftar`, `ambil`, `alokasi`, `spk`, with a request body
  limit of at least 12 MB (an SPK push carries one PDF). No Anthropic or Telegram egress (the camera's second reader is off there too; the Asisten is off
  on the copy). The only other outbound is the internal SMTP for OTP enrolment.
- **Salinan (on-prem copy):** the replicated DocTypes are read-only for everyone (`replikasi.kunci`), and there is no
  Asisten, stock, DO or sign-up (Website Settings `disable_signup` is set by migrate); `seed_demo` is refused. After
  editing `hooks.py` restart the workers (the fence is a `doc_events` entry); after setting `bpt_mode salinan` run
  `migrate`.
- **OTP per role on the cloud (Abel 2026-12-20):** Administrator and every System Manager account (developers) always sign in with the OTP; the Setelan Akses roles (Pertamina, Pertamina MOR, Admin Pertamina, Pemilik BPT, BPT User, Pemilik SPBE, SPBE User, Admin SPBE) sign in by password alone unless Developer > Sistem > Setelan Akses switches their row "Wajib OTP (login cloud)" on (off by default but for Pemantau SPBE; `akun.perlu_otp`). The first deploy with it ends every System Manager and Administrator session on the cloud once (they carry no OTP mark yet); owners' and operators' sessions stay. Switching `otp` on for a role ends that role's password-only sessions; an account not enrolled yet then needs Reset OTP (a fresh temporary password) to see the QR. Sign-in lockout: Frappe's own is pinned off on the cloud and the copy (it answered a real e-mail differently from an unknown one); `akun._batas_login` refuses an account (every spelling of it, its username and the OTP step count together) or an unknown name after 10 attempts in 10 minutes with the usual "Invalid login credentials". There is no per-address limit; add nginx `limit_req` on `/api/method/login` before the pilot. A locked-out user waits up to 10 minutes (a new temporary password does not lift it); a sign-in clears the count. Anyone who knows an e-mail can keep it locked this way: look for `batas-login` in `logs/bpt.akun.log`. The reset of an account that needs the OTP must come from a manager whose own sign-in used the OTP (System Manager always does). The copy is unchanged (OTP for everyone).
- **2FA on the cloud (akun-cloud plan, 2026-10-29):** `migrate` in mode sumber turns on 2FA (OTP app, issuer "PERTA PAS Cloud") for the users `akun.perlu_otp` names (above): Administrator and System Manager always, the Setelan Akses roles only where their `otp` is on (Pertamina's three sign in at all only while their `login` is on: on-prem pending; none once `bpt_replikasi_klien` is set). PC accounts and the replication user sign in by token and never meet it; Administrator, System Manager and any other Desk user's token is refused on the cloud. The first `migrate` that turns it on ends every session. Runbook: (1) after that migrate run `bench --site <cloud> execute bpt.replikasi.akun.reset_otp` for Administrator (it prints `{uri, kunci}` to scan; Administrator never enrols over the web there), including clouds that ran commit a87fc55 or earlier; (2) every existing cloud account that needs the OTP (System Manager, and a role whose `otp` is on) needs `reset_otp --args '["<email>"]'` before its first OTP sign-in: /login shows the QR only to an account with a fresh temporary password, so hand over the printed temporary password in person (24 h, must be changed); an account of a role with `otp` off signs in by its password and needs no reset; (3) the developer account (System Manager) enrols the same way; (4) a mistyped `bpt_mode` fails closed (no QR for Administrator). Owners then run their operators on the Pengguna screen (`pengguna-bengkel`): create the BPT (Plant Floor) before the owner, since an owner with no BPT is refused everything. A lost phone: the owner resets an operator's 2FA on that screen; owners and developers by `reset_otp` on the bench. Frappe's forgot-password and reset links are refused on the cloud and the copy (leak hunt N1): a forgotten password is a new temporary password from the owner's screen or `reset_otp`. /login's "Lupa Kata Sandi" answers in its button "Reset sandi sendiri tidak tersedia. Hubungi admin akun Anda." for every address (no dialog), an old /update-password link says the same, and the User form has no "Reset Password" or "Reset OTP Secret" button. So a Desk user a System Manager creates on the cloud or the copy gets "Send Welcome Email" off (its link would be refused anyway) and its first password from `reset_otp --args '["<email>"]'` (cloud), the owner's Pengguna screen (operators) or the Admin Pertamina screen (copy). Temporary passwords issued before that fix show no QR: issue them again. The QR is also bound to the stored password hash (`akun.ikat_sandi`): a passlib hash-scheme or rounds change that rehashes passwords at sign-in withholds the QR from every temporary password still outstanding, so after such an upgrade issue those again. Demo (tunggal) keeps the password sign-in and Frappe's forgot-password.
- **2FA on the copy:** `migrate` in mode salinan turns on 2FA by OTP app (issuer "PERTA PAS") for every user
  (Pertamina, Pertamina MOR, Admin Pertamina, System Manager and any desk user a System Manager adds: the flag is on
  Role "All"; a password reset after N days stays off: Frappe checks the password age
  before the OTP and answers with a reset key that signs in without one). Administrator needs the OTP too (Abel
  2026-10-29; Frappe exempts it by name, `akun._2fa_admin` undoes that on a copy). Every account, Administrator
  included, enrols at its first sign-in: after the password, /login shows the QR and the manual key
  (`akun._qr_login`, no e-mail), and the first right code completes it. Still use a named System Manager account for day-to-day work. On top of Frappe's
  own check, the copy refuses any session of these users that did not come from a verified-OTP sign-in (reset key,
  invitation, e-mailed login link, social/OAuth/LDAP, impersonation, or 2FA switched off later). The first `migrate`
  that turns 2FA on ends every session, Administrator's included (patch `sesi_admin_salinan` did the same once for
  copies set up before Administrator needed the OTP). A reset-key page still changes the password
  (no session, the key is cleared): the user then signs in normally with the OTP.
  - **No e-mail needed.** Frappe would e-mail the QR link at a first sign-in (and fail without a default outgoing
    Email Account); on the copy `akun._qr_login` shows it on /login instead. Only an account `cek_login` would let in
    gets it: an expired temporary password, a forbidden role, or a sign-in outside the user's allowed IPs or hours sees "ask Admin Pertamina". Accepted risk: whoever
    holds a not-yet-enrolled account's password enrols first, so hand temporary passwords over in person (they expire
    after 24 h and must be changed at sign-in; a new one also replaces a not-yet-enrolled account's OTP secret).
  - **Lost phone:** an Admin Pertamina resets the user's 2FA on its screen (Pengguna, "Reset OTP"; it also ends the
    user's sessions); the user re-enrols through the QR shown at the next sign-in. A System Manager can still
    do it in Desk; Administrator's own: `bench --site <site> execute bpt.replikasi.akun.reset_otp`. Check the System Manager account itself can enrol before relying on it.
- **First Admin Pertamina and accounts (Task 10):** on the copy run
  `bench --site <site> execute bpt.replikasi.akun.buat_admin --args '["admin@pertamina.example"]'`; it prints a
  temporary password once. Give it to the person: at the first sign-in (password, then the OTP) Desk shows a dialog
  that can't be closed until the password is changed; the server refuses every other request meanwhile. A temporary
  password stops working after 24 hours (issue another from the screen). Admin Pertamina then adds Pertamina,
  Pertamina MOR (with its MOR) and other admins on the Pengguna screen, and gives each a temporary password. An admin
  holds Admin Pertamina and Pertamina, so it reads the BPTs at Pertamina level. Admins can disable, change and reset
  each other (password, 2FA; audited as `peer`), but never themselves (no temporary password, no deactivating); an
  admin never gets System Manager. Keep Frappe's Recorder (Desk > Recorder) off on the copy: it stores each request's raw form, passwords included, unsanitized. The copy also pins the password policy (zxcvbn score 2 or more); on an existing copy the first `migrate` that adds
  the policy keys ends every session once (everyone signs in again with the OTP). Every action writes a
  JSON line to `sites/<site>/logs/bpt.akun.log` (no passwords).
- Once on-prem is installed (hand-over above), Pertamina accounts exist only on the copy, owner and operator accounts
  only on the cloud; while it is pending Pertamina's accounts live on the cloud (Setelan Akses `login`, its first Admin
  Pertamina from `make setup-cloud ADMIN_EMAIL=...`). A user holding a role its server refuses is refused at sign-in (`Invalid login credentials`, the reason only in the audit log) and an open
  session ends. Setting a mode on a site that already has such users does not delete them: they just can't get in.

## Target server: the smagri.id droplet

Since 2026-12-02 the client demo runs on its own 2 GB droplet built with `deploy/ansible` and bpt's stack here is
removed (`deploy/droplet/README.md`, Rebuild the demo); this section describes the old shared home.
Proposed home of the client demo, next to the sawit apps, which must keep running. Checked read-only on 2026-10-22
(`ssh autoerpprod`). Don't write its IP into the repo: Cloudflare hides it.

- **What runs there.** Docker only, behind the host's nginx and certbot. DNS on Cloudflare, proxied, SSL Full (strict).
  - `app.smagri.id` and `demo.smagri.id`: one AutoERP stack (`/opt/autoerp`, Frappe/ERPNext 16.35.0, MariaDB 10.6)
    on 127.0.0.1:8080; the Host header picks the site.
  - `demo-autograde.smagri.id`: `/opt/autograde-demo` on 127.0.0.1:8100, capped at 700 MB and 1 CPU so it dies
    before production does.
  - Portainer on 127.0.0.1:9443. Only 22, 80 and 443 are public.
- **Size.** DigitalOcean Basic Regular: 2 vCPU, 3.8 GB RAM, 2 GB swap, 48 GB disk (34 GB free). The CPU idles. The
  AutoERP stack (two gunicorn workers) uses about 1.5 GB; the lowest available RAM over 2026-10-18..22 was 1.77 GB.
  bpt at about 1.9 GB (its caps since the queue went to 500m, 2026-11-20; 1.5 GB from mariadb 600m, 2026-11-18) is comfortable, which leaves the
  droplet almost nothing. For headroom, resize it "CPU and RAM only" to 8 GB: reversible, but it needs a power-off of
  a few minutes. Docker and nginx start at boot and every container has `restart: unless-stopped`, so all apps come
  back by themselves. Measured on the live bpt stack (2026-10-22): idle about 400 MB; during the 7-day seed (about
  20 min) the seed process peaked near 370 MB, mariadb near its 300m cap (400m, now 600m), and the server's available RAM bottomed at
  1079 MB. 30 days (≈310,000 retests) took 85 min. Load test 2026-10-23 (`node tools/demo_tes.mjs`): lists and forms
  1–3 s, BPT Live 12–16 s to a rendered twin, Asisten 16–30 s, a full-day Surat Jalan (1,415 cylinders) 32–34 s
  (CPU-bound in WeasyPrint); backend raised 300m → 450m (it sat at its cap); the server never went below 1.27 GB
  available and the sawit apps answered 200 in about 0.15 s throughout.
- **Replication gate facts (P4 Task 1, read on 2026-11-07 as `deploy`).** nginx built with `http_ssl_module` and
  `http_realip_module`; nginx 1.24.0 (Ubuntu) with OpenSSL 3.0.13, so TLS 1.3 (the same nginx version as `tools/nginx_lokal.sh`'s
  `NGINX_VERSI`); Python 3.12.3. Listening: 22, 80 and 443
  public (443 IPv4 only), 127.0.0.1:8080, 8090 (bpt), 8100, 9443; **8443 is free**. `smagri.conf` holds four domains,
  each certbot-shaped: a 443 block (`listen 443 ssl; # managed by Certbot` after `server_name`) and a port-80 block;
  `server_name demo-bpt.smagri.id;` appears in exactly 2 blocks (`nginx_bpt.BLOK_BPT_DIHARAPKAN` 2 holds; in its
  80 block `server_name` comes before `listen 80`). Neither `nginx.conf` nor `conf.d` sets `set_real_ip_from`,
  `real_ip_header` or `limit_req_zone`, so the gate's http-context lines clash with nothing of sawit's. ufw is active
  (default deny incoming) and allows 22, 80 and 443 from anywhere: the "only Cloudflare reaches 80/443" rule above
  must then live in a DigitalOcean Cloud Firewall (to confirm in the console), so port 8443 needs a rule in ufw and in
  that Cloud Firewall (`deploy/droplet/README.md`, Gerbang replikasi, step 1). The gate's hostname can't be proxied by
  Cloudflare (it would end the client certificate's TLS) and a DNS only record would publish the origin IP, so the
  on-prem machine resolves it through `/etc/hosts`.
- `app.` and `demo.` are two sites on one stack, with no process of their own: switching one off frees no RAM, and
  stopping the stack also breaks demo-autograde, whose `ERP_URL` is demo.smagri.id.
- **A fourth subdomain needs no downtime**: no name or port clashes.
  1. A proxied A record on Cloudflare for the new name (there is no wildcard).
  2. bpt as its own compose project (`/home/deploy/bpt`) with its own MariaDB 11.8 (AutoERP's is 10.6 and is production),
     Redis and volumes, on 127.0.0.1:8090.
  3. `mem_limit` on every container, about 1.9 GB in total (backend 450m, mariadb 600m since 2026-11-18, queue 500m since 2026-11-20; defaults since 2026-11-19, `BPT_MEM_BACKEND`/`BPT_MEM_MARIADB` and the other `BPT_*` sizes raise them: `deploy/droplet/README.md`, Server size) (one gunicorn worker, one queue worker), and a high
     `oom_score_adj`, so bpt dies first, like the autograde demo.
  4. A new `server` block at the end of `/etc/nginx/sites-available/smagri.conf` (sawit's rule: one file for every
     domain; back it up first; `deploy/droplet/nginx-demo-bpt.sh` does this and restores the backup if the test
     fails), then `nginx -t`, `systemctl reload nginx` (graceful) and `certbot --nginx -d <name>
     --redirect` (that domain only). Cloudflare record Proxied first, then certbot: the origin's 80/443 are closed to the internet (only Cloudflare
     reaches them), so HTTP-01 on a DNS only record times out (sawit's older order, 2026-10-22). These
     need root: `deploy`'s sudo asks for a password and root SSH is refused, so Abel runs them himself. That is the
     first install only: every later change to bpt's nginx part (the replication gate, the hardened vhost, a new IP,
     a CRL) goes through `deploy/droplet/nginx-bpt.sh` (`deploy/droplet/README.md`, Gerbang replikasi (P4)).
- **Release like autoerp does**: its `.github/workflows/deploy.yml` (a `v*.*.*` tag builds the image and pushes it to
  ghcr, then over SSH backs up, swaps the tag in `.env`, migrates, and rolls back if unhealthy) and
  `deploy/Containerfile`. bpt's own: `deploy/Containerfile` and `.github/workflows/image.yml` build, check
  (`deploy/check_image.sh`), push and prune old GHCR tags (keep 5), with no deploy step; the droplet side is
  `deploy/droplet/README.md`.
  Only the first setup (site, Indonesian wizard, `install-app bpt`, seed) is done once, by
  hand, inside the container.
- **Never build the image on the droplet**: a Frappe asset build can exhaust its RAM and take production down. Build
  it in CI (autoerp's images come from `ghcr.io/delta-anugrah`) or with buildx for linux/amd64, and pull it from a
  registry. A `docker load`ed image is lost to the weekly `docker image prune -a` (Sunday 03:30, images unused for
  7 days) once its containers are removed.
- Other memory users: AutoERP's deploys (migrate), its nightly backup (02:15) and monthly restore test (03:45 on the
  2nd), and a root `resource-check.sh` every 15 minutes (`/opt/monitor`, unreadable as `deploy`). It alerts Discord on any Exited container except `autoerp-configurator`,
  so after every `docker compose up -d` or `restart` of bpt: `docker compose rm -f configurator`.
- A layout reseed (`deploy/droplet/reseed-layout.sh`) restarts mariadb right before its seed: a mariadb that had run a
  while sat near its 400m cap and was killed by the bulk inserts (laptop, 2026-11-18). The web loses the database for
  a few seconds; the script removes `configurator` itself and checks that scheduler and queue run again.
- The droplet's GHCR login is the account `supportusahaai`; it needs read access to the bpt repo to pull its image.
- GHCR keeps the newest five bpt versions, one per tag (`image.yml`'s last step, `continue-on-error`; 37 tags of ~3.6 GB had piled
  up, 2026-11-30). A rollback below those five means rebuilding the old tag; the step needs Admin on the package
  (`deploy/droplet/README.md`, New version).
