"""Jinja filters for deriving addressing values from the declared plan."""

from __future__ import annotations

import base64
import copy
import io
import ipaddress
import json
import zipfile
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit


def to_network(value: str) -> str:
    """Return the network address of an interface CIDR, e.g. 192.0.2.1/24 -> 192.0.2.0/24."""
    return str(ipaddress.ip_network(str(value), strict=False))


def ip_address(value: str) -> str:
    """Return the bare address of an interface CIDR, e.g. 192.0.2.1/24 -> 192.0.2.1."""
    return str(ipaddress.ip_interface(str(value)).ip)


def prefix_length(value: str) -> int:
    """Return the prefix length of an interface CIDR."""
    return ipaddress.ip_interface(str(value)).network.prefixlen


def reverse_zone(value: str) -> str:
    """Return the reverse DNS zone for an IPv4/IPv6 network."""
    network = ipaddress.ip_network(str(value), strict=False)
    if network.version == 4:
        if network.prefixlen % 8 != 0:
            raise ValueError(f"reverse_zone expects an octet-aligned IPv4 prefix, got {value!r}")
        labels = str(network.network_address).split(".")[: network.prefixlen // 8]
        return ".".join(reversed(labels)) + ".in-addr.arpa"
    if network.prefixlen % 4 != 0:
        raise ValueError(f"reverse_zone expects a nibble-aligned IPv6 prefix, got {value!r}")
    nibbles = network.network_address.exploded.replace(":", "")[: network.prefixlen // 4]
    return ".".join(reversed(nibbles)) + ".ip6.arpa"


def ipv6_pool(value: str, offset: int = 1000, size: int = 1000) -> str:
    """Return an IPv6 pool range inside a /64.

    The first host of the range is ``offset`` and the last one is
    ``offset + size - 1`` relative to the network address.
    """
    network = ipaddress.ip_network(str(value), strict=False)
    if network.version != 6:
        raise ValueError(f"ipv6_pool expects an IPv6 network, got {value!r}")
    first = int(network.network_address) + int(offset)
    last = first + int(size) - 1
    if last > int(network.broadcast_address):
        raise ValueError(f"pool {value} +{offset}/{size} exceeds the network")
    return f"{ipaddress.ip_address(first)} - {ipaddress.ip_address(last)}"


def address_in(value: str, network: str) -> bool:
    """Return True when the address or interface CIDR belongs to the network."""
    return ipaddress.ip_interface(str(value)).ip in ipaddress.ip_network(str(network), strict=False)


def _interface_entries(data: object) -> list[dict]:
    """Normalize the interfaces_info response into a list of entries."""
    if isinstance(data, list):
        return [entry for entry in data if isinstance(entry, dict)]
    if isinstance(data, dict):
        for key in ("data", "rows", "interfaces", "ifinfo"):
            if isinstance(data.get(key), list):
                return [entry for entry in data[key] if isinstance(entry, dict)]
        if all(isinstance(value, dict) for value in data.values()):
            return [dict(value, device=key) for key, value in data.items()]
    return []


def find_device_by_mac(data: object, mac: str) -> str:
    """Return the device name whose MAC matches, or an empty string."""
    target = str(mac).lower().replace("-", ":")
    if not target:
        return ""
    for entry in _interface_entries(data):
        if str(entry.get("macaddr", entry.get("mac", ""))).lower() == target:
            return str(entry.get("device") or entry.get("if") or entry.get("name") or "")
    return ""


def interface_entry(data: object, identifier: str) -> dict:
    """Return the interfaces_info entry for a logical interface identifier."""
    for entry in _interface_entries(data):
        if str(entry.get("identifier")) == str(identifier):
            return entry
    return {}


def entry_descriptions(data: object) -> list[str]:
    """Extract the description/descr field from a list/get response."""
    if isinstance(data, dict):
        for key in ("rows", "data", "items"):
            if isinstance(data.get(key), list):
                data = data[key]
                break
        else:
            data = list(data.values())
    if not isinstance(data, list):
        return []
    result = []
    for entry in data:
        if isinstance(entry, dict):
            value = entry.get("description", entry.get("descr", ""))
            if value:
                result.append(str(value))
    return result


def _addresses(entry: dict) -> list[str]:
    values = entry.get("ipv4", [])
    if isinstance(values, str):
        values = [values]
    result = []
    for value in values or []:
        if isinstance(value, dict):
            value = value.get("address") or value.get("ipaddr") or ""
        result.append(str(value))
    return result


def _addresses6(entry: dict) -> list[str]:
    values = entry.get("ipv6", [])
    if isinstance(values, str):
        values = [values]
    result = []
    for value in values or []:
        if isinstance(value, dict):
            value = value.get("address") or value.get("ipaddr") or ""
        result.append(str(value))
    return result


def vlans_without_ipv6_path(sources: object, sources6: object, subnets: object) -> list[str]:
    """Return the policy-routed VLANs that hold IPv6 but have no proxied path.

    A policy-routed VLAN reaches the internet only through xproxy, so it
    keeps IPv6 only when it is also declared in ``sources6``. A VLAN that is not
    policy-routed keeps its direct path and is never returned.
    """
    if not isinstance(sources, (list, tuple)):
        return []
    proxied6 = set(sources6 or [])
    onlink = set(subnets or {})
    return [str(name) for name in sources if name in onlink and name not in proxied6]


def interface_ipv6_addresses(data: object, identifier: str) -> list[str]:
    """Return the global IPv6 CIDRs of a logical interface, link-local excluded."""
    entry = interface_entry(data, identifier)
    return [value for value in _addresses6(entry) if value and not value.lower().startswith("fe80")]


def interface_ipv6_subnets(data: object, interfaces: dict) -> dict:
    """Return the live global IPv6 network of each declared logical interface."""
    entries = _interface_entries(data)
    by_identifier = {str(entry.get("identifier")): entry for entry in entries}
    result: dict[str, str] = {}
    for name, cfg in interfaces.items():
        entry = by_identifier.get(str(cfg.get("interface_id", "")))
        if not entry:
            continue
        for value in _addresses6(entry):
            if not value or value.lower().startswith("fe80"):
                continue
            try:
                iface = ipaddress.ip_interface(value)
            except ValueError:
                continue
            if iface.version != 6:
                continue
            result[name] = str(iface.network)
            break
    return result


def interface_plan_errors(data: object, interfaces: dict, wan: dict | None = None) -> list[str]:
    """Check that every declared logical interface is assigned and addressed."""
    entries = _interface_entries(data)
    by_identifier = {str(entry.get("identifier")): entry for entry in entries}
    errors: list[str] = []
    for name, cfg in interfaces.items():
        identifier = str(cfg.get("interface_id", ""))
        if identifier not in by_identifier:
            errors.append(f"{name}: logical interface {identifier} is not assigned")
            continue
        if cfg.get("enabled", True) and cfg.get("ipv4"):
            expected = str(cfg["ipv4"])
            addresses = _addresses(by_identifier[identifier])
            if expected not in addresses:
                errors.append(f"{name}: {identifier} has {addresses or 'no IPv4 address'}, expected {expected}")
    if wan and wan.get("proto", "none") != "none":
        if "wan" not in by_identifier:
            errors.append("wan: the WAN logical interface is not assigned")
    return errors


def _dashboard_widget_type(widget: object) -> str:
    if not isinstance(widget, dict):
        return ""
    value = widget.get("type") or widget.get("id") or ""
    return str(value)


def _decode_dashboard(value: object, defaults: object = None) -> dict:
    current_b64 = str(value or "")
    if current_b64:
        try:
            dashboard = json.loads(base64.b64decode(current_b64).decode("utf-8"))
        except (ValueError, UnicodeDecodeError) as exc:
            raise ValueError("dashboard is not valid base64-encoded JSON") from exc
        if not isinstance(dashboard, dict):
            raise ValueError("dashboard payload must be a JSON object")
        return dashboard
    if not isinstance(defaults, dict):
        raise ValueError("defaults are required when the user dashboard is empty")
    return copy.deepcopy(defaults)


def _encode_dashboard(dashboard: dict) -> str:
    encoded = json.dumps(dashboard, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    return base64.b64encode(encoded).decode("ascii")


def _widget_id(spec: object) -> str:
    if not isinstance(spec, dict):
        return ""
    return str(spec.get("id") or spec.get("type") or "")


def _normalize_widget_spec(spec: object, existing: dict, fallback_y: int = 0) -> dict:
    widget_id = _widget_id(spec)
    widget_type = str(spec.get("type") or widget_id) if isinstance(spec, dict) else ""
    entry = {
        "id": widget_id,
        "type": widget_type,
        "x": int(spec.get("x", 0)),
        "y": int(spec.get("y", fallback_y)),
        "w": int(spec.get("w", 4)),
    }
    for field in ("h", "minW", "sizeToContent"):
        if isinstance(spec, dict) and field in spec:
            entry[field] = int(spec[field])
    widget_config = None
    if isinstance(spec, dict) and isinstance(spec.get("widget"), dict):
        widget_config = copy.deepcopy(spec["widget"])
    else:
        old = existing.get(widget_id) or existing.get(widget_type)
        if isinstance(old, dict) and isinstance(old.get("widget"), dict):
            widget_config = copy.deepcopy(old["widget"])
    if widget_config is not None:
        entry["widget"] = widget_config
    return entry


def dashboard_with_layout(
    current: object,
    widgets: object,
    defaults: object = None,
    extra_widgets: object = None,
) -> str:
    """Apply a declarative dashboard widget layout while preserving widget options."""
    current_b64 = str(current or "")
    template = [widget for widget in (widgets or []) if isinstance(widget, dict) and _widget_id(widget)]
    if not template:
        return current_b64
    dashboard = _decode_dashboard(current_b64, defaults)
    existing_widgets = dashboard.get("widgets")
    if not isinstance(existing_widgets, list):
        existing_widgets = []
    existing = {}
    for widget in existing_widgets:
        if not isinstance(widget, dict):
            continue
        for key in (widget.get("id"), widget.get("type")):
            if key:
                existing[str(key)] = widget

    desired: list[dict] = []
    seen: set[str] = set()
    max_y = 0
    for spec in template:
        entry = _normalize_widget_spec(spec, existing)
        max_y = max(max_y, entry["y"] + entry.get("h", 1))
        desired.append(entry)
        seen.add(entry["id"])
        seen.add(entry["type"])

    for extra in extra_widgets or []:
        if isinstance(extra, str):
            extra = {"id": extra}
        if not isinstance(extra, dict) or not _widget_id(extra):
            continue
        widget_id = _widget_id(extra)
        widget_type = str(extra.get("type") or widget_id)
        if widget_id in seen or widget_type in seen:
            continue
        spec = dict(extra)
        if "y" not in spec:
            spec["y"] = max_y
        entry = _normalize_widget_spec(spec, existing)
        max_y = max(max_y, entry["y"] + entry.get("h", 1))
        desired.append(entry)
        seen.add(entry["id"])
        seen.add(entry["type"])

    result = {
        "options": copy.deepcopy(dashboard.get("options", [])),
        "widgets": desired,
    }
    if isinstance(dashboard.get("layouts"), dict):
        result["layouts"] = copy.deepcopy(dashboard["layouts"])
    encoded = _encode_dashboard(result)
    return current_b64 if current_b64 and encoded == current_b64 else encoded


def dashboard_with_widget(
    current: object,
    enabled: object = True,
    widget_id: str = "vnstat",
    defaults: object = None,
) -> str:
    """Add or remove one dashboard widget from an OPNsense user dashboard value.

    The user dashboard is stored as base64-encoded JSON in ``config.xml``. When
    the user has no saved dashboard, OPNsense renders the default layout, so the
    filter starts from the supplied defaults before appending the widget.
    """
    current_b64 = str(current or "")
    want = bool(enabled)
    target = str(widget_id)

    if current_b64:
        dashboard = _decode_dashboard(current_b64, defaults)
    else:
        if not want:
            return ""
        if not isinstance(defaults, dict):
            raise ValueError("defaults are required when the user dashboard is empty")
        dashboard = copy.deepcopy(defaults)

    widgets = dashboard.get("widgets")
    if not isinstance(widgets, list):
        widgets = []
    present = any(_dashboard_widget_type(widget) == target for widget in widgets)

    if want and present:
        return current_b64

    if not want and not present:
        return current_b64

    if want:
        max_y = 0
        for widget in widgets:
            if not isinstance(widget, dict):
                continue
            try:
                y = int(widget.get("y", 0))
                height = int(widget.get("h", 1) or 1)
            except (TypeError, ValueError):
                continue
            max_y = max(max_y, y + height)
        widgets.append(
            {
                "id": target,
                "type": target,
                "x": 0,
                "y": max_y,
                "w": 4,
            }
        )
        dashboard["widgets"] = widgets
    else:
        removed_ids = {
            str(widget.get("id"))
            for widget in widgets
            if isinstance(widget, dict) and _dashboard_widget_type(widget) == target and widget.get("id")
        }
        widgets = [
            widget
            for widget in widgets
            if not (isinstance(widget, dict) and _dashboard_widget_type(widget) == target)
        ]
        layouts = dashboard.get("layouts")
        if isinstance(layouts, dict):
            for entries in layouts.values():
                if not isinstance(entries, dict):
                    continue
                for removed_id in removed_ids:
                    entries.pop(removed_id, None)
        if not widgets:
            return ""
        dashboard["widgets"] = widgets

    return _encode_dashboard(dashboard)


def zip_template_b64(files: object) -> str:
    """Build a deterministic base64 zip for an OPNsense captive-portal template."""
    if not isinstance(files, dict):
        raise ValueError("template files must be a mapping")
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for name in sorted(files):
            content = files[name]
            if isinstance(content, str):
                content = content.encode("utf-8")
            info = zipfile.ZipInfo(str(name), date_time=(2026, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            archive.writestr(info, content)
    return base64.b64encode(buffer.getvalue()).decode("ascii")


def _ids_ruleset_selection(
    rows: list,
    rulesets: dict,
    credentials_ok: dict[str, bool],
) -> list[dict]:
    selected: list[dict] = []
    for row in rows:
        if not isinstance(row, dict):
            continue
        filename = str(row.get("filename", ""))
        description = str(row.get("description", ""))
        if filename.startswith("et_open."):
            source = "et_open"
        elif filename.startswith("snort_vrt."):
            source = "snort_vrt"
        elif filename.startswith("et_pro."):
            source = "et_pro"
        elif description.startswith("ET telemetry/") and filename.endswith(".rules"):
            source = "etpro_telemetry"
        else:
            continue
        source_cfg = rulesets.get(source)
        if not isinstance(source_cfg, dict):
            continue
        disabled = source_cfg.get("disabled_rulesets", [])
        if not isinstance(disabled, list):
            disabled = []
        selected.append(
            {
                "filename": filename,
                "source": source,
                "want_enabled": (
                    bool(source_cfg.get("enabled"))
                    and credentials_ok[source]
                    and filename not in disabled
                ),
                "current_enabled": str(row.get("enabled", "0")) == "1",
            }
        )
    return selected


def ids_ruleset_plan(
    rows: object,
    rulesets: object,
    snort_vrt_ok: bool = False,
    et_pro_ok: bool = False,
    etpro_telemetry_ok: bool = False,
) -> list[dict]:
    """Return toggle operations for the four Suricata ruleset sources."""
    if not isinstance(rows, list) or not isinstance(rulesets, dict):
        return []
    credentials_ok = {
        "et_open": True,
        "snort_vrt": bool(snort_vrt_ok),
        "et_pro": bool(et_pro_ok),
        "etpro_telemetry": bool(etpro_telemetry_ok),
    }
    plan: list[dict] = []
    for entry in _ids_ruleset_selection(rows, rulesets, credentials_ok):
        if entry["current_enabled"] != entry["want_enabled"]:
            plan.append(
                {
                    "filename": entry["filename"],
                    "enabled": "1" if entry["want_enabled"] else "0",
                    "source": entry["source"],
                }
            )
    return plan


def ids_ruleset_selected_files(
    rows: object,
    rulesets: object,
    snort_vrt_ok: bool = False,
    et_pro_ok: bool = False,
    etpro_telemetry_ok: bool = False,
) -> list[str]:
    """Return the filenames enabled by the resolved Suricata ruleset plan."""
    if not isinstance(rows, list) or not isinstance(rulesets, dict):
        return []
    credentials_ok = {
        "et_open": True,
        "snort_vrt": bool(snort_vrt_ok),
        "et_pro": bool(et_pro_ok),
        "etpro_telemetry": bool(etpro_telemetry_ok),
    }
    return [
        entry["filename"]
        for entry in _ids_ruleset_selection(rows, rulesets, credentials_ok)
        if entry["want_enabled"]
    ]


def maxmind_url(value: str, license_key: str = "", edition: str = "", suffix: str = "") -> str:
    """Return the configured URL with MaxMind download parameters injected.

    Non-MaxMind URLs pass through unchanged. A MaxMind download URL gets the
    configured edition, suffix and license key (from the vault at the call site).
    """
    raw = str(value or "").strip()
    if not raw:
        return ""
    parts = urlsplit(raw)
    if parts.hostname != "download.maxmind.com":
        return raw
    params = dict(parse_qsl(parts.query, keep_blank_values=True))
    order = [key for key, _ in parse_qsl(parts.query, keep_blank_values=True)]
    for key, val in (
        ("edition_id", edition),
        ("suffix", suffix),
        ("license_key", license_key),
    ):
        if key not in ("edition_id", "suffix") or val:
            params[key] = str(val or "")
            if key not in order:
                order.append(key)
    encoded = urlencode([(key, params[key]) for key in order])
    return urlunsplit((parts.scheme, parts.netloc, parts.path, encoded, parts.fragment))


class FilterModule:
    """Expose the filters to Ansible."""

    def filters(self) -> dict[str, object]:
        return {
            "to_network": to_network,
            "ip_address": ip_address,
            "prefix_length": prefix_length,
            "reverse_zone": reverse_zone,
            "ipv6_pool": ipv6_pool,
            "address_in": address_in,
            "find_device_by_mac": find_device_by_mac,
            "interface_entry": interface_entry,
            "interface_ipv6_addresses": interface_ipv6_addresses,
            "interface_ipv6_subnets": interface_ipv6_subnets,
            "vlans_without_ipv6_path": vlans_without_ipv6_path,
            "entry_descriptions": entry_descriptions,
            "interface_plan_errors": interface_plan_errors,
            "dashboard_with_layout": dashboard_with_layout,
            "dashboard_with_widget": dashboard_with_widget,
            "zip_template_b64": zip_template_b64,
            "ids_ruleset_plan": ids_ruleset_plan,
            "ids_ruleset_selected_files": ids_ruleset_selected_files,
            "maxmind_url": maxmind_url,
        }
