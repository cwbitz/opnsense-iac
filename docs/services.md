# Services

Each section maps one OPNsense subsystem to its role and knobs. The
authoritative "what replaced what" table is [service-map.md](service-map.md).

## DHCP — Kea

OPNsense 26.x uses **Kea** as the DHCP server; dnsmasq is not enabled. The
`dhcp` role configures:

- `dhcp_general` — the enabled listen interfaces, socket type, lease lifetime
  and automatic firewall rules (off; the firewall slice owns the policy);
- `dhcp_subnet` — one IPv4 subnet per `dhcp.vlans` entry, with the gateway,
  DNS, domain, search list, NTP servers and pool from
  `dhcp.pools.<vlan>`;
- `dhcp_reservation` — the static mappings; `vlan` is resolved to the subnet
  so the CIDR is declared once.

Each VLAN advertises its own domain (`lan.internal`, `kid.internal`, …) and
the matching search domain, mirroring the OpenWrt dnsmasq `option domain`
and `dhcp_option 15`. `dhcp.domain` is the base suffix (`internal`).

Stateful DHCPv6 is intentionally not configured. The pinned collection still
rejects `dhcp_subnet` with `ipv: 6`, and `../openwrt-iac` also sets
`dhcpv6 disabled` on every interface; IPv6 addressing is RA/SLAAC plus the
tracked DHCPv6-PD prefix. The `dhcp.ipv6.enabled` knob stays false and the
IPv6 subnet task is skipped.

dnsmasq is not enabled. It would combine a small DNS forwarder with DHCP, but
this topology already uses Unbound for DNSSEC, DNSBL, ACLs and local zones;
Kea provides the pools, reservations, options and lease lifecycle the VLAN
plan needs. Running both would duplicate DNS and split the DHCP source of
truth.

`dhcp.dns_servers: []` means the VLAN's router address is offered. The local
service zone (`dns.local_zone.fqdn`, for example `lan.example.com`) is
served by Unbound, so clients get the internal service name without a second
resolver. The record is authoritative for A and returns authoritative NODATA
for AAAA; the whole parent domain is not claimed.

The OpenWrt dnsmasq static hosts are served by Unbound host overrides
(`dns.hosts`); the Kea reservations cover only the DHCP clients that need a
fixed lease (HA, printer, workstation, laptop, Apple TV, TV). The committed
example uses locally administered placeholder MACs; the real host copy carries
the actual MACs. Static infrastructure names (the router, AP, PVE, storage,
docker, the proxy VM and the dev VMs) do not need a Kea reservation because
their addresses are outside the dynamic pools.

Validation: pools must be inside the VLAN subnet, start ≤ end, MACs valid,
reservations inside their subnet, and every `dhcp.vlans` entry must be an
enabled VLAN.

## DNS — Unbound and DNSBL

`unbound_general` configures the resolver: port 53, all interfaces, DNSSEC,
DHCP lease and static-mapping registration, cache flush and the local zone
type. `local_zone_type: static` makes the `internal` zone authoritative, so a
missing name returns local NXDOMAIN instead of an upstream `REFUSED`.
`unbound_host` serves the local service zone (`dns.local_zone.fqdn` →
`address`) and every static host in `dns.hosts` (the OpenWrt dnsmasq `hosts`
list: router, AP, PVE, workstation, storage, docker, proxy VM, dev VMs).
Static names therefore need no DHCP reservation.

The local service zone is the exact FQDN (`lan.example.com`), not the
whole `example.com` parent. A and AAAA queries for that name are answered
locally; an unknown sibling such as `foo.example.com` still follows normal
recursion. With `dns.local_zone.wildcard: true`, every
`*.<fqdn>` name (for example `nextcloud.lan.example.com`) resolves to
the same address, with authoritative AAAA NODATA. This is the OPNsense
equivalent of the OpenWrt dnsmasq `address=/lan.example.com/…` rule
and is what serves the Docker services behind `*.lan.example.com`.

The AdGuard Home replacement is **Services → Unbound DNS → Blocklists**:

- predefined providers (`oisd0`/`oisd1`/`oisd2`, `hgz001`…`hgz022`, `ag`,
  `el`, `ep`, `nac`, `sb`, `yy`) and optional custom download URLs;
- custom allow/block/wildcard lists per policy;
- per-source-net policies: the `strict` policy applies the larger lists to
  `kid` and `guest`; `lan`/`prod` use the default policy;
- NXDOMAIN or redirect to `0.0.0.0` (`dns.blocklists.nxdomain` /
  `address`);
- the AdGuard allowlist: the current AdGuard Home config has no user rules, so
  `domains_allow` starts empty; add operator-specific exceptions in the real
  host copy;
- a daily `Update Unbound DNSBLs` cron job (`dns.cron`) and a follow-up
  `unbound restart` at minute 20, because the list is loaded at resolver
  start and the update alone does not make new entries active immediately;
- an ACL that allows recursion only from the local VLANs.

There is **no official AdGuard Home plugin**. If the operator explicitly
needs its per-query UI, the community `os-adguardhome-maxit` package can be
installed from the third-party repository, but it is unsupported and must
keep the same per-VLAN policy. It is not part of the default convergence.

Query logging is off by default (`logs.query_logging: false`); enable it only
for reporting and cap retention on the receiver.

## Captive portal — built-in

openNDS is Linux-only and unavailable. The `portal` role creates a built-in
Captive Portal zone on the `guest` VLAN:

- splash-only (no auth servers) with `hardtimeout: 1440` minutes and the
  configured idle timeout;
- a per-zone template/certificate once the operator adds one
  (`portal.zone.template` / `certificate`);
- pre-auth allowed addresses (the walled garden) from
  `portal.walled_garden.addresses` plus `portal.zone.allowed_addresses`;
- allowed MACs for fixed devices;
- roaming enabled (IPv6 roaming is covered by the same roaming switch) and
  the zone rules generated by the portal (`disableRules: false`);
- hostwatch is not required for a splash-only zone; use it only with an
  authentication/voucher flow that needs per-host session tracking;
- optional guest bandwidth through the `shaper` guest pipes.

The zone is applied through the documented `captiveportal/settings/add_zone`
/ `set_zone` endpoint because the collection has no portal module. The role
reads the existing zone, compares the interface/timeouts/enabled state, and
only then writes.

**Differences from openNDS:** FAS (forward authentication service),
themespec, BinAuth and the openNDS voucher database are not available. The
OPNsense portal is pf-based and integrated; its own voucher manager can be
used instead. The openNDS 2050/2080 rules are mapped to the portal ports
(8000/8001); the FAS rule is disabled.

## IDS — Suricata

OPNsense's IDS/IPS engine is **Suricata**, not Snort 3. The `ids` role:

- installs the selected ruleset plugins
  (`os-intrusion-detection-content-et-open`, optionally
  `os-intrusion-detection-content-snort-vrt` and
  `os-intrusion-detection-content-et-pro`);
- runs Suricata in **IDS (pcap)** mode first; IPS (`netmap`/`divert`) is a
  deliberate later step after the false-positive policy is proven;
- inspects the physical trunk NIC, not the WAN (NAT hides the internal host),
  with promiscuous mode for VLAN traffic;
- enables ET Open by default; Snort VRT and ET Pro stay off until an oinkcode
  is stored, so their rulesets are expected to remain “not installed”;
- stores a Snort VRT or ET Pro oinkcode through the documented
  `ids/settings/set_rulesetproperties` endpoint (the vault value is never
  logged);
- disables the noisy signatures listed in `ids.disabled_sids` and applies
  `ids.policies`;
- uses OPNsense's built-in `ids rule updates` cron job for ruleset refreshes.

The Download tab's “Download & Update Rules” action updates every enabled,
installed ruleset immediately; the cron job only refreshes them later. A
ruleset that stays “not installed” after a download normally needs a
subscription oinkcode or its content package. There is no separate per-row
install button. OPNsense has no native ntfy integration; forward Suricata's
syslog/EVE output to the central receiver and fan it out to ntfy there.

The Snort VRT plugin downloads **Snort 2.9** `.rules` files; Suricata loads
them through its Snort-compatibility parser. OPNsense does not convert them.
Snort 3 rules and SO rules are not used, and unsupported rules are skipped.

Output: the EVE/alert log is forwarded through the `logs` slice (remote
syslog) to the existing Fluent Bit/OpenSearch pipeline. Suricata statistics
are exposed by the IDS plugin; the Snort3-specific `engine-metrics.py` is not
copied.

## Flow accounting — NetFlow, Insight, vnstat

The `flow` role:

- enables **Reporting → NetFlow** and exports to
  `flow.netflow.targets` (default `logs_host:2055`) with version `v9`;
- enables local collection so **Reporting → Insight** provides the
  per-host/protocol view that nlbwmon provided on OpenWrt;
- sets active/inactive timeouts and reconfigures the service after a change;
- installs `os-vnstat` and starts it for the WAN monthly totals.

nlbwmon does not exist on OPNsense. Insight/NetFlow sees **routed** traffic;
it does not see same-VLAN switched traffic (the same limitation as the
previous softflowd setup).

## ntopng — optional

`ntopng.enabled: false` by default. When enabled, the role installs
`os-ntopng` + `os-redis` and starts both services. The UI is restricted to the
management VLAN by the disabled-by-default `LAN-Allow-ntopng` rule; enable it
only after setting HTTPS, a non-default port and a realistic retention/memory
budget. The pinned collection has no ntopng settings module, so the
`ntopng.*` UI/retention/memory knobs are validated and documented here and
applied once in Services → ntopng; the role owns the package, the services
and the firewall gate. The N100 shares RAM with Suricata, Unbound and the
shaper; if the shared mirror/VM ntopng is preferred, leave this disabled.

## Monitoring and logs

- `monitoring` installs `os-node_exporter` and starts the service; Prometheus
  scrapes the management address on 9100. The plugin has no listen-port
  module in the pinned collection, so `monitoring.node_exporter.listen_port`
  documents and validates the default 9100; the firewall rules gate the
  scrape sources. The OpenWrt Lua collectors are not portable; the exporter
  equivalents are used.
- `logs` forwards firewall, DHCP, Unbound and Suricata logs over UDP to the
  central syslog receiver (`logs_host`), matching the existing receiver.
- The existing Grafana alerts (IDS health, engine metrics) keep working when
  the receiver keeps the same index names; see [monitoring.md](monitoring.md).
