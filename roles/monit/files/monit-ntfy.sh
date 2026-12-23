#!/bin/sh
set -eu

. /usr/local/etc/monit-ntfy.env

ntfy_url=$(printf '%s' "${MONIT_NTFY_URL_B64}" | /usr/bin/base64 -d)
ntfy_user=$(printf '%s' "${MONIT_NTFY_USER_B64}" | /usr/bin/base64 -d)
ntfy_password=$(printf '%s' "${MONIT_NTFY_PASSWORD_B64}" | /usr/bin/base64 -d)

service_name="${MONIT_SERVICE:-unknown}"
host_name="${MONIT_HOST:-$(hostname)}"
event="${MONIT_EVENT:-unknown}"
description="${MONIT_DESCRIPTION:-$service_name $event}"
title=$(printf '%s %s on %s' "$service_name" "$event" "$host_name" | tr '\r\n' '  ')
body=$(printf 'Service: %s\nHost: %s\nEvent: %s\nDate: %s\nDescription: %s\n' \
    "$service_name" "$host_name" "$event" "${MONIT_DATE:-}" "$description")

/usr/local/bin/curl -fsS --max-time 10 \
    -u "${ntfy_user}:${ntfy_password}" \
    -H "Title: ${title}" \
    -H "Priority: high" \
    -H "Tags: rotating_light" \
    --data-binary "$body" \
    "$ntfy_url" >/dev/null 2>&1 || true
