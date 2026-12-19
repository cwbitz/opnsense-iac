# Security and secrets

## Access model

| Identity | Purpose | Authentication | Notes |
| --- | --- | --- | --- |
| `operator` (`users.admin.name`) | GUI operator + SSH | GUI password + SSH key | `page-all` via `users.admin.webgui.privileges` (mirrored on the `admins` group); no API key |
| `iac` | Automation/API/SSH | API key + secret; SSH key | `page-all` user privilege; GUI password scrambled; `sudo` NOPASSWD |
| `root` | Break-glass/console | Console password | No GUI privilege, no API key, SSH `no` |
| Console | Recovery | Physical/serial | Never dependent on the API path |

The `users` mapping in `inventory/host_vars/<host>/main.yml` is the single
identity contract: `root`, `admin` and `iac`, each with `webgui`, `api` and
`ssh` sections. Passwords are not part of the mapping; the role consumes
`vault_root_pam_password`, `vault_admin_pam_password`, `vault_iac_pam_password`
and `vault_admin_gui_password` at the use site. `iac` is the automation
identity (`NOPASSWD` sudo); `admin` keeps a passworded sudo; root is the
break-glass console identity.

The API is the normal path. SSH is key-only for automation: `system.ssh.passwordauth`
is false once the keys are proven and `system.ssh.kbdinteractive`
is false as well (the OpenSSH `ChallengeResponseAuthentication`/keyboard-interactive
path must not bypass key-only access). `system.ssh.permitrootlogin` is `false`
by default; a host that needs the root key may set `prohibit-password`, which
still forbids password authentication. The `system` role always refuses to
disable password SSH when no user has an authorized key; this is a fixed safety
baseline, not an operator knob. Root is removed from the
`admins` group, so its `page-all` privilege and GUI access are gone; only the
explicit user privileges (`users.admin.webgui.privileges`, mirrored on the
`admins` group; `iac` is `page-all`) are written to `config.xml`. Its console
password remains the break-glass credential.

OPNsense's local user database is integrated authentication: the GUI password
is stored in `config.xml`, while `/etc/master.passwd` carries a locked
placeholder (`*`). `sshd` uses PAM/`pam_unix`, so a GUI password change does
**not** enable SSH password login and an OS password is not available for
`sudo`. The `os` role therefore grants `sudo` with `NOPASSWD` to the automation
and operator accounts through `/usr/local/etc/sudoers.d/90-opnsense-iac`;
a GUI user update must not be assumed to refresh a PAM password. Use the
per-user authorized key for SSH.

The `os` role also owns the OS-level knobs the API cannot reach:
`system.pkg.ip_version` writes `IP_VERSION` in `/usr/local/etc/pkg.conf`, and
`system.firmware.auto_update` runs `opnsense-update -bkp` when the pinned
release line has a pending base/kernel/package update. A reboot is only issued
when `system.firmware.reboot` is explicitly enabled; otherwise the update is
installed and the pending reboot is left to the operator. The `system` role
manages `system.prefer_ipv4`, writing the raw `<system><prefer_ipv4>` field in
`config.xml` and reloading the system resolver so router-originated `fetch`
calls prefer IPv4 when the IPv6 path stalls.

Creating the `iac` API key is a one-time GUI action; the key and secret are
stored in the host vault and never in `host_vars`, task names or logs.

The `system` role applies the timezone, NTP servers, resolver order, SSH port,
root-login policy, password-authentication settings and keyboard-interactive
setting over SSH by editing `config.xml` and the managed
`/usr/local/etc/ssh/sshd_config.d/10-opnsense-iac.conf` drop-in; the API has
no endpoint for these. The role applies the GUI language, the top-level `theme` value and idle
session timeout (`system.webgui.session_timeout`, 15 minutes by default instead
of OPNsense's 240-minute default) the same way. Session timeout is enforced by
the GUI/PHP request code, and a timeout change regenerates the WebGui PHP
template without restarting the management service. The live GUI remains
HTTPS-only on the `lan` management interface with the HTTP-to-HTTPS redirect
enabled; those transport settings are left to the console/GUI because
restarting the web GUI can sever the active management path. HSTS is not
enabled automatically because the operator-owned certificate may be
self-signed and HSTS can lock a browser out until the certificate/name is
corrected.

## Vault

| Key | Used for |
| --- | --- |
| `vault_api_key` / `vault_api_secret` | `oxlorg.opnsense` connection |
| `vault_pppoe_username` / `vault_pppoe_password` | PPPoE WAN |
| `vault_root_password` | console/break-glass |
| `vault_root_pam_password` | root OS/PAM password (console, su) |
| `vault_admin_gui_password` | operator OPNsense GUI password |
| `vault_admin_pam_password` | operator OS/PAM password (su/sudo) |
| `vault_iac_pam_password` | automation OS/PAM password |
| `vault_suricata_snort_vrt_oinkcode` | Suricata Snort VRT ruleset |
| `vault_suricata_etpro_oinkcode` | Suricata commercial ET Pro ruleset (`etpro.oinkcode`) |
| `vault_suricata_etpro_telemetry_token` | ET Pro Telemetry Edition token (`et_telemetry.token`) |
| `vault_ntopng_admin_password` | ntopng admin login |
| `vault_ntfy_admin_password` | ntfy alert delivery (ntopng and Monit) |
| `vault_acme_dns_api_key` | ACME DNS-01 provider token/key |
| `vault_acme_dns_api_secret` | ACME DNS-01 paired secret for providers that need one |
| `vault_acme_dns_api_email` | optional ACME DNS provider account email |
| `vault_acme_dns_api_account_id` | optional ACME DNS provider account/zone id |

Rules:

- every secret is `vault_`-prefixed and lives only in
  `inventory/host_vars/<host>/vault.yml` (encrypted);
- `host_vars/<host>/main.yml` never references `vault_*`; a secret is consumed
  at its use site;
- the vault password lives outside the repository
  (`~/.config/projects/opnsense-iac/ansible_vault_password` by default);
- `make edit` / `make view` drive `ansible-vault`; the password file is
  created once by `make vault-init` and must be backed up;
- generated values are printed once, never rotated implicitly.

`scripts/check_host_keys.py` rejects a `vault_` reference or a plaintext
secret key in a real host_vars file. `scripts/check_repo_privacy.py` rejects
real RFC1918/public addresses and the operator-specific domain in committed
files. Committed examples use TEST-NET/benchmark addresses, `example.com` and
locally administered MACs.

## Firewall input posture

- The WAN input set is exactly the OpenWrt set: ICMP echo, ICMPv6 control,
  MLD, DHCPv6 client and DHCP client. No WAN management, DNS, SSH or GUI.
- Management (SSH, HTTP/HTTPS, node-exporter) is allowed from `lan` only.
- Every VLAN gets DHCP/DNS/ICMP input; the explicit service exceptions are
  listed in [firewall.md](firewall.md).
- Inter-VLAN traffic is default-deny; the allows are the declared service
  matrix. IoT and kid additionally have explicit logged blocks; the guest
  explicit block rejects (`block return`) so attempts fail immediately instead
  of timing out.
- The guest portal is pre-auth only on 8000/8001 and DNS/DHCP; the WAN is
  never a portal interface.

## Configuration backup and recovery

`make backup` downloads the encrypted configuration XML to `backups/` (mode
0600, gitignored). Before a staged change:

1. run `make backup`;
2. export the switch port map and confirm console/serial access;
3. keep the OpenWrt router intact as the fallback.

Restore is a console operation (`System → Configuration → Backups`); it is
never automated because it can replace the management path. See
[RUNBOOK.md](RUNBOOK.md).

## API and certificate hygiene

- `opnsense_api_ssl_verify: true` in production. If the firewall uses an
  internal CA, set `opnsense_api_ssl_ca_file`; do not disable verification
  globally.
- API keys are least-privilege in principle; this project grants `page-all` to
  the `iac` group because it manages every slice. Rotate the pair if it is
  ever exposed; update the vault and re-run the preflight.
- The GUI certificate is operator-owned. The captive portal uses the
  `os-acme-client` certificate selected by `captiveportal.zones.zone[].certificate` when
  `acme.settings.enabled` is true; ACME DNS API credentials stay in the encrypted vault
  and private keys stay on the firewall, never in this repository.
- `no_log: true` is set on every task that handles a secret. The collection
  also treats `api_secret` as `no_log`.

## Logging and retention

Firewall, Dnsmasq, Unbound and Suricata logs go to the central receiver over
UDP. Query logging is off unless `unbound.advanced.logqueries` is enabled. The
`syslog.general.maxpreserve` knob sets OPNsense's local syslog preservation;
cap retention on the receiver separately and in Suricata
(`suricata.general.AlertSaveLogs`). Suricata payload capture is off by default
(`suricata.general.LogPayload: false`); enable it only for a bounded debugging
window.
NetFlow/Insight retention is bounded by the collector, not the router.
