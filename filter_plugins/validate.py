"""Deep, read-only validation for the operator knob set.

The playbook calls this filter before any role runs; the unit tests call the
same function directly. It deliberately uses only the standard library so it
runs anywhere Ansible runs.
"""

from __future__ import annotations

import ipaddress
import re
from collections.abc import Mapping, Sequence

MAC_RE = re.compile(r"^([0-9a-f]{2}:){5}[0-9a-f]{2}$", re.IGNORECASE)
HOST_RE = re.compile(r"^[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?$", re.IGNORECASE)
ZONE_RE = re.compile(r"^[A-Za-z]+/[A-Za-z0-9_+\-]+$")
ACTIONS = {"pass", "block", "reject"}
PROTOCOLS = {
    "any", "tcp", "udp", "tcp/udp", "icmp", "ipv6-icmp", "icmp/ipv6-icmp",
    "esp", "ah", "gre", "igmp", "ospf", "pim", "sctp", "tcp/udp/icmp",
}
IP_PROTOCOLS = {"inet", "inet6", "inet46"}
SCHEDULERS = {"fifo", "rr", "qfq", "fq_codel", "fq_pie"}
IDS_MODES = {"pcap", "netmap", "divert"}
NETFLOW_VERSIONS = {"v5", "v9"}
SYSLOG_TRANSPORTS = {"udp4", "tcp4", "udp6", "tcp6", "tls4", "tls6"}
WAN_PROTOS = {"pppoe", "dhcp", "static", "none"}
PROVIDERS = {
    "ag",
    "el",
    "ep",
    "nac",
    "sb",
    "yy",
    "hgz001",
    "hgz002",
    "hgz003",
    "hgz004",
    "hgz005",
    "hgz006",
    "hgz007",
    "hgz008",
    "hgz009",
    "hgz010",
    "hgz011",
    "hgz012",
    "hgz013",
    "hgz014",
    "hgz015",
    "hgz016",
    "hgz017",
    "hgz018",
    "hgz019",
    "hgz020",
    "hgz021",
    "hgz022",
    "oisd0",
    "oisd1",
    "oisd2",
}


def _is_mac(value: object) -> bool:
    return isinstance(value, str) and bool(MAC_RE.match(value))


def _network(value: object) -> ipaddress._BaseNetwork | None:
    try:
        return ipaddress.ip_network(str(value), strict=False)
    except ValueError:
        return None


def _interface(value: object) -> ipaddress._BaseInterface | None:
    try:
        return ipaddress.ip_interface(str(value))
    except ValueError:
        return None


def _port_range(value: object) -> bool:
    if isinstance(value, int):
        return 1 <= value <= 65535
    if not isinstance(value, str):
        return False
    parts = re.split(r"[-:]", value)
    if len(parts) not in (1, 2):
        return False
    for part in parts:
        if not part.isdigit() or not 1 <= int(part) <= 65535:
            return False
    return True


def _hostname(value: object) -> bool:
    return isinstance(value, str) and bool(HOST_RE.match(value))


def _append(errors: list[str], condition: bool, message: str) -> None:
    if not condition:
        errors.append(message)


def validate_plan(network: object = None, **kwargs: object) -> list[str]:
    """Return a list of human-readable validation errors (empty when valid)."""
    errors: list[str] = []
    dhcp = kwargs.get("dhcp")
    firewall = kwargs.get("firewall")
    shaper = kwargs.get("shaper")
    dns = kwargs.get("dns")
    portal = kwargs.get("portal")
    ids = kwargs.get("ids")
    flow = kwargs.get("flow")
    ntopng = kwargs.get("ntopng")
    monitoring = kwargs.get("monitoring")
    logs = kwargs.get("logs")
    system = kwargs.get("system")

    for name, value in (
        ("network", network), ("dhcp", dhcp), ("firewall", firewall),
        ("shaper", shaper), ("dns", dns), ("portal", portal), ("ids", ids),
        ("flow", flow), ("ntopng", ntopng), ("monitoring", monitoring),
        ("logs", logs), ("system", system),
    ):
        _append(errors, isinstance(value, Mapping), f"{name}: must be a mapping")

    if not all(isinstance(v, Mapping) for v in (network, dhcp, firewall, shaper, dns, portal, ids, flow, ntopng, monitoring, logs)):
        return errors

    # --- system -------------------------------------------------------------
    if isinstance(system, Mapping):
        _append(errors, bool(ZONE_RE.match(str(system.get("timezone", "")))), "system.timezone: expected Area/City")
        _append(errors, isinstance(system.get("ntp_servers"), list) and len(system["ntp_servers"]) > 0, "system.ntp_servers: at least one server is required")
        ssh = system.get("ssh", {})
        _append(errors, isinstance(ssh, Mapping), "system.ssh: must be a mapping")
        if isinstance(ssh, Mapping):
            root_login = ssh.get("permit_root_login")
            _append(
                errors,
                root_login in (False, "prohibit-password", "without-password"),
                "system.ssh.permit_root_login: must be false or prohibit-password",
            )
            if root_login not in (False,):
                _append(
                    errors,
                    ssh.get("password_authentication") is False,
                    "system.ssh.permit_root_login: key-only root login requires password_authentication false",
                )
        users = system.get("users", {})
        _append(errors, isinstance(users, Mapping) and "iac" in users, "system.users: the iac automation user is required")

    # --- network ------------------------------------------------------------
    interfaces = network.get("interfaces", {})
    _append(errors, isinstance(interfaces, Mapping) and len(interfaces) > 0, "network.interfaces: at least one interface is required")
    if not isinstance(interfaces, Mapping):
        return errors

    vlan_ids: list[int] = []
    interface_ids: list[str] = []
    network_map: dict[str, ipaddress._BaseNetwork] = {}
    for name, cfg in interfaces.items():
        if not isinstance(cfg, Mapping):
            errors.append(f"network.interfaces.{name}: must be a mapping")
            continue
        if "vlan" in cfg:
            vlan = cfg["vlan"]
            _append(errors, isinstance(vlan, int) and 1 <= vlan <= 4094, f"network.interfaces.{name}.vlan: must be 1..4094")
            if isinstance(vlan, int):
                vlan_ids.append(vlan)
        if "ipv4" in cfg:
            iface = _interface(cfg["ipv4"])
            _append(errors, iface is not None and iface.version == 4, f"network.interfaces.{name}.ipv4: expected an IPv4 CIDR")
            if iface is not None:
                network_map[name] = iface.network
        iface_id = cfg.get("interface_id")
        _append(errors, isinstance(iface_id, str) and iface_id.strip() != "", f"network.interfaces.{name}.interface_id: required")
        if isinstance(iface_id, str):
            interface_ids.append(iface_id)
        _append(errors, isinstance(cfg.get("enabled"), bool), f"network.interfaces.{name}.enabled: must be a boolean")
        _append(errors, isinstance(cfg.get("ipv6", False), bool), f"network.interfaces.{name}.ipv6: must be a boolean")
        _append(errors, isinstance(cfg.get("native", False), bool), f"network.interfaces.{name}.native: must be a boolean")

    _append(errors, len(vlan_ids) == len(set(vlan_ids)), "network.interfaces: VLAN IDs must be unique")
    _append(errors, len(interface_ids) == len(set(interface_ids)), "network.interfaces: interface_id values must be unique")

    wan = network.get("wan", {})
    _append(errors, isinstance(wan, Mapping), "network.wan: must be a mapping")
    if isinstance(wan, Mapping):
        _append(errors, wan.get("proto") in WAN_PROTOS, f"network.wan.proto: one of {sorted(WAN_PROTOS)}")
        _append(errors, wan.get("interface_id") == "wan", "network.wan.interface_id: must be 'wan'")
        _append(errors, isinstance(wan.get("mtu"), int) and 576 <= int(wan["mtu"]) <= 9216, "network.wan.mtu: must be 576..9216")
        _append(errors, isinstance(wan.get("mss"), int) and 536 <= int(wan["mss"]) <= int(wan.get("mtu", 9216)), "network.wan.mss: must be 536..MTU")
        _append(errors, isinstance(wan.get("pd_prefix_length"), int) and 48 <= int(wan["pd_prefix_length"]) <= 64, "network.wan.pd_prefix_length: must be 48..64")

    devices = network.get("devices", {})
    if isinstance(devices, Mapping):
        for key in ("wan_mac", "trunk_mac"):
            mac = devices.get(key, "")
            _append(errors, mac in ("", None) or _is_mac(mac), f"network.devices.{key}: expected a MAC or an empty string")

    ipv6 = network.get("ipv6", {})
    if isinstance(ipv6, Mapping) and ipv6.get("enabled", False):
        _append(errors, isinstance(ipv6.get("ra", True), bool), "network.ipv6.ra: must be a boolean")
        _append(errors, isinstance(ipv6.get("dhcpv6", True), bool), "network.ipv6.dhcpv6: must be a boolean")
    external_proxy = network.get("external_proxy", {})
    if isinstance(external_proxy, Mapping):
        transit = external_proxy.get("transit", {})
        if isinstance(transit, Mapping):
            _append(errors, _interface(transit.get("ipv4")) is not None, "network.external_proxy.transit.ipv4: expected an IPv4 CIDR")
            _append(errors, _interface(transit.get("peer_address")) is not None, "network.external_proxy.transit.peer_address: expected an IPv4 address")
            _append(errors, transit.get("interface_id") in interface_ids, "network.external_proxy.transit.interface_id: unknown interface_id")
        routing = external_proxy.get("policy_routing", {})
        if isinstance(routing, Mapping):
            for source in routing.get("sources", []):
                _append(errors, source in network_map, f"network.external_proxy.policy_routing.sources: unknown VLAN {source}")
            for excluded in routing.get("exclude_networks", []):
                _append(errors, excluded in network_map, f"network.external_proxy.policy_routing.exclude_networks: unknown VLAN {excluded}")

    # --- dhcp ---------------------------------------------------------------
    dhcp_vlans = dhcp.get("vlans", [])
    _append(errors, isinstance(dhcp_vlans, list) and len(dhcp_vlans) > 0, "dhcp.vlans: at least one VLAN is required")
    if isinstance(dhcp_vlans, list):
        for name in dhcp_vlans:
            _append(errors, name in network_map, f"dhcp.vlans: unknown VLAN {name}")
            if name in interfaces:
                _append(errors, interfaces[name].get("enabled", True), f"dhcp.vlans: VLAN {name} is disabled")
    pools = dhcp.get("pools", {})
    _append(errors, isinstance(pools, Mapping), "dhcp.pools: must be a mapping")
    if isinstance(pools, Mapping):
        for name, pool in pools.items():
            if name not in network_map:
                errors.append(f"dhcp.pools.{name}: unknown VLAN")
                continue
            if not isinstance(pool, Mapping):
                errors.append(f"dhcp.pools.{name}: must be a mapping")
                continue
            start = _interface(pool.get("start"))
            end = _interface(pool.get("end"))
            _append(errors, start is not None and start.version == 4 and start.ip in network_map[name], f"dhcp.pools.{name}.start: outside the VLAN subnet")
            _append(errors, end is not None and end.version == 4 and end.ip in network_map[name], f"dhcp.pools.{name}.end: outside the VLAN subnet")
            if start is not None and end is not None:
                _append(errors, int(start.ip) <= int(end.ip), f"dhcp.pools.{name}: start must not be greater than end")

    reservations = dhcp.get("reservations", [])
    _append(errors, isinstance(reservations, list), "dhcp.reservations: must be a list")
    if isinstance(reservations, list):
        for index, item in enumerate(reservations):
            if not isinstance(item, Mapping):
                errors.append(f"dhcp.reservations[{index}]: must be a mapping")
                continue
            vlan = item.get("vlan")
            _append(errors, vlan in network_map, f"dhcp.reservations[{index}].vlan: unknown VLAN")
            _append(errors, _is_mac(item.get("mac")), f"dhcp.reservations[{index}].mac: invalid MAC")
            address = _interface(item.get("ip"))
            _append(errors, address is not None and address.version == 4, f"dhcp.reservations[{index}].ip: invalid IPv4 address")
            if address is not None and vlan in network_map:
                _append(errors, address.ip in network_map[vlan], f"dhcp.reservations[{index}].ip: outside the VLAN subnet")
            _append(errors, _hostname(item.get("hostname")), f"dhcp.reservations[{index}].hostname: invalid hostname")

    # --- firewall -----------------------------------------------------------
    host_aliases = firewall.get("hosts", {})
    port_aliases = firewall.get("port_aliases", {})
    _append(errors, isinstance(host_aliases, Mapping), "firewall.hosts: must be a mapping")
    _append(errors, isinstance(port_aliases, Mapping), "firewall.port_aliases: must be a mapping")
    host_names = set(host_aliases) | {"LOGS", "ROUTER_LAN", "EXTERNAL_PROXY"}
    port_names = set(port_aliases)
    network_alias_names = (
        {f"{name.upper()}_net" for name in network_map}
        | {f"{name.upper()}_v6net" for name in network_map}
    )
    group_alias_names = {"LOCAL_nets", "EXTERNAL_PROXY_SRC_nets", "EXTERNAL_PROXY_EXCLUDE_nets"}
    alias_names = host_names | port_names | network_alias_names | group_alias_names
    for name, address in host_aliases.items():
        _append(errors, _interface(address) is not None, f"firewall.hosts.{name}: invalid address")
    for name, ports in port_aliases.items():
        _append(errors, isinstance(ports, list) and len(ports) > 0, f"firewall.port_aliases.{name}: must be a non-empty list")
        if isinstance(ports, list):
            _append(errors, all(_port_range(port) for port in ports), f"firewall.port_aliases.{name}: invalid port or range")

    rules = firewall.get("rules", [])
    _append(errors, isinstance(rules, list) and len(rules) > 0, "firewall.rules: at least one rule is required")
    descriptions: list[str] = []
    if isinstance(rules, list):
        for index, rule in enumerate(rules):
            if not isinstance(rule, Mapping):
                errors.append(f"firewall.rules[{index}]: must be a mapping")
                continue
            description = rule.get("description")
            _append(errors, isinstance(description, str) and description.strip() != "", f"firewall.rules[{index}].description: required")
            if isinstance(description, str):
                descriptions.append(description)
            rule_interfaces = rule.get("interface")
            _append(errors, isinstance(rule_interfaces, list) and len(rule_interfaces) > 0, f"firewall.rules[{index}].interface: must be a non-empty list")
            if isinstance(rule_interfaces, list):
                for interface in rule_interfaces:
                    _append(errors, interface in set(interfaces) | {"wan"}, f"firewall.rules[{index}].interface: unknown interface {interface}")
                    if interface in interfaces:
                        _append(errors, interfaces[interface].get("enabled", True), f"firewall.rules[{index}].interface: VLAN {interface} is disabled")
            _append(errors, rule.get("action", "pass") in ACTIONS, f"firewall.rules[{index}].action: one of {sorted(ACTIONS)}")
            _append(errors, str(rule.get("protocol", "any")).lower() in PROTOCOLS, f"firewall.rules[{index}].protocol: unsupported protocol")
            _append(errors, rule.get("ip_protocol", "inet46") in IP_PROTOCOLS, f"firewall.rules[{index}].ip_protocol: one of {sorted(IP_PROTOCOLS)}")
            for field in ("source_net", "destination_net"):
                value = rule.get(field, "any")
                if isinstance(value, str) and value not in ("any", "(self)"):
                    _append(errors, value in alias_names or _network(value) is not None, f"firewall.rules[{index}].{field}: unknown alias {value}")
            port = rule.get("destination_port")
            if port is not None and not (isinstance(port, str) and port in port_names):
                _append(errors, _port_range(port), f"firewall.rules[{index}].destination_port: unknown port alias {port}")
    _append(errors, len(descriptions) == len(set(descriptions)), "firewall.rules: descriptions must be unique")

    checks = firewall.get("checks", {})
    if isinstance(checks, Mapping):
        expected = checks.get("expected_rule_count", 0)
        _append(errors, expected == len(rules), f"firewall.checks.expected_rule_count: expected {expected}, declared {len(rules)}")
        for description in checks.get("required_descriptions", []):
            _append(errors, description in descriptions, f"firewall.checks.required_descriptions: missing {description}")

    nat = firewall.get("nat", {})
    if isinstance(nat, Mapping):
        for index, rule in enumerate(nat.get("outbound", [])):
            if not isinstance(rule, Mapping):
                errors.append(f"firewall.nat.outbound[{index}]: must be a mapping")
                continue
            _append(errors, rule.get("source_net") in alias_names, f"firewall.nat.outbound[{index}].source_net: unknown alias")
            _append(errors, isinstance(rule.get("target"), str) and rule.get("target", "").strip() != "", f"firewall.nat.outbound[{index}].target: required")
        for index, rule in enumerate(nat.get("port_forwards", [])):
            if not isinstance(rule, Mapping):
                errors.append(f"firewall.nat.port_forwards[{index}]: must be a mapping")
                continue
            _append(errors, rule.get("target") in host_names, f"firewall.nat.port_forwards[{index}].target: unknown host alias")
            _append(errors, rule.get("destination_port") in port_names, f"firewall.nat.port_forwards[{index}].destination_port: unknown port alias")

    # --- shaper -------------------------------------------------------------
    wan_shaper = shaper.get("wan", {})
    if isinstance(wan_shaper, Mapping):
        _append(errors, isinstance(wan_shaper.get("download_mbps"), (int, float)) and wan_shaper.get("download_mbps", 0) > 0, "shaper.wan.download_mbps: must be positive")
        _append(errors, isinstance(wan_shaper.get("upload_mbps"), (int, float)) and wan_shaper.get("upload_mbps", 0) > 0, "shaper.wan.upload_mbps: must be positive")
        factor = wan_shaper.get("shaping_factor")
        _append(errors, isinstance(factor, (int, float)) and 0 < factor <= 1, "shaper.wan.shaping_factor: must be >0 and <=1")
        _append(errors, wan_shaper.get("scheduler") in SCHEDULERS, f"shaper.wan.scheduler: one of {sorted(SCHEDULERS)}")

    # --- dns ----------------------------------------------------------------
    hosts = dns.get("hosts", [])
    _append(errors, isinstance(hosts, list), "dns.hosts: must be a list")
    if isinstance(hosts, list):
        names: list[tuple[str, str]] = []
        for index, item in enumerate(hosts):
            if not isinstance(item, Mapping):
                errors.append(f"dns.hosts[{index}]: must be a mapping")
                continue
            hostname = item.get("hostname")
            domain = item.get("domain")
            _append(errors, _hostname(hostname), f"dns.hosts[{index}].hostname: invalid hostname")
            _append(errors, isinstance(domain, str) and "." in domain, f"dns.hosts[{index}].domain: expected a DNS zone")
            address = _interface(item.get("address"))
            _append(errors, address is not None and address.version == 4, f"dns.hosts[{index}].address: expected an IPv4 address")
            if isinstance(hostname, str) and isinstance(domain, str):
                names.append((hostname.lower(), domain.lower()))
        _append(errors, len(names) == len(set(names)), "dns.hosts: hostname/domain pairs must be unique")
    blocklists = dns.get("blocklists", {})
    if isinstance(blocklists, Mapping):
        policies = blocklists.get("policies", [])
        _append(errors, isinstance(policies, list) and len(policies) > 0, "dns.blocklists.policies: at least one policy is required")
        names: list[str] = []
        if isinstance(policies, list):
            for index, policy in enumerate(policies):
                if not isinstance(policy, Mapping):
                    errors.append(f"dns.blocklists.policies[{index}]: must be a mapping")
                    continue
                name = policy.get("name")
                _append(errors, isinstance(name, str) and name.strip() != "", f"dns.blocklists.policies[{index}].name: required")
                if isinstance(name, str):
                    names.append(name)
                _append(errors, isinstance(policy.get("providers"), list), f"dns.blocklists.policies[{index}].providers: must be a list")
                for provider in policy.get("providers", []):
                    _append(errors, provider in PROVIDERS, f"dns.blocklists.policies[{index}].providers: unknown provider {provider}")
                for source in policy.get("strict_sources", []):
                    _append(errors, source in interfaces, f"dns.blocklists.policies[{index}].strict_sources: unknown VLAN {source}")
        _append(errors, len(names) == len(set(names)), "dns.blocklists.policies: names must be unique")

    # --- portal -------------------------------------------------------------
    zone = portal.get("zone", {})
    if isinstance(zone, Mapping):
        _append(errors, zone.get("interface") in interfaces, "portal.zone.interface: unknown VLAN")
        for field in ("idletimeout", "hardtimeout"):
            value = zone.get(field)
            _append(errors, isinstance(value, int) and 0 <= value <= 10080, f"portal.zone.{field}: must be 0..10080")
        for address in zone.get("allowed_addresses", []):
            _append(errors, _network(address) is not None, "portal.zone.allowed_addresses: invalid CIDR")
        for mac in zone.get("allowed_mac_addresses", []):
            _append(errors, _is_mac(mac), "portal.zone.allowed_mac_addresses: invalid MAC")

    # --- ids ----------------------------------------------------------------
    _append(errors, ids.get("mode") in IDS_MODES, f"ids.mode: one of {sorted(IDS_MODES)}")
    _append(errors, isinstance(ids.get("rulesets"), Mapping), "ids.rulesets: must be a mapping")

    # --- flow ---------------------------------------------------------------
    netflow = flow.get("netflow", {})
    if isinstance(netflow, Mapping):
        _append(errors, netflow.get("version") in NETFLOW_VERSIONS, f"flow.netflow.version: one of {sorted(NETFLOW_VERSIONS)}")
        for target in netflow.get("targets", []):
            host, _, port = str(target).rpartition(":")
            _append(errors, bool(host) and port.isdigit() and 1 <= int(port) <= 65535, f"flow.netflow.targets: invalid collector {target}")
        for interface in netflow.get("interfaces", []):
            _append(errors, interface == "wan" or interface in interfaces, f"flow.netflow.interfaces: unknown interface {interface}")
        for field in ("active_timeout", "inactive_timeout"):
            value = netflow.get(field)
            _append(errors, isinstance(value, int) and 1 <= value <= 86400, f"flow.netflow.{field}: must be 1..86400")

    # --- ntopng -------------------------------------------------------------
    if ntopng.get("enabled", False):
        port = ntopng.get("listen_port")
        _append(errors, isinstance(port, int) and 1 <= port <= 65535, "ntopng.listen_port: must be 1..65535")
        for interface in ntopng.get("interfaces", []):
            _append(errors, interface in interfaces, f"ntopng.interfaces: unknown interface {interface}")

    # --- monitoring ---------------------------------------------------------
    exporter = monitoring.get("node_exporter", {})
    if isinstance(exporter, Mapping):
        port = exporter.get("listen_port")
        _append(errors, isinstance(port, int) and 1 <= port <= 65535, "monitoring.node_exporter.listen_port: must be 1..65535")
    for network_name in monitoring.get("scrape_networks", []):
        _append(errors, network_name in interfaces, f"monitoring.scrape_networks: unknown VLAN {network_name}")

    # --- logs ---------------------------------------------------------------
    syslog = logs.get("syslog", {})
    if isinstance(syslog, Mapping):
        _append(errors, syslog.get("transport") in SYSLOG_TRANSPORTS, f"logs.syslog.transport: one of {sorted(SYSLOG_TRANSPORTS)}")
        port = syslog.get("port")
        _append(errors, isinstance(port, int) and 1 <= port <= 65535, "logs.syslog.port: must be 1..65535")
        _append(errors, _interface(syslog.get("target")) is not None or _hostname(syslog.get("target")), "logs.syslog.target: expected an address or hostname")
        for level in syslog.get("level", []):
            _append(errors, level in {"debug", "info", "notice", "warn", "err", "crit", "alert", "emerg"}, f"logs.syslog.level: unknown level {level}")

    return errors


class FilterModule:
    """Expose validate_plan to Ansible."""

    def filters(self) -> dict[str, object]:
        return {"validate_plan": validate_plan}
