# Security and secrets

## Access model

| Identity | Purpose | Authentication | Notes |
| --- | --- | --- | --- |
| `operator` (`users.admin.username`) | GUI operator + SSH | GUI password + SSH key | `page-all` via `users.admin.webgui.privileges` (mirrored on the `admins` group); no API key |
| `iac` | Automation/API/SSH | API key + secret; SSH key | `page-all` user privilege; GUI password scrambled; `sudo` NOPASSWD |
| `root` | Break-glass/console | OS/PAM console password (`vault_user_root_pam_password`) | No GUI privilege, no API key, SSH `no` |
| Console | Recovery | Physical/serial | Never dependent on the API path |

The `users` mapping in `inventory/host_vars/<host>/main.yml` is the single
identity contract: `root`, `admin` and `iac`, each with `webgui`, `api` and
`ssh` sections. Passwords are not part of the mapping; the role consumes
`vault_user_root_pam_password`, `vault_user_admin_pam_password`, `vault_user_iac_pam_password`
and `vault_user_admin_gui_password` at the use site. `iac` is the automation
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
`sudo`. The `os` role therefore grants `NOPASSWD` sudo to `iac` and passworded
sudo to the operator account through `/usr/local/etc/sudoers.d/90-opnsense-iac`;
a GUI user update must not be assumed to refresh a PAM password. Use the
per-user authorized key for SSH.

The `os` role also owns the OS-level knobs the API cannot reach:
`system.pkg.ip_version` writes `IP_VERSION` in `/usr/local/etc/pkg.conf`, and
`system.firmware.auto_update` checks pending package updates with
`pkg upgrade -Un` and pending base/kernel updates with `opnsense-update -c`,
then runs `opnsense-update -bkp` when the pinned release line has an update.
A reboot is only issued
when `system.firmware.reboot` is explicitly enabled; otherwise the update is
installed and the pending reboot is left to the operator. The `system` role
manages `system.prefer_ipv4`, writing the raw `<system><prefer_ipv4>` field in
`config.xml` and reloading the system resolver so router-originated `fetch`
calls prefer IPv4 when the IPv6 path stalls.

### Root SSH bootstrap and the GUI method

For a fresh install, setting the root password to `vault_user_root_pam_password`
and using the GUI is the most convenient bootstrap: in
`System → Settings → Administration` enable **Secure Shell Server**,
**Permit root user login** and **Permit password login**, then save. No
console shell command is needed. The GUI's **Web GUI Protocol** should stay
HTTPS and **Disable web GUI redirect rule** unchecked; the transport play
enforces those values later anyway.

From the console shell (`8) Shell`) the equivalent commands are:

```sh
/usr/local/bin/php -r 'require_once("/usr/local/opnsense/mvc/script/load_phalcon.php"); $config = OPNsense\Core\Config::getInstance(); $config->lock(); $root = $config->object(); if (!isset($root->system->ssh)) { $root->system->addChild("ssh"); } $root->system->ssh->enabled = "enabled"; $root->system->ssh->permitrootlogin = "1"; $root->system->ssh->passwordauth = "1"; $config->save(); $config->unlock();'
/usr/local/sbin/configctl service restart openssh
```

Then run `make deploy HOST=<host>`. When the vault has no API pair, deploy
connects as `root` with `vault_user_root_pam_password`, creates or updates the
`iac` user and its `page-all` privilege, writes
`users.iac.ssh.public_key`, syncs the OS account, installs the initial
NOPASSWD sudoers drop-in, creates the API key/secret and persists them in the
encrypted host vault. The normal deploy transport then disables root login
and password SSH again and keeps `iac` key-only. Without setting a root
password (or otherwise creating `iac` manually from the console) there is no
initial privileged credential with which the project could create `iac`
remotely.

Creating the `iac` API key is part of the initial deploy bootstrap; the key
and secret are stored in the host vault and never in `host_vars`, task names
or logs. `make rotate [SECRET...] HOST=<host>` rotates the policy-declared
`api-handler` API pair through `iac` SSH without a host rebuild (other keys are
`rotate: never` and refused).
The operator `admin` account is managed by the `system` role from
`users.admin.*` after API access exists.

The `system` role applies the timezone, NTP servers, resolver order, SSH port,
SSH server enablement, root-login policy, password-authentication settings and
keyboard-interactive setting over SSH by editing `config.xml` and the managed
`/usr/local/etc/ssh/sshd_config.d/10-opnsense-iac.conf` drop-in; the API has
no endpoint for these. The `os` role applies the OS/PAM passwords from
`vault_user_root_pam_password`/`vault_user_admin_pam_password`/`vault_user_iac_pam_password`;
root's OS/PAM password is the console and `su` break-glass credential, while
its OPNsense GUI local-auth password is not managed because root has no GUI
privilege, API key or SSH access. The `system` role applies the GUI language,
the `system.theme` value and idle session timeout
(`system.webgui.session_timeout`, 15 minutes by default instead of OPNsense's
240-minute default) over SSH. Session timeout is enforced by the GUI/PHP
request code, and a timeout change regenerates the WebGui PHP template without
restarting the management service. The Web GUI transport is declared by
`system.webgui.protocol` (`https` by default) and
`system.webgui.disablehttpredirect` (`false` by default, so HTTP redirects to
HTTPS); the transport play applies them before the API preflight and restarts
the web GUI when they change. HSTS is not enabled automatically because the
operator-owned certificate may be self-signed and HSTS can lock a browser out
until the certificate/name is correct.

A fresh installer may leave HTTPS disabled, interfaces unassigned, IPv6
disabled on `lan` or IPv6 tracking off, and the root password unset. The
project converges those installation choices after the root SSH bootstrap: the
initial deploy bootstrap creates the `iac` user/API pair, the transport play
enables SSH and HTTPS, the `os` role sets the root OS/PAM password, and the
`network` role writes the logical interface assignments/descriptions/static
IPv4 and `ipaddrv6=idassoc6`, `track6-interface=wan` and each declared
`track6-prefix-id` into `config.xml` over SSH. The console is still required
once for the root password and enabling SSH root/password login for the initial
deploy bootstrap; the root password set there is also
`vault_user_root_pam_password`.

## Vault

| Key | Used for |
| --- | --- |
| `vault_api_key` / `vault_api_secret` | `oxlorg.opnsense` connection |
| `vault_pppoe_username` / `vault_pppoe_password` | PPPoE WAN |
| `vault_user_root_pam_password` | root OS/PAM password (console, su) |
| `vault_user_admin_gui_password` | operator OPNsense GUI password |
| `vault_user_admin_pam_password` | operator OS/PAM password (su/sudo) |
| `vault_user_iac_pam_password` | automation OS/PAM password |
| `vault_suricata_snort_vrt_oinkcode` | Suricata Snort VRT ruleset |
| `vault_suricata_etpro_oinkcode` | Suricata commercial ET Pro ruleset (`etpro.oinkcode`) |
| `vault_suricata_etpro_telemetry_token` | ET Pro Telemetry Edition token (`et_telemetry.token`) |
| `vault_ntopng_admin_password` | ntopng admin login |
| `vault_maxmind_license_key` | optional MaxMind license key for firewall/ntopng GeoIP URLs |
| `vault_netbird_setup_key` | NetBird `home-router` peer enrollment setup key |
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
- The guest portal is pre-auth only on 8000 (HTTPS) and 9000 (HTTP
  fallback) plus DNS/DHCP; the WAN is never a portal interface.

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
  `os-acme-client` certificate selected by `services.captiveportal.zones.zone[].certificate` when
  `services.acme.settings.enable` is true; ACME DNS API credentials stay in the encrypted vault
  and private keys stay on the firewall, never in this repository.
- `no_log: true` is set on every task that handles a secret. The collection
  also treats `api_secret` as `no_log`.

## Logging and retention

Firewall, Dnsmasq, Unbound and Suricata logs go to the central receiver over
UDP. Query logging is off unless `services.unbound.advanced.logqueries` is enabled. The
`system.logging.general.maxpreserve` knob sets OPNsense's local syslog preservation;
cap retention on the receiver separately and in Suricata
(`services.suricata.general.AlertSaveLogs`). Suricata payload capture is off by default
(`services.suricata.general.LogPayload: false`); enable it only for a bounded debugging
window.
NetFlow/Insight retention is bounded by the collector, not the router.
