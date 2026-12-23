<?php

use OPNsense\Auth\User;
use OPNsense\Core\Config;

require_once("/usr/local/opnsense/mvc/script/load_phalcon.php");

$encoded = $argv[1] ?? "";
$payload = json_decode(base64_decode($encoded, true), true);
if (!is_array($payload)) {
    fwrite(STDERR, "invalid bootstrap payload\n");
    exit(2);
}

$name = (string)($payload["name"] ?? "iac");
$shell = (string)($payload["shell"] ?? "/bin/sh");
$descr = (string)($payload["descr"] ?? "Automation API user");
$public_key = trim((string)($payload["public_key"] ?? ""));
$force_api_key = filter_var($payload["force_api_key"] ?? false, FILTER_VALIDATE_BOOLEAN);

if ($name === "" || $public_key === "") {
    fwrite(STDERR, "name and public_key are required\n");
    exit(2);
}

$config = Config::getInstance();
$config->lock();

try {
    $mdl = new User();
    $user = $mdl->getUserByName($name);
    $changed = false;
    $created = false;

    if ($user === null) {
        $user = $mdl->user->add();
        $user->name = $name;
        $user->scope = "user";
        $user->disabled = "0";
        $user->shell = $shell;
        $user->descr = $descr;
        $user->authorizedkeys = $public_key;
        $user->priv = "page-all";
        $user->password = $mdl->generatePasswordHash(bin2hex(random_bytes(32)));
        $user->pwd_changed_at = (string)microtime(true);
        $created = true;
        $changed = true;
    } else {
        if ((string)$user->disabled !== "0") {
            $user->disabled = "0";
            $changed = true;
        }
        if ((string)$user->shell !== $shell) {
            $user->shell = $shell;
            $changed = true;
        }
        if ((string)$user->descr !== $descr) {
            $user->descr = $descr;
            $changed = true;
        }
        if (trim((string)$user->authorizedkeys) !== $public_key) {
            $user->authorizedkeys = $public_key;
            $changed = true;
        }
        $privileges = array_filter(explode(",", (string)$user->priv));
        if (!in_array("page-all", $privileges, true)) {
            $user->priv = implode(",", array_merge($privileges, ["page-all"]));
            $changed = true;
        }
    }

    $api_key = "";
    $api_secret = "";
    if ($created || $force_api_key) {
        if (!$created) {
            foreach ($user->apikeys->all() as $item) {
                if (!empty($item["key"])) {
                    $user->apikeys->del((string)$item["key"]);
                }
            }
        }
        $tmp = $user->apikeys->add();
        if (is_array($tmp) && !empty($tmp["key"]) && !empty($tmp["secret"])) {
            $api_key = (string)$tmp["key"];
            $api_secret = (string)$tmp["secret"];
            $changed = true;
        }
    }

    if ($changed) {
        $mdl->serializeToConfig(false, true);
        $config->save();
    }
    $config->unlock();
} catch (Throwable $error) {
    $config->unlock();
    fwrite(STDERR, $error->getMessage() . "\n");
    exit(1);
}

echo json_encode([
    "changed" => $changed,
    "created" => $created,
    "api_key" => $api_key,
    "api_secret" => $api_secret,
]) . "\n";
