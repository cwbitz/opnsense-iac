# Network and VLANs

The `network` role creates the **tagged** VLAN devices, resolves the physical
NICs by MAC, creates or updates the PPPoE WAN interface from the vault
credentials over SSH, asserts the console-assigned logical interfaces and
addresses, and creates the XPROXY transit gateway. VLAN 10 is the native/untagged
management VLAN, so the physical trunk NIC is assigned directly to `lan`; the
role does not create a `vlan0.10` device. The management address is on
VLAN 10.

## VLAN plan

Documentation uses TEST-NET / benchmark addresses. The real plan is in the
gitignored `inventory/host_vars/<host>/main.yml`.

| VLAN | Role | Example gateway | IPv6 |
| --- | --- | --- | --- |
| 10 | `lan` — management, **native/untagged** | `192.0.2.1/24` | `2001:db8:10::/64` |
| 20 | `kid` (tagged) | `198.51.100.1/24` | `2001:db8:20::/64` |
| 30 | `guest` — captive portal (tagged) | `203.0.113.1/24` | IPv4 only (portal bypass) |
| 40 | `prod` — servers (tagged) | `198.18.40.1/24` | `2001:db8:40::/64` |
| 50 | `dev` (tagged) | `198.18.50.1/24` | `2001:db8:50::/64` |
| 60 | `iot` (tagged) | `198.18.60.1/24` | `2001:db8:60::/64` |
| 70 | `dmz` — downloaders (tagged) | `198.18.70.1/24` | `2001:db8:70::/64` |
| 254 | `xproxy` — transit (tagged) | `198.18.254.1/24` | `2001:db8:254::/64` |
| 255 | `egress` — proxy VM egress (tagged) | `198.18.255.1/24` | `2001:db8:255::/64` |

VLAN 1 is never used (switch default). VLAN 999 is reserved for the
switch-side parking PVID and must not be a business VLAN; the validator
rejects it.

## NIC identification

The WAN and trunk NICs are **not** hard-coded as `igc0`/`igc1`. The role reads
`Interfaces → Overview` through the API and matches the NIC MAC against:

```yaml
network:
  devices:
    wan_mac: "02:00:00:00:00:01"
    trunk_mac: "02:00:00:00:00:02"
```

An explicit `network.devices.wan_device` / `trunk_device` is an escape hatch
for a NIC with no readable MAC. When neither resolves, the run fails with an
actionable message.

## Console bootstrap

The API can create VLAN devices but cannot assign `lan`/`optN` or set an
interface address. One-time steps on the console:

1. `Interfaces → Assignments`: assign the physical trunk NIC to `lan` (VLAN
   10 is native/untagged), and assign the tagged VLAN devices created by the
   role to the logical interfaces named by
   `network.interfaces.<name>.interface_id` (including `opt7` for the
   xproxy transit and `opt8` for the proxy egress).
2. `Interfaces → [OPTn] → Description`: set `VLAN<id> <name>` (the text the
   VLAN device already has, for example `VLAN20 kid`). The identifier stays
   `optN`; the description is what the rule list, the logs and `pfctl -sr`
   show next to it.
3. `Interfaces → [LAN]`: set the static IPv4 address and prefix.
4. `Interfaces → [WAN]`: the `network` role creates the `pppoe0` entry from
   the resolved WAN NIC, binds `wan` to it, and applies the vault credentials,
   MTU and DHCPv6 mode. Leave the physical WAN NIC assigned during bootstrap;
   the role switches `wan` to `pppoe0` and reconfigures it only when the
   declaration changes.
5. Select **Identity Association** (`idassoc6`) on each tracked VLAN and the
   egress VLAN, with the WAN as the parent and a unique prefix ID per
   interface (`lan` = 0, `kid` = 1, `prod` = 2, `dev` = 3, `iot` = 4,
   `dmz` = 5, `egress` = 7 in the example plan). The xproxy transit is
   `Static IPv6` = the declared transit ULA and uses no prefix tracking.
6. Keep RA stateless on every tracked interface and stateful DHCPv6 disabled
   (see below). Because `idassoc6` does not auto-start radvd, the `network`
   role creates one manual Radvd entry per tracked interface (`mode: stateless`,
   DNS advertisements enabled).

The role asserts the result on the next run. During the bootstrap set
`network.checks.require_addresses: false` to create the VLANs first; turn it
back to `true` before the firewall slice.

## PPPoE and MTU

- The `network` role writes the `pppoe0` entry and the `wan` binding in
  `config.xml` over SSH because the REST API has no PPPoE endpoint. It reads
  `vault_pppoe_username` and `vault_pppoe_password`, compares the stored
  values, and reconfigures WAN only when something changed.
- `network.wan.mtu` sets the PPPoE MTU (1492). `network.wan.mss` sets the TCP
  MSS clamp (1452) on the `wan` interface; OPNsense stores the MTU-equivalent
  value (`mss + 40`) and renders the IPv4/IPv6 scrub clamp. The PPPoE link
  keeps OPNsense's default `tcpmssfix` enabled.
- The 44-byte PPPoE/VLAN overhead is a fixed property of the link; dummynet
  has no per-packet overhead knob, so the shaper does not carry an overhead
  field.
- The WAN interface is `wan` (logical). The shaper and firewall reference the
  logical interface, not the physical `igcN`.

## IPv6

- DHCPv6-PD with a `/62`, tracked on every VLAN except `guest`, which stays
  IPv4-only so the captive portal cannot be bypassed over IPv6. Tracked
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
- `network.checks.require_ipv6` fails the run when the WAN has no IPv6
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
holds the static `network.xproxy.transit.ipv6` (`2001:db8:254::1/64` in the
real plan) and the VM the peer `2001:db8:254::2`; the VM's egress NIC takes a global
address from the RA on the egress VLAN, so proxied traffic leaves through the
proxy's own egress. `network` asserts the static transit address because a
tracked prefix would put `2001:db8:254::2` off-link; the per-interface address is
console bootstrap and the REST API cannot set it.

When the VM has no IPv6 path, set `policy_routing.sources6: []`. The `firewall`
role then rejects the internet-bound IPv6 of every policy-routed VLAN
(`XPROXY-No-IPv6-<VLAN>`, see [firewall.md](firewall.md)), so an AAAA
answer fails in one RTT instead of leaving the policy path. This matters because
a dual-stack client connects over IPv6 first: a path that only loses packets
mid-handshake keeps the TCP connection alive while TLS retransmits for seconds,
so the browser waits instead of falling back to the healthy IPv4 path.

### IPv4 preference for package and blocklist downloads

`ip6addrctl` is FreeBSD's RFC 6724 address-selection policy tool. It is not
an OpenWrt `uci` command and has no single Linux/OpenWrt equivalent; the
closest Linux concepts are `ip -6 addrlabel` and glibc `gai.conf`. It changes
which address family `getaddrinfo()` prefers, not the routing table.

It is a workaround, not the default design. Prefer fixing the IPv6 path, and
use per-application controls (`/usr/local/etc/pkg.conf` `IP_VERSION: 4`) where
they exist. If a global IPv4 preference is really needed, persist only the
minimal one-line policy from the console:

```sh
printf 'add ::ffff:0.0.0.0/96 100 4\n' > /etc/ip6addrctl.conf
ip6addrctl install /etc/ip6addrctl.conf
```

If this workaround is adopted, expose one boolean operator knob (for example
`network.ipv6.prefer_ipv4`), not a full operator-owned policy file: the table
is global and security-sensitive, and a full file invites drift. The REST API
cannot write this file, so it remains a console bootstrap step rather than an
API-managed setting.

## xproxy transit

```yaml
network:
  xproxy:
    enabled: true
    transit:
      ipv6: 2001:db8:254::1/64
      interface_id: opt7
      peer_address: 198.18.254.2
      peer_address6: 2001:db8:254::2
    gateway:
      name: XPROXY
      name6: XPROXY_V6
      monitor: true
      monitor_ip: 198.18.254.2
      monitor_ip6: 2001:db8:254::2
    policy_routing:
      sources: [lan, kid, dev, iot, prod, dmz]
      sources6: [lan, kid, dev, iot, prod, dmz]
      exclude_networks: [lan, kid, guest, prod, dev, iot, dmz, xproxy, egress]
```

- OPNsense is `198.18.254.1/24`; the VM is `198.18.254.2/24` on the same VLAN. The
  IPv6 side repeats the layout on a ULA between router and VM.
- The `XPROXY`/`XPROXY_V6` gateways are not default gateway candidates.
- `firewall` creates the floating policy rules with `gateway: XPROXY` (IPv4)
  and `gateway: XPROXY_V6` (IPv6) for the source VLANs, excluding every local
  destination. The IPv4 exclusion group also nests `LOCAL_SCOPE_v4nets`
  (`224.0.0.0/4`, `255.255.255.255/32`) so multicast and broadcast stay local
  (for example mDNS to the repeater). Guest is not routed to xproxy; its
  public IPv4 TCP/UDP traffic goes directly to WAN with IPv6 disabled and local
  destinations rejected.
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
`known_hosts`. If `network.interfaces.lan.ipv4` moves away from the inventory
address:

1. update `ansible_host` in the gitignored `inventory/hosts.yml`;
2. add a route to the new subnet on the control node;
3. re-run. The API connection is keyed by address, not SSH host keys.

## Validation

The `network` role asserts:

- both physical NICs resolve;
- every enabled logical interface is assigned;
- every declared IPv4 CIDR is present on the interface;
- the WAN has IPv4 and (when enabled) an IPv6 address.

The console-side checks are in `scripts/console_preflight.sh`; the API
preflight is `playbooks/preflight.yml`.
