import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

from core.firewall import FirewallManager
from core.saver import Saver
from db.storage import Storage
from rescue import preview


class SaverTests(unittest.TestCase):
    def setUp(self):
        file = tempfile.NamedTemporaryFile(dir=Path.cwd(), delete=False)
        file.close()
        self.addCleanup(os.unlink, file.name)
        self.db = Storage(file.name)
        self.fw = MagicMock()
        self.fw.is_available.return_value = True
        self.saver = Saver(self.db, self.fw)
        watch = patch("core.saver.start_watchdog")
        self.watch = watch.start()
        self.addCleanup(watch.stop)

    def test_expiry_survives_restart_and_keeps_manual_blocks(self):
        self.db.set_app_rule("browser.exe", "Browser", block_mode=1)
        with patch("core.saver.time.time", return_value=1000):
            token = self.saver.begin("Mobile")
        new_instance = Saver(self.db, self.fw)
        with patch("core.saver.time.time", return_value=1060):
            self.assertFalse(new_instance.confirm(token))
        self.assertFalse(self.db.get_setting("whitelist_mode_enabled"))
        self.assertEqual(self.db.get_setting("saver_skipped"), "Mobile")
        self.assertEqual(self.db.get_app_rule("browser.exe")["block_mode"], 1)
        self.fw.disable_whitelist_mode.assert_called_once()

    def test_interrupted_trial_and_stale_watchdog(self):
        old = self.saver.begin()
        Saver(self.db, self.fw).expire(old, interrupted=True)
        new = self.saver.begin()
        self.saver.expire(old, interrupted=True)
        self.assertEqual(self.saver.trial()["token"], new)
        self.assertTrue(self.saver.confirm(new))
        self.saver.stop()
        self.assertIsNone(self.saver.begin())
        self.assertEqual(self.watch.call_count, 2)

    def test_no_enforcement_if_watchdog_fails(self):
        self.watch.side_effect = OSError("watchdog unavailable")
        with self.assertRaises(OSError):
            self.saver.begin()
        self.saver.enforce({"browser.exe"})
        self.fw.apply_whitelist_mode.assert_not_called()
        self.assertFalse(self.saver.trial())

    def test_failed_cleanup_can_retry(self):
        token = self.saver.begin()
        self.fw.disable_whitelist_mode.side_effect = [PermissionError(), None]
        with self.assertRaises(PermissionError):
            self.saver.expire(token, interrupted=True)
        self.assertFalse(self.db.get_setting("whitelist_mode_enabled"))
        self.assertIsNotNone(self.saver.trial())
        self.saver.expire(token, interrupted=True)
        self.assertIsNone(self.saver.trial())

    def test_undo_only_one_profile_rule_and_suppress_recreation(self):
        self.saver.begin("Mobile")
        rule = dict(name="HajezNet_v2_profile_1", app="Browser.exe", source="profile")
        self.saver.undo(rule)
        self.fw.remove_rule.assert_called_once_with(rule)
        self.saver.enforce({"browser.exe"})
        self.fw.apply_whitelist_mode.assert_called_with({"browser.exe"}, {"browser.exe"}, "profile", "Mobile")
        self.saver.stop()
        self.assertFalse(self.db.get_setting("saver_exceptions"))

    def test_separate_rules_for_each_source_and_preview(self):
        from types import SimpleNamespace

        class Rules(list):
            Add = list.append

            def Remove(self, name):
                self.remove(next(rule for rule in self if rule.Name == name))

        fw = FirewallManager.__new__(FirewallManager)
        fw._fw_policy = SimpleNamespace(Rules=Rules())
        path = self.db.db_path
        with patch.object(Storage, "get_instance", return_value=self.db), patch(
                "win32com.client.Dispatch", side_effect=lambda name: SimpleNamespace()):
            for source in ("manual", "profile", "updater"):
                self.assertTrue(fw.block_app(path, source=source, network="Mobile"))
            self.assertTrue(fw.block_app(path, source="manual"))
            self.assertEqual(len(preview(self.db, fw)), 3)
            self.assertEqual(len(self.db.firewall_history()), 3)
            fw.disable_whitelist_mode()
            self.assertEqual({r["source"] for r in fw.get_all_hajeznet_rules()}, {"manual", "updater"})
            self.assertEqual(self.db.firewall_history()[0]["action"], "removed")
            self.assertEqual(self.db.firewall_history()[0]["network"], "Mobile")
