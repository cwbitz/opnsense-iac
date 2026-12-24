# Validation

Validation is part of "done". Every change must pass the local checks, and a
live run must pass the read-only preflight and the acceptance tests.

## Local checks

```sh
make lint
make test
```

### `make lint`

- `ansible-playbook --syntax-check` for every playbook.
- `ansible-lint` with the **production** profile and `offline: true`; the
  pinned collections come from `./collections`.
- `yamllint` with the project configuration.
- `validate-knobs` when `inventory/hosts.yml` exists:
  - the top-level knob contract (`inventory/knob_schema.yml`), including the
    GUI-menu domains (`lobby`, `reporting`, `system`, `interfaces`, `firewall`,
    `vpn`, `services`) and rejection of unknown groups inside them;
  - the deep `validate_plan` filter: raw XML field names/hierarchy under those
    domains (for example `services.dnsmasq.dhcp.domain`,
    `services.unbound.hosts.host[].rr`/`.server`,
    `vpn.netbird.settings.general.enable`, `system.logging.destinations.destination[]`);
    project-only integration keys are `vpn.netbird.overlay_network`,
    `vpn.netbird.dns_domain` and the `gate: netbird` rule/NAT selector, types, CIDR/port/MAC/enum formats,
    VLAN and IPv6 prefix-id uniqueness, pool containment, reservation
    containment, alias/port references, unique rule descriptions, expected
    rule count and named exceptions. Boolean fields follow the native YAML
    convention (`true`/`false`); the validator also accepts `0`/`1` as
    XML-style booleans when a host uses them.
- `scripts/audit_example_knobs.py` — example/schema coverage.
- `scripts/check_host_keys.py` — no `vault_*` reference or plaintext secret
  in a real host_vars file.
- `scripts/check_repo_privacy.py` — no real RFC1918/public address or
  operator-specific domain in committed files.
- `scripts/check_script_modes.py` — shell scripts are executable.
- `python3 -m py_compile` for the filter plugins, scripts and tests.
- `gitleaks dir .` with the project config.

### `make test`

- `tests/test_plan.py` resolves `inventory/host_vars/example/main.yml` through
  Ansible (group_vars and filters included) and asserts:
  - the example plan is valid;
  - the rule count matches `expected_rule_count`, and gated NetBird firewall
    rules/NAT/unbound forwarders/xproxy exclusions are inactive while disabled;
  - duplicate descriptions, unknown aliases, out-of-subnet Dnsmasq ranges,
    mismatched reservation domains, a wrong count and a missing required
    description are rejected;
  - overlapping Suricata ruleset sources (ET Open + ET Pro Telemetry) are
    rejected before deployment, and `tests/test_suricata_duplicate_gate.py`
    verifies that selected rule files repeating a `GID:SID` fail the role gate;
  - the addressing helpers (`to_network`, `reverse_zone`, `ip_address`,
    `ipv6_pool`, `find_device_by_mac`, `interface_plan_errors`) behave.
- `tests/test_portal_template.py` covers the captive portal template's landing
  fallbacks, and `tests/test_vault_scripts.py` covers the vault credential-
  presence helper.
- The tests are stdlib-only (`unittest`); they need `ansible-playbook` on the
  path, which `make install` provides.

## Live preflight

The read-only API preflight runs automatically before every `make deploy` and
`make dry-run` (`playbooks/preflight.yml`).

Read-only API checks:

- firmware line matches `opnsense_version`;
- the interface overview is readable;
- the IDS, resolver, portal, syslog, vnstat, node-exporter and Monit service
  states are reported.

Console-side, run `scripts/console_preflight.sh` as root:

- `pfctl -nf /tmp/rules.debug` — rendered firewall syntax;
- `unbound-checkconf /var/unbound/unbound.conf` — resolver syntax;
- `suricata -T -c /usr/local/etc/suricata/suricata.yaml` — IDS syntax;
- `pluginctl -c` where applicable;
- service status for Unbound, Dnsmasq, Suricata and the portal.

## Acceptance tests

The full checklist is in [RUNBOOK.md](RUNBOOK.md). The minimum gate:

- PPPoE up, IPv6 PD delegated, RA/DHCPv6 working;
- every VLAN gateway reachable; the inter-VLAN matrix matches;
- xproxy runtime failover: gateway group selects the WAN backup when the primary
  is down, Unbound's `forward_first` fallback resolves public names, and Monit
  raises/notifies the `gateway_alert` check; recovery returns the group to the
  primary without re-running Ansible;
- DNS resolution and DNSBL positive/negative on `lan` and `kid`;
- guest portal redirects, grants access and times out;
- IDS test signature alerts and EVE reaches Fluent Bit/OpenSearch;
- NetFlow reaches the collector and Insight shows local traffic;
- `Services → VnStat` shows WAN totals; ntopng (if enabled) shows hosts/VLANs;
- Prometheus scrapes the exporter and Grafana alerts fire;
- a second full run is idempotent;
- a configuration backup/restore is verified on the lab VM.

## Idempotency

`oxlorg.opnsense` modules are idempotent. The project adds three explicit
guards:

- the alias/rule lists are matched by unique names/descriptions;
- the outbound NAT rules are matched by description;
- the port-forward and captive-portal raw calls read the existing entry,
  compare the relevant fields and skip the write when it already matches.

The network/VLAN creation and the interface plan are idempotent by
description/tag and by comparing the assignment, IPv4 and IPv6 fields. The
only non-idempotent steps are the documented one-shot console bootstrap and the
first API-key creation, which are not part of the playbook.

## CI

`.github/workflows/ci.yml` runs the same commands on every pull request and
push to `main`: `make install`, `make lint`, `make test`, and a full-history
`gitleaks git` scan. The workflow creates a throwaway inventory/host_vars pair
from the committed example before `make lint` so the knob validation runs.

## Adding a knob

1. Add it to `inventory/host_vars/example/main.yml` and the group default.
2. Add its required key to `inventory/knob_schema.yml` (the audit enforces
   coverage).
3. Add the type/format/cross-reference check to
   `filter_plugins/validate.py` and a negative test.
4. Wire the consumer role.
5. Run `make lint` and `make test`; update the docs in the same change.
