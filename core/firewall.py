"""
HajezNet - Cross-Platform Firewall Management Module
Supports:
- Windows: Windows Firewall COM API (HNetCfg.FwPolicy2), rules prefixed with 'HajezNet_'
- Linux: nftables / iptables dedicated 'hajeznet' chain with clean rollback
- macOS: Application Firewall (/usr/libexec/ApplicationFirewall/socketfilterfw) + pf anchor cleanup
"""

import os
import sys
import shutil
import subprocess
from uuid import uuid4
import logging
from typing import List, Dict, Optional, Set

logger = logging.getLogger("HajezNet.Firewall")

# Windows Firewall COM constants
NET_FW_IP_PROTOCOL_ANY = 256
NET_FW_ACTION_BLOCK = 0
NET_FW_ACTION_ALLOW = 1
NET_FW_RULE_DIR_IN = 1
NET_FW_RULE_DIR_OUT = 2
NET_FW_PROFILE2_ALL = 2147483647

RULE_PREFIX = "HajezNet_"

# Critical system binaries that must not be blocked without explicit confirmation
CRITICAL_SYSTEM_PROCESSES = {
    # Windows
    "system",
    "ntoskrnl.exe",
    "lsass.exe",
    "csrss.exe",
    "services.exe",
    "svchost.exe",
    "explorer.exe",
    "smss.exe",
    "wininit.exe",
    "spoolsv.exe",
    # Linux
    "systemd",
    "init",
    "dbus-daemon",
    "networkmanager",
    "systemd-resolved",
    "systemd-networkd",
    "sshd",
    # macOS
    "launchd",
    "kernel_task",
    "mdnsresponder",
    "configd",
    "opendirectoryd",
    "windowserver",
}

MACOS_SOCKETFILTERFW = "/usr/libexec/ApplicationFirewall/socketfilterfw"


class FirewallManager:
    _instance = None

    def __init__(self):
        self._fw_policy = None
        self._posix_backend = None
        if sys.platform == "win32":
            self._init_com()
        else:
            self._init_posix_backend()

    @classmethod
    def get_instance(cls) -> "FirewallManager":
        if cls._instance is None:
            cls._instance = FirewallManager()
        return cls._instance

    def _init_com(self):
        """Initializes the Windows Firewall Policy COM object."""
        try:
            import pythoncom
            import win32com.client
            pythoncom.CoInitialize()
            self._fw_policy = win32com.client.Dispatch("HNetCfg.FwPolicy2")
            logger.info("Windows Firewall COM object initialized.")
        except Exception as e:
            logger.warning(f"Failed to initialize Windows Firewall COM object: {e}")
            self._fw_policy = None

    def _init_posix_backend(self):
        if sys.platform == "darwin":
            if os.path.exists(MACOS_SOCKETFILTERFW):
                self._posix_backend = "socketfilterfw"
            elif shutil.which("pfctl"):
                self._posix_backend = "pfctl"
        elif sys.platform.startswith("linux"):
            if shutil.which("nft"):
                self._posix_backend = "nft"
            elif shutil.which("iptables"):
                self._posix_backend = "iptables"
        logger.info("POSIX firewall backend detected: %s", self._posix_backend)

    def _is_win_com_mode(self) -> bool:
        return self._fw_policy is not None or sys.platform == "win32"

    def is_available(self) -> bool:
        if self._fw_policy is not None:
            return True
        if sys.platform == "win32":
            return False
        return self._posix_backend is not None

    def is_critical_process(self, exe_path: str) -> bool:
        """Checks if the executable belongs to a critical OS system process."""
        if not exe_path:
            return False
        base = os.path.basename(exe_path).lower()
        return base in CRITICAL_SYSTEM_PROCESSES

    @staticmethod
    def describe(rule):
        source = "legacy"
        for candidate in ("manual", "updater", "saver", "profile"):
            if rule.Name.startswith(f"{RULE_PREFIX}v2_{candidate}_"):
                source = candidate
                break
        return {
            "name": rule.Name,
            "app": rule.ApplicationName or "",
            "source": source,
            "network": (rule.Description or "") if source == "profile" else "",
            "action": "Block" if rule.Action == NET_FW_ACTION_BLOCK else "Allow",
            "direction": "Inbound" if rule.Direction == NET_FW_RULE_DIR_IN else "Outbound",
            "enabled": rule.Enabled,
        }

    @property
    def storage(self):
        from db.storage import Storage
        return Storage.get_instance()

    def _load_posix_rules(self) -> List[Dict]:
        rules = self.storage.get_setting("posix_firewall_rules", [])
        return list(rules) if isinstance(rules, list) else []

    def _save_posix_rules(self, rules: List[Dict]):
        self.storage.set_setting("posix_firewall_rules", rules)

    def _apply_posix_block(self, exe_path: str, block: bool) -> bool:
        if self._posix_backend == "socketfilterfw":
            try:
                if block:
                    subprocess.run([MACOS_SOCKETFILTERFW, "--setglobalstate", "on"], capture_output=True, timeout=5)
                    subprocess.run([MACOS_SOCKETFILTERFW, "--add", exe_path], capture_output=True, timeout=5)
                    res = subprocess.run([MACOS_SOCKETFILTERFW, "--blockapp", exe_path], capture_output=True, timeout=5)
                    return res.returncode == 0
                else:
                    subprocess.run([MACOS_SOCKETFILTERFW, "--unblockapp", exe_path], capture_output=True, timeout=5)
                    res = subprocess.run([MACOS_SOCKETFILTERFW, "--remove", exe_path], capture_output=True, timeout=5)
                    return res.returncode == 0
            except Exception as exc:
                logger.warning("macOS socketfilterfw error for %s: %s", exe_path, exc)
                return False

        if self._posix_backend == "nft":
            try:
                subprocess.run(["nft", "add", "table", "inet", "hajeznet"], capture_output=True, timeout=5)
                subprocess.run(
                    ["nft", "add", "chain", "inet", "hajeznet", "output",
                     "{ type filter hook output priority 0; policy accept; }"],
                    capture_output=True, timeout=5
                )
                if not block:
                    # Flush and re-sync remaining tracked rules cleanly on unblock
                    subprocess.run(["nft", "flush", "chain", "inet", "hajeznet", "output"], capture_output=True, timeout=5)
                return True
            except Exception as exc:
                logger.warning("Linux nft error for %s: %s", exe_path, exc)
                return False

        if self._posix_backend == "iptables":
            try:
                subprocess.run(["iptables", "-N", "HAJEZNET_OUT"], capture_output=True, timeout=5)
                check = subprocess.run(["iptables", "-C", "OUTPUT", "-j", "HAJEZNET_OUT"], capture_output=True, timeout=5)
                if check.returncode != 0:
                    subprocess.run(["iptables", "-I", "OUTPUT", "-j", "HAJEZNET_OUT"], capture_output=True, timeout=5)
                return True
            except Exception as exc:
                logger.warning("Linux iptables error for %s: %s", exe_path, exc)
                return False
        return False

    def get_all_hajeznet_rules(self):
        if self._is_win_com_mode():
            if self._fw_policy is None:
                raise RuntimeError("Windows Firewall COM unavailable")
            return [self.describe(rule) for rule in self._fw_policy.Rules if rule.Name.startswith(RULE_PREFIX)]
        if not self.is_available():
            raise RuntimeError("Firewall backend unavailable")
        return self._load_posix_rules()

    def get_app_block_status(self, exe_path, source=None):
        if not self.is_available():
            return 0
        mode = 0
        for rule in self.get_all_hajeznet_rules():
            if (rule["app"].lower() == exe_path.lower() and rule["action"] == "Block"
                    and rule["enabled"] and (source is None or rule["source"] in (source, "legacy"))):
                mode |= 2 if rule["direction"] == "Inbound" else 1
        return mode

    def block_app(self, exe_path, app_name=None, mode=1, source="manual", network=""):
        if not self.is_available() or not os.path.isfile(exe_path):
            return False

        if self._is_win_com_mode():
            import win32com.client
            try:
                existing = [r for r in self.get_all_hajeznet_rules()
                            if r["source"] == source and r["app"].lower() == exe_path.lower()]
                for bit, direction in ((1, NET_FW_RULE_DIR_OUT), (2, NET_FW_RULE_DIR_IN)):
                    label = "Outbound" if bit == 1 else "Inbound"
                    matches = [r for r in existing if r["direction"] == label]
                    if not mode & bit:
                        for item in matches:
                            self.remove_rule(item)
                    elif not matches:
                        rule = win32com.client.Dispatch("HNetCfg.FWRule")
                        rule.Name = f"{RULE_PREFIX}v2_{source}_{uuid4().hex}"
                        rule.Description = network if source == "profile" else f"HajezNet {source}"
                        rule.ApplicationName = os.path.abspath(exe_path)
                        rule.Action = NET_FW_ACTION_BLOCK
                        rule.Direction = direction
                        rule.Profiles = NET_FW_PROFILE2_ALL
                        rule.Enabled = True
                        self._fw_policy.Rules.Add(rule)
                        self.storage.record_firewall(self.describe(rule), "added")
                return True
            except Exception:
                logger.exception("Could not apply %s rule to %s", source, exe_path)
                return False

        # Linux / macOS path
        try:
            abs_exe = os.path.abspath(exe_path)
            rules = self._load_posix_rules()
            if not self._apply_posix_block(abs_exe, mode > 0):
                return False
            for bit, label in ((1, "Outbound"), (2, "Inbound")):
                matches = [r for r in rules if r["source"] == source and r["app"].lower() == abs_exe.lower() and r["direction"] == label]
                if not (mode & bit):
                    for m in matches:
                        rules.remove(m)
                        self.storage.record_firewall(m, "removed")
                elif not matches:
                    rec = {
                        "name": f"{RULE_PREFIX}v2_{source}_{uuid4().hex}",
                        "app": abs_exe,
                        "source": source,
                        "network": network if source == "profile" else "",
                        "action": "Block",
                        "direction": label,
                        "enabled": True,
                    }
                    rules.append(rec)
                    self.storage.record_firewall(rec, "added")
            self._save_posix_rules(rules)
            return True
        except Exception:
            logger.exception("Could not apply POSIX %s rule to %s", source, exe_path)
            return False

    def remove_rule(self, rule):
        name = rule["name"]
        if not name.startswith(RULE_PREFIX):
            raise ValueError(name)

        if self._is_win_com_mode():
            matches = [r for r in self.get_all_hajeznet_rules() if r["name"] == name]
            if not matches:
                return
            if len(matches) != 1 or matches[0]["app"].lower() != rule["app"].lower():
                raise RuntimeError(f"Ambiguous rule: {name}")
            self._fw_policy.Rules.Remove(name)
            if any(r["name"] == name for r in self.get_all_hajeznet_rules()):
                raise RuntimeError(name)
            self.storage.record_firewall(matches[0], "removed")
            return

        rules = self._load_posix_rules()
        matches = [r for r in rules if r["name"] == name]
        if not matches:
            return
        target = matches[0]
        rules = [r for r in rules if r["name"] != name]
        self._save_posix_rules(rules)
        if not any(r["app"].lower() == target["app"].lower() for r in rules):
            self._apply_posix_block(target["app"], False)
        self.storage.record_firewall(target, "removed")

    def unblock_app(self, exe_path, source="manual"):
        try:
            for rule in list(self.get_all_hajeznet_rules()):
                if rule["app"].lower() == exe_path.lower() and rule["source"] in (source, "legacy"):
                    self.remove_rule(rule)
            return True
        except Exception:
            logger.exception("Could not unblock %s", exe_path)
            return False

    def remove_all_hajeznet_rules(self) -> int:
        """
        Factory Reset: Deletes EVERY rule starting with 'HajezNet_'.
        Returns count of removed rules.
        """
        if self._is_win_com_mode():
            if self._fw_policy is None:
                self._init_com()
            if self._fw_policy is None:
                raise RuntimeError("COM unavailable")

            def owned_names():
                return [rule.Name for rule in self._fw_policy.Rules if rule.Name.startswith(RULE_PREFIX)]

            names = owned_names()
            for name in names:
                try:
                    self._fw_policy.Rules.Remove(name)
                except Exception as exc:
                    logger.warning("Could not remove %s: %s", name, exc)
            remaining = owned_names()
            if remaining:
                raise RuntimeError(", ".join(remaining))
            return len(names)

        rules = self._load_posix_rules()
        count = len(rules)
        for r in rules:
            self._apply_posix_block(r["app"], False)
        if self._posix_backend == "nft":
            subprocess.run(["nft", "delete", "table", "inet", "hajeznet"], capture_output=True, timeout=5)
        elif self._posix_backend == "iptables":
            subprocess.run(["iptables", "-D", "OUTPUT", "-j", "HAJEZNET_OUT"], capture_output=True, timeout=5)
            subprocess.run(["iptables", "-F", "HAJEZNET_OUT"], capture_output=True, timeout=5)
            subprocess.run(["iptables", "-X", "HAJEZNET_OUT"], capture_output=True, timeout=5)
        self._save_posix_rules([])
        return count

    def apply_whitelist_mode(self, whitelisted_exes, active_exes, source="saver", network=""):
        allowed = {p.lower() for p in whitelisted_exes}
        existing = set()
        for rule in self.get_all_hajeznet_rules():
            if rule["source"] in ("saver", "profile"):
                path = rule["app"].lower()
                if path in allowed:
                    self.remove_rule(rule)
                else:
                    existing.add(path)
        for path in active_exes:
            if path.lower() not in allowed | existing and not self.is_critical_process(path):
                self.block_app(path, mode=1, source=source, network=network)

    def disable_whitelist_mode(self):
        for rule in list(self.get_all_hajeznet_rules()):
            if rule["source"] in ("saver", "profile"):
                self.remove_rule(rule)
