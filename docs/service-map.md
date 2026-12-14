# OpenWrt to OPNsense service map

Every OpenWrt slice in `../openwrt-iac` except external_proxy has a documented
OPNsense equivalent or an explicit "not reproducible" note. "Stable" means the
pinned collection module covers it; "console" means the API does not and the
step is part of the one-time bootstrap; "raw" means the documented API
endpoint is called through `oxlorg.opnsense.raw`.

| OpenWrt slice | OPNsense equivalent | Status | Notes |
| --- | --- | --- | --- |
| `system` — hostname, timezone, NTP, DNS order | System settings | console | No REST endpoint; asserted by the `system` role |
| `system` — root/admin/iac access | OPNsense users and sshd | console/API | Key-only; `iac` has SSH + API; GUI/API privileges are explicit |
| `network` — VLAN devices | `interface_vlan` | stable | Creates `vlanN.<tag>` on the trunk NIC |
| `network` — NIC roles | MAC lookup from `interfaces/overview` | stable | No hard-coded `igcN` |
| `network` — assignments/addresses | Console assignments | console | API has no assignment/address endpoint in 26.7.11 |
| `network` — PPPoE | Console PPPoE | console | Vault credentials; MTU 1492 / MSS 1452 |
| `network` — DHCPv6-PD, track6, RA | Console interface config | console | Asserted by the `network` role |
| `dhcp` — dnsmasq leases/reservations | Kea `dhcp_general`/`dhcp_subnet`/`dhcp_reservation` | stable | Kea is the 26.x default; DHCPv6 is SLAAC/RA only |
| `dhcp` — local service zone | Unbound `unbound_host` | stable | `lan.example.com` A record and authoritative AAAA NODATA |
| `firewall` — custom rules | `alias_multi` + `rule_multi` | stable | 1:1 mapping in [firewall.md](firewall.md) |
| `firewall` — redirects | `raw firewall/d_nat` | raw | `nat_destination` is not in the pinned release |
| `firewall` — outbound NAT | `nat_source` | stable | Hybrid mode; one rule per VLAN |
| `adguardhome` | Unbound DNSBL + host overrides | stable | Official replacement; no per-query AdGuard UI |
| `opennds` | Built-in Captive Portal | raw | Splash/voucher; no FAS/themespec/BinAuth |
| `snort3` | Suricata IDS | stable | Snort VRT 2.9 rules via compatibility parser; no Snort 3/SO rules |
| `traffic` — nlbwmon | Reporting → Insight | stable | Per-host routed view; no same-VLAN switched traffic |
| `traffic` — vnstat | `os-vnstat` | stable | WAN interface totals |
| `traffic` — softflowd | Reporting → NetFlow v9 | raw | ElastiFlow collector; full sampling |
| `sqm` — CAKE | FQ-CoDel shaper | stable | No dual-src/dsthost, ACK filter or Diffserv tins |
| `monitoring` — Lua collectors | `os-node_exporter` | stable | Collector semantics differ; queries adapted |
| `fluent_bit` | Remote syslog | stable | Firewall/DHCP/Unbound/Suricata to the central syslog receiver |
| `packages` | `package` | stable | Plugins installed through the API |
| `secrets` | Ansible Vault | stable | `vault_`-prefixed; never in `host_vars` |
| `external_proxy` | Transit VLAN + gateway + policy route | partial | VM/dae is out of scope; see [external-proxy-transit.md](external-proxy-transit.md) |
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
- **external_proxy/dae**: the `honk-prod-1` VM runs Debian 13 with kernel 6.12 and is
  managed by `proxmox-iac`. This project only routes selected traffic to it.

## External_proxy boundary

The VM (`honk-prod-1`) runs separately. OPNsense owns only:

- the `EXTERNAL_PROXY_TRANSIT` VLAN 254 interface and address;
- the `egress` VLAN 255 interface and address (the VM's forwarding exit);
- the `EXTERNAL_PROXY` gateway to the VM's transit address;
- the floating policy rule for the selected VLANs;
- the host/QBT bypass, transit bypass, egress allow and NAT rules;
- a direct fallback (`network.external_proxy.enabled: false`).

The VM's own management traffic and the forwarded BT port are bypassed before
the policy route. `prod` and `dmz` are policy sources because the VM's egress
is the dedicated VLAN 255; `guest` is not a source because the portal owns it.
See [external-proxy-transit.md](external-proxy-transit.md).
