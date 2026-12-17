import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch, MagicMock

from core.firewall import FirewallManager
from db.storage import Storage


class CrossPlatformTests(unittest.TestCase):
    def setUp(self):
        handle = tempfile.NamedTemporaryFile(dir=Path.cwd(), delete=False)
        handle.close()
        self.addCleanup(os.unlink, handle.name)
        self.db = Storage(handle.name)

    def test_critical_processes_cover_windows_linux_macos(self):
        fw = FirewallManager.__new__(FirewallManager)
        for proc in (
            r"C:\Windows\System32\svchost.exe",
            "/usr/lib/systemd/systemd",
            "/sbin/launchd",
            "/usr/sbin/sshd",
        ):
            self.assertTrue(fw.is_critical_process(proc), f"Expected critical: {proc}")
        self.assertFalse(fw.is_critical_process("/usr/bin/firefox"))

    def test_posix_firewall_block_unblock_and_reset(self):
        fw = FirewallManager.__new__(FirewallManager)
        fw._fw_policy = None
        fw._posix_backend = "nft"

        fake_bin = self.db.db_path  # existing file for os.path.isfile check
        with patch("core.firewall.sys.platform", "linux"), \
             patch.object(Storage, "get_instance", return_value=self.db), \
             patch("core.firewall.subprocess.run", return_value=MagicMock(returncode=0)):
            self.assertTrue(fw.is_available())
            self.assertTrue(fw.block_app(fake_bin, mode=1, source="manual"))
            self.assertEqual(fw.get_app_block_status(fake_bin), 1)
            self.assertEqual(len(fw.get_all_hajeznet_rules()), 1)

            self.assertTrue(fw.unblock_app(fake_bin, source="manual"))
            self.assertEqual(fw.get_app_block_status(fake_bin), 0)

            self.assertTrue(fw.block_app(fake_bin, mode=3, source="saver"))
            self.assertEqual(fw.remove_all_hajeznet_rules(), 2)
            self.assertEqual(len(fw.get_all_hajeznet_rules()), 0)

    def test_macos_socketfilterfw_block_and_remove(self):
        fw = FirewallManager.__new__(FirewallManager)
        fw._fw_policy = None
        fw._posix_backend = "socketfilterfw"

        fake_bin = self.db.db_path
        with patch("core.firewall.sys.platform", "darwin"), \
             patch.object(Storage, "get_instance", return_value=self.db), \
             patch("core.firewall.subprocess.run", return_value=MagicMock(returncode=0)) as run_mock:
            self.assertTrue(fw.block_app(fake_bin, mode=1, source="manual"))
            self.assertTrue(any("--blockapp" in call.args[0] for call in run_mock.call_args_list))
            self.assertEqual(fw.remove_all_hajeznet_rules(), 1)
            self.assertTrue(any("--unblockapp" in call.args[0] for call in run_mock.call_args_list))
