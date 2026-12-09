# Security and secrets

## Access model

| Identity | Purpose | Authentication | Notes |
| --- | --- | --- | --- |
| `admin` | GUI operator | GUI password + SSH key | `page-all` via the `admins` group |
| `iac` | Automation/API | API key + secret; no password login | `page-all`; scrambled local password |
| `root` | Break-glass/console | Console password | SSH root login disabled |
| Console | Recovery | Physical/serial | Never dependent on the API path |

The API is the normal path. SSH is key-only: `system.ssh.permit_root_login`
is false and `system.ssh.password_authentication` is false once the keys are
proven. The `system` role refuses to disable password SSH when no user has an
authorized key (`system.ssh_guard.require_key_before_disable`).

Creating the `iac` API key is a one-time GUI action; the key and secret are
stored in the host vault and never in `host_vars`, task names or logs.

## Vault

| Key | Used for |
| --- | --- |
| `vault_api_key` / `vault_api_secret` | `oxlorg.opnsense` connection |
| `vault_pppoe_username` / `vault_pppoe_password` | PPPoE WAN |
| `vault_root_password` | console/break-glass |
| `vault_admin_password` | operator GUI/console (when managed) |
| `vault_snort_vrt_oinkcode` | Snort VRT ruleset |
| `vault_et_pro_oinkcode` | ET Pro ruleset (optional) |
| `vault_ntopng_admin_password` | optional ntopng UI |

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
  matrix. IoT, guest and kid additionally have explicit logged blocks.
- The guest portal is pre-auth only on 8000/8001 and DNS/DHCP; the WAN is
  never a portal interface.

## Configuration backup and recovery

`make backup` downloads the encrypted configuration XML to `backups/` (mode
0600, gitignored). Before a dangerous slice:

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
- The GUI certificate is operator-owned. The captive portal can use its own
  certificate; the private key never enters this repository.
- `no_log: true` is set on every task that handles a secret. The collection
  also treats `api_secret` as `no_log`.

## Logging and retention

Firewall, DHCP, Unbound and Suricata logs go to the central receiver over
UDP. Query logging is off unless `logs.query_logging` is enabled; cap
retention on the receiver (`logs.retention_days`) and in Suricata
(`ids.log_retention`). NetFlow/Insight retention is bounded by the collector,
not the router.
