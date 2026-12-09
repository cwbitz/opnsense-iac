# Build `opnsense-iac` — OPNsense main-router IaC

## Mission

Build a production-grade Ansible project in this repository that manages the
**OPNsense main router** for the home network, replacing the OpenWrt router
stack in `../openwrt-iac` **except honk**. Honk runs in the Linux VM
`honk-prod-1` on `pve-1` and is out of scope here; OPNsense only
policy-routes selected traffic to it.

The target is a single OPNsense device (the main-router replacement) on an
x86_64 box, with the wireless AP staying on OpenWrt. The project is
API-driven: every change goes through the OPNsense REST API with the
`ansibleguy.opnsense` collection. The GUI is for inspection and break-glass,
not for configuration.

## Non-negotiable rules

- **Never commit automatically.** Do not run `git add` / `git commit` /
  `git push` unless the operator explicitly asks. After every change, stop and
  present `git diff` / `git status` for review.
- **Do not touch the live router without explicit approval.** Build and test
  against a disposable OPNsense VM first. The network/firewall/PPPoE/DHCP
  slices can end the management path; require console access and a rollback
  plan.
- **Secrets only in Ansible Vault.** Every secret is `vault_`-prefixed; no
  plaintext in `host_vars`, templates, defaults, docs or examples. Commit only
  `*.example` files with placeholders.
- **One source of truth.** Read the current configuration from
  `../openwrt-iac/inventory/host_vars/<router>/main.yml`, its
  `inventory/group_vars/all/`, and the roles; translate it 1:1. Do not invent
  policy or drop rules.
- **Do not implement honk/dae here.** Honk is a separate Linux VM. This project
  only configures the OPNsense side: the transit interface, gateway and
  policy-routing rules.
- **No unsupported claims.** If OPNsense has no equivalent (CAKE, openNDS,
  nlbwmon, Snort engine), say so in the docs and implement the documented
  replacement. Do not pretend a feature exists.
- **English only** for source, comments, docs and commit messages.
- Validate every run: `ansible-lint`, `yamllint`, `--syntax-check`, and the
  service-level checks in "Validation" below. A second run must be idempotent.

## Source of truth (read these first)

- `../openwrt-iac/inventory/host_vars/<router>/main.yml` — every knob and the
  full firewall rule/redirect set (substitute the real host name).
- `../openwrt-iac/inventory/group_vars/all/` — nested family defaults and the
  flat names the roles use.
- `../openwrt-iac/roles/{system,network,dhcp,firewall,adguardhome,opennds,snort3,traffic,monitoring,fluent_bit,packages,helpers,secrets}` —
  current behaviour, assertions and validation.
- `../openwrt-iac/docs/` — network, firewall, services, wireless, device roles.
- `../proxmox-iac/terraform/envs/pve_cluster_1/terraform.tfvars` — the
  `honk-prod-1` VM definition (mgmt `198.51.100.2`, transit NIC VLAN 254).

## Target platform and topology

- **Hardware:** x86_64 router, 2 × 2.5G NICs, at least 8 GB RAM.
  One NIC is the PPPoE WAN; the other is the 802.1Q trunk to the switch.
- **Software:** OPNsense 26.x Community (FreeBSD 15.x). Pin the exact version
  in the docs and in `.tool-versions`/CI where applicable.
- **Switching:** the switch is external. Its port to the router is a trunk:
  native VLAN 10 (management) and tagged VLANs 20/30/40/50/60/70/99.
  the wireless AP is an OpenWrt device on the same trunk; wireless is **not** managed by
  OPNsense and remains in the OpenWrt project.
- **VLANs / gateways** (from the current inventory):
  - `lan` 10 → `10.0.10.1/24` (management)
  - `kid` 20 → `10.0.20.1/24`
  - `guest` 30 → `10.0.30.1/24`
  - `prod` 40 → `198.18.40.1/24`
  - `dev` 50 → `10.0.50.1/24`
  - `iot` 60 → `10.0.60.1/24`
  - `dmz` 70 → `10.0.70.1/24`
- **WAN:** PPPoE over the WAN NIC (`vault_pppoe_username` /
  `vault_pppoe_password`), IPv6 enabled with a `/62` PD (current
  `network.ipv6.wan6_prefix_length: 62`). Provide DHCPv6-PD, track interfaces,
  RA and DHCPv6 on the VLANs, and a working IPv6 firewall.
- **Honk transit:** VLAN 254, OPNsense `HONK_TRANSIT` = `10.0.254.1/24`, honk VM
  `198.18.254.2/24`. A gateway `honk` points at `198.18.254.2`; a floating rule
  policy-routes the selected LAN traffic to it. Do **not** configure honk
  itself. Avoid routing loops: honk's own egress must not be sent back to the
  honk gateway.
- **DMZ:** qBittorrent/SABnzbd run on `docker-1` macvlan addresses in
  `10.0.70.0/24`; keep the inbound 6881 forward to `192.0.2.87`.

## Repository layout

Create a layout consistent with the sibling `*-iac` repos:

```
ansible.cfg
inventory/
  hosts.yml                 # one OPNsense host, address-only
  hosts.yml.example
  group_vars/all/           # nested operator defaults + derived flat names
  host_vars/example/        # committed, desensitized, complete knob set
  host_vars/<host>/         # real values (gitignored)
  host_vars/<host>/vault.yml
playbooks/
  site.yml
  validate_knobs.yml
roles/
  system/ network/ dhcp/ firewall/ shaper/ dns/ portal/ ids/ flow/
  monitoring/ logs/ secrets/ helpers/
scripts/
docs/                       # architecture, runbook, migration, service map
tests/
.tool-versions
.ansible-lint
.yamllint
AGENTS.md
README.md
```

Use FQCN modules (`ansible.builtin.*`, `ansibleguy.opnsense.*`), snake_case
names, block-style `argv`, `changed_when` on commands, and `no_log: true` on
secret tasks. Keep `ansible.cfg` project-local (`home = ./.cache/ansible`,
project collections under `./collections`, pinned in `requirements.yml`).

## Service mapping (mandatory)

### 1. System (`system`)

- Hostname, timezone (`Asia/Shanghai`), NTP servers, DNS resolver order.
- SSH: key-only for the automation identity; the current OpenWrt `dropbear`
  settings are not portable. Define the OPNsense admin/root access model,
  including `permit_root_login` and the `iac` automation user (API key).
- Disable password SSH after the key path is proven; keep console access.

### 2. Interfaces / VLANs / PPPoE / IPv6 (`network`)

- Identify the WAN and trunk NICs by MAC/PCI, not by a hard-coded `igc0`.
- Create the VLAN interfaces on the trunk; assign the gateways above.
- PPPoE WAN with the vault credentials; MTU/MSS handling for PPPoE.
- IPv6: DHCPv6-PD `/62`, track6 on the VLANs, RA + DHCPv6, and firewall rules
  equivalent to the current ICMPv6/MLD/DHCPv6 allowances.
- Keep the management address on VLAN 10 and make the change safe: stage on a
  lab VM, then apply with console access.

### 3. DHCP / DNS (`dhcp`)

- DHCP for every VLAN (Kea or dnsmasq; choose one and document it), with the
  current static mappings and the `lan.example.com` local zone pointing at
  `192.0.2.31`.
- Unbound as the resolver; forward the local zone to the authoritative source
  or serve it locally; register DHCP leases.
- IPv6: RA/DHCPv6 consistency with the `network` slice.

### 4. Firewall / NAT (`firewall`)

Translate **every** rule and redirect in
`../openwrt-iac/inventory/host_vars/<router>/main.yml` (`firewall.custom_rules`
and `firewall.custom_redirects`) 1:1, including:

- WAN input: ICMP echo, ICMPv6 control/MLD, DHCPv6 client, DHCP client.
- Egress: lan→WAN all, kid/prod/dev/dmz/guest→WAN tcp/udp, dev→WAN ICMP.
- Router input on `lan`: ICMP, DHCP, DNS, SSH, LuCI 80/443, AdGuard 8080,
  honk UI 9527 (the honk UI is in the VM; keep the rule only if the VM serves
  it), node-exporter 9100.
- Per-VLAN input: prod/kid/guest/dev/iot/dmz DHCP/DNS/ICMP and the explicit
  node-exporter/SSH/HTTP/HTTPS exceptions.
- Inter-VLAN: lan→prod SSH/HTTP/HTTPS/syslog/ICMP, dev→prod SSH/HTTP/HTTPS,
  kid→prod HTTP/HTTPS, prod→lan node-exporter/PVE exporter/HA/AP, and the
  current blocks (IoT/guest isolation).
- Inbound: 6881 tcp/udp → `192.0.2.87`.
- NAT: outbound NAT for each VLAN; reflection only where the current config
  needs it.

Use OPNsense aliases for networks/hosts/ports; do not duplicate literal CIDRs
in many rules. Add a validation that asserts the rule count and the named
exceptions, and a comparison table in `docs/` mapping OpenWrt sid → OPNsense
description.

### 5. Shaper (`shaper`) — FQ-CoDel, **not CAKE**

The current OpenWrt SQM uses `cake` + `piece_of_cake.qos`, 300/60 Mbps,
`shaping_factor: 0.95`, `link_type: ftth`, overhead 44 + 4 (VLAN),
`diffserv4 dual-dsthost nat ingress` / `dual-srchost nat`.

OPNsense has **no CAKE**: the official shaper offers QFQ, FQ-CoDel and FQ-PIE
on dummynet/ipfw. Implement the closest equivalent:

- Download/upload pipes at 95% of 300/60 (285/57), FQ-CoDel scheduler.
- Queues/rules for the WAN in/out directions, with the correct MTU/overhead
  handling for PPPoE.
- Document explicitly: CAKE's per-host isolation (`dual-src/dsthost`), ACK
  filter and Diffserv tins are **not** reproduced; FQ-CoDel is the best
  available AQM. Do not claim parity.

### 6. AdGuard Home → Unbound DNS blocklists (`dns`)

There is **no official AdGuard Home plugin**. Implement the official
`Services → Unbound DNS → Blocklists` (DNSBL):

- Predefined sources: OISD (small/big), hagezi, AdGuard list, AdAway, etc.
- Custom block/allow/wildcard lists; allowlist for the domains the current
  AdGuard config allows.
- Per-source-net policies: the `kid`/`guest` VLANs may use a stricter list
  than `lan`/`prod`.
- NXDOMAIN or redirect-to-`0.0.0.0`; a blocklist tester; a daily cron
  (`Update Unbound DNSBLs`).
- Enable query logging only if needed for reporting, and cap retention.

If the operator explicitly requires AdGuard Home's per-query UI, install the
community plugin `os-adguardhome-maxit` from the third-party repo, document
that it is unsupported, and keep it behind the same per-VLAN policy.

### 7. Captive portal (`portal`) — built-in, not openNDS

openNDS is Linux-only and not available on OPNsense. Implement the built-in
**Captive Portal** on the `guest` VLAN:

- Splash-only (or voucher) zone; 1440-minute hard timeout; idle timeout as
  configured.
- Per-zone template (logo/terms), HTTPS certificate, allowed addresses/MACs,
  and a walled garden for the portal and DNS.
- IPv6 roaming enabled; hostwatch as required.
- Bandwidth via the shaper if the guest zone needs a cap.
- Document the behavioural difference from openNDS (FAS/themespec/BinAuth not
  available; the OPNsense portal is pf-based and integrated).

### 8. IDS/IPS (`ids`) — Suricata, not Snort

OPNsense's IDS/IPS engine is **Suricata** (core, netmap/divert). The current
Snort3 VRT text-rule setup maps to:

- Enable Suricata in IDS mode first (IPS only after the false-positive policy
  is proven). Inspect the LAN/VLAN parent interface, not the WAN (NAT hides
  the internal host).
- Rulesets: ET Open (`os-intrusion-detection-content-et-open`) by default;
  ET Pro Telemetry or ET Pro with the operator's oinkcode if available.
- The official `os-intrusion-detection-content-snort-vrt` plugin can reuse a
  Snort VRT oinkcode (`snort_vrt.oinkcode`, default snapshot
  `snortrules-snapshot-29200.tar.gz`). It downloads the **Snort 2.9** VRT
  `.rules` files and Suricata loads them through its Snort-compatibility
  parser; OPNsense does not convert them. Do not use Snort 3 rules or SO
  rules. Validate with `suricata -T` and the IDS log; unsupported rules are
  skipped.
- Policies: convert the current Snort3 disabled/suppression intent; keep the
  noisy rules disabled rather than dropping.
- Output: EVE JSON to the existing Fluent Bit/OpenSearch pipeline (syslog
  target or a log target), preserving the current index/dashboard where
  possible.
- Metrics: Suricata stats (`stats`/`eve`) to Prometheus/Grafana; the current
  `engine-metrics.py` is Snort3-specific and must not be copied.

### 9. Flow accounting (`flow`) — Insight + NetFlow, not nlbwmon

The current `traffic` slice runs nlbwmon (per-host conntrack accounting),
vnstat (pppoe-wan) and softflowd (IPFIX full sampling to
`192.0.2.31:2055`).

On OPNsense:

- Enable **Reporting → NetFlow** and export to `192.0.2.31:2055` (the
  ElastiFlow collector), sampling 1. Verify the `elastiflow-flow-*` index
  receives records.
- Use **Reporting → Insight** for the local per-host/protocol view (the
  nlbwmon replacement). No nlbwmon package exists.
- Install `os-vnstat` and monitor the WAN interface (the PPPoE interface) for
  monthly totals; this replaces the OpenWrt vnstat role.
- Document the coverage difference: Insight/NetFlow sees routed traffic; it
  does not see same-VLAN switched traffic (same as the current softflowd).

### 10. ntopng (`ntopng`, optional)

If the operator wants ntopng on the router:

- Install `os-ntopng` + `os-redis` (official plugins).
- Capture the LAN/VLAN interfaces (not WAN); restrict the UI to the
  management network; use HTTPS and a non-default port.
- Set a realistic retention/disk budget and a memory cap; ntopng + Redis +
  Suricata compete for RAM on the router.
- If the shared mirror/VM ntopng is preferred, leave this disabled.

### 11. Monitoring and logs (`monitoring`, `logs`)

- Remote syslog: send OPNsense logs (firewall, DHCP, Unbound, Suricata) to
  `192.0.2.31` (the existing Fluent Bit receiver). Match the current
  `monitoring.syslog_proto` (udp) and the receiver's port.
- Metrics: install `os-node_exporter` (or `os-telegraf` if it covers more) and
  scrape it from the existing Prometheus. Export Suricata/IDS stats and the
  shaper/interface counters that the current Grafana dashboards use.
- Keep the existing Grafana alerts (IDS health, engine metrics) working or
  document the replacement queries.
- Do not port the OpenWrt `prometheus-node-exporter-lua` collectors; use the
  OPNsense exporter equivalents.

### 12. Secrets (`secrets`)

Vault keys (examples, desensitized):
`vault_pppoe_username`, `vault_pppoe_password`, `vault_root_password`,
`vault_admin_password`, `vault_snort_vrt_oinkcode` (or ET Pro oinkcode),
`vault_api_key`/`vault_api_secret` (or the Ansible connection credentials).
The vault password lives outside the repo; `make edit`/`make view` drive
`ansible-vault`. No secret in `host_vars`, templates, logs or task names.

### 13. Honk (excluded)

Do not install or configure honk/dae. Only:

- Create the `HONK_TRANSIT` VLAN 254 interface (`10.0.254.1/24`).
- Create the `honk` gateway (`198.18.254.2`) and the floating/policy-routing
  rules that send the selected LAN traffic to it.
- Add an allow rule on `HONK_TRANSIT` for honk's traffic.
- Keep a direct fallback/disable path.
- Document that the VM (`honk-prod-1`, `198.51.100.2`) runs Debian 13 with kernel
  6.12 and is managed separately.

See `docs/honk-transit.md` for the exact interface, gateway, alias, floating
rule and verification procedure.

## Operator knobs

Group knobs by the OPNsense subsystem as one nested mapping per category
(`system`, `network`, `dhcp`, `firewall`, `shaper`, `dns`, `portal`, `ids`,
`flow`, `ntopng`, `monitoring`, `logs`). The committed
`inventory/host_vars/example/main.yml` must carry the complete set; the real
`host_vars/<host>/main.yml` is gitignored. Validate every knob in
`playbooks/validate_knobs.yml` with types and formats (CIDR, port, URL, enum,
cron, path, host). Do not duplicate a default in two places.

## Validation

- `ansible-lint` (production profile, offline), `yamllint`, and
  `ansible-playbook --syntax-check` on every change.
- `ansibleguy.opnsense` modules are idempotent; a second run must report
  `changed=0` (except documented one-shot operations).
- Read-only preflight: `configctl` checks, `pfctl -nf` for the rendered
  ruleset, `unbound-checkconf`, `suricata -T`, `pluginctl -c` where applicable.
- Acceptance tests (document them in `docs/RUNBOOK.md`):
  - PPPoE up, IPv6 PD delegated, RA/DHCPv6 working.
  - Every VLAN gateway reachable; inter-VLAN matrix matches the OpenWrt rules.
  - DNS resolution + DNSBL blocking (positive and negative tests) on
    `lan` and `kid`.
  - Guest portal: unauthenticated client redirected, voucher/splash grants
    access, timeout works.
  - IDS: a known test signature alerts; EVE reaches Fluent Bit/OpenSearch.
  - NetFlow reaches `192.0.2.31:2055` and ElastiFlow indexes it.
  - `os-vnstat` shows WAN totals; ntopng (if enabled) shows hosts/VLANs.
  - Prometheus scrapes the node exporter; Grafana alerts fire.
  - A second full run is idempotent; a config backup/restore is verified.

## Cutover and safety

- Build and test on a disposable OPNsense VM/device first; never on the live
  gateway until the lab passes.
- Keep the current OpenWrt router intact and powered as the fallback; do not
  erase its config.
- Before cutover: export the OPNsense config, take a switch/router port map,
  and confirm console/serial access.
- Apply the dangerous slices in this order: system → interfaces/VLANs (with
  console) → PPPoE/IPv6 → DHCP/DNS → firewall → shaper → portal → IDS →
  flow/monitoring.
- If management is lost, stop and restore from console; do not make further
  changes over the broken path.

## Definition of done

- The repo contains the full Ansible project, docs, examples, validation and
  CI described above.
- Every current `openwrt-iac` service except honk has a documented OPNsense
  equivalent (or a documented reason why it cannot be reproduced).
- The firewall rule/redirect set is translated 1:1 and reviewed.
- A fresh OPNsense install can be converged from the repo; a second run is
  idempotent.
- `make lint` / `make test` (or the project's equivalents) are green.
- The operator has a runbook for cutover, verification, rollback and the
  honk VM boundary.
- No secrets, no plaintext credentials, no real addresses in committed files.
