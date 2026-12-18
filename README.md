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
| System and API identity | `system`, `secrets` | users, groups, privileges, GUI theme, language, session timeout |
| Interfaces and VLANs | `network` | VLAN devices, MAC-based NIC discovery, xproxy transit/egress |
| DHCP and local DNS | `dnsmasq` | Dnsmasq ranges, host reservations and captive portal API option |
| DNS and blocklists | `unbound`, `mdns_repeater` | Unbound, local zone, DNSBL, ACL, refresh cron, mDNS repeater |
| Firewall and NAT | `firewall` | aliases, 1:1 filter rules, outbound NAT, 6881 forward, xproxy policy routing |
| Shaper | `shaper` | FQ-CoDel pipes and rules (no CAKE) |
| Captive portal | `captiveportal` | built-in zone on the guest VLAN |
| IDS/IPS | `suricata` | Suricata Divert IPS through firewall `divert-to` rules, ET Open/Snort VRT/ET Pro Telemetry rulesets, payload logging, policies |
| Flow accounting | `flow` | NetFlow to local Insight and os-vnstat |
| Metrics | `node_exporter`, `monit` | os-node_exporter, Monit service checks and ntfy alerts |
| Logs | `syslog` | remote syslog destinations to the central receivers |
| Optional ntopng | `ntopng` | os-ntopng + os-redis |

`docs/service-map.md` is the authoritative OpenWrt-to-OPNsense mapping,
including what cannot be reproduced (CAKE, openNDS FAS, nlbwmon, Snort 3).

## Quick start

```sh
make install
make prep HOST=router-1 IP=192.0.2.1
make edit HOST=router-1          # API pair, PPPoE credentials, Suricata oinkcodes
make interfaces HOST=router-1    # record the WAN/trunk MACs
$EDITOR inventory/host_vars/router-1/main.yml
make dry-run HOST=router-1
make deploy HOST=router-1
```

Run `make dry-run` first and read `docs/RUNBOOK.md` before the first live
run: the network, PPPoE, DHCP and firewall slices can end the management path.

## One-time bootstrap (console)

The OPNsense REST API does not expose the system identity (hostname,
timezone, NTP, resolver order), sshd settings, logical interface assignment,
or per-interface addresses. The `system` role applies hostname/domain,
timezone, NTP servers, resolver order, SSH settings, `system.language`,
top-level `theme` and `system.webgui.session_timeout` over SSH by editing
`config.xml`; the `network` role creates the PPPoE WAN interface from the
vault credentials over SSH. The console bootstrap that remains:

- assign the trunk VLANs to `lan`/`opt1`…`opt8` and set the declared addresses;
- set `users.iac.ssh.public_key` (and `users.admin.ssh.public_key` when
  `users.admin.create` is true) to the operator key paths; root SSH stays
  disabled and password authentication is false;
- create the `iac` API key and store it in the vault.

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
  site.yml                  validate -> preflight -> converge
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
operations are the console bootstrap and the initial API key creation.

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
