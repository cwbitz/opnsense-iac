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
LANGUAGE_RE = re.compile(r"^[a-z]{2,3}(_[A-Z]{2})?$")
RULESET_FILENAME_RE = re.compile(r"^[A-Za-z0-9_][A-Za-z0-9._-]*\.rules$")
ACTIONS = {"pass", "block", "reject"}
ACME_KEY_LENGTHS = {"key_2048", "key_3072", "key_4096", "key_ec256", "key_ec384"}
ACME_CAS = {
    "buypass",
    "buypass_test",
    "google",
    "google_test",
    "letsencrypt",
    "letsencrypt_test",
    "sslcom",
    "zerossl",
}
ACME_FQDN_RE = re.compile(
    r"^(\*\.)?([a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}$",
    re.IGNORECASE,
)
EMAIL_RE = re.compile(r"^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$")
DNS_PROVIDER_RE = re.compile(r"^dns_[a-z0-9_]+$")
CAPTIVEPORTAL_ZONE_KEYS = {
    "enable", "description", "interfaces", "idletimeout", "hardtimeout",
    "concurrentlogins", "roaming", "disableRules", "servername",
    "certificate", "template", "allowedAddresses", "allowedMACAddresses",
}
DNSMASQ_KEYS = {
    "enable", "port", "strictbind", "dnssec", "no_hosts", "log_queries",
    "strict_order", "domain_needed", "no_resolv", "no_private_reverse",
    "add_mac", "add_subnet", "strip_subnet", "dhcp", "dhcp_ranges",
    "dhcp_options", "hosts",
}
DNSMASQ_DHCP_KEYS = {
    "fqdn", "domain", "local", "authoritative", "default_fw_rules",
    "enable_ra", "host_ping",
}
DNSMASQ_RANGE_KEYS = {
    "description", "interface", "set_tag", "start_addr", "end_addr",
    "subnet_mask", "constructor", "mode", "prefix_len", "lease_time",
    "domain_type", "domain", "nosync", "ra_mode", "ra_priority",
    "ra_mtu", "ra_interval", "ra_router_lifetime",
}
DNSMASQ_OPTION_KEYS = {
    "description", "type", "option", "option6", "interface", "tag",
    "set_tag", "value", "force",
}
DNSMASQ_HOST_KEYS = {
    "descr", "host", "domain", "local", "ip", "cnames", "client_id",
    "hwaddr", "lease_time", "ignore", "set_tag", "comments", "aliases",
}
UNBOUND_LOCAL_ZONE_TYPES = {
    "static", "transparent", "typetransparent", "redirect", "deny",
    "refuse", "inform", "always_nxdomain", "always_refuse",
    "always_transparent", "inform_deny", "nodefault",
}
UNBOUND_KEYS = {"general", "advanced", "acls", "dnsbl", "hosts", "dots", "cron"}
UNBOUND_GENERAL_KEYS = {
    "enable", "port", "stats", "active_interface", "dnssec", "dns64",
    "regdhcp", "regdhcpdomain", "regdhcpstatic", "noreglladdr6",
    "noregrecords", "cacheflush", "local_zone_type", "outgoing_interface",
    "enable_wpad",
}
UNBOUND_HOST_KEYS = {
    "enable", "hostname", "domain", "rr", "mxprio", "mx", "ttl",
    "server", "txtdata", "addptr", "description",
}
UNBOUND_POLICY_KEYS = {
    "enable", "description", "type", "lists", "allowlists", "blocklists",
    "wildcards", "source_nets", "address", "nxdomain", "cache_ttl",
}
UNBOUND_POLICY_REQUIRED = {
    "description", "type", "lists", "allowlists", "blocklists", "wildcards",
    "source_nets", "address", "nxdomain", "cache_ttl",
}
ACME_CERT_KEYS = {
    "enable", "name", "altNames", "account", "validationMethod",
    "keyLength", "renewInterval", "autoRenewal",
}
PROTOCOLS = {
    "any", "tcp", "udp", "tcp/udp", "icmp", "ipv6-icmp", "icmp/ipv6-icmp",
    "esp", "ah", "gre", "igmp", "ospf", "pim", "sctp", "tcp/udp/icmp",
}
IP_PROTOCOLS = {"inet", "inet6", "inet46"}
SCHEDULERS = {"fifo", "rr", "qfq", "fq_codel", "fq_pie"}
SURICATA_MODES = {"pcap", "netmap", "divert"}
NETFLOW_VERSIONS = {"v5", "v9"}
SYSLOG_TRANSPORTS = {"udp4", "tcp4", "udp6", "tcp6", "tls4", "tls6"}
NTOPng_SEVERITIES = {"debug", "info", "notice", "warning", "error", "critical", "emergency"}
NTFY_TOPIC_RE = re.compile(r"^[A-Za-z0-9_-]{1,64}$")
WAN_PROTOS = {"pppoe", "dhcp", "static", "none"}
WEBGUI_THEMES = {"opnsense", "opnsense-dark", "opnsense-auto"}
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


def _is_bool(value: object) -> bool:
    return isinstance(value, bool) or (isinstance(value, int) and value in (0, 1))


def _truthy(value: object) -> bool:
    return _is_bool(value) and bool(value)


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


def _ip(value: object) -> ipaddress._BaseAddress | None:
    try:
        return ipaddress.ip_address(str(value))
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


def _cron_field(value: object, low: int, high: int) -> bool:
    if isinstance(value, int) and not isinstance(value, bool):
        value = str(value)
    if not isinstance(value, str) or not value.strip():
        return False
    for item in value.split(","):
        item = item.strip()
        if item == "*":
            continue
        base, sep, step = item.partition("/")
        if sep and (not step.isdigit() or int(step) < 1):
            return False
        if "-" in base:
            start, end = base.split("-", 1)
            if not (start.isdigit() and end.isdigit() and low <= int(start) <= int(end) <= high):
                return False
        elif base.isdigit():
            if not low <= int(base) <= high:
                return False
        else:
            return False
    return True


def _hostname(value: object) -> bool:
    return isinstance(value, str) and bool(HOST_RE.match(value))


def _domain(value: object) -> bool:
    if not isinstance(value, str) or value.strip() == "":
        return False
    return all(_hostname(label) for label in value.rstrip(".").split("."))


def _san_matches(hostname: object, names: list[str]) -> bool:
    if not isinstance(hostname, str) or not hostname:
        return False
    host = hostname.lower().rstrip(".")
    for raw in names:
        if not isinstance(raw, str) or not raw:
            continue
        name = raw.lower().rstrip(".")
        if host == name:
            return True
        if name.startswith("*."):
            suffix = name[1:]
            if host.endswith(suffix):
                prefix = host[:-len(suffix)]
                if prefix and "." not in prefix:
                    return True
    return False


def _append(errors: list[str], condition: bool, message: str) -> None:
    if not condition:
        errors.append(message)



_OPERATOR_PATH_REMAP = [
    (re.compile(r"(?<![\w.])network\.interfaces\b"), "interfaces.assignments"),
    (re.compile(r"(?<![\w.])flow\.netflow\b"), "reporting.netflow"),
    (re.compile(r"(?<![\w.])flow\.vnstat\b"), "services.vnstat"),
    (re.compile(r"(?<![\w.])network(?=[.:])"), "interfaces"),
    (re.compile(r"(?<![\w.])dnsmasq(?=[.:])"), "services.dnsmasq"),
    (re.compile(r"(?<![\w.])unbound(?=[.:])"), "services.unbound"),
    (re.compile(r"(?<![\w.])mdns_repeater(?=[.:])"), "services.mdns_repeater"),
    (re.compile(r"(?<![\w.])acme(?=[.:])"), "services.acme"),
    (re.compile(r"(?<![\w.])captiveportal(?=[.:])"), "services.captiveportal"),
    (re.compile(r"(?<![\w.])suricata(?=[.:])"), "services.suricata"),
    (re.compile(r"(?<![\w.])node_exporter(?=[.:])"), "services.node_exporter"),
    (re.compile(r"(?<![\w.])monit(?=[.:])"), "services.monit"),
    (re.compile(r"(?<![\w.])ntopng(?=[.:])"), "services.ntopng"),
    (re.compile(r"(?<![\w.])shaper(?=[.:])"), "firewall.shaper"),
    (re.compile(r"(?<![\w.])syslog(?=[.:])"), "system.logging"),
    (re.compile(r"(?<![\w.])netbird(?=[.:])"), "vpn.netbird"),
]


def _operator_error(error: str) -> str:
    """Rewrite resolved-config paths to the operator's GUI-domain paths."""
    for pattern, replacement in _OPERATOR_PATH_REMAP:
        error = pattern.sub(replacement, error)
    return error

def validate_plan(network: object = None, **kwargs: object) -> list[str]:
    """Return a list of human-readable validation errors (empty when valid)."""
    errors: list[str] = []
    dnsmasq = kwargs.get("dnsmasq")
    firewall = kwargs.get("firewall")
    shaper = kwargs.get("shaper")
    unbound = kwargs.get("unbound")
    mdns_repeater = kwargs.get("mdns_repeater")
    captiveportal = kwargs.get("captiveportal")
    suricata = kwargs.get("suricata")
    flow = kwargs.get("flow")
    ntopng = kwargs.get("ntopng")
    node_exporter = kwargs.get("node_exporter")
    monit = kwargs.get("monit")
    syslog = kwargs.get("syslog")
    system = kwargs.get("system")
    lobby = kwargs.get("lobby")
    acme = kwargs.get("acme")
    netbird = kwargs.get("netbird")

    for name, value in (
        ("network", network), ("dnsmasq", dnsmasq), ("firewall", firewall),
        ("shaper", shaper), ("unbound", unbound), ("mdns_repeater", mdns_repeater),
        ("captiveportal", captiveportal), ("suricata", suricata),
        ("flow", flow), ("ntopng", ntopng), ("node_exporter", node_exporter),
        ("monit", monit), ("syslog", syslog), ("system", system), ("lobby", lobby),
        ("acme", acme), ("netbird", netbird),
    ):
        _append(errors, isinstance(value, Mapping), f"{name}: must be a mapping")

    if not all(isinstance(v, Mapping) for v in (network, dnsmasq, firewall, shaper, unbound, mdns_repeater, captiveportal, suricata, flow, ntopng, node_exporter, monit, syslog, acme, netbird, lobby)):
        return [_operator_error(error) for error in errors]

    # --- system -------------------------------------------------------------
    theme = kwargs.get("theme")
    if theme is not None:
        _append(errors, theme in WEBGUI_THEMES, f"system.theme: one of {sorted(WEBGUI_THEMES)}")
    if isinstance(system, Mapping):
        _append(errors, bool(ZONE_RE.match(str(system.get("timezone", "")))), "system.timezone: expected Area/City")
        _append(errors, bool(LANGUAGE_RE.match(str(system.get("language", "")))), "system.language: expected a locale code such as en_US or zh_CN")
        timeservers = system.get("timeservers", "")
        if isinstance(timeservers, list):
            _append(errors, len(timeservers) > 0, "system.timeservers: at least one server is required")
            ntp_tokens = [str(item) for item in timeservers]
        else:
            _append(errors, isinstance(timeservers, str) and len(timeservers.split()) > 0, "system.timeservers: at least one server is required")
            ntp_tokens = str(timeservers).split() if isinstance(timeservers, str) else []
        for item in ntp_tokens:
            _append(errors, _domain(item) or _hostname(item) or _ip(item) is not None, "system.timeservers: entries must be hostnames or IP addresses")
        dns_servers = system.get("dnsserver")
        _append(errors, isinstance(dns_servers, list), "system.dnsserver: must be a list")
        if isinstance(dns_servers, list):
            for server in dns_servers:
                _append(errors, _ip(server) is not None, "system.dnsserver: entries must be IP addresses")
        _append(errors, _is_bool(system.get("prefer_ipv4", False)), "system.prefer_ipv4: must be a boolean")
        ssh = system.get("ssh", {})
        _append(errors, isinstance(ssh, Mapping), "system.ssh: must be a mapping")
        if isinstance(ssh, Mapping):
            _append(errors, _is_bool(ssh.get("enable")), "system.ssh.enable: must be a boolean")
            port = ssh.get("port")
            _append(errors, isinstance(port, int) and not isinstance(port, bool) and 1 <= port <= 65535, "system.ssh.port: must be 1..65535")
            _append(errors, _is_bool(ssh.get("passwordauth")), "system.ssh.passwordauth: must be a boolean")
            _append(errors, _is_bool(ssh.get("kbdinteractive")), "system.ssh.kbdinteractive: must be a boolean")
            root_login = ssh.get("permitrootlogin")
            _append(
                errors,
                root_login in (False, "prohibit-password", "without-password"),
                "system.ssh.permitrootlogin: must be false or prohibit-password",
            )
            if root_login not in (False,):
                _append(
                    errors,
                    _is_bool(ssh.get("passwordauth")) and not bool(ssh.get("passwordauth")),
                    "system.ssh.permitrootlogin: key-only root login requires passwordauth false",
                )
        webgui = system.get("webgui", {})
        _append(errors, isinstance(webgui, Mapping), "system.webgui: must be a mapping")
        if isinstance(webgui, Mapping):
            _append(
                errors,
                webgui.get("protocol") in {"http", "https"},
                "system.webgui.protocol: must be 'http' or 'https'",
            )
            _append(
                errors,
                _is_bool(webgui.get("disablehttpredirect")),
                "system.webgui.disablehttpredirect: must be a boolean",
            )
            timeout = webgui.get("session_timeout")
            _append(
                errors,
                isinstance(timeout, int) and not isinstance(timeout, bool) and 1 <= timeout <= 1440,
                "system.webgui.session_timeout: must be an integer in 1..1440 minutes",
            )
        pkg = system.get("pkg", {})
        _append(errors, isinstance(pkg, Mapping), "system.pkg: must be a mapping")
        if isinstance(pkg, Mapping):
            _append(errors, pkg.get("ip_version") in (0, 4, 6), "system.pkg.ip_version: one of 0, 4, 6")

        firmware = system.get("firmware", {})
        _append(errors, isinstance(firmware, Mapping), "system.firmware: must be a mapping")
        if isinstance(firmware, Mapping):
            for key in ("auto_update", "reboot"):
                _append(
                    errors,
                    _is_bool(firmware.get(key)),
                    f"system.firmware.{key}: must be a boolean",
                )

    if isinstance(lobby, Mapping):
        dashboard = lobby.get("dashboard", {})
        _append(errors, isinstance(dashboard, Mapping), "lobby.dashboard: must be a mapping")
        if isinstance(dashboard, Mapping):
            widgets = dashboard.get("widgets", [])
            _append(errors, isinstance(widgets, list), "lobby.dashboard.widgets: must be a list")
            if isinstance(widgets, list):
                widget_ids: list[str] = []
                for index, widget in enumerate(widgets):
                    if not isinstance(widget, Mapping):
                        errors.append(f"lobby.dashboard.widgets[{index}]: must be a mapping")
                        continue
                    widget_id = widget.get("id") or widget.get("type")
                    _append(
                        errors,
                        isinstance(widget_id, str) and widget_id.strip() != "",
                        f"lobby.dashboard.widgets[{index}].id: required",
                    )
                    if isinstance(widget_id, str):
                        widget_ids.append(widget_id)
                    for field, minimum, maximum in (("x", 0, 11), ("y", 0, 100000), ("w", 1, 12)):
                        value = widget.get(field)
                        _append(
                            errors,
                            isinstance(value, int)
                            and not isinstance(value, bool)
                            and minimum <= value <= maximum,
                            f"lobby.dashboard.widgets[{index}].{field}: must be {minimum}..{maximum}",
                        )
                    if "h" in widget:
                        height = widget.get("h")
                        _append(
                            errors,
                            isinstance(height, int)
                            and not isinstance(height, bool)
                            and 1 <= height <= 10000,
                            f"lobby.dashboard.widgets[{index}].h: must be 1..10000",
                        )
                    if "minW" in widget:
                        min_w = widget.get("minW")
                        _append(
                            errors,
                            isinstance(min_w, int)
                            and not isinstance(min_w, bool)
                            and 1 <= min_w <= 12,
                            f"lobby.dashboard.widgets[{index}].minW: must be 1..12",
                        )
                    if "sizeToContent" in widget:
                        size = widget.get("sizeToContent")
                        _append(
                            errors,
                            (isinstance(size, int) and not isinstance(size, bool) and 0 <= size <= 10000)
                            or isinstance(size, bool),
                            f"lobby.dashboard.widgets[{index}].sizeToContent: must be a boolean or 0..10000",
                        )
                    if "widget" in widget:
                        _append(
                            errors,
                            isinstance(widget.get("widget"), Mapping),
                            f"lobby.dashboard.widgets[{index}].widget: must be a mapping",
                        )
                _append(
                    errors,
                    len(widget_ids) == len(set(widget_ids)),
                    "lobby.dashboard.widgets: ids must be unique",
                )

    # --- network ------------------------------------------------------------
    interfaces = network.get("interfaces", {})
    _append(errors, isinstance(interfaces, Mapping) and len(interfaces) > 0, "network.interfaces: at least one interface is required")
    if not isinstance(interfaces, Mapping):
        return [_operator_error(error) for error in errors]

    vlan_ids: list[int] = []
    interface_ids: list[str] = []
    track6_prefix_ids: list[int] = []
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
        _append(errors, isinstance(cfg.get("enable"), bool), f"network.interfaces.{name}.enable: must be a boolean")
        _append(errors, isinstance(cfg.get("ipv6", False), bool), f"network.interfaces.{name}.ipv6: must be a boolean")
        _append(errors, isinstance(cfg.get("native", False), bool), f"network.interfaces.{name}.native: must be a boolean")
        if cfg.get("ipv6", False) is True:
            prefix_id = cfg.get("track6_prefix_id")
            _append(
                errors,
                isinstance(prefix_id, int)
                and not isinstance(prefix_id, bool)
                and 0 <= prefix_id <= 65535,
                f"network.interfaces.{name}.track6_prefix_id: must be 0..65535 when ipv6 is true",
            )
            if isinstance(prefix_id, int) and not isinstance(prefix_id, bool):
                track6_prefix_ids.append(prefix_id)
        elif "track6_prefix_id" in cfg:
            prefix_id = cfg.get("track6_prefix_id")
            _append(
                errors,
                prefix_id is None
                or (
                    isinstance(prefix_id, int)
                    and not isinstance(prefix_id, bool)
                    and 0 <= prefix_id <= 65535
                ),
                f"network.interfaces.{name}.track6_prefix_id: must be 0..65535",
            )

    _append(errors, len(vlan_ids) == len(set(vlan_ids)), "network.interfaces: VLAN IDs must be unique")
    _append(errors, len(interface_ids) == len(set(interface_ids)), "network.interfaces: interface_id values must be unique")
    _append(errors, len(track6_prefix_ids) == len(set(track6_prefix_ids)), "network.interfaces: track6_prefix_id values must be unique")

    wan = network.get("wan", {})
    _append(errors, isinstance(wan, Mapping), "network.wan: must be a mapping")
    if isinstance(wan, Mapping):
        _append(errors, wan.get("proto") in WAN_PROTOS, f"network.wan.proto: one of {sorted(WAN_PROTOS)}")
        _append(errors, wan.get("interface_id") == "wan", "network.wan.interface_id: must be 'wan'")
        _append(errors, isinstance(wan.get("mtu"), int) and not isinstance(wan.get("mtu"), bool) and 576 <= int(wan["mtu"]) <= 65535, "network.wan.mtu: must be 576..65535")
        _append(errors, isinstance(wan.get("mss"), int) and not isinstance(wan.get("mss"), bool) and 536 <= int(wan["mss"]) <= 9216, "network.wan.mss: must be 536..9216")
        _append(errors, isinstance(wan.get("pd_len"), int) and not isinstance(wan.get("pd_len"), bool) and 48 <= int(wan["pd_len"]) <= 64, "network.wan.pd_len: must be 48..64")
        if isinstance(wan.get("mtu"), int) and isinstance(wan.get("mss"), int):
            _append(errors, wan["mss"] <= wan["mtu"] - 40, "network.wan.mss: must not exceed network.wan.mtu - 40")

    devices = network.get("devices", {})
    if isinstance(devices, Mapping):
        for key in ("wan_mac", "trunk_mac"):
            mac = devices.get(key, "")
            _append(errors, mac in ("", None) or _is_mac(mac), f"network.devices.{key}: expected a MAC or an empty string")

    ipv6 = network.get("ipv6", {})
    if isinstance(ipv6, Mapping) and ipv6.get("enable", False):
        _append(errors, isinstance(ipv6.get("ra", True), bool), "network.ipv6.ra: must be a boolean")
    xproxy = network.get("xproxy", {})
    if isinstance(xproxy, Mapping):
        gateway = xproxy.get("gateway", {})
        if isinstance(gateway, Mapping):
            gateway_keys = {"name", "name6", "group", "group6", "backup", "backup6", "monitor", "monitor_ip", "monitor_ip6"}
            _append(errors, gateway.keys() - gateway_keys == set(), "network.xproxy.gateway: unknown keys")
            names = []
            for key in ("name", "name6", "group", "group6", "backup", "backup6"):
                value = gateway.get(key)
                _append(
                    errors,
                    isinstance(value, str) and re.match(r"^[A-Za-z0-9_-]{1,32}$", value) is not None,
                    f"network.xproxy.gateway.{key}: expected a gateway name",
                )
                if isinstance(value, str):
                    names.append(value)
            _append(
                errors,
                len(names) == len(set(names)),
                "network.xproxy.gateway: gateway and group names must be unique",
            )
            _append(errors, isinstance(gateway.get("monitor", True), bool), "network.xproxy.gateway.monitor: must be a boolean")
            for key in ("monitor_ip", "monitor_ip6"):
                value = gateway.get(key)
                if value not in ("", None):
                    address = _interface(value)
                    _append(errors, address is not None, f"network.xproxy.gateway.{key}: expected an IP address")
        elif gateway:
            _append(errors, False, "network.xproxy.gateway: must be a mapping")
        transit = xproxy.get("transit", {})
        if isinstance(transit, Mapping):
            transit6 = _interface(transit.get("ipv6"))
            peer6 = _interface(transit.get("peer_address6"))
            _append(errors, _interface(transit.get("peer_address")) is not None, "network.xproxy.transit.peer_address: expected an IPv4 address")
            _append(errors, transit6 is not None and transit6.version == 6, "network.xproxy.transit.ipv6: expected an IPv6 CIDR")
            _append(errors, peer6 is not None and peer6.version == 6, "network.xproxy.transit.peer_address6: expected an IPv6 address")
            _append(errors, transit.get("interface_id") in interface_ids, "network.xproxy.transit.interface_id: unknown interface_id")
        routing = xproxy.get("policy_routing", {})
        if isinstance(routing, Mapping):
            for source in routing.get("sources", []):
                _append(errors, source in network_map, f"network.xproxy.policy_routing.sources: unknown VLAN {source}")
            for source in routing.get("sources6", []):
                _append(errors, source in network_map, f"network.xproxy.policy_routing.sources6: unknown VLAN {source}")
            for excluded in routing.get("exclude_networks", []):
                excluded_net = _network(excluded)
                _append(
                    errors,
                    excluded in network_map
                    or (isinstance(excluded, str) and excluded_net is not None and excluded_net.version == 4),
                    f"network.xproxy.policy_routing.exclude_networks: expected a VLAN or IPv4 CIDR, got {excluded}",
                )

    # --- dnsmasq ------------------------------------------------------------
    _append(errors, dnsmasq.keys() - DNSMASQ_KEYS == set(), "dnsmasq: unknown keys")
    for key in (
        "enable", "strictbind", "dnssec", "no_hosts", "log_queries",
        "strict_order", "domain_needed", "no_resolv", "no_private_reverse",
        "add_subnet", "strip_subnet",
    ):
        _append(errors, _is_bool(dnsmasq.get(key)), f"dnsmasq.{key}: must be a boolean")
    port = dnsmasq.get("port")
    _append(
        errors,
        isinstance(port, int) and not isinstance(port, bool) and 1 <= port <= 65535,
        "dnsmasq.port: must be 1..65535",
    )
    _append(
        errors,
        dnsmasq.get("add_mac") in ("", "standard", "base64", "text"),
        "dnsmasq.add_mac: one of '', 'standard', 'base64' or 'text'",
    )
    dhcp = dnsmasq.get("dhcp", {})
    _append(errors, isinstance(dhcp, Mapping), "dnsmasq.dhcp: must be a mapping")
    if isinstance(dhcp, Mapping):
        _append(errors, dhcp.keys() - DNSMASQ_DHCP_KEYS == set(), "dnsmasq.dhcp: unknown keys")
        for key in ("fqdn", "local", "authoritative", "default_fw_rules", "enable_ra", "host_ping"):
            _append(errors, _is_bool(dhcp.get(key)), f"dnsmasq.dhcp.{key}: must be a boolean")
        _append(errors, _domain(dhcp.get("domain")), "dnsmasq.dhcp.domain: invalid domain")
    system_domain = str(system.get("domain", "")) if isinstance(system, Mapping) else ""
    by_id = {
        cfg.get("interface_id"): name
        for name, cfg in interfaces.items()
        if isinstance(cfg, Mapping) and cfg.get("interface_id")
    }
    ranges = dnsmasq.get("dhcp_ranges", [])
    _append(
        errors,
        isinstance(ranges, list) and len(ranges) > 0,
        "dnsmasq.dhcp_ranges: at least one range is required",
    )
    range_descriptions: list[str] = []
    if isinstance(ranges, list):
        for index, item in enumerate(ranges):
            if not isinstance(item, Mapping):
                errors.append(f"dnsmasq.dhcp_ranges[{index}]: must be a mapping")
                continue
            _append(errors, item.keys() - DNSMASQ_RANGE_KEYS == set(), f"dnsmasq.dhcp_ranges[{index}]: unknown keys")
            description = item.get("description")
            _append(
                errors,
                isinstance(description, str) and description.strip() != "",
                f"dnsmasq.dhcp_ranges[{index}].description: required",
            )
            if isinstance(description, str):
                range_descriptions.append(description)
            interface = item.get("interface")
            vlan_name = by_id.get(interface)
            _append(
                errors,
                vlan_name is not None,
                f"dnsmasq.dhcp_ranges[{index}].interface: unknown interface {interface}",
            )
            start_ip = _interface(item.get("start_addr"))
            end_ip = _interface(item.get("end_addr"))
            _append(
                errors,
                start_ip is not None and start_ip.version == 4,
                f"dnsmasq.dhcp_ranges[{index}].start_addr: invalid IPv4 address",
            )
            _append(
                errors,
                end_ip is not None and end_ip.version == 4,
                f"dnsmasq.dhcp_ranges[{index}].end_addr: invalid IPv4 address",
            )
            if vlan_name is not None:
                subnet = network_map.get(vlan_name)
                if subnet is not None:
                    _append(
                        errors,
                        start_ip is not None and start_ip.version == 4 and start_ip.ip in subnet,
                        f"dnsmasq.dhcp_ranges[{index}].start_addr: outside the VLAN subnet",
                    )
                    _append(
                        errors,
                        end_ip is not None and end_ip.version == 4 and end_ip.ip in subnet,
                        f"dnsmasq.dhcp_ranges[{index}].end_addr: outside the VLAN subnet",
                    )
            if start_ip is not None and end_ip is not None:
                _append(
                    errors,
                    int(start_ip.ip) <= int(end_ip.ip),
                    f"dnsmasq.dhcp_ranges[{index}]: range start must not be greater than end",
                )
            lease_time = item.get("lease_time")
            _append(
                errors,
                isinstance(lease_time, int) and not isinstance(lease_time, bool) and lease_time > 0,
                f"dnsmasq.dhcp_ranges[{index}].lease_time: must be a positive integer",
            )
            _append(
                errors,
                item.get("domain_type") in {"range", "interface"},
                f"dnsmasq.dhcp_ranges[{index}].domain_type: one of ['interface', 'range']",
            )
            domain = item.get("domain")
            _append(errors, _domain(domain), f"dnsmasq.dhcp_ranges[{index}].domain: invalid domain")
            if vlan_name is not None and isinstance(domain, str):
                expected = f"{vlan_name}.{system_domain}" if system_domain else vlan_name
                _append(
                    errors,
                    domain == expected,
                    f"dnsmasq.dhcp_ranges[{index}].domain: expected {expected}",
                )
            if "nosync" in item:
                _append(errors, _is_bool(item.get("nosync")), f"dnsmasq.dhcp_ranges[{index}].nosync: must be a boolean")
            if "prefix_len" in item:
                prefix_len = item.get("prefix_len")
                _append(errors, isinstance(prefix_len, int) and not isinstance(prefix_len, bool) and 1 <= prefix_len <= 64, f"dnsmasq.dhcp_ranges[{index}].prefix_len: must be 1..64")
        _append(
            errors,
            len(range_descriptions) == len(set(range_descriptions)),
            "dnsmasq.dhcp_ranges: descriptions must be unique",
        )
    options = dnsmasq.get("dhcp_options", [])
    _append(errors, isinstance(options, list), "dnsmasq.dhcp_options: must be a list")
    if isinstance(options, list):
        option_descriptions: list[str] = []
        for index, item in enumerate(options):
            if not isinstance(item, Mapping):
                errors.append(f"dnsmasq.dhcp_options[{index}]: must be a mapping")
                continue
            _append(errors, item.keys() - DNSMASQ_OPTION_KEYS == set(), f"dnsmasq.dhcp_options[{index}]: unknown keys")
            description = item.get("description")
            _append(
                errors,
                isinstance(description, str) and description.strip() != "",
                f"dnsmasq.dhcp_options[{index}].description: required",
            )
            if isinstance(description, str):
                option_descriptions.append(description)
            option_type = item.get("type", "set")
            _append(errors, option_type in {"set", "match"}, f"dnsmasq.dhcp_options[{index}].type: one of ['set', 'match']")
            option = item.get("option")
            option6 = item.get("option6")
            has_v4 = isinstance(option, int) and not isinstance(option, bool) and 1 <= option <= 255
            has_v6 = isinstance(option6, int) and not isinstance(option6, bool) and 1 <= option6 <= 255
            _append(
                errors,
                has_v4 or has_v6,
                f"dnsmasq.dhcp_options[{index}]: set option or option6 between 1 and 255",
            )
            if "option" in item:
                _append(errors, has_v4, f"dnsmasq.dhcp_options[{index}].option: must be 1..255")
            if "option6" in item:
                _append(errors, has_v6, f"dnsmasq.dhcp_options[{index}].option6: must be 1..255")
            if "interface" in item:
                _append(
                    errors,
                    item.get("interface") in by_id,
                    f"dnsmasq.dhcp_options[{index}].interface: unknown interface {item.get('interface')}",
                )
            if "tag" in item:
                tags = item.get("tag")
                _append(
                    errors,
                    isinstance(tags, list) and all(isinstance(tag, str) and tag for tag in tags),
                    f"dnsmasq.dhcp_options[{index}].tag: must be a list of strings",
                )
            if "set_tag" in item:
                _append(
                    errors,
                    isinstance(item.get("set_tag"), str) and item.get("set_tag").strip() != "",
                    f"dnsmasq.dhcp_options[{index}].set_tag: must be a non-empty string",
                )
            if option_type == "match":
                _append(errors, bool(item.get("set_tag")), f"dnsmasq.dhcp_options[{index}].set_tag: required for match")
                _append(errors, "interface" not in item, f"dnsmasq.dhcp_options[{index}].interface: not allowed for match")
                _append(errors, "tag" not in item, f"dnsmasq.dhcp_options[{index}].tag: not allowed for match")
            if "value" in item:
                _append(errors, isinstance(item.get("value"), str), f"dnsmasq.dhcp_options[{index}].value: must be a string")
            if "force" in item:
                _append(errors, _is_bool(item.get("force")), f"dnsmasq.dhcp_options[{index}].force: must be a boolean")
            if option == 119 and isinstance(item.get("value"), str):
                domains = [part.strip() for part in item["value"].split(",") if part.strip()]
                _append(
                    errors,
                    len(domains) > 0 and all(_domain(domain) for domain in domains),
                    f"dnsmasq.dhcp_options[{index}].value: expected a comma-separated domain list",
                )
        _append(
            errors,
            len(option_descriptions) == len(set(option_descriptions)),
            "dnsmasq.dhcp_options: descriptions must be unique",
        )
    hosts = dnsmasq.get("hosts", [])
    _append(errors, isinstance(hosts, list), "dnsmasq.hosts: must be a list")
    if isinstance(hosts, list):
        host_descriptions: list[str] = []
        seen_macs: list[str] = []
        seen_ips: list[str] = []
        for index, item in enumerate(hosts):
            if not isinstance(item, Mapping):
                errors.append(f"dnsmasq.hosts[{index}]: must be a mapping")
                continue
            _append(errors, item.keys() - DNSMASQ_HOST_KEYS == set(), f"dnsmasq.hosts[{index}]: unknown keys")
            description = item.get("descr")
            _append(
                errors,
                isinstance(description, str) and description.strip() != "",
                f"dnsmasq.hosts[{index}].descr: required",
            )
            if isinstance(description, str):
                host_descriptions.append(description)
            _append(errors, _hostname(item.get("host")) or item.get("host") == "*", f"dnsmasq.hosts[{index}].host: invalid hostname")
            domain = item.get("domain")
            _append(errors, _domain(domain), f"dnsmasq.hosts[{index}].domain: invalid domain")
            if "local" in item:
                _append(errors, _is_bool(item.get("local")), f"dnsmasq.hosts[{index}].local: must be a boolean")
            if "ignore" in item:
                _append(errors, _is_bool(item.get("ignore")), f"dnsmasq.hosts[{index}].ignore: must be a boolean")
            addresses = item.get("ip")
            _append(
                errors,
                isinstance(addresses, list) and len(addresses) > 0,
                f"dnsmasq.hosts[{index}].ip: must be a non-empty list",
            )
            if isinstance(addresses, list):
                for address_text in addresses:
                    address = _interface(address_text)
                    _append(
                        errors,
                        address is not None and address.version == 4,
                        f"dnsmasq.hosts[{index}].ip: invalid IPv4 address",
                    )
                    if address is None or address.version != 4:
                        continue
                    normalized = str(address.ip)
                    _append(
                        errors,
                        normalized not in seen_ips,
                        f"dnsmasq.hosts[{index}].ip: duplicate address {normalized}",
                    )
                    seen_ips.append(normalized)
                    matched_vlan = next(
                        (name for name, subnet in network_map.items() if address.ip in subnet),
                        None,
                    )
                    if matched_vlan is None:
                        errors.append(f"dnsmasq.hosts[{index}].ip: outside every VLAN subnet")
                    elif isinstance(domain, str) and system_domain:
                        expected = f"{matched_vlan}.{system_domain}"
                        _append(
                            errors,
                            domain == expected,
                            f"dnsmasq.hosts[{index}].domain: expected {expected}",
                        )
            macs = item.get("hwaddr")
            _append(
                errors,
                isinstance(macs, list) and len(macs) > 0,
                f"dnsmasq.hosts[{index}].hwaddr: must be a non-empty list",
            )
            if isinstance(macs, list):
                for mac in macs:
                    _append(errors, _is_mac(mac), f"dnsmasq.hosts[{index}].hwaddr: invalid MAC")
                    if isinstance(mac, str):
                        normalized = mac.lower()
                        _append(
                            errors,
                            normalized not in seen_macs,
                            f"dnsmasq.hosts[{index}].hwaddr: duplicate MAC {normalized}",
                        )
                        seen_macs.append(normalized)
        _append(
            errors,
            len(host_descriptions) == len(set(host_descriptions)),
            "dnsmasq.hosts: descriptions must be unique",
        )

    # --- firewall -----------------------------------------------------------
    _append(errors, _is_bool(firewall.get("enable")), "firewall.enable: must be a boolean")
    geoip = firewall.get("geoip", {})
    _append(errors, isinstance(geoip, Mapping), "firewall.geoip: must be a mapping")
    if isinstance(geoip, Mapping):
        _append(errors, geoip.keys() - {"url"} == set(), "firewall.geoip: unknown keys")
        geoip_url = geoip.get("url", "")
        _append(
            errors,
            isinstance(geoip_url, str)
            and (geoip_url.strip() == "" or re.match(r"^https?://[^\s]+$", geoip_url.strip()) is not None),
            "firewall.geoip.url: expected an empty string or an http(s) URL",
        )
    host_aliases = firewall.get("hosts", {})
    port_aliases = firewall.get("port_aliases", {})
    _append(errors, isinstance(host_aliases, Mapping), "firewall.hosts: must be a mapping")
    _append(errors, isinstance(port_aliases, Mapping), "firewall.port_aliases: must be a mapping")
    host_names = set(host_aliases) | {"ROUTER_LAN"}
    port_names = set(port_aliases)
    network_alias_names = {f"{name.upper()}_net" for name in network_map}
    interface_names = {
        str(cfg.get("interface_id"))
        for cfg in interfaces.values()
        if isinstance(cfg, Mapping) and cfg.get("interface_id")
    } | {"wan"}
    group_alias_names = {
        "LOCAL_nets",
        "LOCAL_v6nets",
        "LOCAL_SCOPE_v4nets",
        "NETBIRD_net",
        "XPROXY_SRC_nets",
        "XPROXY_EXCLUDE_nets",
    }
    alias_names = host_names | port_names | network_alias_names | group_alias_names | interface_names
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
                    _append(errors, interface in set(interfaces) | {"wan", "netbird"}, f"firewall.rules[{index}].interface: unknown interface {interface}")
                    if interface in interfaces:
                        _append(errors, interfaces[interface].get("enable", True), f"firewall.rules[{index}].interface: VLAN {interface} is disabled")
            _append(errors, rule.get("action", "pass") in ACTIONS, f"firewall.rules[{index}].action: one of {sorted(ACTIONS)}")
            if "gate" in rule:
                _append(errors, rule.get("gate") in {"netbird"}, f"firewall.rules[{index}].gate: one of ['netbird']")
            if description == "BLOCK-GUEST-to-LOCAL":
                _append(errors, rule.get("action", "pass") == "reject", f"firewall.rules[{index}].action: {description} must be reject so denied traffic fails immediately")
            if description == "GUEST-Block-IPv6":
                _append(errors, rule.get("action", "pass") == "reject", f"firewall.rules[{index}].action: {description} must be reject so denied traffic fails immediately")
                _append(errors, rule.get("source_net", "any") == "any", f"firewall.rules[{index}].source_net: {description} must be any to cover the guest interface")
            if isinstance(description, str) and description.endswith("-Allow-DHCP"):
                _append(errors, rule.get("destination_net", "any") == "any", f"firewall.rules[{index}].destination_net: {description} must be any so broadcast DHCP requests reach the server")
            _append(errors, str(rule.get("protocol", "any")).lower() in PROTOCOLS, f"firewall.rules[{index}].protocol: unsupported protocol")
            _append(errors, rule.get("ipprotocol", "inet46") in IP_PROTOCOLS, f"firewall.rules[{index}].ipprotocol: one of {sorted(IP_PROTOCOLS)}")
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
            _append(errors, isinstance(rule.get("target", ""), str), f"firewall.nat.outbound[{index}].target: must be a string")
            if "gate" in rule:
                _append(errors, rule.get("gate") in {"netbird"}, f"firewall.nat.outbound[{index}].gate: one of ['netbird']")
        for index, rule in enumerate(nat.get("port_forwards", [])):
            if not isinstance(rule, Mapping):
                errors.append(f"firewall.nat.port_forwards[{index}]: must be a mapping")
                continue
            _append(errors, isinstance(rule.get("descr"), str) and rule.get("descr", "").strip() != "", f"firewall.nat.port_forwards[{index}].descr: required")
            _append(errors, rule.get("target") in host_names, f"firewall.nat.port_forwards[{index}].target: unknown host alias")
            destination = rule.get("destination", {})
            port = destination.get("port") if isinstance(destination, Mapping) else None
            _append(errors, port in port_names or _port_range(port), f"firewall.nat.port_forwards[{index}].destination.port: unknown port alias or invalid port")

    # --- shaper -------------------------------------------------------------
    _append(errors, _is_bool(shaper.get("enable")), "shaper.enable: must be a boolean")
    pipes = shaper.get("pipes", {}).get("pipe", []) if isinstance(shaper.get("pipes"), Mapping) else None
    _append(errors, isinstance(pipes, list), "shaper.pipes.pipe: must be a list")
    if isinstance(pipes, list):
        for index, pipe in enumerate(pipes):
            if not isinstance(pipe, Mapping):
                errors.append(f"shaper.pipes.pipe[{index}]: must be a mapping")
                continue
            _append(errors, isinstance(pipe.get("description"), str) and pipe.get("description","").strip() != "", f"shaper.pipes.pipe[{index}].description: required")
            _append(errors, isinstance(pipe.get("bandwidth"), (int, float)) and not isinstance(pipe.get("bandwidth"), bool) and pipe.get("bandwidth", 0) > 0, f"shaper.pipes.pipe[{index}].bandwidth: must be positive")
            _append(errors, pipe.get("bandwidthMetric", "Mbit") in {"bit", "Kbit", "Mbit", "Gbit"}, f"shaper.pipes.pipe[{index}].bandwidthMetric: one of ['Gbit', 'Kbit', 'Mbit', 'bit']")
            _append(errors, pipe.get("scheduler", "fq_codel") in SCHEDULERS, f"shaper.pipes.pipe[{index}].scheduler: one of {sorted(SCHEDULERS)}")
    rules = shaper.get("rules", {}).get("rule", []) if isinstance(shaper.get("rules"), Mapping) else None
    _append(errors, isinstance(rules, list), "shaper.rules.rule: must be a list")
    if isinstance(rules, list):
        for index, rule in enumerate(rules):
            if not isinstance(rule, Mapping):
                errors.append(f"shaper.rules.rule[{index}]: must be a mapping")
                continue
            _append(errors, isinstance(rule.get("description"), str) and rule.get("description","").strip() != "", f"shaper.rules.rule[{index}].description: required")
            _append(errors, isinstance(rule.get("target"), str) and rule.get("target","").strip() != "", f"shaper.rules.rule[{index}].target: required")
            _append(errors, isinstance(rule.get("sequence"), int) and not isinstance(rule.get("sequence"), bool) and rule.get("sequence", 0) >= 1, f"shaper.rules.rule[{index}].sequence: must be a positive integer")

    # --- unbound ------------------------------------------------------------
    _append(errors, unbound.keys() - UNBOUND_KEYS == set(), "unbound: unknown keys")
    general = unbound.get("general", {})
    _append(errors, isinstance(general, Mapping), "unbound.general: must be a mapping")
    if isinstance(general, Mapping):
        _append(errors, general.keys() - UNBOUND_GENERAL_KEYS == set(), "unbound.general: unknown keys")
        _append(errors, _is_bool(general.get("enable")), "unbound.general.enable: must be a boolean")
        port = general.get("port")
        _append(errors, isinstance(port, int) and not isinstance(port, bool) and 1 <= port <= 65535, "unbound.general.port: must be 1..65535")
        for key in ("stats", "dnssec", "dns64", "regdhcp", "regdhcpstatic", "noreglladdr6", "noregrecords", "cacheflush", "enable_wpad"):
            _append(errors, _is_bool(general.get(key)), f"unbound.general.{key}: must be a boolean")
        _append(errors, isinstance(general.get("active_interface"), list), "unbound.general.active_interface: must be a list")
        if isinstance(general.get("active_interface"), list):
            for iface in general.get("active_interface"):
                _append(errors, isinstance(iface, str) and (iface in {str(cfg.get("interface_id")) for cfg in interfaces.values() if isinstance(cfg, Mapping)} or iface == "lan"), f"unbound.general.active_interface: unknown interface {iface}")
        _append(errors, isinstance(general.get("outgoing_interface"), list), "unbound.general.outgoing_interface: must be a list")
        _append(errors, bool(_domain(general.get("regdhcpdomain"))), "unbound.general.regdhcpdomain: invalid domain")
        _append(
            errors,
            _is_bool(general.get("regdhcp")) and not bool(general.get("regdhcp")),
            "unbound.general.regdhcp: must be false when Dnsmasq owns DHCP DNS",
        )
        _append(
            errors,
            _is_bool(general.get("regdhcpstatic")) and not bool(general.get("regdhcpstatic")),
            "unbound.general.regdhcpstatic: must be false when Dnsmasq owns DHCP DNS",
        )
        _append(
            errors,
            general.get("local_zone_type") in UNBOUND_LOCAL_ZONE_TYPES,
            f"unbound.general.local_zone_type: one of {sorted(UNBOUND_LOCAL_ZONE_TYPES)}",
        )
        if isinstance(dnsmasq, Mapping) and _truthy(dnsmasq.get("enable")):
            _append(
                errors,
                general.get("local_zone_type") == "transparent",
                "unbound.general.local_zone_type: must be transparent to forward local zones to Dnsmasq",
            )
    advanced = unbound.get("advanced", {})
    _append(errors, isinstance(advanced, Mapping), "unbound.advanced: must be a mapping")
    if isinstance(advanced, Mapping):
        _append(errors, advanced.keys() - {"logqueries", "privatedomain"} == set(), "unbound.advanced: unknown keys")
        _append(errors, _is_bool(advanced.get("logqueries")), "unbound.advanced.logqueries: must be a boolean")
        _append(errors, isinstance(advanced.get("privatedomain"), list), "unbound.advanced.privatedomain: must be a list")
        if isinstance(advanced.get("privatedomain"), list):
            for domain in advanced.get("privatedomain"):
                _append(errors, _domain(domain), f"unbound.advanced.privatedomain: invalid domain {domain!r}")
    acls = unbound.get("acls", {})
    _append(errors, isinstance(acls, Mapping), "unbound.acls: must be a mapping")
    if isinstance(acls, Mapping):
        _append(errors, acls.keys() - {"default_action", "acl"} == set(), "unbound.acls: unknown keys")
        _append(errors, acls.get("default_action") in {"allow", "deny", "refuse"}, "unbound.acls.default_action: one of ['allow', 'deny', 'refuse']")
        acl_entries = acls.get("acl", [])
        _append(errors, isinstance(acl_entries, list), "unbound.acls.acl: must be a list")
        if isinstance(acl_entries, list):
            for index, acl in enumerate(acl_entries):
                if not isinstance(acl, Mapping):
                    errors.append(f"unbound.acls.acl[{index}]: must be a mapping")
                    continue
                _append(errors, acl.keys() - {"enable", "name", "action", "networks", "description"} == set(), f"unbound.acls.acl[{index}]: unknown keys")
                _append(errors, isinstance(acl.get("name"), str) and acl.get("name","").strip() != "", f"unbound.acls.acl[{index}].name: required")
                if "enable" in acl:
                    _append(errors, _is_bool(acl.get("enable")), f"unbound.acls.acl[{index}].enable: must be a boolean")
                _append(errors, acl.get("action", "allow") in {"allow", "deny", "refuse", "allow_snoop", "deny_non_local", "refuse_non_local"}, f"unbound.acls.acl[{index}].action: invalid action")
                networks = acl.get("networks", [])
                _append(errors, isinstance(networks, list), f"unbound.acls.acl[{index}].networks: must be a list")
                if isinstance(networks, list):
                    for source in networks:
                        _append(errors, _network(source) is not None, f"unbound.acls.acl[{index}].networks: invalid network {source}")
    dnsbl = unbound.get("dnsbl", {})
    _append(errors, isinstance(dnsbl, Mapping), "unbound.dnsbl: must be a mapping")
    if isinstance(dnsbl, Mapping):
        _append(errors, dnsbl.keys() - {"blocklist"} == set(), "unbound.dnsbl: unknown keys")
        policies = dnsbl.get("blocklist", [])
        _append(errors, isinstance(policies, list), "unbound.dnsbl.blocklist: must be a list")
        names: list[str] = []
        if isinstance(policies, list):
            for index, policy in enumerate(policies):
                if not isinstance(policy, Mapping):
                    errors.append(f"unbound.dnsbl.blocklist[{index}]: must be a mapping")
                    continue
                _append(errors, policy.keys() - UNBOUND_POLICY_KEYS == set(), f"unbound.dnsbl.blocklist[{index}]: unknown keys")
                _append(
                    errors,
                    UNBOUND_POLICY_REQUIRED <= policy.keys(),
                    f"unbound.dnsbl.blocklist[{index}]: missing required keys",
                )
                name = policy.get("description")
                _append(errors, isinstance(name, str) and name.strip() != "", f"unbound.dnsbl.blocklist[{index}].description: required")
                if isinstance(name, str):
                    names.append(name)
                if "enable" in policy:
                    _append(errors, _is_bool(policy.get("enable")), f"unbound.dnsbl.blocklist[{index}].enable: must be a boolean")
                providers = policy.get("type", [])
                if isinstance(providers, str):
                    providers = [item.strip() for item in providers.split(",") if item.strip()]
                _append(errors, isinstance(providers, list), f"unbound.dnsbl.blocklist[{index}].type: must be a list")
                for provider in providers if isinstance(providers, list) else []:
                    _append(errors, provider in PROVIDERS, f"unbound.dnsbl.blocklist[{index}].type: unknown provider {provider}")
                for field in ("lists", "allowlists", "blocklists", "wildcards", "source_nets"):
                    _append(errors, isinstance(policy.get(field), list), f"unbound.dnsbl.blocklist[{index}].{field}: must be a list")
                for source in policy.get("source_nets", []):
                    _append(errors, _network(source) is not None, f"unbound.dnsbl.blocklist[{index}].source_nets: invalid network {source}")
                cache_ttl = policy.get("cache_ttl")
                _append(
                    errors,
                    isinstance(cache_ttl, int) and not isinstance(cache_ttl, bool) and cache_ttl > 0,
                    f"unbound.dnsbl.blocklist[{index}].cache_ttl: must be a positive integer",
                )
                _append(errors, _is_bool(policy.get("nxdomain")), f"unbound.dnsbl.blocklist[{index}].nxdomain: must be a boolean")
                address = _interface(policy.get("address"))
                _append(
                    errors,
                    address is not None and address.version == 4,
                    f"unbound.dnsbl.blocklist[{index}].address: expected an IPv4 address",
                )
        _append(errors, len(names) == len(set(names)), "unbound.dnsbl.blocklist: descriptions must be unique")
    hosts_section = unbound.get("hosts", {})
    _append(errors, isinstance(hosts_section, Mapping), "unbound.hosts: must be a mapping")
    hosts = hosts_section.get("host", []) if isinstance(hosts_section, Mapping) else None
    if isinstance(hosts_section, Mapping):
        _append(errors, hosts_section.keys() - {"host"} == set(), "unbound.hosts: unknown keys")
    _append(errors, isinstance(hosts, list), "unbound.hosts.host: must be a list")
    if isinstance(hosts, list):
        names_h: list[tuple[str, str]] = []
        for index, item in enumerate(hosts):
            if not isinstance(item, Mapping):
                errors.append(f"unbound.hosts.host[{index}]: must be a mapping")
                continue
            _append(errors, item.keys() - UNBOUND_HOST_KEYS == set(), f"unbound.hosts.host[{index}]: unknown keys")
            if "enable" in item:
                _append(errors, _is_bool(item.get("enable")), f"unbound.hosts.host[{index}].enable: must be a boolean")
            hostname = item.get("hostname")
            domain = item.get("domain")
            _append(errors, hostname == "*" or _hostname(hostname), f"unbound.hosts.host[{index}].hostname: invalid hostname")
            _append(errors, _domain(domain), f"unbound.hosts.host[{index}].domain: expected a DNS zone")
            record_type = item.get("rr", "A")
            _append(
                errors,
                record_type in {"A", "AAAA", "MX", "TXT"},
                f"unbound.hosts.host[{index}].rr: one of ['A', 'AAAA', 'MX', 'TXT']",
            )
            value = item.get("server")
            if record_type == "A":
                address = _interface(value)
                _append(
                    errors,
                    address is not None and address.version == 4,
                    f"unbound.hosts.host[{index}].server: expected an IPv4 address",
                )
            elif record_type == "AAAA":
                address = _interface(value)
                _append(
                    errors,
                    address is not None and address.version == 6,
                    f"unbound.hosts.host[{index}].server: expected an IPv6 address",
                )
            elif record_type == "MX":
                _append(errors, _domain(value), f"unbound.hosts.host[{index}].server: expected a hostname")
            elif record_type == "TXT":
                _append(errors, isinstance(value, str), f"unbound.hosts.host[{index}].server: expected text")
            if "description" in item:
                _append(
                    errors,
                    isinstance(item.get("description"), str),
                    f"unbound.hosts.host[{index}].description: must be a string",
                )
            _append(errors, _is_bool(item.get("addptr")), f"unbound.hosts.host[{index}].addptr: must be a boolean")
            if isinstance(hostname, str) and isinstance(domain, str):
                names_h.append((hostname.lower(), domain.lower()))
        _append(errors, len(names_h) == len(set(names_h)), "unbound.hosts.host: hostname/domain pairs must be unique")
    dots_section = unbound.get("dots", {})
    _append(errors, isinstance(dots_section, Mapping), "unbound.dots: must be a mapping")
    if isinstance(dots_section, Mapping):
        _append(errors, dots_section.keys() - {"dot"} == set(), "unbound.dots: unknown keys")
        dots = dots_section.get("dot", [])
        _append(errors, isinstance(dots, list), "unbound.dots.dot: must be a list")
        if isinstance(dots, list):
            for index, dot in enumerate(dots):
                if not isinstance(dot, Mapping):
                    errors.append(f"unbound.dots.dot[{index}]: must be a mapping")
                    continue
                _append(errors, dot.keys() - {"enable", "type", "domain", "server", "port", "verify", "forward_tcp_upstream", "forward_first", "description"} == set(), f"unbound.dots.dot[{index}]: unknown keys")
                _append(errors, _is_bool(dot.get("enable")), f"unbound.dots.dot[{index}].enable: must be a boolean")
                _append(errors, dot.get("type", "forward") in {"dot", "forward"}, f"unbound.dots.dot[{index}].type: one of ['dot', 'forward']")
                target = dot.get("server", "")
                _append(
                    errors,
                    target in ("", None) or _interface(target) is not None or _hostname(target),
                    f"unbound.dots.dot[{index}].server: expected an address, hostname or an empty string",
                )
                port = dot.get("port")
                _append(errors, isinstance(port, int) and not isinstance(port, bool) and 1 <= port <= 65535, f"unbound.dots.dot[{index}].port: must be 1..65535")
                for key in ("forward_tcp_upstream", "forward_first"):
                    if key in dot:
                        _append(errors, _is_bool(dot.get(key)), f"unbound.dots.dot[{index}].{key}: must be a boolean")
    cron = unbound.get("cron", {})
    _append(errors, isinstance(cron, Mapping), "unbound.cron: must be a mapping")
    if isinstance(cron, Mapping):
        _append(errors, _cron_field(cron.get("minutes"), 0, 59), "unbound.cron.minutes: expected cron minutes 0..59")
        _append(errors, _cron_field(cron.get("hours"), 0, 23), "unbound.cron.hours: expected cron hours 0..23")
        restart = cron.get("restart", {})
        _append(errors, isinstance(restart, Mapping), "unbound.cron.restart: must be a mapping")
        if isinstance(restart, Mapping):
            _append(
                errors,
                _cron_field(restart.get("minutes"), 0, 59),
                "unbound.cron.restart.minutes: expected cron minutes 0..59",
            )

    # --- mdns_repeater ------------------------------------------------------
    _append(errors, isinstance(mdns_repeater, Mapping), "mdns_repeater: must be a mapping")
    if isinstance(mdns_repeater, Mapping):
        enabled = mdns_repeater.get("enable", False)
        _append(errors, _is_bool(enabled), "mdns_repeater.enable: must be a boolean")
        _append(errors, _is_bool(mdns_repeater.get("enablecarp", False)), "mdns_repeater.enablecarp: must be a boolean")
        repeater_interfaces = mdns_repeater.get("interfaces", [])
        _append(errors, isinstance(repeater_interfaces, list), "mdns_repeater.interfaces: must be a list")
        if isinstance(repeater_interfaces, list):
            for iface in repeater_interfaces:
                _append(errors, isinstance(iface, str) and iface in interfaces, f"mdns_repeater.interfaces: unknown VLAN {iface}")
                if isinstance(iface, str) and iface in interfaces:
                    _append(errors, interfaces[iface].get("enable", True), f"mdns_repeater.interfaces: VLAN {iface} is disabled")
            _append(
                errors,
                len(repeater_interfaces) == len(set(str(item) for item in repeater_interfaces)),
                "mdns_repeater.interfaces: duplicates are not allowed",
            )
            if _truthy(enabled):
                _append(errors, 2 <= len(repeater_interfaces) <= 5, "mdns_repeater.interfaces: enabled requires 2..5 interfaces")
        blocklist = mdns_repeater.get("blocklist", [])
        _append(errors, isinstance(blocklist, list), "mdns_repeater.blocklist: must be a list")
        if isinstance(blocklist, list):
            _append(errors, len(blocklist) <= 16, "mdns_repeater.blocklist: at most 16 entries")
            for entry in blocklist:
                entry_network = _network(entry)
                _append(
                    errors,
                    entry_network is not None and entry_network.version == 4,
                    f"mdns_repeater.blocklist: invalid IPv4 network {entry}",
                )

    # --- acme ---------------------------------------------------------------
    _append(errors, acme.keys() - {"settings", "accounts", "validations", "certificates"} == set(), "acme: unknown keys")
    settings = acme.get("settings", {})
    _append(errors, isinstance(settings, Mapping), "acme.settings: must be a mapping")
    if isinstance(settings, Mapping):
        _append(errors, settings.keys() - {"enable", "autoRenewal", "logLevel"} == set(), "acme.settings: unknown keys")
        _append(errors, _is_bool(settings.get("enable", False)), "acme.settings.enable: must be a boolean")
        if "autoRenewal" in settings:
            _append(errors, _is_bool(settings.get("autoRenewal")), "acme.settings.autoRenewal: must be a boolean")
        _append(errors, settings.get("logLevel", "normal") in {"normal", "extended", "debug", "debug2", "debug3"}, "acme.settings.logLevel: invalid log level")
    acme_enable = _truthy(settings.get("enable", False)) if isinstance(settings, Mapping) else False
    account_names: set[str] = set()
    accounts_section = acme.get("accounts", {})
    _append(errors, isinstance(accounts_section, Mapping), "acme.accounts: must be a mapping")
    accounts = accounts_section.get("account", []) if isinstance(accounts_section, Mapping) else None
    if isinstance(accounts_section, Mapping):
        _append(errors, accounts_section.keys() - {"account"} == set(), "acme.accounts: unknown keys")
    _append(errors, isinstance(accounts, list), "acme.accounts.account: must be a list")
    if isinstance(accounts, list):
        for index, account in enumerate(accounts):
            if not isinstance(account, Mapping):
                errors.append(f"acme.accounts.account[{index}]: must be a mapping")
                continue
            _append(errors, account.keys() - {"enable", "name", "email", "ca"} == set(), f"acme.accounts.account[{index}]: unknown keys")
            _append(errors, _is_bool(account.get("enable", True)), f"acme.accounts.account[{index}].enable: must be a boolean")
            name = account.get("name")
            _append(errors, isinstance(name, str) and name.strip() != "", f"acme.accounts.account[{index}].name: required")
            if isinstance(name, str):
                account_names.add(name)
            email = account.get("email", "")
            _append(errors, isinstance(email, str) and (email == "" or bool(EMAIL_RE.match(email))), f"acme.accounts.account[{index}].email: must be empty or a valid email")
            _append(errors, account.get("ca") in ACME_CAS, f"acme.accounts.account[{index}].ca: one of {sorted(ACME_CAS)}")
    validation_names: set[str] = set()
    validations_section = acme.get("validations", {})
    _append(errors, isinstance(validations_section, Mapping), "acme.validations: must be a mapping")
    validations = validations_section.get("validation", []) if isinstance(validations_section, Mapping) else None
    if isinstance(validations_section, Mapping):
        _append(errors, validations_section.keys() - {"validation"} == set(), "acme.validations: unknown keys")
    _append(errors, isinstance(validations, list), "acme.validations.validation: must be a list")
    if isinstance(validations, list):
        for index, validation in enumerate(validations):
            if not isinstance(validation, Mapping):
                errors.append(f"acme.validations.validation[{index}]: must be a mapping")
                continue
            _append(errors, validation.keys() - {"enable", "name", "method", "http_service", "tlsalpn_service", "dns_service", "dns_sleep"} == set(), f"acme.validations.validation[{index}]: unknown keys")
            _append(errors, _is_bool(validation.get("enable", True)), f"acme.validations.validation[{index}].enable: must be a boolean")
            name = validation.get("name")
            _append(errors, isinstance(name, str) and name.strip() != "", f"acme.validations.validation[{index}].name: required")
            if isinstance(name, str):
                validation_names.add(name)
            _append(errors, validation.get("method") == "dns01", f"acme.validations.validation[{index}].method: must be dns01")
            provider = validation.get("dns_service")
            _append(
                errors,
                isinstance(provider, str) and bool(DNS_PROVIDER_RE.match(provider)),
                f"acme.validations.validation[{index}].dns_service: expected a dns_* provider identifier",
            )
            dns_sleep = validation.get("dns_sleep")
            _append(
                errors,
                isinstance(dns_sleep, int) and not isinstance(dns_sleep, bool) and 0 <= dns_sleep <= 84600,
                f"acme.validations.validation[{index}].dns_sleep: must be 0..84600 seconds",
            )
    certificates_section = acme.get("certificates", {})
    _append(errors, isinstance(certificates_section, Mapping), "acme.certificates: must be a mapping")
    certificates = certificates_section.get("certificate", []) if isinstance(certificates_section, Mapping) else None
    if isinstance(certificates_section, Mapping):
        _append(errors, certificates_section.keys() - {"certificate"} == set(), "acme.certificates: unknown keys")
    _append(errors, isinstance(certificates, list), "acme.certificates.certificate: must be a list")
    enabled_domains: list[str] = []
    if isinstance(certificates, list):
        for index, certificate in enumerate(certificates):
            label = f"acme.certificates.certificate[{index}]"
            if not isinstance(certificate, Mapping):
                errors.append(f"{label}: must be a mapping")
                continue
            _append(errors, certificate.keys() - ACME_CERT_KEYS == set(), f"{label}: unknown keys")
            cert_enable = certificate.get("enable")
            _append(errors, _is_bool(cert_enable), f"{label}.enable: must be a boolean")
            domain = certificate.get("name", "")
            _append(
                errors,
                isinstance(domain, str) and (domain == "" or bool(ACME_FQDN_RE.match(domain))),
                f"{label}.name: must be empty or a valid FQDN",
            )
            if _truthy(cert_enable):
                _append(errors, isinstance(domain, str) and bool(domain), f"{label}.name: required when enabled is true")
                if isinstance(domain, str) and domain:
                    enabled_domains.append(domain.lower())
            _append(errors, certificate.get("account") in account_names, f"{label}.account: unknown account name {certificate.get('account')}")
            _append(errors, certificate.get("validationMethod") in validation_names, f"{label}.validationMethod: unknown validation name {certificate.get('validationMethod')}")
            alt_names = certificate.get("altNames", [])
            _append(errors, isinstance(alt_names, list), f"{label}.altNames: must be a list")
            if isinstance(alt_names, list):
                for alt_index, name in enumerate(alt_names):
                    _append(
                        errors,
                        isinstance(name, str) and bool(ACME_FQDN_RE.match(name)),
                        f"{label}.altNames[{alt_index}]: expected a valid FQDN",
                    )
                _append(
                    errors,
                    len({name.lower() for name in alt_names if isinstance(name, str)}) == len(alt_names),
                    f"{label}.altNames: entries must be unique",
                )
            _append(
                errors,
                certificate.get("keyLength") in ACME_KEY_LENGTHS,
                f"{label}.keyLength: one of {sorted(ACME_KEY_LENGTHS)}",
            )
            renew_interval = certificate.get("renewInterval")
            _append(
                errors,
                isinstance(renew_interval, int) and not isinstance(renew_interval, bool) and 1 <= renew_interval <= 5000,
                f"{label}.renewInterval: must be 1..5000 days",
            )
            if "autoRenewal" in certificate:
                _append(errors, _is_bool(certificate.get("autoRenewal")), f"{label}.autoRenewal: must be a boolean")
    _append(
        errors,
        len(enabled_domains) == len(set(enabled_domains)),
        "acme.certificates.certificate: enabled certificate domains must be unique",
    )
    if _truthy(acme_enable):
        _append(errors, len(enabled_domains) > 0, "acme.certificates.certificate: at least one enabled certificate is required when acme.settings.enable is true")

    # --- captiveportal -------------------------------------------------------------
    _append(errors, captiveportal.keys() - {"zones", "voucher", "local_auth", "hostwatch", "walled_garden"} == set(), "captiveportal: unknown keys")
    zones_section = captiveportal.get("zones", {})
    _append(errors, isinstance(zones_section, Mapping), "captiveportal.zones: must be a mapping")
    zones = zones_section.get("zone", []) if isinstance(zones_section, Mapping) else None
    if isinstance(zones_section, Mapping):
        _append(errors, zones_section.keys() - {"zone"} == set(), "captiveportal.zones: unknown keys")
    _append(errors, isinstance(zones, list), "captiveportal.zones.zone: must be a list")
    zone = zones[0] if isinstance(zones, list) and zones else {}
    if isinstance(zones, list):
        for index, z in enumerate(zones):
            if not isinstance(z, Mapping):
                errors.append(f"captiveportal.zones.zone[{index}]: must be a mapping")
                continue
            _append(errors, z.keys() - CAPTIVEPORTAL_ZONE_KEYS == set(), f"captiveportal.zones.zone[{index}]: unknown keys")
            _append(errors, _is_bool(z.get("enable", True)), f"captiveportal.zones.zone[{index}].enable: must be a boolean")
            ifaces = z.get("interfaces", [])
            _append(errors, isinstance(ifaces, list) and len(ifaces) > 0, f"captiveportal.zones.zone[{index}].interfaces: must be a non-empty list")
            if isinstance(ifaces, list):
                for interface in ifaces:
                    _append(errors, interface in interfaces, f"captiveportal.zones.zone[{index}].interfaces: unknown VLAN {interface}")
            for field in ("idletimeout", "hardtimeout"):
                value = z.get(field)
                _append(errors, isinstance(value, int) and not isinstance(value, bool) and 0 <= value <= 10080, f"captiveportal.zones.zone[{index}].{field}: must be 0..10080")
            for address in z.get("allowedAddresses", []):
                _append(errors, _network(address) is not None, f"captiveportal.zones.zone[{index}].allowedAddresses: invalid CIDR")
            for mac in z.get("allowedMACAddresses", []):
                _append(errors, _is_mac(mac), f"captiveportal.zones.zone[{index}].allowedMACAddresses: invalid MAC")
            for key in ("concurrentlogins", "roaming", "disableRules"):
                _append(errors, _is_bool(z.get(key)), f"captiveportal.zones.zone[{index}].{key}: must be a boolean")
            certificate = z.get("certificate", "")
            _append(
                errors,
                isinstance(certificate, str),
                f"captiveportal.zones.zone[{index}].certificate: must be a string",
            )
            servername = z.get("servername", "")
            _append(
                errors,
                isinstance(servername, str) and (servername == "" or bool(ACME_FQDN_RE.match(servername))),
                f"captiveportal.zones.zone[{index}].servername: must be empty or a valid FQDN",
            )
            if isinstance(certificate, str) and certificate:
                _append(
                    errors,
                    _truthy(acme_enable),
                    "captiveportal.zones.zone[0].certificate: requires acme.settings.enable true",
                )
                certificates = acme.get("certificates", {}).get("certificate", []) if isinstance(acme, Mapping) and isinstance(acme.get("certificates"), Mapping) else []
                matches = [c for c in certificates if isinstance(c, Mapping) and c.get("name") == certificate]
                certificate_doc = matches[0] if matches else None
                _append(
                    errors,
                    certificate_doc is not None,
                    f"captiveportal.zones.zone[0].certificate: unknown ACME certificate '{certificate}'",
                )
                if certificate_doc is not None:
                    _append(
                        errors,
                        _truthy(certificate_doc.get("enable")),
                        f"captiveportal.zones.zone[0].certificate: ACME certificate '{certificate}' is not enabled",
                    )
                    domain = certificate_doc.get("name", "")
                    alt_names = certificate_doc.get("altNames", [])
                    names = [domain] + (alt_names if isinstance(alt_names, list) else [])
                    if isinstance(servername, str) and servername:
                        _append(
                            errors,
                            _san_matches(servername, [name for name in names if isinstance(name, str)]),
                            "captiveportal.zones.zone[0].servername: must match the selected ACME certificate name or altNames",
                        )
    _append(errors, isinstance(zone, Mapping), "captiveportal.zones.zone: at least one zone is required")
    voucher = captiveportal.get("voucher", {})
    _append(errors, isinstance(voucher, Mapping), "captiveportal.voucher: must be a mapping")
    if isinstance(voucher, Mapping):
        _append(errors, voucher.keys() - {"enable", "refid", "type", "name", "simplePasswords", "usernameLength", "passwordLength"} == set(), "captiveportal.voucher: unknown keys")
        _append(errors, _is_bool(voucher.get("enable", False)), "captiveportal.voucher.enable: must be a boolean")
        name = voucher.get("name", "")
        _append(errors, isinstance(name, str) and bool(re.match(r"^[A-Za-z0-9_+.\- ]+$", name)), "captiveportal.voucher.name: required and invalid")
        _append(errors, _is_bool(voucher.get("simplePasswords", False)), "captiveportal.voucher.simplePasswords: must be a boolean")
        username_length = voucher.get("usernameLength")
        _append(
            errors,
            isinstance(username_length, int) and not isinstance(username_length, bool) and 1 <= username_length <= 64,
            "captiveportal.voucher.usernameLength: must be 1..64",
        )
        password_length = voucher.get("passwordLength")
        _append(
            errors,
            isinstance(password_length, int) and not isinstance(password_length, bool) and 0 <= password_length <= 64,
            "captiveportal.voucher.passwordLength: must be 0..64",
        )
    local_auth = captiveportal.get("local_auth", {})
    _append(errors, isinstance(local_auth, Mapping), "captiveportal.local_auth: must be a mapping")
    if isinstance(local_auth, Mapping):
        _append(errors, local_auth.keys() - {"enable", "authEnforceGroup"} == set(), "captiveportal.local_auth: unknown keys")
        local_enable = local_auth.get("enable", False)
        _append(errors, _is_bool(local_enable), "captiveportal.local_auth.enable: must be a boolean")
        enforce_group = local_auth.get("authEnforceGroup", "")
        _append(
            errors,
            isinstance(enforce_group, str) and (enforce_group == "" or bool(re.match(r"^[A-Za-z0-9._-]{1,32}$", enforce_group))),
            "captiveportal.local_auth.authEnforceGroup: must be empty or a valid OPNsense group name",
        )
        if _truthy(local_enable) and isinstance(enforce_group, str) and enforce_group:
            voucher_enable = voucher.get("enable", False) if isinstance(voucher, Mapping) else False
            _append(
                errors,
                not voucher_enable,
                "captiveportal.local_auth.authEnforceGroup: cannot be combined with captiveportal.voucher.enable",
            )
    hostwatch = captiveportal.get("hostwatch", {})
    _append(errors, isinstance(hostwatch, Mapping), "captiveportal.hostwatch: must be a mapping")
    if isinstance(hostwatch, Mapping):
        _append(errors, hostwatch.keys() - {"general"} == set(), "captiveportal.hostwatch: unknown keys")
        general_hw = hostwatch.get("general", {})
        _append(errors, isinstance(general_hw, Mapping), "captiveportal.hostwatch.general: must be a mapping")
        if isinstance(general_hw, Mapping):
            _append(errors, _is_bool(general_hw.get("enable", False)), "captiveportal.hostwatch.general.enable: must be a boolean")
    walled = captiveportal.get("walled_garden", {})
    if isinstance(walled, Mapping):
        _append(errors, walled.keys() - {"addresses"} == set(), "captiveportal.walled_garden: unknown keys")
        for address in walled.get("addresses", []):
            _append(errors, _network(address) is not None, "captiveportal.walled_garden.addresses: invalid CIDR")

    # --- suricata -----------------------------------------------------------
    _append(errors, suricata.keys() - {"general", "rulesets", "disabled_sids", "policies"} == set(), "suricata: unknown keys")
    general_ids = suricata.get("general", {})
    _append(errors, isinstance(general_ids, Mapping), "suricata.general: must be a mapping")
    if isinstance(general_ids, Mapping):
        _append(errors, general_ids.keys() - {"enable", "mode", "divert_listeners", "promisc", "homenet", "defaultPacketSize", "MPMAlgo", "detect", "syslog", "syslog_eve", "LogPayload", "verbosity", "AlertSaveLogs", "AlertLogrotate", "UpdateCron"} == set(), "suricata.general: unknown keys")
        _append(errors, _is_bool(general_ids.get("enable")), "suricata.general.enable: must be a boolean")
        _append(errors, general_ids.get("mode") in SURICATA_MODES, f"suricata.general.mode: one of {sorted(SURICATA_MODES)}")
        divert_listeners = general_ids.get("divert_listeners", 1)
        _append(
            errors,
            isinstance(divert_listeners, int)
            and not isinstance(divert_listeners, bool)
            and 1 <= divert_listeners <= 16,
            "suricata.general.divert_listeners: must be an integer in 1..16",
        )
        for key in ("promisc", "syslog", "syslog_eve", "LogPayload"):
            _append(errors, _is_bool(general_ids.get(key)), f"suricata.general.{key}: must be a boolean")
        _append(errors, general_ids.get("MPMAlgo", "ac") in {"ac", "ac-ks", "hs"}, "suricata.general.MPMAlgo: one of ['ac', 'ac-ks', 'hs']")
        detect = general_ids.get("detect", {})
        _append(errors, isinstance(detect, Mapping), "suricata.general.detect: must be a mapping")
        if isinstance(detect, Mapping):
            _append(errors, detect.get("Profile") in {"low", "medium", "high", "custom"}, "suricata.general.detect.Profile: one of ['custom', 'high', 'low', 'medium']")
        homenet = general_ids.get("homenet", [])
        _append(errors, isinstance(homenet, list), "suricata.general.homenet: must be a list")
        if isinstance(homenet, list):
            for network in homenet:
                _append(errors, _network(network) is not None, f"suricata.general.homenet: invalid network {network}")
        packet_size = general_ids.get("defaultPacketSize", 0)
        _append(errors, isinstance(packet_size, int) and not isinstance(packet_size, bool) and (packet_size == 0 or 82 <= packet_size <= 65535), "suricata.general.defaultPacketSize: must be 0 or 82..65535")
        _append(errors, general_ids.get("verbosity", "v") in {"v", "vv", "vvv", "vvvv"}, "suricata.general.verbosity: one of ['v', 'vv', 'vvv', 'vvvv']")
        retention = general_ids.get("AlertSaveLogs")
        _append(errors, isinstance(retention, int) and not isinstance(retention, bool) and 1 <= retention <= 1000, "suricata.general.AlertSaveLogs: must be 1..1000")
        _append(errors, general_ids.get("AlertLogrotate", "D0") in {"D0", "W0D23"}, "suricata.general.AlertLogrotate: one of ['D0', 'W0D23']")
        _append(errors, isinstance(general_ids.get("UpdateCron", ""), str), "suricata.general.UpdateCron: must be a string")
    rulesets = suricata.get("rulesets", {})
    _append(errors, isinstance(rulesets, Mapping), "suricata.rulesets: must be a mapping")
    ruleset_sources = ("et_open", "snort_vrt", "et_pro", "etpro_telemetry")
    if isinstance(rulesets, Mapping):
        _append(errors, rulesets.keys() - set(ruleset_sources) == set(), "suricata.rulesets: unknown keys")
        for source in ruleset_sources:
            source_cfg = rulesets.get(source)
            _append(errors, isinstance(source_cfg, Mapping), f"suricata.rulesets.{source}: must be a mapping")
            if not isinstance(source_cfg, Mapping):
                continue
            _append(errors, source_cfg.keys() - {"enable", "disabled_rulesets"} == set(), f"suricata.rulesets.{source}: unknown keys")
            _append(errors, _is_bool(source_cfg.get("enable")), f"suricata.rulesets.{source}.enable: must be a boolean")
            disabled_rulesets = source_cfg.get("disabled_rulesets", [])
            _append(errors, isinstance(disabled_rulesets, list), f"suricata.rulesets.{source}.disabled_rulesets: must be a list")
            if isinstance(disabled_rulesets, list):
                for index, ruleset in enumerate(disabled_rulesets):
                    _append(
                        errors,
                        isinstance(ruleset, str) and bool(RULESET_FILENAME_RE.match(ruleset)),
                        f"suricata.rulesets.{source}.disabled_rulesets[{index}]: expected a ruleset filename such as emerging-info.rules",
                    )
                all_strings = all(isinstance(ruleset, str) for ruleset in disabled_rulesets)
                _append(
                    errors,
                    all_strings and len(disabled_rulesets) == len(set(disabled_rulesets)),
                    f"suricata.rulesets.{source}.disabled_rulesets: entries must be unique",
                )
    if isinstance(rulesets, Mapping):
        et_pro_enable = isinstance(rulesets.get("et_pro"), Mapping) and _truthy(rulesets["et_pro"].get("enable"))
        et_open_enable = isinstance(rulesets.get("et_open"), Mapping) and _truthy(rulesets["et_open"].get("enable"))
        telemetry_enable = (
            isinstance(rulesets.get("etpro_telemetry"), Mapping)
            and _truthy(rulesets["etpro_telemetry"].get("enable"))
        )
        _append(
            errors,
            not (et_pro_enable and (et_open_enable or telemetry_enable)),
            "suricata.rulesets.et_pro.enable: commercial ET Pro cannot be combined with suricata.rulesets.et_open.enable or suricata.rulesets.etpro_telemetry.enable",
        )
        _append(
            errors,
            not (et_open_enable and telemetry_enable),
            "suricata.rulesets.etpro_telemetry.enable: duplicate SIDs with suricata.rulesets.et_open.enable; disable one ET source (pre-deployment duplicate gate)",
        )
    disabled_sids = suricata.get("disabled_sids", [])
    _append(errors, isinstance(disabled_sids, list), "suricata.disabled_sids: must be a list")
    if isinstance(disabled_sids, list):
        for sid in disabled_sids:
            _append(errors, isinstance(sid, int) and not isinstance(sid, bool), "suricata.disabled_sids: entries must be integers")
    _append(errors, isinstance(suricata.get("policies", []), list), "suricata.policies: must be a list")

    # --- flow ---------------------------------------------------------------
    _append(errors, flow.keys() - {"enable", "netflow", "vnstat"} == set(), "flow: unknown keys")
    _append(errors, _is_bool(flow.get("enable")), "flow.enable: must be a boolean")
    netflow = flow.get("netflow", {})
    _append(errors, isinstance(netflow, Mapping), "flow.netflow: must be a mapping")
    if isinstance(netflow, Mapping):
        _append(errors, netflow.keys() - {"enable", "capture", "collect", "activeTimeout", "inactiveTimeout"} == set(), "flow.netflow: unknown keys")
        _append(errors, _is_bool(netflow.get("enable")), "flow.netflow.enable: must be a boolean")
        capture = netflow.get("capture", {})
        _append(errors, isinstance(capture, Mapping), "flow.netflow.capture: must be a mapping")
        if isinstance(capture, Mapping):
            _append(errors, capture.keys() - {"interfaces", "egress_only", "version", "targets"} == set(), "flow.netflow.capture: unknown keys")
            _append(errors, capture.get("version") in NETFLOW_VERSIONS, f"flow.netflow.capture.version: one of {sorted(NETFLOW_VERSIONS)}")
            for target in capture.get("targets", []):
                host, _, port = str(target).rpartition(":")
                _append(errors, bool(host) and port.isdigit() and 1 <= int(port) <= 65535, f"flow.netflow.capture.targets: invalid collector {target}")
            for interface in capture.get("interfaces", []):
                _append(errors, interface == "wan" or interface in interfaces, f"flow.netflow.capture.interfaces: unknown interface {interface}")
            if (
                isinstance(network, Mapping)
                and isinstance(network.get("wan"), Mapping)
                and network["wan"].get("proto") == "pppoe"
                and "wan" in capture.get("interfaces", [])
            ):
                errors.append(
                    "flow.netflow.capture.interfaces: OPNsense NetFlow cannot capture PPPoE wan; "
                    "use the physical LAN trunk interface (lan)"
                )
        collect = netflow.get("collect", {})
        _append(errors, isinstance(collect, Mapping), "flow.netflow.collect: must be a mapping")
        if isinstance(collect, Mapping):
            _append(errors, _is_bool(collect.get("enable")), "flow.netflow.collect.enable: must be a boolean")
        for field in ("activeTimeout", "inactiveTimeout"):
            value = netflow.get(field)
            _append(errors, isinstance(value, int) and not isinstance(value, bool) and 1 <= value <= 86400, f"flow.netflow.{field}: must be 1..86400")
    vnstat = flow.get("vnstat", {})
    _append(errors, isinstance(vnstat, Mapping), "flow.vnstat: must be a mapping")
    if isinstance(vnstat, Mapping):
        _append(errors, vnstat.keys() - {"enable", "interface", "month_rotate", "widget"} == set(), "flow.vnstat: unknown keys")
        _append(errors, _is_bool(vnstat.get("enable", True)), "flow.vnstat.enable: must be a boolean")
        vnstat_interfaces = vnstat.get("interface")
        _append(errors, isinstance(vnstat_interfaces, list) and len(vnstat_interfaces) > 0, "flow.vnstat.interface: must be a non-empty list")
        if isinstance(vnstat_interfaces, list):
            for name in vnstat_interfaces:
                _append(errors, name == "wan" or name in interfaces, f"flow.vnstat.interface: unknown interface {name}")
            _append(
                errors,
                len(vnstat_interfaces) == len(set(vnstat_interfaces)),
                "flow.vnstat.interface: entries must be unique",
            )
        month_rotate = vnstat.get("month_rotate")
        _append(
            errors,
            isinstance(month_rotate, int) and not isinstance(month_rotate, bool) and 1 <= month_rotate <= 28,
            "flow.vnstat.month_rotate: must be 1..28",
        )
        _append(errors, _is_bool(vnstat.get("widget", True)), "flow.vnstat.widget: must be a boolean")

    # --- ntopng -------------------------------------------------------------
    _append(errors, ntopng.keys() - {"general", "offline", "geoip", "alerts", "retention_days"} == set(), "ntopng: unknown keys")
    ntopng_general = ntopng.get("general", {})
    _append(errors, isinstance(ntopng_general, Mapping), "ntopng.general: must be a mapping")
    if isinstance(ntopng_general, Mapping):
        _append(errors, ntopng_general.keys() - {"enable", "interface", "httpport", "httpsport", "cert", "dnsmode"} == set(), "ntopng.general: unknown keys")
        _append(errors, _is_bool(ntopng_general.get("enable")), "ntopng.general.enable: must be a boolean")
        _append(errors, isinstance(ntopng_general.get("interface", []), list), "ntopng.general.interface: must be a list")
        for interface in ntopng_general.get("interface", []):
            _append(errors, interface in interfaces, f"ntopng.general.interface: unknown interface {interface}")
        port = ntopng_general.get("httpport")
        _append(errors, isinstance(port, int) and not isinstance(port, bool) and 1 <= port <= 65535, "ntopng.general.httpport: must be 1..65535")
        https_port = ntopng_general.get("httpsport", "")
        _append(errors, https_port in ("", 0, None) or (isinstance(https_port, (int, str)) and str(https_port).isdigit() and 1 <= int(https_port) <= 65535), "ntopng.general.httpsport: must be empty or 1..65535")
        _append(errors, isinstance(ntopng_general.get("cert", ""), str), "ntopng.general.cert: must be a string")
        _append(errors, str(ntopng_general.get("dnsmode", "1")) in {"0", "1", "2", "3"}, "ntopng.general.dnsmode: must be 0..3")
    ntopng_geoip = ntopng.get("geoip", "")
    _append(
        errors,
        isinstance(ntopng_geoip, str)
        and (ntopng_geoip.strip() == "" or re.match(r"^https?://[^\s]+$", ntopng_geoip.strip()) is not None),
        "ntopng.geoip: expected an empty string or an http(s) URL",
    )
    if isinstance(ntopng_general, Mapping) and ntopng_general.get("enable", False):
        _append(errors, _is_bool(ntopng.get("offline", False)), "ntopng.offline: must be a boolean")
        retention = ntopng.get("retention_days")
        _append(
            errors,
            isinstance(retention, int) and not isinstance(retention, bool) and 1 <= retention <= 3650,
            "ntopng.retention_days: must be 1..3650",
        )
        alerts = ntopng.get("alerts", {})
        _append(errors, isinstance(alerts, Mapping), "ntopng.alerts: must be a mapping")
        if isinstance(alerts, Mapping):
            _append(errors, _is_bool(alerts.get("enable")), "ntopng.alerts.enable: must be a boolean")
            _append(
                errors,
                alerts.get("min_severity", "warning") in NTOPng_SEVERITIES,
                f"ntopng.alerts.min_severity: one of {sorted(NTOPng_SEVERITIES)}",
            )
            ntfy = alerts.get("ntfy", {})
            _append(errors, isinstance(ntfy, Mapping), "ntopng.alerts.ntfy: must be a mapping")
            if isinstance(ntfy, Mapping):
                url = ntfy.get("url", "")
                _append(
                    errors,
                    isinstance(url, str) and re.match(r"^https?://[^\s/]+", url) is not None,
                    "ntopng.alerts.ntfy.url: expected an http(s) base URL",
                )
                topic = ntfy.get("topic", "")
                _append(
                    errors,
                    isinstance(topic, str) and NTFY_TOPIC_RE.match(topic) is not None,
                    "ntopng.alerts.ntfy.topic: expected 1-64 letters, digits, '-' or '_'",
                )
                username = ntfy.get("username", "")
                _append(
                    errors,
                    isinstance(username, str) and username.strip() != "",
                    "ntopng.alerts.ntfy.username: required",
                )
                _append(
                    errors,
                    "password" not in ntfy,
                    "ntopng.alerts.ntfy.password: the password lives in vault_ntfy_admin_password",
                )

    # --- netbird ------------------------------------------------------------
    _append(errors, netbird.keys() - {"settings", "authentication", "overlay_network", "dns_domain"} == set(), "netbird: unknown keys")
    overlay_network = netbird.get("overlay_network", "")
    overlay_net = _network(overlay_network) if isinstance(overlay_network, str) and overlay_network.strip() else None
    _append(
        errors,
        isinstance(overlay_network, str)
        and (overlay_network.strip() == "" or (overlay_net is not None and overlay_net.version == 4)),
        "netbird.overlay_network: expected an empty string or an IPv4 CIDR",
    )
    dns_domain = netbird.get("dns_domain", "netbird.selfhosted")
    _append(
        errors,
        isinstance(dns_domain, str) and (dns_domain.strip() == "" or _domain(dns_domain)),
        "netbird.dns_domain: expected a domain or an empty string",
    )
    netbird_settings = netbird.get("settings", {})
    _append(errors, isinstance(netbird_settings, Mapping), "netbird.settings: must be a mapping")
    if isinstance(netbird_settings, Mapping):
        _append(
            errors,
            netbird_settings.keys() - {"general", "firewall", "ssh", "dns", "routing", "postquantum", "syslog"} == set(),
            "netbird.settings: unknown keys",
        )
        general = netbird_settings.get("general", {})
        _append(errors, isinstance(general, Mapping), "netbird.settings.general: must be a mapping")
        if isinstance(general, Mapping):
            _append(errors, general.keys() - {"enable", "wireguardPort", "ipmapping"} == set(), "netbird.settings.general: unknown keys")
            _append(errors, _is_bool(general.get("enable")), "netbird.settings.general.enable: must be a boolean")
            port = general.get("wireguardPort")
            _append(errors, isinstance(port, int) and not isinstance(port, bool) and 1 <= port <= 65535, "netbird.settings.general.wireguardPort: must be 1..65535")
            _append(errors, isinstance(general.get("ipmapping", ""), str), "netbird.settings.general.ipmapping: must be a string")
        firewall = netbird_settings.get("firewall", {})
        _append(errors, isinstance(firewall, Mapping), "netbird.settings.firewall: must be a mapping")
        if isinstance(firewall, Mapping):
            _append(errors, firewall.keys() - {"allowConfig", "blockInboundConnection"} == set(), "netbird.settings.firewall: unknown keys")
            for key in ("allowConfig", "blockInboundConnection"):
                _append(errors, _is_bool(firewall.get(key)), f"netbird.settings.firewall.{key}: must be a boolean")
        ssh = netbird_settings.get("ssh", {})
        _append(errors, isinstance(ssh, Mapping), "netbird.settings.ssh: must be a mapping")
        if isinstance(ssh, Mapping):
            ssh_keys = {"enable", "enableRoot", "enableSFTP", "enableLocalPortForwarding", "enableRemotePortForwarding", "enableAuth"}
            _append(errors, ssh.keys() - ssh_keys == set(), "netbird.settings.ssh: unknown keys")
            for key in ssh_keys:
                _append(errors, _is_bool(ssh.get(key)), f"netbird.settings.ssh.{key}: must be a boolean")
        dns = netbird_settings.get("dns", {})
        _append(errors, isinstance(dns, Mapping), "netbird.settings.dns: must be a mapping")
        if isinstance(dns, Mapping):
            _append(errors, dns.keys() - {"enable"} == set(), "netbird.settings.dns: unknown keys")
            _append(errors, _is_bool(dns.get("enable")), "netbird.settings.dns.enable: must be a boolean")
        routing = netbird_settings.get("routing", {})
        _append(errors, isinstance(routing, Mapping), "netbird.settings.routing: must be a mapping")
        if isinstance(routing, Mapping):
            _append(errors, routing.keys() - {"accessLan", "acceptClientRoutes", "acceptServerRoutes"} == set(), "netbird.settings.routing: unknown keys")
            for key in ("accessLan", "acceptClientRoutes", "acceptServerRoutes"):
                _append(errors, _is_bool(routing.get(key)), f"netbird.settings.routing.{key}: must be a boolean")
        postquantum = netbird_settings.get("postquantum", {})
        _append(errors, isinstance(postquantum, Mapping), "netbird.settings.postquantum: must be a mapping")
        if isinstance(postquantum, Mapping):
            _append(errors, postquantum.keys() - {"enableRosenpass", "rosenpassPermissive"} == set(), "netbird.settings.postquantum: unknown keys")
            for key in ("enableRosenpass", "rosenpassPermissive"):
                _append(errors, _is_bool(postquantum.get(key)), f"netbird.settings.postquantum.{key}: must be a boolean")
        syslog_cfg = netbird_settings.get("syslog", {})
        _append(errors, isinstance(syslog_cfg, Mapping), "netbird.settings.syslog: must be a mapping")
        if isinstance(syslog_cfg, Mapping):
            _append(errors, syslog_cfg.keys() - {"logLevel"} == set(), "netbird.settings.syslog: unknown keys")
            _append(errors, syslog_cfg.get("logLevel") in {"fatal", "error", "warn", "info", "debug", "trace"}, "netbird.settings.syslog.logLevel: one of fatal, error, warn, info, debug, trace")
    authentication = netbird.get("authentication", {})
    _append(errors, isinstance(authentication, Mapping), "netbird.authentication: must be a mapping")
    if isinstance(authentication, Mapping):
        _append(errors, authentication.keys() - {"managementUrl"} == set(), "netbird.authentication: unknown keys")
        _append(
            errors,
            isinstance(authentication.get("managementUrl"), str)
            and re.match(r"^https?://[^\s]+$", authentication.get("managementUrl", "")) is not None,
            "netbird.authentication.managementUrl: expected an http(s) URL",
        )

    # --- node_exporter ------------------------------------------------------
    _append(errors, node_exporter.keys() - {"enable", "listenaddress", "listenport", "cpu", "exec", "filesystem", "loadavg", "meminfo", "netdev", "time", "devstat", "interrupts", "ntp", "zfs"} == set(), "node_exporter: unknown keys")
    _append(errors, _is_bool(node_exporter.get("enable", False)), "node_exporter.enable: must be a boolean")
    port = node_exporter.get("listenport")
    _append(errors, isinstance(port, int) and not isinstance(port, bool) and 1 <= port <= 65535, "node_exporter.listenport: must be 1..65535")
    _append(errors, _ip(node_exporter.get("listenaddress")) is not None, "node_exporter.listenaddress: expected an IP address")
    for key in ("cpu", "exec", "filesystem", "loadavg", "meminfo", "netdev", "time", "devstat", "interrupts", "ntp", "zfs"):
        _append(errors, _is_bool(node_exporter.get(key)), f"node_exporter.{key}: must be a boolean")

    # --- monit --------------------------------------------------------------
    _append(errors, isinstance(monit, Mapping), "monit: must be a mapping")
    if isinstance(monit, Mapping):
        _append(errors, monit.keys() - {"general", "thresholds", "restart_limit", "ntfy"} == set(), "monit: unknown keys")
        general_monit = monit.get("general", {})
        _append(errors, isinstance(general_monit, Mapping), "monit.general: must be a mapping")
        if isinstance(general_monit, Mapping):
            _append(errors, general_monit.keys() - {"enable", "interval", "startdelay"} == set(), "monit.general: unknown keys")
            _append(errors, _is_bool(general_monit.get("enable", False)), "monit.general.enable: must be a boolean")
            interval = general_monit.get("interval")
            _append(errors, isinstance(interval, int) and not isinstance(interval, bool) and 1 <= interval <= 3600, "monit.general.interval: must be 1..3600")
            startdelay = general_monit.get("startdelay")
            _append(errors, isinstance(startdelay, int) and not isinstance(startdelay, bool) and 0 <= startdelay <= 86400, "monit.general.startdelay: must be 0..86400")
        thresholds = monit.get("thresholds", {})
        _append(errors, isinstance(thresholds, Mapping), "monit.thresholds: must be a mapping")
        if isinstance(thresholds, Mapping):
            _append(errors, thresholds.keys() - {"cpu_percent", "memory_percent", "space_percent", "load1", "load5", "load15"} == set(), "monit.thresholds: unknown keys")
            for field in ("cpu_percent", "memory_percent", "space_percent"):
                value = thresholds.get(field)
                _append(errors, isinstance(value, int) and not isinstance(value, bool) and 1 <= value <= 100, f"monit.thresholds.{field}: must be 1..100")
            for field in ("load1", "load5", "load15"):
                value = thresholds.get(field)
                _append(errors, isinstance(value, (int, float)) and not isinstance(value, bool) and value > 0, f"monit.thresholds.{field}: must be positive")
        restart_limit = monit.get("restart_limit", {})
        _append(errors, isinstance(restart_limit, Mapping), "monit.restart_limit: must be a mapping")
        if isinstance(restart_limit, Mapping):
            _append(errors, restart_limit.keys() - {"restarts", "cycles"} == set(), "monit.restart_limit: unknown keys")
            for field in ("restarts", "cycles"):
                value = restart_limit.get(field)
                _append(errors, isinstance(value, int) and not isinstance(value, bool) and 1 <= value <= 100, f"monit.restart_limit.{field}: must be 1..100")
        ntfy = monit.get("ntfy", {})
        _append(errors, isinstance(ntfy, Mapping), "monit.ntfy: must be a mapping")
        if isinstance(ntfy, Mapping):
            _append(errors, _is_bool(ntfy.get("enable", False)), "monit.ntfy.enable: must be a boolean")
            url = ntfy.get("url", "")
            _append(errors, isinstance(url, str) and re.match(r"^https?://[^\s/]+", url) is not None, "monit.ntfy.url: expected an http(s) base URL")
            topic = ntfy.get("topic", "")
            _append(errors, isinstance(topic, str) and NTFY_TOPIC_RE.match(topic) is not None, "monit.ntfy.topic: expected 1-64 letters, digits, '-' or '_'")
            username = ntfy.get("username", "")
            _append(errors, isinstance(username, str) and username.strip() != "", "monit.ntfy.username: required")
            _append(errors, "password" not in ntfy, "monit.ntfy.password: the password lives in vault_ntfy_admin_password")

    # --- syslog -------------------------------------------------------------
    _append(errors, syslog.keys() - {"general", "destinations"} == set(), "syslog: unknown keys")
    general_syslog = syslog.get("general", {})
    _append(errors, isinstance(general_syslog, Mapping), "syslog.general: must be a mapping")
    if isinstance(general_syslog, Mapping):
        _append(errors, general_syslog.keys() - {"enable", "loglocal", "maxpreserve", "maxfilesize"} == set(), "syslog.general: unknown keys")
        _append(errors, _is_bool(general_syslog.get("enable", False)), "syslog.general.enable: must be a boolean")
        _append(errors, _is_bool(general_syslog.get("loglocal", True)), "syslog.general.loglocal: must be a boolean")
        maxpreserve = general_syslog.get("maxpreserve")
        _append(errors, isinstance(maxpreserve, int) and not isinstance(maxpreserve, bool) and maxpreserve >= 1, "syslog.general.maxpreserve: must be a positive integer")
    destinations_section = syslog.get("destinations", {})
    _append(errors, isinstance(destinations_section, Mapping), "syslog.destinations: must be a mapping")
    if isinstance(destinations_section, Mapping):
        _append(errors, destinations_section.keys() - {"destination"} == set(), "syslog.destinations: unknown keys")
        destinations = destinations_section.get("destination", [])
        _append(errors, isinstance(destinations, list), "syslog.destinations.destination: must be a list")
        if isinstance(destinations, list):
            for index, destination in enumerate(destinations):
                if not isinstance(destination, Mapping):
                    errors.append(f"syslog.destinations.destination[{index}]: must be a mapping")
                    continue
                _append(errors, destination.keys() - {"enable", "transport", "program", "level", "facility", "hostname", "certificate", "port", "rfc5424", "description"} == set(), f"syslog.destinations.destination[{index}]: unknown keys")
                _append(errors, _is_bool(destination.get("enable", True)), f"syslog.destinations.destination[{index}].enable: must be a boolean")
                _append(errors, destination.get("transport") in SYSLOG_TRANSPORTS, f"syslog.destinations.destination[{index}].transport: one of {sorted(SYSLOG_TRANSPORTS)}")
                port = destination.get("port")
                _append(errors, isinstance(port, int) and not isinstance(port, bool) and 1 <= port <= 65535, f"syslog.destinations.destination[{index}].port: must be 1..65535")
                _append(errors, _interface(destination.get("hostname")) is not None or _hostname(destination.get("hostname")), f"syslog.destinations.destination[{index}].hostname: expected an address or hostname")
                for level in destination.get("level", []):
                    _append(errors, level in {"debug", "info", "notice", "warn", "err", "crit", "alert", "emerg"}, f"syslog.destinations.destination[{index}].level: unknown level {level}")
                _append(errors, isinstance(destination.get("program"), list), f"syslog.destinations.destination[{index}].program: must be a list")
                _append(errors, isinstance(destination.get("facility", []), list), f"syslog.destinations.destination[{index}].facility: must be a list")
                _append(errors, _is_bool(destination.get("rfc5424", False)), f"syslog.destinations.destination[{index}].rfc5424: must be a boolean")
                _append(errors, isinstance(destination.get("description"), str) and destination.get("description","").strip() != "", f"syslog.destinations.destination[{index}].description: required")

    return [_operator_error(error) for error in errors]


class FilterModule:
    """Expose validate_plan to Ansible."""

    def filters(self) -> dict[str, object]:
        return {"validate_plan": validate_plan}
