"""
HajezNet - Windows Firewall Management Module
Interacts with Windows Firewall via the COM API (HNetCfg.FwPolicy2).
Prefixes all created rules with 'HajezNet_' for clean isolation and factory reset.
"""

import os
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
    "system",
    "ntoskrnl.exe",
    "lsass.exe",
    "csrss.exe",
    "services.exe",
    "svchost.exe",
    "explorer.exe",
    "smss.exe",
    "wininit.exe",
    "spoolsv.exe"
}


class FirewallManager:
    _instance = None

    def __init__(self):
        self._fw_policy = None
        self._init_com()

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

    def is_available(self) -> bool:
        return self._fw_policy is not None

    def is_critical_process(self, exe_path: str) -> bool:
        """Checks if the executable belongs to a critical Windows system process."""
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
        return {"name": rule.Name, "app": rule.ApplicationName or "", "source": source,
                "network": (rule.Description or "") if source == "profile" else "",
                "action": "Block" if rule.Action == NET_FW_ACTION_BLOCK else "Allow",
                "direction": "Inbound" if rule.Direction == NET_FW_RULE_DIR_IN else "Outbound",
                "enabled": rule.Enabled}

    def get_all_hajeznet_rules(self):
        if not self.is_available():
            raise RuntimeError("Windows Firewall COM unavailable")
        return [self.describe(rule) for rule in self._fw_policy.Rules if rule.Name.startswith(RULE_PREFIX)]

    @property
    def storage(self):
        from db.storage import Storage
        return Storage.get_instance()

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

    def remove_rule(self, rule):
        name = rule["name"]
        if not name.startswith(RULE_PREFIX):
            raise ValueError(name)
        # Legacy rule names could collide across different executable paths.
        matches = [r for r in self.get_all_hajeznet_rules() if r["name"] == name]
        if not matches:
            return
        if len(matches) != 1 or matches[0]["app"].lower() != rule["app"].lower():
            raise RuntimeError(f"Ambiguous rule: {name}")
        self._fw_policy.Rules.Remove(name)
        if any(r["name"] == name for r in self.get_all_hajeznet_rules()):
            raise RuntimeError(name)
        self.storage.record_firewall(matches[0], "removed")

    def unblock_app(self, exe_path, source="manual"):
        try:
            for rule in self.get_all_hajeznet_rules():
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
        if not self.is_available():
            self._init_com()
        if not self.is_available():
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
        for rule in self.get_all_hajeznet_rules():
            if rule["source"] in ("saver", "profile"):
                self.remove_rule(rule)
