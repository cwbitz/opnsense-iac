# Firewall and NAT

`firewall` translates the OpenWrt `firewall.rule` and `firewall.redirect`
sets one-to-one (internally the derived lists are `firewall_custom_rules` and
`firewall_custom_redirects`).

## Model

- **Aliases** — network aliases are derived from the VLAN plan
  (`LAN_net`, `KID_net`, …); `LOCAL_nets`, `XPROXY_SRC_nets` and
  `XPROXY_EXCLUDE_nets` are network groups; `LOCAL_SCOPE_v4nets` carries the
  IPv4 multicast and limited-broadcast scopes
  and is nested in `XPROXY_EXCLUDE_nets` so policy routing never captures them.
  Hosts (`PVE`, `NAS`, `HA`, `AP`, `QBT`, `XPROXY_HOST`, `PRINTER`, and the
  derived `ROUTER_LAN`) and shared ports (`dns`,
  `dhcp`, `ssh`, `http`, `https`, `node_exporter`, `ha_http`, `nfs`, `smb`,
  `mqtt_tls`, `bt`) are knobs. A single-use port is written directly in its rule
  instead of creating a port alias. When NetBird is enabled and
  `vpn.netbird.overlay_network` is set, the `NETBIRD_net` network alias carries
  that overlay; rules select the NetBird tunnel interface with the logical
  `netbird` name, rendered to `opt9`. Rule CIDRs are never repeated. The transit
  VLAN is `xproxy`, so its aliases are `XPROXY_net`, `XPROXY_SRC_nets`,
  `XPROXY_EXCLUDE_nets` and the host alias `XPROXY_HOST`, like the OpenWrt
  `xproxy` zone.
- **IPv6 prefixes are never inlined** — `LOCAL_v6nets` is a network group that
  nests OPNsense's `__<interface_id>_network` tables (refreshed from the live
  interfaces every minute; they carry both families and the `inet6` rules ignore
  the IPv4 entries) with the static `LOCAL_SCOPE_v6nets` (`fe80::/10`,
  `ff00::/8`, `fc00::/7`). IPv6 source matching uses the interface key (`opt7`,
  `opt8`, `lan`)
  which pf expands to `(<device>:network)`, so a delegated-prefix rotation needs
  no deployment. The collection's alias validator rejects the `__` names, so the
  role writes `LOCAL_v6nets` through the alias API directly
  (`roles/firewall/tasks/v6_alias.yml`).
- **Filter rules** — one list, `firewall.rules`. Rule items use the raw
  OPNsense Filter fields (`interface`, `ipprotocol`, `protocol`, `icmptype`,
  `icmp6type`, `source_net`, `destination_net`, `destination_not`,
  `source_port`, `destination_port`, `divert-to`, `gateway`, `action`,
  `description`). Project-only `gate: netbird` marks the rule as active only
  while `vpn.netbird.settings.general.enable` is true; the same `gate` applies to
  `firewall.nat.outbound` entries. Inactive gated rules/NAT are removed on the
  next run and excluded from the rendered rule count and required descriptions.
  Each rule is applied on its
  source VLAN (`interface`), with `destination_net: "(self)"` for router
  input and `destination_not: true` with `destination_net: LOCAL_nets`
  (`LOCAL_v6nets` for IPv6) for internet egress, so the priority-ordered
  rules never bypass the later inter-VLAN allows and explicit blocks. The
  `*-Allow-DHCP` rules are an exception: initial DHCPDISCOVER/REQUEST goes to
  the limited broadcast `255.255.255.255`, which `(self)` does not match, so
  they use `destination_net: any` with `destination_port: dhcp` (unicast
  renewals to the router address still match). The module is
  `rule_multi`; rules are matched by their unique `description`.
- **Sequences** — assigned deterministically (`10, 20, …`) in list order. The
  OPNsense default-deny is implicit; the explicit `BLOCK-*` rules are at the
  end for visibility and logging.
- **Outbound NAT** — `firewall.nat.outbound` creates one source-NAT rule per
  VLAN with `target: wanip`. The role sets the outbound NAT mode to **Hybrid**
  through `/api/firewall/source_nat/set` before applying the rules, so both the
  automatic interface rules and the declared per-VLAN rules stay active.
  `NAT-NetBird` on the `opt9` NetBird interface translates `PROD_net` traffic
  to the interface's overlay address so LAN-originated flows match the
  `home-router` NetBird peer policy.
- **Port forwards** — `firewall.nat.port_forwards` is applied through the
  documented `/api/firewall/d_nat` endpoint because the pinned collection has
  no `nat_destination` module. The task reads the existing rule, compares the
  target/port/protocol/interface, and only then adds or updates it.
- **xproxy policy routing** — two floating rules: `XPROXY-Policy-Route` sends the
  configured source VLANs' internet-bound traffic to the `xproxy` gateway;
  `XPROXY-Bypass-Transit` keeps the transit network on the direct path.
  `exclude_networks` accepts VLAN names or IPv4 CIDRs; CIDR entries become
  `XPROXY_EXCLUDE_*` network aliases included in `XPROXY_EXCLUDE_nets`.
  While NetBird is enabled, `vpn.netbird.overlay_network` is appended to that list;
  disabling NetBird updates the group and prunes the stale `XPROXY_EXCLUDE_*`
  alias. When Suricata divert is declared,
  the role checks the live `ids` service status and only writes `divert-to
  8000` while it is running.
- **No IPv6 around the policy path** — `XPROXY-No-IPv6-<VLAN>` (one per
  policy-routed VLAN, sequence 1 on that interface) rejects the internet-bound
  IPv6 of a VLAN that has no proxied IPv6 path. It is derived from
  `sources`, `sources6` and the live interface addresses, and disappears as soon
  as the VLAN is listed in `sources6`. `LOCAL_v6nets` (the local prefixes plus
  `fe80::/10`, `ff00::/8` and `fc00::/7`) is inverted as the destination, so
  router input, inter-VLAN traffic, NDP, multicast and ULA stay local. The IPv6
  policy route uses the same inverted alias, mirroring the fw4 mark rule.

## Translation table

The `description` is the stable OPNsense key; the OpenWrt `sid` is derived
from it. The rule list is identical for every host; only the alias contents
change.

| OpenWrt sid | OPNsense description | State |
| --- | --- | --- |
| `wan_allow_icmp` | `WAN-Allow-ICMP` | enabled |
| `wan_allow_icmpv6_control` | `WAN-Allow-ICMPv6-Control` | enabled |
| `wan_allow_icmpv6_mld` | `WAN-Allow-ICMPv6-MLD` | enabled |
| `wan_allow_dhcpv6_client` | `WAN-Allow-DHCPv6-Client` | enabled |
| `wan_allow_dhcp_client` | `WAN-Allow-DHCP-Client` | enabled |
| `wan_allow_netbird` | `WAN-Allow-NetBird` | enabled (UDP 51820 to `(self)` for direct WireGuard connections) |
| `lan_to_wan_all` | `LAN-to-WAN-All` | enabled |
| `kid_to_wan_tcp_udp` | `KID-to-WAN-TCP-UDP` | enabled |
| `prod_to_wan_tcp_udp` | `PROD-to-WAN-TCP-UDP` | enabled |
| `dev_to_wan_tcp_udp` | `DEV-to-WAN-TCP-UDP` | enabled |
| `dev_to_wan_icmp` | `DEV-to-WAN-ICMP` | enabled |
| `dmz_to_wan_tcp_udp` | `DMZ-to-WAN-TCP-UDP` | enabled |
| `egress_to_wan` | `EGRESS-to-WAN` | enabled (proxy VM egress, IPv4) |
| `egress_to_wan_ipv6` | `EGRESS-to-WAN-IPv6` | enabled (proxy VM egress, IPv6) |
| `egress_allow_icmpv6` | `EGRESS-Allow-ICMPv6` | enabled |
| `guest_to_wan_tcp_udp` | `GUEST-to-WAN-TCP-UDP` | enabled (IPv4 TCP/UDP only to destinations outside `XPROXY_EXCLUDE_nets`, direct WAN) |
| `wan_to_dmz_qbt` | `WAN-to-DMZ-QBT` | enabled |
| `lan_allow_icmp` | `LAN-Allow-ICMP` | enabled |
| `lan_allow_icmpv6` | `LAN-Allow-ICMPv6` | enabled (echo and NDP) |
| `lan_allow_dhcp` | `LAN-Allow-DHCP` | enabled |
| `lan_allow_dns` | `LAN-Allow-DNS` | enabled (IPv4+IPv6) |
| `lan_allow_ssh` | `LAN-Allow-SSH` | enabled |
| `lan_allow_luci_http` | `LAN-Allow-LuCI-HTTP` | enabled |
| `lan_allow_luci_https` | `LAN-Allow-LuCI-HTTPS` | enabled |
| `lan_allow_xproxy_ui` | `LAN-Allow-XProxy-DOONA-UI` | enabled (Doona UI at `XPROXY_HOST:9527`) |
| `lan_allow_nodeexporter` | `LAN-Allow-NodeExporter` | enabled (lan scrape source) |
| `lan_allow_ntopng` | `LAN-Allow-ntopng` | enabled (ntopng UI on 3000-3001) |
| `kid_allow_icmp` | `KID-Allow-ICMP` | enabled |
| `kid_allow_icmpv6` | `KID-Allow-ICMPv6` | enabled (echo and NDP) |
| `kid_allow_dhcp` | `KID-Allow-DHCP` | enabled |
| `kid_allow_dns` | `KID-Allow-DNS` | enabled (IPv4+IPv6) |
| `prod_allow_icmp` | `PROD-Allow-ICMP` | enabled |
| `prod_allow_icmpv6` | `PROD-Allow-ICMPv6` | enabled (echo and NDP) |
| `prod_allow_dhcp` | `PROD-Allow-DHCP` | enabled |
| `prod_allow_dns` | `PROD-Allow-DNS` | enabled (IPv4+IPv6) |
| `prod_allow_nodeexporter` | `PROD-Allow-NodeExporter` | enabled |
| `dev_allow_icmp` | `DEV-Allow-ICMP` | enabled |
| `dev_allow_icmpv6` | `DEV-Allow-ICMPv6` | enabled (echo and NDP) |
| `dev_allow_dhcp` | `DEV-Allow-DHCP` | enabled |
| `dev_allow_dns` | `DEV-Allow-DNS` | enabled (IPv4+IPv6) |
| `iot_allow_icmp` | `IOT-Allow-ICMP` | enabled |
| `iot_allow_icmpv6` | `IOT-Allow-ICMPv6` | enabled (echo and NDP) |
| `iot_allow_dhcp` | `IOT-Allow-DHCP` | enabled |
| `iot_allow_dns` | `IOT-Allow-DNS` | enabled (IPv4+IPv6) |
| `dmz_allow_icmp` | `DMZ-Allow-ICMP` | enabled |
| `dmz_allow_icmpv6` | `DMZ-Allow-ICMPv6` | enabled (echo and NDP) |
| `dmz_allow_dhcp` | `DMZ-Allow-DHCP` | enabled |
| `dmz_allow_dns` | `DMZ-Allow-DNS` | enabled (IPv4+IPv6) |
| `guest_allow_icmp` | `GUEST-Allow-ICMP` | enabled |
| `guest_allow_dhcp` | `GUEST-Allow-DHCP` | enabled |
| `guest_allow_dns` | `GUEST-Allow-DNS` | enabled (IPv4 only on the guest VLAN) |
| `guest_allow_portal` | `GUEST-Allow-Portal` | enabled (built-in portal 8000) |
| `guest_allow_portal_http` | `GUEST-Allow-Portal-HTTP` | enabled (built-in portal HTTP fallback 9000) |
| `guest_block_ipv6` | `GUEST-Block-IPv6` | enabled (all guest interface IPv6 rejected immediately; `source_net` stays `any`) |
| `lan_to_prod_ssh` | `LAN-to-PROD-SSH` | enabled |
| `lan_to_prod_http` | `LAN-to-PROD-HTTP` | enabled |
| `lan_to_prod_https` | `LAN-to-PROD-HTTPS` | enabled |
| `lan_to_prod_syslog` | `LAN-to-PROD-Syslog` | enabled |
| `lan_to_dev_ssh` | `LAN-to-DEV-SSH` | enabled |
| `lan_to_dev_http` | `LAN-to-DEV-HTTP` | enabled |
| `lan_to_dev_https` | `LAN-to-DEV-HTTPS` | enabled |
| `lan_to_dmz_ssh` | `LAN-to-DMZ-SSH` | enabled |
| `lan_to_kid_icmp` | `LAN-to-KID-ICMP` | enabled |
| `lan_to_guest_icmp` | `LAN-to-GUEST-ICMP` | enabled |
| `lan_to_prod_icmp` | `LAN-to-PROD-ICMP` | enabled |
| `lan_to_dev_icmp` | `LAN-to-DEV-ICMP` | enabled |
| `lan_to_iot_icmp` | `LAN-to-IOT-ICMP` | enabled |
| `lan_allow_mdns` | `LAN-Allow-mDNS` | enabled (UDP 5353 to the `MDNS` multicast alias) |
| `iot_allow_mdns` | `IOT-Allow-mDNS` | enabled (UDP 5353 to the `MDNS` multicast alias) |
| `lan_to_iot_printer_ipp` | `LAN-to-IOT-Printer-IPP` | enabled (router printer alias, TCP 631) |
| `lan_to_iot_printer_jetdirect` | `LAN-to-IOT-Printer-JetDirect` | enabled (TCP 9100) |
| `lan_to_iot_printer_lpd` | `LAN-to-IOT-Printer-LPD` | enabled (TCP 515) |
| `lan_to_dmz_icmp` | `LAN-to-DMZ-ICMP` | enabled |
| `lan_to_vlans_icmpv6` | `LAN-to-VLANs-ICMPv6` | enabled |
| `dev_to_prod_ssh` | `DEV-to-PROD-SSH` | enabled |
| `dev_to_prod_http` | `DEV-to-PROD-HTTP` | enabled |
| `dev_to_prod_https` | `DEV-to-PROD-HTTPS` | enabled |
| `kid_to_prod_http` | `KID-to-PROD-HTTP` | enabled |
| `kid_to_prod_https` | `KID-to-PROD-HTTPS` | enabled |
| `prod_to_lan_nodeexporter_router` | `PROD-to-LAN-NodeExporter-Router` | enabled |
| `prod_to_lan_nodeexporter_pve` | `PROD-to-LAN-NodeExporter-PVE` | enabled |
| `prod_to_lan_pve_exporter` | `PROD-to-LAN-PVE-Exporter` | enabled |
| `prod_to_lan_nodeexporter_ha` | `PROD-to-LAN-NodeExporter-HA` | enabled |
| `prod_to_lan_nodeexporter_ap` | `PROD-to-LAN-NodeExporter-AP` | enabled |
| `prod_to_lan_ha_http` | `PROD-to-LAN-HA-HTTP` | enabled |
| `dev_to_prod_nfs` | `DEV-to-PROD-NFS` | enabled |
| `dev_to_prod_smb` | `DEV-to-PROD-SMB` | enabled |
| `lan_to_prod_nfs` | `LAN-to-PROD-NFS` | enabled |
| `lan_to_prod_smb` | `LAN-to-PROD-SMB` | enabled |
| `dev_to_lan_ssh` | `DEV-to-LAN-SSH` | enabled |
| `iot_to_lan_ha` | `IOT-to-LAN-HA` | enabled |
| `iot_to_lan_mqtt` | `IOT-to-LAN-MQTT` | enabled |
| `iot_to_lan_mqtt_tls` | `IOT-to-LAN-MQTT-TLS` | enabled |
| `iot_to_lan_homekit` | `IOT-to-LAN-HomeKit` | enabled |
| `iot_to_lan_zigbee_1` | `IOT-to-LAN-Zigbee-1` | enabled |
| `iot_to_lan_zigbee_2` | `IOT-to-LAN-Zigbee-2` | enabled |
| `iot_to_wan_http` | `IOT-to-WAN-HTTP` | enabled |
| `iot_to_wan_https` | `IOT-to-WAN-HTTPS` | enabled |
| `iot_to_wan_mqtt_tls` | `IOT-to-WAN-MQTT-TLS` | enabled |
| `iot_to_wan_ntp` | `IOT-to-WAN-NTP` | enabled |
| `prod_allow_input_tcp_udp` | `PROD-Allow-Input-TCP-UDP` | enabled |
| `prod_to_dmz_downloaders` | `PROD-to-DMZ-Downloaders` | enabled |
| `block_iot_to_local` | `BLOCK-IOT-to-LOCAL` | enabled (explicit default-deny) |
| `block_guest_to_local` | `BLOCK-GUEST-to-LOCAL` | enabled (explicit default-deny, `reject` so local-VLAN attempts fail immediately) |
| `block_kid_to_local` | `BLOCK-KID-to-LOCAL` | enabled (explicit default-deny) |

## Differences from fw4

- OPNsense is stateful: return traffic is tracked, so the OpenWrt reply rules
  are implied. The accept rules are kept one-to-one for auditability.
- `limit: 1000/sec` has no equivalent on the filter-rule module. OPNsense's
  stateful engine and the WAN input scope provide the same practical limit;
  the knob is documented rather than silently dropped.
- ICMPv6 control is allowed as a protocol on the WAN. The module's
  `icmptype` list is IPv4-oriented, so the control/MLD rules do not narrow
  the type list; MLD is scoped by `fe80::/10`.
- The built-in captive portal listens on 8000 (HTTPS) and 9000 (HTTP
  fallback). The openNDS 2050/2080
  rules are documented: 2050 maps to the portal; there is no FAS rule.
- Unbound DNSBL has no per-query UI; AdGuard Home has no UI or rule.
- The proxy UI (Doona) is on the proxy host, not the router: `LAN-Allow-XProxy-DOONA-UI`
  targets `XPROXY_HOST:9527`.
- The OPNsense install-time `Default allow LAN to any` / `Default allow LAN IPv6
  to any` rules are removed, so the declared list is the whole LAN policy (fw4
  has no allow-all either). Nothing falls back to a direct path around the
  policy route.

- The guest inter-VLAN default-deny rules use `reject` (`block return`), so a
  guest connection to another VLAN or to a local-service FQDN receives a TCP
  reset or ICMP unreachable immediately instead of timing out in the browser.
  Local-VLAN reachability is unchanged: no guest traffic reaches those hosts.

- Client DNS rules are `ipprotocol: inet46`: clients get the router's IPv6
  address as RDNSS from RA and query it, while a rule declared without
  `ipprotocol` stays IPv4-only. The proxy VM's egress VLAN has its own IPv6
  pass (`EGRESS-to-WAN-IPv6`) so direct-routed IPv6 leaves the VM.

## NAT

Outbound NAT is one rule per VLAN with `target: wanip`; the example covers
lan, kid, guest, prod, dev, iot, dmz, egress and the xproxy transit. The
egress rule masquerades the proxy VM's own address; forwarded client traffic
keeps its source and is matched by the per-VLAN rules. The 6881 forward:

```yaml
port_forwards:
  - descr: QBT-BT
    interface: [wan]
    ipprotocol: inet
    protocol: tcp/udp
    destination:
      network: any
      port: bt                    # 6881
      not: false
    target: QBT                   # the real QBT host in the gitignored plan
    local-port: "21008"           # qBittorrent's listen port
    pass: pass
    natreflection: disable
```

The item keys mirror the raw OPNsense destination-NAT rule (`descr`,
`ipprotocol`, nested `destination`, `local-port`, `pass`, `natreflection`).
`natreflection: disable` because the current policy does not require
hairpin access; change it to `purenat` if a LAN client must reach the public
address.

## Policy routing

`XPROXY-Policy-Route` is a floating rule (`interface: []`) with
`source_net: XPROXY_SRC_nets`, `protocol: TCP/UDP`,
`destination_not: true`, `destination_net: XPROXY_EXCLUDE_nets`,
`gateway: xproxy`. Local destinations, IPv4 multicast (`224.0.0.0/4`) and
limited broadcast never enter the proxy, and ICMP
keeps its own path because the proxy only carries TCP and UDP (the same split as
the fw4 mark rule). `XPROXY-Bypass-Transit` is a pass rule on the transit
interface with no gateway, so xproxy's egress is never sent back to xproxy.

`interfaces.xproxy.enable: false` removes the gateway and both rules and restores
the direct path. The proxy host is managed separately; do not add proxy software here.
Disabling the `firewall` slice removes the declared rules, NAT, port forwards,
aliases and generated xproxy rules (the firewall package stays installed).

The IPv6 twin is one rule per source VLAN
(`XPROXY-Policy-Route-v6-<VLAN>`, `inet6`, `TCP/UDP`, destination
`LOCAL_v6nets` inverted, gateway `xproxy_v6`). Like the fw4 mark rule it
keeps the local prefixes, link-local, multicast and ULA off the proxy path, and
it is the VLAN's only IPv6 internet path. `XPROXY-Bypass-Transit-v6`
keeps the VM's own IPv6 egress direct.

## Validation

- `playbooks/validate_knobs.yml` rejects duplicate descriptions, unknown
  aliases/ports, unknown interfaces and a wrong `expected_rule_count`; it
  also asserts the named exceptions.
- The `firewall` role reads back the live rule set and asserts at least the
  expected count plus every required description.
- The port-forward task compares the existing d_nat rule before writing and
  is a no-op on a converged host.

## GeoIP URL

Firewall GeoIP aliases are not used: no firewall rule or alias consumes
OPNsense Country-CSV address lists, and no Country-CSV download is configured.

`firewall.geoip.url` is the optional GeoIP source setting, matching the
OPNsense API path `alias.geoip.url` (the `[settings] url=` in
`/usr/local/etc/filter_geoip.conf`). It defaults to empty, which clears the
OPNsense GeoIP URL and stops downstream GeoIP downloads. If it is set to an
official MaxMind URL (`download.maxmind.com`), the firewall role automatically
injects `edition_id=GeoLite2-Country-CSV`, `suffix=zip` and the license key
from `vault_maxmind_license_key`; a non-MaxMind URL is used as given. The URL
is the only core OPNsense GeoIP URL field. ntopng's City/ASN `.mmdb` files are
a separate consumer with its own router-side download.
