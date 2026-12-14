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
            dhcp=plan["dhcp"],
            firewall=plan["firewall"],
            shaper=plan["shaper"],
            dns=plan["dns"],
            portal=plan["portal"],
            ids=plan["ids"],
            flow=plan["flow"],
            ntopng=plan["ntopng"],
            monitoring=plan["monitoring"],
            logs=plan["logs"],
            system=plan["system"],
        )

    def test_example_plan_is_valid(self) -> None:
        self.assertEqual(self.validate(self.plan), [])

    def test_rendered_rules_have_interfaces(self) -> None:
        rendered = self.plan["firewall_rules_rendered"]
        self.assertEqual(len(rendered), len(self.plan["firewall"]["rules"]))
        for rule in rendered:
            self.assertTrue(rule["interface"], rule["description"])
        by_name = {rule["description"]: rule for rule in rendered}
        self.assertEqual(by_name["KID-to-WAN-TCP-UDP"]["interface"], ["opt1"])
        self.assertEqual(by_name["WAN-Allow-ICMP"]["interface"], ["wan"])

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

    def test_pool_outside_subnet_is_rejected(self) -> None:
        plan = copy.deepcopy(self.plan)
        plan["dhcp"]["pools"]["lan"]["start"] = "203.0.113.50"
        self.assertTrue(any("outside the VLAN subnet" in error for error in self.validate(plan)))

    def test_wrong_expected_count_is_rejected(self) -> None:
        plan = copy.deepcopy(self.plan)
        plan["firewall"]["checks"]["expected_rule_count"] = 1
        self.assertTrue(any("expected_rule_count" in error for error in self.validate(plan)))

    def test_missing_required_description_is_rejected(self) -> None:
        plan = copy.deepcopy(self.plan)
        plan["firewall"]["checks"]["required_descriptions"].append("MISSING-RULE")
        self.assertTrue(any("missing MISSING-RULE" in error for error in self.validate(plan)))

    def test_invalid_dns_host_address_is_rejected(self) -> None:
        plan = copy.deepcopy(self.plan)
        plan["dns"]["hosts"][0]["address"] = "not-an-ip"
        self.assertTrue(any("dns.hosts[0].address" in error for error in self.validate(plan)))


class HelperTest(unittest.TestCase):
    def test_to_network(self) -> None:
        self.assertEqual(opnsense.to_network("192.0.2.1/24"), "192.0.2.0/24")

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

    def test_interface_plan_errors(self) -> None:
        data = [
            {"identifier": "lan", "ipv4": ["192.0.2.1/24"]},
            {"identifier": "opt1", "ipv4": ["198.51.100.1/24"]},
            {"identifier": "wan", "ipv4": ["203.0.113.2/24"]},
        ]
        interfaces = {
            "lan": {"interface_id": "lan", "ipv4": "192.0.2.1/24", "enabled": True},
            "kid": {"interface_id": "opt1", "ipv4": "198.51.100.1/24", "enabled": True},
        }
        self.assertEqual(opnsense.interface_plan_errors(data, interfaces, {"proto": "pppoe"}), [])
        interfaces["kid"]["ipv4"] = "198.51.100.2/24"
        self.assertTrue(opnsense.interface_plan_errors(data, interfaces, {"proto": "pppoe"}))


if __name__ == "__main__":
    unittest.main()
