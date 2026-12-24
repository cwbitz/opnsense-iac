# xproxy transit and policy routing

This is the OPNsense side of a proxy host that runs on a separate system and is
managed outside this repository. This project only creates the transit
interface, the gateway and the policy-routing rules.

Documentation uses TEST-NET / benchmark addresses. The real plan is in the
gitignored `inventory/host_vars/<host>/main.yml`.

## Topology

```
client VLANs (lan/kid/dev/iot/prod/dmz)
        │  IPv4 and IPv6
        ▼
OPNsense  ── xproxy (VLAN 254, 198.18.254.1/24, 2001:db8:254::1/64)
        │        └── proxy host (198.18.254.2, 2001:db8:254::2)
        │              ├─ management NIC (prod)
        │              └─ egress NIC (VLAN 255, 198.18.255.2) → WAN
        └─ default gateway / WAN
```

- The transit subnet exists only between OPNsense and the proxy host.
- The proxy host's management address is on a local VLAN; its forwarding egress
  is the dedicated **egress** VLAN 255, which is not a policy source.
- IPv6 uses the same transit: a ULA subnet between the router and the VM, its own
  gateway, and its own policy rule. The VM proxies both families, so an AAAA answer
  never leaves the policy path.
- While the VM proxies IPv4 only (`policy_routing.sources6: []`), the source
  VLANs have no IPv6 internet path: the `firewall` role rejects their
  internet-bound IPv6 (`XPROXY-No-IPv6-<VLAN>`), so a dual-stack site
  fails over to IPv4 in one RTT instead of stalling on the ISP's direct IPv6
  route. See [network.md](network.md#ipv6-follows-the-policy-path).
- `guest` is not policy-routed: it uses the direct-WAN rule
  `GUEST-to-WAN-TCP-UDP`, has IPv6 disabled, and rejects traffic to other
  local VLANs (including their DNS servers).
- `prod` and `dmz` are policy-routed. The VM's own management source and qbt are
  bypassed by floating rules so neither loops back into the proxy.
- The proxy can run direct-only while the policy path is validated; upstream
  nodes and subscriptions are the proxy host's concern.

## Prerequisites

- The switch port to the router is a trunk carrying VLAN 254 and VLAN 255.
- The proxy host has a transit interface (VLAN 254), a management interface and
  an egress interface (VLAN 255). The egress interface is required for a
  transparent proxy that preserves the client source address.
- The proxy host is running and its proxy service is active.
- Console access to OPNsense while changing interfaces or floating rules.
- A configuration backup (`make backup`).

## Step 1 — VLAN and interface

The `network` role creates the VLAN devices, applies the interface plan over
SSH, and creates the `XPROXY` gateway:

1. **VLAN 254 / VLAN 255 devices**: created through the API on the resolved
   trunk NIC, descriptions `VLAN254 xproxy` and `VLAN255 egress`.
2. **Logical interfaces**: bound to
   `interfaces.assignments.xproxy.interface_id` (for example `opt7`) and
   `interfaces.assignments.egress.interface_id` (for example `opt8`), enabled,
   with static IPv4 `198.18.254.1/24` and `198.18.255.1/24` and no gateway.
3. **IPv6**: xproxy gets static `interfaces.xproxy.transit.ipv6` (no gateway; the
   firewall alias tracks the interface address); egress gets Identity
   Association (`idassoc6`) with RA stateless so the VM's egress NIC takes an
   address from the router. The transit is private by design and does not carry
   the WAN block-private/block-bogon flags.

The `network` role asserts the assignments and addresses after the reconfigure.

## Step 2 — Gateway and failover group

`oxlorg.opnsense.gateway` creates two gateways and the routing gateway-group
API creates one failover group per family, driven by
`interfaces.xproxy.gateway`:

| Field | IPv4 | IPv6 |
| --- | --- | --- |
| Gateway name | `gateway.name` (`XPROXY`) | `gateway.name6` (`XPROXY_V6`) |
| Failover group | `gateway.group` (`XPROXY_FAILOVER`) | `gateway.group6` (`XPROXY_V6_FAILOVER`) |
| Backup member | `gateway.backup` (`WAN_PPPOE`) | `gateway.backup6` (`WAN_DHCP6`) |
| Interface | `interfaces.xproxy.transit.interface_id` | same |
| Address family | IPv4 | IPv6 |
| IP address | `transit.peer_address` | `transit.peer_address6` |
| Default gateway | off | off |
| Priority | `255` | `255` |
| Monitoring | on by default; set `gateway.monitor: false` if the VM does not answer ICMP | `gateway.monitor_ip6` |

The primary is the only member that carries proxied traffic while it is up.
The group uses the `down` trigger: dpinger marks `XPROXY` down and the routing
group moves to `WAN_PPPOE` without an Ansible run. The same applies to
`XPROXY_V6` and `WAN_DHCP6` when IPv6 policy routing is enabled. With
`monitor: false` the primary is treated as always up, so the group does not
fail over; keep monitoring enabled for automatic failover.

The IPv6 gateway and group are created only when `interfaces.ipv6.enable` is
true and `policy_routing.sources6` is non-empty. With `sources6` empty the
source VLANs keep IPv4 only; `firewall` rejects their internet-bound IPv6 so
an AAAA answer cannot leak around the policy path (see Step 4).

## Step 3 — Destination exclusion

`firewall` derives `XPROXY_EXCLUDE_nets` from
`interfaces.xproxy.policy_routing.exclude_networks`: every local VLAN, the transit
and egress networks, and any declared IPv4 CIDR such as the NetBird overlay.
The rules use it **inverted**, so private destinations never go to xproxy.
IPv6 uses `LOCAL_v6nets` instead — the live per-VLAN /64s plus `fe80::/10`,
`ff00::/8` and `fc00::/7` — because the fw4 mark rule also keeps the private
scopes off the proxy path. Both follow the live interface addresses, so a
rotated prefix does not go stale.

## Step 4 — Floating rule

`firewall` creates `XPROXY-Policy-Route`:

| Field | Value |
| --- | --- |
| Action | Pass |
| Quick | on |
| Interface | floating (`[]`) |
| Direction | in |
| TCP/IP version | IPv4 |
| Protocol | TCP/UDP |
| Source | `XPROXY_SRC_nets` (`policy_routing.sources`) |
| Destination / Invert | **on** |
| Destination | `XPROXY_EXCLUDE_nets` |
| Gateway | `XPROXY_FAILOVER` (`gateway.group`) |
| Description | `XPROXY-Policy-Route` |

IPv6 gets one rule per source VLAN instead of a floating rule:
`XPROXY-Policy-Route-v6-<VLAN>`, pinned to that VLAN's `interface_id`,
`inet6`, destination `LOCAL_v6nets` inverted, gateway `XPROXY_V6_FAILOVER`
(`gateway.group6`).
Matching on the inbound interface keeps the rule working when the ISP rotates the
delegated prefix; the exclusion alias tracks the interface prefixes, so it does
not go stale. The rule is also the VLAN's IPv6 internet access rule: no other rule
passes `inet6` traffic from these VLANs.

Do **not** add the rule on WAN or on the transit/egress interfaces. The VM's own
management traffic and the forwarded BT port are kept off the policy path by two
floating bypass rules that are evaluated first:

| Description | Source | Sequence |
| --- | --- | --- |
| `XPROXY-Bypass-Host` | `XPROXY_HOST` (the proxy host's management address) | 490 |
| `XPROXY-Bypass-QBT` | `QBT` (the forwarded BT host) | 491 |

The policy route itself is sequence 500. A source alias cannot subtract a host,
so the bypass rules are the OPNsense equivalent of the OpenWrt `exclude_sources`
list.

## High availability layers

Three independent runtime mechanisms cover a proxy host outage:

1. **Routing failover** — dpinger probes both `XPROXY`/`XPROXY_V6`; the gateway
   groups `XPROXY_FAILOVER`/`XPROXY_V6_FAILOVER` keep the policy rules on the
   backup WAN gateway when the primary is down. This is a fail-open path:
   clients still reach the internet, directly through WAN, without the proxy
   (so the proxy-only IP/geography is not preserved during the outage).
2. **DNS fallback** — the catch-all Unbound forwarder
   (`services.unbound.dots.dot` domain `""`, port `53535`) has `forward_first: true`.
   Unbound tries the proxy-side resolver first and falls back to direct
   recursion when that forwarder fails. Local DHCP/`internal`, reverse and
   NetBird forward zones remain separate and keep their own targets. A failed
   forwarded query waits for the forward timeout before direct recursion
   answers.
3. **Monitoring** — Monit runs `gateway_alert` (`/usr/local/opnsense/scripts/
   monit/gateway_alert.php`) on every interval when the xproxy slice is
   enabled. The custom program exits non-zero when a group member is down or a
   group has no usable member; the `GatewayAlertNotify` test runs
   `monit-ntfy.sh` (or raises an alert when ntfy is disabled), which posts to
   the configured `ntfy` topic.

Ansible only writes these settings. Once deployed, dpinger, the routing
gateway groups, Unbound and Monit apply failover, DNS fallback and alerts
continuously at runtime; no Ansible execution is required for an outage.

## Step 5 — Allow transit traffic

`firewall` creates `XPROXY-Bypass-Transit` on the transit interface: source
`XPROXY_net`, destination any, no gateway, pass, quick. This keeps the VM's
egress on the direct path if it returns through the transit interface. The IPv6
twin `XPROXY-Bypass-Transit-v6` matches the transit interface network (`interfaces.xproxy.transit.interface_id`).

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
configctl interface gateways status
/usr/local/opnsense/scripts/routes/gateways.php -g
pfctl -sr | grep -i xproxy
pfctl -sr | grep -i egress
grep -n forward-first /var/unbound/etc/dot.conf
sudo -n /usr/local/bin/monit -c /usr/local/etc/monitrc summary
```

From a client on a proxied VLAN:

```sh
traceroute -n 203.0.113.10
```

The first hop after the client gateway should be `198.18.254.2` for public
destinations (and `2001:db8:254::2` for public IPv6 destinations); private
destinations and the VM management address must stay direct. From a dual-stack
client, `curl -6 https://www.cloudflare.com/cdn-cgi/trace` must report a foreign
`loc=`, not the domestic ISP. With `sources6` empty the same command must fail
immediately (rejected, not time out) and plain `curl` must use IPv4.

To verify failover, make the proxy host unreachable (for example stop its
proxy service or transit address) and watch runtime state without deploying:

```sh
configctl interface gateways status
/usr/local/opnsense/scripts/routes/gateways.php -g
drill @127.0.0.1 example.com A
```

`XPROXY` goes down while `XPROXY_FAILOVER` keeps `WAN_PPPOE` as the active
member; a proxied VLAN reaches public IPv4/IPv6 through WAN immediately, and
Unbound returns a public answer through `forward_first` fallback after the
forward timeout. `/usr/local/opnsense/scripts/monit/gateway_alert.php` exits 1
and Monit records/notifies the `gateway_alert` failure. Restoring the proxy
returns the group to `XPROXY` automatically.

The destination exclusion tracks the interface prefixes through OPNsense's
interface aliases, so a rotated prefix is picked up without a deployment. On the
proxy host, use the proxy service's own logs and status command; it is managed
outside this repository.

## Step 7 — Rollback

1. Set `interfaces.xproxy.enable: false` and re-run the `network` and `firewall`
   slices, or disable `XPROXY-Policy-Route` in the GUI.
2. Traffic falls back to the default gateway immediately. A second run removes
   the failover groups and transit gateways after the firewall has dropped the
   rules that reference them.
3. If the transit interface is suspect, disable the `xproxy` interface.
4. Leave the proxy host running; it is not in the path once the rule is disabled.

## Ansible mapping

| Step | Module |
| --- | --- |
| VLAN 254 / VLAN 255 | `oxlorg.opnsense.interface_vlan` |
| Gateway | `oxlorg.opnsense.gateway` |
| Failover gateway group | `oxlorg.opnsense.raw` (`routing/group_settings`) |
| Unbound forward fallback | `oxlorg.opnsense.raw` (`unbound/settings/setForward`) |
| `XPROXY_SRC_nets` / `XPROXY_EXCLUDE_nets` | `oxlorg.opnsense.alias_multi` |
| Policy route, host/QBT bypass and transit bypass | `oxlorg.opnsense.rule` |
| Egress WAN access and NAT | `oxlorg.opnsense.rule` / `oxlorg.opnsense.nat_source` |
| Reload | `oxlorg.opnsense.reload` |

Logical interface assignment, the static IPv4 and the IPv6 settings are
applied by the `network` role over SSH because the REST API has no endpoints
for them; the role asserts them after reconfiguring the changed interfaces.
