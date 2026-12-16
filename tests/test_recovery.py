import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

from core.firewall import FirewallManager
from core.windows_updates import WindowsUpdateManager
from db.storage import Storage


class RecoveryTests(unittest.TestCase):
    def setUp(self):
        handle = tempfile.NamedTemporaryFile(dir=Path.cwd(), delete=False)
        handle.close()
        self.addCleanup(os.unlink, handle.name)
        self.db = Storage(handle.name)
        self.manager = WindowsUpdateManager(self.db)
        self.fw = MagicMock()
        self.fw.remove_all_hajeznet_rules.return_value = 0
        patcher = patch.object(FirewallManager, "get_instance", return_value=self.fw)
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_retry_partial_restore_and_preserve_usage(self):
        db = self.db
        db.record_traffic_delta([dict(exe_path="a.exe", bytes_dl=7)])
        db.set_network_profile("Mobile", is_hotspot=1)
        db.set_setting("whitelist_mode_enabled", True)
        db.set_app_rule("a.exe", "a", block_mode=1, dl_limit_kbps=8)
        original = {"status": "STOPPED", "start_type": "AUTO", "delayed": True}
        db.remember_original("service/BITS", original)
        db.remember_original("service/BITS", {"status": "RUNNING"})
        db.remember_original("cost/WiFi", {"value": None})
        with patch.object(self.manager, "_apply_service", side_effect=[False, True]) as service, patch.object(
                self.manager, "_write_cost", return_value=True) as cost:
            self.assertEqual(self.manager.reset_all_to_defaults(), (0, ["BITS"]))
            self.assertEqual(db.get_system_backup("service/BITS"), original)
            self.assertEqual(self.manager.reset_all_to_defaults(), (0, []))
            self.assertEqual(self.manager.reset_all_to_defaults(), (0, []))
            self.assertEqual(service.call_count, 2)
            cost.assert_called_once_with("WiFi", None)
        self.assertFalse(db.get_all_app_rules())
        self.assertFalse(db.get_network_profile("Mobile")["is_hotspot"])
        self.assertFalse(db.get_setting("whitelist_mode_enabled"))
        self.assertEqual(db.get_today_total_traffic(), (7, 0))

    def test_legacy_snapshot_requires_opt_in(self):
        self.db.save_system_backup("metered_registry", {"Ethernet": True})
        with patch.object(self.manager, "_write_cost", return_value=True) as cost:
            self.manager.reset_all_to_defaults()
            cost.assert_not_called()
            self.manager.reset_all_to_defaults(include_legacy=True)
            self.manager.reset_all_to_defaults(include_legacy=True)
            cost.assert_called_once_with("Ethernet", 2)

    def test_firewall_failure_is_reported(self):
        self.fw.remove_all_hajeznet_rules.side_effect = PermissionError("denied")
        _, errors = self.manager.reset_all_to_defaults()
        self.assertIn("denied", errors[0])

    def test_restore_service_start_mode_and_runtime_independently(self):
        original = dict(start_type="AUTO", status="STOPPED", delayed=True)
        current = dict(start_type="MANUAL", status="RUNNING", delayed=False)
        with patch.object(self.manager, "get_service_status", side_effect=[current, original]), patch(
                "win32serviceutil.StopService") as stop, patch("win32serviceutil.WaitForServiceStatus"), patch(
                "win32serviceutil.StartService") as start, patch("core.windows_updates.subprocess.run") as configure:
            self.assertTrue(self.manager._apply_service("BITS", original))
            stop.assert_called_once_with("BITS")
            start.assert_not_called()
            self.assertEqual(configure.call_args.args[0][-1], "delayed-auto")

    def test_firewall_removes_only_owned_rules_and_checks_result(self):
        from types import SimpleNamespace

        class Rules(list):
            def Remove(self, name):
                if name == "HajezNet_locked":
                    raise PermissionError(name)
                self.remove(next(rule for rule in self if rule.Name == name))

        rules = Rules(SimpleNamespace(Name=name) for name in ("Other", "HajezNet_a", "HajezNet_locked"))
        firewall = FirewallManager.__new__(FirewallManager)
        firewall._fw_policy = SimpleNamespace(Rules=rules)
        with self.assertLogs("HajezNet.Firewall", level="WARNING"):
            with self.assertRaisesRegex(RuntimeError, "HajezNet_locked"):
                firewall.remove_all_hajeznet_rules()
        self.assertEqual([rule.Name for rule in rules], ["Other", "HajezNet_locked"])
