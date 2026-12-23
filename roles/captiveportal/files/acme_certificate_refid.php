<?php

require_once("/usr/local/opnsense/mvc/script/load_phalcon.php");

$domain = $argv[1] ?? "";
$servername = $argv[2] ?? "";
$result = [
    "found" => false,
    "domain" => $domain,
    "alt_names" => [],
    "enabled" => "",
    "status_code" => "",
    "cert_refid" => "",
    "servername_allowed" => false,
];

function acme_portal_san_matches(string $hostname, array $names): bool
{
    $host = strtolower(rtrim($hostname, "."));
    foreach ($names as $raw) {
        $name = strtolower(rtrim((string)$raw, "."));
        if ($name === "") {
            continue;
        }
        if ($host === $name) {
            return true;
        }
        if (str_starts_with($name, "*.")) {
            $suffix = substr($name, 1);
            if (str_ends_with($host, $suffix)) {
                $prefix = substr($host, 0, -strlen($suffix));
                if ($prefix !== "" && !str_contains($prefix, ".")) {
                    return true;
                }
            }
        }
    }
    return false;
}

$root = \OPNsense\Core\Config::getInstance()->object();
if (isset($root->OPNsense->AcmeClient->certificates->certificate)) {
    foreach ($root->OPNsense->AcmeClient->certificates->certificate as $certificate) {
        if ((string)$certificate->name !== $domain) {
            continue;
        }
        $altNames = array_values(array_filter(array_map("trim", explode(",", (string)$certificate->altNames)), "strlen"));
        $names = array_merge([$domain], $altNames);
        $result["found"] = true;
        $result["alt_names"] = $altNames;
        $result["enabled"] = (string)$certificate->enabled;
        $result["status_code"] = (string)$certificate->statusCode;
        $result["cert_refid"] = (string)$certificate->certRefId;
        $result["servername_allowed"] = ($servername === "") || acme_portal_san_matches($servername, $names);
        break;
    }
}
echo json_encode($result) . "\n";
