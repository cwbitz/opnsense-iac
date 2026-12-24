# OpenWrt to OPNsense service map

Every OpenWrt slice in `../openwrt-iac` has a documented OPNsense equivalent
or an explicit "not reproducible" note. "Stable" means the
pinned collection module covers it; "console" means the API does not and the
step is part of the one-time bootstrap; "raw" means the documented API
endpoint is called through `oxlorg.opnsense.raw`.

| OpenWrt slice | OPNsense equivalent | Status | Notes |
| --- | --- | --- | --- |
| `system` — hostname, timezone, NTP, DNS order | System settings | ssh | No REST endpoint; transport play writes `config.xml` over SSH before preflight and reloads changed services |
| `system` — root/admin/iac access | OPNsense users and sshd | ssh/API | Key-only; `iac` has SSH + API; root OS/PAM password set by `os` role; transport play enables SSH/HTTPS and applies sshd policy, API role manages user privileges |
| `network` — VLAN devices | `interface_vlan` | stable | Creates `vlanN.<tag>` on the trunk NIC |
| `network` — NIC roles | MAC lookup from `interfaces/overview` | stable | No hard-coded `igcN` |
| `network` — assignments/IPv4 addresses | Console assignments | console | API has no assignment/address endpoint in 26.7.11 |
| `network` — PPPoE | SSH `config.xml` (`pppoe0` + WAN binding) | ssh | Vault credentials; MTU 1492 / MSS 1452; idempotent |
| `network` — DHCPv6-PD, idassoc6, Radvd RA | SSH interface IPv6 fields + `radvd` API | ssh/stable | Role writes `ipaddrv6=idassoc6`, `dhcp6-ia-pd-len`, `track6-interface`, `track6-prefix-id` or static transit; manages stateless Radvd entries |
| `dhcp` — dnsmasq leases/reservations | Dnsmasq `dnsmasq_general`/`dnsmasq_range`/`dnsmasq_host`/`dnsmasq_option` | stable | Official DHCP+DNS connector; Unbound forwards `internal` and reverse zones to it; DHCPv6 is SLAAC/RA only |
| `dhcp` — local service zone | Unbound `unbound_host` | stable | `lan.example.com` A record and authoritative AAAA NODATA |
| `firewall` — custom rules | `alias_multi` + `rule_multi` | stable | 1:1 mapping in [firewall.md](firewall.md) |
| `firewall` — redirects | `raw firewall/d_nat` | raw | `nat_destination` is not in the pinned release |
| `firewall` — outbound NAT | `raw firewall/source_nat` mode + `nat_source` | stable/raw | Role sets Hybrid mode through the API, then one rule per VLAN |
| `adguardhome` | Unbound DNSBL + host overrides | stable | Official replacement; no per-query AdGuard UI |
| `mdns_repeater` | `os-mdns-repeater` | stable | Repeats mDNS between selected VLANs; interfaces/blocklist/enablecarp mapped to the plugin API |
| `opennds` | Built-in Captive Portal | raw | Splash/voucher; no FAS/themespec/BinAuth |
| `acme` | `os-acme-client` (DNS-01) | stable | ACME plugin + vault credentials; certificate catalogue with explicit portal binding |
| `snort3` | Suricata IDS/IPS | stable | Divert inline IPS through firewall `divert-to` rules (Netmap avoided on the `igc` trunk); Snort VRT 2.9 rules via compatibility parser; no Snort 3/SO rules |
| `traffic` — nlbwmon | Reporting → Insight | stable | Per-host routed view captured on the physical LAN trunk; no same-VLAN switched traffic |
| `traffic` — vnstat | `os-vnstat` | stable | WAN interface totals |
| `traffic` — NetFlow/Insight | Reporting → NetFlow v9 + local Insight | raw | Local flowd collection only; no external collector; capture on the LAN trunk because PPPoE WAN is unsupported |
| `sqm` — CAKE | FQ-CoDel shaper | stable | No dual-src/dsthost, ACK filter or Diffserv tins |
| `monitoring` — Lua collectors | `os-node_exporter` | stable | Collector semantics differ; queries adapted |
| `fluent_bit` | Remote syslog | stable | Firewall/DHCP/Unbound/Suricata to the central syslog receiver |
| `packages` | `package` | stable | Plugins installed through the API |
| `secrets` | Ansible Vault | stable | `vault_`-prefixed; never in `host_vars` |
| `external_proxy` | Transit VLAN + gateway + policy route | partial | Proxy host is out of scope; see [xproxy-transit.md](xproxy-transit.md) |
| `wireless`, `usteer` | None | out of scope | `ap-1` stays on OpenWrt |
| `openwrt-image-builder` | None | out of scope | OPNsense installer, not OpenWrt images |

## Not reproducible

These OpenWrt features have no OPNsense equivalent; the project documents the
replacement and never claims parity:

- **CAKE**: OPNsense offers QFQ, FQ-CoDel and FQ-PIE on dummynet. FQ-CoDel is
  the closest AQM; per-host isolation, the ACK filter and Diffserv tins are
  not reproduced.
- **openNDS FAS/themespec/BinAuth**: the built-in portal is pf-based and does
  not implement a remote forward-authentication service.
- **AdGuard Home per-query UI**: Unbound DNSBL has no query browser. The
  community `os-adguardhome-maxit` plugin is unsupported and optional.
- **Snort 3 and SO rules**: Suricata loads Snort 2.9 text rules through its
  compatibility parser; Snort 3 rule syntax and SO stubs are skipped.
- **nlbwmon**: no package; Insight is the local accounting view.
- **prometheus-node-exporter-lua collectors**: not portable; the OPNsense
  exporter exposes a different metric set.
- **openWrt wireless and usteer**: OPNsense is not the AP; `ap-1` remains
  in `../openwrt-iac`.
- **xproxy**: the proxy runs on a separate host managed outside this
  repository. This project only routes selected traffic to it.

## xproxy boundary

The proxy host runs separately. OPNsense owns only:

- the `xproxy` VLAN 254 interface and address;
- the `egress` VLAN 255 interface and address (the proxy host's forwarding exit);
- the `xproxy` gateway to the proxy host's transit address;
- the floating policy rule for the selected VLANs;
- the host/QBT bypass, transit bypass, egress allow and NAT rules;
- a direct fallback (`interfaces.xproxy.enable: false`).

The VM's own management traffic and the forwarded BT port are bypassed before
the policy route. `prod` and `dmz` are policy sources because the VM's egress
is the dedicated VLAN 255; `guest` is not a source because the portal owns it.
See [xproxy-transit.md](xproxy-transit.md).
