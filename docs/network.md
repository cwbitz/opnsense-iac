# Network and VLANs

The `network` role creates the **tagged** VLAN devices, resolves the physical
NICs by MAC, asserts the console-assigned logical interfaces and addresses,
and creates the external_proxy transit gateway. VLAN 10 is the native/untagged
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
| 254 | `external_proxy` — transit (tagged) | `198.18.254.1/24` | `2001:db8:254::/64` |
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
   external_proxy transit and `opt8` for the proxy egress).
2. `Interfaces → [OPTn] → Description`: set `VLAN<id> <name>` (the text the
   VLAN device already has, for example `VLAN20 kid`). The identifier stays
   `optN`; the description is what the rule list, the logs and `pfctl -sr`
   show next to it.
3. `Interfaces → [LAN]`: set the static IPv4 address and prefix.
4. `Interfaces → [WAN]`: select PPPoE, enter the vault credentials, set MTU
   1492 and IPv6 to DHCPv6-PD (prefix length 62).
5. Enable `Track Interface` on each VLAN and select the WAN as the parent.
6. Set RA to assisted/stateless; keep stateful DHCPv6 disabled (see below).

The role asserts the result on the next run. During the bootstrap set
`network.checks.require_addresses: false` to create the VLANs first; turn it
back to `true` before the firewall slice.

## PPPoE and MTU

- PPPoE carries a 8-byte header; the WAN MTU is 1492 and the TCP MSS is 1452.
- The shaper documents the 44-byte PPPoE/VLAN overhead separately
  (`shaper.wan.overhead_bytes`); dummynet has no per-packet overhead knob.
- The WAN interface is `wan` (logical). The shaper and firewall reference the
  logical interface, not the physical `igcN`.

## IPv6

- DHCPv6-PD with a `/62`, tracked on every VLAN except `guest`, which stays
  IPv4-only so the captive portal cannot be bypassed over IPv6.
- Router advertisements and SLAAC are enabled per VLAN; stateful DHCPv6 is
  not. `../openwrt-iac` sets `dhcpv6 disabled` everywhere, and the pinned
  collection still rejects `dhcp_subnet` with `ipv: 6`. The `network` role
  derives the live /64 of each assigned interface from the API and uses it for
  the firewall IPv6 aliases. If the ISP rotates the prefix, the next run picks
  up the new /64 without editing any map.
- The WAN input rules allow ICMPv6 control, MLD and DHCPv6 client traffic.
- `network.checks.require_ipv6` fails the run when the WAN has no IPv6
  address, so a silently broken PD does not pass validation.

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

## External_proxy transit

```yaml
network:
  external_proxy:
    enabled: true
    transit:
      vlan: 254
      ipv4: 198.18.254.1/24
      ipv6: 2001:db8:254::1/64
      interface_id: opt7
      peer_address: 198.18.254.2
      peer_address6: 2001:db8:254::2
    gateway:
      name: external_proxy
      name6: external_proxy_v6
      monitor: true
      monitor_ip: 198.18.254.2
      monitor_ip6: 2001:db8:254::2
    policy_routing:
      sources: [lan, kid, dev, iot, prod, dmz]
      sources6: [lan, kid, dev, iot, prod, dmz]
      exclude_networks: [lan, kid, guest, prod, dev, iot, dmz, external_proxy, egress]
```

- OPNsense is `198.18.254.1/24`; the VM is `198.18.254.2/24` on the same VLAN. The
  IPv6 side repeats the layout on a ULA between router and VM.
- The `external_proxy` gateways are not default gateway candidates.
- `firewall` creates the floating policy rules with `gateway: external_proxy` (IPv4)
  and `gateway: external_proxy_v6` (IPv6) for the source VLANs, excluding every local
  destination. Guest is not routed to external_proxy because the captive portal owns it.
- The IPv6 rule is per source VLAN and matches the inbound interface, not a source
  network: it keeps working when the delegated prefix rotates. The destination
  exclusion uses the live interface /64s.
- A transit allow rule, the `EXTERNAL_PROXY-Bypass-Transit` rule and the
  `EXTERNAL_PROXY-Bypass-Host`/`-QBT` floating rules keep the VM's own traffic
  off the policy path. The VM's forwarded traffic leaves through the dedicated
  `egress` VLAN 255, which is not a policy source; `prod` and `dmz` can
  therefore be policy sources without looping the VM. `guest` is excluded
  because the portal owns it.
- The VM itself is out of scope; see [external-proxy-transit.md](external-proxy-transit.md) and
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
