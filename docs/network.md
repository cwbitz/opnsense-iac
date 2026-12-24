# Network and VLANs

The `network` role creates the **tagged** VLAN devices through the API,
resolves the physical NICs by MAC, assigns the declared logical interfaces
(`lan`/`opt1`…`opt8`) with their descriptions and static IPv4 addresses,
creates or updates the PPPoE WAN interface from the vault credentials, and
applies the declared per-interface IPv6 tracking and static transit address
over SSH, then asserts the live result and creates the XPROXY transit gateway.
VLAN 10 is the native/untagged management VLAN, so the physical trunk NIC is
assigned directly to `lan`; the role does not create a `vlan0.10` device. The
management address is on VLAN 10. The installer's LAN IPv6/track-WAN choices
are not trusted: the role writes `idassoc6` tracking on every declared
IPv6 interface and removes IPv6 from interfaces declared `ipv6: false`.

## VLAN plan

Documentation uses TEST-NET / benchmark addresses. The real plan is in the
gitignored `inventory/host_vars/<host>/main.yml`.

| VLAN | Role | Example gateway | IPv6 |
| --- | --- | --- | --- |
| 10 | `lan` — management, **native/untagged** | `192.0.2.1/24` | `2001:db8:10::/64` (`track6_prefix_id: 0`) |
| 20 | `kid` (tagged) | `198.51.100.1/24` | `2001:db8:20::/64` (`track6_prefix_id: 1`) |
| 30 | `guest` — captive portal (tagged) | `203.0.113.1/24` | IPv4 only (portal bypass) |
| 40 | `prod` — servers (tagged) | `198.18.40.1/24` | `2001:db8:40::/64` (`track6_prefix_id: 2`) |
| 50 | `dev` (tagged) | `198.18.50.1/24` | `2001:db8:50::/64` (`track6_prefix_id: 3`) |
| 60 | `iot` (tagged) | `198.18.60.1/24` | `2001:db8:60::/64` (`track6_prefix_id: 4`) |
| 70 | `dmz` — downloaders (tagged) | `198.18.70.1/24` | `2001:db8:70::/64` (`track6_prefix_id: 5`) |
| 254 | `xproxy` — transit (tagged) | `198.18.254.1/24` | `2001:db8:254::/64` static transit |
| 255 | `egress` — proxy VM egress (tagged) | `198.18.255.1/24` | `2001:db8:255::/64` (`track6_prefix_id: 7`) |

Every interface with `ipv6: true` must declare a unique integer
`track6_prefix_id` (0..65535); `guest` and `xproxy` are IPv4/static and carry
no prefix id. VLAN 1 is never used (switch default). VLAN 999 is reserved for
the switch-side parking PVID and must not be a business VLAN; the validator
rejects it.

## NIC identification

The WAN and trunk NICs are **not** hard-coded as `igc0`/`igc1`. The role reads
`Interfaces → Overview` through the API and matches the NIC MAC against:

```yaml
interfaces:
  devices:
    wan_mac: "02:00:00:00:00:01"
    trunk_mac: "02:00:00:00:00:02"
```

An explicit `interfaces.devices.wan_device` / `trunk_device` is an escape hatch
for a NIC with no readable MAC. When neither resolves, the run fails with an
actionable message.

## Interface plan

The API can create VLAN devices but cannot assign `lan`/`optN` or set an
interface address. The `network` role applies the interface plan over SSH by
comparing and writing `config.xml`, then reconfiguring only the changed
interfaces and reading the API overview back:

1. `lan` (the declared `native` interface) is bound to the resolved physical
   trunk NIC; each tagged interface is bound to the VLAN device matching its
   `vlan` tag on the trunk NIC, with identifier
   `interfaces.assignments.<name>.interface_id` (for example `opt1`…`opt8`) and
   description `VLAN<id> <name>`.
2. Each declared static IPv4 CIDR becomes `ipaddr`/`subnet` on that interface.
3. Each `ipv6: true` interface gets `ipaddrv6=idassoc6`, `subnetv6=64`,
   `track6-interface=wan` and its declared `track6-prefix-id`; `ipv6: false`
   interfaces get IPv6 removed; the xproxy transit gets the static
   `interfaces.xproxy.transit.ipv6`.
4. The PPPoE entry is created from the resolved WAN NIC, `wan` is bound to
   `pppoe0`, and the vault credentials, MTU and DHCPv6 mode are applied.
5. The plan refuses to reassign a device that is already bound to a different
   logical interface, so a wrong declaration fails instead of stealing the
   management path.

Keep RA stateless on every tracked interface and stateful DHCPv6 disabled (see
below). Because `idassoc6` does not auto-start radvd, the `network` role
creates one manual Radvd entry per tracked interface (`mode: stateless`, DNS
advertisements enabled). The role asserts the assignments and addresses after
the reconfigure; the console bootstrap is only the initial root password/SSH
enablement for deploy's `iac` bootstrap.

## PPPoE and MTU

- The `network` role writes the PPPoE entry and WAN binding, the logical
  interface assignments/descriptions/static IPv4, and every declared
  interface's `idassoc6`/`track6-*` or static IPv6 fields, in `config.xml` over
  SSH because the REST API has no PPPoE or per-interface address endpoint. It
  compares the stored values, reconfigures only changed interfaces, and reads
  the API overview afterward.
- `interfaces.wan.mtu` sets the PPPoE MTU (1492). `interfaces.wan.mss` sets the TCP
  MSS clamp (1452) on the `wan` interface; OPNsense stores the MTU-equivalent
  value (`mss + 40`) and renders the IPv4/IPv6 scrub clamp. The PPPoE link
  keeps OPNsense's default `tcpmssfix` enabled.
- `interfaces.wan.pd_len` is the delegated IPv6 prefix length in bits (60 in the
  example). OPNsense stores the per-interface SLA length as
  `dhcp6-ia-pd-len = 64 - pd_len` (4 for a `/60`); the role writes the raw
  value when IPv6 is enabled so the tracked VLANs receive their `/64`s.
- The 44-byte PPPoE/VLAN overhead is a fixed property of the link; dummynet
  has no per-packet overhead knob, so the shaper does not carry an overhead
  field.
- The WAN interface is `wan` (logical). The shaper and firewall reference the
  logical interface, not the physical `igcN`.

## IPv6

- DHCPv6-PD with a `/60` (`interfaces.wan.pd_len: 60`), tracked on every VLAN
  except `guest`, which stays IPv4-only so the captive portal cannot be
  bypassed over IPv6. Tracked
  interfaces use OPNsense's modern **Identity Association** (`idassoc6`) mode
  rather than the legacy `track6` mode.
- Router advertisements and SLAAC are enabled per VLAN; stateful DHCPv6 is
  not configured (Dnsmasq ranges are IPv4 only). `../openwrt-iac` sets
  `dhcpv6 disabled` everywhere; IPv6 addressing is RA/SLAAC plus the tracked
  DHCPv6-PD prefix. The `network` role derives the live /64 of each assigned
  interface from the API for the checks. The firewall `LOCAL_v6nets` group nests OPNsense's interface-tracking
  `__<interface_id>_network` tables (refreshed from the live interfaces every
  minute) with the static `LOCAL_SCOPE_v6nets`, and IPv6 rule sources use the
  interface key; an ISP prefix rotation therefore needs no deployment.
- The WAN input rules allow ICMPv6 control, MLD and DHCPv6 client traffic.
- `interfaces.checks.require_ipv6` fails the run when the WAN has no IPv6
  address, so a silently broken PD does not pass validation.

### IPv6 follows the policy path

The client VLANs are dual-stack exactly like the `openwrt-iac` router they
replace: `lan/kid/prod/dev/iot/dmz` carry a tracked `/64` and are listed in
`policy_routing.sources6`, so their internet-bound IPv6 is policy-routed to
xproxy like IPv4. `guest` stays IPv4-only for the portal, and the transit
and egress VLANs are never policy sources; guest public IPv4 TCP/UDP traffic
uses the direct-WAN rule instead. The IPv6 policy rule is a VLAN's only
IPv6 internet path: there are no `*-to-WAN-IPv6` rules.

The transit leg is a ULA between the router and the VM. The transit interface
holds the static `interfaces.xproxy.transit.ipv6` (`2001:db8:254::1/64` in the
real plan) and the VM the peer `2001:db8:254::2`; the VM's egress NIC takes a global
address from the RA on the egress VLAN, so proxied traffic leaves through the
proxy's own egress. `network` asserts the static transit address because a
tracked prefix would put `2001:db8:254::2` off-link; the role writes the
per-interface settings over SSH because the REST API has no address endpoint.

When the VM has no IPv6 path, set `policy_routing.sources6: []`. The `firewall`
role then rejects the internet-bound IPv6 of every policy-routed VLAN
(`XPROXY-No-IPv6-<VLAN>`, see [firewall.md](firewall.md)), so an AAAA
answer fails in one RTT instead of leaving the policy path. This matters because
a dual-stack client connects over IPv6 first: a path that only loses packets
mid-handshake keeps the TCP connection alive while TLS retransmits for seconds,
so the browser waits instead of falling back to the healthy IPv4 path.

### IPv4 preference for package, blocklist and firmware-feed downloads

OPNsense's raw `<system><prefer_ipv4>` field makes
`system_resolvconf_generate()` run `/etc/rc.d/ip6addrctl prefer_ipv4` instead
of `prefer_ipv6`, changing FreeBSD's RFC 6724 address-selection policy so
`getaddrinfo()` prefers IPv4. The `system` role manages the raw field through
`system.prefer_ipv4` (default `false`) over SSH and reloads the system
resolver (`configctl dns reload`) when it changes.

Use it when this router's IPv6 path stalls or loses packets to a destination:
`firmware feed` runs FreeBSD `fetch`, which otherwise selects the AAAA answer
first and can exceed the Lobby Announcements widget's 5-second AJAX timeout.
`system.pkg.ip_version: 4` remains the per-application control for `pkg`.
Prefer fixing the IPv6 path when possible; the global preference changes
address selection for every router-originated connection, not routing or
forwarding for clients.

## xproxy transit

```yaml
interfaces:
  xproxy:
    enable: true
    transit:
      ipv6: 2001:db8:254::1/64
      interface_id: opt7
      peer_address: 198.18.254.2
      peer_address6: 2001:db8:254::2
    gateway:
      name: XPROXY
      name6: XPROXY_V6
      group: XPROXY_FAILOVER
      group6: XPROXY_V6_FAILOVER
      backup: WAN_PPPOE
      backup6: WAN_DHCP6
      monitor: true
      monitor_ip: 198.18.254.2
      monitor_ip6: 2001:db8:254::2
    policy_routing:
      sources: [lan, kid, dev, iot, prod, dmz]
      sources6: [lan, kid, dev, iot, prod, dmz]
      exclude_networks: [lan, kid, guest, prod, dev, iot, dmz, xproxy, egress, 198.19.0.0/16]
```

- OPNsense is `198.18.254.1/24`; the VM is `198.18.254.2/24` on the same VLAN. The
  IPv6 side repeats the layout on a ULA between router and VM.
- The `XPROXY`/`XPROXY_V6` gateways are not default gateway candidates.
  `network` also creates the `XPROXY_FAILOVER`/`XPROXY_V6_FAILOVER` gateway
  groups with `WAN_PPPOE`/`WAN_DHCP6` as backup; dpinger failover selects the
  backup automatically when the primary is down.
- `firewall` creates the floating policy rules with
  `gateway: XPROXY_FAILOVER` (IPv4) and `gateway: XPROXY_V6_FAILOVER` (IPv6)
  for the source VLANs, excluding every local
  destination and every CIDR listed in
  `interfaces.xproxy.policy_routing.exclude_networks`. When NetBird is enabled,
  `vpn.netbird.overlay_network` is added to that exclusion set automatically and
  removed together with its alias when NetBird is disabled. The IPv4 exclusion group also nests
  `LOCAL_SCOPE_v4nets` (`224.0.0.0/4`, `255.255.255.255/32`) so multicast and
  broadcast stay local (for example mDNS to the repeater). Guest is not routed
  to xproxy; its public IPv4 TCP/UDP traffic goes directly to WAN with IPv6
  disabled and local destinations rejected.
- The IPv6 rule is per source VLAN and matches the inbound interface, not a source
  network: it keeps working when the delegated prefix rotates. The destination
  exclusion (`LOCAL_v6nets`) wraps the interface-tracking tables, so it follows
  a rotated prefix without a deployment.
- A transit allow rule, the `XPROXY-Bypass-Transit` rule and the
  `XPROXY-Bypass-Host`/`-QBT` floating rules keep the VM's own traffic
  off the policy path. The VM's forwarded traffic leaves through the dedicated
  `egress` VLAN 255, which is not a policy source; `prod` and `dmz` can
  therefore be policy sources without looping the VM; `guest` is excluded from
  policy routing and uses the direct-WAN path.
- The VM itself is out of scope; see [xproxy-transit.md](xproxy-transit.md) and
  [service-map.md](service-map.md).

## Address changes

The role never rewrites `ansible_host`, resets the connection or edits
`known_hosts`. If `interfaces.assignments.lan.ipv4` moves away from the inventory
address:

1. update `ansible_host` in the gitignored `inventory/hosts.yml`;
2. add a route to the new subnet on the control node;
3. re-run. The API connection is keyed by address, not SSH host keys.

## Validation

The `network` role applies and then asserts:

- both physical NICs resolve;
- every enabled logical interface is assigned with its declared description;
- every declared IPv4 CIDR is present on the interface;
- the WAN has IPv4 and (when enabled) an IPv6 address.

The console-side checks are in `scripts/console_preflight.sh`; the API
preflight is `playbooks/preflight.yml`.
