# Claude Code in this repo

Everything in `.claude/` is shared through git, so every teammate's Claude Code sessions follow the same rules, run
the same checks and know the same traps. Personal settings stay out of git.

## What's here

| Path | What | Loaded |
|---|---|---|
| `../CLAUDE.md` | The brief: what BPT is, where things are, the hard rules, commands, the app map | Every session |
| `rules/*.md` | Each area's detail | When Claude reads or edits a file the rule's `paths:` covers |
| `skills/<name>/SKILL.md` | Workflows you run as `/<name>`; Claude also uses them when a task fits | When used |
| `agents/<name>.md` | Reviewers that work in their own context | When asked, or when Claude delegates |
| `settings.json` | Shared permissions and hooks | Every session |
| `hooks/` | The scripts those hooks run | On every Edit/Write |
| `../docs/deploy-prep.md` | What a server needs: pinned versions, MariaDB, Pango, site order, production, secrets | Before deploying |
| `../deploy/ansible/README.md` | The bptauto cloud server playbook (roles `dasar`, `app`), restic backups, restore, the local Multipass test | Before building or updating that server |
| `../deploy/vpn/README.md` | The Headscale VPN server playbook (roles `dasar` without Docker, `headscale`) for developers' remote access to site PCs (technicians: SSH only), and its Multipass tests | Before building or updating that server |
| `../deploy/droplet/README.md` | The image (`deploy/Containerfile`, `.github/workflows/image.yml`) and the demo stack on demo-bpt.smagri.id | Before tagging a release or touching the droplet |

### Rules

| File | Area |
|---|---|
| `blokir.md` | What is unreachable and how: desktop icons, sidebars, `blokir.py`'s three layers, the allow-lists, "no error dialog" |
| `cetak.md` | Every PDF through WeasyPrint; the Surat Jalan |
| `peran.md` | Tenant scope (User Permissions) and every hardening from the leak hunts |
| `brand.md` | The PERTA PAS whitelabel: settings, translations, icons, logos, theme |
| `asisten.md` | Asisten PERTA PAS: tools, the four read-only locks, reports, the screens it opens, camera |
| `panduan.md` | Panduan, the tutorial on the real screens: missions, loading rules, practice never writes |
| `twin.md` | BPT Live: the generated twin, the map, the Desk layout, caching, layout rules |
| `tools.md` | What each script in `tools/` checks and needs, including first-time server setup (`pasang_server.sh`) and the two-site replication test (`e2e_salinan.sh`; test sites: `/setup-bench` section 6) |
| `frappe-json.md` | Editing DocType, page, report, workspace, sidebar, icon and number card JSON by hand |
| `code-style.md` | How the code is written |
| `replikasi.md` | Hybrid cloud/on-prem: `bpt_mode`, the `REPLIKA` allowlist, `simpan`, the change log, its write scanner and sequencer, the `tarik` endpoint and its guard layers, the copy's read-only fence (`kunci`) |
| `bengkel.md` | Lokasi page (route `bengkel`): our team registers a BPT or an SPBE, its owner and PCs, package and deactivation from the Desk page `bengkel` (cloud only) |

### Skills

| Command | Use it when |
|---|---|
| `/run-checks [changed \| all \| <area>]` | Before calling a change done: runs the self-checks and tests that cover it |
| `/port-twin` | Changing the 3D twin (the only way that lasts) |
| `/blokir-access` | A screen, report or method must become reachable or blocked for a role |
| `/setup-bench` | A machine with no bench yet (runs only when you type it) |
| `/ansible-bptauto [uji \| <inventory name>]` | Building or updating a bptauto cloud server with the Ansible playbook, or running its local Multipass test (runs only when you type it) |
| `/vpn-headscale [uji \| jalankan \| perangkat]` | The Headscale VPN server (`deploy/vpn`): what is on it and why, its local test, the real run, joining or removing a device (runs only when you type it) |
| `/bersihkan-spbe <code>` | After an SPBE's trial: empties its gate test data on the cloud and its PC SPBE together, keeping its setup, accounts, masters, RFID tags and driver faces (deletes data; runs only when you type it) |
| `/reseed-layout [days]` | After a release changed a BPT's station layout: moves the sample data onto it, keeping accounts, Alokasi and SPK (deletes data; runs only when you type it) |

### Agents

| Agent | Use it when |
|---|---|
| `docs-sync` | After a change: which docs are now wrong or missing. Read-only. |
| `leak-hunter` | After touching permissions, APIs, Asisten, reports or prints: can any role see another BPT's data? Read-only, runs on Opus. |

### Settings and hooks

- `permissions.allow`: the self-checks, the build and the bundle tests run without asking (once you accept the
  folder trust dialog). The checks that commit are kept OUT of the allow-list on purpose, so they prompt:
  `bpt.replikasi.auth._check` and `bpt.replikasi.sumber._check` drive real HTTP with a throwaway user, and
  `bpt.replikasi.log._check` (part 2) commits test log rows; all clean up in `finally`.
- `permissions.deny`: `bench new-site` and `drop-site` (they ask for the MariaDB root password, so you run them),
  the sawit sites, turning on `developer_mode`, and setting the Anthropic key. Deny rules match command text only:
  a guard rail, not a security boundary.
- `hooks/guard_generated.py` refuses Edit/Write on `twin.js`, `twin14.js`, `twin_cym.js` and `twin_ujb.js`, which are generated. Hooks run
  commands on your machine, so review changes to `settings.json` and `hooks/` in pull requests.

## First time on your machine

1. The docs' paths are the original dev Mac's. Tell Claude where yours are in `.claude/settings.local.json` (git
   ignores it):

   ```json
   {
     "env": {
       "BPT_BENCH": "/Users/you/bpt-bench",
       "BPT_MOTIONCLONE": "/Users/you/MotionClone"
     },
     "permissions": {
       "additionalDirectories": ["/Users/you/bpt-bench"]
     }
   }
   ```

   `BPT_MOTIONCLONE` is the folder with the standalone twin (`bpt-live/index.html`), which is not in this repo:
   without it nobody can change `twin.js`. `additionalDirectories` lets Claude read the bench's logs and config.
2. No bench yet: type `/setup-bench`.
3. Personal notes for Claude: `CLAUDE.local.md` at the repo root (git ignores it).

Known gaps on a machine other than the original (2026-10-22):

- `tools/*.mjs` look for `~/Desktop/bpt-bench` (symlink it; only some read `BPT_BENCH`) and need `npx playwright-core install chromium` once (env `BPT_CHROME` overrides).
- `tools/port_twin*.py` write to `~/Desktop/bpt/…`; `/port-twin` runs them under a throwaway HOME that points here.
- macOS's own `python3` is 3.9; the app needs 3.14 (`python3.14 -m bpt.rbs`).
- AutoERP `main` now carries the Palm Mill module (merged 2026-09-12). A bench that must stay sawit-free uses
  upstream ERPNext pinned to AutoERP's base, `83f5c03` (`/setup-bench`).

## Keeping it right

- A rule is the one place its area is described: change it in the same commit as the code, and run `docs-sync`
  before you finish.
- Keep CLAUDE.md at about 200 lines plus its temporary Status block. A new area gets `rules/<area>.md` with
  `paths:` and one line in CLAUDE.md's App map.
- Write decisions down with who and when: "(Jesse 2026-10-20)".
- A workflow you keep repeating becomes `skills/<name>/SKILL.md`, whose `description` says when to use it. A new
  reviewer becomes `agents/<name>.md` with a short `tools:` list.
- Commit `CLAUDE.md` and `.claude/`, except `settings.local.json`. Auto memory and `CLAUDE.local.md` stay on your
  machine.
