<div align="center">

# OPNsense IaC

Ansible-managed OPNsense main router for the home network.

The REST API is the normal path; SSH is used for OS-level settings the API does not expose, and the console is reserved for bootstrap/recovery.

[![License](https://img.shields.io/badge/license-MIT-blue.svg?style=flat-square)](LICENSE)

</div>

## What this repository is

This project replaces the OpenWrt **main router** (`router-1`) with an
OPNsense 26.7.11 firewall on the Intel N100 box. `ap-1` remains an OpenWrt
wireless AP and is managed by `../openwrt-iac`; external_proxy stays in the separate
`honk-prod-1` VM and is **not** implemented here.

The Ansible project is API-driven: it uses the
[`oxlorg.opnsense`](https://ansible-opnsense.oxl.app) collection (the project
was renamed from `ansibleguy.opnsense` at release 25.7.3, and its version now
tracks the OPNsense release). The GUI is for inspection and break-glass only.

## Slices

| Slice | Role | OPNsense surface |
| --- | --- | --- |
| System and API identity | `system`, `secrets` | users, groups, privileges |
| Interfaces and VLANs | `network` | VLAN devices, MAC-based NIC discovery, external_proxy transit/egress |
| DHCP | `dhcp` | Kea subnets, pools and static reservations |
| DNS and blocklists | `dns` | Unbound, local zone, DNSBL, ACL, refresh cron |
| Firewall and NAT | `firewall` | aliases, 1:1 filter rules, outbound NAT, 6881 forward, external_proxy policy routing |
| Shaper | `shaper` | FQ-CoDel pipes and rules (no CAKE) |
| Captive portal | `portal` | built-in zone on the guest VLAN |
| IDS | `ids` | Suricata, ET Open/Snort VRT rulesets, policies |
| Flow accounting | `flow` | NetFlow to ElastiFlow, Insight, os-vnstat |
| Metrics | `monitoring` | os-node_exporter |
| Logs | `logs` | remote syslog to the central receiver |
| Optional ntopng | `ntopng` | os-ntopng + os-redis |

`docs/service-map.md` is the authoritative OpenWrt-to-OPNsense mapping,
including what cannot be reproduced (CAKE, openNDS FAS, nlbwmon, Snort 3).

## Quick start

```sh
make install
make prep HOST=router-1 IP=192.0.2.1
make edit HOST=router-1          # API pair, PPPoE credentials, oinkcode
make interfaces HOST=router-1    # record the WAN/trunk MACs
$EDITOR inventory/host_vars/router-1/main.yml
make dry-run HOST=router-1
make deploy HOST=router-1 CONFIRM=1
```

`make deploy` refuses to run without `CONFIRM=1`. Read `docs/RUNBOOK.md`
before the first live run: the network, PPPoE, DHCP and firewall slices can
end the management path.

## One-time bootstrap (console)

The OPNsense REST API does not expose the system identity (hostname,
timezone, NTP, resolver order), sshd settings, logical interface assignment,
per-interface addresses, or PPPoE. Those are applied once on the console and
then asserted by the project:

- assign the trunk VLANs to `lan`/`opt1`…`opt8` and set the declared addresses;
- configure PPPoE on `wan` with the vault credentials;
- set the hostname, timezone, NTP servers and resolver order;
- set `ssh_keys.iac.pubkey` (and `ssh_keys.admin.pubkey` when
  `create_admin_user` is true) to the operator key paths, then disable
  password authentication and root SSH;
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
- The live router is never touched by `make dry-run`; `make deploy` requires
  an explicit `CONFIRM=1`.
- The staged changes follow `docs/RUNBOOK.md` order, on a lab VM first, with
  console access and a configuration backup.
- The OpenWrt router stays intact as the fallback during cutover.

## Documentation

- [Architecture](docs/architecture.md)
- [Network and VLANs](docs/network.md)
- [Firewall and NAT](docs/firewall.md)
- [Services](docs/services.md)
- [OpenWrt to OPNsense service map](docs/service-map.md)
- [External_proxy transit boundary](docs/external-proxy-transit.md)
- [Shaper: CAKE vs FQ-CoDel](docs/shaper.md)
- [Security and secrets](docs/security.md)
- [Migration and cutover](docs/migration.md)
- [Runbook](docs/RUNBOOK.md)
- [Validation](docs/validation.md)
- [Monitoring](docs/monitoring.md)

## License

MIT. See [LICENSE](LICENSE).
