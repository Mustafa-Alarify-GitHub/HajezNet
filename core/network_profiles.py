"""
HajezNet - Network Profiles & Wi-Fi SSID Detection Module
Detects current connection (SSID or Ethernet), manages Hotspot profiles,
and triggers automatic Whitelist Mode / bandwidth caps.
"""

import sys
import shutil
import subprocess
import logging
import psutil
from typing import Optional, Dict, Any, List

logger = logging.getLogger("HajezNet.NetworkProfiles")


class NetworkProfileManager:
    _instance = None

    def __init__(self, storage=None):
        from db.storage import Storage
        self.storage = storage or Storage.get_instance()
        self._last_ssid: Optional[str] = None

    @classmethod
    def get_instance(cls) -> "NetworkProfileManager":
        if cls._instance is None:
            cls._instance = NetworkProfileManager()
        return cls._instance

    def get_current_connection(self) -> Dict[str, Any]:
        """
        Determines current network medium and SSID (if Wi-Fi).
        Returns:
            {
                'medium': 'WiFi' | 'Ethernet' | 'Disconnected',
                'ssid': str (SSID name or 'Ethernet' or 'None'),
                'is_hotspot': bool,
                'ip_address': str
            }
        """
        wifi_ssid = self._get_wifi_ssid()
        if wifi_ssid:
            profile = self.storage.get_network_profile(wifi_ssid)
            is_hotspot = bool(profile.get("is_hotspot", 0)) if profile else False
            return {
                "medium": "WiFi",
                "ssid": wifi_ssid,
                "is_hotspot": is_hotspot,
                "ip_address": self._get_primary_ip()
            }

        # Check Ethernet
        if self._is_ethernet_active():
            profile = self.storage.get_network_profile("Ethernet")
            is_hotspot = bool(profile.get("is_hotspot", 0)) if profile else False
            return {
                "medium": "Ethernet",
                "ssid": "Ethernet",
                "is_hotspot": is_hotspot,
                "ip_address": self._get_primary_ip()
            }

        return {
            "medium": "Disconnected",
            "ssid": "None",
            "is_hotspot": False,
            "ip_address": "127.0.0.1"
        }

    def _get_wifi_ssid(self) -> Optional[str]:
        """Retrieves the connected Wi-Fi SSID across Windows, Linux, and macOS."""
        flags = subprocess.CREATE_NO_WINDOW if hasattr(subprocess, "CREATE_NO_WINDOW") else 0
        try:
            if sys.platform == "win32":
                res = subprocess.run(
                    ["netsh", "wlan", "show", "interfaces"],
                    capture_output=True, text=True, timeout=2, creationflags=flags
                )
                for line in res.stdout.splitlines():
                    line = line.strip()
                    if line.startswith("SSID") and not line.startswith("SSID name") and not line.startswith("BSSID"):
                        parts = line.split(":", 1)
                        if len(parts) == 2 and parts[1].strip():
                            return parts[1].strip()
                return None

            if sys.platform == "darwin":
                for iface in ("en0", "en1"):
                    res = subprocess.run(
                        ["networksetup", "-getairportnetwork", iface],
                        capture_output=True, text=True, timeout=2
                    )
                    out = (res.stdout or "").strip()
                    if "Current Wi-Fi Network:" in out:
                        ssid = out.split("Current Wi-Fi Network:", 1)[1].strip()
                        if ssid:
                            return ssid
                return None

            # Linux: prefer nmcli, fall back to iwgetid
            if shutil.which("nmcli"):
                res = subprocess.run(
                    ["nmcli", "-t", "-f", "ACTIVE,SSID", "dev", "wifi"],
                    capture_output=True, text=True, timeout=2
                )
                for line in res.stdout.splitlines():
                    if line.startswith("yes:"):
                        ssid = line.split(":", 1)[1].strip()
                        if ssid:
                            return ssid
            if shutil.which("iwgetid"):
                res = subprocess.run(["iwgetid", "-r"], capture_output=True, text=True, timeout=2)
                ssid = (res.stdout or "").strip()
                if ssid:
                    return ssid
        except Exception as e:
            logger.debug(f"Failed to query Wi-Fi SSID: {e}")
        return None

    def _is_ethernet_active(self) -> bool:
        """Checks if an Ethernet adapter has an active link and an assigned IP."""
        try:
            stats = psutil.net_if_stats()
            addrs = psutil.net_if_addrs()

            for iface_name, stat in stats.items():
                if stat.isup and ("ethernet" in iface_name.lower() or "local area connection" in iface_name.lower()):
                    iface_addrs = addrs.get(iface_name, [])
                    for a in iface_addrs:
                        if a.family.name == "AF_INET" and not a.address.startswith("169.254.") and not a.address.startswith("127."):
                            return True

            # If any non-loopback adapter is up with valid IP
            for iface_name, iface_addrs in addrs.items():
                if "loopback" not in iface_name.lower() and "vethernet" not in iface_name.lower():
                    for a in iface_addrs:
                        if a.family.name == "AF_INET" and not a.address.startswith("169.254.") and not a.address.startswith("127."):
                            return True
        except Exception as e:
            logger.debug(f"Failed to check Ethernet status: {e}")
        return False

    def _get_primary_ip(self) -> str:
        try:
            addrs = psutil.net_if_addrs()
            stats = psutil.net_if_stats()
            for iface, if_stat in stats.items():
                if if_stat.isup:
                    for addr in addrs.get(iface, []):
                        if addr.family.name == "AF_INET" and not addr.address.startswith("127.") and not addr.address.startswith("169.254."):
                            return addr.address
        except Exception:
            pass
        return "127.0.0.1"

    def check_and_apply_auto_profile(self) -> Dict[str, Any]:
        """
        Periodically called to detect SSID switch.
        If SSID changed and is configured as Hotspot, signals that Whitelist Mode should engage.
        """
        conn = self.get_current_connection()
        curr_ssid = conn["ssid"]
        changed = (curr_ssid != self._last_ssid)
        self._last_ssid = curr_ssid

        return {
            "changed": changed,
            "connection": conn,
            "should_whitelist": conn["is_hotspot"]
        }
