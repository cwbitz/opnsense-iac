<?php

require_once("/usr/local/opnsense/mvc/script/load_phalcon.php");

$raw_payload = $argv[1] ?? "";
$payload = json_decode(base64_decode($raw_payload), true);
if (!is_array($payload)) {
    fwrite(STDERR, "invalid payload\n");
    exit(2);
}

$config = OPNsense\Core\Config::getInstance();
$config->lock();
$root = $config->object();
$want = !empty($payload["enabled"]);
$name = (string)$payload["name"];
$changed = false;
$found_index = null;
$found = null;

if (isset($root->system->authserver)) {
    foreach ($root->system->authserver as $index => $server) {
        if ((string)$server->name === $name) {
            $found_index = $index;
            $found = $server;
            break;
        }
    }
}

if (!$want) {
    if ($found_index !== null) {
        unset($root->system->authserver[$found_index]);
        $changed = true;
    }
} else {
    if ($found === null) {
        $found = $root->system->addChild("authserver");
        $changed = true;
    }
    $refid = isset($found->refid) && (string)$found->refid !== ""
        ? (string)$found->refid
        : (string)$payload["refid"];
    $fields = [
        "refid" => $refid,
        "type" => "voucher",
        "name" => $name,
        "simplePasswords" => !empty($payload["simple_passwords"]) ? "1" : "0",
        "usernameLength" => (string)$payload["username_length"],
        "passwordLength" => (string)$payload["password_length"],
    ];
    foreach ($fields as $key => $value) {
        $old = isset($found->$key) ? (string)$found->$key : null;
        if ($old !== $value) {
            $found->$key = $value;
            $changed = true;
        }
    }
}

if ($changed) {
    $config->save();
}
$config->unlock();
echo $changed ? "changed\n" : "unchanged\n";
