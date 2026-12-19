# Runbook

This is the operational procedure for the OPNsense main router. Read
[migration.md](migration.md) before the first cutover.

## 0. Bootstrap checklist (console, once)

The REST API does not manage these. Apply the interface/address bootstrap on
the console; the `system` role applies the identity, time, resolver and sshd
settings over SSH, and verify before the first API run:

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
- [ ] WAN NIC and trunk NIC identified; the `network` role creates the PPPoE
      entry from the vault credentials and binds `wan` to it.
- [ ] IPv6 DHCPv6-PD `/62` on the WAN; **Identity Association** (`idassoc6`)
      with distinct prefix IDs on tracked client VLANs and egress, stateless
      Radvd entries on each tracked interface, and `Static IPv6` = the transit
      ULA on the xproxy transit (never `idassoc6` there).
- [ ] Hostname and domain are applied by the `system` role over SSH
      (`system.hostname`/`system.domain`); the same role applies timezone, NTP
      servers, resolver order (`system.timezone`, `system.timeservers`,
      `system.dnsserver`, `system.prefer_ipv4`), ssh port/root-login/password settings
      (`system.ssh`) and the GUI language, top-level `theme` and 15-minute idle
      session timeout over SSH by editing `config.xml` (and the managed sshd drop-in).
      Verify `date`, `ntpq -p`, `/etc/resolv.conf` and `sshd -T` after the
      first run.
- [ ] `users.iac.ssh.public_key` (and `users.admin.ssh.public_key` when
      `users.admin.create` is true) point to the operator key files; password
      authentication disabled. Root SSH is `no`; root is console-only and is
      not in the `admins` group.
- [ ] OPNsense GUI passwords are integrated authentication (`config.xml`);
      they are not the FreeBSD password used by PAM/`sshd`. SSH password
      login for local users is therefore unavailable even when the GUI
      password is correct. Sudo is granted NOPASSWD by the `os` role to `iac`
      and the operator account. To reach a root shell for break-glass, SSH as
      `iac` (or the operator) and run `su -` with the console root password;
      do not re-enable root SSH.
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
make edit HOST=router-1                   # API pair, PPPoE, Suricata oinkcodes, ACME DNS token
make dry-run HOST=router-1
```

`make dry-run` runs the knob validation, the read-only API preflight and
`--check --diff`. It never changes the router.

## 2. Staged deploy

Use one tag per slice so a failure leaves a known state:

```sh
make deploy HOST=router-1 TAGS=system
make deploy HOST=router-1 TAGS=network
make deploy HOST=router-1 TAGS=dnsmasq,unbound,mdns_repeater
make deploy HOST=router-1 TAGS=firewall
make deploy HOST=router-1 TAGS=shaper
make deploy HOST=router-1 TAGS=acme
make deploy HOST=router-1 TAGS=captiveportal
make deploy HOST=router-1 TAGS=suricata
make deploy HOST=router-1 TAGS=flow
make deploy HOST=router-1 TAGS=node_exporter,monit,syslog
```

Stop after any slice that fails and read the task message. The firewall role
asserts the live rule surface; the network role asserts the assignments and
addresses.

## 3. Acceptance tests

### Network

- [ ] PPPoE is up and the WAN has an IPv4 address.
- [ ] The WAN has an IPv6 address and the PD is delegated.
- [ ] The transit interface carries the static ULA (`2001:db8:254::1/64`) and the
      proxy answers `ping6 2001:db8:254::2`; a client resolves an AAAA and loads the
      site over IPv6 through the proxy (`curl -6
      https://www.cloudflare.com/cdn-cgi/trace` reports a foreign `loc=`).
- [ ] Every VLAN gateway answers from a client on that VLAN.
- [ ] RA and DHCPv6 work on a client on `lan`/`kid` while the VLAN has an IPv6
      path; with `policy_routing.sources6` empty the VLANs stay IPv4-only and
      the prober must fall back to IPv4 in well under a second.
- [ ] The inter-VLAN matrix from [firewall.md](firewall.md) matches the
      current OpenWrt behaviour (test the named exceptions, not every rule).
- [ ] Guest cannot reach another VLAN; IoT cannot reach another VLAN except
      the declared HA/MQTT/Zigbee/HomeKit services.

### DNS and DNSBL

- [ ] `nslookup`/`dig` through the router resolves a public name on `lan`.
- [ ] The router resolves as `router-1.internal` from the explicit Unbound
      host override, and the router address has PTR `router-1.internal`; automatic
      system records remain disabled (`unbound.general.noregrecords: true`).
      The old per-VLAN router overrides (`router-1.lan.internal`, …) are absent.
- [ ] Static host overrides (`ap-1.lan.internal`, `docker-1.prod.internal`,
      …) resolve with one canonical PTR per IP; aliases such as
      `ntopng.example.com` are A-only (`addptr: false`).
- [ ] A DHCP client on a VLAN receives an address from the Dnsmasq range, its
      VLAN domain (`lan.internal`, `kid.internal`, …) and the router address as DNS;
      its lease name resolves as `<hostname>.<vlan>.internal` with a matching
      PTR through Unbound's forward to Dnsmasq (`internal` and the
      `in-addr.arpa` zones). Releasing the lease removes both records.
- [ ] The static Dnsmasq reservations (`host-1`, `workstation-1`,
      …) resolve and have PTR records immediately, before a lease is active,
      and the desktop's DHCP reservation receives its fixed address.
- [ ] The local service zone (`lan.example.com`) resolves to the declared
      address; its AAAA query is authoritative NOERROR (NODATA), not an
      upstream recursion.
- [ ] A wildcard name (`nextcloud.lan.example.com`) resolves to the same
      address; this is the path used by the Docker services on `docker-1`.
- [ ] A known blocked domain returns NXDOMAIN or `0.0.0.0` on `lan`.
- [ ] The same domain is blocked with the stricter list on `kid`.
- [ ] An allowlisted domain resolves on both.
- [ ] `Update Unbound DNSBLs` exists in the cron list and has run; trigger it
      once on the console with `configctl unbound dnsbl`, then
      `configctl unbound restart` (the daily follow-up restart runs at minute
      20 of `unbound.cron.hours`).

### Guest portal

- [ ] An unauthenticated guest client is redirected to the portal and sees
      the Account / Access code tabs, terms checkbox and English/中文 selector
      (not the anonymous splash button).
- [ ] `Services → Captive Portal → Vouchers` lists the `Vouchers` provider;
      generate a test voucher, log in with the code from the Voucher column,
      and confirm it authenticates with the password left empty.
- [ ] After voucher/Account login (including iOS opening the portal directly
      via the Captive Portal API with no `redirurl`) the connected view shows
      Online, Start browsing, the 3-second countdown and Disconnect; tapping
      Start browsing or letting the countdown finish navigates to a normal
      landing page (not a captive-probe URL, so the Apple “Success” page does
      not appear), lets iOS re-query the RFC 8908 API (`captive:false`) and
      dismisses the “not connected to Internet” sheet without reconnecting
      Wi-Fi.
- [ ] With `acme.settings.enabled`: `Services → ACME Client → Certificates` shows the
      issued certificates and `Services → ACME Client → Logs` shows no renewal
      error; the portal zone uses the certificate selected by
      `captiveportal.zones.zone[].certificate` and a matching hostname.
- [ ] With a portal certificate: an HTTP probe receives the portal over HTTP
      (old-device fallback), while `/index.html` over HTTPS on the zone port
      serves the certificate; an RFC 8910/8908 client sees the API on HTTPS.
- [ ] The idle (60 min) and hard (24 h / 1440 min) timeouts are set, and
      `Hostwatch` is enabled/running.
- [ ] A pre-auth allowed address is reachable before login if configured.
- [ ] The guest cap applies when guest pipes/rules are declared under
      `shaper.pipes.pipe` and `shaper.rules.rule`.

### Firewall and NAT

- [ ] A LAN host can print to the IoT printer over IPP/JetDirect/LPD, and
      `Services → mDNS Repeater` is running on `lan` and `iot` with the
      printer's DNS record resolving.
- [ ] `WAN→DMZ-QBT` (6881/tcp+udp) reaches the downloader.
- [ ] WAN input has no management exposure.
- [ ] The inter-VLAN SSH/HTTP/HTTPS/syslog/NFS/SMB exceptions work.
- [ ] The IoT/guest/kid blocks are logged.
- [ ] Guest access to another VLAN or a local-service FQDN fails immediately
      (`connection refused`/unreachable, not a hang) while no local service is
      reached.
- [ ] The read-back assertion reports the expected rule count and names.

### IDS

- [ ] Suricata is running in IPS (`divert`) mode with `divert_listeners: 4`;
      `ps` shows the `-d 8000` listeners and `suricata.general.mode=divert`.
- [ ] Firewall policy rules carry `divert-to 8000` for client internet paths
      (`XPROXY-Policy-Route`, `XPROXY-Policy-Route-v6-<VLAN>` and
      `GUEST-to-WAN-TCP-UDP`); management/self rules do not.
- [ ] A known test signature alerts; the built-in EICAR test rule is dropped
      inline (HTTP POST with the EICAR string receives no response and EVE
      logs `sid 7999999 action=blocked`), while normal HTTP/HTTPS still works.
- [ ] EVE/alert data reaches Fluent Bit/OpenSearch.
- [ ] Noisy signatures are disabled or excluded, not silently dropping.

### Flow and metrics

- [ ] NetFlow capture is on the physical LAN trunk (`lan` -> trunk NIC), not
      PPPoE `wan`; `diagnostics/netflow/status` is active and `flowd.log` is
      non-empty.
- [ ] Insight shows the local per-host/protocol view after one 30-second
      aggregation cycle; `netflow_interfaces` is the trunk and the only
      destination is the local `127.0.0.1:2056` collector.
- [ ] `Services → VnStat` is enabled with `WAN` selected and shows WAN
      totals; the `Vnstat Traffic` widget is present on the Lobby dashboard of
      every `webgui.login: true` operator (`flow.vnstat.widget`) and has data.
- [ ] The `Vnstat Traffic` widget lists interfaces present in
      `/var/lib/vnstat/vnstat.db` (`vnstat --dbiflist 1`); interfaces from an
      earlier wider selection can remain listed with stale data until the
      database is reset.
- [ ] `https://ntopng.<domain>:<https_port>` resolves to the router
      (`ntopng.example.com:3001` in the reference layout), presents the
      wildcard certificate, and logs in; GeoLite2 City/ASN `.mmdb` files exist
      in `/usr/local/share/ntopng/httpdocs/geoip/`.
- [ ] No firewall GeoIP alias exists; `firewall.geoip.url` is empty, the
      OPNsense GeoIP URL is cleared, and no Country-CSV download is configured.
- [ ] OpenSearch Dashboards shows non-zero `Suricata IDS` events from the
      `suricata-*` index; OPNsense has the `OpenSearch Suricata EVE receiver`
      syslog destination (UDP 5515) and `suricata.general.syslog_eve: true`.
- [ ] `Services → Monit → Status` shows all managed service checks `OK`;
      stopping a test daemon triggers a bounded restart and an ntfy alert.
- [ ] The Lobby dashboard matches `system.webgui.dashboard.widgets` (health,
      firewall, interface/traffic/vnstat and service rows) for those accounts.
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
| WAN down | PPPoE credentials/MTU | vault credentials; re-run `TAGS=network` or fix in GUI, then verify `pppoe0` |
| No IPv6 | PD/idassoc6 | console; WAN6, prefix hint 62, radvd entries |
| A dual-stack site stalls then loads | AAAA on a VLAN with no proxied IPv6 path | set `policy_routing.sources6` once the VM proxies IPv6; otherwise keep the VLAN IPv4-only (RA off on the console) |
| DHCP clients get no lease | Dnsmasq range/interface mismatch or Kea still enabled | `validate_knobs`; `configctl dnsmasq status`; check the generated `/usr/local/etc/dnsmasq.conf` ranges and that `kea` is inactive |
| DNS broken | Unbound ACL/port or local forwarder | console; `unbound-checkconf`; check the ACL, listener and `internal`/reverse forwarders to `127.0.0.1:53053` |
| A censored site answers SERVFAIL | the resolver has no proxy-side path | check `unbound.dots.dot` (catch-all domain/server/port) and that the proxy DNS service answers on the transit peer; the forwarder must not point at a public resolver |
| Firewall locks SSH/GUI | input rule | console; restore the backup or disable the rule |
| Portal redirects forever | pre-auth addresses/portal ports | check 8000/8001 and the walled garden |
| IDS no alerts | wrong mode or divert rules | confirm Suricata runs in the configured `pcap` or `divert` mode and client rules carry `divert-to 8000`; do not use Netmap on the `igc` trunk |
| IDS change cuts management | drop policy or over-broad divert rule | console/SSH rollback: set `suricata.general.mode: pcap` and redeploy `TAGS=suricata,firewall`; keep management/self rules out of divert |
| NetFlow empty | target/interface | check the collector; confirm `flow.netflow.capture.interfaces` is the physical trunk (`lan`), not PPPoE `wan`; check `flowctl_stats.py` and `/var/log/flowd.log` |
| Announcements widget fails to load | `firmware feed` exceeds the widget's 5s AJAX timeout when the router selects a stalled IPv6 path to the forum feed | set `system.prefer_ipv4: true` and redeploy `TAGS=system`; verify `configctl firmware feed` returns within 5s and `/api/core/dashboard/product_info_feed` returns JSON |

Rollback is always a console operation; the project never automates a
configuration restore. If the management path is lost, stop and restore from
the console.

## 6. xproxy boundary

The proxy host is managed outside this repository; this project creates only the
transit interface, gateway and policy rules. To take the proxy out of the path:

1. set `network.xproxy.enabled: false`;
2. re-run `make deploy TAGS=network,firewall`;
3. verify that public traffic takes the WAN default again.

Do not add proxy installation, subscriptions or proxy configuration to this
repository. See [xproxy-transit.md](xproxy-transit.md).

## 7. Routine operations

- `make preflight HOST=...` — read-only API state.
- `make backup HOST=...` — configuration export.
- `make print HOST=...` — resolved variables (no secrets; the vault is
  decrypted only by `make view`).
- `make lint` / `make test` — local validation before a change.
- `make deploy TAGS=os` — reconcile `pkg.conf` and the sudoers drop-in over
  SSH as `iac` (NOPASSWD sudo), and apply any pending patch update with
  `opnsense-update -bkp` when `system.firmware.auto_update` is true. A reboot
  is issued only when `system.firmware.reboot` is true; otherwise schedule it
  after the run.
- Review `docs/service-map.md` before adding a new service; if there is no
  official OPNsense equivalent, document the replacement first.
