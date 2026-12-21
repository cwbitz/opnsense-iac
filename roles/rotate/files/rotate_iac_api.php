<?php

use OPNsense\Auth\User;
use OPNsense\Core\Config;

require_once("/usr/local/opnsense/mvc/script/load_phalcon.php");

$payload = json_decode(base64_decode($argv[1] ?? "", true), true);
if (!is_array($payload)) {
    fwrite(STDERR, "invalid rotate payload\n");
    exit(2);
}
$name = (string)($payload["name"] ?? "iac");
if ($name === "") {
    fwrite(STDERR, "name is required\n");
    exit(2);
}

$config = Config::getInstance();
$config->lock();
try {
    $mdl = new User();
    $user = $mdl->getUserByName($name);
    if ($user === null) {
        throw new RuntimeException("user not found: " . $name);
    }
    foreach ($user->apikeys->all() as $item) {
        if (!empty($item["key"])) {
            $user->apikeys->del((string)$item["key"]);
        }
    }
    $tmp = $user->apikeys->add();
    if (!is_array($tmp) || empty($tmp["key"]) || empty($tmp["secret"])) {
        throw new RuntimeException("API key generation failed");
    }
    $mdl->serializeToConfig(false, true);
    $config->save();
    $config->unlock();
} catch (Throwable $error) {
    $config->unlock();
    fwrite(STDERR, $error->getMessage() . "\n");
    exit(1);
}

echo json_encode([
    "rotated" => true,
    "api_key" => (string)$tmp["key"],
    "api_secret" => (string)$tmp["secret"],
]) . "\n";
