<?php

require_once("/usr/local/opnsense/mvc/script/load_phalcon.php");

use OPNsense\Core\Config;
use OPNsense\AcmeClient\AcmeClient;

function acme_find_item($container, string $name)
{
    if ($container === null) {
        return null;
    }
    foreach ($container->iterateItems() as $item) {
        if ((string)$item->name === $name) {
            return $item;
        }
    }
    return null;
}

function acme_set_field($node, string $field, $value, bool &$changed): void
{
    $text = (string)$value;
    if ((string)$node->$field !== $text) {
        $node->$field = $text;
        $changed = true;
    }
}

function acme_fail(string $message, int $code = 2): void
{
    fwrite(STDERR, $message . "\n");
    exit($code);
}

function acme_clear_array($container, bool &$changed): void
{
    $uuids = [];
    foreach ($container->iterateItems() as $item) {
        $uuid = (string)$item->getAttribute("uuid");
        if ($uuid !== "") {
            $uuids[] = $uuid;
        }
    }
    foreach ($uuids as $uuid) {
        if ($container->del($uuid)) {
            $changed = true;
        }
    }
}

function acme_certificate_status($certificate): array
{
    if ($certificate === null) {
        return ["found" => false];
    }
    return [
        "found" => true,
        "uuid" => (string)$certificate->getAttribute("uuid"),
        "domain" => (string)$certificate->name,
        "enabled" => (string)$certificate->enabled,
        "status_code" => (string)$certificate->statusCode,
        "last_update" => (string)$certificate->lastUpdate,
        "cert_refid" => (string)$certificate->certRefId,
    ];
}

$raw = stream_get_contents(STDIN);
$payload = json_decode($raw, true);
if (!is_array($payload)) {
    acme_fail("invalid payload");
}
if (!class_exists('\OPNsense\AcmeClient\AcmeClient')) {
    acme_fail("os-acme-client plugin is not installed", 3);
}

$mode = (string)($payload["mode"] ?? "");
if ($mode === "cleanup") {
    $config = Config::getInstance();
    $config->lock();
    try {
        $mdl = new AcmeClient();
        $changed = false;
        acme_set_field($mdl->settings, "enabled", "0", $changed);
        acme_set_field($mdl->settings, "autoRenewal", "0", $changed);
        acme_clear_array($mdl->certificates->certificate, $changed);
        acme_clear_array($mdl->actions->action, $changed);
        acme_clear_array($mdl->validations->validation, $changed);
        acme_clear_array($mdl->accounts->account, $changed);
        if ($changed) {
            $mdl->serializeToConfig(false, true);
            $config->save();
        }
        $config->unlock();
        echo json_encode(["changed" => $changed]) . "\n";
        exit(0);
    } catch (Throwable $error) {
        $config->unlock();
        acme_fail($error->getMessage(), 4);
    }
}

if ($mode === "status") {
    $certificate_name = (string)($payload["certificate_name"] ?? "");
    if ($certificate_name === "") {
        acme_fail("certificate_name is required");
    }
    $mdl = new AcmeClient();
    $certificate = acme_find_item($mdl->certificates->certificate, $certificate_name);
    echo json_encode(acme_certificate_status($certificate)) . "\n";
    exit(0);
}

if (!in_array($mode, ["base", "certificate"], true)) {
    acme_fail("unsupported mode");
}

$config = Config::getInstance();
$config->lock();
try {
    $mdl = new AcmeClient();
    $changed = false;

    if ($mode === "base") {
        $settings = $mdl->settings;
        acme_set_field($settings, "enabled", "1", $changed);
        acme_set_field($settings, "autoRenewal", "1", $changed);

        $action = acme_find_item($mdl->actions->action, (string)$payload["action_name"]);
        $action_added = false;
        if ($action === null) {
            $action = $mdl->actions->action->Add();
            $action_added = true;
        }
        acme_set_field($action, "enabled", "1", $changed);
        acme_set_field($action, "name", (string)$payload["action_name"], $changed);
        acme_set_field($action, "description", "Restart captive portal after certificate renewal", $changed);
        acme_set_field($action, "type", "configd_generic", $changed);
        acme_set_field($action, "configd_generic_command", "captiveportal restart", $changed);
        if ($action_added) {
            $changed = true;
        }

        $account = acme_find_item($mdl->accounts->account, (string)$payload["account_name"]);
        $account_added = false;
        if ($account === null) {
            $account = $mdl->accounts->account->Add();
            $account_added = true;
        }
        acme_set_field($account, "enabled", "1", $changed);
        acme_set_field($account, "name", (string)$payload["account_name"], $changed);
        acme_set_field($account, "description", "Managed ACME account", $changed);
        acme_set_field($account, "email", (string)$payload["email"], $changed);
        acme_set_field($account, "ca", (string)$payload["ca"], $changed);
        if ($account_added) {
            $changed = true;
        }

        $validation = acme_find_item($mdl->validations->validation, (string)$payload["validation_name"]);
        $validation_added = false;
        if ($validation === null) {
            $validation = $mdl->validations->validation->Add();
            $validation_added = true;
        }
        acme_set_field($validation, "enabled", "1", $changed);
        acme_set_field($validation, "name", (string)$payload["validation_name"], $changed);
        acme_set_field($validation, "description", "Managed DNS-01 validation", $changed);
        acme_set_field($validation, "method", "dns01", $changed);
        acme_set_field($validation, "dns_service", (string)$payload["dns_provider"], $changed);
        acme_set_field($validation, "dns_sleep", (string)$payload["dns_sleep"], $changed);
        foreach (($payload["credential_fields"] ?? []) as $field => $value) {
            if (!is_string($field) || !preg_match('/^dns_[a-zA-Z0-9_]+$/', $field)) {
                continue;
            }
            acme_set_field($validation, $field, (string)$value, $changed);
        }
        if ($validation_added) {
            $changed = true;
        }
    } else {
        $cert_payload = $payload["certificate"] ?? null;
        if (!is_array($cert_payload)) {
            acme_fail("certificate mapping is required");
        }
        $domain = (string)($cert_payload["domain"] ?? "");
        if ($domain === "") {
            acme_fail("certificate domain is required");
        }
        $account = acme_find_item($mdl->accounts->account, (string)$payload["account_name"]);
        if ($account === null) {
            acme_fail("ACME account not found: " . (string)$payload["account_name"]);
        }
        $validation = acme_find_item($mdl->validations->validation, (string)$payload["validation_name"]);
        if ($validation === null) {
            acme_fail("ACME validation not found: " . (string)$payload["validation_name"]);
        }
        $action = acme_find_item($mdl->actions->action, (string)$payload["action_name"]);
        if ($action === null) {
            acme_fail("ACME action not found: " . (string)$payload["action_name"]);
        }
        $enabled = !empty($cert_payload["enabled"]);
        $certificate = acme_find_item($mdl->certificates->certificate, $domain);
        $certificate_added = false;
        if ($certificate === null) {
            $certificate = $mdl->certificates->certificate->Add();
            $certificate_added = true;
        }
        acme_set_field($certificate, "enabled", $enabled ? "1" : "0", $changed);
        acme_set_field($certificate, "name", $domain, $changed);
        acme_set_field($certificate, "description", "Managed ACME certificate " . $domain, $changed);
        acme_set_field($certificate, "altNames", (string)($cert_payload["alt_names"] ?? ""), $changed);
        acme_set_field($certificate, "account", (string)$account->getAttribute("uuid"), $changed);
        acme_set_field($certificate, "validationMethod", (string)$validation->getAttribute("uuid"), $changed);
        acme_set_field($certificate, "autoRenewal", $enabled ? "1" : "0", $changed);
        acme_set_field($certificate, "renewInterval", (string)$cert_payload["renew_interval"], $changed);
        acme_set_field($certificate, "keyLength", (string)$cert_payload["key_length"], $changed);
        acme_set_field($certificate, "ocsp", "0", $changed);
        acme_set_field($certificate, "profile", "", $changed);
        acme_set_field($certificate, "restartActions", !empty($cert_payload["restart_portal"]) ? (string)$action->getAttribute("uuid") : "", $changed);
        acme_set_field($certificate, "aliasmode", "none", $changed);
        acme_set_field($certificate, "domainalias", "", $changed);
        acme_set_field($certificate, "challengealias", "", $changed);
        if ($certificate_added) {
            $changed = true;
        }
        $result = acme_certificate_status($certificate);
        if ($changed) {
            $mdl->serializeToConfig(false, true);
            $config->save();
        }
        $config->unlock();
        echo json_encode(array_merge(["changed" => $changed], $result)) . "\n";
        exit(0);
    }

    if ($changed) {
        $mdl->serializeToConfig(false, true);
        $config->save();
    }
    $config->unlock();
    echo json_encode(["changed" => $changed]) . "\n";
} catch (Throwable $error) {
    $config->unlock();
    acme_fail($error->getMessage(), 4);
}
