# Architecture

## Target

| Item | Value |
| --- | --- |
| Device | Intel N100, 2 × Intel i226 2.5G, 8 GB RAM, x86_64 |
| OS | OPNsense 26.7.11 Community (FreeBSD 15.x) |
| WAN | PPPoE over one i226 (vault credentials) |
| LAN | 802.1Q trunk to the external switch on the other i226 |
| Wireless | `ap-1`, OpenWrt, managed by `../openwrt-iac` |
| External_proxy | `honk-prod-1` VM on `pve-1`, managed separately |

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

## Slice model

`playbooks/site.yml` runs three phases:

1. **Validate** (`validate_knobs.yml`) — the top-level knob contract and the
   deep `validate_plan` filter: types, CIDR/port/MAC/enum formats, VLAN
   uniqueness, pool containment, alias references, rule count and the named
   exceptions.
2. **Preflight** (`preflight.yml`) — read-only firmware, interface and service
   checks against the API.
3. **Converge** — one role per subsystem, tagged for staged cutover:
   `system` → `network` → `dhcp` → `dns` → `firewall` → `shaper` → `portal` →
   `ids` → `flow` → `monitoring` → `logs` → `ntopng`.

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
                 ├── gateway                   write: external_proxy transit gateway
                 ├── dhcp_*                    write: Kea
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
- sshd settings (root login, password authentication, listen port);
- logical interface assignment (`lan`, `opt1`, …);
- per-interface addresses, PPPoE, DHCPv6-PD tracking and RA;
- the outbound NAT mode (automatic/hybrid/manual).

The project does not fake these. It:

- creates the tagged VLAN devices through the API (VLAN 10 is native/untagged);
- resolves the physical NICs by MAC from `interfaces/overview`;
- asserts the logical assignments and addresses before any other slice;
- prints the console checklist;
- documents the one-time steps in [RUNBOOK.md](RUNBOOK.md).

A fresh install therefore needs the console bootstrap once; later runs are
API-first and idempotent, with SSH used only for OS-level settings the REST
API does not expose.

## External_proxy boundary

External_proxy is an eBPF transparent proxy in a Debian 13 VM (`honk-prod-1`) on
`pve-1`. This repository does **not** install or configure it. It owns
only:

- VLAN 254 `EXTERNAL_PROXY_TRANSIT` (`198.18.254.1/24` in the example);
- VLAN 255 `egress` (`198.18.255.1/24` in the example), the proxy VM's
  forwarding exit;
- the `EXTERNAL_PROXY` gateway pointing at `198.18.254.2`;
- the floating policy-routing rule that sends selected VLAN traffic to the
  gateway;
- host/QBT bypass rules and a transit bypass so the VM's own traffic and the
  forwarded BT port never loop back to it;
- egress WAN access and NAT rules for the VM's own traffic.

The source VLANs and the excluded local destinations are knobs under
`network.external_proxy.policy_routing`. Guest is excluded because the captive portal
owns it; `prod` and `dmz` are included because the VM's forwarding egress is the
dedicated VLAN 255. The direct fallback is `network.external_proxy.enabled: false`
(removes the gateway and the policy rules); the runbook documents the cutover.

## Design choices

| Area | Choice | Reason |
| --- | --- | --- |
| DHCP | Kea | OPNsense 26.x default; dnsmasq is not enabled |
| Resolver | Unbound | official resolver; DNSBL replaces AdGuard Home |
| Captive portal | built-in | openNDS is Linux-only and not available |
| IDS/IPS | Suricata | OPNsense's engine; Snort VRT is loaded through its compatibility parser |
| AQM | FQ-CoDel | the only supported CAKE-like scheduler on dummynet |
| Local accounting | Insight | nlbwmon does not exist |
| Export | NetFlow v9 | ElastiFlow-compatible; softflowd is not present |
| Metrics | os-node_exporter | replaces the OpenWrt Lua collectors |

## Failure domains

- `system`, `dhcp`, `dns`, `shaper`, `portal`, `ids`, `flow`, `monitoring`,
  `logs`: safe to iterate without losing management.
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
