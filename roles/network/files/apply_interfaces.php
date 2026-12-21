<?php

require_once("config.inc");
require_once("util.inc");

$payload = json_decode(base64_decode($argv[1] ?? "", true), true);
if (!is_array($payload)) {
    fwrite(STDERR, "invalid interface payload\n");
    exit(2);
}

$interfaces = $payload["interfaces"] ?? [];
if (!is_array($interfaces)) {
    fwrite(STDERR, "invalid interface list\n");
    exit(2);
}

$resolved = [];
$errors = [];

foreach ($interfaces as $spec) {
    if (!is_array($spec)) {
        continue;
    }
    $identifier = trim((string)($spec["interface_id"] ?? ""));
    if ($identifier === "") {
        continue;
    }
    if (!preg_match('/^[A-Za-z][A-Za-z0-9_]*$/', $identifier)) {
        $errors[] = "invalid interface identifier: {$identifier}";
        continue;
    }
    $device = trim((string)($spec["device"] ?? ""));
    if ($device === "" && array_key_exists("vlan_tag", $spec)) {
        $tag = (string)$spec["vlan_tag"];
        $parent = trim((string)($spec["vlan_parent"] ?? ""));
        foreach (($config["vlans"]["vlan"] ?? []) as $vlan) {
            if ((string)($vlan["tag"] ?? "") !== $tag) {
                continue;
            }
            if ($parent !== "" && (string)($vlan["if"] ?? "") !== $parent) {
                continue;
            }
            $device = trim((string)($vlan["vlanif"] ?? ""));
            if ($device !== "") {
                break;
            }
        }
    }
    if ($device === "") {
        $errors[] = "interface {$identifier}: no matching device was found";
        continue;
    }
    foreach (($config["interfaces"] ?? []) as $name => $cfg) {
        if ($name !== $identifier && (string)($cfg["if"] ?? "") === $device) {
            $errors[] = "interface {$identifier}: device {$device} is already assigned to {$name}";
        }
    }
    $resolved[] = [$identifier, $device, $spec];
}

if (!empty($errors)) {
    fwrite(STDERR, implode("\n", $errors) . "\n");
    exit(2);
}

$changed = [];
$config_changed = false;

foreach ($resolved as [$identifier, $device, $spec]) {
    $interface = $config["interfaces"][$identifier] ?? null;
    $actions = [];
    if (!is_array($interface)) {
        $interface = [
            "if" => $device,
            "descr" => (string)($spec["descr"] ?? ""),
            "lock" => "0",
            "enable" => "1",
        ];
        $actions[] = "assign";
    } else {
        if ((string)($interface["if"] ?? "") !== $device) {
            $interface["if"] = $device;
            $actions[] = "if";
        }
        if (array_key_exists("descr", $spec)
            && (string)($interface["descr"] ?? "") !== (string)$spec["descr"]) {
            $interface["descr"] = (string)$spec["descr"];
            $actions[] = "descr";
        }
        if ((string)($interface["enable"] ?? "") !== "1") {
            $interface["enable"] = "1";
            $actions[] = "enable";
        }
    }

    $ipv4 = trim((string)($spec["ipv4"] ?? ""));
    if ($ipv4 !== "") {
        $parts = explode("/", $ipv4, 2);
        if (count($parts) !== 2 || $parts[0] === "" || $parts[1] === "") {
            fwrite(STDERR, "invalid static IPv4 for {$identifier}\n");
            exit(2);
        }
        $wanted = [
            "ipaddr" => $parts[0],
            "subnet" => $parts[1],
        ];
        foreach ($wanted as $key => $value) {
            if ((string)($interface[$key] ?? "") !== $value) {
                $interface[$key] = $value;
                $actions[] = $key;
            }
        }
    }

    $mode = (string)($spec["ipv6_mode"] ?? "preserve");
    if ($mode === "idassoc6") {
        $track_interface = (string)($spec["track_interface"] ?? "");
        $prefix_id = (string)($spec["track6_prefix_id"] ?? "");
        $wanted = [
            "ipaddrv6" => "idassoc6",
            "subnetv6" => "64",
            "track6-interface" => $track_interface,
            "track6-prefix-id" => $prefix_id,
        ];
        foreach ($wanted as $key => $value) {
            if ((string)($interface[$key] ?? "") !== $value) {
                $interface[$key] = $value;
                $actions[] = $key;
            }
        }
    } elseif ($mode === "static") {
        $cidr = (string)($spec["static_ipv6"] ?? "");
        $parts = explode("/", $cidr, 2);
        if (count($parts) !== 2 || $parts[0] === "" || $parts[1] === "") {
            fwrite(STDERR, "invalid static IPv6 for {$identifier}\n");
            exit(2);
        }
        $wanted = [
            "ipaddrv6" => $parts[0],
            "subnetv6" => $parts[1],
        ];
        foreach ($wanted as $key => $value) {
            if ((string)($interface[$key] ?? "") !== $value) {
                $interface[$key] = $value;
                $actions[] = $key;
            }
        }
        foreach (["track6-interface", "track6-prefix-id"] as $key) {
            if (array_key_exists($key, $interface)) {
                unset($interface[$key]);
                $actions[] = $key;
            }
        }
    } elseif ($mode === "none") {
        foreach (["ipaddrv6", "subnetv6", "track6-interface", "track6-prefix-id"] as $key) {
            if (array_key_exists($key, $interface)) {
                unset($interface[$key]);
                $actions[] = $key;
            }
        }
    }

    if (!empty($actions)) {
        $config["interfaces"][$identifier] = $interface;
        $changed[] = $identifier;
        $config_changed = true;
    }
}

if ($config_changed) {
    write_config("opnsense-iac: apply interface plan");
}

echo json_encode([
    "changed" => $config_changed,
    "interfaces" => $changed,
]) . "\n";
