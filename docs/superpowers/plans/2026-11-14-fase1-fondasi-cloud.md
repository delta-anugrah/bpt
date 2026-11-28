# Phase 1, Cloud foundation: device CA and the `mesin.<domain>` gate (Implementation Plan)

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** The cloud gets its own device CA (offline root, a 2-year intermediate the cloud will sign with) and a
`mesin.<domain>` host whose nginx block and app layer 0 let exactly five device methods through: `aktivasi` without a
client certificate, the other four only with one from the device CA.

**Architecture:** `tools/ca_perangkat.sh` reuses `tools/ca_replikasi.sh`'s helpers (made sourceable) to build a root CA
and a `pathlen:0` intermediate in one offline folder, and writes the three files that leave it: the cloud's signer
bundle (`bpt_ca_perangkat`), the chain and the CRL file for nginx. `deploy/nginx/bpt-mesin.conf.in` plus a `render.py
mesin` subcommand render the host (TLS 1.3, `ssl_verify_client optional`, five `location =` blocks, headers
overwritten). `bpt/perangkat_gerbang.py` is the app's layer 0 for that host, the twin of `sumber.saring_gerbang`, keyed
on `X-BPT-Gerbang-Mesin`. The two methods that do not exist yet get stubs (`bpt/perangkat.py`, `bpt/spbe.py`) so the
method table is real from day one.

**Tech Stack:** bash + OpenSSL 3 (Homebrew, `/opt/homebrew/bin/openssl`), nginx 1.24 (Docker `nginx:1.24.0-alpine`,
local test only), Frappe app `bpt` (Python 3.14), `render.py` (standard library, Python 3.9+: it runs on the droplet).

**Spec:** master plan `docs/superpowers/plans/2026-11-14-integrasi-lokasi-cloud.md` (Phase 1, Tasks 1.1 and 1.2;
Global Constraints). Task 1.3 (data contract) is written separately into
`docs/superpowers/specs/2026-11-14-kontrak-perangkat-v1.md` and `docs/superpowers/specs/2026-11-14-kontrak-spbe-v1.md`;
this plan only needs their method names, which the master plan already fixes. Patterns copied from: P4
`docs/superpowers/plans/2026-11-06-bpt-p4-nginx-replikasi.md`, `.claude/rules/replikasi.md` (Endpoint guard, Machine
ingestion, P4).

## Global Constraints

- Outbound only from sites: no open port on a site, no VPN. The cloud host `mesin.<domain>` is the only door.
- One identity per PC: one Frappe user, one API key, one client certificate. Client certificates last 90 days.
- Root CA offline; the cloud holds only the device intermediate (`bpt_ca_perangkat`, a private site file, never in the
  image, never in git, never in argv or a log).
- Secrets live in 0600 files. A gate secret is never on a command line (`set-config` with the value), never echoed.
- No stored `<` or `>` in text that replicates (unchanged by this phase: it stores nothing).
- bpt code: `.claude/rules/code-style.md` (tabs, Indonesian names, English comments, UPPER_CASE tables, every guarding
  module has a `_check()`); UI text Indonesian.
- Agent commands: one simple command per shell call; no `$(...)`, backticks, `for`/`while` loops or subshells; no
  `rm -rf`; bench commands run with cwd `/Users/nexiomacbookpro/Desktop/Projects/pertamina/bpt-bench` (make it the cwd
  with its own `cd` call first). Scratch folders come from a separate `mktemp -d` call; use the printed path.
- Never touch `~/Desktop/frappe-bench`, `~/Desktop/autoerp`, the sites `pks.localhost` / `autoerp.localhost`, or the
  crontab. No `developer_mode` on bpt.localhost.
- After editing `bpt/hooks.py`: restart `bench start` (`make dev` from the repo) and `clear-cache` on every site you test,
  or the cached hooks miss layer 0.
- No em dashes in code, docs or commit messages. Commits: Conventional Commits, no AI attribution lines.
- `__version__` becomes `0.0.29` in this phase (Task 1.2d).

## Decisions fixed here (later phases rely on them)

| What | Value |
|---|---|
| Device CA folder (offline) | `<folder>/root/` and `<folder>/turunan/`, each an `openssl ca` folder in `ca_replikasi.sh`'s layout (`ca.key`, `ca.crt`, `openssl.cnf`, `index.txt`, `serial`, `crlnumber`, `newcerts/`, `crl.pem`) |
| Root | CN `PERTA PAS Perangkat Root CA`, EC P-256, `pathlen:1`, 3650 days, CRL 365 days |
| Intermediate | CN `PERTA PAS Perangkat CA 1`, EC P-256, `CA:true, pathlen:0`, `keyCertSign, cRLSign`, SKI + AKI, 730 days, signed by the root's `openssl ca` (so the root can revoke it), CRL 365 days |
| `bpt_ca_perangkat` | site config = absolute path of a 0600 PEM file, exactly three blocks in this order: the intermediate's private key as unencrypted PKCS#8 (`-----BEGIN PRIVATE KEY-----`), the intermediate certificate, the root certificate. Recommended place `sites/<site>/private/bpt_ca_perangkat.pem` (the sites volume, not the image). Phase 2 loads it with `cryptography` (`load_pem_private_key` on the first block, `load_pem_x509_certificates` for the rest) and refuses a file readable by group or others |
| Files for nginx | `perangkat-rantai.crt` = intermediate + root (also the `rantai` a PC receives); `perangkat-crl.pem` = root CRL + intermediate CRL (nginx's `ssl_crl` checks every level, so both are required) |
| Leaf revocation | by fingerprint in the app (Phase 2 `perangkat.cabut`, status `Dicabut`), immediate; the intermediate's CRL lists only what `openssl ca` in the offline folder revoked (test fixtures, a stolen intermediate's leaves never). The cloud signer writes no CRL |
| Host | `mesin.<domain>` (demo: `mesin-bpt.smagri.id`, DNS only, never Cloudflare-proxied: mTLS ends at our nginx), port 443 by SNI beside sawit; locally `localhost:8445` |
| Headers nginx overwrites | `X-BPT-Gerbang-Mesin` = `$bpt_gerbang_mesin` (include `mesin-gerbang.conf`, exactly `set $bpt_gerbang_mesin "<48 hex>";`; the cloud's `bpt_mesin_gerbang` holds the same value), `X-BPT-Sertifikat` = `$ssl_client_escaped_cert` (empty without a certificate), `X-BPT-IP` = `$remote_addr`; emptied: `X-BPT-Gerbang`, `X-Forwarded-*`, `X-Real-IP`, `Forwarded`, `Cookie`. `Authorization` passes (the PC's token) |
| Fingerprint | no `X-BPT-Sidik` header. nginx's `$ssl_client_fingerprint` is SHA-1, so nginx passes the verified certificate (`X-BPT-Sertifikat`, the P4 header) and the app hashes it: `perangkat_gerbang.sidik() -> str` = `sumber.sidik(header)` (SHA-256 of the DER, lowercase hex, "" when absent). Master plan Task 2.3's "`X-BPT-Sidik` equal to the row's `sidik`" reads as "`perangkat_gerbang.sidik()` equal to the row's `sidik`". Reason: no njs module, no new header to clear on every vhost, one hashing function already tested (`sumber.sidik`) |
| Method table | `perangkat_gerbang.METODE` (five dotted names), `TANPA_SERTIFIKAT = ("bpt.perangkat.aktivasi",)`, all `POST`; only `aktivasi` is `allow_guest` |
| Layer 0 refusal codes | audit `hasil` `tolak:0m:<alasan>`: `mode`, `gerbang-config`, `gerbang`, `jalur`, `cmd`, `sid`, `sesi`, `metode`, `sertifikat` |
| Modes layer 0 admits | `tunggal` and `sumber` (`mesin.kirim` works in both; Phase 2 methods refuse other modes themselves) |
| Rate limits (nginx, per IP) | `bpt_mesin` 10 r/s burst 40 for the host; `bpt_mesin_aktivasi` 6 r/min burst 5 on `aktivasi` |
| Body cap | `client_max_body_size 1m` |
| Local ports | 8443 replication gate, 8444 main vhost, 8445 device host (`PORT_MESIN`) |

## Review Focus

1. A device method reached by another door (the main vhost, `cmd` on `/`, `/api/v2/...`, a trailing slash, a private
   file's path with `cmd`): refused, never run. Tests: `perangkat_gerbang._check` "other spellings outside the gate"
   (Task 1.2a) and `uji_gerbang.sh --utama` paths for `bpt.spbe.kirim` and `bpt.perangkat.*` (Task 1.2b).
2. `aktivasi` is the one path open without a certificate: a Guest `cmd` or a Desk `sid` riding it (query, form, JSON,
   multipart, cookie) must be refused before any method runs. Test: `perangkat_gerbang._check` replays every class on
   the `aktivasi` path (Task 1.2a).
3. A client certificate from another CA, expired or revoked: nginx answers 400 on every path, `aktivasi` included, and
   nothing reaches the upstream. Test: `uji_gerbang_mesin.sh` (Task 1.2c).
4. Forged `X-BPT-Sertifikat`, `X-BPT-Gerbang-Mesin`, `X-BPT-IP` or `X-BPT-Gerbang` from the client: overwritten or
   emptied by nginx. Test: `uji_gerbang_mesin.sh` spoof check (Task 1.2c).
5. Today's machine path keeps working once layer 0 judges `bpt.mesin.kirim`: a batch with the gate secret and a
   certificate header is stored as before. Tests: `bpt.mesin._check` (Task 1.2a) and e2e checks 8 and 10
   (`MULAI=8 tools/e2e_salinan.sh uji`, Task 1.2a).

---

## File map

| File | Task | Responsibility |
|---|---|---|
| `tools/ca_replikasi.sh` (modify) | 1.1 | sourceable; `buat_ca` takes a pathlen; `siapkan_ca` split out; `[sub_ca_ext]` section in every `openssl.cnf` |
| `tools/ca_perangkat.sh` (create) | 1.1 | `root`, `turunan`, `crl`, `uji`, `sidik` |
| `tools/uji_ca_perangkat.sh` (create) | 1.1 | self-test of the device CA in a scratch folder |
| `bpt/perangkat.py`, `bpt/spbe.py` (create) | 1.2a | whitelisted stubs that answer "Belum tersedia." |
| `bpt/perangkat_gerbang.py` (create) | 1.2a | layer 0 `saring()`, `sidik()`, `_check()`, test helpers |
| `bpt/hooks.py` (modify) | 1.2a | `before_request` entry right after `bpt.replikasi.sumber.saring_gerbang` |
| `bpt/mesin.py` (modify `_check_wsgi`) | 1.2a | certificate header on passing calls; layer-2-only blocks run with layer 0 off |
| `tools/mesin_tiruan.py`, `tools/e2e_salinan.sh` (modify) | 1.2a | `--sertifikat-file` (dev stand-in for nginx) |
| `deploy/nginx/bpt-mesin.conf.in` (create) | 1.2b | the device host block |
| `deploy/nginx/render.py` (modify) | 1.2b | `mesin` subcommand, method/whitelist readers, `periksa` |
| `deploy/nginx/bpt-utama.conf.in` (modify) | 1.2b | 404 for `bpt.spbe.kirim` and `bpt.perangkat.*` |
| `tools/uji_gerbang.sh` (modify) | 1.2b | `--utama` paths and `cmd` queries for the new methods |
| `tools/nginx_lokal.sh` (modify) | 1.2c | `--perangkat <folder>`: device host on 8445; `uji-kosong` for its secret |
| `tools/uji_gerbang_mesin.sh` (create) | 1.2c | nginx checks of the device host (echo upstream) |
| `bpt/__init__.py`, `CLAUDE.md`, `.claude/rules/replikasi.md`, `.claude/rules/tools.md`, `.claude/skills/run-checks/SKILL.md`, `deploy/droplet/README.md` (modify) | each task + 1.2d | docs and version |

---

### Task 1.1: Device CA split

**Files:**
- Modify: `tools/ca_replikasi.sh` (functions `buat_ca` lines 87-128, the dispatcher lines 417-432)
- Create: `tools/ca_perangkat.sh`
- Test: `tools/uji_ca_perangkat.sh`
- Docs: `.claude/rules/tools.md`, `deploy/droplet/README.md`

**Interfaces:**
- Consumes: from `ca_replikasi.sh` (sourced): `ditolak`, `senyap`, `tolak_git`, `buka_folder`, `kunci`, `buat_ca`,
  `siapkan_ca`, `terbitkan_crl`, `buat_leaf`, `sidik`, `cmd_uji`, and the test helpers `ok`, `tidak`, `harus_ada`,
  `harus_tidak_ada`, `harus_masa`, `harus_kunci`, `harus_ditolak`, `mode_file`, variable `GAGAL`, `OPENSSL`.
- Produces:
  - `tools/ca_perangkat.sh root <folder>`, `turunan <folder>`, `crl <folder>`, `uji <folder>`, `sidik <cert>`;
    exit 2 on a refusal with `ditolak: ...`.
  - Files in `<folder>`: `root/…`, `turunan/…`, `perangkat-rantai.crt` (0644), `perangkat-crl.pem` (0644),
    `bpt_ca_perangkat.pem` (0600, format in Decisions).
  - After `uji`: `turunan/klien-uji.{key,crt}` (valid device leaf, 90 days), `turunan/klien-kedaluwarsa.*`,
    `turunan/klien-dicabut.*` (revoked, in `perangkat-crl.pem`), `turunan/liar/klien-liar.*` (another CA).

- [ ] **Step 1: Write the failing test `tools/uji_ca_perangkat.sh`**

`tools/uji_ca_perangkat.sh <new scratch folder>`: sources `tools/ca_replikasi.sh` for its helpers, runs
`ca_perangkat.sh root`, `turunan`, `uji` on `<folder>/ca`, then asserts the following (one `ok`/`GAGAL` line each; last
line `uji_ca_perangkat: lulus`, exit 1 on any failure). `R=<folder>/ca/root`, `T=<folder>/ca/turunan`, `C=<folder>/ca`.

| Check | Command (run from `$C`) | Expected |
|---|---|---|
| root CN, pathlen, life | `openssl x509 -in root/ca.crt -noout -text` | `CN *= *PERTA PAS Perangkat Root CA`, `pathlen: *1`; `harus_masa root/ca.crt 3649 3651` |
| intermediate is a CA with pathlen 0 | `openssl x509 -in turunan/ca.crt -noout -text` | `CA:TRUE, pathlen: *0`, `Certificate Sign, CRL Sign`, `Authority Key Identifier`, issuer CN `PERTA PAS Perangkat Root CA`; `harus_masa turunan/ca.crt 729 731` |
| chain verifies (master plan's test) | `openssl verify -x509_strict -CAfile root/ca.crt -untrusted turunan/ca.crt turunan/klien-uji.crt` | `turunan/klien-uji.crt: OK` |
| leaf life | | `harus_masa turunan/klien-uji.crt 89 91` |
| nginx's view, CRLs on every level | `openssl verify -crl_check_all -CAfile perangkat-rantai.crt -CRLfile perangkat-crl.pem turunan/klien-uji.crt` | `: OK` |
| revoked leaf | same with `turunan/klien-dicabut.crt` | `certificate revoked` |
| expired leaf | same with `turunan/klien-kedaluwarsa.crt` | `certificate has expired` |
| another CA | same with `turunan/liar/klien-liar.crt` | `unable to get local issuer` |
| pathlen 0 is enforced | make `sub.key` + CSR `/CN=sub`, sign it in `turunan/` with `openssl ca -batch -config openssl.cnf -extensions sub_ca_ext -days 30 -notext`, make a leaf under it with `openssl x509 -req -CA sub.crt -CAkey sub.key -extfile` (AKI + SKI + clientAuth), then `openssl verify -CAfile root/ca.crt -untrusted <turunan + sub concatenated file> leaf.crt` | `path length constraint exceeded` |
| rantai | `grep -c 'BEGIN CERTIFICATE' perangkat-rantai.crt` | `2`; first block equals `turunan/ca.crt`, second `root/ca.crt` (`cmp` against a `cat` of the two) |
| crl file | `grep -c 'BEGIN X509 CRL' perangkat-crl.pem` | `2` |
| bundle mode | `harus_kunci bpt_ca_perangkat.pem` | 600 |
| bundle blocks in order | `grep -- '-----BEGIN' bpt_ca_perangkat.pem` | exactly `-----BEGIN PRIVATE KEY-----`, `-----BEGIN CERTIFICATE-----`, `-----BEGIN CERTIFICATE-----` |
| bundle key is the intermediate's | `openssl pkey -in bpt_ca_perangkat.pem -pubout` vs `openssl x509 -in turunan/ca.crt -noout -pubkey` | identical |
| bundle never holds the root key | the root key's public part (`openssl pkey -in root/ca.key -pubout`) | differs from the bundle key's |
| keys and folders | `harus_kunci` on `root/ca.key`, `turunan/ca.key`, `turunan/klien-uji.key`; `mode_file` of `$C` | 600 each; folder 700 |
| crl re-issue | `ca_perangkat.sh crl $C`, then `openssl crl -in turunan/crl.pem -noout -nextupdate` and the root's | both 364-365 days ahead; the revoked leaf still `certificate revoked` |
| sidik | `ca_perangkat.sh sidik turunan/klien-uji.crt` | 64 lowercase hex, equal to `openssl x509 -outform DER` piped to `shasum -a 256` |
| refusals (exit 2) | `harus_ditolak` on: `root $C` again; `turunan $C` again; `turunan` on a new folder with no root; `root <repo>/ca-ditolak` (inside git) and that folder not created; `uji $C` again | each `ok` |

- [ ] **Step 2: Run it and see it fail**

Run (one call): `mktemp -d`, then
`/Users/nexiomacbookpro/Desktop/Projects/pertamina/bpt/tools/uji_ca_perangkat.sh <printed path>`
Expected: FAIL, `ca_perangkat.sh: No such file or directory` (exit non-zero).

- [ ] **Step 3: Make `tools/ca_replikasi.sh` sourceable and give it the sub-CA pieces**

Behaviour of `ca_replikasi.sh` itself must not change (its `periksa` is the regression test).
1. Wrap the dispatcher (`sub=${1:-}` to the final `esac`) in `if [ "${BASH_SOURCE[0]}" = "$0" ]; then ... fi`.
   When sourced, `SELF` names the sourcing script: `ca_perangkat.sh` redefines `pakai` and never calls
   `ca_replikasi.sh`'s `periksa`.
2. Split `buat_ca` into `siapkan_ca <cn> [pathlen]` (writes `openssl.cnf`, `newcerts/`, `index.txt`, `serial`,
   `crlnumber`, `kunci ca.key`) and `buat_ca <cn> [pathlen]` = `siapkan_ca` + the self-signed `req -x509` + `chmod 644
   ca.crt` + `terbitkan_crl`. `[ca_ext]` uses `pathlen:${2:-0}`.
3. Append this section to the `openssl.cnf` heredoc (unused by the replication CA, harmless):

```ini
[sub_ca_ext]
basicConstraints = critical, CA:true, pathlen:0
keyUsage = critical, keyCertSign, cRLSign
subjectKeyIdentifier = hash
authorityKeyIdentifier = keyid
```

Run: `/Users/nexiomacbookpro/Desktop/Projects/pertamina/bpt/tools/ca_replikasi.sh periksa <new mktemp -d path>`
Expected: last line `periksa: lulus`.

- [ ] **Step 4: Implement `tools/ca_perangkat.sh`**

Header comment in the `ca_replikasi.sh` style (usage block that `pakai` prints, why the root is offline, what leaves
the folder). `set -euo pipefail; umask 077; export LC_ALL=C`; `source "$SINI/ca_replikasi.sh"`; then set
`HARI_CA=3650 HARI_TURUNAN=730 HARI_LEAF=90 HARI_CRL=365` (after the source, so they override) and redefine `pakai`.
Subcommands:
- `root <folder>`: `tolak_git`; create the folder 0700 if missing; refuse an existing `root/ca.key`; in `root/`:
  `buat_ca "PERTA PAS Perangkat Root CA" 1`. Prints where the root key is and "Simpan folder ini offline".
- `turunan <folder>`: needs `root/ca.key` (else `ditolak ... jalankan root dulu`), refuses an existing
  `turunan/ca.key`; in `turunan/`: `siapkan_ca "PERTA PAS Perangkat CA 1"`, a CSR from `ca.key` with
  `-subj "/CN=PERTA PAS Perangkat CA 1"`; in `root/`:
  `senyap "$OPENSSL" ca -batch -config openssl.cnf -extensions sub_ca_ext -days "$HARI_TURUNAN" -notext -in ../turunan/ca.csr -out ../turunan/ca.crt`;
  remove the CSR, `chmod 644 turunan/ca.crt`, `terbitkan_crl` in `turunan/`, then `gabung` and `bundel`.
- `crl <folder>`: `terbitkan_crl` in `root/` and in `turunan/`, then `gabung`.
- `uji <folder>`: `cmd_uji "<folder>/turunan"` (it `buka_folder`s it: kedaluwarsa, dicabut, liar), then in
  `turunan/` `buat_leaf klien uji`, then `gabung` (the revocation changed `turunan/crl.pem`).
- `sidik <cert>`: `sidik "$1"`.
- `gabung`: `cat turunan/ca.crt root/ca.crt > perangkat-rantai.crt`, `cat root/crl.pem turunan/crl.pem >
  perangkat-crl.pem`, both `chmod 644`.
- `bundel`: `"$OPENSSL" pkcs8 -topk8 -nocrypt -in turunan/ca.key > bpt_ca_perangkat.pem`, append `turunan/ca.crt` and
  `root/ca.crt`, `chmod 600`. Print the next step: copy it to the server as
  `sites/<site>/private/bpt_ca_perangkat.pem` (0600) and `bench --site <site> set-config bpt_ca_perangkat <path>`.

- [ ] **Step 5: Run the test**

Run: `/Users/nexiomacbookpro/Desktop/Projects/pertamina/bpt/tools/uji_ca_perangkat.sh <new mktemp -d path>`
Expected: every line `ok`, last line `uji_ca_perangkat: lulus`, exit 0.
Run again: `/Users/nexiomacbookpro/Desktop/Projects/pertamina/bpt/tools/ca_replikasi.sh periksa <new mktemp -d path>`
Expected: `periksa: lulus`.

- [ ] **Step 6: Docs**

- `.claude/rules/tools.md`: one bullet for `tools/ca_perangkat.sh root|turunan|crl|uji|sidik` (layout, lifetimes,
  the three files that leave the folder, the bundle format, "the root key never leaves the offline folder") and one for
  `tools/uji_ca_perangkat.sh <new scratch folder>` (ends `uji_ca_perangkat: lulus`). Note under `ca_replikasi.sh` that
  it is now sourced by `ca_perangkat.sh` (keep its function names stable).
- `deploy/droplet/README.md`: new section `## CA perangkat (integrasi lokasi, Fase 1)` after "Gerbang replikasi (P4)":
  the ceremony on the offline laptop (`root`, `turunan`), what goes to the server (`bpt_ca_perangkat.pem` to
  `sites/<site>/private/`, 0600, `set-config bpt_ca_perangkat <path>`; `perangkat-rantai.crt` and `perangkat-crl.pem` to
  `/etc/nginx/bpt/` when the device host is installed), the yearly `crl` renewal (nginx refuses every device
  certificate once `perangkat-crl.pem` passes its nextUpdate), and that the intermediate expires after 730 days
  (renewal not built yet).

- [ ] **Step 7: Commit**

```bash
git add tools/ca_replikasi.sh tools/ca_perangkat.sh tools/uji_ca_perangkat.sh .claude/rules/tools.md deploy/droplet/README.md
git commit -m "feat(ca): device intermediate CA under an offline root"
```

---

### Task 1.2a: Method table, stubs and the app's layer 0

**Files:**
- Create: `bpt/perangkat.py`, `bpt/spbe.py`, `bpt/perangkat_gerbang.py`
- Modify: `bpt/hooks.py:33-44`, `bpt/mesin.py` (`_check_wsgi`, lines ~940-1510), `tools/mesin_tiruan.py`
  (`kirim`, `main`), `tools/e2e_salinan.sh:879,880,1489,1546`
- Docs: `.claude/rules/replikasi.md`

**Interfaces:**
- Consumes: `replikasi.mode()`, `konfig()`, `konfig_uji()`, `tolak_terbatas()`, `reset_tolak()`, `kunci_tolak()`,
  `jalur()`; `sumber.sidik(pem_escaped) -> str`, `sumber.cek_gerbang_boleh(site, conf)`; `blokir.panggilan()`.
- Produces (Phase 2 and 4 rely on these names):
  - `bpt.perangkat_gerbang.METODE: tuple[str, ...]`, `TANPA_SERTIFIKAT: tuple[str, ...]`, `MODE`, `JALUR: dict[str, str]`
  - `bpt.perangkat_gerbang.saring() -> None` (before_request), `sidik() -> str`, `_check() -> str` ("ok")
  - `bpt.perangkat_gerbang._sertifikat_uji() -> str` (URL-escaped PEM of a fresh self-signed EC P-256 certificate,
    for checks) and `_tanpa_saring()` (context manager: layer 0 off inside, for checks of the layers behind it)
  - Stubs, decorators exactly as below (render.py's regex reads them): `bpt.perangkat.aktivasi(kode=None, csr=None,
    versi_agen=None, **kwargs)`, `bpt.perangkat.lapor(antrian=None, tertua=None, versi_agen=None, **kwargs)`,
    `bpt.perangkat.perpanjang(csr=None, **kwargs)`, `bpt.spbe.kirim(versi=None, kejadian=None, **kwargs)`; each
    `frappe.throw(BELUM)` with `BELUM = "Belum tersedia."` (HTTP 417). Phase 2 and 4 replace the bodies and keep the
    decorators.
  - `tools/mesin_tiruan.py --sertifikat-file <pem>`

- [ ] **Step 1: Create the stubs**

`bpt/perangkat.py`:

```python
"""Device activation, heartbeat and certificate renewal for the site PCs (PC Mesin, PC SPBE), integrasi-lokasi plan
Phase 2. Phase 1 ships only the entry points, so the device host's method table (`perangkat_gerbang.METODE`, nginx's
`location =` list, `render.py periksa`) names real functions; each refuses until Phase 2 fills it in. Reached only
through `mesin.<domain>`: layer 0 (`perangkat_gerbang.saring`) refuses every other door."""

import frappe

BELUM = "Belum tersedia."


@frappe.whitelist(allow_guest=True, methods=["POST"])
def aktivasi(kode=None, csr=None, versi_agen=None, **kwargs):
	frappe.throw(BELUM)


@frappe.whitelist(methods=["POST"])
def lapor(antrian=None, tertua=None, versi_agen=None, **kwargs):
	frappe.throw(BELUM)


@frappe.whitelist(methods=["POST"])
def perpanjang(csr=None, **kwargs):
	frappe.throw(BELUM)
```

`bpt/spbe.py`: same docstring shape ("SPBE Gate data from PC SPBE, Phase 4; contract
`docs/superpowers/specs/2026-11-14-kontrak-spbe-v1.md`"), `BELUM`, and
`@frappe.whitelist(methods=["POST"])` `def kirim(versi=None, kejadian=None, **kwargs): frappe.throw(BELUM)`.
Untyped parameters, as `mesin.kirim`: Frappe's type check must never answer first.

- [ ] **Step 2: Write the module skeleton and its failing `_check`**

`bpt/perangkat_gerbang.py`, docstring: why (nginx pins path and query but not the body; Frappe dispatches on `cmd`
and resumes `sid` before the path; `aktivasi` is Guest; the twin of `sumber.saring_gerbang`, `.claude/rules/replikasi.md`).
Tables:

```python
# the device host's methods (integrasi-lokasi plan Task 1.2); nginx's `location =` list must match (render.py periksa)
METODE = (
	"bpt.mesin.kirim",
	"bpt.spbe.kirim",
	"bpt.perangkat.lapor",
	"bpt.perangkat.perpanjang",
	"bpt.perangkat.aktivasi",
)
# a PC that is not activated yet has no certificate: only this one passes without one
TANPA_SERTIFIKAT = ("bpt.perangkat.aktivasi",)
MODE = ("tunggal", "sumber")
JALUR = {f"/api/method/{m}": m for m in METODE}
```

For now `def saring() -> None: return` (a no-op) and `def sidik() -> str: return ""`, plus `_sertifikat_uji()`
(cryptography: `ec.generate_private_key(ec.SECP256R1())`, self-signed, 1 day, `quote(pem, safe="")`) and
`_tanpa_saring()` (`contextlib.contextmanager`: swaps the module attribute `saring` for a no-op and puts it back in
`finally`; Frappe resolves a hook by name on every request, so the swap takes effect for in-process WSGI calls).

`_check()` mirrors `sumber._check_gerbang` (same harness: `cek_gerbang_boleh` site guard and its four refused
fixtures are already tested there, so call it once; tunggal or sumber real mode; `call`/`sebab`/`ditolak` helpers;
a throwaway Desk user `cek-gerbang-mesin-desk@contoh.invalid` with a real `Session`; cleanup of the user, its Contact,
its Sessions and `replikasi.reset_tolak()` in `finally`; `frappe.db.commit()` where that check commits). Inside
`konfig_uji(bpt_mode="sumber", bpt_mesin_gerbang=<48 hex from secrets.token_hex(24)>)`, with
`g = {"X-BPT-Gerbang-Mesin": gerbang, "X-BPT-IP": "203.0.113.7"}`, `gs = {**g, "X-BPT-Sertifikat": sert}`,
`pfx = "/api/method/"`, assert (each refusal: 403 and audit `hasil` exactly `tolak:0m:<alasan>`):

```text
setup     the cached before_request hooks hold "bpt.perangkat_gerbang.saring" right after
          "bpt.replikasi.sumber.saring_gerbang" (message: restart bench start, then clear-cache)
table     every METODE: frappe.get_attr(m) in frappe.whitelisted, allowed_http_methods == ["POST"],
          in frappe.guest_methods exactly when m in TANPA_SERTIFIKAT; the four stubs called directly raise
          frappe.ValidationError "Belum tersedia." (mesin.kirim is not a stub)
controls  /api/method/ping -> 200 "pong"; the Desk sid outside the gate -> get_logged_user = the Desk user
pass      POST aktivasi, headers g, no certificate      -> 417, body has "Belum tersedia."
          POST aktivasi, headers gs                     -> 417, "Belum tersedia."
          POST each of the four others, headers gs      -> 403, "Ditolak. ID" NOT in the body (Frappe's Guest refusal:
                                                           layer 0 let it through), no new tolak:0m line
cert      POST each of the four, headers g (no cert)    -> 0m:sertifikat
          same with X-BPT-Sertifikat "palsu" and ""     -> 0m:sertifikat
cmd       on the aktivasi path (headers g): form cmd=ping, form cmd=login, JSON cmd=ping, multipart name="cmd",
          multipart name*=utf-8''%63md, JSON {"cmd": ""}, query ?cmd=ping, query ?%63md=ping,
          query cmd naming bpt.perangkat.aktivasi itself                       -> 0m:cmd each
          on the spbe.kirim path (headers gs): form cmd=ping                    -> 0m:cmd
sid       aktivasi?sid=<sid>, form sid, cookie sid                              -> 0m:sid
          JSON {"sid": <sid>}                                                    -> 0m:sesi (Frappe resumed it)
          aktivasi?cmd=frappe.auth.get_logged_user&sid=<sid>                     -> 403, Desk email not in body,
                                                                                    reason 0m:cmd or 0m:sid
path      /api/v2/method/bpt.perangkat.aktivasi (headers g)                      -> 0m:jalur
          /api/method/frappe.auth.get_logged_user (headers g)                    -> 0m:jalur
          /api/method/bpt.replikasi.sumber.tarik (header X-BPT-Gerbang-Mesin only) -> 403, reason starts with
                                                                                    "tolak:0:" (the replication layer 0
                                                                                    answers first; gerbang or
                                                                                    gerbang-config by the site's config)
secret    aktivasi without X-BPT-Gerbang-Mesin                                   -> 0m:gerbang
          wrong secret "x" * 48                                                   -> 0m:gerbang
          bpt_mesin_gerbang unset / "x" * 31 / an int                             -> 0m:gerbang-config
outside   no header, Accept JSON: "/?cmd=bpt.perangkat.aktivasi", "/api/v2/method/bpt.perangkat.aktivasi",
          "/api/method/bpt.perangkat.aktivasi/", "/api/method/bpt.mesin.kirim/", "/app?cmd=bpt.mesin.kirim"
                                                                                  -> 0m:gerbang each (Review Focus 1)
mode      bpt_mode "salinan", "sumbr"                                             -> 0m:mode; bpt_mode "tunggal" -> passes
metode    blokir.panggilan raising ValueError (swapped, put back in finally)      -> 0m:metode, never a 500
throttle  5 looped form cmd=ping on aktivasi (reset_tolak once before)           -> exactly 1 new tolak:0m:cmd line
log       bpt.replikasi.log* never holds the secret, a body value, the sid, or the test certificate's base64
_tanpa_saring  inside it, POST aktivasi with form cmd=ping and no header        -> NOT 0m:* (layer 0 off: proves the
                                                                                   helper), afterwards 0m:gerbang again
```

Return `"ok"`. Also wire the hook now (Step 3) so the check runs layer 0 for real.

- [ ] **Step 3: Wire the hook**

`bpt/hooks.py` `before_request`: insert `"bpt.perangkat_gerbang.saring",` right after
`"bpt.replikasi.sumber.saring_gerbang",`, with a comment line above the list in the existing style:
`# perangkat_gerbang.saring: layer 0 of the device host mesin.<domain>: exactly its five paths, the gate secret, no cmd/sid, a certificate except for aktivasi`.

Restart: from the repo run `make dev` in the background (it stops the old `bench start`), wait until
`curl -s http://127.0.0.1:8001/api/method/ping` prints `{"message":"pong"}`, then from the bench dir
`bench --site cloud.localhost clear-cache` and `bench --site bpt.localhost clear-cache`.

- [ ] **Step 4: Run the check and see it fail**

Run (cwd bench): `bench --site cloud.localhost execute bpt.perangkat_gerbang._check`
Expected: AssertionError on the first refusal, e.g. `form cmd=ping on aktivasi: want 403, got 417`.

- [ ] **Step 5: Implement `saring()` and `sidik()`**

`sidik()` returns `sumber.sidik(frappe.get_request_header("X-BPT-Sertifikat"))`. Docstring: trustworthy only on a
request layer 0 judged and passed (the secret proves nginx wrote the header); Phase 2 calls it inside the device
methods only.

`_dinilai(req, kiriman) -> bool` is `sumber._dinilai_gerbang` with `JALUR` and `METODE`. `saring()` keeps
`sumber.saring_gerbang`'s order and session handling exactly, adding the certificate last:

```python
def saring() -> None:
	req = getattr(frappe.local, "request", None)
	if not req:
		return
	kiriman = frappe.get_request_header("X-BPT-Gerbang-Mesin") or ""
	if not _dinilai(req, kiriman):
		return
	from bpt import blokir

	sesi = getattr(frappe.local, "session", None) or frappe._dict()
	user = sesi.get("user") or "Guest"
	info = {"user": user, "path": replikasi.jalur()}
	if replikasi.mode() not in MODE:
		replikasi.tolak_terbatas("0m:mode", **info)
	gerbang = replikasi.konfig("bpt_mesin_gerbang")
	if not isinstance(gerbang, str) or len(gerbang) < 32:
		replikasi.tolak_terbatas("0m:gerbang-config", **info)
	if not hmac.compare_digest(gerbang.encode(), kiriman.encode("utf-8", "replace")):
		replikasi.tolak_terbatas("0m:gerbang", **info)
	info["ip"] = (frappe.get_request_header("X-BPT-IP") or "")[:64]
	nama = JALUR.get(req.path)
	if not nama:
		replikasi.tolak_terbatas("0m:jalur", **info)
	if "cmd" in frappe.form_dict or "cmd" in req.args or "cmd" in req.form:
		replikasi.tolak_terbatas("0m:cmd", **info)
	kue = req.cookies.get("sid") or "Guest"
	if "sid" in req.args or "sid" in req.form or kue != "Guest":
		replikasi.tolak_terbatas("0m:sid", **info)
	if user != "Guest" or (sesi.get("sid") or "Guest") != "Guest":
		replikasi.tolak_terbatas("0m:sesi", **info)
	try:
		kind, dipanggil, _args = blokir.panggilan()
	except Exception:
		kind = dipanggil = None
	if kind != "method" or dipanggil != nama:
		replikasi.tolak_terbatas("0m:metode", **info)
	if nama not in TANPA_SERTIFIKAT and not sidik():
		replikasi.tolak_terbatas("0m:sertifikat", **info)
```

- [ ] **Step 6: Run the check and the replication layer 0's**

Run (cwd bench): `bench --site cloud.localhost execute bpt.perangkat_gerbang._check`
Expected: `ok`.
Run: `bench --site cloud.localhost execute bpt.replikasi.sumber._check_gerbang`
Expected: `ok` (the new hook does not change the replication gate).

- [ ] **Step 7: See `bpt.mesin._check` fail under layer 0**

Run: `bench --site bpt.localhost execute bpt.mesin._check`
Expected: FAIL in part 3, `machine token to kirim: 403 ...` (no certificate header yet).

- [ ] **Step 8: Update `mesin._check_wsgi`**

1. `sert = perangkat_gerbang._sertifikat_uji()` at the top; `call()` gains `sertifikat=sert` (sent as
   `HTTP_X_BPT_SERTIFIKAT`; `None` sends none); both thread bodies (`kirim_paralel`, `kirim_utas`) add
   `"HTTP_X_BPT_SERTIFIKAT": sert` to `environ_overrides`.
2. Run these blocks inside `with perangkat_gerbang._tanpa_saring():`, with a comment "layer 0 answers these first in
   production (perangkat_gerbang._check); here the machine gate behind it is tested alone": the two-mode
   `mesin:gerbang-config` loop; the throttle loop (`mesin:metode`, `mesin:ip-config`); the decoy block
   (`mesin:metode` then `mesin:gerbang` with `ditahan`); `cmd=bpt.mesin.kirim` on `frappe.client.insert` and its
   reverse; the IP list blocks that assert `mesin:gerbang-config` and `mesin:gerbang`; the private-file `cmd=kirim`
   loop. Their assertions stay as they are.
3. Nothing else changes: every other call passes layer 0 with the default secret and certificate, or is refused
   with the same status as before.

Run: `bench --site bpt.localhost execute bpt.mesin._check`
Expected: `ok`.
Run: `bench --site bpt.localhost execute bpt.mesin._check_kirim`
Expected: `ok` (direct calls, unaffected).

- [ ] **Step 9: `tools/mesin_tiruan.py --sertifikat-file` and the e2e calls**

`--sertifikat-file <pem>`: help "PEM certificate sent URL-escaped as X-BPT-Sertifikat, as nginx's mesin block does:
only with --gerbang-file, for a bench reached without nginx". Refuse (exit 2 via `gagal_pakai`) without
`--gerbang-file`, an unreadable file, or one without `-----BEGIN CERTIFICATE-----`. `kirim()` gains
`sertifikat: str | None = None` and adds the header `urllib.parse.quote(pem, safe="")` when set.
`tools/e2e_salinan.sh` lines 879, 880, 1489 and 1546: add `--sertifikat-file "$E/ca.crt"` (both `ca_dev.sh` and
`ca_replikasi.sh` folders hold `ca.crt`; layer 0 needs only a parseable certificate in Phase 1, Phase 2 replaces it
with the PC's own). Update the header comments of checks 8 and 10 to say so.

Run (cwd repo): `python3.14 tools/mesin_tiruan.py --url http://127.0.0.1:8001 --kunci /nonexistent --sertifikat-file /nonexistent`
Expected: exit 2 with a usage message (no traceback).

- [ ] **Step 10: Regression: e2e checks 8 to 10 and the other gates**

Needs the two dev sites and a prepared e2e folder. If none exists: `mktemp -d`, then
`tools/ca_dev.sh <path>/ca`, then `tools/e2e_salinan.sh siapkan <path>/ca` (repo cwd).
Run: `MULAI=8 tools/e2e_salinan.sh uji <folder>`
Expected: checks 8, 9 and 10 pass, exit 0 (check 8 prints `sudah 10` on the resend).
Run (cwd bench), each expected `ok`: `bench --site bpt.localhost execute bpt.replikasi.auth._check`,
`bench --site bpt.localhost execute bpt.blokir._check`, `bench --site bpt.localhost execute bpt.replikasi.log._check`
(the write scanner: a new module must not add an unlisted write; if it names `perangkat_gerbang.py`, add a
`log.TULIS_TERCATAT` entry with count and reason).

- [ ] **Step 11: Docs**

`.claude/rules/replikasi.md`: under Endpoint guard, a paragraph "Device host layer 0 (`bpt/perangkat_gerbang.py`)":
when it judges, the order and the nine `0m:` codes, `MODE`, the certificate rule, `sidik()`, the stubs, the check and
its site guard. Under Machine ingestion: `kirim` now needs layer 0 too (exact path, `bpt_mesin_gerbang`, a certificate
header); `mesin._check` tests the machine gate with layer 0 off (`_tanpa_saring`); `mesin_tiruan.py
--sertifikat-file`. `.claude/rules/tools.md`: `mesin_tiruan.py` flag and the e2e checks 8/10 change.

- [ ] **Step 12: Commit**

```bash
git add bpt/perangkat.py bpt/spbe.py bpt/perangkat_gerbang.py bpt/hooks.py bpt/mesin.py tools/mesin_tiruan.py tools/e2e_salinan.sh .claude/rules/replikasi.md .claude/rules/tools.md
git commit -m "feat(perangkat): layer 0 for the device host and stubs for its methods"
```

---

### Task 1.2b: nginx config source for `mesin.<domain>`

**Files:**
- Create: `deploy/nginx/bpt-mesin.conf.in`
- Modify: `deploy/nginx/render.py`, `deploy/nginx/bpt-utama.conf.in:22-39`, `tools/uji_gerbang.sh:243-252`

**Interfaces:**
- Consumes: `bpt/perangkat_gerbang.py` (`METODE`, `TANPA_SERTIFIKAT`), the decorators of `bpt/mesin.py`,
  `bpt/spbe.py`, `bpt/perangkat.py`, `bpt/mesin.py` `METODE`.
- Produces: `render.py mesin --host H --port P --situs S --hulu URL --dir D` (stdout, exit 2 on refusal);
  `render.py periksa` covers it. Include files in `--dir`: `mesin-server.crt`, `mesin-server.key`,
  `perangkat-rantai.crt`, `perangkat-crl.pem`, `mesin-gerbang.conf`.

- [ ] **Step 1: Write the failing `periksa` assertions**

In `render.py`, add constants and extend `periksa()` (before writing `mesin()`):

```python
PERANGKAT_PY = REPO / "bpt" / "perangkat_gerbang.py"
MESIN_PY = REPO / "bpt" / "mesin.py"
METODE_PERANGKAT_SAH = (
	"bpt.mesin.kirim",
	"bpt.spbe.kirim",
	"bpt.perangkat.lapor",
	"bpt.perangkat.perpanjang",
	"bpt.perangkat.aktivasi",
)
TANPA_SERTIFIKAT_SAH = ("bpt.perangkat.aktivasi",)
```

`periksa` additions (`d = "/etc/nginx/bpt"`, `mz = mesin("mesin.contoh.test", 443, "situs.contoh.test",
"http://127.0.0.1:8090", d)`, `mg = mesin("localhost", 8445, "cloud.localhost", "http://127.0.0.1:8099", d)`):

```text
table     metode_perangkat() == METODE_PERANGKAT_SAH (order-free, no duplicates); tanpa_sertifikat() ==
          TANPA_SERTIFIKAT_SAH; "bpt.mesin.kirim" in mesin.py's METODE
whitelist whitelist_perangkat() == {each: ("POST", m in TANPA_SERTIFIKAT_SAH)}: all POST, allow_guest only aktivasi
common    mz and mg: no $proxy_add_x_forwarded_for, no placeholder left, no http {} wrapper, braces balanced
locations exactly five `location = /api/method/<m>` (one per METODE) plus `location /`; `location /` is ["return 404;"]
each      limit_except POST { + deny all; ; the cmd/sid `if ($args ~* ...)` line followed by `return 404;`;
          proxy_pass http://bpt_mesin_hulu/api/method/<m>$is_args$args; proxy_read_timeout 60s;
          Host and X-Frappe-Site-Name situs.contoh.test; X-BPT-Gerbang-Mesin $bpt_gerbang_mesin;
          X-BPT-Sertifikat $ssl_client_escaped_cert; X-BPT-IP $remote_addr; X-BPT-Gerbang ""; X-Forwarded-For "";
          X-Real-IP ""; X-Forwarded-Host ""; X-Forwarded-Proto ""; Forwarded ""; Cookie ""; Connection "";
          no `proxy_set_header Authorization` (the token passes)
cert      the four: `if ($ssl_client_verify != SUCCESS) {` + `return 403;`; aktivasi: neither line, and both
          `limit_req zone=bpt_mesin_aktivasi burst=5 nodelay;` and `limit_req zone=bpt_mesin burst=40 nodelay;`
server    one server block; listen 443 ssl; ssl_protocols TLSv1.3 only; ssl_session_tickets off; ssl_session_cache off;
          ssl_certificate {d}/mesin-server.crt; ssl_certificate_key {d}/mesin-server.key;
          ssl_client_certificate {d}/perangkat-rantai.crt; ssl_verify_client optional; ssl_verify_depth 2;
          ssl_crl {d}/perangkat-crl.pem; client_max_body_size 1m; limit_req zone=bpt_mesin burst=40 nodelay;
          limit_req_status 429; include {d}/mesin-gerbang.conf; underscores_in_headers off;
          set_real_ip_from 192.0.2.255/32; CSP default-src 'none'; access_log /var/log/nginx/bpt-mesin.access.log bpt_mesin;
          no `ssl_verify_client on`; no server-level allow/deny (sites have changing addresses)
zones     limit_req_zone $binary_remote_addr zone=bpt_mesin:10m rate=10r/s;
          limit_req_zone $binary_remote_addr zone=bpt_mesin_aktivasi:1m rate=6r/m;
secret    X-BPT-Gerbang-Mesin lines are exactly ["proxy_set_header X-BPT-Gerbang-Mesin $bpt_gerbang_mesin;"] * 5;
          no `set $bpt_gerbang_mesin` in the rendered text
log       no "$request " or '"$request"' (no query string in the log)
mg        upstream server 127.0.0.1:8099; listen 8445 ssl
refusals  mesin port 80, port 0, port 70000, host "A.test", situs "a.test; }", hulu with a path: Tolak each
utama     (u and ul) now seven locations: the five before plus `location = /api/method/bpt.spbe.kirim` and
          `location ^~ /api/method/bpt.perangkat.`, both ["return 404;"]; the regex location reads
          `location ~* ^/api/(v[0-9]+/)?method/bpt\.(replikasi\.|mesin\.kirim|spbe\.kirim|perangkat\.)`; the cmd query
          line reads `if ($args ~* "(^|[&;])(c|%63)(m|%6d)(d|%64)=[^&;]*bpt(\.|%2e)(replikasi|mesin|spbe|perangkat)") {`
```

Update the existing `cek(len(lok) == 5, ...)` to 7 and the existing cmd-query string to the new one.

- [ ] **Step 2: Run `periksa` and see it fail**

Run (cwd repo): `python3 deploy/nginx/render.py periksa`
Expected: exit non-zero, `NameError: name 'mesin' is not defined` (or `GAGAL` lines for utama).

- [ ] **Step 3: Write `deploy/nginx/bpt-mesin.conf.in`**

```nginx
# BPT device host mesin.<domain> (integrasi-lokasi plan, Task 1.2), rendered by deploy/nginx/render.py: edit the source,
# not the output. Site PCs (PC Mesin, PC SPBE) post here, outbound only. TLS 1.3. A client certificate from the device
# CA (root + intermediate, CRLs of both) is asked for and verified when presented: `optional`, because a PC that is not
# activated has none and may call aktivasi only. A presented certificate that fails (another CA, expired, revoked) is
# answered 400 by nginx on every path. Exactly the five `bpt.perangkat_gerbang.METODE` endpoints, POST only, each
# proxied to a FIXED upstream path; the four device methods also need a verified certificate. The headers the cloud
# trusts (X-BPT-Gerbang-Mesin, X-BPT-Sertifikat, X-BPT-IP) are always overwritten; Authorization passes (the PC's
# token). nginx cannot see a body: the app's layer 0 (`perangkat_gerbang.saring`) refuses a body `cmd` or `sid`.
limit_req_zone $binary_remote_addr zone=bpt_mesin:10m rate=10r/s;
limit_req_zone $binary_remote_addr zone=bpt_mesin_aktivasi:1m rate=6r/m;
log_format bpt_mesin '$remote_addr [$time_local] "$request_method $uri $server_protocol" $status $body_bytes_sent $request_time $ssl_client_verify';

upstream bpt_mesin_hulu {
    server @HULU@;
}

server {
    listen @PORT@ ssl;
    server_name @HOST@;
    server_tokens off;
    underscores_in_headers off;
    # only this unused documentation address is trusted: $remote_addr (X-BPT-IP) stays the TCP peer
    set_real_ip_from 192.0.2.255/32;

    ssl_certificate @DIR@/mesin-server.crt;
    ssl_certificate_key @DIR@/mesin-server.key;
    ssl_protocols TLSv1.3;
    ssl_session_tickets off;
    ssl_session_cache off;
    ssl_client_certificate @DIR@/perangkat-rantai.crt;
    ssl_verify_client optional;
    ssl_verify_depth 2;
    # both CRLs (root's and the intermediate's): nginx checks every level of the chain
    ssl_crl @DIR@/perangkat-crl.pem;

    access_log /var/log/nginx/bpt-mesin.access.log bpt_mesin;
    client_max_body_size 1m;
    limit_req zone=bpt_mesin burst=40 nodelay;
    limit_req_status 429;
    add_header Content-Security-Policy "default-src 'none'" always;

    # exactly `set $bpt_gerbang_mesin "<48 hex>";`: missing or empty fails `nginx -t` (never passes the client's header)
    include @DIR@/mesin-gerbang.conf;

    location / {
        return 404;
    }

    # the one method without a certificate: a stricter rate (a location's limit_req replaces the server's, so both)
    location = /api/method/@AKTIVASI@ {
        limit_except @HTTP_AKTIVASI@ {
            deny all;
        }
        limit_req zone=bpt_mesin_aktivasi burst=5 nodelay;
        limit_req zone=bpt_mesin burst=40 nodelay;
        if ($args ~* "(^|[&;])((c|%63)(m|%6d)|(s|%73)(i|%69))(d|%64)(=|[&;]|$)") {
            return 404;
        }
@KEPALA_AKTIVASI@
    }
@ULANG@
    location = /api/method/@METODE@ {
        limit_except @HTTP@ {
            deny all;
        }
        if ($args ~* "(^|[&;])((c|%63)(m|%6d)|(s|%73)(i|%69))(d|%64)(=|[&;]|$)") {
            return 404;
        }
        if ($ssl_client_verify != SUCCESS) {
            return 403;
        }
@KEPALA@
    }
@ULANG_SELESAI@
}
```

`@KEPALA@` / `@KEPALA_AKTIVASI@` are filled by render.py from one constant `KEPALA_MESIN` (so the two copies cannot
drift), with `@METODE@` substituted:

```nginx
        proxy_pass @SKEMA@://bpt_mesin_hulu/api/method/@METODE@$is_args$args;
        proxy_http_version 1.1;
        proxy_read_timeout 60s;
        proxy_set_header Host @SITUS@;
        proxy_set_header X-Frappe-Site-Name @SITUS@;
        proxy_set_header Connection "";
        proxy_set_header X-BPT-Gerbang-Mesin $bpt_gerbang_mesin;
        proxy_set_header X-BPT-Sertifikat $ssl_client_escaped_cert;
        proxy_set_header X-BPT-IP $remote_addr;
        proxy_set_header X-BPT-Gerbang "";
        proxy_set_header X-Forwarded-For "";
        proxy_set_header X-Real-IP "";
        proxy_set_header X-Forwarded-Host "";
        proxy_set_header X-Forwarded-Proto "";
        proxy_set_header Forwarded "";
        proxy_set_header Cookie "";
```

- [ ] **Step 4: Implement the readers and `mesin()` in `render.py`**

- `_metode_dari(berkas, awalan, nama="METODE")`: the existing reader with the constant name as a parameter
  (`^{nama} = \((.*?)\)`); existing callers unchanged.
- `metode_perangkat() -> tuple` and `tanpa_sertifikat() -> tuple`: read `PERANGKAT_PY` (awalan `"bpt."`), refuse
  (`Tolak`) unless equal to the pinned tuples, without duplicates, and `TANPA_SERTIFIKAT` a subset of `METODE`.
- `whitelist_perangkat() -> dict`: for each name, file `REPO / "bpt" / *parts[1:-1]` + `.py`, function `parts[-1]`,
  regex `^@frappe\.whitelist\((allow_guest=True, )?methods=\["(GET|POST)"\]\)\ndef {fn}\(`; exactly one match else
  `Tolak`; value `(http, allow_guest: bool)`. Python 3.9-compatible syntax only (the droplet).
- `mesin(host, port, situs, hulu, dir_) -> str`: `metode_perangkat()`, `whitelist_perangkat()`; refuse port outside
  1-65535 and port 80 (443 is allowed: the droplet serves this host on 443 by SNI); fill `@ULANG@` with the four
  methods not in `TANPA_SERTIFIKAT` (order of `METODE`), `@AKTIVASI@`, `@HTTP_AKTIVASI@`, `@KEPALA@`,
  `@KEPALA_AKTIVASI@`, then `_isi` with `HOST`, `PORT`, `SITUS`, `SKEMA`, `HULU`, `DIR` (validated as `replikasi()`
  does). No `--gema` option: locally pass `--hulu http://127.0.0.1:8099` to reuse the replication render's echo.
- CLI: `sub.add_parser("mesin")` with `--host --port --situs --hulu --dir`, all required. Docstring: add the usage
  line and the include files.
- `bpt-utama.conf.in`: add `location = /api/method/bpt.spbe.kirim { return 404; }` and
  `location ^~ /api/method/bpt.perangkat. { return 404; }` after the `bpt.mesin.kirim` one; widen the regex location
  and the `cmd` query line to the forms pinned in Step 1; adjust their comments.
- `tools/uji_gerbang.sh` `--utama`: add `/api/method/bpt.spbe.kirim`, `/api/method/bpt.perangkat.aktivasi`,
  `/api/v2/method/bpt.perangkat.lapor` to the 404 path list and `cmd=bpt.perangkat.aktivasi`, `%63md=bpt.spbe.kirim`
  to the query list.

- [ ] **Step 5: Run `periksa` and the droplet installer's self-test**

Run (cwd repo): `python3 deploy/nginx/render.py periksa`
Expected: every line `ok`, last line `periksa: lulus`.
Run: `python3 deploy/droplet/nginx_bpt.py periksa`
Expected: `periksa: lulus` (the droplet renders replication + utama only; nothing there reads the new files).
Run: `python3 deploy/nginx/render.py mesin --host localhost --port 8445 --situs cloud.localhost --hulu http://127.0.0.1:8099 --dir /etc/nginx/bpt`
Expected: the rendered block on stdout, exit 0.

- [ ] **Step 6: Commit**

```bash
git add deploy/nginx/bpt-mesin.conf.in deploy/nginx/render.py deploy/nginx/bpt-utama.conf.in tools/uji_gerbang.sh
git commit -m "feat(nginx): config source for the device host mesin.<domain>"
```

---

### Task 1.2c: Local harness for the device host

**Files:**
- Modify: `tools/nginx_lokal.sh`
- Create: `tools/uji_gerbang_mesin.sh`
- Docs: `.claude/rules/tools.md`, `.claude/skills/run-checks/SKILL.md`

**Interfaces:**
- Consumes: `render.py mesin` (Task 1.2b), the device CA folder with `uji` fixtures (Task 1.1), a
  `ca_replikasi.sh` folder (server certificate `server-localhost.*`, `ca.crt`).
- Produces (Phase 2 extends it for the real flow):
  - `tools/nginx_lokal.sh naik <ca folder> [--gema] [--izin <cidr>] [--perangkat <device ca folder>]`: with
    `--perangkat`, the device host on `127.0.0.1:${PORT_MESIN:-8445}` (server name `localhost`, the replication
    folder's `server-localhost` certificate as `mesin-server.*`), upstream the bench (`cloud.localhost`) or, with
    `--gema`, the echo. Secret file `<device ca folder>/gerbang_mesin` (48 hex, 0600, generated when missing).
  - `tools/nginx_lokal.sh uji-kosong <ca folder> [--gema] [--perangkat <f>]` also proves an empty
    `mesin-gerbang.conf` fails `nginx -t` (`unknown "bpt_gerbang_mesin" variable`).
  - `tools/uji_gerbang_mesin.sh <base-url> <ca folder> <device ca folder> [--tanpa-batas]`: echo upstream only in
    Phase 1; ends `uji_gerbang_mesin: semua lulus`, exit 1 on any failure, 2 on usage.

- [ ] **Step 1: Write the failing test `tools/uji_gerbang_mesin.sh`**

Same shape as `uji_gerbang.sh` (copy its `minta`/`harap`/`sama` helpers; `--cacert <ca folder>/ca.crt`,
`--resolve localhost:<port>:127.0.0.1` for a base URL on 127.0.0.1; never prints the secret). `M=/api/method/`,
`P=<device ca folder>/turunan`, `SAH=(--cert $P/klien-uji.crt --key $P/klien-uji.key)`, `RAHASIA` from
`<device ca folder>/gerbang_mesin`. Echo fields (render.py's `BLOK_GEMA`, unchanged):
`gerbang|ip|xff|auth|uri|sertifikat 0/1|gerbang_mesin`. Checks in this order (rate checks last: `aktivasi` allows 6
requests a minute, and the functional checks spend at most 4 of them):

```text
connect          POST aktivasi, no cert: curl exit 6/7/28 -> GAGAL "tidak bisa tersambung", stop
aktivasi-lolos   POST ${M}bpt.perangkat.aktivasi, no cert          -> 200; uri = that path; sertifikat 0;
                                                                       gerbang_mesin = RAHASIA; gerbang ""; xff ""
tanpa-sertifikat POST each of bpt.mesin.kirim, bpt.spbe.kirim, bpt.perangkat.lapor, bpt.perangkat.perpanjang,
                 no cert                                           -> 403 each
sertifikat-lolos POST each of the four with SAH and -H 'Authorization: token a:b'
                                                                   -> 200; uri = its path; sertifikat 1;
                                                                       auth "token a:b"; gerbang_mesin = RAHASIA
timpa            POST aktivasi, no cert, -H 'X-BPT-Sertifikat: palsu' -H 'X-BPT-Gerbang-Mesin: palsu'
                 -H 'X-BPT-IP: 1.2.3.4' -H 'X-BPT-Gerbang: palsu' -H 'X-Forwarded-For: 1.2.3.4'
                                                                   -> 200; sertifikat 0; gerbang_mesin = RAHASIA;
                                                                       ip not 1.2.3.4 and not empty; gerbang ""; xff ""
                 same on bpt.spbe.kirim with SAH                   -> sertifikat 1, gerbang_mesin = RAHASIA, ip not 1.2.3.4
ca-liar          --cert $P/liar/klien-liar.crt: POST aktivasi and POST kirim -> 400 each
kedaluwarsa      $P/klien-kedaluwarsa: POST aktivasi                -> 400
dicabut          $P/klien-dicabut: POST kirim                       -> 400
replikasi-ca     the replication folder's klien-onprem cert (another CA): POST kirim -> 400
tls12            --tls-max 1.2 with SAH                              -> curl exit 35
jalur            with SAH, --path-as-is: /api/method/ping, /login, ${M}bpt.mesin.kirimx, ${M}bpt.mesin.kirim/,
                 ${M}bpt.mesin.%6birim%2f..%2fping, /api/v2/method/bpt.mesin.kirim, ${M}bpt.replikasi.sumber.tarik,
                 ${M}bpt.perangkat.aktivasi/../../ping               -> 404 each
encoded          with SAH: POST ${M}bpt.mesin.%6birim                 -> 200 and uri = ${M}bpt.mesin.kirim (nginx
                                                                       matches the decoded path, proxies the fixed one)
kueri            POST kirim?cmd=ping, kirim?versi=1&sid=x, kirim?%63md=x (SAH); POST aktivasi?C%6DD=ping (no cert)
                                                                   -> 404 each
metode           GET and PUT on kirim with SAH                       -> 403 each
badan            2 MB body to kirim with SAH                         -> 413
batas-aktivasi   12 parallel POSTs to aktivasi, no cert              -> at least one 429 (skipped by --tanpa-batas)
batas            60 parallel POSTs to kirim with SAH                  -> at least one 429 (skipped by --tanpa-batas)
```

- [ ] **Step 2: Run it and see it fail**

Make the fixtures (each its own call, repo cwd): `mktemp -d` (path `<S>`);
`tools/ca_replikasi.sh init <S>/rep`; `tools/ca_replikasi.sh klien <S>/rep onprem`;
`tools/ca_perangkat.sh root <S>/per`; `tools/ca_perangkat.sh turunan <S>/per`; `tools/ca_perangkat.sh uji <S>/per`.
Run: `tools/uji_gerbang_mesin.sh https://127.0.0.1:8445 <S>/rep <S>/per`
Expected: `GAGAL  connect: tidak bisa tersambung ...` (nothing listens on 8445), exit 1.

- [ ] **Step 3: Extend `tools/nginx_lokal.sh`**

- New option `--perangkat <folder>` (absolute path resolved like the CA folder); `PORT_MESIN=${PORT_MESIN:-8445}` at
  the top.
- With it: require `<folder>/perangkat-rantai.crt` and `<folder>/perangkat-crl.pem` (else exit 2 "jalankan
  tools/ca_perangkat.sh turunan dulu"); generate `<folder>/gerbang_mesin` (48 hex, 0600) when missing, validate it like
  `gerbang`; copy into `$n`: `perangkat-rantai.crt`, `perangkat-crl.pem`, `server-localhost.crt` as `mesin-server.crt`,
  `server-localhost.key` as `mesin-server.key`; write `mesin-gerbang.conf` with
  `printf 'set $bpt_gerbang_mesin "%s";\n'`; append
  `python3 render.py mesin --host localhost --port 8445 --situs cloud.localhost --hulu <GEMA or HULU> --dir /etc/nginx/bpt`
  to `bpt.conf`; add `-p "127.0.0.1:$PORT_MESIN:8445"` to `docker run`; print the device host line.
- `uji_kosong` takes the file to empty and the variable to expect: `uji_kosong <dir> replikasi-gerbang.conf
  bpt_gerbang`, and with `--perangkat` a second run `uji_kosong <dir> mesin-gerbang.conf bpt_gerbang_mesin`.
- Update the usage comment (lines 5-21).

- [ ] **Step 4: Run the harness**

Docker Desktop must run (`docker info` succeeds; otherwise record "belum dites: Docker mati" and stop here).
Run: `tools/nginx_lokal.sh naik <S>/rep --gema --perangkat <S>/per`
Expected: `Kontainer bpt-nginx-uji berjalan` and a line for `https://localhost:8445`.
Run: `tools/uji_gerbang_mesin.sh https://127.0.0.1:8445 <S>/rep <S>/per`
Expected: every line `ok`, last line `uji_gerbang_mesin: semua lulus`.
Run (regression of the replication gate on the same container): `tools/uji_gerbang.sh https://127.0.0.1:8443 <S>/rep --gema --utama http://127.0.0.1:8444`
Expected: needs the `uji` fixtures of `<S>/rep` (`tools/ca_replikasi.sh uji <S>/rep` first, its own call); last line
`uji_gerbang: semua lulus`.
Run: `tools/nginx_lokal.sh uji-kosong <S>/rep --gema --perangkat <S>/per`
Expected: two `ok     gerbang-kosong` lines (`bpt_gerbang` and `bpt_gerbang_mesin`).
Run: `tools/nginx_lokal.sh turun`
Expected: `Kontainer bpt-nginx-uji dihapus.`

- [ ] **Step 5: Docs**

`.claude/rules/tools.md`: `nginx_lokal.sh` gains `--perangkat` (port 8445, include files, `gerbang_mesin`), `uji-kosong`'s
second proof; a bullet for `uji_gerbang_mesin.sh` (what each check proves, the minute between runs because of the
aktivasi rate, echo only in Phase 1). `.claude/skills/run-checks/SKILL.md`: a row for `deploy/nginx/bpt-mesin.conf.in`,
`bpt/perangkat_gerbang.py` `METODE`, the stubs' decorators and `tools/uji_gerbang_mesin.sh` (render.py periksa, then the
harness commands above); a row for `bpt/perangkat_gerbang.py` (its `_check` on cloud.localhost, `sumber._check_gerbang`,
`mesin._check`); a row for `tools/ca_perangkat.sh` (`uji_ca_perangkat.sh`, `ca_replikasi.sh periksa`).

- [ ] **Step 6: Commit**

```bash
git add tools/nginx_lokal.sh tools/uji_gerbang_mesin.sh .claude/rules/tools.md .claude/skills/run-checks/SKILL.md
git commit -m "test(nginx): local harness for the device host"
```

---

### Task 1.2d: Version, project docs, review

**Files:**
- Modify: `bpt/__init__.py`, `CLAUDE.md`, `deploy/droplet/README.md`, `.claude/rules/replikasi.md` (P4 section)

**Interfaces:**
- Consumes: everything above. Produces: release `v0.0.29` content (the tag is cut later by the `tagging-a-release`
  skill, not here).

- [ ] **Step 1: Bump the version**

`bpt/__init__.py`: `__version__ = "0.0.29"`.
Run (cwd bench): `bench --site bpt.localhost execute bpt.versi._check`
Expected: `ok`.

- [ ] **Step 2: CLAUDE.md**

- App map, `bpt/hooks.py` list: a bullet for `before_request` → `perangkat_gerbang.saring` third, right after
  `replikasi.sumber.saring_gerbang` (layer 0 of `mesin.<domain>`; restart `bench start` after merging).
- App map: `bpt/perangkat_gerbang.py` (one line), `bpt/perangkat.py` and `bpt/spbe.py` (stubs until Phase 2/4).
- Commands: `bench --site cloud.localhost execute bpt.perangkat_gerbang._check  # layer 0 of the device host: ...`
  (one line in the existing style: what it replays, that it commits a throwaway Desk user and a session, the site
  guard of `sumber.cek_gerbang_boleh`).
- Tools paragraph: `ca_perangkat.sh`, `uji_ca_perangkat.sh`, `uji_gerbang_mesin.sh` point to `.claude/rules/tools.md`.

- [ ] **Step 3: Remaining docs**

- `.claude/rules/replikasi.md` P4 "Still open": the machine host block now exists as config source and local
  harness (layer 0 built); what is left is its droplet install, and the CA split is built for devices
  (`ca_perangkat.sh`); CRL automation and the load test stay open.
- `deploy/droplet/README.md`: under the Task 1.1 section, "Host mesin (not installed yet)": `mesin-bpt.smagri.id` DNS
  only, port 443 by SNI, a Let's Encrypt certificate linked as `mesin-server.{crt,key}`, the five include files,
  `bpt_mesin_gerbang` on the cloud equal to `mesin-gerbang.conf`'s value (written from a 0600 file, never on a command
  line), `nginx-bpt.sh` does not render it yet, and the code bundle would also need `bpt/perangkat_gerbang.py`,
  `bpt/mesin.py`, `bpt/spbe.py`, `bpt/perangkat.py` (render.py reads them).

- [ ] **Step 4: Review agents**

Run the `docs-sync` agent with the changed files of this phase (list from `git diff --stat main...HEAD`), fix what it
reports. Run the `leak-hunter` agent on `bpt/perangkat_gerbang.py`, `bpt/perangkat.py`, `bpt/spbe.py`, `bpt/hooks.py`,
`bpt/mesin.py`, `deploy/nginx/bpt-mesin.conf.in`, `deploy/nginx/bpt-utama.conf.in`; every finding gets a fix and a
replay in the owning `_check` or test script, in this task.

- [ ] **Step 5: Final checks (each its own call; record the exact result)**

| Command (cwd) | Expected |
|---|---|
| `tools/uji_ca_perangkat.sh <new mktemp -d>` (repo) | `uji_ca_perangkat: lulus` |
| `tools/ca_replikasi.sh periksa <new mktemp -d>` (repo) | `periksa: lulus` |
| `python3 deploy/nginx/render.py periksa` (repo) | `periksa: lulus` |
| `python3 deploy/droplet/nginx_bpt.py periksa` (repo) | `periksa: lulus` |
| `bench --site cloud.localhost execute bpt.perangkat_gerbang._check` (bench) | `ok` |
| `bench --site cloud.localhost execute bpt.replikasi.sumber._check_gerbang` (bench) | `ok` |
| `bench --site bpt.localhost execute bpt.mesin._check` (bench) | `ok` |
| `bench --site bpt.localhost execute bpt.replikasi.auth._check` (bench) | `ok` |
| `bench --site bpt.localhost execute bpt.blokir._check` (bench) | `ok` |
| `bench --site bpt.localhost execute bpt.replikasi.log._check` (bench) | `ok` |
| harness of Task 1.2c Step 4 (Docker) | `uji_gerbang_mesin: semua lulus`, `uji_gerbang: semua lulus` |
| `MULAI=8 tools/e2e_salinan.sh uji <folder>` (repo) | exit 0 |

- [ ] **Step 6: Commit**

```bash
git add bpt/__init__.py CLAUDE.md deploy/droplet/README.md .claude/rules/replikasi.md
git commit -m "chore: v0.0.29, docs for the device CA and the device host"
```

Before pushing (not part of this plan): `git log --format=%B main..HEAD | grep -i co-authored` must print nothing.
