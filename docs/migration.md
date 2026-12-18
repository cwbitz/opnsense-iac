# Migration and cutover

The OpenWrt router stays intact and powered as the fallback until the OPNsense
path has passed the acceptance tests. This is a migration, not a conversion:
the switch trunk is moved at the end, not the beginning.

## 1. Pre-cutover inventory

- [ ] Export the OpenWrt configuration and keep the file offline.
- [ ] Record the switch port map: which port is the router trunk, which is the
      AP trunk, the native VLAN and the tagged VLANs.
- [ ] Confirm the PPPoE credentials and the IPv6 `/62` PD behaviour.
- [ ] Capture the current DHCP static mappings; add them to
      `dnsmasq.hosts` in the host copy.
- [ ] Review [firewall.md](firewall.md) against the current rule set and
      confirm every `sid` is present.
- [ ] Confirm console/serial access to the N100 and the switch.
- [ ] Run `make backup` (OpenWrt side) and record the rollback path.

## 2. Lab first

Build the same project against a disposable OPNsense VM:

1. `make prep HOST=opnsense-lab IP=<lab address>`.
2. Apply the slices in order; use a lab-only management address.
3. Run the acceptance tests in [RUNBOOK.md](RUNBOOK.md).
4. Run the playbook a second time and require `changed=0`.
5. Export the lab configuration and keep it as a known-good reference.

Do not skip this because the configuration looks small: the network, PPPoE and
firewall slices are exactly the ones that can end the management path.

## 3. Bootstrap the N100

On the console, before the first API run:

1. Install OPNsense 26.7.11 and set the console password.
2. Assign the WAN NIC (PPPoE) and the trunk NIC (switch).
3. Assign the physical trunk NIC to `lan` (native VLAN 10) and create/assign
   the tagged VLAN devices for 20/30/40/50/60/70/254/255; the `network` role
   creates the tagged devices on its first run.
4. Set the static addresses, IPv6 PD 62, and Identity Association (`idassoc6`)
   with unique prefix IDs on the tracked VLANs; the `network` role creates
   PPPoE from the vault credentials and manages the stateless Radvd entries.
5. Set hostname/timezone/NTP/resolver order and install the SSH keys.
6. Create the `iac` API key and store it in the vault.

The first run of the `network` role can use
`network.checks.require_addresses: false` to create the VLAN devices before
the assignment step; set it back to `true` afterwards.

## 4. Cutover order

| Step | Command | Risk |
| --- | --- | --- |
| 1. System/API identity | `make deploy TAGS=system` | low |
| 2. VLANs + bootstrap assert | `make deploy TAGS=network` | high (console) |
| 3. IPv6 PD/idassoc6 (console) | console | high |
| 4. DHCP/DNS | `make deploy TAGS=dnsmasq,unbound` | medium |
| 5. Firewall/NAT | `make deploy TAGS=firewall` | high |
| 6. Shaper | `make deploy TAGS=shaper` | low |
| 7. Portal | `make deploy TAGS=captiveportal` | medium |
| 8. IDS | `make deploy TAGS=suricata` | low |
| 9. Flow | `make deploy TAGS=flow` | low |
| 10. Monitoring/logs | `make deploy TAGS=node_exporter,monit,syslog` | low |

Before moving the switch trunk, run `make backup` and confirm that the console
can reach the router. Move the trunk only after the firewall slice has passed
its read-back assertion.

## 5. Verification

Run the acceptance tests in [RUNBOOK.md](RUNBOOK.md). At minimum:

- PPPoE up, IPv6 PD delegated, RA/DHCPv6 on every VLAN;
- every VLAN gateway reachable and the inter-VLAN matrix matches;
- DNS + DNSBL positive/negative on `lan` and `kid`;
- guest portal redirects, grants access and times out;
- IDS alerts on a known test signature and EVE reaches Fluent Bit;
- NetFlow reaches the local Insight collector and `os-vnstat` shows WAN totals;
- Prometheus scrapes the exporter and the Grafana alerts fire;
- a second full run is `changed=0`.

## 6. Fallback and rollback

The OpenWrt router remains configured. If the cutover fails:

1. Move the switch trunk back to the OpenWrt router.
2. Restore the OpenWrt configuration if anything was changed.
3. On OPNsense, restore the last good configuration from the console.
4. Do not keep making changes over a broken management path.

The OPNsense configuration backup is taken before each staged change; the
console restore path is documented in [RUNBOOK.md](RUNBOOK.md).

## 7. xproxy boundary

The proxy host is not migrated or modified here. Only the transit VLAN, gateway
and policy rules are created. If the proxy is not ready, set
`network.xproxy.enabled: false`; the selected VLANs use the direct WAN path and
the rest of the router is unaffected.
