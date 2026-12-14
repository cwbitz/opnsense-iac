# Monitoring

## Metrics

`os-node_exporter` is installed and configured by the `monitoring` role
through the plugin's MVC API (`node_exporter/general/get|set`), then the
service template is regenerated and the endpoint is verified. The Prometheus
scrape target is the management address on port 9100; the firewall allows
`PROD-to-LAN-NodeExporter-Router` and the `lan`/`prod` scrape sources.
`monitoring.node_exporter.collectors` selects the exporters; the role writes
`listen_address`, `listen_port` and every collector flag, so a fresh install
does not depend on a GUI click.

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
| `uci_dhcp_host` | not exported; use Kea/DHCP logs |
| `thermal`/`hwmon` | node exporter hwmon |

Suricata statistics are exposed by the IDS plugin. The Snort3-specific
`engine-metrics.py` is not copied. Keep the existing alerts by mapping them to
the IDS stats (engine running, ruleset age, alert rate) and document the new
queries next to the dashboard.

## Logs

`logs` forwards firewall, DHCP, Unbound and Suricata logs over UDP to
`logs_host:5514` (the central syslog receiver). The OpenWrt `logd` naming differs;
the receiver maps the OPNsense facilities/programs to the existing indices.

- Firewall: `filterlog`.
- DHCP: `kea-dhcp4` and `kea-dhcp6` (the OPNsense syslog application list
  exposes the Kea daemons directly; `dnsmasq` is not the DHCP source here).
- DNS: `unbound`.
- IDS: `suricata` (fast/eve output).
- Query logging is off unless `logs.query_logging` is enabled; cap retention
  on the receiver.

## NetFlow and Insight

`flow` enables NetFlow v9 to `logs_host:2055` (ElastiFlow) and local
collection for Insight. Verify:

- `diagnostics/netflow/status` reports active collectors;
- the `elastiflow-flow-*` index receives records;
- Insight shows the local per-host/protocol view.

Coverage: routed traffic only. Same-VLAN switched traffic is invisible, just
as it was with softflowd on OpenWrt. `os-vnstat` covers WAN monthly totals.

## ntopng

Optional. When enabled, install `os-ntopng` + `os-redis`, start Redis, then
write the plugin's MVC API (`ntopng/general/get|set`) with the enabled flag,
the mapped interface IDs (`lan,opt3` for `lan`/`prod`), the HTTP port and the
DNS mode. The service template is regenerated and the UI is verified over
HTTP. The UI is restricted to the management VLAN with the
`LAN-Allow-ntopng` rule. HTTPS is opt-in: set `ntopng.https: true`,
`ntopng.https_port` and `ntopng.cert` to an existing certificate reference.
The N100 shares RAM with Suricata, Unbound and the shaper; if the shared
mirror/VM ntopng is preferred, leave it disabled.

The plugin's Redis check is `firmware plugin redis`; `os-ntopng` does not
pull Redis in automatically, so `os-redis` is installed explicitly.

The OPNsense plugin has no user-management API, but ntopng exposes its own
HTTP Basic API. If `vault_ntopng_admin_password` is non-empty, the role uses
the first-login `admin/admin` credential once to set the admin password from
the vault; later runs authenticate with the vault password and skip the write.
If it is empty, the role leaves the ntopng default `admin/admin` in place. The
ntopng UI login is therefore `admin` plus the vault password when configured,
otherwise `admin`.

## Optional GeoIP database

ntopng's country/AS maps need MaxMind-format `.mmdb` files. This project does
not bundle or recommend a provider. The supported manual flow is:

1. create a free MaxMind account and generate a license key;
2. download `GeoLite2-City.mmdb` and `GeoLite2-ASN.mmdb` (portal or
   `geoipupdate`);
3. copy them to the router directory used by ntopng's `--geoip-dir` (or set
   that directory in the ntopng UI);
4. restart/reconfigure ntopng and verify the Geolocation page.

Any compatible `.mmdb` works, including third-party mirrors such as
`P3TERX/GeoLite.mmdb`. The difference is provenance and licensing: MaxMind
requires an account/license key and keeps the data current; a GitHub mirror
may lag and must still comply with the MaxMind EULA. `Loyalsoldier/geoip`
produces V2Ray `geoip.dat`, not ntopng `.mmdb`, so it is not a drop-in
replacement. The OPNsense plugin has no file-upload API; this remains a
manual/console step.

## ntopng warnings and optional features

The ntopng UI shows a few application-level warnings that are not OPNsense
plugin settings and therefore are not managed by the `ntopng` role:

- **Running without Geolocation support / GeoIP database is not available**:
  ntopng needs a MaxMind GeoLite2 City/ASN database. It is not bundled with
  `os-ntopng`; install a licensed GeoLite2 database and point ntopng at it if
  country/AS maps are required. This is optional.
- **No recipient configured for Emergency Alerts / Create an Endpoint**:
  ntopng's alert delivery needs an endpoint (email or webhook). The OPNsense
  plugin has no endpoint API; configure it in the ntopng UI. A webhook can
  target ntfy or the central receiver if desired.
- **Monitoring DHCP Hosts**: informational. ntopng sees DHCP traffic and
  suggests changing the local-network mode to MAC addresses or configuring
  DHCP. It does not mean DHCP is broken.
- **Unexpected Servers**: ntopng's behavioral check sees remote hosts acting
  as servers. Review the flows; disable or tune the check only if it is noisy.
- **Monit** is OPNsense's service/process/resource monitor. It is the right
  tool for “service down” alerts (ntopng, Redis, Suricata, Unbound); it is not
  a packet IDS and does not replace ntopng/Suricata alerts.

## Grafana checks

After cutover, confirm:

- the node exporter target is up;
- the interface counters move;
- the IDS engine/ruleset health alert fires on a stopped engine;
- the DNS/DHCP graphs have data;
- the ElastiFlow index grows;
- the existing alert contact points still resolve.
