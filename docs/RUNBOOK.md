# Runbook

This is the operational procedure for the OPNsense main router. Read
[migration.md](migration.md) before the first cutover.

## 0. Bootstrap checklist (console, once)

The REST API does not manage the initial root SSH bootstrap, logical interface
assignment or per-interface addresses; the transport play and `network` role
apply those settings over SSH. The one-time console bootstrap on a fresh
install is:

- [ ] OPNsense 26.7.11 installed and reachable on the console.
- [ ] Set the console/root password to `vault_user_root_pam_password` (or update
      the vault to the password you set). No installer root password is
      required if you set one now from the console; project bootstrap uses
      it once over root SSH.
- [ ] In `System → Settings → Administration`:
      - [ ] Enable **Secure Shell Server**.
      - [ ] Enable **Permit root user login** and **Permit password login**
            temporarily for the bootstrap connection.
      - [ ] Leave **Web GUI Protocol** on HTTPS (or let the transport play
            switch it); leave **Disable web GUI redirect rule** unchecked.
      - [ ] Save.
- [ ] Run `make deploy HOST=<host>`. When the vault has no API pair, deploy's
      bootstrap step connects as root with `vault_user_root_pam_password`, creates
      or updates the `iac` user with `users.iac.ssh.public_key`, `/bin/sh`,
      `page-all`, syncs the OS account, installs the initial NOPASSWD sudoers
      drop-in, creates the `iac` API key/secret and writes them into the
      encrypted host vault. The operator `admin` account is still managed by
      the `system` role from `users.admin.*`.
- [ ] WAN NIC identified (PPPoE) and trunk NIC identified (switch); set
      `interfaces.devices.wan_mac` and `interfaces.devices.trunk_mac`.
- [ ] The `network` role creates the tagged VLAN devices through the API, then
      over SSH binds `lan` to the physical trunk NIC and each declared
      `interface_id` (`opt1`, …, `opt7` for the transit, `opt8` for the proxy
      egress) to its VLAN device with description `VLAN<id> <name>` (for
      example `VLAN20 kid`). It writes each declared static IPv4 address and
      reconfigure only the changed interfaces. A device already assigned to a
      different logical interface is refused instead of reassigned.
- [ ] The `network` role creates the PPPoE entry from the vault credentials
      and binds `wan` to `pppoe0`.
- [ ] IPv6 DHCPv6-PD `/60` on the WAN (`interfaces.wan.pd_len`); the `network`
      role writes `dhcp6-ia-pd-len = 64 - pd_len` and the declared per-interface
      `idassoc6` tracking (`track6-interface=wan` and `track6-prefix-id` from
      `interfaces.assignments.<name>.track6_prefix_id`), stateless Radvd entries
      and the static xproxy transit ULA over SSH. It also removes IPv6 from
      interfaces declared `ipv6: false` (for example `guest`). Verify the live
      interface overview after the first run.
- [ ] The transport play applies hostname/domain, timezone, NTP servers,
      resolver order (`system.timezone`, `system.timeservers`,
      `system.dnsserver`, `system.prefer_ipv4`), SSH enablement/port/root-login/
      password settings (`system.ssh`), GUI language, `system.theme`,
      15-minute idle session timeout and HTTPS transport
      (`system.webgui.protocol: https`,
      `system.webgui.disablehttpredirect: false`) over SSH by editing
      `config.xml` (and the managed sshd drop-in). This runs before the API
      preflight so an installer that selected HTTP GUI is switched to HTTPS
      first. Verify `date`, `ntpq -p`, `/etc/resolv.conf`, `sshd -T` and the
      GUI scheme after the first run.
- [ ] `users.iac.ssh.public_key` (and `users.admin.ssh.public_key` when
      `users.admin.username` is true) point to the operator key files; password
      authentication disabled. Root SSH is `no`; root is console-only and is
      not in the `admins` group. The transport play disables the temporary
      root login/password SSH used by the initial deploy bootstrap and the
      `os` role applies `vault_user_root_pam_password` to the OS/PAM root account.
- [ ] OPNsense GUI passwords are integrated authentication (`config.xml`);
      they are not the FreeBSD password used by PAM/`sshd`. SSH password
      login for local users is therefore unavailable even when the GUI
      password is correct. The `os` role grants NOPASSWD sudo to `iac`; the
      operator account gets passworded sudo. To reach a root shell for break-glass, SSH as
      `iac` (or the operator) and run `su -` with the console root password;
      do not re-enable root SSH.
- [ ] `make interfaces HOST=<host>` shows the NIC devices/MACs and the assigned
      `lan`/`opt1`…`opt8` interfaces after the network slice.
- [ ] The `firewall` role sets the outbound NAT mode to **Hybrid** through its
      API and applies the declared per-VLAN source-NAT rules.
- [ ] Configuration backup exported (`make backup`).

Run `scripts/console_preflight.sh` on the console; it is read-only.

### Rebuilt-host `FORCE=1`

This project follows the shared `iac` `FORCE=1` convention. After the router
is reinstalled/reimaged, run:

```bash
make deploy HOST=router-1 FORCE=1
```

`FORCE=1` accepts the changed SSH host key after printing its fingerprint,
drops cached facts, and prunes the host-returned `vault_api_key` /
`vault_api_secret` after backing up the encrypted vault under
`backup/vaults/<host>/`; deploy then sees the missing API pair, runs the root
SSH bootstrap to create the new `iac` user/API pair and stores it in the vault.
`FORCE` is explicit and opt-in; without it a changed host key is refused
(use `FORCE=1` only after out-of-band fingerprint verification).

`make rotate [SECRET...] HOST=<host>` rotates policy-eligible vault secrets
through the running `iac` SSH account according to `rotate_policy.yml`: with no
`SECRET` it rotates all eligible keys (here the `vault_api_key`/`vault_api_secret`
`api-handler` pair), with named keys (comma or space separated, e.g. `make rotate
vault_api_key HOST=router-1`) it invokes the handler for the selected eligible
key; the API key/secret pair is rotated atomically. Operators, shared credentials
and all other keys are `rotate: never` and refused. It is the credential-rotation
path for an unchanged host and does not touch cache or host keys.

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
make deploy HOST=router-1 TAGS=netbird
make deploy HOST=router-1 TAGS=suricata
make deploy HOST=router-1 TAGS=firewall
make deploy HOST=router-1 TAGS=shaper
make deploy HOST=router-1 TAGS=acme
make deploy HOST=router-1 TAGS=captiveportal
make deploy HOST=router-1 TAGS=flow
make deploy HOST=router-1 TAGS=node_exporter,monit,syslog
```

Stop after any slice that fails and read the task message. The firewall role
asserts the live rule surface and only writes `divert-to 8000` when the
Suricata service is running; the network role asserts the assignments and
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
- [ ] xproxy failover is live: with the proxy unreachable, `configctl interface
      gateways status` marks `XPROXY` down while `/usr/local/opnsense/scripts/
      routes/gateways.php -g` keeps `XPROXY_FAILOVER` active with `WAN_PPPOE`;
      a policy-routed VLAN reaches public IPv4/IPv6 directly through WAN and
      public DNS resolves via Unbound's `forward_first` fallback (slow first
      query while the forward times out). `/usr/local/opnsense/scripts/monit/
      gateway_alert.php` exits 1 and Monit's `gateway_alert` service records
      the failure / notifies ntfy.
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
      system records remain disabled (`services.unbound.general.noregrecords: true`).
- [ ] Static host overrides (`ap-1.lan.internal`, `docker-1.prod.internal`,
      …) resolve with one canonical PTR per IP; aliases such as
      `ntopng.example.com` are A-only (`addptr: false`).
- [ ] When NetBird is enabled, `netbird.selfhosted` is forwarded to the NetBird
      embedded resolver and a peer name resolves to its overlay address from a
      LAN client; `netbird` is connected and the `wt0` interface is assigned as
      `opt9`.
- [ ] A DHCP client on a VLAN receives an address from the Dnsmasq range, its
      VLAN domain (`lan.internal`, `kid.internal`, …) and the router address as DNS;
      its lease name resolves as `<hostname>.<vlan>.internal` with a matching
      PTR through Unbound's forward to Dnsmasq (`internal` and the
      `in-addr.arpa` zones). Releasing the lease removes both records.
- [ ] The static Dnsmasq reservations (`host-1`, `workstation-1`,
      …) resolve and have PTR records immediately, before a lease is active,
      and the desktop's DHCP reservation receives its fixed address.
- [ ] DHCP option 119 publishes the internal search domains; after renewing
      its lease a client on `lan` resolves a `dev.internal` host by its bare
      name as well as its FQDN.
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
      20 of `services.unbound.cron.hours`).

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
- [ ] With `services.acme.settings.enable`: `Services → ACME Client → Certificates` shows the
      issued certificates and `Services → ACME Client → Logs` shows no renewal
      error; the portal zone uses the certificate selected by
      `services.captiveportal.zones.zone[].certificate` and a matching hostname.
- [ ] With a portal certificate: an HTTP probe receives the portal over HTTP
      (old-device fallback), while `/index.html` over HTTPS on the zone port
      serves the certificate; an RFC 8910/8908 client sees the API on HTTPS.
- [ ] The idle (60 min) and hard (24 h / 1440 min) timeouts are set, and
      `Hostwatch` is enabled/running.
- [ ] A pre-auth allowed address is reachable before login if configured.
- [ ] The guest cap applies when guest pipes/rules are declared under
      `firewall.shaper.pipes.pipe` and `firewall.shaper.rules.rule`.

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
      `ps` shows the `-d 8000` listeners and `services.suricata.general.mode=divert`.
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
      every `webgui.login: true` operator (`services.vnstat.widget`) and has data.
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
      syslog destination (UDP 5515) and `services.suricata.general.syslog_eve: true`.
- [ ] `Services → Monit → Status` shows all managed service checks `OK`;
      stopping a test daemon triggers a bounded restart and an ntfy alert.
- [ ] The Lobby dashboard matches `lobby.dashboard.widgets` (health,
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
| Host key verification failed / `REMOTE HOST IDENTIFICATION HAS CHANGED` | router reinstalled or replaced; the old `~/.ssh/known_hosts` entry remains | verify the new fingerprint, then `make deploy HOST=<host> FORCE=1`; `FORCE=1` re-pins the key, prunes the host-returned API pair and re-bootstraps `iac` |
| SSH connection times out during firmware | fresh install: SSH server disabled, or `iac` user/key missing | GUI/console: enable SSH root/password login and run `make deploy HOST=<host>` (or `FORCE=1` after a reinstall); deploy auto-bootstraps `iac` and its API pair |
| API returns 401 | vault still holds the previous installation's `iac` API key/secret | rotate with `make rotate vault_api_key HOST=<host>` (or `make deploy HOST=<host> FORCE=1` after reinstall), re-run |
| API connection refused | installer left the GUI on HTTP and `opnsense_api_port` points at 443 | console/SSH enable HTTPS (`system.webgui.protocol: https`); the transport play converges it once SSH is reachable |
| API unreachable | management VLAN/address changed | console; restore the address or the last backup; update `ansible_host` |
| WAN down | PPPoE credentials/MTU | vault credentials; re-run `TAGS=network` or fix in GUI, then verify `pppoe0` |
| No IPv6 | PD/idassoc6 | verify `interfaces.wan.pd_len` (matches the ISP delegation), `interfaces.assignments.<name>.track6_prefix_id` and `TAGS=network`; check `dhcp6c` and radvd entries |
| A dual-stack site stalls then loads | AAAA on a VLAN with no proxied IPv6 path | set `policy_routing.sources6` once the VM proxies IPv6; otherwise keep the VLAN IPv4-only (RA off on the console) |
| DHCP clients get no lease | Dnsmasq range/interface mismatch or Kea still enabled | `validate_knobs`; `configctl dnsmasq status`; check the generated `/usr/local/etc/dnsmasq.conf` ranges and that `kea` is inactive |
| DNS broken | Unbound ACL/port or local forwarder | console; `unbound-checkconf`; check the ACL, listener and `internal`/reverse forwarders to `127.0.0.1:53053` |
| A censored site answers SERVFAIL | the resolver has no proxy-side path | check `services.unbound.dots.dot` (catch-all domain/server/port) and that the proxy DNS service answers on the transit peer; the forwarder must not point at a public resolver |
| Firewall locks SSH/GUI | input rule | console; restore the backup or disable the rule |
| Portal redirects forever | pre-auth addresses/portal ports | check 8000/9000 and the walled garden |
| IDS no alerts | wrong mode or divert rules | confirm Suricata runs in the configured `pcap` or `divert` mode and client rules carry `divert-to 8000`; do not use Netmap on the `igc` trunk |
| IDS change cuts management | drop policy or over-broad divert rule | console/SSH rollback: set `services.suricata.general.mode: pcap` and redeploy `TAGS=suricata,firewall`; keep management/self rules out of divert |
| NetFlow empty | target/interface | check the collector; confirm `reporting.netflow.capture.interfaces` is the physical trunk (`lan`), not PPPoE `wan`; check `flowctl_stats.py` and `/var/log/flowd.log` |
| Announcements widget fails to load | `firmware feed` exceeds the widget's 5s AJAX timeout when the router selects a stalled IPv6 path to the forum feed | set `system.prefer_ipv4: true` and redeploy `TAGS=system`; verify `configctl firmware feed` returns within 5s and `/api/core/dashboard/product_info_feed` returns JSON |

Rollback is always a console operation; the project never automates a
configuration restore. If the management path is lost, stop and restore from
the console.

## 6. xproxy boundary

The proxy host is managed outside this repository; this project creates only the
transit interface, gateway and policy rules. The proxy path fails over automatically at runtime: dpinger moves
`XPROXY_FAILOVER`/`XPROXY_V6_FAILOVER` to the WAN backup, Unbound's catch-all
forwarder retries with `forward_first`, and Monit's `gateway_alert` check
notifies ntfy. Ansible only configures those layers; no deploy is needed when
the proxy goes down. Failover is fail-open to the direct WAN path while the
proxy is unavailable. To take the proxy out of the path permanently:

1. set `interfaces.xproxy.enable: false`;
2. run `make deploy TAGS=network,firewall` (the firewall pass drops the rules
   that reference the failover groups; a following run removes the groups and
   transit gateways);
3. verify that public traffic takes the WAN default again.

Do not add proxy installation, subscriptions or proxy configuration to this
repository. See [xproxy-transit.md](xproxy-transit.md).

## 7. Routine operations

- `make backup HOST=...` — configuration export.
- `make rotate [SECRET...] HOST=...` — rotate policy-eligible vault secrets (`rotate_policy.yml`).
- `make print HOST=...` — resolved variables (no secrets; the vault is
  decrypted only by `make view`).
- `make lint` / `make test` — local validation before a change.
- `make deploy TAGS=os` — reconcile `pkg.conf` and the sudoers drop-in over
  SSH as `iac` (NOPASSWD sudo), and set the OS/PAM account passwords; check
  pending package/base/kernel updates (`pkg upgrade -Un`, `opnsense-update
  -c`) and apply them with `opnsense-update -bkp` when
  `system.firmware.auto_update` is true. A reboot is issued only when
  `system.firmware.reboot` is true; otherwise schedule it after the run.
- The transport play runs on every deploy before the API preflight: it
  applies the SSH/webgui/identity hardening over SSH, restarts only the
  services whose settings changed. The `network` role creates the VLAN devices
  through the API and applies the logical interface assignments/descriptions,
  static IPv4 and IPv6 plan over SSH; the API-only interface summary is read
  back afterward.
- `make rotate [SECRET...] HOST=...` rotates policy-eligible vault secrets
  through the running `iac` SSH account (default: all eligible keys; here the
  `vault_api_key`/`vault_api_secret` `api-handler` pair, atomic); `make deploy
  HOST=... FORCE=1` is the rebuilt-host path (host-key accept, cache drop,
  vault API-pair prune with a backup under `backup/vaults/`, then automatic
  root SSH bootstrap).
- Review `docs/service-map.md` before adding a new service; if there is no
  official OPNsense equivalent, document the replacement first.
