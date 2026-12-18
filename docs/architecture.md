# Architecture

## Target

| Item | Value |
| --- | --- |
| Device | Intel N100, 2 × Intel i226 2.5G, 8 GB RAM, x86_64 |
| OS | OPNsense 26.7.11 Community (FreeBSD 15.x) |
| WAN | PPPoE over one i226 (vault credentials) |
| LAN | 802.1Q trunk to the external switch on the other i226 |
| Wireless | `ap-1`, OpenWrt, managed by `../openwrt-iac` |
| xproxy | Separate proxy host, managed outside this repository |

Documentation uses TEST-NET / benchmark addresses and `example.com`. The real
addressing plan lives only in the gitignored `inventory/host_vars/<host>/`.

## Why API-driven

The router is treated as a managed service, not a hand-edited appliance:

- every slice is declared in `inventory/host_vars/<host>/main.yml`;
- every write goes through the OPNsense REST API via `oxlorg.opnsense`;
- the preflight and the post-conditions are read-only API calls;
- the console is used only for the bootstrap that the API does not cover.

The collection was renamed from `ansibleguy.opnsense` to `oxlorg.opnsense`
at release 25.7.3. Its versions now track OPNsense releases, so
`requirements.yml` pins the upstream `latest` commit
`c7907a15f115915f65ca5db592b6208ba8baa1b1` to match `opnsense_version` 26.7.11.
There is no multi-version support: upgrade the firewall and the collection
together.

## Operator knob naming and value types

OPNsense-backed operator keys use the exact raw `config.xml` field names and
the original XML tree hierarchy. For example, Dnsmasq uses `dnsmasq.enable`,
`dnsmasq.dhcp.domain`, `dnsmasq.dhcp_ranges[].start_addr` and
`dnsmasq.hosts[].hwaddr`; Unbound uses `unbound.general.*`,
`unbound.advanced.logqueries`, `unbound.acls.acl`, `unbound.dnsbl.blocklist[]`,
`unbound.hosts.host[].rr`/`.server` and `unbound.dots.dot`; Syslog uses
`syslog.general.*` and `syslog.destinations.destination[].*`. The collection
module argument names (`dhcp_domain`, `record_type`, `value`, `providers`,
`target`, ...) are an internal adapter detail, not the operator schema.

The remaining keys are limited to documented structural containers (for
example `users`), cross-resource gates/derived sets (`firewall.policy_routing`,
`firewall.checks`, `monit.thresholds`, `unbound.cron`), and project-only
extensions. Every extension is documented in [services.md](services.md).

YAML operator knobs use native booleans (`true`/`false`) by convention.
Ansible module arguments declared `type='bool'` also accept `0`/`1` and
`'0'`/`'1'`; those are the raw OPNsense XML wire values, so writing `0`/`1`
would work when the role passes them to a module, but native YAML booleans keep
the operator schema typed and readable. Roles and modules serialize the XML
BooleanFields as `0`/`1` (and `../openwrt-iac` serializes UCI options as
`0`/`1` the same way).

## Slice model

`playbooks/site.yml` runs three phases:

1. **Validate** (`validate_knobs.yml`) — the top-level knob contract and the
   deep `validate_plan` filter: types, CIDR/port/MAC/enum formats, VLAN
   uniqueness, pool containment, alias references, rule count and the named
   exceptions.
2. **Preflight** (`preflight.yml`) — read-only firmware, interface and service
   checks against the API.
3. **Converge** — one role per subsystem, tagged for staged cutover:
   `system` → `network` → `dnsmasq` → `unbound` → `mdns_repeater` → `firewall` →
   `shaper` → `acme` → `captiveportal` → `suricata` → `flow` →
   `node_exporter` → `monit` → `syslog` → `ntopng`.

Each role owns one subsystem and uses the `reload` module once after its
changes. A second run must be `changed=0`; the only exception is the documented
one-shot console bootstrap (the API cannot set it) and the initial API key.

## Data flow

```
host_vars/<host>/main.yml
        │
        ├── group_vars/all/<subsystem>.yml   defaults + derived names
        │        │
        │        └── filter_plugins/          addressing helpers, plan validator
        │
        └── roles/<subsystem>                 API calls via oxlorg.opnsense
                 │
                 ├── interfaces/overview       read: NIC MACs, assignments, addresses
                 ├── interface_vlan            write: VLAN devices
                 ├── gateway                   write: xproxy transit gateway
                 ├── dnsmasq_*                 write: DHCP and local DHCP DNS
                 ├── unbound_* / cron          write: resolver, DNSBL, refresh
                 ├── alias_multi / rule_multi  write: policy
                 ├── nat_source / raw d_nat    write: outbound NAT, 6881 forward
                 ├── shaper_*                  write: FQ-CoDel
                 ├── raw captiveportal         write: guest zone
                 ├── ids_*                     write: Suricata
                 ├── raw diagnostics/netflow   write: NetFlow
                 ├── syslog / package / service
                 └── list / assert             read: post-conditions
```

## API gaps and the console bootstrap

The OPNsense REST API deliberately does not expose:

- hostname, domain, timezone, NTP servers, resolver order;
- sshd settings (root login, password/keyboard-interactive authentication, listen port);
- logical interface assignment (`lan`, `opt1`, …);
- per-interface addresses, DHCPv6-PD tracking and RA;
- the outbound NAT mode (automatic/hybrid/manual);
- the GUI language (`system/language`), theme (top-level `config.xml` `theme` value) and
  idle session timeout (`system/webgui/session_timeout`).

The project does not fake these. It:

- edits `config.xml` over SSH for hostname/domain, timezone, NTP servers,
  resolver order, sshd settings, and GUI language/theme/session timeout, then
  reloads the affected service;
- creates the tagged VLAN devices through the API (VLAN 10 is native/untagged);
- resolves the physical NICs by MAC from `interfaces/overview`;
- asserts the logical assignments and addresses before any other slice;
- prints the console checklist for the remaining console-only bootstrap;
- documents the one-time steps in [RUNBOOK.md](RUNBOOK.md).

A fresh install therefore needs the console bootstrap once; later runs are
API-first and idempotent, with SSH used only for settings the REST API does
not expose: the hostname/domain and the GUI language, theme and session timeout
in the `system` role, the PPPoE WAN entry/binding and the host-side ntopng
template in the `network`/`ntopng` roles.

## xproxy boundary

The proxy runs on a separate host managed outside this repository. This
repository does **not** install or configure it. It owns only:

- VLAN 254 `xproxy` (`198.18.254.1/24` in the example);
- VLAN 255 `egress` (`198.18.255.1/24` in the example), the proxy host's
  forwarding exit;
- the `xproxy` gateway pointing at `198.18.254.2`;
- the floating policy-routing rule that sends selected VLAN traffic to the
  gateway;
- host/QBT bypass rules and a transit bypass so the proxy host's own traffic
  and the forwarded BT port never loop back to it;
- egress WAN access and NAT rules for the proxy host's own traffic.

The source VLANs and the excluded local destinations are knobs under
`network.xproxy.policy_routing`. Guest is not policy-routed: its public IPv4
TCP/UDP traffic uses the direct-WAN rule `GUEST-to-WAN-TCP-UDP`, IPv6 is
disabled, and local destinations are rejected. `prod` and `dmz`
are included because the proxy host's forwarding egress is the dedicated
VLAN 255. The direct fallback is `network.xproxy.enabled: false`
(removes the gateway and the policy rules); the runbook documents the cutover.

## IPv6 tunnel / WireGuard boundary

A route64 (or similar) WireGuard endpoint that supplies IPv6 transit with a
routed prefix belongs on OPNsense, not on the proxy host. OPNsense owns WAN
routing, the firewall, router advertisements and policy routing; terminating
the tunnel at the router keeps one routing table and one firewall/IDS path for
native and tunnel IPv6 and lets the routed prefix be allocated or advertised to
VLANs. A WireGuard endpoint on a host behind OPNsense would turn that host into
a second router/ND proxy and bypass the OPNsense firewall for traffic entering
through the tunnel.

Put a WireGuard endpoint on the proxy host only when the tunnel is strictly an
application-level egress for the proxy service itself, not network IPv6
transit. In that case policy-route only the proxy's own outbound path and keep
the tunnel out of the OPNsense routing table; the proxy host remains outside
this repository.

## Design choices

| Area | Choice | Reason |
| --- | --- | --- |
| DHCP | Dnsmasq | official native DHCP+DNS connector; Unbound stays the recursive resolver and forwards local zones to Dnsmasq |
| Resolver | Unbound | official resolver; DNSBL replaces AdGuard Home |
| Captive portal | built-in | openNDS is Linux-only and not available |
| ACME | `os-acme-client` | official plugin wrapping `acme.sh`; DNS-01 renewal and trust-store import |
| IDS/IPS | Suricata (`divert`) | inline IPS through `ipdivert` and firewall `divert-to` rules; Netmap breaks the `igc` trunk path; NetFlow's `ng_netflow` coexists; Snort VRT is loaded through its compatibility parser |
| AQM | FQ-CoDel | the only supported CAKE-like scheduler on dummynet |
| Local accounting | Insight | nlbwmon does not exist |
| Export | NetFlow v9 | Local flowd Insight collector only; no external NetFlow collector |
| Metrics | os-node_exporter | replaces the OpenWrt Lua collectors |

## Failure domains

- `system`, `dnsmasq`, `unbound`, `mdns_repeater`, `shaper`, `captiveportal`,
  `suricata`, `flow`, `node_exporter`, `monit`, `syslog`: safe to iterate
  without losing management.
- `network` (VLAN/address), `firewall` (input policy) and the PPPoE slice can
  sever the management path. They require console access and a backup.
- The firewall role runs after DHCP/DNS so a failed rule does not leave the
  router without a resolver.
- The shaper runs after the firewall so a queue change cannot hide a rule bug.

## Related documents

- [Network and VLANs](network.md)
- [Firewall and NAT](firewall.md)
- [Services](services.md)
- [OpenWrt to OPNsense service map](service-map.md)
- [Runbook](RUNBOOK.md)
