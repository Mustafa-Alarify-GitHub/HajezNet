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
import shutil
import logging
import subprocess
from datetime import datetime, timedelta
from typing import Dict, Any, List, Optional, Tuple

try:
    import winreg
except ImportError:
    winreg = None

logger = logging.getLogger("HajezNet.WindowsUpdates")

if sys.platform == "win32":
    MANAGED_SERVICES = {
        "wuauserv": "Windows Update Service",
        "UsoSvc": "Update Orchestrator Service",
        "BITS": "Background Intelligent Transfer Service",
        "DoSvc": "Delivery Optimization"
    }
elif sys.platform == "darwin":
    MANAGED_SERVICES = {
        "softwareupdate": "macOS Software Update Schedule",
        "auto_download": "macOS Background Auto-Download"
    }
else:
    MANAGED_SERVICES = {
        "apt-daily.timer": "APT Daily Update Timer",
        "apt-daily-upgrade.timer": "APT Auto-Upgrade Timer",
        "unattended-upgrades": "Unattended Upgrades Service",
        "packagekit": "PackageKit Background Daemon"
    }

REGISTRY_DEFAULT_MEDIA_COST_PATH = r"SOFTWARE\Microsoft\Windows NT\CurrentVersion\NetworkList\DefaultMediaCost"

if sys.platform == "win32":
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
elif sys.platform == "darwin":
    COMMON_UPDATERS = [
        {
            "id": "google_keystone",
            "name": "Google Software Update",
            "description": "macOS background updater for Google Chrome and Drive.",
            "executables": ["GoogleSoftwareUpdateAgent"],
            "services": [],
            "known_paths": [
                "/Library/Google/GoogleSoftwareUpdate/GoogleSoftwareUpdate.bundle/Contents/MacOS/GoogleSoftwareUpdateAgent",
                os.path.expanduser("~/Library/Google/GoogleSoftwareUpdate/GoogleSoftwareUpdate.bundle/Contents/MacOS/GoogleSoftwareUpdateAgent")
            ]
        },
        {
            "id": "ms_autoupdate",
            "name": "Microsoft AutoUpdate",
            "description": "Background updater for Microsoft Office & Edge on macOS.",
            "executables": ["Microsoft AutoUpdate"],
            "services": [],
            "known_paths": [
                "/Library/Application Support/Microsoft/MAU2.0/Microsoft AutoUpdate.app/Contents/MacOS/Microsoft AutoUpdate"
            ]
        }
    ]
else:
    COMMON_UPDATERS = [
        {
            "id": "snapd_refresh",
            "name": "Snapd Auto-Refresh",
            "description": "Ubuntu/Linux Snap package background auto-refresh daemon.",
            "executables": ["snapd"],
            "services": ["snapd"],
            "known_paths": ["/usr/lib/snapd/snapd"]
        },
        {
            "id": "fwupd",
            "name": "Firmware Update Daemon (fwupd)",
            "description": "Linux background firmware metadata & update downloader.",
            "executables": ["fwupd"],
            "services": ["fwupd"],
            "known_paths": ["/usr/libexec/fwupd/fwupd", "/usr/lib/fwupd/fwupd"]
        }
    ]


class WindowsUpdateManager:
    _instance = None

    def __init__(self, storage=None):
        from db.storage import Storage
        self.storage = storage or Storage.get_instance()


    @classmethod
    def get_instance(cls) -> "WindowsUpdateManager":
        if cls._instance is None:
            cls._instance = WindowsUpdateManager()
        return cls._instance

    def get_service_status(self, service_name: str) -> Dict[str, Any]:
        """
        Returns status dict for an OS update service across Windows, Linux, and macOS:
        {'exists': bool, 'status': 'RUNNING'|'STOPPED'|'PAUSED'|'UNKNOWN', 'start_type': 'AUTO'|'MANUAL'|'DISABLED'|'UNKNOWN'}
        """
        if sys.platform != "win32":
            return self._get_posix_service_status(service_name)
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

                    delayed = bool(win32service.QueryServiceConfig2(hs, win32service.SERVICE_CONFIG_DELAYED_AUTO_START_INFO)) if config_info[1] == win32service.SERVICE_AUTO_START else False
                    return {
                        "delayed": delayed,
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

            status = "STOPPED" if "STOPPED" in out else "UNKNOWN"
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
        if service_name not in MANAGED_SERVICES:
            return False
        original = self.get_service_status(service_name)
        if (original["status"] not in ("RUNNING", "STOPPED")
                or original["start_type"] not in ("AUTO", "MANUAL", "DISABLED")
                or (original["start_type"] == "AUTO" and "delayed" not in original)):
            return False
        self.storage.remember_original("service/" + service_name, original)
        return self._apply_service(service_name, {
            "start_type": "MANUAL" if enable else "DISABLED",
            "status": "RUNNING" if enable else "STOPPED"
        })

    def _get_posix_service_status(self, service_name: str) -> Dict[str, Any]:
        if sys.platform == "darwin":
            try:
                if service_name == "softwareupdate":
                    res = subprocess.run(["softwareupdate", "--schedule"], capture_output=True, text=True, timeout=3)
                    is_on = "turned on" in (res.stdout or "").lower()
                    return {"exists": True, "status": "RUNNING" if is_on else "STOPPED",
                            "start_type": "AUTO" if is_on else "DISABLED", "delayed": False}
                res = subprocess.run(
                    ["defaults", "read", "/Library/Preferences/com.apple.SoftwareUpdate", "AutomaticDownload"],
                    capture_output=True, text=True, timeout=3
                )
                is_on = (res.stdout or "").strip() == "1"
                return {"exists": True, "status": "RUNNING" if is_on else "STOPPED",
                        "start_type": "AUTO" if is_on else "DISABLED", "delayed": False}
            except Exception:
                return {"exists": False, "status": "UNKNOWN", "start_type": "UNKNOWN", "delayed": False}

        # Linux systemd
        if not shutil.which("systemctl"):
            return {"exists": False, "status": "UNKNOWN", "start_type": "UNKNOWN", "delayed": False}
        try:
            active = subprocess.run(["systemctl", "is-active", service_name], capture_output=True, text=True, timeout=3)
            enabled = subprocess.run(["systemctl", "is-enabled", service_name], capture_output=True, text=True, timeout=3)
            en_out = (enabled.stdout or "").strip().lower()
            if "not-found" in en_out or (active.returncode != 0 and "not-found" in (active.stderr or "").lower()):
                return {"exists": False, "status": "NON_EXISTENT", "start_type": "UNKNOWN", "delayed": False}
            status = "RUNNING" if (active.stdout or "").strip().lower() == "active" else "STOPPED"
            start_type = "DISABLED" if en_out in ("disabled", "masked") else ("AUTO" if en_out == "enabled" else "MANUAL")
            return {"exists": True, "status": status, "start_type": start_type, "delayed": False}
        except Exception:
            return {"exists": False, "status": "UNKNOWN", "start_type": "UNKNOWN", "delayed": False}

    def _apply_service(self, name, target):
        if sys.platform != "win32":
            return self._apply_posix_service(name, target)
        import win32serviceutil
        import win32service
        modes = {"AUTO": "auto", "MANUAL": "demand", "DISABLED": "disabled"}
        try:
            mode = modes[target["start_type"]]
            if mode == "auto" and target.get("delayed"):
                mode = "delayed-auto"
            current = self.get_service_status(name)
            running = target["status"] == "RUNNING"
            if target["status"] not in ("STOPPED", "RUNNING"):
                return False
            if not running and current["status"] != "STOPPED":
                win32serviceutil.StopService(name)
                win32serviceutil.WaitForServiceStatus(name, win32service.SERVICE_STOPPED, 10)
            if (current["start_type"] != target["start_type"]
                    or ("delayed" in target and current.get("delayed") != target["delayed"])):
                subprocess.run(["sc.exe", "config", name, "start=", mode], check=True,
                               capture_output=True, timeout=10, creationflags=subprocess.CREATE_NO_WINDOW)
            if running and current["status"] != "RUNNING":
                win32serviceutil.StartService(name)
                win32serviceutil.WaitForServiceStatus(name, win32service.SERVICE_RUNNING, 10)
            after = self.get_service_status(name)
            return (after["status"] == target["status"] and after["start_type"] == target["start_type"]
                    and ("delayed" not in target or after.get("delayed") == target["delayed"]))
        except Exception:
            logger.exception("Service operation failed for %s", name)
            return False

    def get_all_managed_services_status(self) -> Dict[str, Dict[str, Any]]:
        result = {}
        for s_name, label in MANAGED_SERVICES.items():
            info = self.get_service_status(s_name)
            info["label"] = label
            result[s_name] = info
        return result

    def _apply_posix_service(self, name: str, target: Dict[str, Any]) -> bool:
        enable = target.get("status") == "RUNNING"
        try:
            if sys.platform == "darwin":
                if name == "softwareupdate":
                    subprocess.run(["softwareupdate", "--schedule", "on" if enable else "off"], check=True, capture_output=True, timeout=10)
                    return True
                subprocess.run(
                    ["defaults", "write", "/Library/Preferences/com.apple.SoftwareUpdate",
                     "AutomaticDownload", "-bool", "TRUE" if enable else "FALSE"],
                    check=True, capture_output=True, timeout=10
                )
                return True
            if shutil.which("systemctl"):
                if enable:
                    subprocess.run(["systemctl", "unmask", name], capture_output=True, timeout=10)
                    subprocess.run(["systemctl", "enable", "--now", name], check=True, capture_output=True, timeout=10)
                else:
                    subprocess.run(["systemctl", "disable", "--now", name], check=True, capture_output=True, timeout=10)
                return True
        except Exception:
            logger.exception("POSIX service operation failed for %s", name)
        return False

    def get_metered_status(self) -> Dict[str, bool]:
        """
        Reads metered network status across Windows (DefaultMediaCost), Linux (nmcli), and macOS.
        """
        result = {"WiFi": False, "Ethernet": False, "Default": False}
        if sys.platform != "win32":
            if sys.platform.startswith("linux") and shutil.which("nmcli"):
                try:
                    res = subprocess.run(
                        ["nmcli", "-t", "-f", "TYPE,METERED", "connection", "show", "--active"],
                        capture_output=True, text=True, timeout=3
                    )
                    for line in res.stdout.splitlines():
                        parts = line.split(":")
                        if len(parts) >= 2:
                            ctype, mval = parts[0].lower(), parts[1].lower()
                            is_m = mval in ("yes", "guess-yes")
                            if "wireless" in ctype or "wifi" in ctype:
                                result["WiFi"] = is_m
                            elif "ethernet" in ctype:
                                result["Ethernet"] = is_m
                except Exception:
                    pass
            return result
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

    def _write_cost(self, media, value, remember=False):
        if sys.platform != "win32":
            if sys.platform.startswith("linux") and shutil.which("nmcli"):
                try:
                    res = subprocess.run(["nmcli", "-t", "-f", "NAME,TYPE", "connection", "show", "--active"],
                                         capture_output=True, text=True, timeout=3)
                    target_type = "wireless" if media == "WiFi" else "ethernet"
                    val_str = "yes" if value == 2 else ("no" if value == 1 else "unknown")
                    for line in res.stdout.splitlines():
                        if ":" in line:
                            cname, ctype = line.split(":", 1)
                            if target_type in ctype.lower():
                                if remember:
                                    self.storage.remember_original("cost/" + media, {"value": None})
                                subprocess.run(["nmcli", "connection", "modify", cname, "connection.metered", val_str],
                                               check=True, capture_output=True, timeout=5)
                                return True
                except Exception:
                    logger.exception("Could not change Linux metered setting for %s", media)
            return False
        try:
            access = winreg.KEY_QUERY_VALUE | winreg.KEY_SET_VALUE | winreg.KEY_WOW64_64KEY
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, REGISTRY_DEFAULT_MEDIA_COST_PATH, 0, access) as key:
                try:
                    current, kind = winreg.QueryValueEx(key, media)
                    if kind != winreg.REG_DWORD:
                        return False
                except FileNotFoundError:
                    current = None
                if current == value:
                    return True
                if remember:
                    self.storage.remember_original("cost/" + media, {"value": current})
                if value is None:
                    winreg.DeleteValue(key, media)
                    try:
                        winreg.QueryValueEx(key, media)
                    except FileNotFoundError:
                        return True
                    return False
                winreg.SetValueEx(key, media, 0, winreg.REG_DWORD, value)
                return winreg.QueryValueEx(key, media) == (value, winreg.REG_DWORD)
        except OSError:
            logger.exception("Could not change network cost for %s", media)
            return False

    def set_metered_connection(self, media_type: str, metered: bool) -> bool:
        return media_type in ("WiFi", "Ethernet") and self._write_cost(media_type, 2 if metered else 1, True)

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
                block_status = fw.get_app_block_status(primary_path, "updater") if fw.is_available() else 0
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
                            if not fw.block_app(path, app_name=updater["name"], mode=1, source="updater"):
                                return False
                        else:
                            if not fw.unblock_app(path, source="updater"):
                                return False
                return True
        return False

    # ==========================================
    # Factory Reset
    # ==========================================

    def reset_all_to_defaults(self, include_legacy=False):
        from core.firewall import FirewallManager
        self.storage.deactivate_network_rules()
        errors = []
        try:
            removed = FirewallManager.get_instance().remove_all_hajeznet_rules()
        except Exception as exc:
            removed = 0
            errors.append(f"Windows Firewall ({exc})")

        if not errors:
            self.storage.record_reset_removals()

        for group, prefix, names in (("services", "service/", MANAGED_SERVICES),
                                     ("metered_registry", "cost/", ("WiFi", "Ethernet", "Default"))):
            legacy = self.storage.get_system_backup(group) or {}
            for name in names:
                key = prefix + name
                original = self.storage.get_system_backup(key)
                use_legacy = include_legacy and name in legacy
                if original is None and not use_legacy:
                    continue
                if use_legacy:
                    old = legacy[name]
                    if group == "services" and not old.get("exists"):
                        if original is None:
                            del legacy[name]
                            self.storage.save_system_backup(group, legacy)
                            continue
                        use_legacy = False
                    if use_legacy:
                        original = old if group == "services" else {"value": 2 if old else 1}
                ok = (self._apply_service(name, original) if group == "services"
                      else self._write_cost(name, original["value"]))
                if ok:
                    self.storage.forget_original(key)
                    if use_legacy:
                        del legacy[name]
                        self.storage.save_system_backup(group, legacy)
                else:
                    errors.append(name)
        return removed, errors
