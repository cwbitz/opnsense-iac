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
`logs_host:514` (the Fluent Bit receiver). The OpenWrt `logd` naming differs;
the receiver maps the OPNsense facilities/programs to the existing indices.

- Firewall: `filter` program.
- DHCP: `dhcpd`/Kea.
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

Optional. When enabled, install `os-ntopng` + `os-redis`, capture the LAN/VLAN
interfaces (not WAN), restrict the UI to the management VLAN with the
`LAN-Allow-ntopng` rule, use HTTPS and a non-default port, and set a
retention/memory budget. The N100 shares RAM with Suricata, Unbound and the
shaper; if the shared mirror/VM ntopng is preferred, leave it disabled.

## Grafana checks

After cutover, confirm:

- the node exporter target is up;
- the interface counters move;
- the IDS engine/ruleset health alert fires on a stopped engine;
- the DNS/DHCP graphs have data;
- the ElastiFlow index grows;
- the existing alert contact points still resolve.
