# external_proxy transit and policy routing

This is the OPNsense side of the `honk-prod-1` bypass proxy. The VM is owned
by `proxmox-iac` and runs separately (Debian 13, kernel 6.12); this project
only creates the transit interface, the gateway and the policy-routing rules.

Documentation uses TEST-NET / benchmark addresses. The real plan is in the
gitignored `inventory/host_vars/<host>/main.yml`.

## Topology

```
client VLANs (lan/kid/dev/iot/dmz)
        │
        ▼
OPNsense  ── EXTERNAL_PROXY_TRANSIT (VLAN 254, 198.18.254.1/24) ── external_proxy VM (198.18.254.2/24)
        │                                                   │
        │                                                   ├─ prod NIC (198.18.40.2) → WAN
        └─ default gateway / WAN                            └─ proxied/direct egress
```

- The transit subnet exists only between OPNsense and the VM.
- The VM's management address is on the **prod** VLAN. It is not sent to external_proxy.
- `guest` is not policy-routed: the captive portal owns it.
- `prod` is not policy-routed either: it hosts the external_proxy VM. Add it only with a
  source-address bypass for the VM, or the VM's own egress loops back to
  itself.
- external_proxy can run direct-only while the policy path is validated; proxy nodes and
  subscriptions are the VM's concern.

## Prerequisites

- The switch port to the router is a trunk carrying VLAN 254.
- The VM is running and its proxy service is active.
- Console access to OPNsense while changing interfaces or floating rules.
- A configuration backup (`make backup`).

## Step 1 — VLAN and interface

The `network` role creates the VLAN device and the `external_proxy` gateway. The
console/bootstrap part is:

1. **Interfaces → Devices → VLAN → Add**
   - Parent: the trunk NIC (resolved by MAC by the role).
   - VLAN tag: `99`.
   - Description: `VLAN 254 external_proxy`.
2. **Interfaces → Assignments**
   - Assign the new `vlan0.254` device; use the `interface_id` declared under
     `network.interfaces.external_proxy.interface_id` (for example `opt7`).
   - Enable it.
3. **Interfaces → [EXTERNAL_PROXY_TRANSIT]**
   - IPv4: **Static IPv4**, `198.18.254.1/24`.
   - Gateway: **none** (the transit has no default route).
   - IPv6: none.
   - Clear "Block private networks" and "Block bogon networks" on this
     interface (the transit is private by design).

The `network` role asserts the assignment and address on the next run.

## Step 2 — Gateway

`oxlorg.opnsense.gateway` creates the gateway, driven by
`network.external_proxy.gateway`:

| Field | Value |
| --- | --- |
| Name | `external_proxy` |
| Interface | `network.external_proxy.transit.interface_id` |
| Address family | IPv4 |
| IP address | `network.external_proxy.transit.peer_address` |
| Default gateway | off |
| Priority | `255` |
| Monitoring | on by default; set `network.external_proxy.gateway.monitor: false` if the VM does not answer ICMP |

## Step 3 — Destination exclusion

`firewall` derives `EXTERNAL_PROXY_EXCLUDE_nets` from
`network.external_proxy.policy_routing.exclude_networks`: every local VLAN plus the
transit network. The floating rule uses it **inverted**, so private
destinations never go to external_proxy.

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
| Source | `EXTERNAL_PROXY_SRC_nets` (lan/kid/dev/iot/dmz) |
| Destination / Invert | **on** |
| Destination | `EXTERNAL_PROXY_EXCLUDE_nets` |
| Gateway | `external_proxy` |
| Description | `EXTERNAL_PROXY-Policy-Route` |

Do **not** add the rule on WAN, on the transit interface, or for the `prod`
VLAN that contains the VM. That creates loops or sends the VM's own traffic
back to itself.

## Step 5 — Allow transit traffic

`firewall` creates `EXTERNAL_PROXY-Bypass-Transit` on the transit interface: source
`EXTERNAL_PROXY_net`, destination any, no gateway, pass, quick. This keeps the VM's
egress on the direct path if it returns through the transit interface.

## Step 6 — Verify

From OPNsense:

```sh
ping -c3 198.18.254.2
netstat -rn | grep 198.18.254
pfctl -sr | grep -i external_proxy
```

From a client on a proxied VLAN:

```sh
traceroute -n 203.0.113.10
```

The first hop after the client gateway should be `198.18.254.2` for public
destinations; private destinations and the VM management address must stay
direct. On the VM, use the proxy service's own logs and status command (the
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
| VLAN 254 | `oxlorg.opnsense.interface_vlan` |
| Gateway | `oxlorg.opnsense.gateway` |
| `EXTERNAL_PROXY_SRC_nets` / `EXTERNAL_PROXY_EXCLUDE_nets` | `oxlorg.opnsense.alias_multi` |
| Policy route and transit bypass | `oxlorg.opnsense.rule` |
| Reload | `oxlorg.opnsense.reload` |

Logical interface assignment and the static IPv4 are console bootstrap: the
stable collection has no endpoint for them. The `network` role asserts them
instead of pretending to set them.
