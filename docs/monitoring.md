# Monitoring

## Metrics

`os-node_exporter` is installed and configured by the `node_exporter` role
through the plugin's MVC API (`node_exporter/general/get|set`), then the
service template is regenerated and the endpoint is verified. The Prometheus
scrape target is the management address on port 9100; the firewall allows
`PROD-to-LAN-NodeExporter-Router` and the `lan`/`prod` scrape sources.
The operator keys follow the raw `OPNsense/NodeExporter` fields with the project `enable` switch: `enable`,
`listenaddress`, `listenport`, `cpu`, `exec`, `filesystem`, `loadavg`,
`meminfo`, `netdev`, `time`, `devstat`, `interrupts`, `ntp` and `zfs`; the role
writes them all, so a fresh install does not depend on a GUI click.

Example scrape job (replace the address with the real management address):

```yaml
scrape_configs:
  - job_name: opnsense
    metrics_path: /metrics
    static_configs:
      - targets: ["192.0.2.1:9100"]
```

The OpenWrt `prometheus-node-exporter-lua` collectors are **not** portable.
Use the exporter's own metric names and adapt the dashboards:

| OpenWrt collector | OPNsense exporter equivalent |
| --- | --- |
| `netstat` | node exporter network counters |
| `filesystem` | node exporter filesystem metrics |
| `openwrt` | OPNsense platform metrics (different names) |
| `ethtool` | interface counters (different names) |
| `nft-counters` | pf/interface counters |
| `nat_traffic` | pf state/interface counters |
| `uci_dhcp_host` | not exported; use Dnsmasq/DHCP logs |
| `thermal`/`hwmon` | node exporter hwmon |

Suricata statistics are exposed by the IDS plugin. The Snort3-specific
`engine-metrics.py` is not copied. Keep the existing alerts by mapping them to
the IDS stats (engine running, ruleset age, alert rate) and document the new
queries next to the dashboard.

## Logs

`syslog` manages the OPNsense remote syslog destinations:

- `system.logging.destinations.destination[]` mirrors the OPNsense Syslog plugin
  XML tree. The first destination (`Central Fluent Bit receiver`) sends
  `filterlog`, `dnsmasq`, `unbound` and `suricata` to the central Alloy syslog
  receiver (`hostname: 192.0.2.31`, `port: 5514`).
- The second destination (`OpenSearch Suricata EVE receiver`) forwards the
  Suricata EVE stream to the OpenSearch Fluent Bit receiver (`port: 5515`).
  `services.suricata.general.syslog_eve: true` enables OPNsense's `eve-log` syslog
  output; the Fluent Bit syslog input parses the RFC3164 wrapper and indexes
  the EVE JSON as `suricata-*`.

- Firewall: `filterlog`.
- DHCP: `dnsmasq` (Dnsmasq serves DHCP and local DHCP DNS; Kea is disabled).
- DNS: `unbound`.
- IDS: `suricata` (legacy alert syslog on 5514 and EVE JSON on 5515).
- Query logging is off unless `services.unbound.advanced.logqueries` is enabled; the
  `unbound` role writes it to Unbound's `advanced.logqueries`.
  `system.logging.general.maxpreserve` sets the local OPNsense syslog preservation
  count; cap retention on the central receiver separately.

## NetFlow and Insight

`flow` enables NetFlow v9 and local collection for Insight. Capture uses
`reporting.netflow.capture.interfaces: [lan]` (the physical LAN trunk, resolved to the
trunk NIC): OPNsense's netgraph NetFlow implementation does not capture PPPoE
`wan` (`pppoe0`), while the trunk sees every VLAN-tagged client frame. The
default `reporting.netflow.capture.targets: []` leaves only the local `127.0.0.1:2056`
collector; no external NetFlow collector is running. Verify:

- `diagnostics/netflow/status` reports active collectors;
- `flowctl_stats.py` counters increase and `/var/log/flowd.log` is non-empty;
- Insight shows the local per-host/protocol view after an aggregation cycle
  (30 seconds for the interface aggregate).

Coverage: routed client traffic only. Same-VLAN switched traffic and
router-originated traffic are invisible on the trunk capture.
`os-vnstat` covers WAN totals by default (`services.vnstat.interface: [wan]`);
the Lobby `Vnstat Traffic` widget lists interfaces present in the vnstat
database independently of the selected Services → VnStat interface. OPNsense's
`vnstat` plugin stores all interfaces in one `/var/lib/vnstat/vnstat.db`;
the widget calls `/api/vnstat/service/interface_list`, whose PHP controller
runs `vnstat --dbiflist 1` and intersects that list with configured OPNsense
interfaces. Interfaces left in the database from an earlier wider selection
therefore remain selectable in the widget (with stale data) until the vnstat
database is reset, even when `vnstat.conf` now probes only `pppoe0`.
The `flow` role enables the plugin through its MVC API so `Services → VnStat`
and the `Vnstat Traffic` dashboard widget display the statistics.
`services.vnstat.widget` keeps that widget in the Lobby layout of every managed
operator account with `webgui.login: true`; the `lobby.dashboard`
knob defines the full 12-column widget layout (see [services.md](services.md)).
Add it manually from **Lobby → Edit Dashboard → Add Widget** only when the
layout knob is left unmanaged (`lobby.dashboard.widgets: []`).

## ntopng

Optional. When enabled, install `os-ntopng` + `os-redis`, start Redis, then
write the plugin's MVC API (`ntopng/general/get|set`) with the raw
`services.ntopng.general` fields: `enable`, `interface`, `httpport`, `httpsport`,
`cert` and `dnsmode` (interfaces mapped to IDs such as `lan,opt3` for
`lan`/`prod`). The service template is regenerated and the UI is verified
over HTTP. The UI is restricted to the management VLAN with the
`LAN-Allow-ntopng` rule. HTTPS is opt-in: set `services.ntopng.general.httpsport` and
`services.ntopng.general.cert` to an ACME certificate `name` (resolved to its current
Trust `refid`) or to an existing certificate reference.
The N100 shares RAM with Suricata, Unbound and the shaper; if the shared
mirror/VM ntopng is preferred, leave it disabled.

The plugin's Redis check is `firmware plugin redis`; `os-ntopng` does not
pull Redis in automatically, so `os-redis` is installed explicitly.

The OPNsense plugin has no user-management API, but ntopng exposes its own
HTTP Basic API. If `vault_ntopng_admin_password` is non-empty, the role uses
the first-login `admin/admin` credential once (through the login/change-password
form when ntopng requires it) to set the admin password from the vault; later
runs authenticate with the vault password and skip the write.
If it is empty, the role leaves the ntopng default `admin/admin` in place. The
ntopng UI login is therefore `admin` plus the vault password when configured,
otherwise `admin`. `services.ntopng.retention_days` is applied to the ntopng alert
preference `max_num_secs_before_delete_alert`; ntopng has no memory-cap knob,
so monitor its RSS from the node exporter if it is enabled.

## GeoIP databases

Firewall GeoIP aliases are not used. `firewall.geoip.url` (OPNsense API
`alias.geoip.url`, persisted in `/usr/local/etc/filter_geoip.conf`) defaults
to empty: the role clears the OPNsense GeoIP source and performs no Country-CSV
download. If the field is later set to an official MaxMind URL, the role
injects `GeoLite2-Country-CSV`, `suffix=zip` and `vault_maxmind_license_key`
automatically; other URLs are passed through unchanged.

ntopng's country/AS maps use MaxMind-format `.mmdb` files in
`/usr/local/share/ntopng/httpdocs/geoip/` (`GeoLite2-City.mmdb` and
`GeoLite2-ASN.mmdb`). `services.ntopng.geoip` is the source URL; empty disables the
GeoIP refresh. The current URL is the P3TERX project
(`https://github.com/P3TERX/GeoLite.mmdb`), which the role resolves to
`https://raw.githubusercontent.com/P3TERX/GeoLite.mmdb/download/` plus
`GeoLite2-City.mmdb` or `GeoLite2-ASN.mmdb`. The role does not fall back to
mirrors automatically. If direct access to `raw.githubusercontent.com` is
unstable, set `services.ntopng.geoip` explicitly to a proxy-prefixed base URL or
template, for example
`https://gh-proxy.com/https://raw.githubusercontent.com/P3TERX/GeoLite.mmdb/download/`
or
`https://gh-proxy.com/https://raw.githubusercontent.com/P3TERX/GeoLite.mmdb/download/{filename}`.
A base URL gets `/<filename>` appended; `{filename}` or `{file}` is replaced
per file. If the field points to `download.maxmind.com`, the role
automatically builds the official City/ASN `tar.gz` URLs with
`vault_maxmind_license_key`. The router downloads, size-checks, atomically
installs as root:`wheel` 0644 and records a source/key fingerprint in
`.source-url`; it reconfigures ntopng when either file is missing, too small,
older than 30 days, or the configured source/key changes. The control node
never downloads or copies these databases.

`GeoLite2-Country-CSV` is consumed only by OPNsense's firewall GeoIP parser,
never by ntopng; the firewall alias files under `/usr/local/share/GeoIP/alias`
and ntopng's mmdb files are separate datasets and download paths.

## ntopng warnings and optional features

The ntopng UI shows a few application-level warnings that are not OPNsense
plugin settings:

- **Running without Geolocation support / GeoIP database is not available**:
  this should be gone after the `ntopng` role runs with GeoIP enabled; check
  `/usr/local/share/ntopng/httpdocs/geoip/GeoLite2-{City,ASN}.mmdb`.
- **No recipient configured for Emergency Alerts / Create an Endpoint**:
  the `ntopng` role creates a webhook endpoint and recipient from
  `services.ntopng.alerts` when alert delivery is enabled, targeting the ntfy topic with
  the `vault_ntfy_admin_password` credential. The ntopng UI is only needed to
  inspect or tune the alert categories after the role has run.
- **Monitoring DHCP Hosts**: informational. ntopng sees DHCP traffic and
  suggests changing the local-network mode to MAC addresses or configuring
  DHCP. It does not mean DHCP is broken.
- **Unexpected Servers**: ntopng's behavioral check sees remote hosts acting
  as servers. Review the flows; disable or tune the check only if it is noisy.
- **Monit** is OPNsense's service/process/resource monitor. It is the right
  tool for “service down” alerts (ntopng, Redis, Suricata, Unbound); it is not
  a packet IDS and does not replace ntopng/Suricata alerts.

## Monit

The `monit` role enables OPNsense's built-in Monit and manages its tests
and service checks through the API. The monitored set is derived from the
enabled slices so disabled services are not watched:

- always: `$HOST` (CPU, memory and load thresholds), `RootFs` (disk space),
  `configd`, `syslog_ng`, `webgui`, and the WAN link;
- when enabled: `unbound` (DNS), `dnsmasq` (DHCP), `suricata` (IDS),
  `radvd` (IPv6 RA), `captiveportal` (guest portal), `ntopng` + `redis`,
  `node_exporter` (metrics), `vnstat` (WAN accounting), and `gateway_alert`
  (xproxy gateway-group health when `interfaces.xproxy.enable` is true).

Process checks use the live PID files. A missing process triggers an alert and
a bounded restart (`ServiceDown` then `unbound`/`dnsmasq`/etc. start command);
after `services.monit.restart_limit` restarts in as many cycles the service
is unmonitored instead of looping. The thresholds and the ntfy alert target
are operator knobs; the script writes to the existing ntfy topic with the
`vault_ntfy_admin_password` credential. The ntfy delivery is verified with
HTTP 200 and every service starts `OK` in `Services → Monit → Status`.
Monit's polling interval is 60 s with a 15 s start delay; the status endpoint
is `Services → Monit → Status` (or the API `monit/status/get`).

## Grafana checks

After cutover, confirm:

- the node exporter target is up;
- the interface counters move;
- the IDS engine/ruleset health alert fires on a stopped engine;
- the DNS/DHCP graphs have data;
- the local Insight data and interface counters move;
- the existing alert contact points still resolve.
