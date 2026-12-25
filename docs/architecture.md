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

Top-level operator containers mirror the OPNsense GUI menu layout: `lobby`
(Dashboard), `reporting` (NetFlow), `system` (Settings/Firmware/Logging),
`interfaces` (Assignments/Devices/VLANs/xproxy), `firewall` (Aliases/Rules/NAT/
Shaper), `vpn` (NetBird) and `services` (DNS/DHCP/security/monitoring
plugins). `users` remains the top-level OS/PAM identity contract (System >
Access > Users); the API contract and deployment-scope fields stay top-level.

OPNsense-backed operator keys use the exact raw `config.xml` field names and
the original XML tree hierarchy underneath those GUI-domain containers. For example, Dnsmasq uses `services.dnsmasq.enable`,
`services.dnsmasq.dhcp.domain`, `services.dnsmasq.dhcp_ranges[].start_addr` and
`services.dnsmasq.hosts[].hwaddr`; Unbound uses `services.unbound.general.*`,
`services.unbound.advanced.logqueries`, `services.unbound.acls.acl`, `services.unbound.dnsbl.blocklist[]`,
`services.unbound.hosts.host[].rr`/`.server` and `services.unbound.dots.dot`; Syslog uses
`system.logging.general.*` and `system.logging.destinations.destination[].*`. The collection
module argument names (`dhcp_domain`, `record_type`, `value`, `providers`,
`target`, ...) are an internal adapter detail, not the operator schema.

The remaining keys are limited to documented structural containers (for
example `lobby.dashboard`, `interfaces.assignments`, `firewall.shaper`,
`users`), cross-resource gates/derived sets (`firewall.policy_routing`,
`firewall.checks`, `services.monit.thresholds`, `services.unbound.cron`), and project-only
extensions. Every extension is documented in [services.md](services.md).

YAML operator knobs use native booleans (`true`/`false`) by convention.
Ansible module arguments declared `type='bool'` also accept `0`/`1` and
`'0'`/`'1'`; those are the raw OPNsense XML wire values, so writing `0`/`1`
would work when the role passes them to a module, but native YAML booleans keep
the operator schema typed and readable. Roles and modules serialize the XML
BooleanFields as `0`/`1` (and `../openwrt-iac` serializes UCI options as
`0`/`1` the same way).

## Slice model

`playbooks/site.yml` runs four phases:

1. **Validate** (`validate_knobs.yml`) — the top-level knob contract and the
   deep `validate_plan` filter: types, CIDR/port/MAC/enum formats, VLAN
   uniqueness, prefix-id uniqueness, pool containment, alias references, rule
   count and the named exceptions.
2. **Firmware** — check/apply pinned updates over SSH.
3. **Transport** — apply SSH/webgui/identity settings over SSH
   before the API preflight so an installer left on HTTP or without SSH policy
   is normalized first.
4. **Preflight and converge** — read-only firmware/interface/service checks
   against the API, then one role per subsystem, tagged for staged cutover:
   `system` → `os` → `network` → `dnsmasq` → `unbound` → `mdns_repeater` →
   `netbird` → `suricata` → `firewall` → `shaper` → `acme` → `captiveportal` →
   `flow` → `node_exporter` → `syslog` → `ntopng` → `monit`.

Each role owns one subsystem and uses the `reload` module once after its
changes. A second run must be `changed=0`; the only exception is the documented
one-shot console SSH bootstrap and the initial API key.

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
                 ├── raw netbird               write: client settings/auth/up
                 ├── ids_*                     write: Suricata
                 ├── raw diagnostics/netflow   write: NetFlow
                 ├── syslog / package / service
                 └── list / assert             read: post-conditions
```

## API gaps and the console bootstrap

The OPNsense REST API deliberately does not expose:

- hostname, domain, timezone, NTP servers, resolver order;
- SSH server enablement, sshd settings (root login, password/keyboard-interactive authentication, listen port);
- OS/PAM account passwords (`pw usermod`);
- the Web GUI protocol/redirect (`system.webgui.protocol`/`disablehttpredirect`);
- logical interface assignment (`lan`, `opt1`, …);
- per-interface IPv4 addresses, IPv6 tracking (`ipaddrv6=idassoc6`,
  `track6-interface`, `track6-prefix-id`) and RA;
- the GUI language (`system/language`), theme (`system.theme`, stored in the top-level `config.xml` `theme` value) and
  idle session timeout (`system/webgui/session_timeout`).

The project does not fake these. It:

- runs a one-time bootstrap inside `deploy` over root SSH when the vault lacks
  the `iac` API pair, creating/updating the `iac` account, key, OS account,
  initial sudoers and API pair (persisting the generated pair in the vault);
- runs a transport play over SSH before the API preflight to edit `config.xml`
  for hostname/domain, timezone, NTP servers, resolver order, SSH enablement
  and sshd settings, GUI language/theme/session timeout and HTTPS
  protocol/redirect, then restarts only the changed services;
- creates the tagged VLAN devices through the API (VLAN 10 is native/untagged);
- resolves the physical NICs by MAC from `interfaces/overview`;
- writes the logical interface assignments/descriptions/static IPv4, the
  PPPoE WAN and the declared per-interface IPv6 tracking/static transit
  settings into `config.xml` over SSH, then reconfigures changed interfaces;
- assigns the NetBird `wt0` interface as `opt9` over SSH after the plugin
  connects, and adds the `NAT-NetBird` source-NAT rule so LAN clients reach the
  overlay through the OPNsense home-router peer;
- applies the OS/PAM passwords and sudoers through the `os` role over SSH;
- asserts the logical assignments and IPv4 addresses before any other slice;
- prints the console checklist for the remaining console-only bootstrap
  (root password/SSH root login for the initial deploy bootstrap);
- documents the one-time steps in [RUNBOOK.md](RUNBOOK.md).

A fresh install therefore needs the console bootstrap once (set root password,
enable SSH root/password login); deploy auto-bootstraps `iac` and its API pair,
the first transport run then converges HTTPS, SSH policy and GUI settings, the
`os` role sets the root/operator PAM passwords, and the network role converges
the interface assignments, IPv4 and IPv6 tracking. Later runs are API-first
and idempotent, with SSH used only for settings the REST API does not expose:
the hostname/domain and GUI/SSH/webgui settings in the `system` transport play,
the interface assignments/IPv4/PPPoE/IPv6 entries in the `network` role, the
OS/PAM passwords in the `os` role, and the host-side ntopng template.
`make rotate [SECRET...] HOST=<host>` rotates policy-eligible vault secrets
(`rotate_policy.yml`; here the `api-handler` `vault_api_key`/`vault_api_secret`
pair) over the running `iac` SSH account.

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
`interfaces.xproxy.policy_routing`. Guest is not policy-routed: its public IPv4
TCP/UDP traffic uses the direct-WAN rule `GUEST-to-WAN-TCP-UDP`, IPv6 is
disabled, and local destinations are rejected. `prod` and `dmz`
are included because the proxy host's forwarding egress is the dedicated
VLAN 255. The direct fallback is `interfaces.xproxy.enable: false`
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

- `system`, `dnsmasq`, `unbound`, `mdns_repeater`, `suricata`, `shaper`,
  `captiveportal`, `flow`, `node_exporter`, `monit`, `syslog`: safe to iterate
  without losing management.
- `network` (VLAN/address/IPv6 tracking), `firewall` (input policy) and the PPPoE slice can
  sever the management path. They require console access and a backup.
- The firewall role runs after DHCP/DNS and after Suricata so a failed rule
  does not leave the router without a resolver and `divert-to 8000` rules are
  only installed while the Suricata divert backend is running.
- The shaper runs after the firewall so a queue change cannot hide a rule bug.

## Related documents

- [Network and VLANs](network.md)
- [Firewall and NAT](firewall.md)
- [Services](services.md)
- [OpenWrt to OPNsense service map](service-map.md)
- [Runbook](RUNBOOK.md)
