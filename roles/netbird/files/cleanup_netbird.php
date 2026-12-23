<?php

require_once("config.inc");
require_once("util.inc");

function netbird_cleanup_remove_tree(string $path): bool
{
    if (!file_exists($path) && !is_link($path)) {
        return false;
    }
    if (is_dir($path) && !is_link($path)) {
        foreach (scandir($path) as $entry) {
            if ($entry === "." || $entry === "..") {
                continue;
            }
            netbird_cleanup_remove_tree($path . "/" . $entry);
        }
        @rmdir($path);
    } else {
        @unlink($path);
    }
    return true;
}

$changed = false;
$interface_removed = false;
$authentication_reset = false;
$runtime_removed = false;

if (isset($config["interfaces"]["opt9"]) &&
    (string)($config["interfaces"]["opt9"]["if"] ?? "") === "wt0") {
    unset($config["interfaces"]["opt9"]);
    $interface_removed = true;
    $changed = true;
}

if (isset($config["netbird"]["authentication"]) &&
    is_array($config["netbird"]["authentication"])) {
    $authentication = &$config["netbird"]["authentication"];
    if (array_key_exists("setupKey", $authentication)) {
        unset($authentication["setupKey"]);
        $authentication_reset = true;
        $changed = true;
    }
    $default_url = "https://api.netbird.io";
    if ((string)($authentication["managementUrl"] ?? "") !== $default_url) {
        $authentication["managementUrl"] = $default_url;
        $authentication_reset = true;
        $changed = true;
    }
}

foreach (["/var/db/netbird", "/var/run/netbird.pid", "/var/run/netbird.sock"] as $path) {
    if (netbird_cleanup_remove_tree($path)) {
        $runtime_removed = true;
        $changed = true;
    }
}

if ($changed) {
    write_config("opnsense-iac: clean up disabled NetBird");
}

echo json_encode([
    "changed" => $changed,
    "interface_removed" => $interface_removed,
    "authentication_reset" => $authentication_reset,
    "runtime_removed" => $runtime_removed,
]) . "\n";
