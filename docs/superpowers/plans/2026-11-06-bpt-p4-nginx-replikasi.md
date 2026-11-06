# P4: nginx replication gate (mTLS + IP allowlist) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Put the real nginx gate (spec §6.2 layers 1-3) in front of the cloud's replication endpoints, prove it locally
with real nginx and negative tests, then install it on the smagri droplet next to the sawit apps and prove it again from
outside, so the cloud may later switch to `bpt_mode sumber` on `demo-bpt.smagri.id`.

**Architecture:** One nginx config source in the repo (`deploy/nginx/`), rendered by one stdlib Python script for both
the local Docker nginx and the droplet's host nginx. The replication server block listens on one dedicated port with
TLS 1.3, a client certificate from our private CA (plus CRL), an IP allowlist, exact `location =` for the five
`sumber.METODE`, and it overwrites `X-BPT-Gerbang`, `X-BPT-Sertifikat`, `X-BPT-IP` and empties `X-Forwarded-For`. The
existing `demo-bpt.smagri.id` vhost (bpt's own) becomes a managed, marker-wrapped region of `smagri.conf` that strips
every `X-BPT-*`, overwrites `X-Forwarded-For`, refuses `Authorization` and the replication and machine paths. Secrets,
keys and the allowed IP live in root-only include files under `/etc/nginx/bpt/`, never in `smagri.conf` or the repo.

**Tech Stack:** nginx (version pinned to the droplet's, found in Task 1), OpenSSL 3 (`openssl ca` for the CRL and
dated certificates), bash, Python 3 stdlib (renderer and the `smagri.conf` editor), Docker (local nginx), the existing
`tools/e2e_salinan.sh` two-site test (`cloud.localhost`, `onprem.localhost`).

**Spec:** `docs/superpowers/specs/2026-10-23-bpt-onprem-cloud-design.md` §6.2 (layer table), §9 Cloud and CA privat,
§11 Simulasi lokal (P4), §15 T1, T4, T5, T8-T11. Decisions: memory `cloud-demo-p4-dan-daftar-bpt` (Abel 2026-11-06).
Read with `docs/deploy-prep.md` (Replication, Target server) and `.claude/rules/replikasi.md` (Endpoint guard).

## Global Constraints

- Outside bpt, touch only: one managed region appended to `/etc/nginx/sites-available/smagri.conf`, one DNS record, one
  firewall port. Every other byte of `smagri.conf` must stay identical (the editor asserts it).
- Every root command is handed to Abel with its rollback; Claude never runs sudo on the droplet. `nginx -t` before
  `systemctl reload nginx` (never restart); a failed test restores the backup automatically.
- No droplet IP, laptop IP, secret, key or certificate in the repo, a commit message or a log. The droplet IP is
  hidden by Cloudflare (`docs/deploy-prep.md`).
- The `location =` allowlist is exactly `tarik`, `ringkasan`, `daftar`, `ambil`, `alokasi`
  (`bpt.replikasi.sumber.METODE`, the source of truth); the renderer reads it from there and asserts
  `tools/gerbang_dev.py`'s copy matches (Task 3).
- TLS 1.3 only on the replication port; client certificate required (`ssl_verify_client on`), our CA only, CRL on.
- Certificates: EC P-256, both key identifiers (Python 3.13+ `VERIFY_X509_STRICT` refuses a leaf without an Authority
  Key Identifier), 90 days for server and client (spec §9).
- Shell rules for every agent: simple commands, no `$(...)` chains in read commands, no `rm -rf` (use `mktemp -d` in
  the scratchpad), file edits via Edit/Write. Scripts in `tools/` and `deploy/` use bash with `set -euo pipefail`.
- Terminal and script text: professional Indonesian, no "lu/gua" (memory `teks-terminal-profesional`).
- Tests touch only our own systems: local Docker, `cloud.localhost`, `onprem.localhost`, and the droplet's bpt port.
  No port scan of the droplet beyond the one bpt port (spec §11).

## Review Focus

1. **certbot's edits to the demo-bpt vhost.** certbot added `listen 443 ssl`, certificate lines and a second redirect
   block; the editor must find both blocks by exact `server_name demo-bpt.smagri.id;`, keep the certificate paths, and
   refuse (no write) if it finds any other count than the shape Task 1 records. Test: fixture with certbot's shape plus
   a decoy `server_name demo-bpt.smagri.id.example;` block in Task 5.
2. **`proxy_set_header` inheritance.** A location that sets any `proxy_set_header` drops every server-level one, so
   the strip/overwrite lines must sit in every `location`. Test: header echo through each location (`/` and
   `/socket.io`) in Task 3.
3. **Encoded or dotted paths** (`%74arik`, `tarik/../ping`, `tarik;x`, `tarikx`, `/api/method/ping`, oauth2) must
   never reach any other method. The block proxies to a fixed upstream path, never the client's URI. Test in Task 3.
4. **Cloudflare client IP on the main vhost.** Without realip, `$remote_addr` is a Cloudflare address and every
   visitor shares one login-throttle bucket; with realip trusting the wrong ranges, a client spoofs its IP. Test: echo
   shows `X-Forwarded-For` equal to the simulated `CF-Connecting-IP` only from a trusted address (Task 3).
5. **Laptop IP change.** A new public IP must be updated in three places (firewall, `/etc/nginx/bpt/replikasi-izin.conf`,
   `bpt_replikasi_klien` ip) by one documented procedure, and a stale entry must fail closed (403/timeout), never open.
   Test: `ganti-ip` in Task 6 plus the 403 check in Task 3.

---

### Task 1: Read-only facts from the droplet (checkpoint with Abel)

**Files:**
- Modify: `docs/deploy-prep.md` (Target server: add the facts below, no IPs)

**Interfaces:**
- Produces: `NGINX_VERSI` (e.g. `1.24.0`), whether `http_realip_module` and `http_ssl_module` with TLS 1.3 exist,
  firewall kind (`ufw` or DigitalOcean Cloud Firewall or both), `PORT` (default `8443`, must be free), the exact shape of
  the current demo-bpt blocks, `python3` version on the droplet, whether sawit's config already sets `set_real_ip_from`.

- [ ] **Step 1: Hand Abel this command list** (read-only; those needing root are marked) and collect the output:

```bash
nginx -V 2>&1 | tr ' ' '\n' | grep -E 'version|realip|ssl|OpenSSL'
python3 --version
ss -ltn
grep -n -E 'server_name|listen|ssl_certificate|set_real_ip_from|real_ip_header|include' /etc/nginx/sites-available/smagri.conf
grep -rn -E 'set_real_ip_from|real_ip_header|limit_req_zone' /etc/nginx/nginx.conf /etc/nginx/conf.d
sudo ufw status verbose            # root
```

Plus: DigitalOcean console > Networking > Firewalls: is a Cloud Firewall attached to the droplet, and its inbound rules.

- [ ] **Step 2: Record the facts** in `docs/deploy-prep.md` Target server (version, modules, firewall kind, port free,
  demo-bpt block shape: line numbers relative, number of `server_name demo-bpt.smagri.id;` blocks). Stop if TLS 1.3 or
  realip is missing: report to Abel before Task 3.

- [ ] **Step 3: Commit**

```bash
git add docs/deploy-prep.md
git commit -m "docs: droplet facts for the replication gate (P4)"
```

### Task 2: Private CA tool `tools/ca_replikasi.sh`

**Files:**
- Create: `tools/ca_replikasi.sh`
- Modify: `.claude/rules/tools.md` (one entry)

**Interfaces:**
- Produces, in a folder outside any git repo (0700, keys 0600, umask 077), via subcommands:
  - `init <folder>`: `ca.key`, `ca.crt` (CN `BPT Replikasi CA`, 825 days, pathlen 0), `openssl ca` database
    (`index.txt`, `serial`, `crlnumber`), empty `crl.pem`.
  - `server <folder> <hostname>`: `server-<hostname>.{key,crt}`, serverAuth, SAN DNS only, 90 days.
  - `klien <folder> <cn>`: `klien-<cn>.{key,crt}`, clientAuth, 90 days; prints `sidik` (SHA-256 of DER, lowercase hex).
  - `cabut <folder> <cert file>`: revokes, rewrites `crl.pem` (CRL valid 30 days).
  - `crl <folder>`: re-issues `crl.pem` (for the runbook's renewal).
  - `uji <folder>` (test fixtures only): `klien-kedaluwarsa.*` (startdate/enddate in 2025), `klien-dicabut.*` (issued
    then revoked), and a second, unrelated CA `liar/` with `klien-liar.*`.
  - `sidik <cert file>`: prints the SHA-256 of the DER.
- Refuses: a folder inside a git repo, `init` over an existing `ca.key`, a hostname with characters outside `[a-z0-9.-]`.

- [ ] **Step 1: Write the self-test** as `tools/ca_replikasi.sh periksa` (no args beyond a scratch folder): runs `init`,
  `server x.test`, `klien onprem`, `uji`, then asserts with `openssl verify -crl_check -CAfile ca.crt -CRLfile crl.pem`:
  server and klien OK, `klien-dicabut` fails "certificate revoked", `klien-kedaluwarsa` fails "certificate has
  expired", `klien-liar` fails "unable to get local issuer"; `openssl x509 -noout -text` of server and klien contains
  "Authority Key Identifier" and "Subject Key Identifier"; key files are mode 600; `sidik` equals
  `openssl x509 -outform DER | shasum -a 256`.

- [ ] **Step 2: Run it before the subcommands exist**

Run: `tools/ca_replikasi.sh periksa <scratchpad>/ca1`
Expected: FAIL (unknown subcommand).

- [ ] **Step 3: Implement the subcommands** with `openssl ca` (Homebrew OpenSSL first, as `ca_dev.sh` does), a
  generated `openssl.cnf` in the folder with `[server_ext]`/`[klien_ext]` sections matching `ca_dev.sh`'s extensions,
  `-startdate`/`-enddate` for the expired fixture.

- [ ] **Step 4: Run the self-test**

Run: `tools/ca_replikasi.sh periksa <scratchpad>/ca2`
Expected: last line `periksa: lulus`, exit 0. Also `shellcheck tools/ca_replikasi.sh` clean.

- [ ] **Step 5: Commit**

```bash
git add tools/ca_replikasi.sh .claude/rules/tools.md
git commit -m "feat(tools): private CA for the replication gate, with CRL and test fixtures"
```

### Task 3: nginx config source, renderer and local negative tests

**Files:**
- Create: `deploy/nginx/bpt-replikasi.conf.in` (the replication `limit_req_zone` + server block, placeholders `@...@`)
- Create: `deploy/nginx/bpt-utama.conf.in` (the hardened demo-bpt vhost: port 80 redirect block and 443 block)
- Create: `deploy/nginx/render.py` (stdlib, Python 3.9+)
- Create: `tools/uji_gerbang.sh` (the negative and header checks against any base URL)
- Create: `tools/nginx_lokal.sh` (starts and stops the local Docker nginx with rendered config)

**Interfaces:**
- `render.py replikasi --host H --port P --situs S --hulu URL --dir D [--gema]` and
  `render.py utama --situs S --hulu URL --dir D --sertifikat-le DIR [--gema]` print config to stdout. `--gema` adds an
  internal echo server block (`listen 127.0.0.1:8099`, `return 200` with `$http_x_bpt_gerbang|$http_x_bpt_ip|
  $http_x_forwarded_for|$http_authorization|$request_uri|<sertifikat present 0/1>`) and points `--hulu` at it.
- `METODE` is read from `bpt/replikasi/sumber.py` by regex on the `METODE = (...)` line; the renderer exits 2 if it is
  not exactly the five names in Global Constraints, or differs from `tools/gerbang_dev.py`'s copy.
- Include files the rendered config expects in `--dir` (`/etc/nginx/bpt` on the droplet):
  `replikasi-ca.crt`, `replikasi-crl.pem`, `replikasi-server.crt`, `replikasi-server.key`,
  `replikasi-gerbang.conf` (one line `set $bpt_gerbang "<48 hex>";`; the location sends `proxy_set_header X-BPT-Gerbang $bpt_gerbang;`; changed in Task 3 review), `replikasi-izin.conf`
  (`allow <cidr>;` lines; the block adds `deny all;` after the include), `cloudflare.conf` (`set_real_ip_from` lines).
- Replication block decisions (pinned): `ssl_protocols TLSv1.3`; `ssl_verify_client on`; `ssl_verify_depth 1`;
  `ssl_crl`; `limit_req zone=bpt_replikasi rate=5r/s burst=20 nodelay`, `limit_req_status 429`;
  `client_max_body_size 2m` (gerbang_dev `BODY_MAKS`); `proxy_read_timeout 120s`; `limit_except GET POST { deny all; }`;
  each `location = /api/method/bpt.replikasi.sumber.<m>` proxies to `<hulu>/api/method/bpt.replikasi.sumber.<m>$is_args$args`
  (fixed path); `location / { return 404; }`; `Host` set to `--situs`; `X-BPT-Sertifikat $ssl_client_escaped_cert`;
  `X-BPT-IP $remote_addr`; `X-Forwarded-For ""`; `X-Real-IP ""`; `X-BPT-Gerbang-Mesin ""`; `Cookie ""`;
  response header `Content-Security-Policy "default-src 'none'"`; `access_log` without query string.
- Main vhost decisions (pinned): the existing proxy and socket.io locations of `deploy/droplet/nginx-demo-bpt.sh`;
  certbot's `ssl_certificate`/`ssl_certificate_key`/`include /etc/letsencrypt/options-ssl-nginx.conf`/`ssl_dhparam`
  lines with `--sertifikat-le`; server-level `include <dir>/cloudflare.conf; real_ip_header CF-Connecting-IP;`;
  in every location `X-Forwarded-For $remote_addr`, `X-Real-IP $remote_addr` and empty `X-BPT-Gerbang`,
  `X-BPT-Sertifikat`, `X-BPT-IP`, `X-BPT-Gerbang-Mesin`; `if ($http_authorization) { return 403; }`;
  `location ^~ /api/method/bpt.replikasi.` and `location = /api/method/bpt.mesin.kirim` return 404.
- `tools/nginx_lokal.sh naik <folder> [--gema] [--izin <cidr>]` runs `nginx:<NGINX_VERSI>-alpine` (Task 1) as container
  `bpt-nginx-uji`, publishes `127.0.0.1:${PORT:-8443}` (replication) and `127.0.0.1:${PORT_UTAMA:-8444}` (main, plain
  HTTP standing in for Cloudflare), hulu `http://host.docker.internal:8001`, situs `cloud.localhost`; it writes the
  include files into `<folder>/nginx/` from the CA folder and `<folder>/gerbang`. `turun` removes the container.
  Default `--izin` is the Docker gateway address the container sees (printed); `cloudflare.conf` trusts the same
  gateway for the test.
- `tools/uji_gerbang.sh <base-url> <ca folder> [--gema] [--utama <url>] [--host <name>]` prints one line per check
  (`ok`/`GAGAL` + what) and exits 1 on any failure. `--host` adds `--resolve` so a hostname maps to 127.0.0.1 locally.

- [ ] **Step 1: Write `tools/uji_gerbang.sh` checks** (curl with `--cacert ca.crt`; status from `-w '%{http_code}'`):

| Check | Request | Expected |
|---|---|---|
| tanpa-sertifikat | GET `tarik`, no client cert | 400 |
| ca-liar | `klien-liar` | 400 |
| kedaluwarsa | `klien-kedaluwarsa` | 400 |
| dicabut | `klien-dicabut` | 400 |
| tls12 | valid cert, `--tls-max 1.2` | handshake fails (curl exit 35) |
| jalur | valid cert: `/api/method/ping`, `/login`, `/api/method/frappe.integrations.oauth2.authorize`, `…sumber.tarikx`, `…sumber.tarik;x`, `…sumber.tarik/../../ping` (`--path-as-is`), `/api/method/bpt.replikasi.sumber.%74arik%2f..%2fping` | 404 each |
| metode | valid cert, `PUT` / `DELETE` on `tarik` | 403 |
| badan | valid cert, POST `alokasi` with 3 MB | 413 |
| batas | valid cert, 40 parallel GET `ringkasan` | at least one 429 |
| gema-timpa (`--gema`) | valid cert, client sends `X-BPT-Gerbang: palsu`, `X-BPT-IP: 1.2.3.4`, `X-Forwarded-For: 1.2.3.4` | echo shows the real secret, the peer address, empty XFF, cert present 1, `$request_uri` exactly the fixed path |
| utama-jalur | main URL `…sumber.tarik`, `…bpt.mesin.kirim` | 404 |
| utama-auth | main URL with `Authorization: token a:b` | 403 |
| utama-gema (`--gema`) | main `/` and `/socket.io/` with forged `X-BPT-*` and `CF-Connecting-IP: 203.0.113.7` | echo: every `X-BPT-*` empty, XFF `203.0.113.7` |
| izin (local only) | `nginx_lokal.sh naik --izin 192.0.2.1/32`, valid cert | 403 |

- [ ] **Step 2: Run it with no nginx up**

Run: `tools/uji_gerbang.sh https://127.0.0.1:8443 <ca folder>`
Expected: FAIL on the first check (connection refused).

- [ ] **Step 3: Write the two templates, `render.py` and `tools/nginx_lokal.sh`** per the Interfaces block. Add
  `python3 deploy/nginx/render.py periksa`: renders both blocks with dummy values and asserts the five exact locations,
  `TLSv1.3` alone, `ssl_verify_client on`, no `$proxy_add_x_forwarded_for`, every `location` of `utama` holding the
  four empty `X-BPT-*` lines, and the `METODE` match.

- [ ] **Step 4: Run `render.py periksa`, then `nginx -t` inside the container, then the checks in echo mode**

```bash
python3 deploy/nginx/render.py periksa
tools/nginx_lokal.sh naik <folder> --gema
tools/uji_gerbang.sh https://127.0.0.1:8443 <folder> --gema --utama http://127.0.0.1:8444
tools/nginx_lokal.sh turun
```

Expected: `periksa: lulus`; `nginx: configuration file ... test is successful` in `naik`'s output; every check `ok`,
exit 0. Then `naik --izin 192.0.2.1/32` and the `izin` check gives 403.

- [ ] **Step 5: Commit**

```bash
git add deploy/nginx tools/uji_gerbang.sh tools/nginx_lokal.sh
git commit -m "feat(deploy): nginx replication gate and hardened main vhost, with local negative tests"
```

### Task 4: Two-site end to end through real nginx

**Files:**
- Modify: `tools/e2e_salinan.sh` (`gerbang_naik`/`gerbang_turun` around line 314-334)

**Interfaces:**
- Consumes: `tools/nginx_lokal.sh naik|turun` (Task 3), `tools/ca_replikasi.sh` folder layout (Task 2).
- Produces: env `GERBANG=nginx` (default stays `dev`, gerbang_dev.py, so existing runs are unchanged). In nginx mode
  `siapkan` reads `klien-onprem.crt` / `server-localhost.crt` names from a `ca_replikasi.sh` folder and the onprem's
  `bpt_salinan_url` is `https://localhost:8443`.

- [ ] **Step 1: Add the `GERBANG` switch** to `gerbang_naik`/`gerbang_turun` (check 5's gate-down step uses the same
  pair, so it stops and starts the container).

- [ ] **Step 2: Run the full test through nginx, real upstream** (needs `make dev` on the cloud/onprem bench):

```bash
tools/ca_replikasi.sh init <folder> && tools/ca_replikasi.sh server <folder> localhost && tools/ca_replikasi.sh klien <folder> onprem
GERBANG=nginx tools/e2e_salinan.sh siapkan <folder>
GERBANG=nginx tools/e2e_salinan.sh uji <folder>
tools/uji_gerbang.sh https://127.0.0.1:8443 <folder> --utama http://127.0.0.1:8444
```

Expected: e2e checks 1-9 `ok`, exit 0; `uji_gerbang.sh` without `--gema` all `ok` (the bench answers behind nginx).

- [ ] **Step 3: Revocation timing (T5).** Remove the client's `sidik` from `bpt_replikasi_klien` on cloud.localhost,
  run one `putaran` on the copy, record seconds until "Ditolak" (expect at most 60 s: site_config cache). Then
  `ca_replikasi.sh cabut` + reload the container and record the time to 400. Write both numbers into
  `.claude/rules/replikasi.md` (Endpoint guard).

- [ ] **Step 4: Run the default mode once more** (`tools/e2e_salinan.sh uji <old ca_dev folder>`) to show nothing broke.
  Expected: 1-9 `ok`.

- [ ] **Step 5: Commit**

```bash
git add tools/e2e_salinan.sh .claude/rules/replikasi.md
git commit -m "test(tools): e2e_salinan runs through real nginx (GERBANG=nginx)"
```

### Task 5: `smagri.conf` editor with a sawit-safety proof

**Files:**
- Create: `deploy/droplet/nginx_bpt.py` (stdlib, Python 3.9+, runs on the droplet as root)
- Create: `deploy/droplet/uji/smagri.contoh.conf` (fixture: fake sawit blocks for `app.`, `demo.`, `demo-autograde.`,
  certbot-shaped demo-bpt pair from Task 1, a decoy `server_name demo-bpt.smagri.id.example;`)

**Interfaces:**
- `ganti(teks: str, wilayah: str) -> str`: removes the certbot-shaped demo-bpt blocks the first time (exactly the
  Task 1 count of blocks whose `server_name` line is exactly `demo-bpt.smagri.id`), or the existing region between
  `# >>> bpt (dikelola deploy/droplet/nginx_bpt.py, jangan diedit manual)` and `# <<< bpt`, and appends `wilayah`
  wrapped in those markers at the end. Raises `ValueError` (no write) on any other shape: zero or unexpected count,
  markers unbalanced, braces unbalanced inside a candidate block.
- `sisa(teks: str) -> str`: the file with the bpt blocks and the region removed. Invariant asserted on every run:
  `sisa(baru) == sisa(lama)`.
- CLI: `nginx_bpt.py tulis --conf F --wilayah W` (backup `/root/smagri.conf.bak-<time>` first, write, print backup
  path), `nginx_bpt.py periksa` (self-test on the fixture).

- [ ] **Step 1: Write the self-test cases in `periksa`**: (a) first run on the fixture removes both demo-bpt blocks,
  keeps the decoy, appends the region; (b) second run with a new region replaces only the region; (c) `sisa` equal
  before and after for (a) and (b); (d) fixture with a third demo-bpt block raises `ValueError`; (e) unbalanced
  markers raises; (f) output of (a) parsed again yields the same `sisa`.

- [ ] **Step 2: Run it before `ganti` exists**

Run: `python3 deploy/droplet/nginx_bpt.py periksa`
Expected: FAIL.

- [ ] **Step 3: Implement `ganti`, `sisa` and the CLI** (brace matching from each `server {` start; comments and
  quoted strings skipped while counting braces).

- [ ] **Step 4: Run it**

Run: `python3 deploy/droplet/nginx_bpt.py periksa` and `python3.14 -m ruff check deploy/droplet/nginx_bpt.py`
Expected: `periksa: lulus`; ruff clean.

- [ ] **Step 5: Commit**

```bash
git add deploy/droplet/nginx_bpt.py deploy/droplet/uji/smagri.contoh.conf
git commit -m "feat(deploy): smagri.conf editor that proves the sawit blocks stay byte-identical"
```

### Task 6: Droplet installer and runbook

**Files:**
- Create: `deploy/droplet/nginx-bpt.sh` (replaces the role of `nginx-demo-bpt.sh` for every later change; the old
  script stays for history with a header line pointing here)
- Modify: `deploy/droplet/README.md` (section "Gerbang replikasi (P4)": DNS, firewall, install, IP change, rollback,
  CRL renewal), `deploy/droplet/nginx-demo-bpt.sh` (header line only)

**Interfaces:**
- Consumes: `render.py` (Task 3), `nginx_bpt.py` (Task 5).
- `sudo bash nginx-bpt.sh pasang <folder>`: refuses unless root, `nginx -t` passes before any change, and `<folder>`
  holds `replikasi-ca.crt`, `replikasi-crl.pem`, `replikasi-server.{crt,key}`, `gerbang` (32+ chars) and `izin`
  (one CIDR per line, each a single /32 or /128). Installs them as root 0600 (certs 0644) in `/etc/nginx/bpt/`,
  writes `cloudflare.conf` from the copy committed in `deploy/nginx/cloudflare-ips.txt` (refreshed by hand from
  https://www.cloudflare.com/ips/ with the date in its header), renders both blocks, calls `nginx_bpt.py tulis`,
  `nginx -t`, reload; on a failed test restores the backup and the previous `/etc/nginx/bpt/`, exits 1.
- `sudo bash nginx-bpt.sh ganti-ip <cidr>`: rewrites only `replikasi-izin.conf`, test, reload, restore on failure.
- `sudo bash nginx-bpt.sh cabut-replikasi`: re-renders the region with the main vhost only (port closed in nginx).
- `sudo bash nginx-bpt.sh balik <backup>`: restores a named backup, test, reload.
- Parameters as env with defaults: `HOST=sinkron-bpt.smagri.id`, `PORT=8443` (Task 1), `SITUS=demo-bpt.smagri.id`,
  `HULU=http://127.0.0.1:8090`.

- [ ] **Step 1: Dry run locally** against a copy of the fixture: `CONF=<scratch>/smagri.conf NGINX_CMD="docker exec
  bpt-nginx-uji nginx" bash deploy/droplet/nginx-bpt.sh pasang <folder>` (the script honours `CONF` and `NGINX_CMD`
  only when not root, for this test). Expected: region appended, backup printed, `sisa` invariant holds.
- [ ] **Step 2: Failure path**: a deliberately broken `replikasi-server.crt` makes `nginx -t` fail; expected: file and
  `/etc/nginx/bpt` copy restored, exit 1, message "GAGAL: ... dikembalikan".
- [ ] **Step 3: Write the README section** with the exact command blocks Abel copies, in this order, each with its
  undo: (1) firewall rule allowing `PORT/tcp` from the laptop IP only (ufw and/or DO Cloud Firewall per Task 1);
  (2) DNS record (see Review note on DNS below); (3) `scp` of the folder to `~deploy/bpt/gerbang/`, then
  `sudo bash ~/bpt/nginx-bpt.sh pasang ~/bpt/gerbang`, then `shred -u` of the copied key and secret in the home folder;
  (4) `sudo certbot renew --dry-run --cert-name demo-bpt.smagri.id`; (5) sawit health: `curl -sS -o /dev/null -w
  '%{http_code}\n'` for `app.`, `demo.`, `demo-autograde.smagri.id` (200, 200, 307).
- [ ] **Step 4: `shellcheck deploy/droplet/nginx-bpt.sh`** clean.
- [ ] **Step 5: Commit**

```bash
git add deploy/droplet/nginx-bpt.sh deploy/droplet/README.md deploy/droplet/nginx-demo-bpt.sh deploy/nginx/cloudflare-ips.txt
git commit -m "feat(deploy): droplet installer and runbook for the replication gate"
```

### Task 7: Rollout on the droplet and tests from outside (Abel runs root steps)

**Files:**
- Modify: `docs/deploy-prep.md` (Replication: what is live, date, measured numbers; no IPs)

**Interfaces:**
- Consumes: Task 6 runbook; a production CA folder on the laptop (`~/bpt-ca`, 0700, never in a repo):
  `ca_replikasi.sh init ~/bpt-ca`, `server ~/bpt-ca sinkron-bpt.smagri.id`, `klien ~/bpt-ca laptop-abel`.

- [ ] **Step 1: Abel runs the runbook** (firewall, DNS, `pasang`, certbot dry run, sawit health). Expected: `OK` from
  `pasang`, certbot "Congratulations, all simulated renewals succeeded", sawit codes 200/200/307.
- [ ] **Step 2: Outside checks from the laptop (allowed IP)**: `tools/uji_gerbang.sh https://sinkron-bpt.smagri.id:8443
  ~/bpt-ca --utama https://demo-bpt.smagri.id`. Expected: every nginx-level check `ok`; a valid request reaches the
  app and answers 403 "Ditolak. ID …" (the demo is still tunggal, layer 5 refuses), which is the expected positive here.
  The `batas` check is skipped remotely (`--tanpa-batas`) so the droplet sees at most ~20 requests.
- [ ] **Step 3: From a non-allowed IP** (Abel's phone hotspot): `curl --connect-timeout 10 https://sinkron-bpt.smagri.id:8443/`
  Expected: timeout (firewall drop), curl exit 28. Then `testssl.sh --quiet sinkron-bpt.smagri.id:8443` from the allowed
  IP: only TLS 1.3 offered, client certificate requested.
- [ ] **Step 4: Record** date, nginx version, results and the T5 numbers in `docs/deploy-prep.md`; mark P4 done in the
  spec status line (§0) and the "Do not turn on sumber before P4" note as satisfied for this host.
- [ ] **Step 5: Commit**

```bash
git add docs/deploy-prep.md docs/superpowers/specs/2026-10-23-bpt-onprem-cloud-design.md
git commit -m "docs: P4 replication gate live on the smagri droplet"
```

### Task 8: Review and docs sweep

**Files:**
- Modify: `CLAUDE.md` (Tools line: new scripts), `.claude/rules/replikasi.md` (P4 notes now done), `.claude/rules/tools.md`,
  `.claude/skills/run-checks/SKILL.md` (when to run `uji_gerbang.sh`, `render.py periksa`, `nginx_bpt.py periksa`,
  `ca_replikasi.sh periksa`, `GERBANG=nginx e2e`)

- [ ] **Step 1: Run `leak-hunter`** on the diff (token/gate bypass class), fix anything it confirms in the owning task's
  files and rerun that task's checks.
- [ ] **Step 2: Run `docs-sync`** with the changed file list; apply its findings.
- [ ] **Step 3: Final run**: `ca_replikasi.sh periksa`, `render.py periksa`, `nginx_bpt.py periksa`, local
  `uji_gerbang.sh --gema`, `GERBANG=nginx e2e_salinan.sh uji`. Expected: all pass.
- [ ] **Step 4: Commit, push branch, open PR** (assignee marcoabelz, reviewer supportusahaai; no Claude attribution).

---

## Out of scope (next plans)

- Switching `demo-bpt.smagri.id` to `bpt_mode sumber` (`make setup-cloud`) and the laptop as the copy: needs this plan done.
- The machine host `mesin.<domain>` block (machines stay off, `bpt_mesin` unset).
- Root + intermediate CA split, CRL automation, load test at 600 BPTs (spec §9/§11; before Pertamina go-live).
- The "Daftar BPT Baru" screen.

## Review note on DNS

A DNS-only record publishes the droplet's real IP, which today only Cloudflare knows; anyone could then aim traffic at
the origin directly (80/443 stay Cloudflare-only, but the sawit apps share the machine). The config above works the
same with no public record: the laptop maps `sinkron-bpt.smagri.id` to the IP in `/etc/hosts`, the certificate name is
unchanged. Task 6 Step 3 (2) writes whichever Abel picks.
