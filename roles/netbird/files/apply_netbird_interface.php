<?php

require_once("config.inc");
require_once("util.inc");

$device = "wt0";
$identifier = "opt9";
$descr = "NetBird";

$existing = $config["interfaces"][$identifier] ?? null;
$changed = false;
if (!is_array($existing)) {
    $config["interfaces"][$identifier] = [
        "if" => $device,
        "descr" => $descr,
        "lock" => "1",
        "enable" => "1",
    ];
    $changed = true;
} else {
    if ((string)($existing["if"] ?? "") !== $device) {
        fwrite(STDERR, "{$identifier} is already assigned to " . (string)($existing["if"] ?? "") . "\n");
        exit(2);
    }
    if ((string)($existing["descr"] ?? "") !== $descr) {
        $existing["descr"] = $descr;
        $changed = true;
    }
    if ((string)($existing["lock"] ?? "") !== "1") {
        $existing["lock"] = "1";
        $changed = true;
    }
    if ((string)($existing["enable"] ?? "") !== "1") {
        $existing["enable"] = "1";
        $changed = true;
    }
    if ($changed) {
        $config["interfaces"][$identifier] = $existing;
    }
}

if ($changed) {
    write_config("opnsense-iac: assign the NetBird interface");
}

echo json_encode([
    "changed" => $changed,
    "interface_id" => $identifier,
]) . "\n";
