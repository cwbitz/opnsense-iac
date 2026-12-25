"""Unit and integration tests for the addressing helpers and the plan validator."""

from __future__ import annotations

import copy
import json
import shutil
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "filter_plugins"))

import opnsense  # noqa: E402
import validate  # noqa: E402

EXAMPLE = ROOT / "inventory" / "host_vars" / "example" / "main.yml"
TEST_INVENTORY = ROOT / "inventory" / ".test-hosts.yml"
TEST_HOST_VARS = ROOT / "inventory" / "host_vars" / "test-example"
PLAN_FILE = ROOT / "tests" / ".plan.json"


class PlanTest(unittest.TestCase):
    """Resolve the example through Ansible, then validate the result."""

    @classmethod
    def setUpClass(cls) -> None:
        shutil.rmtree(TEST_HOST_VARS, ignore_errors=True)
        TEST_HOST_VARS.mkdir(parents=True)
        shutil.copyfile(EXAMPLE, TEST_HOST_VARS / "main.yml")
        TEST_INVENTORY.write_text(
            "---\nall:\n  hosts:\n    test-example:\n      ansible_host: 192.0.2.1\n",
            encoding="utf-8",
        )
        subprocess.run(
            [
                "ansible-playbook",
                "-i",
                str(TEST_INVENTORY),
                str(ROOT / "tests" / "render_plan.yml"),
            ],
            cwd=ROOT,
            check=True,
            capture_output=True,
            text=True,
        )
        cls.plan = json.loads(PLAN_FILE.read_text(encoding="utf-8"))

    @classmethod
    def tearDownClass(cls) -> None:
        shutil.rmtree(TEST_HOST_VARS, ignore_errors=True)
        TEST_INVENTORY.unlink(missing_ok=True)
        PLAN_FILE.unlink(missing_ok=True)

    def validate(self, plan: dict) -> list[str]:
        return validate.validate_plan(
            network=plan["network"],
            dnsmasq=plan["dnsmasq"],
            firewall=plan["firewall"],
            shaper=plan["shaper"],
            unbound=plan["unbound"],
            mdns_repeater=plan["mdns_repeater"],
            captiveportal=plan["captiveportal"],
            suricata=plan["suricata"],
            flow=plan["flow"],
            ntopng=plan["ntopng"],
            node_exporter=plan["node_exporter"],
            monit=plan["monit"],
            syslog=plan["syslog"],
            system=plan["system"],
            lobby=plan["lobby"],
            theme=plan.get("theme"),
            acme=plan["acme"],
            netbird=plan["netbird"],
        )

    def test_example_plan_is_valid(self) -> None:
        self.assertEqual(self.validate(self.plan), [])

    def test_raw_xml_booleans_accept_zero_and_one(self) -> None:
        plan = copy.deepcopy(self.plan)
        plan["dnsmasq"]["enable"] = 1
        plan["dnsmasq"]["dhcp"]["fqdn"] = 1
        plan["unbound"]["general"]["enable"] = 1
        plan["unbound"]["general"]["noregrecords"] = 1
        plan["unbound"]["hosts"]["host"][0]["addptr"] = 0
        plan["firewall"]["enable"] = 1
        plan["shaper"]["enable"] = 0
        plan["suricata"]["general"]["enable"] = 0
        plan["flow"]["enable"] = 0
        plan["ntopng"]["general"]["enable"] = 0
        plan["node_exporter"]["enable"] = 0
        plan["monit"]["general"]["enable"] = 1
        plan["syslog"]["general"]["enable"] = 1
        plan["system"]["prefer_ipv4"] = 1
        plan["system"]["ssh"]["enable"] = 1
        plan["system"]["webgui"]["disablehttpredirect"] = 0
        plan["captiveportal"]["zones"]["zone"][0]["enable"] = 0
        plan["acme"]["settings"]["enable"] = 0
        plan["netbird"]["settings"]["general"]["enable"] = 1
        self.assertEqual(self.validate(plan), [])

    def test_unbound_hosts_use_xml_field_names(self) -> None:
        wildcard = self.plan["unbound"]["hosts"]["host"][0]
        self.assertEqual(wildcard["hostname"], "*")
        self.assertEqual(wildcard["domain"], "router.example.com")
        self.assertEqual(wildcard["rr"], "A")
        self.assertEqual(wildcard["server"], "192.0.2.1")
        self.assertFalse(wildcard["addptr"])
        self.assertTrue(all("record_type" not in host and "value" not in host for host in self.plan["unbound"]["hosts"]["host"]))

    def test_rendered_rules_have_interfaces(self) -> None:
        rendered = self.plan["firewall_rules_rendered"]
        netbird_enable = bool(self.plan["netbird"]["settings"]["general"]["enable"])
        active_rules = [
            rule
            for rule in self.plan["firewall"]["rules"]
            if "gate" not in rule or (rule["gate"] == "netbird" and netbird_enable)
        ]
        self.assertEqual(len(rendered), len(active_rules))
        for rule in rendered:
            self.assertTrue(rule["interface"], rule["description"])
        by_name = {rule["description"]: rule for rule in rendered}
        self.assertEqual(by_name["KID-to-WAN-TCP-UDP"]["interface"], ["opt1"])
        self.assertEqual(by_name["WAN-Allow-ICMP"]["interface"], ["wan"])
        self.assertNotIn("WAN-Allow-NetBird", by_name)
        self.assertNotIn("gate", by_name["WAN-Allow-ICMP"])

    def test_gated_netbird_rules_and_nat_are_inactive_when_disabled(self) -> None:
        self.assertFalse(self.plan["netbird"]["settings"]["general"]["enable"])
        self.assertEqual(self.plan["firewall_expected_rule_count"], 7)
        self.assertNotIn(
            "NAT-NetBird",
            [rule["description"] for rule in self.plan["firewall_outbound_nat"]],
        )

    def test_disabled_netbird_drops_forwarder_and_overlay_exclusion(self) -> None:
        self.assertEqual(
            [dot["domain"] for dot in self.plan["unbound_domain_forwarders"]],
            [],
        )
        self.assertNotIn(
            "198.51.100.0/24",
            self.plan["network_xproxy_policy_exclude_networks"],
        )

    def test_rule_count_matches(self) -> None:
        self.assertEqual(
            len(self.plan["firewall"]["rules"]),
            self.plan["firewall"]["checks"]["expected_rule_count"],
        )

    def test_duplicate_rule_description_is_rejected(self) -> None:
        plan = copy.deepcopy(self.plan)
        plan["firewall"]["rules"][1]["description"] = plan["firewall"]["rules"][0]["description"]
        self.assertTrue(any("unique" in error for error in self.validate(plan)))

    def test_unknown_alias_is_rejected(self) -> None:
        plan = copy.deepcopy(self.plan)
        plan["firewall"]["rules"][0]["source_net"] = "NO_SUCH_ALIAS"
        self.assertTrue(any("unknown alias" in error for error in self.validate(plan)))

    def test_range_outside_subnet_is_rejected(self) -> None:
        plan = copy.deepcopy(self.plan)
        plan["dnsmasq"]["dhcp_ranges"][0]["end_addr"] = "198.51.100.60"
        self.assertTrue(any("outside the VLAN subnet" in error for error in self.validate(plan)))

    def test_reservation_domain_must_match_vlan(self) -> None:
        plan = copy.deepcopy(self.plan)
        plan["dnsmasq"]["hosts"][0]["ip"] = ["198.51.100.30"]
        self.assertTrue(any("expected kid.internal" in error for error in self.validate(plan)))

    def test_dnsmasq_dhcp_options_are_declared(self) -> None:
        options = self.plan["dnsmasq"]["dhcp_options"]
        self.assertEqual(len(options), 1)
        self.assertEqual(options[0]["option"], 119)
        self.assertEqual(
            options[0]["value"],
            "lan.internal,kid.internal,guest.internal",
        )

    def test_invalid_dnsmasq_dhcp_option_is_rejected(self) -> None:
        plan = copy.deepcopy(self.plan)
        plan["dnsmasq"]["dhcp_options"][0]["option"] = 119
        plan["dnsmasq"]["dhcp_options"][0]["value"] = "not a domain"
        self.assertTrue(any("comma-separated domain list" in error for error in self.validate(plan)))
        plan = copy.deepcopy(self.plan)
        plan["dnsmasq"]["dhcp_options"][0]["unknown"] = True
        self.assertTrue(any("unknown keys" in error for error in self.validate(plan)))

    def test_dnsmasq_forward_zones_cover_internal_and_reverse_zones(self) -> None:
        self.assertEqual(
            self.plan["dnsmasq_forward_zones"],
            [
                "internal",
                "2.0.192.in-addr.arpa",
                "100.51.198.in-addr.arpa",
                "113.0.203.in-addr.arpa",
            ],
        )

    def test_unbound_local_zone_type_must_allow_forwarding(self) -> None:
        plan = copy.deepcopy(self.plan)
        plan["unbound"]["general"]["local_zone_type"] = "static"
        self.assertTrue(any("must be transparent" in error for error in self.validate(plan)))

    def test_unbound_private_domains_accept_domains_only(self) -> None:
        plan = copy.deepcopy(self.plan)
        plan["unbound"]["advanced"]["privatedomain"] = ["codez.example.org"]
        self.assertEqual(self.validate(plan), [])
        plan["unbound"]["advanced"]["privatedomain"] = ["not a domain"]
        self.assertTrue(any("privatedomain" in error for error in self.validate(plan)))

    def test_unbound_dhcp_registration_must_be_off(self) -> None:
        plan = copy.deepcopy(self.plan)
        plan["unbound"]["general"]["regdhcp"] = True
        self.assertTrue(any("services.unbound.general.regdhcp" in error for error in self.validate(plan)))

    def test_wrong_expected_count_is_rejected(self) -> None:
        plan = copy.deepcopy(self.plan)
        plan["firewall"]["checks"]["expected_rule_count"] = 1
        self.assertTrue(any("expected_rule_count" in error for error in self.validate(plan)))

    def test_guest_local_block_must_reject(self) -> None:
        plan = copy.deepcopy(self.plan)
        plan["firewall"]["rules"].append(
            {
                "description": "BLOCK-GUEST-to-LOCAL",
                "interface": ["guest"],
                "action": "block",
                "source_net": "GUEST_net",
                "destination_net": "LOCAL_nets",
            }
        )
        plan["firewall"]["checks"]["expected_rule_count"] += 1
        self.assertTrue(any("must be reject" in error for error in self.validate(plan)))
        plan["firewall"]["rules"][-1]["action"] = "reject"
        self.assertEqual(self.validate(plan), [])

    def test_invalid_system_prefer_ipv4_is_rejected(self) -> None:
        plan = copy.deepcopy(self.plan)
        plan["system"]["prefer_ipv4"] = "yes"
        self.assertTrue(any("system.prefer_ipv4" in error for error in self.validate(plan)))

    def test_invalid_system_ssh_enabled_is_rejected(self) -> None:
        plan = copy.deepcopy(self.plan)
        plan["system"]["ssh"]["enable"] = "yes"
        self.assertTrue(any("system.ssh.enable" in error for error in self.validate(plan)))

    def test_invalid_system_webgui_protocol_is_rejected(self) -> None:
        plan = copy.deepcopy(self.plan)
        plan["system"]["webgui"]["protocol"] = "ftp"
        self.assertTrue(any("system.webgui.protocol" in error for error in self.validate(plan)))

    def test_invalid_system_webgui_redirect_is_rejected(self) -> None:
        plan = copy.deepcopy(self.plan)
        plan["system"]["webgui"]["disablehttpredirect"] = "no"
        self.assertTrue(any("system.webgui.disablehttpredirect" in error for error in self.validate(plan)))

    def test_ipv6_interface_requires_unique_track6_prefix_id(self) -> None:
        plan = copy.deepcopy(self.plan)
        del plan["network"]["interfaces"]["lan"]["track6_prefix_id"]
        self.assertTrue(any("track6_prefix_id" in error for error in self.validate(plan)))
        plan = copy.deepcopy(self.plan)
        plan["network"]["interfaces"]["kid"]["track6_prefix_id"] = plan["network"]["interfaces"]["lan"]["track6_prefix_id"]
        self.assertTrue(any("track6_prefix_id values must be unique" in error for error in self.validate(plan)))
        plan = copy.deepcopy(self.plan)
        plan["network"]["interfaces"]["lan"]["track6_prefix_id"] = -1
        self.assertTrue(any("track6_prefix_id" in error for error in self.validate(plan)))

    def test_dhcp_allow_rules_must_not_target_self(self) -> None:
        plan = copy.deepcopy(self.plan)
        rule = next(r for r in plan["firewall"]["rules"] if r["description"] == "GUEST-Allow-DHCP")
        rule["destination_net"] = "(self)"
        self.assertTrue(any("GUEST-Allow-DHCP must be any" in error for error in self.validate(plan)))

    def test_guest_ipv6_block_must_reject(self) -> None:
        plan = copy.deepcopy(self.plan)
        plan["firewall"]["rules"].append(
            {
                "description": "GUEST-Block-IPv6",
                "interface": ["guest"],
                "ipprotocol": "inet6",
                "source_net": "GUEST_net",
                "destination_net": "any",
                "action": "block",
            }
        )
        plan["firewall"]["checks"]["expected_rule_count"] += 1
        self.assertTrue(any("must be reject" in error for error in self.validate(plan)))
        plan["firewall"]["rules"][-1]["action"] = "reject"
        self.assertTrue(any("must be any to cover the guest interface" in error for error in self.validate(plan)))
        del plan["firewall"]["rules"][-1]["source_net"]
        self.assertEqual(self.validate(plan), [])

    def test_missing_required_description_is_rejected(self) -> None:
        plan = copy.deepcopy(self.plan)
        plan["firewall"]["checks"]["required_descriptions"].append("MISSING-RULE")
        self.assertTrue(any("missing MISSING-RULE" in error for error in self.validate(plan)))

    def test_invalid_dns_host_address_is_rejected(self) -> None:
        plan = copy.deepcopy(self.plan)
        plan["unbound"]["hosts"]["host"][0]["server"] = "not-an-ip"
        self.assertTrue(any("services.unbound.hosts.host[0].server" in error for error in self.validate(plan)))

    def test_invalid_unbound_host_key_is_rejected(self) -> None:
        plan = copy.deepcopy(self.plan)
        plan["unbound"]["hosts"]["host"][0]["address"] = "192.0.2.1"
        self.assertTrue(any("services.unbound.hosts.host[0]: unknown keys" in error for error in self.validate(plan)))

    def test_invalid_dnsbl_policy_and_nxdomain_address_are_rejected(self) -> None:
        plan = copy.deepcopy(self.plan)
        plan["unbound"]["dnsbl"]["blocklist"][0]["address"] = "not-an-ip"
        self.assertTrue(any("services.unbound.dnsbl.blocklist[0].address" in error for error in self.validate(plan)))
        plan = copy.deepcopy(self.plan)
        plan["unbound"]["dnsbl"]["blocklist"][0]["nxdomain_address"] = "0.0.0.0"
        self.assertTrue(any("unknown keys" in error for error in self.validate(plan)))

    def test_invalid_dns_forward_port_is_rejected(self) -> None:
        plan = copy.deepcopy(self.plan)
        plan["unbound"]["dots"]["dot"][0]["port"] = 0
        self.assertTrue(any("services.unbound.dots.dot[0].port" in error for error in self.validate(plan)))

    def test_unbound_proxy_forwarder_falls_back_by_default(self) -> None:
        dots = self.plan["unbound"]["dots"]["dot"]
        catchall = next(dot for dot in dots if dot["domain"] == "")
        self.assertTrue(catchall["forward_first"])
        plan = copy.deepcopy(self.plan)
        next(dot for dot in plan["unbound"]["dots"]["dot"] if dot["domain"] == "")["forward_first"] = "yes"
        self.assertTrue(any("services.unbound.dots.dot[0].forward_first" in error for error in self.validate(plan)))

    def test_xproxy_gateway_group_fields_are_validated(self) -> None:
        plan = copy.deepcopy(self.plan)
        plan["network"]["xproxy"]["gateway"]["group"] = plan["network"]["xproxy"]["gateway"]["name"]
        self.assertTrue(any("gateway and group names must be unique" in error for error in self.validate(plan)))
        plan = copy.deepcopy(self.plan)
        plan["network"]["xproxy"]["gateway"]["backup"] = "bad name!"
        self.assertTrue(any("interfaces.xproxy.gateway.backup" in error for error in self.validate(plan)))
        plan = copy.deepcopy(self.plan)
        plan["network"]["xproxy"]["gateway"]["unexpected"] = "X"
        self.assertTrue(any("interfaces.xproxy.gateway: unknown keys" in error for error in self.validate(plan)))

    def test_invalid_wan_mtu_and_mss_are_rejected(self) -> None:
        plan = copy.deepcopy(self.plan)
        plan["network"]["wan"]["mtu"] = 500
        self.assertTrue(any("interfaces.wan.mtu" in error for error in self.validate(plan)))
        plan = copy.deepcopy(self.plan)
        plan["network"]["wan"]["mss"] = plan["network"]["wan"]["mtu"]
        self.assertTrue(any("interfaces.wan.mss" in error for error in self.validate(plan)))
        plan = copy.deepcopy(self.plan)
        plan["network"]["wan"]["pd_len"] = 40
        self.assertTrue(any("interfaces.wan.pd_len" in error for error in self.validate(plan)))
        plan = copy.deepcopy(self.plan)
        plan["network"]["wan"]["pd_len"] = "60"
        self.assertTrue(any("interfaces.wan.pd_len" in error for error in self.validate(plan)))

    def test_invalid_system_dns_server_is_rejected(self) -> None:
        plan = copy.deepcopy(self.plan)
        plan["system"]["dnsserver"] = ["not-an-ip"]
        self.assertTrue(any("system.dnsserver" in error for error in self.validate(plan)))

    def test_invalid_dns_cron_fields_are_rejected(self) -> None:
        plan = copy.deepcopy(self.plan)
        plan["unbound"]["cron"]["minutes"] = "60"
        self.assertTrue(any("services.unbound.cron.minutes" in error for error in self.validate(plan)))
        plan = copy.deepcopy(self.plan)
        plan["unbound"]["cron"]["restart"]["minutes"] = "99"
        self.assertTrue(any("services.unbound.cron.restart.minutes" in error for error in self.validate(plan)))
        plan = copy.deepcopy(self.plan)
        plan["unbound"]["cron"]["hours"] = "24"
        self.assertTrue(any("services.unbound.cron.hours" in error for error in self.validate(plan)))

    def test_invalid_ntopng_retention_days_is_rejected(self) -> None:
        plan = copy.deepcopy(self.plan)
        plan["ntopng"]["general"]["enable"] = True
        plan["ntopng"]["retention_days"] = 0
        self.assertTrue(any("services.ntopng.retention_days" in error for error in self.validate(plan)))

    def test_invalid_ntopng_geoip_url_is_rejected(self) -> None:
        plan = copy.deepcopy(self.plan)
        plan["ntopng"]["geoip"] = "ftp://example.com/geoip"
        self.assertTrue(any("services.ntopng.geoip" in error for error in self.validate(plan)))

    def test_netbird_settings_use_raw_xml_names(self) -> None:
        plan = copy.deepcopy(self.plan)
        plan["netbird"]["settings"]["general"]["enable"] = True
        self.assertEqual(self.validate(plan), [])
        plan = copy.deepcopy(self.plan)
        plan["netbird"]["settings"]["general"]["enable"] = "yes"
        self.assertTrue(any("vpn.netbird.settings.general.enable" in error for error in self.validate(plan)))
        plan = copy.deepcopy(self.plan)
        plan["netbird"]["settings"]["general"]["wireguardPort"] = 0
        self.assertTrue(any("vpn.netbird.settings.general.wireguardPort" in error for error in self.validate(plan)))
        plan = copy.deepcopy(self.plan)
        plan["netbird"]["settings"]["firewall"]["trafficHandling"] = "opnsense"
        self.assertTrue(any("vpn.netbird.settings.firewall: unknown keys" in error for error in self.validate(plan)))
        plan = copy.deepcopy(self.plan)
        plan["netbird"]["authentication"]["setupKey"] = "secret"
        self.assertTrue(any("vpn.netbird.authentication: unknown keys" in error for error in self.validate(plan)))
        plan = copy.deepcopy(self.plan)
        plan["netbird"]["authentication"]["managementUrl"] = "not-a-url"
        self.assertTrue(any("vpn.netbird.authentication.managementUrl" in error for error in self.validate(plan)))
        plan = copy.deepcopy(self.plan)
        plan["netbird"]["overlay_network"] = "not-a-cidr"
        self.assertTrue(any("vpn.netbird.overlay_network" in error for error in self.validate(plan)))
        plan = copy.deepcopy(self.plan)
        plan["firewall"]["rules"][1]["gate"] = "unknown"
        self.assertTrue(any("firewall.rules[1].gate" in error for error in self.validate(plan)))
        plan = copy.deepcopy(self.plan)
        plan["firewall"]["nat"]["outbound"][-1]["gate"] = "unknown"
        self.assertTrue(any("firewall.nat.outbound" in error and ".gate" in error for error in self.validate(plan)))

    def test_invalid_firewall_geoip_url_is_rejected(self) -> None:
        plan = copy.deepcopy(self.plan)
        plan["firewall"]["geoip"]["url"] = "not-a-url"
        self.assertTrue(any("firewall.geoip.url" in error for error in self.validate(plan)))

    def test_unknown_sources6_vlan_is_rejected(self) -> None:
        plan = copy.deepcopy(self.plan)
        plan["network"]["xproxy"]["policy_routing"]["sources6"].append("no-such-vlan")
        self.assertTrue(any("sources6: unknown VLAN" in error for error in self.validate(plan)))

    def test_local_v6nets_is_a_known_alias(self) -> None:
        plan = copy.deepcopy(self.plan)
        plan["firewall"]["rules"].append(
            {
                "description": "TEST-LOCAL-v6",
                "interface": ["lan"],
                "ipprotocol": "inet6",
                "destination_net": "LOCAL_v6nets",
            }
        )
        plan["firewall"]["checks"]["expected_rule_count"] += 1
        errors = [error for error in self.validate(plan) if "unknown alias" in error]
        self.assertEqual(errors, [])

    def test_invalid_system_language_is_rejected(self) -> None:
        plan = copy.deepcopy(self.plan)
        plan["system"]["language"] = "english"
        self.assertTrue(any("system.language" in error for error in self.validate(plan)))

    def test_invalid_session_timeout_is_rejected(self) -> None:
        plan = copy.deepcopy(self.plan)
        plan["system"]["webgui"]["session_timeout"] = 0
        self.assertTrue(any("session_timeout" in error for error in self.validate(plan)))

    def test_invalid_ids_log_payload_is_rejected(self) -> None:
        plan = copy.deepcopy(self.plan)
        plan["suricata"]["general"]["LogPayload"] = "yes"
        self.assertTrue(any("services.suricata.general.LogPayload" in error for error in self.validate(plan)))

    def test_invalid_ids_divert_listeners_is_rejected(self) -> None:
        plan = copy.deepcopy(self.plan)
        plan["suricata"]["general"]["divert_listeners"] = 0
        self.assertTrue(any("services.suricata.general.divert_listeners" in error for error in self.validate(plan)))

    def test_unknown_etpro_telemetry_key_is_rejected(self) -> None:
        plan = copy.deepcopy(self.plan)
        plan["suricata"]["rulesets"]["etpro_telemetry"]["unexpected"] = True
        self.assertTrue(any("services.suricata.rulesets.etpro_telemetry" in error for error in self.validate(plan)))

    def test_unknown_ruleset_key_is_rejected(self) -> None:
        plan = copy.deepcopy(self.plan)
        plan["suricata"]["rulesets"]["unexpected"] = True
        self.assertTrue(any("services.suricata.rulesets: unknown keys" in error for error in self.validate(plan)))

    def test_et_pro_with_et_open_is_rejected(self) -> None:
        plan = copy.deepcopy(self.plan)
        plan["suricata"]["rulesets"]["et_pro"]["enable"] = True
        self.assertTrue(any("services.suricata.rulesets.et_pro" in error for error in self.validate(plan)))

    def test_et_pro_with_telemetry_is_rejected(self) -> None:
        plan = copy.deepcopy(self.plan)
        plan["suricata"]["rulesets"]["et_pro"]["enable"] = True
        plan["suricata"]["rulesets"]["etpro_telemetry"]["enable"] = True
        self.assertTrue(any("services.suricata.rulesets.et_pro" in error for error in self.validate(plan)))

    def test_et_open_with_telemetry_is_rejected_as_duplicate(self) -> None:
        plan = copy.deepcopy(self.plan)
        plan["suricata"]["rulesets"]["et_open"]["enable"] = True
        plan["suricata"]["rulesets"]["snort_vrt"]["enable"] = True
        plan["suricata"]["rulesets"]["etpro_telemetry"]["enable"] = True
        self.assertTrue(
            any(
                "duplicate SIDs" in error and "etpro_telemetry" in error
                for error in self.validate(plan)
            )
        )

    def test_et_open_with_snort_vrt_is_valid(self) -> None:
        plan = copy.deepcopy(self.plan)
        plan["suricata"]["rulesets"]["et_open"]["enable"] = True
        plan["suricata"]["rulesets"]["snort_vrt"]["enable"] = True
        plan["suricata"]["rulesets"]["etpro_telemetry"]["enable"] = False
        self.assertEqual(self.validate(plan), [])

    def test_telemetry_with_snort_vrt_is_valid(self) -> None:
        plan = copy.deepcopy(self.plan)
        plan["suricata"]["rulesets"]["et_open"]["enable"] = False
        plan["suricata"]["rulesets"]["snort_vrt"]["enable"] = True
        plan["suricata"]["rulesets"]["etpro_telemetry"]["enable"] = True
        self.assertEqual(self.validate(plan), [])

    def test_invalid_etpro_disabled_ruleset_is_rejected(self) -> None:
        plan = copy.deepcopy(self.plan)
        plan["suricata"]["rulesets"]["etpro_telemetry"]["disabled_rulesets"] = ["../bad"]
        self.assertTrue(any("disabled_rulesets" in error for error in self.validate(plan)))

    def test_disabled_rulesets_are_valid_for_every_source(self) -> None:
        plan = copy.deepcopy(self.plan)
        plan["suricata"]["rulesets"]["et_open"]["disabled_rulesets"] = ["et_open.emerging-info.rules"]
        plan["suricata"]["rulesets"]["snort_vrt"]["disabled_rulesets"] = ["snort_vrt.web-attacks.rules"]
        plan["suricata"]["rulesets"]["et_pro"]["disabled_rulesets"] = ["et_pro.exploit.rules"]
        plan["suricata"]["rulesets"]["etpro_telemetry"]["disabled_rulesets"] = ["emerging-info.rules"]
        self.assertFalse(any("disabled_rulesets" in error for error in self.validate(plan)))

    def test_unknown_vnstat_interface_is_rejected(self) -> None:
        plan = copy.deepcopy(self.plan)
        plan["flow"]["vnstat"]["interface"] = ["no-such-vlan"]
        self.assertTrue(any("services.vnstat.interface" in error for error in self.validate(plan)))

    def test_invalid_vnstat_month_rotate_is_rejected(self) -> None:
        plan = copy.deepcopy(self.plan)
        plan["flow"]["vnstat"]["month_rotate"] = 29
        self.assertTrue(any("services.vnstat.month_rotate" in error for error in self.validate(plan)))

    def test_netflow_pppoe_wan_is_rejected(self) -> None:
        plan = copy.deepcopy(self.plan)
        plan["flow"]["netflow"]["capture"]["interfaces"] = ["wan"]
        self.assertTrue(
            any(
                "reporting.netflow.capture.interfaces" in error and "PPPoE" in error
                for error in self.validate(plan)
            )
        )

    def test_invalid_monit_threshold_is_rejected(self) -> None:
        plan = copy.deepcopy(self.plan)
        plan["monit"]["thresholds"]["cpu_percent"] = 101
        self.assertTrue(any("services.monit.thresholds.cpu_percent" in error for error in self.validate(plan)))

    def test_invalid_portal_voucher_length_is_rejected(self) -> None:
        plan = copy.deepcopy(self.plan)
        plan["captiveportal"]["voucher"]["usernameLength"] = 0
        self.assertTrue(any("services.captiveportal.voucher.usernameLength" in error for error in self.validate(plan)))

    def test_invalid_portal_voucher_password_length_is_rejected(self) -> None:
        plan = copy.deepcopy(self.plan)
        plan["captiveportal"]["voucher"]["passwordLength"] = -1
        self.assertTrue(any("services.captiveportal.voucher.passwordLength" in error for error in self.validate(plan)))

    def test_local_auth_enforce_group_is_rejected_with_vouchers(self) -> None:
        plan = copy.deepcopy(self.plan)
        plan["captiveportal"]["local_auth"]["enable"] = True
        plan["captiveportal"]["local_auth"]["authEnforceGroup"] = "portal-users"
        self.assertTrue(any("services.captiveportal.local_auth.authEnforceGroup" in error for error in self.validate(plan)))

    def test_local_auth_invalid_group_is_rejected(self) -> None:
        plan = copy.deepcopy(self.plan)
        plan["captiveportal"]["local_auth"]["authEnforceGroup"] = "bad group!"
        self.assertTrue(any("services.captiveportal.local_auth.authEnforceGroup" in error for error in self.validate(plan)))

    def enable_acme_portal(self, plan: dict) -> None:
        plan["acme"]["settings"]["enable"] = True
        plan["acme"]["certificates"]["certificate"] = [
            {
                "enable": True,
                "name": "services.captiveportal.example.com",
                "altNames": [],
                "account": "opnsense-iac",
                "validationMethod": "acme-dns01",
                "keyLength": "key_ec256",
                "renewInterval": 60,
                "autoRenewal": True,
            }
        ]
        plan["captiveportal"]["zones"]["zone"][0]["certificate"] = "services.captiveportal.example.com"
        plan["captiveportal"]["zones"]["zone"][0]["servername"] = "services.captiveportal.example.com"

    def test_acme_valid_enabled_configuration(self) -> None:
        plan = copy.deepcopy(self.plan)
        self.enable_acme_portal(plan)
        plan["acme"]["certificates"]["certificate"][0]["altNames"] = ["*.portal.example.com"]
        self.assertEqual(self.validate(plan), [])

    def test_acme_enabled_requires_an_enabled_certificate(self) -> None:
        plan = copy.deepcopy(self.plan)
        plan["acme"]["settings"]["enable"] = True
        self.assertTrue(any("services.acme.certificates.certificate" in error for error in self.validate(plan)))

    def test_acme_certificate_requires_domain(self) -> None:
        plan = copy.deepcopy(self.plan)
        self.enable_acme_portal(plan)
        plan["acme"]["certificates"]["certificate"][0]["name"] = ""
        self.assertTrue(any("certificate[0].name" in error for error in self.validate(plan)))

    def test_acme_invalid_certificate_key_is_rejected(self) -> None:
        plan = copy.deepcopy(self.plan)
        self.enable_acme_portal(plan)
        plan["acme"]["certificates"]["certificate"][0]["name"] = "Bad Name"
        self.assertTrue(any("certificate[0].name" in error for error in self.validate(plan)))

    def test_acme_certificate_unknown_key_is_rejected(self) -> None:
        plan = copy.deepcopy(self.plan)
        self.enable_acme_portal(plan)
        plan["acme"]["certificates"]["certificate"][0]["unexpected"] = True
        self.assertTrue(any("unknown keys" in error for error in self.validate(plan)))

    def test_acme_invalid_domain_is_rejected(self) -> None:
        plan = copy.deepcopy(self.plan)
        self.enable_acme_portal(plan)
        plan["acme"]["certificates"]["certificate"][0]["name"] = "not a domain"
        self.assertTrue(any("certificate[0].name" in error for error in self.validate(plan)))

    def test_acme_invalid_alt_name_is_rejected(self) -> None:
        plan = copy.deepcopy(self.plan)
        self.enable_acme_portal(plan)
        plan["acme"]["certificates"]["certificate"][0]["altNames"] = ["bad name"]
        self.assertTrue(any("altNames[0]" in error for error in self.validate(plan)))

    def test_acme_invalid_key_length_is_rejected(self) -> None:
        plan = copy.deepcopy(self.plan)
        self.enable_acme_portal(plan)
        plan["acme"]["certificates"]["certificate"][0]["keyLength"] = "key_1024"
        self.assertTrue(any("keyLength" in error for error in self.validate(plan)))

    def test_acme_invalid_renew_interval_is_rejected(self) -> None:
        plan = copy.deepcopy(self.plan)
        self.enable_acme_portal(plan)
        plan["acme"]["certificates"]["certificate"][0]["renewInterval"] = 0
        self.assertTrue(any("renewInterval" in error for error in self.validate(plan)))

    def test_acme_duplicate_enabled_domains_are_rejected(self) -> None:
        plan = copy.deepcopy(self.plan)
        self.enable_acme_portal(plan)
        duplicate = copy.deepcopy(plan["acme"]["certificates"]["certificate"][0])
        plan["acme"]["certificates"]["certificate"].append(duplicate)
        self.assertTrue(any("domains must be unique" in error for error in self.validate(plan)))

    def test_acme_invalid_dns_provider_is_rejected(self) -> None:
        plan = copy.deepcopy(self.plan)
        self.enable_acme_portal(plan)
        plan["acme"]["validations"]["validation"][0]["dns_service"] = "cloudflare"
        self.assertTrue(any("services.acme.validations.validation[0].dns_service" in error for error in self.validate(plan)))

    def test_acme_invalid_dns_sleep_is_rejected(self) -> None:
        plan = copy.deepcopy(self.plan)
        self.enable_acme_portal(plan)
        plan["acme"]["validations"]["validation"][0]["dns_sleep"] = 90000
        self.assertTrue(any("services.acme.validations.validation[0].dns_sleep" in error for error in self.validate(plan)))

    def test_portal_acme_certificate_unknown_is_rejected(self) -> None:
        plan = copy.deepcopy(self.plan)
        self.enable_acme_portal(plan)
        plan["captiveportal"]["zones"]["zone"][0]["certificate"] = "missing"
        self.assertTrue(any("unknown ACME certificate" in error for error in self.validate(plan)))

    def test_portal_zone_unknown_key_is_rejected(self) -> None:
        plan = copy.deepcopy(self.plan)
        plan["captiveportal"]["zones"]["zone"][0]["unexpected"] = "6b1cd41238ad4"
        self.assertTrue(any("services.captiveportal.zones.zone[0]: unknown keys" in error for error in self.validate(plan)))

    def test_portal_acme_certificate_requires_acme_enabled(self) -> None:
        plan = copy.deepcopy(self.plan)
        self.enable_acme_portal(plan)
        plan["acme"]["settings"]["enable"] = False
        self.assertTrue(any("requires services.acme.settings.enable true" in error for error in self.validate(plan)))

    def test_portal_servername_must_match_selected_certificate(self) -> None:
        plan = copy.deepcopy(self.plan)
        self.enable_acme_portal(plan)
        plan["captiveportal"]["zones"]["zone"][0]["servername"] = "other.example.com"
        self.assertTrue(any("servername: must match" in error for error in self.validate(plan)))

    def test_portal_servername_accepts_wildcard_alt_name(self) -> None:
        plan = copy.deepcopy(self.plan)
        self.enable_acme_portal(plan)
        plan["acme"]["certificates"]["certificate"][0]["altNames"] = ["*.portal.example.com"]
        plan["captiveportal"]["zones"]["zone"][0]["servername"] = "login.portal.example.com"
        self.assertEqual(self.validate(plan), [])

    def test_mdns_repeater_requires_two_interfaces_when_enabled(self) -> None:
        plan = copy.deepcopy(self.plan)
        plan["mdns_repeater"]["enable"] = True
        plan["mdns_repeater"]["interfaces"] = ["lan"]
        self.assertTrue(any("services.mdns_repeater.interfaces" in error for error in self.validate(plan)))

    def test_mdns_repeater_rejects_non_ipv4_blocklist_entry(self) -> None:
        plan = copy.deepcopy(self.plan)
        plan["mdns_repeater"]["blocklist"] = ["2001:db8::/32"]
        self.assertTrue(any("services.mdns_repeater.blocklist" in error for error in self.validate(plan)))

    def test_monit_ntfy_password_is_rejected_inline(self) -> None:
        plan = copy.deepcopy(self.plan)
        plan["monit"]["ntfy"]["password"] = "plaintext"
        self.assertTrue(any("services.monit.ntfy.password" in error for error in self.validate(plan)))

    def test_invalid_vnstat_widget_flag_is_rejected(self) -> None:
        plan = copy.deepcopy(self.plan)
        plan["flow"]["vnstat"]["widget"] = "yes"
        self.assertTrue(any("services.vnstat.widget" in error for error in self.validate(plan)))

    def test_vnstat_dashboard_widget_add_and_remove(self) -> None:
        import base64

        defaults = {
            "options": {},
            "widgets": [
                {"id": "systeminformation", "x": 0, "y": 0, "w": 2},
                {"id": "cpu", "x": 0, "y": 1, "w": 2},
            ],
        }
        encoded = opnsense.dashboard_with_widget("", True, "vnstat", defaults)
        dashboard = json.loads(base64.b64decode(encoded).decode("utf-8"))
        self.assertEqual([w["id"] for w in dashboard["widgets"]], ["systeminformation", "cpu", "vnstat"])
        self.assertEqual(dashboard["widgets"][-1]["y"], 2)

        unchanged = opnsense.dashboard_with_widget(encoded, True, "vnstat", defaults)
        self.assertEqual(unchanged, encoded)

        removed = opnsense.dashboard_with_widget(encoded, False, "vnstat", defaults)
        restored = json.loads(base64.b64decode(removed).decode("utf-8"))
        self.assertEqual([w["id"] for w in restored["widgets"]], ["systeminformation", "cpu"])
        self.assertEqual(opnsense.dashboard_with_widget("", False, "vnstat", defaults), "")

    def test_dashboard_layout_template_preserves_widget_options(self) -> None:
        import base64

        defaults = {"options": {}, "widgets": []}
        existing = {
            "options": {"theme": "dark"},
            "widgets": [
                {
                    "id": "vnstat",
                    "type": "vnstat",
                    "x": 8,
                    "y": 8,
                    "w": 4,
                    "widget": {"refresh_interval": "300", "show_avg_rate": "yes"},
                }
            ],
            "layouts": {"12": {"vnstat": {"x": 8, "y": 8, "w": 4}}},
        }
        current = base64.b64encode(json.dumps(existing).encode("utf-8")).decode("ascii")
        template = [
            {"id": "systeminformation", "x": 0, "y": 0, "w": 2, "h": 467, "minW": 2},
            {"id": "vnstat", "x": 8, "y": 1, "w": 4, "h": 184, "sizeToContent": 1000},
        ]
        encoded = opnsense.dashboard_with_layout(current, template, defaults, [])
        dashboard = json.loads(base64.b64decode(encoded).decode("utf-8"))
        self.assertEqual([w["id"] for w in dashboard["widgets"]], ["systeminformation", "vnstat"])
        self.assertEqual(dashboard["widgets"][1]["x"], 8)
        self.assertEqual(dashboard["widgets"][1]["y"], 1)
        self.assertEqual(dashboard["widgets"][1]["h"], 184)
        self.assertEqual(dashboard["widgets"][1]["sizeToContent"], 1000)
        self.assertEqual(dashboard["widgets"][1]["widget"]["show_avg_rate"], "yes")
        self.assertEqual(dashboard["options"], {"theme": "dark"})

    def test_dashboard_layout_adds_enabled_extra_widget(self) -> None:
        import base64

        template = [{"id": "systeminformation", "x": 0, "y": 0, "w": 2}]
        encoded = opnsense.dashboard_with_layout("", template, {"options": {}, "widgets": []}, [{"id": "vnstat"}])
        dashboard_new = json.loads(base64.b64decode(encoded).decode("utf-8"))
        self.assertEqual([w["id"] for w in dashboard_new["widgets"]], ["systeminformation", "vnstat"])
        self.assertEqual(dashboard_new["widgets"][1]["y"], 1)
        unchanged = opnsense.dashboard_with_layout(encoded, template, {"options": {}, "widgets": []}, [{"id": "vnstat"}])
        decoded = json.loads(base64.b64decode(unchanged).decode("utf-8"))
        self.assertEqual([w["id"] for w in decoded["widgets"]], ["systeminformation", "vnstat"])


class HelperTest(unittest.TestCase):
    def test_to_network(self) -> None:
        self.assertEqual(opnsense.to_network("192.0.2.1/24"), "192.0.2.0/24")

    def test_reverse_zone(self) -> None:
        self.assertEqual(opnsense.reverse_zone("192.0.2.1/24"), "2.0.192.in-addr.arpa")

    def test_ip_address(self) -> None:
        self.assertEqual(opnsense.ip_address("192.0.2.1/24"), "192.0.2.1")

    def test_ipv6_pool(self) -> None:
        pool = opnsense.ipv6_pool("2001:db8:10::/64", 1000, 100)
        self.assertEqual(pool, "2001:db8:10::3e8 - 2001:db8:10::44b")

    def test_find_device_by_mac(self) -> None:
        data = [{"macaddr": "02:00:00:00:00:01", "device": "igc0"}]
        self.assertEqual(opnsense.find_device_by_mac(data, "02:00:00:00:00:01"), "igc0")

    def test_interface_ipv6_subnets(self) -> None:
        data = [
            {"identifier": "lan", "ipv6": ["fe80::1/64", "2001:db8:10::1/64"]},
            {"identifier": "opt1", "ipv6": [{"address": "2001:db8:20::1/64"}]},
            {"identifier": "wan", "ipv6": ["2001:db8:99::1/64"]},
        ]
        interfaces = {
            "lan": {"interface_id": "lan"},
            "kid": {"interface_id": "opt1"},
        }
        self.assertEqual(
            opnsense.interface_ipv6_subnets(data, interfaces),
            {"lan": "2001:db8:10::/64", "kid": "2001:db8:20::/64"},
        )
        self.assertEqual(opnsense.find_device_by_mac(data, "02:00:00:00:00:02"), "")

    def test_interface_ipv6_addresses(self) -> None:
        data = [
            {"identifier": "opt7", "ipv6": ["fe80::1/64", "2001:db8:254::1/64"]},
            {"identifier": "opt1", "ipv6": [{"address": "2001:db8:20::1/64"}]},
        ]
        self.assertEqual(
            opnsense.interface_ipv6_addresses(data, "opt7"),
            ["2001:db8:254::1/64"],
        )
        self.assertEqual(
            opnsense.interface_ipv6_addresses(data, "opt1"),
            ["2001:db8:20::1/64"],
        )

    def test_interface_plan_errors(self) -> None:
        data = [
            {"identifier": "lan", "ipv4": ["192.0.2.1/24"]},
            {"identifier": "opt1", "ipv4": ["198.51.100.1/24"]},
            {"identifier": "wan", "ipv4": ["203.0.113.2/24"]},
        ]
        interfaces = {
            "lan": {"interface_id": "lan", "ipv4": "192.0.2.1/24", "enable": True},
            "kid": {"interface_id": "opt1", "ipv4": "198.51.100.1/24", "enable": True},
        }
        self.assertEqual(opnsense.interface_plan_errors(data, interfaces, {"proto": "pppoe"}), [])
        interfaces["kid"]["ipv4"] = "198.51.100.2/24"
        self.assertTrue(opnsense.interface_plan_errors(data, interfaces, {"proto": "pppoe"}))

    def test_ids_ruleset_plan_converges_disabled_and_credentials(self) -> None:
        rows = [
            {"filename": "et_open.emerging-chat.rules", "description": "ET open/emerging-chat", "enabled": "1"},
            {"filename": "et_open.emerging-info.rules", "description": "ET open/emerging-info", "enabled": "1"},
            {"filename": "snort_vrt.web-attacks.rules", "description": "Snort VRT/web-attacks", "enabled": "0"},
            {"filename": "emerging-chat.rules", "description": "ET telemetry/emerging-chat", "enabled": "0"},
            {"filename": "emerging-dns.rules", "description": "ET telemetry/emerging-dns", "enabled": "1"},
        ]
        rulesets = {
            "et_open": {"enable": True, "disabled_rulesets": ["et_open.emerging-info.rules"]},
            "snort_vrt": {"enable": True, "disabled_rulesets": []},
            "et_pro": {"enable": False, "disabled_rulesets": []},
            "etpro_telemetry": {"enable": True, "disabled_rulesets": []},
        }
        plan = opnsense.ids_ruleset_plan(rows, rulesets, snort_vrt_ok=True, etpro_telemetry_ok=True)
        self.assertEqual(
            plan,
            [
                {"filename": "et_open.emerging-info.rules", "enable": "0", "source": "et_open"},
                {"filename": "snort_vrt.web-attacks.rules", "enable": "1", "source": "snort_vrt"},
                {"filename": "emerging-chat.rules", "enable": "1", "source": "etpro_telemetry"},
            ],
        )
        without_token = opnsense.ids_ruleset_plan(rows, rulesets, snort_vrt_ok=True)
        self.assertEqual(
            without_token,
            [
                {"filename": "et_open.emerging-info.rules", "enable": "0", "source": "et_open"},
                {"filename": "snort_vrt.web-attacks.rules", "enable": "1", "source": "snort_vrt"},
                {"filename": "emerging-dns.rules", "enable": "0", "source": "etpro_telemetry"},
            ],
        )

    def test_ids_ruleset_selected_files_tracks_the_resolved_plan(self) -> None:
        rows = [
            {"filename": "et_open.emerging-chat.rules", "description": "ET open/emerging-chat", "enabled": "1"},
            {"filename": "et_open.emerging-info.rules", "description": "ET open/emerging-info", "enabled": "1"},
            {"filename": "snort_vrt.web-attacks.rules", "description": "Snort VRT/web-attacks", "enabled": "0"},
            {"filename": "emerging-chat.rules", "description": "ET telemetry/emerging-chat", "enabled": "0"},
            {"filename": "emerging-dns.rules", "description": "ET telemetry/emerging-dns", "enabled": "1"},
        ]
        rulesets = {
            "et_open": {"enable": True, "disabled_rulesets": ["et_open.emerging-info.rules"]},
            "snort_vrt": {"enable": True, "disabled_rulesets": []},
            "et_pro": {"enable": False, "disabled_rulesets": []},
            "etpro_telemetry": {"enable": True, "disabled_rulesets": []},
        }
        self.assertEqual(
            opnsense.ids_ruleset_selected_files(
                rows, rulesets, snort_vrt_ok=True, etpro_telemetry_ok=True
            ),
            [
                "et_open.emerging-chat.rules",
                "snort_vrt.web-attacks.rules",
                "emerging-chat.rules",
                "emerging-dns.rules",
            ],
        )

    def test_vlans_without_ipv6_path(self) -> None:
        sources = ["lan", "kid", "guest"]
        subnets = {"lan": "2001:db8:10::/64", "kid": "2001:db8:20::/64"}
        self.assertEqual(
            opnsense.vlans_without_ipv6_path(sources, [], subnets),
            ["lan", "kid"],
        )
        self.assertEqual(opnsense.vlans_without_ipv6_path(sources, ["lan"], subnets), ["kid"])
        self.assertEqual(
            opnsense.vlans_without_ipv6_path(sources, ["lan", "kid"], subnets),
            [],
        )
        self.assertEqual(opnsense.vlans_without_ipv6_path(sources, [], {}), [])

    def test_maxmind_url_injects_license_and_edition(self) -> None:
        self.assertEqual(
            opnsense.maxmind_url(
                "https://download.maxmind.com/app/geoip_download",
                "test-key",
                "GeoLite2-Country-CSV",
                "zip",
            ),
            "https://download.maxmind.com/app/geoip_download"
            "?edition_id=GeoLite2-Country-CSV&suffix=zip&license_key=test-key",
        )
        self.assertEqual(
            opnsense.maxmind_url(
                "https://download.maxmind.com/app/geoip_download"
                "?edition_id=GeoLite2-Country-CSV&license_key=old&suffix=zip",
                "new-key",
                "GeoLite2-Country-CSV",
                "zip",
            ),
            "https://download.maxmind.com/app/geoip_download"
            "?edition_id=GeoLite2-Country-CSV&license_key=new-key&suffix=zip",
        )
        self.assertEqual(
            opnsense.maxmind_url("https://github.com/P3TERX/GeoLite.mmdb", "unused"),
            "https://github.com/P3TERX/GeoLite.mmdb",
        )
        self.assertEqual(opnsense.maxmind_url("", "unused"), "")


if __name__ == "__main__":
    unittest.main()
