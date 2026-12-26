<div align="center">

# OPNsense IaC

Ansible-managed OPNsense main router for the home network.

The REST API is the normal path; SSH is used for OS-level settings the API does not expose, and the console is reserved for bootstrap/recovery.

[![License](https://img.shields.io/badge/license-MIT-blue.svg?style=flat-square)](LICENSE)

</div>

## What this repository is

This project replaces the OpenWrt **main router** (`router-1`) with an
OPNsense 26.7.11 firewall on the Intel N100 box. `ap-1` remains an OpenWrt
wireless AP and is managed by `../openwrt-iac`; the proxy runs on a separate host managed outside
this repository and is **not** implemented here.

The Ansible project is API-driven: it uses the
[`oxlorg.opnsense`](https://ansible-opnsense.oxl.app) collection (the project
was renamed from `ansibleguy.opnsense` at release 25.7.3, and its version now
tracks the OPNsense release). The GUI is for inspection and break-glass only.

## Slices

| Slice | Role | OPNsense surface |
| --- | --- | --- |
| System and API identity | `system`, `os`, `secrets` | transport play over SSH: HTTPS GUI, SSH enablement/sshd policy, hostname/timezone/NTP/resolver, GUI theme/language/session; API: users, groups, privileges, dashboard; `os`: OS/PAM passwords and sudoers |
| Interfaces and VLANs | `network` | VLAN devices and gateways via API; interface assignments/descriptions, static IPv4, PPPoE, per-interface IPv6 tracking/static transit and assertions via SSH/API |
| DHCP and local DNS | `dnsmasq` | Dnsmasq ranges, host reservations and captive portal API option |
| DNS and blocklists | `unbound`, `mdns_repeater` | Unbound, local zone, DNSBL, ACL, refresh cron, mDNS repeater |
| ACME certificates | `acme` | `os-acme-client` DNS-01 account/validations, certificate catalogue and trust-store binding |
| Firewall and NAT | `firewall` | aliases, 1:1 filter rules, outbound NAT (Hybrid mode), 6881 forward, xproxy policy routing |
| NetBird client | `netbird` | `os-netbird` plugin raw config, `wt0` assigned as `opt9` over SSH, NetBird DNS forwarder and `NAT-NetBird` |
| Shaper | `shaper` | FQ-CoDel pipes and rules (no CAKE) |
| Captive portal | `captiveportal` | built-in zone on the guest VLAN |
| IDS/IPS | `suricata` | Suricata Divert IPS through firewall `divert-to` rules, ET Open/Snort VRT/ET Pro Telemetry rulesets, payload logging, policies |
| Flow accounting | `flow` | NetFlow to local Insight and os-vnstat |
| Metrics | `node_exporter`, `monit` | os-node_exporter, Monit service checks and ntfy alerts |
| Logs | `syslog` | remote syslog destinations to the central receivers |
| Optional ntopng | `ntopng` | os-ntopng + os-redis |

`docs/service-map.md` is the authoritative OpenWrt-to-OPNsense mapping,
including what cannot be reproduced (CAKE, openNDS FAS, nlbwmon, Snort 3).

Every optional slice also converges its disabled state: setting its enable knob
from `true` to `false` stops/disables the service and removes managed runtime
configuration (including NetBird's interface, gated firewall/NAT, Unbound
forwarder and xproxy exclusion) while retaining downloaded plugin packages.

## Quick Start

Run `make help` for the public target list. A minimal first deployment:

```sh
make install
make prep HOST=router-1 IP=192.0.2.1
make edit HOST=router-1          # root/console password, PPPoE, Suricata oinkcodes, ACME DNS token
make interfaces HOST=router-1    # show the WAN/trunk MACs
$EDITOR inventory/host_vars/router-1/main.yml
make dry-run HOST=router-1
make deploy HOST=router-1        # fresh install: auto-bootstraps iac/API pair over root SSH
# after reinstalling/reimaging the router:
# make deploy HOST=router-1 FORCE=1
```

Run `make dry-run` first and read `docs/RUNBOOK.md` before the first live
run: the network, PPPoE, DHCP and firewall slices can end the management path.

## Makefile Targets

| Target | Purpose |
| --- | --- |
| `make install` | Install the pinned toolchain and Ansible collections |
| `make prep HOST=<name> IP=<address>` | Scaffold `inventory/host_vars/<name>/` and the inventory entry |
| `make edit HOST=<name>` / `make view HOST=<name>` | Edit or print a host vault (`HOST` is implicit when the inventory holds one host) |
| `make rotate [SECRET...] HOST=<host>` | Rotate policy-eligible vault secrets (`rotate_policy.yml`; default: the `vault_api_key`/`vault_api_secret` API pair), backing up the vault under `backup/vaults/<host>/` |
| `make set <VAULT>... HOST=<host>` | Replace eligible vault secrets from a hidden prompt, back up and atomically write the vault, then deploy; keys declared `set: manual` are refused |
| `make interfaces HOST=<hosts>` | Show NIC devices, MACs, assignments and addresses |
| `make deploy HOST=<hosts> [TAGS=<tags>]` | Configure the live router; bootstraps `iac`/API over root SSH when the vault has no API pair |
| `make dry-run HOST=<hosts> [TAGS=<tags>]` | Preview the deploy with `--check --diff` |
| `make backup HOST=<host>` | Export the current configuration to `backups/` |
| `make print HOST=<name>` | Print resolved host variables with `vault_*` values redacted |
| `make help` | Show the public target list |

Internal and one-shot targets are hidden from `make help` and documented in
`docs/RUNBOOK.md` / `AGENTS.md`.

## One-time bootstrap (console)

The OPNsense REST API does not expose the system identity (hostname,
timezone, NTP, resolver order), sshd settings, HTTPS GUI transport, logical
interface assignment, per-interface addresses/IPv6 tracking or PPPoE. The
transport play (over SSH, before the API preflight) applies hostname/domain,
timezone, NTP servers, resolver order, SSH enablement/sshd policy,
`system.language`, `system.theme`, `system.webgui.session_timeout`,
`system.webgui.protocol` (`https` by default) and
`system.webgui.disablehttpredirect`. The `os` role sets the OS/PAM passwords
(including root's console/`su` password from `vault_user_root_pam_password`) over
SSH; the `network` role creates the tagged VLAN devices through the API, then
assigns `lan`/`opt1`…`opt8`, sets their descriptions and static IPv4
addresses, creates the PPPoE WAN and applies interface IPv6 tracking/static
transit from `config.xml` over SSH, and asserts the result.

On a fresh install the project can create the `iac` account, its SSH key,
its NOPASSWD sudoers entry and its API key itself. The minimal one-time
bootstrap is:

- set the root password on the console/GUI to `vault_user_root_pam_password`;
- in `System → Settings → Administration`, enable **Secure Shell Server**,
  **Permit root user login** and **Permit password login** (temporary; the
  transport disables root/password SSH after bootstrap);
- run `make deploy HOST=<host>`. When the vault has no `iac` API pair yet,
  deploy first connects as root over SSH, creates or updates `iac`, syncs the
  OS account, installs the sudoers drop-in, generates the API key/secret and
  writes it into the encrypted host vault, then converges the router. Set
  `interfaces.devices.wan_mac`/`trunk_mac` and each
  `interfaces.assignments.<name>.track6_prefix_id`; the `network` role assigns the
  trunk VLANs to `lan`/`opt1`…`opt8`, writes their descriptions and static
  IPv4 addresses, and applies the IPv6 plan over SSH.

Use `make rotate [SECRET...] HOST=<host>` to rotate policy-eligible vault
secrets: `rotate_policy.yml` declares `vault_api_key`/`vault_api_secret` as an
`api-handler` pair rotated atomically through the OPNsense PHP API; the other
credentials are operator/project-owned with `rotate: never` and refused.

If the GUI is unavailable, console menu `8) Shell` can enable SSH directly;
see [security.md](docs/security.md) for the command.

`docs/RUNBOOK.md` contains the exact checklist and the read-only
`scripts/console_preflight.sh`.

## Layout

```
ansible.cfg                 project-local Ansible configuration
inventory/
  hosts.yml.example         one API host, documentation address
  knob_schema.yml           top-level knob contract
  group_vars/all/           nested defaults and derived names per subsystem
  host_vars/example/        complete, desensitized knob set and vault schema
playbooks/
  site.yml                  validate -> firmware -> transport -> preflight -> converge
  validate_knobs.yml        type, format and cross-reference validation
  preflight.yml             read-only API checks
  backup.yml                configuration export
roles/                      one role per OPNsense subsystem
filter_plugins/             addressing helpers and the deep plan validator
scripts/                    scaffolding, auditing, console checks
tests/                      stdlib unit tests and the resolved-plan test
docs/                       architecture, network, firewall, services, runbook
```

## Validation

```sh
make lint    # syntax-check + ansible-lint + yamllint + audits + gitleaks
make test    # unit tests and the resolved example plan
```

`make lint` runs `ansible-playbook --syntax-check`, `ansible-lint` in
production/offline mode, `yamllint`, the example/schema audit, the privacy
and host-key checks, Python byte-compilation and gitleaks. A second
convergence run must report `changed=0`; the only documented one-shot
operations are the initial deploy bootstrap and the console SSH setup.

## Safety

- Secrets live only in Ansible Vault (`vault_`-prefixed); committed examples
  use TEST-NET/benchmark addresses and `example.com`.
- The live router is never touched by `make dry-run`; only `make deploy`
  changes it, and hosts marked `is_test_host: true` require an explicit
  `HOST=<name>`.
- The staged changes follow `docs/RUNBOOK.md` order, on a lab VM first, with
  console access and a configuration backup.
- The OpenWrt router stays intact as the fallback during cutover.

## Documentation

- [Architecture](docs/architecture.md)
- [Network and VLANs](docs/network.md)
- [Firewall and NAT](docs/firewall.md)
- [Services](docs/services.md)
- [OpenWrt to OPNsense service map](docs/service-map.md)
- [xproxy transit boundary](docs/xproxy-transit.md)
- [Shaper: CAKE vs FQ-CoDel](docs/shaper.md)
- [Security and secrets](docs/security.md)
- [Migration and cutover](docs/migration.md)
- [Runbook](docs/RUNBOOK.md)
- [Validation](docs/validation.md)
- [Monitoring](docs/monitoring.md)

## License

MIT. See [LICENSE](LICENSE).
