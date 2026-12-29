# VPN server (Headscale)

Remote access for our team to the site PCs (PC SPBE, PC BPT) and, through a site's PC, to its gate tablet.
Decided by Abel on 2026-12-15 and 2026-12-16 (`docs/questions.md` C6). The server runs Headscale, the open source
(BSD-3) Tailscale control server, on our own droplet. Devices run the official Tailscale client pointed at it. No
Tailscale or ZeroTier account is used: their free tiers are for non-commercial use only.

This folder is a copy of the `server-ansible` standard template (`~/Desktop/skills/server-ansible`). The server
uses role `dasar` with the template's Docker tasks left out, plus its own role `headscale`. Role `web` is left out:
Headscale serves its own HTTPS on a name that is DNS only at Cloudflare, because Cloudflare's proxy cannot carry
Tailscale's protocol or STUN. Role `cadangan` is left out too (Abel 2026-12-16: no backups yet). If the server is
lost, every device has to be registered again. Add backups before many sites are on it.

| What | Where |
| --- | --- |
| Name | `vpn.<domain>`, an A record, DNS only (grey cloud) |
| Ports | 22 (SSH, key only), 80 (Let's Encrypt HTTP-01), 443 (Headscale), 3478/udp (STUN of our own DERP relay) |
| Data | `/var/lib/headscale` (SQLite database, Noise and DERP keys, certificate cache) |
| Config | `/etc/headscale/config.yaml`, `/etc/headscale/policy.hujson`, both written by Ansible |

## Access policy

Everything is denied unless the policy allows it. A developer (Headscale user in `headscale_developer`) reaches every
device. A technician (Headscale user in `headscale_teknisi`) opens SSH (tcp 22) on the site PCs and nothing else on
the VPN; through that SSH they can still reach the site's own LAN, as anyone logged in to the PC can. A site PC (user `pc`) reaches no other device: not another PC, and not a developer. A PC's own traffic to
the cloud does not go through the VPN. The Gate CCTV relay (user `relay`, a cloud server) reaches every site PC on
tcp 8554 only (the PC's RTSP video port); the PCs cannot reach it, and it cannot reach a developer. The relay can
still ICMP-ping a PC, because Tailscale answers an echo from any peer that has an accept rule to that device; no
service payload passes, and the test proves port 22 stays closed. Because the rule is tcp only, MediaMTX on the relay
must pull the RTSP streams over TCP (`rtspTransport: tcp`). The rule matches untagged devices owned by user `pc`; if
the PCs are ever moved to tags, the rule must change (the test catches it).

Tablets stay off the VPN. A developer reaches a tablet through its site's mini PC, for example with an SSH tunnel to
the tablet's LAN address for RustDesk's direct IP port. This keeps the number of VPN devices near the number of
sites, and keeps tablets unreachable from outside their site.

## Test locally first (Multipass)

The tests need `multipass` and `jq` on the laptop.

```bash
cd deploy/vpn
ansible-galaxy collection install -r requirements.yml
uji/vm.sh naik
U=~/.cache/ansible-uji-vpn
ansible-playbook -i $U/hosts.yml -e @$U/rahasia.yml -e ansible_user=ubuntu site.yml
ansible-playbook -i $U/hosts.yml -e @$U/rahasia.yml -e ansible_become_password=$(cat $U/sandi-deploy) site.yml  # changed=0
uji/periksa-dasar.sh $(uji/vm.sh ip) $U/kunci $U/sandi-deploy    # once per VM: it trips fail2ban on a second run
uji/klien.sh naik     # four client VMs join (developer, PC, relay, technician); checks the policy and that only our own relay is used
uji/klien.sh turun
uji/vm.sh turun
```

Launch client VMs one at a time, as `klien.sh` does: launched in parallel, two got the same address (2026-12-24);
`multipass list` shows it.

## The real server

The real inventory is `inventories/bptauto-vpn/`. It is gitignored because it holds the address and the domain.
The steps follow the template's runbook:

1. Abel fills in `dasar_sandi_hash` in `inventories/bptauto-vpn/group_vars/all/rahasia.vault.yml`. The value comes
   from `openssl passwd -6`; on macOS use `/opt/homebrew/opt/openssl@3/bin/openssl`. Then Abel runs
   `./isi-vault.sh inventories/bptauto-vpn "[BPT Auto VPN]"` in his own terminal.
2. First run as root:
   `ansible-playbook -i inventories/bptauto-vpn site.yml -e ansible_user=root --ask-vault-pass`.
   `--check` cannot preview this first run. On a blank server nothing is installed yet, so check mode stops at the
   first task that needs a package or an account that does not exist yet. The fresh-VM run above is the preview:
   the first real run makes the same changes.
3. Later runs use `-K --ask-vault-pass` and need no `ansible_user` override.

After the first run, root can no longer log in. Change the `bptautovpn` SSH shortcut on the laptop to
`User abel`.

## Devices

A site PC joins with a single-use pre-auth key that expires after a short time. A key is never reusable, and a
device is never registered without one. On the server:

```bash
sudo headscale users list                                         # the id of user pc
sudo headscale preauthkeys create --user <id> --expiration 30m
```

On the PC (Ubuntu), Tailscale's own install script, then:

```bash
sudo tailscale up --login-server https://vpn.<domain> --authkey <key> --hostname <site code> --accept-dns=false
```

`--accept-dns=false` keeps the PC's own DNS. This matters for spbe-gate, which resolves its LAN itself. Node keys
never expire (`node.expiry: 0`): nobody is on site to log a PC in again. To remove a lost or retired PC:
`sudo headscale nodes list`, then `sudo headscale nodes delete -i <id>`.

The Gate CCTV relay (a cloud server) joins the same way, once, as user `relay`:

```bash
sudo headscale users list                                         # the id of user relay
sudo headscale preauthkeys create --user <id> --expiration 1h     # single-use, never committed; 1h: it goes into the cloud's vault first
```

On the relay server:

```bash
sudo tailscale up --login-server https://vpn.<domain> --authkey <key> --hostname <host>-relay --accept-dns=false
```

It needs no re-authentication later, since node keys never expire (`node.expiry: 0`). The cloud's Ansible role `live`
(`deploy/ansible/roles/live`; `deploy/ansible/README.md`, CCTV relay) runs this `tailscale up` with the key from its
vault variable `vault_live_tailscale_authkey`, only while the node is not joined (NeedsLogin).

A technician's laptop joins the same way: add the name to `headscale_teknisi`, run the playbook, make a key for that
user. SSH also needs the person's public key in the PC's `~/.ssh/authorized_keys`.

A developer laptop joins the same way, with a key made for that developer's own user. Add a new developer to
`headscale_developer` and run the playbook. When a developer leaves, delete that developer's nodes and remove the
name from `headscale_developer` (a technician: from `headscale_teknisi`, and their key from each PC's
`authorized_keys`).
