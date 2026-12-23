#!/bin/sh
# Read-only preflight to run on the OPNsense console before a cutover.
# It never reloads a service and never writes the configuration.
set -eu

echo "== firmware"
opnsense-version || true

echo "== interface assignments"
ifconfig -l

echo "== pf syntax (rendered ruleset)"
if [ -r /tmp/rules.debug ]; then
    pfctl -nf /tmp/rules.debug
else
    echo "WARN: /tmp/rules.debug is not readable; run this as root"
fi

echo "== unbound syntax"
if command -v unbound-checkconf >/dev/null 2>&1; then
    (cd /var/unbound && unbound-checkconf /var/unbound/unbound.conf)
fi

echo "== suricata syntax"
if command -v suricata >/dev/null 2>&1; then
    suricata -T -c /usr/local/etc/suricata/suricata.yaml
fi

echo "== plugin config check"
if command -v pluginctl >/dev/null 2>&1; then
    pluginctl -c || true
fi

echo "== service state"
for service in unbound dnsmasq ids captiveportal; do
    configctl "${service}" status 2>/dev/null || true
done
