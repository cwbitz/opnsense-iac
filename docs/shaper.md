# Shaper: FQ-CoDel, not CAKE

The OpenWrt SQM slice used `cake` + `piece_of_cake.qos` at 300/60 Mbps with
`shaping_factor: 0.95`, `link_type: ftth`, 44 + 4 bytes of overhead and the
`diffserv4 dual-dsthost nat ingress` / `dual-srchost nat` modes.

OPNsense has **no CAKE**. The official shaper offers QFQ, FQ-CoDel and FQ-PIE
on dummynet/ipfw. This project uses **FQ-CoDel**, the closest available AQM.

## Rates

The operator keys mirror the raw `OPNsense/TrafficShaper` XML tree:
`firewall.shaper.enable` is the project gate, and `firewall.shaper.pipes.pipe` / `firewall.shaper.rules.rule`
(or `queues.queue`) declare the pipes and rules with the raw fields
`description`, `enable`, `bandwidth`, `bandwidthMetric`, `mask`, `scheduler`,
`codel_*`, `fqcodel_*`, and the rule fields `sequence`, `interface`, `proto`,
`source`, `source_not`, `src_port`, `destination`, `destination_not`, `dst_port`,
`direction` and `target` (the target pipe/queue description).

The reference host keeps 95% of the 300/60 Mbps line rate in the pipe values:

| Direction | Line | Factor | Pipe |
| --- | --- | --- | --- |
| Download | 300 Mbps | 0.95 | **285 Mbps** |
| Upload | 60 Mbps | 0.95 | **57 Mbps** |

## Pipes and rules

- `WAN_DOWN` — `shaper_pipe`, 285 Mbit, scheduler `fq_codel`, `mask: dst-ip`,
  CoDel/ECN on, `fqcodel_limit`, `fqcodel_flows`, `fqcodel_quantum`.
- `WAN_UP` — 57 Mbit, `fq_codel`, `mask: src-ip`, the same AQM parameters.
- `WAN_DOWN` rule — interface `wan`, direction `in`, protocol `ip`, source and
  destination any.
- `WAN_UP` rule — interface `wan`, direction `out`, the same match.
- additional guest pipes/rules can be added to `firewall.shaper.pipes.pipe` and
  `firewall.shaper.rules.rule` (for example `GUEST_DOWN`/`GUEST_UP`).

The `mask` creates a dynamic pipe/queue per address, which is the nearest
dummynet analogue to CAKE's per-host fairness. It is **not** the same thing:
CAKE's `dual-src/dsthost` isolation and its ACK filter are not reproduced.

## PPPoE, MTU and overhead

- The PPPoE MTU and MSS clamp belong to the `network` role:
  `interfaces.wan.mtu: 1492` and `interfaces.wan.mss: 1452`.
- The 44-byte PPPoE/VLAN overhead (48 bytes including the VLAN tag) is a link
  property; dummynet has no per-packet overhead parameter. The pipe rate
  already accounts for the 95% factor; if the ISP path needs a lower effective
  rate, lower the raw `bandwidth` values in `firewall.shaper.pipes.pipe` instead.
- OPNsense's stateful engine clamps MSS for PPPoE via the `wan` interface
  setting; verify with a client and `ping -M do -s 1464` (1452 + 8 ICMP + 20
  IP).

## What is lost from CAKE

| CAKE feature | OPNsense FQ-CoDel | Consequence |
| --- | --- | --- |
| `dual-dsthost` / `dual-srchost` isolation | dynamic pipes via `mask` | no strict per-host isolation guarantee |
| ACK filter | none | ACK-heavy uploads can still compete |
| Diffserv tins (`diffserv4`) | DSCP matching on rules is possible, but no tins | no priority tiers by default |
| `nat` mode | not needed; OPNsense shapes after NAT | equivalent enough |
| `ingress` shaping | WAN in rule | equivalent direction |

Do not claim CAKE parity. The shaper improves bufferbloat; it is not a
per-host fair-share scheduler.

## Verification

On the console:

```sh
dnctl list
ipfw list | grep -i wan
```

From a client:

- a bufferbloat test should show a lower loaded latency than without the
  shaper;
- `iperf3` download should saturate near 285 Mbps and upload near 57 Mbps;
- a guest client should be capped separately when guest pipes/rules are declared.

## Rollback

Set `firewall.shaper.enable: false` and re-run the `shaper` slice, or disable the
pipes in `Firewall → Shaper`. A shaper change does not affect routing or the
management path.
