# external_proxy transit and policy routing

This is the OPNsense side of the `honk-prod-1` bypass proxy. The VM is owned
by `proxmox-iac` and runs separately (Debian 13, kernel 6.12); this project
only creates the transit interface, the gateway and the policy-routing rules.

Documentation uses TEST-NET / benchmark addresses. The real plan is in the
gitignored `inventory/host_vars/<host>/main.yml`.

## Topology

```
client VLANs (lan/kid/dev/iot/prod/dmz)
        │  IPv4 and IPv6
        ▼
OPNsense  ── EXTERNAL_PROXY_TRANSIT (VLAN 254, 198.18.254.1/24, 2001:db8:254::1/64)
        │        └── external_proxy VM (198.18.254.2, 2001:db8:254::2)
        │              ├─ prod NIC (management, 198.18.40.2)
        │              └─ egress NIC (VLAN 255, 198.18.255.2) → WAN
        └─ default gateway / WAN
```

- The transit subnet exists only between OPNsense and the VM.
- The VM's management address is on the **prod** VLAN; its forwarding egress is
  the dedicated **egress** VLAN 255, which is not a policy source.
- IPv6 uses the same transit: a ULA subnet between the router and the VM, its own
  gateway, and its own policy rule. The VM proxies both families, so an AAAA answer
  never leaves the policy path.
- `guest` is not policy-routed: the captive portal owns it.
- `prod` and `dmz` are policy-routed. The VM's own management source and qbt are
  bypassed by floating rules so neither loops back into the proxy.
- external_proxy can run direct-only while the policy path is validated; proxy nodes and
  subscriptions are the VM's concern.

## Prerequisites

- The switch port to the router is a trunk carrying VLAN 254 and VLAN 255.
- The VM has a transit NIC (VLAN 254), a management NIC (prod) and an egress NIC
  (VLAN 255). The egress NIC is required for a transparent proxy that preserves
  the client source address.
- The VM is running and its proxy service is active.
- Console access to OPNsense while changing interfaces or floating rules.
- A configuration backup (`make backup`).

## Step 1 — VLAN and interface

The `network` role creates the VLAN device and the `external_proxy` gateway. The
console/bootstrap part is:

1. **Interfaces → Devices → VLAN → Add**
   - Parent: the trunk NIC (resolved by MAC by the role).
   - VLAN tag: `254`.
   - Description: `VLAN 254 external_proxy`.
2. **Interfaces → Assignments**
   - Assign the new `vlan0.254` device; use the `interface_id` declared under
     `network.interfaces.external_proxy.interface_id` (for example `opt7`).
   - Enable it.
3. **Interfaces → [EXTERNAL_PROXY_TRANSIT]**
   - IPv4: **Static IPv4**, `198.18.254.1/24`.
   - Gateway: **none** (the transit has no default route).
   - IPv6: **Static IPv6**, `2001:db8:254::1/64`, no gateway. The plan carries the
     same prefix in `network.ipv6.subnets.external_proxy`; the DHCP slice never
     hands it out because the transit is not a client VLAN.
   - Clear "Block private networks" and "Block bogon networks" on this
     interface (the transit is private by design).

4. **VLAN 255 egress**
   - Create `VLAN 255 egress` on the trunk and assign it to
     `network.interfaces.egress.interface_id` (for example `opt8`).
   - IPv4: **Static IPv4**, `198.18.255.1/24`, no gateway.
   - IPv6: **Track Interface** on WAN, RA assisted/stateless; the VM's egress
     NIC gets its address from the router.
   - Clear "Block private networks" and "Block bogon networks" on this
     interface.

The `network` role asserts the assignments and addresses on the next run.

## Step 2 — Gateway

`oxlorg.opnsense.gateway` creates two gateways, driven by
`network.external_proxy.gateway`:

| Field | IPv4 gateway | IPv6 gateway |
| --- | --- | --- |
| Name | `gateway.name` (`external_proxy`) | `gateway.name6` (`external_proxy_v6`) |
| Interface | `network.external_proxy.transit.interface_id` | same |
| Address family | IPv4 | IPv6 |
| IP address | `transit.peer_address` | `transit.peer_address6` |
| Default gateway | off | off |
| Priority | `255` | `255` |
| Monitoring | on by default; set `gateway.monitor: false` if the VM does not answer ICMP | `gateway.monitor_ip6` |

The IPv6 gateway is created only when `network.ipv6.enabled` is true and
`policy_routing.sources6` is non-empty.

## Step 3 — Destination exclusion

`firewall` derives `EXTERNAL_PROXY_EXCLUDE_nets` (`EXTERNAL_PROXY_EXCLUDE_v6nets`
for IPv6) from `network.external_proxy.policy_routing.exclude_networks`: every
local VLAN plus the transit and egress networks. The rules use them **inverted**,
so private destinations never go to external_proxy. The IPv6 aliases come from
the live interface /64s.

## Step 4 — Floating rule

`firewall` creates `EXTERNAL_PROXY-Policy-Route`:

| Field | Value |
| --- | --- |
| Action | Pass |
| Quick | on |
| Interface | floating (`[]`) |
| Direction | in |
| TCP/IP version | IPv4 |
| Protocol | any |
| Source | `EXTERNAL_PROXY_SRC_nets` (`policy_routing.sources`) |
| Destination / Invert | **on** |
| Destination | `EXTERNAL_PROXY_EXCLUDE_nets` |
| Gateway | `external_proxy` |
| Description | `EXTERNAL_PROXY-Policy-Route` |

IPv6 gets one rule per source VLAN instead of a floating rule:
`EXTERNAL_PROXY-Policy-Route-v6-<VLAN>`, pinned to that VLAN's `interface_id`,
`inet6`, destination `EXTERNAL_PROXY_EXCLUDE_v6nets` inverted, gateway
`external_proxy_v6`. Matching on the inbound interface keeps the rule working
when the ISP rotates the delegated prefix — a source-network alias would go
stale with `network.ipv6.subnets` and silently match nothing, leaving IPv6 on
the direct path. The rule is also the VLAN's IPv6 internet access rule: no other
rule passes `inet6` traffic from these VLANs.

Do **not** add the rule on WAN or on the transit/egress interfaces. The VM's own
management traffic and the forwarded BT port are kept off the policy path by two
floating bypass rules that are evaluated first:

| Description | Source | Sequence |
| --- | --- | --- |
| `EXTERNAL_PROXY-Bypass-Host` | `EXTERNAL_PROXY_HOST` (the VM's prod address) | 490 |
| `EXTERNAL_PROXY-Bypass-QBT` | `QBT` (the forwarded BT host) | 491 |

The policy route itself is sequence 500. A source alias cannot subtract a host,
so the bypass rules are the OPNsense equivalent of the OpenWrt `exclude_sources`
list.

## Step 5 — Allow transit traffic

`firewall` creates `EXTERNAL_PROXY-Bypass-Transit` on the transit interface: source
`EXTERNAL_PROXY_net`, destination any, no gateway, pass, quick. This keeps the VM's
egress on the direct path if it returns through the transit interface. The IPv6
twin `EXTERNAL_PROXY-Bypass-Transit-v6` matches `EXTERNAL_PROXY_v6net`.

The `egress` interface gets `EGRESS-to-WAN` (source `LOCAL_nets`, destination any)
and `EGRESS-Allow-ICMPv6`; `NAT-EGRESS` masquerades the VM's own egress address.
Forwarded client traffic keeps its source and is NATed by the existing per-VLAN
outbound rules.

## Step 6 — Verify

From OPNsense:

```sh
ping -c3 198.18.254.2
ping -c3 198.18.255.2
ping6 -c3 2001:db8:254::2
netstat -rn | grep 198.18.254
netstat -rn | grep 198.18.255
netstat -rn -f inet6 | grep 2001:db8:254
pfctl -sr | grep -i external_proxy
pfctl -sr | grep -i egress
```

From a client on a proxied VLAN:

```sh
traceroute -n 203.0.113.10
```

The first hop after the client gateway should be `198.18.254.2` for public
destinations (and `2001:db8:254::2` for public IPv6 destinations); private
destinations and the VM management address must stay direct. From a dual-stack
client, `curl -6 https://www.cloudflare.com/cdn-cgi/trace` must report a foreign
`loc=`, not the domestic ISP.

The destination exclusion still follows `network.ipv6.subnets`, so that map
should carry the live /64s once an inter-VLAN IPv6 rule exists; until then a
stale map cannot divert local traffic, because no rule passes it. On the VM, use the proxy service's own logs and status command (the
VM is managed by `proxmox-iac`, not here).

## Step 7 — Rollback

1. Set `network.external_proxy.enabled: false` and re-run the `network` and `firewall`
   slices, or disable `EXTERNAL_PROXY-Policy-Route` in the GUI.
2. Traffic falls back to the default gateway immediately.
3. If the transit interface is suspect, disable `EXTERNAL_PROXY_TRANSIT`.
4. Leave the VM running; it is not in the path once the rule is disabled.

## Ansible mapping

| Step | Module |
| --- | --- |
| VLAN 254 / VLAN 255 | `oxlorg.opnsense.interface_vlan` |
| Gateway | `oxlorg.opnsense.gateway` |
| `EXTERNAL_PROXY_SRC_nets` / `EXTERNAL_PROXY_EXCLUDE_nets` | `oxlorg.opnsense.alias_multi` |
| Policy route, host/QBT bypass and transit bypass | `oxlorg.opnsense.rule` |
| Egress WAN access and NAT | `oxlorg.opnsense.rule` / `oxlorg.opnsense.nat_source` |
| Reload | `oxlorg.opnsense.reload` |

Logical interface assignment and the static IPv4 are console bootstrap: the
stable collection has no endpoint for them. The `network` role asserts them
instead of pretending to set them.
