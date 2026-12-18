#!/usr/bin/env python3
import os
import shutil
import sys
import tempfile
from pathlib import Path

TEMPLATE = Path("/usr/local/opnsense/service/templates/OPNsense/Captiveportal/lighttpd-zone.conf")
MARKER = "http_fallback_host"


def fail(message: str) -> None:
    print(message, file=sys.stderr)
    raise SystemExit(1)


if not TEMPLATE.is_file():
    fail(f"missing template: {TEMPLATE}")

text = TEMPLATE.read_text(encoding="utf-8")
if MARKER in text:
    print("unchanged")
    raise SystemExit(0)

old_vars = """    {% if cp_zone_item.interface_hostaddr %}
        {% do cp_zone_item.update({'redirect_host_match':cp_zone_item.interface_hostaddr.replace('.','\\.') ~ ':' ~ (cp_zone_item.zoneid|int + 8000) }) %}
    {% endif %}
"""
new_vars = old_vars + """    {% if cp_zone_item.certificate|default("") != "" %}
        {% do cp_zone_item.update({'http_fallback_host': 'http://' ~ cp_zone_item.interface_hostaddr ~ ':' ~ (cp_zone_item.zoneid|int + 9000) ~ '/index.html', 'http_fallback_match': cp_zone_item.interface_hostaddr.replace('.','\\.') ~ ':' ~ (cp_zone_item.zoneid|int + 9000)}) %}
    {% else %}
        {% do cp_zone_item.update({'http_fallback_host': cp_zone_item.redirect_host, 'http_fallback_match': '(?!)'}) %}
    {% endif %}
"""
if old_vars not in text:
    fail("cant find redirect host matcher block in OPNsense template")
text = text.replace(old_vars, new_vars, 1)

old_global = '$HTTP["host"] !~ "(.*{{ cp_zone_item.redirect_host_match }}.*)" {'
new_global = '$HTTP["host"] !~ "(.*({{ cp_zone_item.redirect_host_match }}|{{ cp_zone_item.http_fallback_match }}).*)" {'
if old_global not in text:
    fail("cant find global redirect block in OPNsense template")
text = text.replace(old_global, new_global, 1)

old_v4 = """$SERVER["socket"] == ":{{ cp_zone_item.zoneid|int + 9000 }}" {
	$HTTP["host"] =~ "([^:/]+)" {
		url.redirect = ( "^(.*)$" => "{{ cp_zone_item.redirect_host }}?redirurl=%1$1")
	}
	ssl.engine = "disable"
}
"""
new_v4 = """$SERVER["socket"] == ":{{ cp_zone_item.zoneid|int + 9000 }}" {
	$HTTP["url"] !~ "^/api/captiveportal/access" {
		$HTTP["host"] !~ "(.*{{ cp_zone_item.http_fallback_match }}.*)" {
			$HTTP["host"] =~ "([^:/]+)" {
				url.redirect = ( "^(.*)$" => "{{ cp_zone_item.http_fallback_host }}?redirurl=%1$1")
			}
		}
	}
	ssl.engine = "disable"
}
"""
if old_v4 not in text:
    fail("cant find IPv4 HTTP portal socket block in OPNsense template")
text = text.replace(old_v4, new_v4, 1)

old_v6 = """$SERVER["socket"] == "[::]:{{ cp_zone_item.zoneid|int + 9000 }}" {
	$HTTP["host"] =~ "(\\[[^\\]]+\\]|[^:/]+)" {
		url.redirect = ( "^(.*)$" => "{{ cp_zone_item.redirect_host }}?redirurl=%1$1")
	}
	ssl.engine = "disable"
}
"""
new_v6 = """$SERVER["socket"] == "[::]:{{ cp_zone_item.zoneid|int + 9000 }}" {
	$HTTP["url"] !~ "^/api/captiveportal/access" {
		$HTTP["host"] !~ "(.*{{ cp_zone_item.http_fallback_match }}.*)" {
			$HTTP["host"] =~ "(\\[[^\\]]+\\]|[^:/]+)" {
				url.redirect = ( "^(.*)$" => "{{ cp_zone_item.http_fallback_host }}?redirurl=%1$1")
			}
		}
	}
	ssl.engine = "disable"
}
"""
if old_v6 not in text:
    fail("cant find IPv6 HTTP portal socket block in OPNsense template")
text = text.replace(old_v6, new_v6, 1)

backup = TEMPLATE.with_name(TEMPLATE.name + ".orig")
if not backup.exists():
    shutil.copy2(TEMPLATE, backup)

mode = TEMPLATE.stat().st_mode & 0o777
fd, tmp = tempfile.mkstemp(dir=str(TEMPLATE.parent), suffix=".tmp")
try:
    with os.fdopen(fd, "w", encoding="utf-8") as handle:
        handle.write(text)
    os.chmod(tmp, mode)
    os.replace(tmp, TEMPLATE)
except BaseException:
    if os.path.exists(tmp):
        os.unlink(tmp)
    raise

print("changed")
