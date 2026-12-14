"""Jinja filters for deriving addressing values from the declared plan."""

from __future__ import annotations

import ipaddress


def to_network(value: str) -> str:
    """Return the network address of an interface CIDR, e.g. 192.0.2.1/24 -> 192.0.2.0/24."""
    return str(ipaddress.ip_network(str(value), strict=False))


def ip_address(value: str) -> str:
    """Return the bare address of an interface CIDR, e.g. 192.0.2.1/24 -> 192.0.2.1."""
    return str(ipaddress.ip_interface(str(value)).ip)


def prefix_length(value: str) -> int:
    """Return the prefix length of an interface CIDR."""
    return ipaddress.ip_interface(str(value)).network.prefixlen


def ipv6_pool(value: str, offset: int = 1000, size: int = 1000) -> str:
    """Return a Kea-style IPv6 pool range inside a /64.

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


class FilterModule:
    """Expose the filters to Ansible."""

    def filters(self) -> dict[str, object]:
        return {
            "to_network": to_network,
            "ip_address": ip_address,
            "prefix_length": prefix_length,
            "ipv6_pool": ipv6_pool,
            "address_in": address_in,
            "find_device_by_mac": find_device_by_mac,
            "interface_entry": interface_entry,
            "interface_ipv6_subnets": interface_ipv6_subnets,
            "entry_descriptions": entry_descriptions,
            "interface_plan_errors": interface_plan_errors,
        }
