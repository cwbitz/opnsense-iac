# Migration and cutover

The OpenWrt router stays intact and powered as the fallback until the OPNsense
path has passed the acceptance tests. This is a migration, not a conversion:
the switch trunk is moved at the end, not the beginning.

## 1. Pre-cutover inventory

- [ ] Export the OpenWrt configuration and keep the file offline.
- [ ] Record the switch port map: which port is the router trunk, which is the
      AP trunk, the native VLAN and the tagged VLANs.
- [ ] Confirm the PPPoE credentials and the IPv6 `/60` PD behaviour
      (`interfaces.wan.pd_len`).
- [ ] Capture the current DHCP static mappings; add them to
      `services.dnsmasq.hosts` in the host copy.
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

1. Install OPNsense 26.7.11, set the root password to
   `vault_user_root_pam_password`, and in `System → Settings → Administration`
   enable **Secure Shell Server**, **Permit root user login** and **Permit
   password login**. Run `make deploy HOST=router-1`; its automatic bootstrap
   creates the `iac` account/key/API pair, syncs the OS account, installs
   sudoers and writes the generated API pair into the encrypted vault.
2. Assign the WAN NIC (PPPoE) and the trunk NIC (switch).
3. Set `interfaces.devices.wan_mac` / `trunk_mac`; the `network` role creates the
   tagged VLAN devices for 20/30/40/50/60/70/254/255 through the API, binds
   `lan` to the trunk NIC and each declared `interface_id` to its VLAN device
   with description `VLAN<id> <name>` over SSH.
4. The `network` role writes the static IPv4 addresses, the IPv6 PD tracking
   (`idassoc6`, `track6-interface=wan`, `track6-prefix-id` from
   `track6_prefix_id`, and `dhcp6-ia-pd-len` from `interfaces.wan.pd_len`), the
   static transit IPv6, the PPPoE WAN from the vault and the stateless Radvd
   entries over SSH, then asserts the live result.
5. The transport play sets hostname/timezone/NTP/resolver, SSH/HTTPS transport
   and sshd policy; the `os` role sets the OS/PAM passwords and sudoers after
   API access.
6. The initial deploy bootstrap has already stored the generated `iac` API
   pair in the vault; verify with `make view HOST=router-1`.

The `network` role creates the VLAN devices and applies the interface
assignments, static IPv4 and IPv6 plan in one run; keep
`interfaces.checks.require_addresses: true` so the role asserts the result.

## 4. Cutover order

| Step | Command | Risk |
| --- | --- | --- |
| 1. System/API identity | `make deploy TAGS=system` | low |
| 2. VLANs and interface plan | `make deploy TAGS=network` | high (SSH-applied assignments/IPv4/IPv6) |
| 4. DHCP/DNS | `make deploy TAGS=dnsmasq,unbound` | medium |
| 5. IDS | `make deploy TAGS=suricata` | low |
| 6. Firewall/NAT | `make deploy TAGS=firewall` | high |
| 7. Shaper | `make deploy TAGS=shaper` | low |
| 8. Portal | `make deploy TAGS=captiveportal` | medium |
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
`interfaces.xproxy.enable: false`; the selected VLANs use the direct WAN path and
the rest of the router is unaffected.
