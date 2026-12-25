# Services

Each section maps one OPNsense subsystem to its role and knobs. The
authoritative "what replaced what" table is [service-map.md](service-map.md).

## Dnsmasq DHCP and local DNS

OPNsense's DHCP server and local DHCP DNS are provided by **Dnsmasq** on
port 53053; **Unbound** remains the only recursive resolver on port 53. The
operator keys mirror the raw OPNsense Dnsmasq XML model: `services.dnsmasq.enable`,
`services.dnsmasq.port`, `services.dnsmasq.dhcp.{fqdn,domain,local,authoritative,default_fw_rules,enable_ra,host_ping}`,
`services.dnsmasq.dhcp_ranges`, `services.dnsmasq.dhcp_options` and `services.dnsmasq.hosts`. In particular `services.dnsmasq.no_hosts`,
`services.dnsmasq.no_resolv` and `services.dnsmasq.no_private_reverse` are the raw inverted
fields for reading `/etc/hosts`, using `/etc/resolv.conf` and forwarding
private reverse lookups; the role maps them to the collection's module
arguments when it calls the API.

- `services.dnsmasq.dhcp_ranges` — one IPv4 range per entry, using the raw fields
  `description`, `interface` (logical interface id such as `lan` or `opt1`),
  `start_addr`, `end_addr`, `lease_time`, `domain_type`, `domain` and
  `nosync` (`sync` is its inverted module argument). Ranges absent from the
  plan are removed;
- `services.dnsmasq.hosts` — the static DHCP reservations using raw `descr`, `host`,
  `domain`, `local`, `ip`, `hwaddr` (and optional raw `cnames`, `client_id`,
  `lease_time`, `ignore`, `set_tag`, `comments`, `aliases`). Entries absent
  from the plan are removed. Dnsmasq serves each reservation's A and PTR
  immediately, before a lease is active, and serves dynamic leases and their
  PTR records natively from the lease table;
- `services.dnsmasq.dhcp_options` — raw Dnsmasq DHCP option entries (`description`,
  `type`, `option`, `option6`, `interface`, `tag`, `set_tag`, `value`, `force`).
  Entries absent from the plan are removed. Option 119 (`value` as a
  comma-separated search-domain list, `force: true`) publishes the internal
  domain search list so bare hostnames such as `ws-dev-2` resolve across
  VLANs from clients whose primary DHCP suffix is another VLAN domain;
- `services.dnsmasq.dhcp.host_ping` is exposed directly as a raw knob (the collection
  module does not expose it); it stays `false` on the reference host, so
  Dnsmasq does not ping-probe an unused address before offering it;
- `dnsmasq_option` — the RFC 8910 Captive Portal API option (DHCP option 114)
  on the captive portal VLAN interface when `captiveportal` is enabled with a
  `servername`. The option value is `captiveportal_captive_api_url`; its
  description `Captive Portal API` is reserved and preserved by the option
  prune.

Each VLAN range sets its own domain (`lan.internal`, `kid.internal`, …),
mirroring the OpenWrt dnsmasq `option domain` / `dhcp_option 15`. The base
suffix is `services.dnsmasq.dhcp.domain` (normally `system.domain`, `internal`); the
derived `network_vlan_domains` map is the single `<vlan>.<system.domain>`
source used by the ranges and validation. The role derives the Unbound local
forwarders from the plan: the base domain (`internal`) plus one reverse zone
per range VLAN (`10.0.10.in-addr.arpa`, …), all forwarded to
`127.0.0.1:53053`. Because the `internal` forwarder catches every local name,
unknown `.internal` names return NXDOMAIN from Dnsmasq instead of leaking to
the proxy-side upstream resolver.

Stateful DHCPv6 is intentionally not configured: the ranges are IPv4, and
`../openwrt-iac` also sets `dhcpv6 disabled` on every interface; IPv6
addressing is RA/SLAAC plus the tracked DHCPv6-PD prefix.

The local service zone (`services.unbound.hosts.host` wildcard entry, for example
`hostname: "*"`, `domain: lan.example.com`, `rr: A`, `server: ...`) is
served by Unbound, so clients get the internal service name without a second
resolver. The record is authoritative for A and returns authoritative NODATA
for AAAA; the whole parent domain is not claimed.

The OpenWrt dnsmasq static hosts are served by Unbound host overrides
(`services.unbound.hosts.host`); the Dnsmasq reservations cover only the DHCP clients
that need a fixed lease (for example HA, printer, workstation, laptop, Apple
TV and TV). The committed example uses locally administered placeholder MACs;
the real host copy carries the actual MACs. Static infrastructure names (the
router, AP, PVE, storage, docker, proxy VM and dev VMs) use Unbound host
overrides or their own addresses instead of DHCP reservations.

The `dnsmasq` role also disables the Kea DHCPv4 server and the Kea DDNS agent
if they are enabled, so Dnsmasq is the sole DHCP server and no competing DHCP
or DDNS configuration remains active.

Validation: each range must name a declared logical interface, its start and
end addresses must be inside that VLAN's subnet with start ≤ end, and its
`<vlan>.<system.domain>` domain must match the interface's VLAN; each
reservation's host and domain must be valid, its addresses must belong to the
matching VLAN subnet with no duplicate IP or MAC, and its hardware addresses
must be valid MACs. DHCP options must name a declared interface (when set),
carry `option` or `option6` 1..255, use `set_tag` without `interface`/`tag`
for `match`, and option 119 must carry a comma-separated list of valid
domains. Range, reservation and option descriptions must be unique.

## Unbound DNS and DNSBL

The operator keys mirror the raw `OPNsense/unboundplus` XML tree:
`services.unbound.general.*`, `services.unbound.advanced.logqueries`,
`services.unbound.advanced.privatedomain`, `services.unbound.acls`,
`services.unbound.dnsbl.blocklist`, `services.unbound.hosts.host` and `services.unbound.dots.dot`.

`services.unbound.advanced.privatedomain` is a list of public zones whose
authoritative records may point at private addresses; Unbound's DNS rebinding
protection would otherwise strip those answers. Exempt a zone here instead of
adding a wildcard host override for a public zone, because a local wildcard
zone shadows the same zone's SOA/TXT records and breaks ACME DNS-01 validation.

`services.unbound.general` configures the resolver: `enable`, `port`, `stats`,
`active_interface`, `dnssec`, `dns64`, `regdhcp: false`,
`regdhcpstatic: false`, `noreglladdr6: true`, `noregrecords: true`,
`cacheflush: true`, `local_zone_type: transparent` and
`outgoing_interface`. `regdhcp: false` and `regdhcpstatic: false` keep Unbound
from registering Kea leases: Dnsmasq serves the DHCP leases and reservations
natively. `local_zone_type: transparent` is required because OPNsense always
emits `local-zone: "<system.domain>" <local_zone_type>` (`internal`): a
`static` local zone answers NXDOMAIN for every name under `internal` and
shadows the local forwarders to Dnsmasq. With `transparent`, Unbound answers
the static local data first, forwards the local `internal` domain and the
reverse zones to Dnsmasq on `127.0.0.1:53053`, and keeps the proxy-side
catch-all forwarder for public names.

`services.unbound.hosts.host` serves every static host row using `enable`,
`hostname`, `domain`, `rr` (`A`, `AAAA`, `MX`, `TXT`), `server`, `mxprio`,
`mx`, `ttl`, `txtdata`, `addptr` and `description` (the OpenWrt dnsmasq
`hosts` list: AP, PVE, workstation, storage, docker, proxy VM, dev VMs and the
wildcard service endpoint). Static names therefore need no DHCP reservation.
The pinned `oxlorg.opnsense.unbound_host` module has no `addptr` field and the
collection name changes are translated in the role; the flag is aligned
through the raw `set_host_override/<uuid>` API.

The local service zone is an explicit wildcard host row in
`services.unbound.hosts.host`: `hostname: "*"`, `domain: lan.example.com`,
`rr: A`, `server: ...`; every `*.<fqdn>` name (for example
`nextcloud.lan.example.com`) resolves to the same address, with
authoritative AAAA NODATA. The parent domain is not claimed. This is the
OPNsense equivalent of the OpenWrt dnsmasq
`address=/lan.example.com/…` rule and is what serves the Docker
services behind `*.lan.example.com`.

The role does not create per-VLAN router host overrides.
`services.unbound.hosts.host` is the explicit static host list.
`services.unbound.general.noregrecords: true` suppresses the automatic
`<system_hostname>.<system_domain>` / short `<system_hostname>` records and
automatic system PTRs for all active interfaces. The explicit
`services.unbound.hosts.host` entry `router-1.internal -> 192.0.2.1` preserves the
canonical router A and PTR.

Unbound host overrides add one PTR per IP: OPNsense keeps a `$ptr_records`
set and logs `PTR record already exists for ...` when a later host override
uses an IP that already has a PTR. The role therefore sets each host entry's
`addptr` explicitly: canonical names keep `addptr: true`
(`router-1.internal`, `portal.example.com`, `docker-1.prod.internal`,
…), while aliases such as `ntopng.example.com` and the wildcard service
endpoint use `addptr: false`. Best practice is one canonical name per IP with
PTR enabled; other names are aliases or A-only records.

Dynamic lease and reservation records are handled by the official Dnsmasq
DHCP+DNS connector: Dnsmasq owns `services.dnsmasq.hosts` and its lease table, and
Unbound forwards local zones to it. No lease-file crawler or Kea-to-Unbound
sync script is used; Kea and its DDNS agent stay disabled.

The AdGuard Home replacement is **Services → Unbound DNS → Blocklists**. The
operator policy list mirrors the raw XML tree under
`services.unbound.dnsbl.blocklist`:

- each entry is `enable`, `description`, `type` (predefined provider list
  `oisd0`/`oisd1`/`oisd2`, `hgz001`…`hgz022`, `ag`, `el`, `ep`, `nac`, `sb`,
  `yy`, or custom `lists` URLs), `allowlists`, `blocklists`, `wildcards`;
- per-source-net policies use raw `source_nets` CIDRs (the `strict` policy
  applies the larger lists to the `kid` and `guest` subnets; `lan`/`prod` use
  the default policy);
- NXDOMAIN or redirect to the configured IPv4 address per policy
  (`services.unbound.dnsbl.blocklist[].nxdomain` / `.address`, default `false` /
  `0.0.0.0`);
- the AdGuard allowlist: the current AdGuard Home config has no user rules, so
  `allowlists` starts empty; add operator-specific exceptions in the real host
  copy;
- a daily `Update Unbound DNSBLs` cron job (`services.unbound.cron`) at
  `services.unbound.cron.minutes`/`services.unbound.cron.hours` and a follow-up
  `unbound restart` at minute 20 of that hour, because the list is loaded at
  resolver start and the update alone does not make new entries active
  immediately;
- an ACL under `services.unbound.acls` (`default_action` plus `acl[]` rows with raw
  `name`, `action`, `networks`; an empty `networks` list derives the local VLAN
  networks) that allows recursion only from the local VLANs.

There is **no official AdGuard Home plugin**. If the operator explicitly
needs its per-query UI, the community `os-adguardhome-maxit` package can be
installed from the third-party repository, but it is unsupported and must keep
the same per-VLAN policy. It is not part of the default convergence.

`services.unbound.dots.dot` also carries explicit domain forwarders such as
`netbird.selfhosted` to the NetBird embedded resolver at the second-to-last
address of the overlay network. The role applies every enabled `type: forward`
entry with a non-empty `domain` and `server`, and includes those domains in its
prune allowlist.

### Proxy-side resolution

Direct recursion cannot resolve censored names: the ISP path returns altered
answers and DNSSEC rejects them, so `www.youtube.com`, `steamcommunity.com` or
`www.facebook.com` answer `SERVFAIL` while domestic names resolve normally. The
fw4 design forwarded the resolver to the DNS service on the proxy host (the
xproxy transit peer, port 53535); the OPNsense equivalent is Unbound's
catch-all forwarder entry in `services.unbound.dots.dot` with an empty `domain` and
`port: 53535`, targeting that peer. An empty `server` derives the xproxy
transit peer; the entry is effective only while `interfaces.xproxy.enable` is
true. The role keeps the local DHCP forwarders as extra `dots.dot` entries
generated from the Dnsmasq plan.

The proxy host's DNS service owns its upstream split: domestic names resolve
through the direct resolver, every other name through the proxy path, and the
local suffixes (`internal`, `lan`, `home.arpa`, ...) back to the router. Unbound
keeps its local zones, host overrides and DNSBL ahead of the forwarder. The
catch-all entry sets `forward_first: true` (the raw field
`services.unbound.dots.dot[].forward_first`), which makes Unbound fall back to direct
recursion when the proxy-side forwarder fails; local DHCP/reverse and NetBird
forward zones stay separate and keep their own targets. The role writes the
flag through `unbound/settings/setForward` because the collection's
`unbound_forward` module does not expose it. With the proxy off (or the
catch-all entry disabled) the entry is removed and Unbound falls back to
direct recursion, which resolves domestic names and returns `SERVFAIL` for the
censored set again.

DNSSEC validation follows `services.unbound.general.dnssec` (group default `true`; the
committed example host sets `false`, matching its fw4 AdGuard
`services.dnsmasq.dnssec: false`). With validation off, for unsigned delegations the
proxy DNS service returns a NODATA answer without the NSEC3 proof, and Unbound's
validator would reject forwarded answers it cannot prove insecure (`NSEC3s for
the referral did not prove no DS` -> `SERVFAIL`). The upstream integrity comes
from the DoH transports instead, and local zones stay authoritative.

Query logging is off by default (`services.unbound.advanced.logqueries: false`). Enable
it only for reporting; cap retention on the receiver.

### mDNS repeater

`mdns_repeater` installs `os-mdns-repeater`, enables the service on the
selected VLAN interfaces and reconfigures it through the plugin's MVC API. The
repeater bridges multicast DNS between subnets without routing unicast
traffic; it is used so LAN clients can discover services (for example
AirPrint printers) on the `iot` VLAN. The interface list is resolved through
the VLAN plan (`lan` and `iot` map to the live OPNsense interface ids), must
contain 2..5 distinct interfaces, and is applied together with
`services.mdns_repeater.enablecarp` (default `false`) and an optional IPv4 blocklist of
up to 16 client networks. Because the repeater uses normal UDP sockets to the
IPv4 mDNS multicast group on port 5353, the firewall slice also allows UDP 5353
from each selected VLAN to the `MDNS` alias; without those rules the packets are
dropped before the daemon can receive or repeat them. When disabled and the
plugin package is installed, the slice clears the plugin's enabled/enablecarp/
blocklist settings, reconfigures the service to disabled and stops it; the
plugin package stays installed.

### ACME certificate

`acme` installs the official `os-acme-client` plugin (`acme.sh` backend),
enables its automatic renewal cron job, and configures one DNS-01 account,
validation and a catalogue of certificates. The operator keys mirror the raw
`OPNsense/AcmeClient` XML tree: `services.acme.settings.{enable,autoRenewal,logLevel}`,
`services.acme.accounts.account[]`, `services.acme.validations.validation[]` and
`services.acme.certificates.certificate[]`. Credentials live only in the vault:
`vault_acme_dns_api_key`, optional `vault_acme_dns_api_secret`,
`vault_acme_dns_api_email` and `vault_acme_dns_api_account_id`.

Account keys are `enable`, `name`, `email` and `ca` (`letsencrypt`,
`letsencrypt_test`, `zerossl`, ...). Validation keys are `enable`, `name`,
`method: dns01`, `http_service`, `tlsalpn_service`, `dns_service` (for example
`dns_cf`, `dns_ali`, `dns_dp`, `dns_dgon`, `dns_aws`) and `dns_sleep` (seconds
to wait after setting the TXT record, `0` = public DNS polling).

Each `services.acme.certificates.certificate[]` entry uses the raw certificate fields:

| Key | Meaning |
| --- | --- |
| `enable` | whether the plugin manages/issues this certificate |
| `name` | primary FQDN (the certificate `name`), required when enabled |
| `altNames` | additional DNS SANs |
| `account` | account `name` reference |
| `validationMethod` | validation `name` reference |
| `keyLength` | `key_2048`, `key_3072`, `key_4096`, `key_ec256`, `key_ec384` |
| `renewInterval` | days between renewal attempts, 1..5000 |
| `autoRenewal` | enable renewal for the certificate |

Example:

```yaml
services:
  acme:
    settings:
      enable: true
      autoRenewal: true
      logLevel: normal
    accounts:
      account:
        - enable: true
          name: opnsense-iac
          email: ""
          ca: letsencrypt
    validations:
      validation:
        - enable: true
          name: acme-dns01
          method: dns01
          http_service: opnsense
          tlsalpn_service: acme
          dns_service: dns_cf
          dns_sleep: 0
    certificates:
      certificate:
        - enable: true
          name: portal.example.com
          altNames: []
          account: opnsense-iac
          validationMethod: acme-dns01
          keyLength: key_ec256
          renewInterval: 60
          autoRenewal: true
```

The role supports the providers mapped in `roles/acme/vars/main.yml`;
credentials map generically by provider (`vault_acme_dns_api_key` is the
token/API key and `vault_acme_dns_api_secret` the paired secret when the
provider needs one). It signs each enabled certificate through DNS-01, imports
it into the trust store and attaches the captive portal restart automation only
to the certificate selected by `services.captiveportal.zones.zone[].certificate`. A
wildcard certificate (`name: "*.example.com"`) can be shared by the captive
portal, ntopng HTTPS, and the operator-owned WebGUI certificate; the ntopng
binding resolves the Trust certificate by exact `refid` or the certificate's
exact name/description (including `<name> (ACME Client)`), so the portal and
ntopng references must match that certificate name.

Captive Portal binding is explicit through the certificate `name`:

```yaml
services:
  captiveportal:
    zones:
      zone:
        - certificate: portal.example.com
          servername: portal.example.com
```

`services.captiveportal.zones.zone[].certificate` selects the ACME certificate `name`;
`servername` is optional (when empty it derives from the selected certificate's
primary domain) but when set must match the certificate primary domain or one
of its `altNames`. The role looks up the selected ACME certificate's Trust
Store `certRefId` and writes it to OPNsense's internal
`services.captiveportal.zones.zone[].certificate` field. Missing/unissued certificates
or hostname mismatches fail before the zone is updated. The certificate must
be publicly trusted for iOS/Android captive portal API checks. The portal
domain must resolve to an address reachable by the guest before authentication
(add a `services.unbound.hosts.host` override or internal A record when required).

When the portal has a certificate, the `captiveportal` role patches OPNsense's
upstream `lighttpd-zone.conf` template (backup saved as `.orig`) so HTTP
clients that do not use the RFC 8910/8908 API still get the portal over HTTP
on port 9000+zoneid, while the HTTPS portal/API on 8000+zoneid keeps the
certificate. This gives older devices automatic HTTP fallback; the patched
template fails loudly if an OPNsense upgrade changes the expected blocks.

## Captive portal — built-in (voucher authentication)

openNDS is Linux-only and unavailable. The `captiveportal` role creates a built-in
Captive Portal zone on the `guest` VLAN and configures its voucher
authenticator:

- `services.captiveportal.voucher` creates a `Voucher` authentication server
  (`name`, default `Vouchers`, `refid: vouchers`, `type: voucher`) in
  `System → Access → Servers` using the legacy `system.authserver` config
  (the REST API has no auth-server endpoint), with `simplePasswords: true`, an
  8-character voucher code (`usernameLength: 8`) and `passwordLength: 0` for
  passwordless single-code vouchers. Set `passwordLength` to a positive value to generate
  username+password pairs instead (use the built-in two-field template or a
  two-field custom template in that case);
- the `Guest` zone authenticates with that server (`authservers: Vouchers`),
  so the portal is no longer splash-only and guests must enter a voucher;
- the managed `Voucher` template (`services.captiveportal.zones.zone[].template: Voucher`) is a
  self-contained shadcn-style page with a system light/dark palette, an
  explicit English/中文 selector, a terms dialog, and Account / Access code
  tabs (the Account tab posts `user/password`, the Access code tab posts
  `user=<code>, password=""`); after authentication it shows the shadcn
  connected view with Online status, Start browsing, the 3-second countdown
  and Disconnect, then navigates to the validated `redirurl`. When the portal
  is opened directly with no `redirurl` (iOS does this when the Dnsmasq DHCP option 114
  advertises the RFC 8908 Captive Portal API), the page falls back to a normal
  platform landing page (`https://www.apple.com/` on Apple,
  `https://www.google.com/` on Android, `https://www.microsoft.com/` on
  Windows, `https://www.mozilla.org/` otherwise). It intentionally never
  navigates to a captive-probe URL such as `captive.apple.com/hotspot-detect.html`:
  that address is itself the literal “Success” page, so redirecting to it makes
  the Success page pop up after login. The full navigation from Start browsing
  or the countdown makes iOS re-query the RFC 8908 API (`captive:false`), close
  the Captive Network Assistant and continue to a normal page. The voucher is saved in
  `/conf/vouchers_vouchers.db` with hashed passwords only;
- `services.captiveportal.local_auth.enable` adds OPNsense's built-in `Local Database`
  authentication server to the zone, so the Account tab works with local
  username/password. It shares `config.xml` local users with the firewall GUI,
  so create dedicated unprivileged users rather than reusing administrator
  accounts. `services.captiveportal.local_auth.authEnforceGroup` restricts logins to one local
  group; the group must already exist (the role fails when missing and never
  creates or edits it). OPNsense's Voucher connector always returns
  `groupAllowed=false`, so that option can only be combined with vouchers
  disabled (validated before a run);
- `concurrentlogins: true` allows the same voucher on multiple devices;
  `roaming: true` and `services.captiveportal.hostwatch.general.enable: true` keep IPv6/multi-IP clients
  working;
- `hardtimeout: 1440` minutes and `idletimeout: 60` minutes bound each
  session; the voucher `validity` starts on first login and the optional
  `expirytime` stops the voucher even while unused;
- pre-auth allowed addresses (the walled garden) from
  `services.captiveportal.walled_garden.addresses` plus
  `services.captiveportal.zones.zone[].allowedAddresses`; allowed MACs in
  `allowedMACAddresses`; and the portal's automatic firewall rules
  (`disableRules: false`);
- optional guest bandwidth through the `shaper` guest pipes.

The zone is applied through `captiveportal/settings/add_zone` / `set_zone`.
The Hostwatch setting is managed through `hostdiscovery/settings` and its
service through `hostdiscovery/service`. The auth server is written via the
SSH PHP helper because the REST API does not expose it; the role reads back
its idempotent `changed`/`unchanged` result and never rewrites an existing
refid (the refid names the voucher SQLite database).

Create vouchers in **Services → Captive Portal → Vouchers** after the server
is configured: choose Validity (for example `1 day`), Expires in (`never` or
a cutoff), Number of vouchers and a Groupname, then click Generate. With
`password_length: 0` the Voucher column is the single code the guest types on
the portal; the CSV download is the only plaintext record (for
`password_length > 0` it also carries the paired password). Keep it offline
and hand out one code per guest. Vouchers generated before switching to
`password_length: 0` keep their old username+password hash and must be
regenerated in a new group. Remove group/expired vouchers from the same
page. The built-in template is generic (username + password) and its
password input has the HTML `required` attribute, so a browser blocks an
empty submit even though the voucher backend accepts an empty password; the
managed `Voucher` template is the matching single-code form. A publicly trusted
certificate plus `services.captiveportal.zones.zone[].servername`, Dnsmasq DHCP option 114 and an RFC
8908/8910 capable client are only needed for the modern portal API; forced
HTTP/HTTPS redirection works without them.

**Differences from openNDS:** FAS (forward authentication service),
themespec, BinAuth and the openNDS voucher database are not available. The
OPNsense portal is pf-based and integrated; its own voucher manager replaces
the openNDS voucher flow. The openNDS portal port maps to the built-in portal
ports (8000 HTTPS, 9000 HTTP fallback); there is no FAS rule.

## IDS — Suricata

OPNsense's IDS/IPS engine is **Suricata**, not Snort 3. The `suricata` role:

- installs the selected ruleset plugins
  (`os-intrusion-detection-content-et-open`, optionally
  `os-intrusion-detection-content-snort-vrt`,
  `os-intrusion-detection-content-et-pro`, and `os-etpro-telemetry` when
  `services.suricata.rulesets.etpro_telemetry.enable` is true); commercial ET Pro
  (`services.suricata.rulesets.et_pro.enable: true`) is exclusive with both
  `services.suricata.rulesets.et_open.enable` and
  `services.suricata.rulesets.etpro_telemetry.enable`; ET Open and ET Pro Telemetry
  are also mutually exclusive because they share the ET SID namespace and
  duplicate 14,910 SIDs, while Snort VRT is an independent optional source;
- gives every ruleset source an `enable` flag and a `disabled_rulesets` list
  of rule filenames to exclude (`et_open.*`, `snort_vrt.*`, `et_pro.*`, and
  the bare filenames under `ET telemetry/`); the role converges each source’s
  metadata rows to the desired per-file state, enabling only the listed files
  not disabled and disabling previously enabled files that are now excluded;
- selects the mode with `services.suricata.general.mode`: `pcap` (alert-only IDS), `divert`
  (inline IPS through `ipdivert`, the default and the mode run on this
  router), or `netmap`. Divert sets `services.suricata.general.divert_listeners` (4 on the 4-core N100)
  and receives traffic from firewall `divert-to 8000` rules. Netmap uses the
  netmap driver rings but breaks the `igc` trunk path on this router, so it is
  not used here;
- attaches `divert-to 8000` to the client-facing internet rules: the IPv4
  floating `XPROXY-Policy-Route`, each IPv6 `XPROXY-Policy-Route-v6-<VLAN>`,
  and the guest direct rule `GUEST-to-WAN-TCP-UDP`. The firewall role reads
  the live IDS service status first and omits `divert-to` unless Suricata is
  running, so the Suricata slice must precede the firewall slice (and a
  standalone firewall run before Suricata warns instead of blackholing
  traffic). Management/self rules, local inter-VLAN rules and the xproxy
  egress leg stay outside the divert path, so a Suricata restart cannot lock
  out SSH/GUI and proxied flows are not inspected twice;
- leaves `services.suricata.policies` empty by default, so alert rules do not block; the
  built-in `drop` rules (including the OPNsense EICAR test rule) still block
  inline, and a drop policy can be added once the false-positive policy is
  proven;
- enables ET Open by default; Snort VRT and ET Pro stay off until an oinkcode
  is stored, so their rulesets are expected to remain “not installed”; the ET
  Open plugin is **not redundant** with ET Pro Telemetry: it supplies the
  complementary ET Open categories that telemetry does not populate (for
  example the telemetry `drop.rules`/`compromised.rules`/`botcc.rules` files
  are empty stubs while `et_open.*` has the rules). Because their overlapping
  rules reuse SIDs, enabling both sources is rejected before deployment;
- gates every ruleset deployment on duplicate SIDs: knob validation rejects
  ET Open + ET Pro Telemetry (and commercial ET Pro with either ET source)
  before any device change, then the role scans every selected enabled
  `.rules` file (after content packages are installed) and fails fast with the
  duplicate `GID:SID` and file/line pairs if two active rules collide, before
  toggling rulesets, reloading the engine or starting the rules update;
- stores a Snort VRT oinkcode, commercial ET Pro oinkcode, and ET Pro
  Telemetry token through the documented `ids/settings/set_rulesetproperties`
  endpoint (the vault values are never logged); the free ET telemetry ruleset
  categories are enabled only once `vault_suricata_etpro_telemetry_token` is set;
  the telemetry token comes from the OPNsense shop and is distinct from a
  commercial ET Pro oinkcode;
- enables Snort VRT and ET Pro categories only after their vault oinkcode is
  present, and ET telemetry categories only after
  `vault_suricata_etpro_telemetry_token` is present; `disabled_rulesets` works
  for all four sources (for example `emerging-info.rules` for ET telemetry or
  `snort_vrt.web-attacks.rules` for Snort VRT); the default empty list enables
  all available categories of an active source;
- sets `services.suricata.general.LogPayload` (default `false`) for Suricata's `LogPayload`
  option; enable it only for packet-level troubleshooting because capturing
  alert payloads increases log volume and stores sensitive data;
- sets `services.suricata.general.syslog_eve` (default `false`; `true` on the reference host) for
  Suricata's EVE-over-syslog output; `system.logging.destinations.destination[]` forwards the EVE stream as a second
  destination to the OpenSearch Fluent Bit receiver while `syslog` keeps the general
  syslog stream for Alloy/Loki;
- disables the noisy signatures listed in `services.suricata.disabled_sids` and applies
  `services.suricata.policies`;
- uses OPNsense's built-in `ids rule updates` cron job for scheduled ruleset
  refreshes, and triggers the same update on a fresh host or after a ruleset
  or credential change so the engine does not start with zero signatures.

The Download tab's “Download & Update Rules” action updates every enabled,
installed ruleset immediately; the cron job only refreshes them later. A
ruleset that stays “not installed” after a download normally needs a
subscription oinkcode or its content package. There is no separate per-row
install button. OPNsense has no native ntfy integration; forward Suricata's
syslog/EVE output to the central receiver and fan it out to ntfy there.

### Rule source selection

| Source | Coverage | Noise / quality | Suricata compatibility | Load / memory | Updates / license | Maintenance | Overall |
| --- | --- | --- | --- | --- | --- | --- | --- |
| ET Open | Very high: broad core categories (~53k unique SIDs on this host) | Medium: noisy feeds need `disabled_sids` | Native Suricata format | Highest load of the ET trio (large ruleset) | Free plugin, no token; regular updates | Low | Strong default breadth |
| ET Pro Telemetry | Medium: curated telemetry subset (~23k unique SIDs; ~15k overlap ET Open, ~8k additional) | Higher signal-to-noise, smaller threat-focused set | Native Suricata format | Lowest memory/CPU | Free token required, telemetry-tier terms; regular updates | Low; gate rejects pairing with ET Open | Best choice for low-load or telemetry subscribers |
| Snort VRT | Medium-high: adds ~11k unique SIDs as the third source (~64k combined with ET Open) | Lower: legacy/policy categories need tuning | Snort 2.9 syntax parsed by Suricata; some rules unsupported or failing `suricata -T` and require `disabled_sids` | Additional rule load on top of ET | Oinkcode required (registration/subscription); verification and tuning | Medium | Best used as an add-on, not the primary |

Recommended combinations:

- **Default on this router:** ET Open + Snort VRT (current plan). Maximum
  coverage with no duplicate-SID conflict; accept the extra memory/CPU and
  tune `services.suricata.disabled_sids`/`disabled_rulesets` if latency grows or noisy
  categories flood alerts.
- **Lightweight/quality-first:** ET Pro Telemetry (+ Snort VRT if extra
  coverage is needed). Lower load and noise; keep ET Open disabled.
- **ET Open and ET Pro Telemetry are rejected together by the pre-deployment
  duplicate gate:** their 14,910 shared SIDs make `suricata -T` fail and the
  role refuses the combination before applying it. Commercial ET Pro (paid
  oinkcode) replaces both ET sources and can run alongside Snort VRT.

The Snort VRT plugin downloads **Snort 2.9** `.rules` files; Suricata loads
them through its Snort-compatibility parser. OPNsense does not convert them.
Snort 3 rules and SO rules are not used, and unsupported rules are skipped.

Output: the EVE log is forwarded through the second
`system.logging.destinations.destination[]` entry (OpenSearch Fluent Bit receiver)
to Fluent Bit UDP 5515 and indexed as `suricata-*`; the legacy alert syslog
stays on the first `system.logging.destinations.destination[]` entry to Alloy/Loki. Fluent Bit strips the
RFC3164 wrapper, parses the JSON EVE payload, enriches it with DB-IP GeoIP and
writes the daily `suricata-*` index. Suricata statistics are exposed by the
IDS plugin; the Snort3-specific `engine-metrics.py` is not copied.

## Flow accounting — NetFlow, Insight, vnstat

The `flow` role:

- enables **Reporting → NetFlow** on the physical LAN trunk
  (`reporting.netflow.capture.interfaces: [lan]`, resolved to the trunk NIC) with version
  `v9`. `reporting.netflow.capture.targets` defaults to `[]`, so the only destination is the
  local `127.0.0.1:2056` Insight collector; set explicit targets only when an
  external NetFlow collector exists. OPNsense's netgraph NetFlow implementation
  cannot capture PPPoE `wan` (`pppoe0`), so the trunk is the capture point that
  sees all VLAN-tagged client traffic;
- enables local collection so **Reporting → Insight** provides the
  per-host/protocol view that nlbwmon provided on OpenWrt;
- sets active/inactive timeouts and reconfigures the service after a change;
- installs `os-vnstat` and configures the plugin through its MVC API
  (`vnstat/general/get|set`) with the enabled flag, the tracked interfaces and
  the month rotation day (`services.vnstat.month_rotate`), then regenerates the
  template and starts the daemon. The plugin's WebUI (`Services → VnStat`)
  shows the hourly, daily, monthly and yearly totals. `services.vnstat.interface`
  defaults to `[wan]` (`wan` resolves to `pppoe0`). The selected interface list
  controls the daemon's `Interface` lines in `vnstat.conf` (the combined
  `Services → VnStat` statistics); it does not filter the Lobby `Vnstat
  Traffic` widget, which independently lists interfaces from the vnstat
  database via `/api/vnstat/service/interface_list` (`vnstat --dbiflist 1`).
  Because OPNsense stores all interfaces in one `vnstat.db`, interfaces from
  an earlier wider selection stay in that list with stale data until the
  database is reset.
- `services.vnstat.widget: true` (the default) adds the **Vnstat Traffic** widget
  to every managed operator account whose `webgui.login` is true (`iac` and
  the admin account when both are enabled; if several are true, all are
  written). Set it to `false` to remove only that widget. Access it from
  **Lobby → Edit Dashboard → Add Widget → Vnstat Traffic** or directly on the
  dashboard; it displays the tracked interfaces and its period selector.

### Dashboard layout

OPNsense stores each user's dashboard layout as a base64-encoded JSON value in
`<system><user><dashboard>` inside `config.xml`. It contains the widget
instances (`id`/`type`, `x`, `y`, `w`, optional `h` and per-widget options),
dashboard `options` and responsive `layouts`. An empty value means "use the
built-in default layout".

The project manages it declaratively for every managed account with
`webgui.login: true` through `lobby.dashboard.widgets`. Each entry
accepts `id`/`type`, `x`, `y`, `w`, optional `h`, `minW`, `sizeToContent`, and
a `widget` mapping for component-specific options. The default template in
`inventory/group_vars/all/lobby.yml` and the committed example mirror the
current 12-column layout: system/memory/disk/interface statistics/firewall on
the top row, CPU/gateways/interfaces/traffic and vnstat below, then services,
firewall states, announcements, certificates, the lease widget, live log, memory
buffers, monit, swap, ET telemetry and thermal sensors. Populated per-host
options (the selected gateway list and thermal sensor name) live in
`inventory/host_vars/<host>/main.yml`.

Existing per-widget options such as the vnstat refresh interval and the live
log source/severity are preserved across layout updates. The `vnstat` entry is
included only while `services.vnstat.enable` and `services.vnstat.widget` are
true (`flow_vnstat_widget_enable`);
`etpro_telemetry` follows `services.suricata.rulesets.etpro_telemetry.enable`. Set
`lobby.dashboard.widgets: []` to leave the user layout unmanaged and keep the
built-in OPNsense default. The layout is applied by the `system` role; the
`flow` role also ensures the vnstat widget is present on every matching GUI
account when it runs alone.

nlbwmon does not exist on OPNsense. Insight/NetFlow sees **routed** client
traffic captured on the physical LAN trunk; it does not see same-VLAN switched
traffic or traffic originated by the router itself.

## ntopng — optional

`services.ntopng.general.enable: false` by default. When enabled, the role installs
`os-ntopng` + `os-redis` and starts both services. The UI is restricted to the
management VLAN by the `LAN-Allow-ntopng` rule; enable it only after setting
HTTPS, a non-default port and an alert retention window. The pinned collection
has no ntopng settings module, so the role drives the plugin's own REST API for
the raw `services.ntopng.general.interface`, `httpport`, `httpsport`, `cert` and
`dnsmode` fields, and the ntopng HTTP API for the
admin password, `services.ntopng.retention_days` (alert retention via the preferences
API), the `ntfy` webhook endpoint and its alert recipient. Alert delivery is
enabled with `services.ntopng.alerts.enable` and posts to the configured ntfy topic
using `vault_ntfy_admin_password`; `min_severity` filters the recipient. The
role downloads `GeoLite2-City.mmdb` and `GeoLite2-ASN.mmdb` directly on the
router into `/usr/local/share/ntopng/httpdocs/geoip/` and reconfigures ntopng
when they are missing, too small, older than 30 days or the source in
`services.ntopng.geoip` changes. The field is set to the P3TERX project URL
(`https://github.com/P3TERX/GeoLite.mmdb`), which the role resolves to
`https://raw.githubusercontent.com/P3TERX/GeoLite.mmdb/download/` plus
`GeoLite2-City.mmdb` or `GeoLite2-ASN.mmdb`; there is no automatic mirror
fallback. If direct access to `raw.githubusercontent.com` is unstable, set
`services.ntopng.geoip` explicitly to a proxy-prefixed base URL (with `<filename>`
appended) or a `{filename}`/`{file}` template, for example
`https://gh-proxy.com/https://raw.githubusercontent.com/P3TERX/GeoLite.mmdb/download/`.
If it points to `download.maxmind.com`, the role automatically builds the
official City/ASN tar.gz URLs with `vault_maxmind_license_key`. The role
records a source/key fingerprint and the control node does not fetch or copy
the databases. The OPNsense `os-ntopng` plugin ships no downloader and exposes
no GeoIP URL setting; the installed `ntopng` package includes
`/usr/local/bin/ntopng-geoip2update.sh`, which reads `LicenseKey` from
`/usr/local/etc/GeoIP.conf` and only fetches the official MaxMind City/ASN
archives, so the role keeps its own downloader for configurable `services.ntopng.geoip`
URLs. The role also patches ntopng's external-link handler so
`a.ntopng-external-link` links open directly in a new tab with
`noopener noreferrer` instead of showing the confirmation dialog, restarts
ntopng when the patch changes so the static-asset cache epoch changes, and
fills the About page's unresolved `%{maxmind_url}` placeholder so the MaxMind
link opens `https://www.maxmind.com` instead of an internal 404.
`services.unbound.hosts.host` contains the local `ntopng.<domain>` A record (for example
`ntopng.example.com -> 192.0.2.1`) so the GUI is reachable as
`https://ntopng.<domain>:<services.ntopng.general.httpsport>` with the shared wildcard
certificate. The N100 shares RAM with Suricata, Unbound and the shaper and
ntopng has no memory-cap setting, so leave it disabled unless the memory
budget is monitored.

## NetBird client

The `netbird` role manages the `os-netbird` client plugin through its raw API
using the exact config.xml hierarchy under `vpn.netbird.settings` and
`vpn.netbird.authentication`: `general.{enable,wireguardPort,ipmapping}`,
`firewall.{allowConfig,blockInboundConnection}`, `ssh.*`,
`dns.enable`, `routing.{accessLan,acceptClientRoutes,acceptServerRoutes}`,
`postquantum.{enableRosenpass,rosenpassPermissive}` and
`syslog.logLevel`. The enrollment key is the encrypted-vault
`vault_netbird_setup_key`, written into `authentication.setupKey` only while the
peer is disconnected or its management URL changes.

The client runs in NetBird mode with the built-in policy firewall and LAN
forwarding enabled, DNS management disabled, and `acceptClientRoutes: false`.
After the peer connects, the role assigns `wt0` to `opt9` over SSH and
reconfigures it. `firewall.nat.outbound` contains `NAT-NetBird` on `opt9`
(empty `target` uses the interface overlay address) so LAN hosts on `prod` use
the OPNsense home-router peer; `WAN-Allow-NetBird` allows WireGuard UDP `51820`
for direct peer connections. The `services.unbound.dots.dot` forwarder for
`netbird.selfhosted` resolves NetBird peer names for LAN hosts. The project-only
`vpn.netbird.overlay_network` (IPv4 CIDR, empty when unused) is derived into the
xproxy exclusion group while NetBird is enabled and removed from it when NetBird
is disabled; `vpn.netbird.dns_domain` (default `netbird.selfhosted`) names the
forwarder that is dropped from `services.unbound.dots.dot` when NetBird is off. The
`WAN-Allow-NetBird` filter rule and `NAT-NetBird` outbound-NAT rule carry
`gate: netbird` and are removed when the slice is disabled.

### Disabled-state cleanup

Flipping any slice's enable knob from true to false converges its runtime state
off while retaining downloaded plugin packages: the service is stopped and
disabled, the role's API/managed configuration is cleared, and generated
firewall/NAT/Unbound/xproxy/interface state is removed. The same pass is
idempotent, so a disabled slice reports no changes on the next run. Per-role
behavior:

- `netbird`: disconnects and stops the service, clears `vpn.netbird.settings.general.enable`
  and plugin authentication/runtime state, removes the `wt0`/`opt9` interface
  assignment, its gated firewall/NAT rules, the `netbird.selfhosted` Unbound
  forwarder and the NetBird xproxy exclusion; `os-netbird` stays installed.
- `firewall`: disabled removes the declared rules, outbound NAT, port forwards,
  xproxy rules/aliases and the `LOCAL_v6nets` alias; `firewall.enable` remains a
  project gate, not an OPNsense package.
- `unbound`: disabled stops the resolver and clears its managed forwarders,
  DNSBL policies, ACLs, host overrides, DoT entries and cron jobs.
- `acme`: clears ACME accounts, validations, actions and certificates, removes
  the auto-renewal cron job and stops the challenge server (`os-acme-client`
  stays installed).
- `flow`: `reporting.netflow.enable: false` disables NetFlow capture/collection while
  leaving vnstat running; `services.vnstat.enable: false` disables the vnstat plugin
  (retaining `os-vnstat`) and removes the dashboard widget while leaving NetFlow
  running; disable both to turn the whole flow slice off.
- `suricata`: disables the engine and rulesets, removes IDS policies and stops
  the service while retaining the engine and ruleset content packages.
- `node_exporter`, `mdns_repeater`, `ntopng`/Redis and `syslog`: stop and disable
  the service, clear the plugin's enable/config state and (for ntopng) remove
  its alert endpoint/recipient while the daemon is still running; the plugin
  packages stay installed.
- `monit`: removes the notification script/environment, managed tests/services
  and stops/disables Monit.
- `captiveportal`: removes the guest zone, voucher authentication server and
  hostwatch configuration.
- `dnsmasq`: stops/disables the service and removes its ranges, host
  reservations and options while keeping the base package.
- `shaper`: removes TrafficShaper rules, queues and pipes.

## Monitoring and logs

- `node_exporter` installs `os-node_exporter` and starts the service;
  Prometheus scrapes the management address on 9100. The operator keys mirror
  the raw `OPNsense/NodeExporter` fields (`enable`, `listenaddress`,
  `listenport`, `cpu`…`zfs`); the firewall rules gate the scrape sources. The
  OpenWrt Lua collectors are not portable; the exporter equivalents are used.
- `services.monit.general` enables OPNsense Monit with the system/filesystem checks plus
  process checks for `configd`, `syslog_ng`, `unbound`, `dnsmasq`,
  `suricata`, `radvd`, `captiveportal`, `ntopng`, `redis`, `node_exporter`,
  `vnstat`, `webgui` and the WAN link, gated on the owning slice being
  enabled. When `interfaces.xproxy.enable` is true it also enables the
  `gateway_alert` custom program check; non-zero output from
  `gateway_alert.php` triggers the `GatewayAlertNotify` test, which runs
  `monit-ntfy.sh` (or raises an alert without ntfy). Missing processes notify
  via the `monit_alerts` ntfy topic and restart with a bounded 5-in-5 limit;
  thresholds and ntfy target are under `monit`. A gateway group member down is
  a runtime alert only and does not restart the gateway monitor.
- `syslog` forwards firewall, Dnsmasq, Unbound and Suricata logs over UDP to the
  central syslog receiver (`system.logging.destinations.destination[].hostname`/`.port`),
  matching the existing receiver. `services.unbound.advanced.logqueries` applies
  Unbound's query logging; `system.logging.general.maxpreserve` applies OPNsense's
  local syslog preservation, while the central receiver keeps its own
  retention policy.
- The existing Grafana alerts (IDS health, engine metrics) keep working when
  the receiver keeps the same index names; see [monitoring.md](monitoring.md).
