# Runbook

This is the operational procedure for the OPNsense main router. Read
[migration.md](migration.md) before the first cutover.

## 0. Bootstrap checklist (console, once)

The REST API does not manage these. Apply them on the console and verify
before the first API run:

- [ ] OPNsense 26.7.11 installed; console password set.
- [ ] WAN NIC identified (PPPoE) and trunk NIC identified (switch).
- [ ] Physical trunk NIC assigned to `lan` (native VLAN 10) and the tagged
      VLAN devices assigned to the declared `interface_id`s (`opt1`, …,
      `opt7` for the transit, `opt8` for the proxy egress).
- [ ] Each assigned VLAN interface carries a description: `Interfaces →
      [OPTn] → Description` = `VLAN<id> <name>` (for example `VLAN20 kid`),
      the same text the VLAN device has. The rule list, the logs and
      `pfctl -sr` then show the VLAN next to `optN` instead of a bare `OPT1`.
- [ ] Static IPv4 addresses and prefixes set on every VLAN.
- [ ] PPPoE configured with the vault credentials; MTU 1492.
- [ ] IPv6 DHCPv6-PD `/62`, track-interface on each VLAN, RA/DHCPv6 enabled.
- [ ] Hostname, domain, timezone, NTP servers and resolver order set.
- [ ] `ssh_keys.iac.pubkey` (and `ssh_keys.admin.pubkey` when
      `create_admin_user` is true) point to the operator key files; password
      authentication disabled. Root SSH is `prohibit-password` only when the
      root break-glass key is required; never `yes`/password.
- [ ] OPNsense GUI passwords are integrated authentication (`config.xml`);
      they are not the FreeBSD password used by PAM/`sshd`. SSH password
      login for local users is therefore unavailable even when the GUI
      password is correct. Use keys. To set a real OS root password for
      break-glass, log in as root with the key, choose **8) Shell**, and run
      `pw usermod root -h 0`; this is not a GUI action.
- [ ] `iac` API key created and stored in the vault.
- [ ] `make interfaces HOST=<host>` shows the NIC devices/MACs; set
      `network.devices.wan_mac` and `network.devices.trunk_mac`.
- [ ] `Firewall → NAT → Outbound` set to **Hybrid** (the project creates the
      per-VLAN rules).
- [ ] Configuration backup exported (`make backup`).

Run `scripts/console_preflight.sh` on the console; it is read-only.

## 1. Local preflight

```sh
make install
make prep HOST=router-1 IP=192.0.2.1     # first time only
make edit HOST=router-1                   # API pair, PPPoE, oinkcode
make dry-run HOST=router-1
```

`make dry-run` runs the knob validation, the read-only API preflight and
`--check --diff`. It never changes the router.

## 2. Staged deploy

Use one tag per slice so a failure leaves a known state:

```sh
make deploy HOST=router-1 TAGS=system CONFIRM=1
make deploy HOST=router-1 TAGS=network CONFIRM=1
make deploy HOST=router-1 TAGS=dhcp,dns CONFIRM=1
make deploy HOST=router-1 TAGS=firewall CONFIRM=1
make deploy HOST=router-1 TAGS=shaper CONFIRM=1
make deploy HOST=router-1 TAGS=portal CONFIRM=1
make deploy HOST=router-1 TAGS=ids CONFIRM=1
make deploy HOST=router-1 TAGS=flow CONFIRM=1
make deploy HOST=router-1 TAGS=monitoring,logs CONFIRM=1
```

Stop after any slice that fails and read the task message. The firewall role
asserts the live rule surface; the network role asserts the assignments and
addresses.

## 3. Acceptance tests

### Network

- [ ] PPPoE is up and the WAN has an IPv4 address.
- [ ] The WAN has an IPv6 address and the PD is delegated.
- [ ] Every VLAN gateway answers from a client on that VLAN.
- [ ] RA and DHCPv6 work on a client on `lan`/`kid`.
- [ ] The inter-VLAN matrix from [firewall.md](firewall.md) matches the
      current OpenWrt behaviour (test the named exceptions, not every rule).
- [ ] Guest cannot reach another VLAN; IoT cannot reach another VLAN except
      the declared HA/MQTT/Zigbee/HomeKit services.

### DNS and DNSBL

- [ ] `nslookup`/`dig` through the router resolves a public name on `lan`.
- [ ] The local service zone (`lan.example.com`) resolves to the declared
      address; its AAAA query is authoritative NOERROR (NODATA), not an
      upstream recursion.
- [ ] A wildcard name (`nextcloud.lan.example.com`) resolves to the same
      address; this is the path used by the Docker services on `docker-1`.
- [ ] A DHCP client receives its VLAN domain (`lan.internal`, `kid.internal`,
      …) and the matching search domain.
- [ ] A known blocked domain returns NXDOMAIN or `0.0.0.0` on `lan`.
- [ ] The same domain is blocked with the stricter list on `kid`.
- [ ] An allowlisted domain resolves on both.
- [ ] `Update Unbound DNSBLs` exists in the cron list and has run; trigger it
      once on the console with `configctl unbound dnsbl`, then
      `configctl unbound restart` (the scheduled restart runs at minute 20).

### Guest portal

- [ ] An unauthenticated guest client is redirected to the portal.
- [ ] The splash/voucher flow grants access.
- [ ] The idle and 1440-minute hard timeouts are set.
- [ ] A pre-auth allowed address is reachable before login if configured.
- [ ] The guest cap applies when `shaper.guest.enabled` is true.

### Firewall and NAT

- [ ] `WAN→DMZ-QBT` (6881/tcp+udp) reaches the downloader.
- [ ] WAN input has no management exposure.
- [ ] The inter-VLAN SSH/HTTP/HTTPS/syslog/NFS/SMB exceptions work.
- [ ] The IoT/guest/kid blocks are logged.
- [ ] The read-back assertion reports the expected rule count and names.

### IDS

- [ ] Suricata is running in IDS mode on the trunk NIC.
- [ ] A known test signature alerts (use the IDS test rule or the EICAR-like
      test from the ruleset documentation; do not use real malware).
- [ ] EVE/alert data reaches Fluent Bit/OpenSearch.
- [ ] Noisy signatures are disabled, not dropping.

### Flow and metrics

- [ ] NetFlow reaches `logs_host:2055` and ElastiFlow indexes
      `elastiflow-flow-*`.
- [ ] Insight shows the local per-host/protocol view.
- [ ] `os-vnstat` shows WAN totals.
- [ ] `curl http://<router>:9100/metrics` returns 200; Prometheus scrapes
      `:9100` and the existing Grafana alerts fire.
- [ ] ntopng (only if enabled) answers on its HTTP port and shows the
      expected hosts/VLANs; Redis is running.

### Idempotency

- [ ] A second full run reports `changed=0` (the one-shot console bootstrap
      and the first API-key creation are excluded).
- [ ] A configuration backup is exported and a restore has been tested on the
      lab VM.

## 4. Backup and restore

```sh
make backup HOST=router-1
```

The backup is an encrypted XML in `backups/` (mode 0600, gitignored). Restore
on the console:

1. `System → Configuration → Backups`.
2. Select the last good backup and restore.
3. Reboot if the network configuration changed.
4. Verify the management address, PPPoE, DHCP/DNS and the firewall before
   another deploy.

## 5. Failure modes and rollback

| Symptom | Likely cause | Action |
| --- | --- | --- |
| API unreachable | management VLAN/address changed | console; restore the address or the last backup; update `ansible_host` |
| WAN down | PPPoE credentials/MTU | console; vault credentials, MTU 1492 |
| No IPv6 | PD/track6 | console; WAN6, prefix hint 62 |
| DHCP clients get no lease | Kea subnet/pool mismatch | `validate_knobs`; check the subnet and pool |
| DNS broken | Unbound ACL/port | console; `unbound-checkconf`; check the ACL and listener |
| Firewall locks SSH/GUI | input rule | console; restore the backup or disable the rule |
| Portal redirects forever | pre-auth addresses/portal ports | check 8000/8001 and the walled garden |
| IDS no alerts | wrong interface/mode | inspect the trunk NIC and the ruleset |
| NetFlow empty | target/interface | check the collector and the capture interface |

Rollback is always a console operation; the project never automates a
configuration restore. If the management path is lost, stop and restore from
the console.

## 6. External_proxy boundary

The external_proxy VM is managed by `proxmox-iac`; this project creates only the transit
interface, gateway and policy rules. To take external_proxy out of the path:

1. set `network.external_proxy.enabled: false`;
2. re-run `make deploy TAGS=network,firewall CONFIRM=1`;
3. verify that public traffic takes the WAN default again.

Do not add external_proxy/dae installation, subscriptions or proxy configuration to this
repository. See [external-proxy-transit.md](external-proxy-transit.md).

## 7. Routine operations

- `make preflight HOST=...` — read-only API state.
- `make backup HOST=...` — configuration export.
- `make print HOST=...` — resolved variables (no secrets; the vault is
  decrypted only by `make view`).
- `make lint` / `make test` — local validation before a change.
- Review `docs/service-map.md` before adding a new service; if there is no
  official OPNsense equivalent, document the replacement first.
