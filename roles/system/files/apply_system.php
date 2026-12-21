<?php

require_once("config.inc");
require_once("util.inc");

$payload = json_decode(base64_decode($argv[1] ?? ""), true);
if (!is_array($payload)) {
    fwrite(STDERR, "invalid payload\n");
    exit(2);
}

$changed = [
    "timezone" => false,
    "ntp" => false,
    "dns" => false,
    "prefer_ipv4" => false,
    "ssh_config" => false,
    "sshd_dropin" => false,
    "webgui_config" => false,
];

$config_changed = false;

$want_timezone = (string)($payload["timezone"] ?? "");
if ((string)($config["system"]["timezone"] ?? "") !== $want_timezone) {
    $config["system"]["timezone"] = $want_timezone;
    $changed["timezone"] = true;
    $config_changed = true;
}

$want_ntp = implode(" ", array_map("strval", $payload["ntp_servers"] ?? []));
if ((string)($config["system"]["timeservers"] ?? "") !== $want_ntp) {
    $config["system"]["timeservers"] = $want_ntp;
    $changed["ntp"] = true;
    $config_changed = true;
}

$want_dns = array_values(array_map("strval", $payload["dns_servers"] ?? []));
$current_dns = $config["system"]["dnsserver"] ?? [];
if (!is_array($current_dns)) {
    $current_dns = ($current_dns === "" || $current_dns === null) ? [] : [$current_dns];
}
$current_dns = array_values(array_map("strval", array_filter($current_dns, function ($value) {
    return $value !== "" && $value !== null;
})));
if ($current_dns !== $want_dns) {
    $config["system"]["dnsserver"] = $want_dns;
    $changed["dns"] = true;
    $config_changed = true;
}

$want_prefer_ipv4 = !empty($payload["prefer_ipv4"]);
$has_prefer_ipv4 = array_key_exists("prefer_ipv4", $config["system"] ?? []);
if ($want_prefer_ipv4) {
    if (!$has_prefer_ipv4 || (string)$config["system"]["prefer_ipv4"] !== "1") {
        $config["system"]["prefer_ipv4"] = "1";
        $changed["prefer_ipv4"] = true;
        $config_changed = true;
    }
} elseif ($has_prefer_ipv4) {
    unset($config["system"]["prefer_ipv4"]);
    $changed["prefer_ipv4"] = true;
    $config_changed = true;
}

$ssh = $config["system"]["ssh"] ?? [];
if (!is_array($ssh)) {
    $ssh = [];
}

$want_ssh_enabled = !empty($payload["ssh_enabled"]);
if ($want_ssh_enabled) {
    if ((string)($ssh["enabled"] ?? "") !== "enabled") {
        $ssh["enabled"] = "enabled";
        $changed["ssh_config"] = true;
        $config_changed = true;
    }
} elseif (array_key_exists("enabled", $ssh)) {
    unset($ssh["enabled"]);
    $changed["ssh_config"] = true;
    $config_changed = true;
}

$want_port = (int)($payload["sshd_port"] ?? 22);
if ($want_port !== 22) {
    if ((string)($ssh["port"] ?? "") !== (string)$want_port) {
        $ssh["port"] = (string)$want_port;
        $changed["ssh_config"] = true;
        $config_changed = true;
    }
} elseif (array_key_exists("port", $ssh)) {
    unset($ssh["port"]);
    $changed["ssh_config"] = true;
    $config_changed = true;
}

if (array_key_exists("permitrootlogin", $ssh)) {
    unset($ssh["permitrootlogin"]);
    $changed["ssh_config"] = true;
    $config_changed = true;
}

$want_password = !empty($payload["password_authentication"]);
$has_password = array_key_exists("passwordauth", $ssh);
if ($want_password && !$has_password) {
    $ssh["passwordauth"] = "1";
    $changed["ssh_config"] = true;
    $config_changed = true;
} elseif (!$want_password && $has_password) {
    unset($ssh["passwordauth"]);
    $changed["ssh_config"] = true;
    $config_changed = true;
}

if ($changed["ssh_config"]) {
    $config["system"]["ssh"] = $ssh;
}

$webgui = $config["system"]["webgui"] ?? [];
if (!is_array($webgui)) {
    $webgui = [];
}

$want_protocol = (string)($payload["webgui_protocol"] ?? "https");
if (!in_array($want_protocol, ["http", "https"], true)) {
    fwrite(STDERR, "invalid webgui protocol\n");
    exit(2);
}
if ((string)($webgui["protocol"] ?? "") !== $want_protocol) {
    $webgui["protocol"] = $want_protocol;
    $changed["webgui_config"] = true;
    $config_changed = true;
}

$want_disable_redirect = !empty($payload["webgui_disablehttpredirect"]);
$has_disable_redirect = array_key_exists("disablehttpredirect", $webgui);
if ($want_disable_redirect) {
    if (!$has_disable_redirect || (string)$webgui["disablehttpredirect"] !== "1") {
        $webgui["disablehttpredirect"] = "1";
        $changed["webgui_config"] = true;
        $config_changed = true;
    }
} elseif ($has_disable_redirect) {
    unset($webgui["disablehttpredirect"]);
    $changed["webgui_config"] = true;
    $config_changed = true;
}

if ($changed["webgui_config"]) {
    $config["system"]["webgui"] = $webgui;
}

if ($config_changed) {
    write_config("opnsense-iac: apply system settings");
}

$lines = [];
$root_login = (string)($payload["permit_root_login"] ?? "false");
if ($root_login !== "" && $root_login !== "false") {
    $lines[] = "PermitRootLogin prohibit-password";
}
$want_kbd = !empty($payload["kbd_interactive_authentication"]);
if ($want_kbd !== $want_password) {
    $lines[] = "KbdInteractiveAuthentication " . ($want_kbd ? "yes" : "no");
}
$dropin_path = "/usr/local/etc/ssh/sshd_config.d/10-opnsense-iac.conf";
$desired_dropin = empty($lines) ? "" : implode("\n", $lines) . "\n";
$current_dropin = is_file($dropin_path) ? file_get_contents($dropin_path) : "";
if ($desired_dropin === "") {
    if (is_file($dropin_path)) {
        unlink($dropin_path);
        $changed["sshd_dropin"] = true;
    }
} elseif ($current_dropin !== $desired_dropin) {
    if (!is_dir(dirname($dropin_path))) {
        mkdir(dirname($dropin_path), 0755, true);
    }
    file_put_contents($dropin_path, $desired_dropin);
    chmod($dropin_path, 0644);
    $changed["sshd_dropin"] = true;
}

$changed["changed"] = in_array(true, $changed, true);
echo json_encode($changed) . "\n";
