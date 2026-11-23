"""
HajezNet - Windows Update & Background Bloat Controller
Manages:
- Windows Update (wuauserv, UsoSvc), BITS, DoSvc (Delivery Optimization)
- Metered Connection Registry (DefaultMediaCost) for Wi-Fi and Ethernet
- Background Updater Scanner (Google, Edge, OneDrive, Adobe, etc.)
- Automatic backup and restore to Windows defaults
"""

import os
import sys
import winreg
import logging
import subprocess
from datetime import datetime, timedelta
from typing import Dict, Any, List, Optional, Tuple

logger = logging.getLogger("HajezNet.WindowsUpdates")

MANAGED_SERVICES = {
    "wuauserv": "Windows Update Service",
    "UsoSvc": "Update Orchestrator Service",
    "BITS": "Background Intelligent Transfer Service",
    "DoSvc": "Delivery Optimization"
}

REGISTRY_DEFAULT_MEDIA_COST_PATH = r"SOFTWARE\Microsoft\Windows NT\CurrentVersion\NetworkList\DefaultMediaCost"

COMMON_UPDATERS = [
    {
        "id": "google_update",
        "name": "Google Update",
        "description": "Auto-updates Chrome and Google products silently in background.",
        "executables": ["GoogleUpdate.exe"],
        "services": ["gupdate", "gupdatem"],
        "known_paths": [
            r"C:\Program Files (x86)\Google\Update\GoogleUpdate.exe",
            r"C:\Program Files\Google\Update\GoogleUpdate.exe",
            os.path.expandvars(r"%LOCALAPPDATA%\Google\Update\GoogleUpdate.exe")
        ]
    },
    {
        "id": "edge_update",
        "name": "Microsoft Edge Update",
        "description": "Background updater for Microsoft Edge browser.",
        "executables": ["MicrosoftEdgeUpdate.exe"],
        "services": ["edgeupdate", "edgeupdatem"],
        "known_paths": [
            r"C:\Program Files (x86)\Microsoft\EdgeUpdate\MicrosoftEdgeUpdate.exe",
            r"C:\Program Files\Microsoft\EdgeUpdate\MicrosoftEdgeUpdate.exe"
        ]
    },
    {
        "id": "onedrive_update",
        "name": "OneDrive Updater",
        "description": "Silent standalone updater for Microsoft OneDrive.",
        "executables": ["OneDriveStandaloneUpdater.exe"],
        "services": [],
        "known_paths": [
            os.path.expandvars(r"%LOCALAPPDATA%\Microsoft\OneDrive\OneDriveStandaloneUpdater.exe"),
            r"C:\Program Files\Microsoft OneDrive\OneDriveStandaloneUpdater.exe",
            r"C:\Program Files (x86)\Microsoft OneDrive\OneDriveStandaloneUpdater.exe"
        ]
    },
    {
        "id": "office_ctr",
        "name": "Office Click-to-Run",
        "description": "Microsoft 365 / Office background streaming and update service.",
        "executables": ["OfficeClickToRun.exe"],
        "services": ["ClickToRunSvc"],
        "known_paths": [
            r"C:\Program Files\Common Files\microsoft shared\ClickToRun\OfficeClickToRun.exe"
        ]
    },
    {
        "id": "adobe_arm",
        "name": "Adobe Acrobat Update",
        "description": "Adobe Acrobat / Reader automatic updater service.",
        "executables": ["AdobeARM.exe"],
        "services": ["AdobeARMservice"],
        "known_paths": [
            r"C:\Program Files (x86)\Common Files\Adobe\ARM\1.0\AdobeARM.exe"
        ]
    }
]


class WindowsUpdateManager:
    _instance = None

    def __init__(self, storage=None):
        from db.storage import Storage
        self.storage = storage or Storage.get_instance()
        self._ensure_initial_backup()

    @classmethod
    def get_instance(cls) -> "WindowsUpdateManager":
        if cls._instance is None:
            cls._instance = WindowsUpdateManager()
        return cls._instance

    def _ensure_initial_backup(self):
        """Creates initial baseline backup if not present."""
        if not self.storage.get_system_backup("services"):
            self.backup_services_state()
        if not self.storage.get_system_backup("metered_registry"):
            self.backup_metered_registry()

    # ==========================================
    # Service Management
    # ==========================================

    def get_service_status(self, service_name: str) -> Dict[str, Any]:
        """
        Returns status dict for a Windows service:
        {'exists': bool, 'status': 'RUNNING'|'STOPPED'|'PAUSED'|'UNKNOWN', 'start_type': 'AUTO'|'DEMAND'|'DISABLED'|'UNKNOWN'}
        """
        try:
            import win32service
            import win32serviceutil

            scm = win32service.OpenSCManager(None, None, win32service.SC_MANAGER_CONNECT)
            try:
                hs = win32service.OpenService(scm, service_name, win32service.SERVICE_QUERY_STATUS | win32service.SERVICE_QUERY_CONFIG)
                try:
                    status_info = win32service.QueryServiceStatus(hs)
                    config_info = win32service.QueryServiceConfig(hs)

                    status_map = {
                        win32service.SERVICE_STOPPED: "STOPPED",
                        win32service.SERVICE_START_PENDING: "STARTING",
                        win32service.SERVICE_STOP_PENDING: "STOPPING",
                        win32service.SERVICE_RUNNING: "RUNNING",
                        win32service.SERVICE_CONTINUE_PENDING: "RESUMING",
                        win32service.SERVICE_PAUSE_PENDING: "PAUSING",
                        win32service.SERVICE_PAUSED: "PAUSED"
                    }

                    start_map = {
                        win32service.SERVICE_AUTO_START: "AUTO",
                        win32service.SERVICE_DEMAND_START: "MANUAL",
                        win32service.SERVICE_DISABLED: "DISABLED",
                        win32service.SERVICE_BOOT_START: "BOOT",
                        win32service.SERVICE_SYSTEM_START: "SYSTEM"
                    }

                    return {
                        "exists": True,
                        "status": status_map.get(status_info[1], "UNKNOWN"),
                        "start_type": start_map.get(config_info[1], "UNKNOWN")
                    }
                finally:
                    win32service.CloseServiceHandle(hs)
            finally:
                win32service.CloseServiceHandle(scm)
        except Exception as e:
            # Fallback to sc.exe query if pywin32 service handle errors
            return self._query_service_sc(service_name)

    def _query_service_sc(self, service_name: str) -> Dict[str, Any]:
        try:
            cmd = ["sc", "query", service_name]
            result = subprocess.run(cmd, capture_output=True, text=True, timeout=3)
            out = result.stdout
            if "does not exist" in out.lower():
                return {"exists": False, "status": "NON_EXISTENT", "start_type": "UNKNOWN"}

            status = "STOPPED"
            if "RUNNING" in out:
                status = "RUNNING"
            elif "STOP_PENDING" in out:
                status = "STOPPING"
            elif "START_PENDING" in out:
                status = "STARTING"

            # Query config
            cmd_cfg = ["sc", "qc", service_name]
            res_cfg = subprocess.run(cmd_cfg, capture_output=True, text=True, timeout=3)
            cfg_out = res_cfg.stdout
            start_type = "UNKNOWN"
            if "AUTO_START" in cfg_out:
                start_type = "AUTO"
            elif "DEMAND_START" in cfg_out:
                start_type = "MANUAL"
            elif "DISABLED" in cfg_out:
                start_type = "DISABLED"

            return {"exists": True, "status": status, "start_type": start_type}
        except Exception as e:
            logger.warning(f"Error querying service {service_name} via sc: {e}")
            return {"exists": False, "status": "UNKNOWN", "start_type": "UNKNOWN"}

    def set_service_state(self, service_name: str, enable: bool) -> bool:
        """
        Enables (MANUAL + Start) or Disables (DISABLED + Stop) a service.
        """
        try:
            import win32service
            import win32serviceutil

            scm = win32service.OpenSCManager(None, None, win32service.SC_MANAGER_ALL_ACCESS)
            try:
                hs = win32service.OpenService(scm, service_name, win32service.SERVICE_ALL_ACCESS)
                try:
                    if enable:
                        # Change to manual and start
                        win32service.ChangeServiceConfig(
                            hs,
                            win32service.SERVICE_NO_CHANGE,
                            win32service.SERVICE_DEMAND_START,
                            win32service.SERVICE_NO_CHANGE,
                            None, None, 0, None, None, None, None
                        )
                        try:
                            win32service.StartService(hs, None)
                        except Exception:
                            pass # Service may already be started
                    else:
                        # Stop and change to disabled
                        try:
                            win32service.ControlService(hs, win32service.SERVICE_CONTROL_STOP)
                        except Exception:
                            pass
                        win32service.ChangeServiceConfig(
                            hs,
                            win32service.SERVICE_NO_CHANGE,
                            win32service.SERVICE_DISABLED,
                            win32service.SERVICE_NO_CHANGE,
                            None, None, 0, None, None, None, None
                        )
                    logger.info(f"Service {service_name} updated: enable={enable}")
                    return True
                finally:
                    win32service.CloseServiceHandle(hs)
            finally:
                win32service.CloseServiceHandle(scm)
        except Exception as e:
            logger.warning(f"pywin32 service config failed for {service_name}: {e}. Trying sc.exe...")
            # Fallback using sc.exe
            try:
                if enable:
                    subprocess.run(["sc", "config", service_name, "start=demand"], check=True, timeout=5)
                    subprocess.run(["sc", "start", service_name], timeout=5)
                else:
                    subprocess.run(["sc", "stop", service_name], timeout=5)
                    subprocess.run(["sc", "config", service_name, "start=disabled"], check=True, timeout=5)
                return True
            except Exception as sc_err:
                logger.error(f"Failed to set service state for {service_name}: {sc_err}")
                return False

    def get_all_managed_services_status(self) -> Dict[str, Dict[str, Any]]:
        result = {}
        for s_name, label in MANAGED_SERVICES.items():
            info = self.get_service_status(s_name)
            info["label"] = label
            result[s_name] = info
        return result

    def backup_services_state(self):
        """Saves current state of all managed services."""
        backup = {}
        for s_name in MANAGED_SERVICES:
            backup[s_name] = self.get_service_status(s_name)
        self.storage.save_system_backup("services", backup)
        logger.info(f"Services state backed up: {backup}")

    def restore_services_state(self) -> bool:
        """Restores services to their backed up state."""
        backup = self.storage.get_system_backup("services")
        if not backup:
            # Default to standard Windows defaults: Manual or Auto
            backup = {
                "wuauserv": {"start_type": "MANUAL", "status": "RUNNING"},
                "UsoSvc": {"start_type": "AUTO", "status": "RUNNING"},
                "BITS": {"start_type": "MANUAL", "status": "RUNNING"},
                "DoSvc": {"start_type": "AUTO", "status": "RUNNING"}
            }

        success = True
        for s_name, info in backup.items():
            start_type = info.get("start_type", "MANUAL")
            enable = (start_type in ("AUTO", "MANUAL"))
            if not self.set_service_state(s_name, enable):
                success = False
        return success

    # ==========================================
    # Registry Metered Connection Management
    # ==========================================

    def get_metered_status(self) -> Dict[str, bool]:
        """
        Reads HKLM DefaultMediaCost.
        Returns {'WiFi': bool, 'Ethernet': bool, 'Default': bool}
        Value 2 = Metered (True), 1 = Unmetered (False)
        """
        result = {"WiFi": False, "Ethernet": False, "Default": False}
        try:
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, REGISTRY_DEFAULT_MEDIA_COST_PATH, 0, winreg.KEY_READ) as key:
                for k in ["WiFi", "Ethernet", "Default"]:
                    try:
                        val, _ = winreg.QueryValueEx(key, k)
                        result[k] = (val == 2)
                    except FileNotFoundError:
                        pass
        except Exception as e:
            logger.warning(f"Error reading DefaultMediaCost registry key: {e}")
        return result

    def backup_metered_registry(self):
        status = self.get_metered_status()
        self.storage.save_system_backup("metered_registry", status)
        logger.info(f"Metered connection registry state backed up: {status}")

    def set_metered_connection(self, media_type: str, metered: bool) -> bool:
        """
        Sets Wi-Fi, Ethernet, or Default to metered (2) or unmetered (1).
        Requires Administrator privileges.
        """
        val = 2 if metered else 1
        try:
            with winreg.OpenKey(
                winreg.HKEY_LOCAL_MACHINE, 
                REGISTRY_DEFAULT_MEDIA_COST_PATH, 
                0, 
                winreg.KEY_SET_VALUE | winreg.KEY_WOW64_64KEY
            ) as key:
                winreg.SetValueEx(key, media_type, 0, winreg.REG_DWORD, val)
                logger.info(f"Registry DefaultMediaCost [{media_type}] set to {val}")
                return True
        except PermissionError:
            logger.error(f"Permission denied modifying DefaultMediaCost [{media_type}]. Must run elevated.")
            return False
        except Exception as e:
            logger.error(f"Failed to set DefaultMediaCost [{media_type}]: {e}")
            return False

    def restore_metered_registry(self) -> bool:
        """Restores metered connection settings to backed up or Windows default state."""
        backup = self.storage.get_system_backup("metered_registry") or {"WiFi": False, "Ethernet": False, "Default": False}
        success = True
        for media_type, is_metered in backup.items():
            if not self.set_metered_connection(media_type, is_metered):
                success = False
        return success

    # ==========================================
    # Background Silent Updaters Scanner
    # ==========================================

    def scan_background_updaters(self) -> List[Dict[str, Any]]:
        """
        Scans for installed silent background updaters and returns their detection & blocked status.
        """
        from core.firewall import FirewallManager
        fw = FirewallManager.get_instance()

        results = []
        for updater in COMMON_UPDATERS:
            found_paths = []
            for path in updater["known_paths"]:
                if os.path.exists(path):
                    found_paths.append(path)

            if found_paths:
                # Check firewall status for first found path
                primary_path = found_paths[0]
                block_status = fw.get_app_block_status(primary_path) if fw.is_available() else 0
                results.append({
                    "id": updater["id"],
                    "name": updater["name"],
                    "description": updater["description"],
                    "path": primary_path,
                    "all_paths": found_paths,
                    "is_blocked": block_status > 0,
                    "block_mode": block_status
                })

        return results

    def toggle_updater_block(self, updater_id: str, block: bool) -> bool:
        """Blocks or unblocks all discovered binaries for a given updater."""
        from core.firewall import FirewallManager
        fw = FirewallManager.get_instance()
        if not fw.is_available():
            return False

        for updater in COMMON_UPDATERS:
            if updater["id"] == updater_id:
                for path in updater["known_paths"]:
                    if os.path.exists(path):
                        if block:
                            fw.block_app(path, app_name=updater["name"], mode=1)
                        else:
                            fw.unblock_app(path)
                return True
        return False

    # ==========================================
    # Factory Reset
    # ==========================================

    def reset_all_to_defaults(self) -> Dict[str, Any]:
        """
        Performs full Windows Defaults restore:
        1. Restores Windows Update & background services
        2. Restores metered registry settings
        3. Removes all HajezNet firewall rules
        4. Clears all custom database rules
        """
        from core.firewall import FirewallManager
        fw = FirewallManager.get_instance()

        rules_removed = fw.remove_all_hajeznet_rules() if fw.is_available() else 0
        services_restored = self.restore_services_state()
        metered_restored = self.restore_metered_registry()
        self.storage.clear_all_rules()

        logger.info("One-Click Factory Reset completed.")
        return {
            "rules_removed": rules_removed,
            "services_restored": services_restored,
            "metered_restored": metered_restored
        }
