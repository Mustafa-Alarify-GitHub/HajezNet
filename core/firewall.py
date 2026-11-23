"""
HajezNet - Windows Firewall Management Module
Interacts with Windows Firewall via the COM API (HNetCfg.FwPolicy2).
Prefixes all created rules with 'HajezNet_' for clean isolation and factory reset.
"""

import os
import sys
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

    def _make_rule_name(self, app_name: str, direction: str, rule_type: str = "Block") -> str:
        # Sanitize app_name for rule name
        sanitized = "".join(c for c in app_name if c.isalnum() or c in ("-", "_", " ")).strip()
        return f"{RULE_PREFIX}{rule_type}_{direction}_{sanitized}"

    def get_all_hajeznet_rules(self) -> List[Dict[str, str]]:
        """Returns metadata of all rules created by HajezNet."""
        if not self._fw_policy:
            return []
        import pythoncom
        pythoncom.CoInitialize()
        rules = []
        try:
            for rule in self._fw_policy.Rules:
                if rule.Name.startswith(RULE_PREFIX):
                    rules.append({
                        "name": rule.Name,
                        "app": rule.ApplicationName,
                        "action": "Block" if rule.Action == NET_FW_ACTION_BLOCK else "Allow",
                        "direction": "Inbound" if rule.Direction == NET_FW_RULE_DIR_IN else "Outbound",
                        "enabled": rule.Enabled
                    })
        except Exception as e:
            logger.error(f"Error enumerating firewall rules: {e}")
        return rules

    def get_app_block_status(self, exe_path: str) -> int:
        """
        Returns block mode for app:
        0: None, 1: Outbound, 2: Inbound, 3: Both
        """
        if not self._fw_policy or not exe_path:
            return 0

        import pythoncom
        pythoncom.CoInitialize()
        exe_path_norm = os.path.normpath(exe_path).lower()

        out_blocked = False
        in_blocked = False

        try:
            for rule in self._fw_policy.Rules:
                if rule.Name.startswith(RULE_PREFIX) and rule.Enabled and rule.Action == NET_FW_ACTION_BLOCK:
                    app = (rule.ApplicationName or "").lower()
                    if os.path.normpath(app) == exe_path_norm:
                        if rule.Direction == NET_FW_RULE_DIR_OUT:
                            out_blocked = True
                        elif rule.Direction == NET_FW_RULE_DIR_IN:
                            in_blocked = True
        except Exception as e:
            logger.error(f"Error checking app block status: {e}")

        if out_blocked and in_blocked:
            return 3
        elif in_blocked:
            return 2
        elif out_blocked:
            return 1
        return 0

    def block_app(self, exe_path: str, app_name: Optional[str] = None, mode: int = 1) -> bool:
        """
        Blocks an application.
        mode: 1 = Outbound only, 2 = Inbound only, 3 = Both
        Bypasses LAN & Localhost traffic!
        """
        if not self._fw_policy or not exe_path or not os.path.exists(exe_path):
            logger.warning(f"Cannot block app: path not found or COM unavailable ({exe_path})")
            return False

        import pythoncom
        import win32com.client
        pythoncom.CoInitialize()

        clean_name = app_name or os.path.splitext(os.path.basename(exe_path))[0]
        norm_exe = os.path.normpath(exe_path)

        # First remove any existing HajezNet rules for this exe
        self.unblock_app(exe_path)

        if mode == 0:
            return True

        success = True
        try:
            # Outbound rule
            if mode in (1, 3):
                rule_out = win32com.client.Dispatch("HNetCfg.FWRule")
                rule_out.Name = self._make_rule_name(clean_name, "Out")
                rule_out.Description = f"Blocked by HajezNet: {norm_exe}"
                rule_out.ApplicationName = norm_exe
                rule_out.Action = NET_FW_ACTION_BLOCK
                rule_out.Direction = NET_FW_RULE_DIR_OUT
                rule_out.Profiles = NET_FW_PROFILE2_ALL
                rule_out.Enabled = True
                # Exclude LocalSubnet by default so LAN sharing / local dev is never broken
                # Windows firewall allows RemoteAddresses specifications; if omitted it blocks all.
                # To guarantee LAN bypass, we also add an Allow LocalSubnet rule for this app:
                self._fw_policy.Rules.Add(rule_out)

                # Add Outbound LocalSubnet Allow exception
                rule_lan = win32com.client.Dispatch("HNetCfg.FWRule")
                rule_lan.Name = self._make_rule_name(clean_name, "Out_LAN_Allow", rule_type="Bypass")
                rule_lan.Description = f"HajezNet LAN bypass for: {norm_exe}"
                rule_lan.ApplicationName = norm_exe
                rule_lan.Action = NET_FW_ACTION_ALLOW
                rule_lan.Direction = NET_FW_RULE_DIR_OUT
                rule_lan.Profiles = NET_FW_PROFILE2_ALL
                rule_lan.RemoteAddresses = "LocalSubnet,127.0.0.1,::1,192.168.0.0/16,10.0.0.0/8,172.16.0.0/12"
                rule_lan.Enabled = True
                self._fw_policy.Rules.Add(rule_lan)

            # Inbound rule
            if mode in (2, 3):
                rule_in = win32com.client.Dispatch("HNetCfg.FWRule")
                rule_in.Name = self._make_rule_name(clean_name, "In")
                rule_in.Description = f"Blocked by HajezNet: {norm_exe}"
                rule_in.ApplicationName = norm_exe
                rule_in.Action = NET_FW_ACTION_BLOCK
                rule_in.Direction = NET_FW_RULE_DIR_IN
                rule_in.Profiles = NET_FW_PROFILE2_ALL
                rule_in.Enabled = True
                self._fw_policy.Rules.Add(rule_in)

            logger.info(f"Firewall block rules configured for {clean_name} (mode={mode})")
        except Exception as e:
            logger.error(f"Failed to create firewall block rule for {exe_path}: {e}")
            success = False

        return success

    def unblock_app(self, exe_path: str) -> bool:
        """Removes all HajezNet rules for the specified executable."""
        if not self._fw_policy or not exe_path:
            return False

        import pythoncom
        pythoncom.CoInitialize()
        exe_path_norm = os.path.normpath(exe_path).lower()

        rules_to_delete = []
        try:
            for rule in self._fw_policy.Rules:
                if rule.Name.startswith(RULE_PREFIX):
                    app = (rule.ApplicationName or "").lower()
                    if os.path.normpath(app) == exe_path_norm:
                        rules_to_delete.append(rule.Name)

            for name in rules_to_delete:
                self._fw_policy.Rules.Remove(name)
                logger.info(f"Removed firewall rule: {name}")

            return True
        except Exception as e:
            logger.error(f"Failed to remove rules for {exe_path}: {e}")
            return False

    def remove_all_hajeznet_rules(self) -> int:
        """
        Factory Reset: Deletes EVERY rule starting with 'HajezNet_'.
        Returns count of removed rules.
        """
        if not self._fw_policy:
            return 0

        import pythoncom
        pythoncom.CoInitialize()

        removed_count = 0
        try:
            names_to_remove = [
                rule.Name for rule in self._fw_policy.Rules
                if rule.Name.startswith(RULE_PREFIX)
            ]
            for name in names_to_remove:
                try:
                    self._fw_policy.Rules.Remove(name)
                    removed_count += 1
                except Exception as ex:
                    logger.warning(f"Could not remove rule {name}: {ex}")

            logger.info(f"Factory reset: removed {removed_count} HajezNet firewall rules.")
        except Exception as e:
            logger.error(f"Failed to clear all HajezNet rules: {e}")

        return removed_count

    def apply_whitelist_mode(self, whitelisted_exes: Set[str], active_exes: Set[str]) -> bool:
        """
        Applies Whitelist / Hotspot mode:
        Blocks outbound traffic for any active app that is NOT in whitelisted_exes.
        """
        whitelisted_norm = {os.path.normpath(p).lower() for p in whitelisted_exes if p}
        for exe in active_exes:
            if not exe:
                continue
            norm = os.path.normpath(exe).lower()
            if norm not in whitelisted_norm:
                # Do not block critical system processes
                if not self.is_critical_process(norm):
                    self.block_app(norm, mode=1)

        return True

    def disable_whitelist_mode(self, keep_individual_blocked: Set[str]):
        """
        Disables Whitelist mode by removing block rules for apps that were not individually blocked by user.
        """
        keep_norm = {os.path.normpath(p).lower() for p in keep_individual_blocked if p}
        hajez_rules = self.get_all_hajeznet_rules()
        for r in hajez_rules:
            app = r.get("app", "")
            if app:
                norm = os.path.normpath(app).lower()
                if norm not in keep_norm:
                    self.unblock_app(app)
