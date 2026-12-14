# Firewall and NAT

`firewall` translates the OpenWrt `firewall.custom_rules` and
`firewall.custom_redirects` sets one-to-one.

## Model

- **Aliases** — network aliases are derived from the VLAN plan
  (`LAN_net`, `KID_net`, …); `LOCAL_nets`, `EXTERNAL_PROXY_SRC_nets` and
  `EXTERNAL_PROXY_EXCLUDE_nets` are network groups; hosts (`PVE`, `NAS`, `HA`, `AP`,
  `QBT`, `EXTERNAL_PROXY_HOST`, `LOGS`, `ROUTER_LAN`, `EXTERNAL_PROXY`) and ports (`dns`, `ssh`,
  `web`, `bt`, …) are knobs. Rule CIDRs are never repeated.
- **Filter rules** — one list, `firewall.rules`. Each rule is applied on its
  source VLAN (`interface`), with `destination_net: "(self)"` for router
  input and `destination_net: any` for internet egress. The module is
  `rule_multi`; rules are matched by their unique `description`.
- **Sequences** — assigned deterministically (`10, 20, …`) in list order. The
  OPNsense default-deny is implicit; the explicit `BLOCK-*` rules are at the
  end for visibility and logging.
- **Outbound NAT** — `firewall.nat.outbound` creates one source-NAT rule per
  VLAN with `target: wanip`. Set `Firewall → NAT → Outbound` to **Hybrid**
  once; automatic mode also works but ignores the explicit rules.
- **Port forwards** — `firewall.nat.port_forwards` is applied through the
  documented `/api/firewall/d_nat` endpoint because the pinned collection has
  no `nat_destination` module. The task reads the existing rule, compares the
  target/port/protocol/interface, and only then adds or updates it.
- **External_proxy policy routing** — two floating rules: `EXTERNAL_PROXY-Policy-Route` sends the
  configured source VLANs' internet-bound traffic to the `external_proxy` gateway;
  `EXTERNAL_PROXY-Bypass-Transit` keeps the transit network on the direct path.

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
| `lan_to_wan_all` | `LAN-to-WAN-All` | enabled |
| `kid_to_wan_tcp_udp` | `KID-to-WAN-TCP-UDP` | enabled |
| `prod_to_wan_tcp_udp` | `PROD-to-WAN-TCP-UDP` | enabled |
| `dev_to_wan_tcp_udp` | `DEV-to-WAN-TCP-UDP` | enabled |
| `dev_to_wan_icmp` | `DEV-to-WAN-ICMP` | enabled |
| `dmz_to_wan_tcp_udp` | `DMZ-to-WAN-TCP-UDP` | enabled |
| `egress_to_wan` | `EGRESS-to-WAN` | enabled (proxy VM egress) |
| `egress_allow_icmpv6` | `EGRESS-Allow-ICMPv6` | enabled |
| `guest_to_wan_tcp_udp` | `GUEST-to-WAN-TCP-UDP` | enabled |
| `wan_to_dmz_qbt` | `WAN-to-DMZ-QBT` | enabled |
| `lan_allow_icmp` | `LAN-Allow-ICMP` | enabled |
| `lan_allow_dhcp` | `LAN-Allow-DHCP` | enabled |
| `lan_allow_dns` | `LAN-Allow-DNS` | enabled |
| `lan_allow_ssh` | `LAN-Allow-SSH` | enabled |
| `lan_allow_luci_http` | `LAN-Allow-LuCI-HTTP` | enabled |
| `lan_allow_luci_https` | `LAN-Allow-LuCI-HTTPS` | enabled |
| `lan_allow_agh_ui` | `LAN-Allow-AGH-UI` | disabled (no AdGuard Home) |
| `lan_allow_external_proxy_ui` | `LAN-Allow-external_proxy-UI` | disabled (VM UI, out of scope) |
| `lan_allow_nodeexporter` | `LAN-Allow-NodeExporter` | enabled (lan scrape source) |
| `lan_allow_ntopng` | `LAN-Allow-ntopng` | disabled (enable with ntopng) |
| `kid_allow_icmp` | `KID-Allow-ICMP` | enabled |
| `kid_allow_dhcp` | `KID-Allow-DHCP` | enabled |
| `kid_allow_dns` | `KID-Allow-DNS` | enabled |
| `prod_allow_icmp` | `PROD-Allow-ICMP` | enabled |
| `prod_allow_dhcp` | `PROD-Allow-DHCP` | enabled |
| `prod_allow_dns` | `PROD-Allow-DNS` | enabled |
| `prod_allow_nodeexporter` | `PROD-Allow-NodeExporter` | enabled |
| `dev_allow_icmp` | `DEV-Allow-ICMP` | enabled |
| `dev_allow_dhcp` | `DEV-Allow-DHCP` | enabled |
| `dev_allow_dns` | `DEV-Allow-DNS` | enabled |
| `iot_allow_icmp` | `IOT-Allow-ICMP` | enabled |
| `iot_allow_dhcp` | `IOT-Allow-DHCP` | enabled |
| `iot_allow_dns` | `IOT-Allow-DNS` | enabled |
| `dmz_allow_icmp` | `DMZ-Allow-ICMP` | enabled |
| `dmz_allow_dhcp` | `DMZ-Allow-DHCP` | enabled |
| `dmz_allow_dns` | `DMZ-Allow-DNS` | enabled |
| `guest_allow_icmp` | `GUEST-Allow-ICMP` | enabled |
| `guest_allow_dhcp` | `GUEST-Allow-DHCP` | enabled |
| `guest_allow_dns` | `GUEST-Allow-DNS` | enabled |
| `guest_allow_portal` | `GUEST-Allow-Portal` | enabled (built-in portal 8000) |
| `guest_allow_portal_https` | `GUEST-Allow-Portal-HTTPS` | enabled (built-in portal 8001) |
| `guest_allow_fas` | `GUEST-Allow-FAS` | disabled (openNDS FAS absent) |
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
| `lan_to_prod_pve` | `LAN-to-PROD-PVE` | enabled |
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
| `block_guest_to_local` | `BLOCK-GUEST-to-LOCAL` | enabled (explicit default-deny) |
| `block_kid_to_local` | `BLOCK-KID-to-LOCAL` | enabled (explicit default-deny) |

## Differences from fw4

- OPNsense is stateful: return traffic is tracked, so the OpenWrt reply rules
  are implied. The accept rules are kept one-to-one for auditability.
- `limit: 1000/sec` has no equivalent on the filter-rule module. OPNsense's
  stateful engine and the WAN input scope provide the same practical limit;
  the knob is documented rather than silently dropped.
- ICMPv6 control is allowed as a protocol on the WAN. The module's
  `icmp_type` list is IPv4-oriented, so the control/MLD rules do not narrow
  the type list; MLD is scoped by `fe80::/10`.
- The built-in captive portal listens on 8000/8001. The openNDS 2050/2080
  rules are documented: 2050 maps to the portal, 2080 (FAS) has no
  equivalent and is disabled.
- AdGuard Home has no UI: `LAN-Allow-AGH-UI` is disabled. Unbound DNSBL has no
  per-query UI.
- The external_proxy UI is on the VM, not the router: `LAN-Allow-external_proxy-UI` is disabled
  by default and targets `EXTERNAL_PROXY_HOST:9527` when enabled.

## NAT

Outbound NAT is one rule per VLAN with `target: wanip`; the example covers
lan, kid, guest, prod, dev, iot, dmz, egress and the external_proxy transit. The
egress rule masquerades the proxy VM's own address; forwarded client traffic
keeps its source and is matched by the per-VLAN rules. The 6881 forward:

```yaml
port_forwards:
  - description: QBT-BT
    interface: [wan]
    protocol: TCP/UDP
    destination_port: bt          # 6881
    target: QBT                   # the real QBT host in the gitignored plan
    local_port: "21008"           # qBittorrent's listen port
    associated_rule: pass
    nat_reflection: disable
```

`nat_reflection: disable` because the current policy does not require
hairpin access; change it to `purenat` if a LAN client must reach the public
address.

## Policy routing

`EXTERNAL_PROXY-Policy-Route` is a floating rule (`interface: []`) with
`source_net: EXTERNAL_PROXY_SRC_nets`, `destination_invert: true`,
`destination_net: EXTERNAL_PROXY_EXCLUDE_nets`, `gateway: external_proxy`. Local destinations
never enter the proxy. `EXTERNAL_PROXY-Bypass-Transit` is a pass rule on the transit
interface with no gateway, so external_proxy's egress is never sent back to external_proxy.

`network.external_proxy.enabled: false` removes the gateway and both rules and restores
the direct path. The VM is managed separately; do not add external_proxy/dae here.

## Validation

- `playbooks/validate_knobs.yml` rejects duplicate descriptions, unknown
  aliases/ports, unknown interfaces and a wrong `expected_rule_count`; it
  also asserts the named exceptions.
- The `firewall` role reads back the live rule set and asserts at least the
  expected count plus every required description.
- The port-forward task compares the existing d_nat rule before writing and
  is a no-op on a converged host.
