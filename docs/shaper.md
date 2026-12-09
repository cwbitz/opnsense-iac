# Shaper: FQ-CoDel, not CAKE

The OpenWrt SQM slice used `cake` + `piece_of_cake.qos` at 300/60 Mbps with
`shaping_factor: 0.95`, `link_type: ftth`, 44 + 4 bytes of overhead and the
`diffserv4 dual-dsthost nat ingress` / `dual-srchost nat` modes.

OPNsense has **no CAKE**. The official shaper offers QFQ, FQ-CoDel and FQ-PIE
on dummynet/ipfw. This project uses **FQ-CoDel**, the closest available AQM.

## Rates

`shaper_download_mbps` and `shaper_upload_mbps` are derived from the
configured line rate and the shaping factor:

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
- optional `GUEST_DOWN`/`GUEST_UP` pipes and rules when `shaper.guest.enabled`
  is true (the guest portal cap).

The `mask` creates a dynamic pipe/queue per address, which is the nearest
dummynet analogue to CAKE's per-host fairness. It is **not** the same thing:
CAKE's `dual-src/dsthost` isolation and its ACK filter are not reproduced.

## PPPoE, MTU and overhead

- PPPoE MTU is 1492; the TCP MSS is 1452.
- The 44-byte PPPoE/VLAN overhead is documented in
  `shaper.wan.overhead_bytes` (48 including the VLAN tag).
- dummynet has no per-packet overhead parameter. The pipe rate already
  accounts for the 95% factor; if the ISP path needs a lower effective rate,
  lower `download_mbps`/`upload_mbps` rather than editing the pipe directly.
- OPNsense's stateful engine clamps MSS for PPPoE; verify with a client and
  `ping -M do -s 1464` (1452 + 8 ICMP + 20 IP).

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
- a guest client (when `shaper.guest.enabled`) should be capped separately.

## Rollback

Set `shaper.enabled: false` and re-run the `shaper` slice, or disable the
pipes in `Firewall → Shaper`. A shaper change does not affect routing or the
management path.
