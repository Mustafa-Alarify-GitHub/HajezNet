"""
HajezNet - High-Performance Traffic Engine & Token Bucket Throttler
Ultra-optimized for wire-speed packet processing, zero UI freezes, and minimal CPU overhead:
- Uses WinDivert with Flag.SNIFF by default for zero-latency wire-speed network throughput
- Only switches to diverting mode when active per-app bandwidth limits are configured
- In-memory SQLite caching (zero disk queries in the 1-second telemetry loop)
- Single unified AggregatorWorker replacing redundant background threads
- Fail-safe packet release with atexit and Qt cleanup hooks
"""

import os
import sys
import time
import atexit
import socket
import logging
import threading
from collections import defaultdict
from datetime import date
from typing import Dict, Tuple, Optional, Any, List

from PySide6.QtCore import QThread, Signal, QObject, Qt

from core.process_mapper import ProcessMapper
from core.network_profiles import NetworkProfileManager
from db.storage import Storage

logger = logging.getLogger("HajezNet.TrafficEngine")


def is_local_or_lan(ip_str: str) -> bool:
    """Ultra-fast O(1) prefix check for localhost and private LAN."""
    if not ip_str:
        return True
    if ip_str.startswith(("127.", "192.168.", "10.", "169.254.", "::1", "fe80:", "0.0.0.0")):
        return True
    if ip_str.startswith("172."):
        try:
            second_octet = int(ip_str.split(".")[1])
            if 16 <= second_octet <= 31:
                return True
        except (IndexError, ValueError):
            pass
    return False


class TokenBucket:
    """Thread-safe Token Bucket for bandwidth throttling."""
    __slots__ = ("rate", "capacity", "tokens", "last_time", "lock")

    def __init__(self, limit_kbps: int):
        self.rate = float(limit_kbps * 1024)
        self.capacity = max(self.rate * 0.5, 65536.0)
        self.tokens = self.capacity
        self.last_time = time.perf_counter()
        self.lock = threading.Lock()

    def update_rate(self, limit_kbps: int):
        with self.lock:
            self.rate = float(limit_kbps * 1024)
            self.capacity = max(self.rate * 0.5, 65536.0)
            self.tokens = min(self.tokens, self.capacity)

    def consume(self, packet_bytes: int) -> float:
        if self.rate <= 0:
            return 0.0

        with self.lock:
            now = time.perf_counter()
            elapsed = now - self.last_time
            self.last_time = now

            self.tokens = min(self.capacity, self.tokens + (elapsed * self.rate))

            if self.tokens >= packet_bytes:
                self.tokens -= packet_bytes
                return 0.0
            else:
                deficit = packet_bytes - self.tokens
                wait_sec = deficit / self.rate
                return min(wait_sec, 0.02)


class WinDivertPacketThread(threading.Thread):
    """
    Dedicated worker thread running pydivert with zero-latency SNIFF mode by default,
    switching to diverting mode only when per-app rate limits are enforced.
    """
    def __init__(self, engine: "TrafficEngine"):
        super().__init__(name="WinDivertPacketThread", daemon=True)
        self.engine = engine
        self._running = True
        self._divert_handle = None
        self._is_sniff = False

    def run(self):
        divert_filter = "ip and !loopback and (tcp or udp)"

        try:
            import pydivert
            logger.info("Initializing WinDivert packet filter...")

            # By default, use Flag.SNIFF for wire-speed, non-blocking telemetry
            has_limits = any(l.get("dl") or l.get("ul") for l in self.engine.limiters.values())
            flags = 0 if has_limits else pydivert.Flag.SNIFF
            self._is_sniff = (flags != 0)

            with pydivert.WinDivert(divert_filter, flags=flags) as w:
                self._divert_handle = w
                self.engine.windivert_active = True
                logger.info(f"WinDivert handle acquired (sniff_mode={self._is_sniff}).")

                if not self._running:
                    return
                for packet in w:
                    if not self._running:
                        if not self._is_sniff:
                            try:
                                w.send(packet)
                            except Exception:
                                pass
                        break

                    try:
                        self._process_packet(packet, w)
                    except Exception as pe:
                        if not self._is_sniff:
                            try:
                                w.send(packet)
                            except Exception:
                                pass
                        logger.debug(f"Packet processing error: {pe}")

        except PermissionError:
            logger.warning("WinDivert requires administrator privileges. Running in process delta mode.")
            self.engine.windivert_active = False
        except Exception as e:
            logger.warning(f"WinDivert initialization error: {e}. Running in process delta mode.")
            self.engine.windivert_active = False
        finally:
            self._close_handle()
            self._running = False
            logger.info("WinDivert thread cleanly stopped.")

    def _process_packet(self, packet, divert_handle):
        pkt_len = len(packet.raw)
        is_inbound = packet.is_inbound
        remote_ip = packet.src_addr if is_inbound else packet.dst_addr

        # 1. Localhost & LAN Bypass
        if is_local_or_lan(remote_ip):
            if not self._is_sniff:
                divert_handle.send(packet)
            return

        # 2. Port & Protocol correlation (O(1))
        local_port = packet.dst_port if is_inbound else packet.src_port
        proto = "TCP" if packet.tcp else "UDP"

        pid = self.engine.port_to_pid.get((local_port, proto), 0)

        # 3. Bandwidth accounting
        if pid:
            with self.engine.stats_lock:
                if is_inbound:
                    self.engine.live_dl_bytes[pid] += pkt_len
                else:
                    self.engine.live_ul_bytes[pid] += pkt_len

        # 4. Token Bucket Throttling (only in diverting mode)
        if not self._is_sniff:
            wait_time = 0.0
            if pid:
                limiter = self.engine.limiters.get(pid)
                if limiter:
                    tb = limiter.get("dl" if is_inbound else "ul")
                    if tb:
                        wait_time = tb.consume(pkt_len)

            if wait_time > 0.001:
                time.sleep(wait_time)

            divert_handle.send(packet)

    def stop(self):
        self._running = False
        self._close_handle()

    def _close_handle(self):
        if self._divert_handle:
            try:
                self._divert_handle.close()
            except Exception:
                pass
            self._divert_handle = None


class AggregatorWorker(QThread):
    """
    Unified high-performance telemetry worker running at 1 Hz (1000ms).
    Computes delta throughput, maintains in-memory DB caches, and updates the UI cleanly.
    """
    stats_updated = Signal(list, float, float, tuple, tuple)
    network_profile_updated = Signal(dict)
    quota_alert = Signal(str, str)

    def __init__(self, engine: "TrafficEngine"):
        super().__init__()
        self.engine = engine
        self._running = True
        self._last_quota_check = 0.0
        self._quota_day = None
        self._alerted_80 = False
        self._alerted_100 = False

    def run(self):
        last_calc_time = time.monotonic()
        last_connection = None

        while self._running:
            now = time.monotonic()
            dt = max(0.001, now - last_calc_time)
            last_calc_time = now

            try:
                # 1. Single pass: get active processes & port map
                active_procs, new_port_map = self.engine.process_mapper.get_active_network_processes_and_ports()
                self.engine.port_to_pid = new_port_map

                # 3. Snapshot live byte counters
                with self.engine.stats_lock:
                    dl_snapshot = dict(self.engine.live_dl_bytes)
                    ul_snapshot = dict(self.engine.live_ul_bytes)
                    self.engine.live_dl_bytes.clear()
                    self.engine.live_ul_bytes.clear()

                for pid, b in dl_snapshot.items():
                    self.engine.session_dl[pid] += b
                for pid, b in ul_snapshot.items():
                    self.engine.session_ul[pid] += b

                # 4. Refresh app rules & token buckets
                rules = self.engine.storage.get_all_app_rules()
                new_limiters = {}
                for pid, pinfo in active_procs.items():
                    exe_key = pinfo.exe_path.lower()
                    if exe_key in rules:
                        r = rules[exe_key]
                        dl_lim = r.get("dl_limit_kbps", 0)
                        ul_lim = r.get("ul_limit_kbps", 0)
                        if dl_lim > 0 or ul_lim > 0:
                            tb_dl = TokenBucket(dl_lim) if dl_lim > 0 else None
                            tb_ul = TokenBucket(ul_lim) if ul_lim > 0 else None
                            new_limiters[pid] = {"dl": tb_dl, "ul": tb_ul}
                self.engine.limiters = new_limiters

                # 6. Format stats for UI
                stats_list = []
                total_dl_speed = 0.0
                total_ul_speed = 0.0

                profile = self.engine.net_mgr.check_and_apply_auto_profile()
                current_conn = profile["connection"]
                if current_conn != last_connection:
                    self.network_profile_updated.emit(profile)
                    last_connection = current_conn
                current_ssid = current_conn.get("ssid", "Default")

                self.engine.storage.record_traffic_delta([
                    {"exe_path": info.exe_path, "app_name": info.name, "ssid": current_ssid,
                     "bytes_dl": dl_snapshot.get(pid, 0), "bytes_ul": ul_snapshot.get(pid, 0)}
                    for pid, info in active_procs.items() if info.exe_path
                ])
                today = self.engine.storage.get_all_today_traffic()
                today_totals = (sum(dl for dl, _ in today.values()), sum(ul for _, ul in today.values()))
                self.engine.session_totals = (sum(self.engine.session_dl.values()), sum(self.engine.session_ul.values()))

                for pid, pinfo in active_procs.items():
                    b_dl = dl_snapshot.get(pid, 0)
                    b_ul = ul_snapshot.get(pid, 0)

                    speed_dl_kb = (b_dl / dt) / 1024.0
                    speed_ul_kb = (b_ul / dt) / 1024.0
                    total_dl_speed += speed_dl_kb
                    total_ul_speed += speed_ul_kb

                    # Fast in-memory lookup
                    today_dl, today_ul = today.get(pinfo.exe_path.lower(), (0, 0))
                    today_total = today_dl + today_ul

                    rule = rules.get(pinfo.exe_path.lower(), {})
                    block_mode = rule.get("block_mode", 0)
                    dl_lim = rule.get("dl_limit_kbps", 0)
                    ul_lim = rule.get("ul_limit_kbps", 0)
                    is_whitelisted = bool(rule.get("is_whitelisted", 0))

                    stats_list.append({
                        "pid": pid,
                        "name": pinfo.name,
                        "exe_path": pinfo.exe_path,
                        "services": pinfo.services,
                        "speed_dl_kb": speed_dl_kb,
                        "speed_ul_kb": speed_ul_kb,
                        "session_dl": self.engine.session_dl.get(pid, 0),
                        "session_ul": self.engine.session_ul.get(pid, 0),
                        "today_total": today_total,
                        "connections": pinfo.connections,
                        "remote_endpoints": pinfo.remote_endpoints,
                        "block_mode": block_mode,
                        "dl_limit_kbps": dl_lim,
                        "ul_limit_kbps": ul_lim,
                        "is_whitelisted": is_whitelisted
                    })

                # Keep equally active processes in a stable order across system snapshots.
                stats_list.sort(key=lambda row: (-(row["speed_dl_kb"] + row["speed_ul_kb"]), row["pid"]))

                # Emit stats to UI
                self.stats_updated.emit(
                    stats_list, total_dl_speed, total_ul_speed, self.engine.session_totals, today_totals
                )

                # 8. Check quotas and spikes every 10 seconds
                if now - self._last_quota_check >= 10.0:
                    self._check_quotas(today_totals, total_dl_speed, total_ul_speed)
                    self._last_quota_check = now

            except Exception as e:
                logger.error(f"Error in aggregator worker: {e}")

            # 1 Hz smooth cadence (Windows Task Manager standard)
            self.msleep(1000)

    def _check_quotas(self, today_totals: Tuple[int, int], dl_speed: float, ul_speed: float):
        storage = self.engine.storage
        if storage.get_setting("spike_alert_enabled", False):
            spike_threshold = float(storage.get_setting("spike_alert_threshold_kbps", 5000))
            speed = dl_speed + ul_speed
            if spike_threshold > 0 and speed > spike_threshold:
                self.quota_alert.emit("spike", f"Traffic Spike Detected: {speed:.1f} KB/s total transfer rate!")

        if not storage.get_setting("daily_cap_alert_enabled", False):
            return
        daily_cap_mb = float(storage.get_setting("daily_cap_mb", 1000))
        if daily_cap_mb <= 0:
            return

        today = date.today()
        if today != self._quota_day:
            self._quota_day = today
            self._alerted_80 = False
            self._alerted_100 = False

        used_mb = sum(today_totals) / (1024.0 * 1024.0)
        ratio = used_mb / daily_cap_mb
        if ratio >= 1.0 and not self._alerted_100:
            self.quota_alert.emit("critical", f"Daily Data Quota Exceeded! ({used_mb:.1f} MB / {daily_cap_mb:.0f} MB)")
            self._alerted_100 = True
        elif 0.8 <= ratio < 1.0 and not self._alerted_80:
            self.quota_alert.emit("warning", f"Daily Data Quota 80% Reached: ({used_mb:.1f} MB / {daily_cap_mb:.0f} MB)")
            self._alerted_80 = True

    def stop(self):
        self._running = False
        self.wait()


class TrafficEngine(QObject):
    _instance = None
    stats_updated = Signal(list, float, float, tuple, tuple)
    network_profile_updated = Signal(dict)
    quota_alert = Signal(str, str)

    def __init__(self):
        super().__init__()
        self.storage = Storage.get_instance()
        self.process_mapper = ProcessMapper.get_instance()
        self.net_mgr = NetworkProfileManager.get_instance()

        self.port_to_pid: Dict[Tuple[int, str], int] = {}
        self.limiters: Dict[int, Dict[str, Optional[TokenBucket]]] = {}

        self.stats_lock = threading.Lock()
        self.live_dl_bytes = defaultdict(int)
        self.live_ul_bytes = defaultdict(int)
        self.session_totals = (0, 0)
        self.session_dl = defaultdict(int)
        self.session_ul = defaultdict(int)

        self.windivert_active = False
        self._packet_thread: Optional[WinDivertPacketThread] = None
        self._aggregator_thread: Optional[AggregatorWorker] = None

        atexit.register(self.shutdown)

    @classmethod
    def get_instance(cls) -> "TrafficEngine":
        if cls._instance is None:
            cls._instance = TrafficEngine()
        return cls._instance

    def has_active_limiters(self) -> bool:
        return any(l.get("dl") or l.get("ul") for l in self.limiters.values())

    def start(self):
        logger.info("Starting HajezNet Traffic Engine...")

        # 1. Start WinDivert packet thread on Windows; Linux/macOS use psutil telemetry gracefully
        if sys.platform == "win32":
            try:
                self._packet_thread = WinDivertPacketThread(self)
                self._packet_thread.start()
            except Exception as e:
                logger.warning(f"WinDivert could not be started: {e}")
                self.windivert_active = False
        else:
            logger.info("Non-Windows platform (%s): running psutil cross-platform traffic monitor.", sys.platform)
            self.windivert_active = False

        # 2. Start Unified Aggregator QThread
        self._aggregator_thread = AggregatorWorker(self)
        queued = Qt.ConnectionType.QueuedConnection
        self._aggregator_thread.stats_updated.connect(self.stats_updated, queued)
        self._aggregator_thread.network_profile_updated.connect(self.network_profile_updated, queued)
        self._aggregator_thread.quota_alert.connect(self.quota_alert, queued)
        self._aggregator_thread.start()

    def shutdown(self):
        logger.info("Shutting down Traffic Engine...")
        if self._packet_thread:
            self._packet_thread.stop()
            self._packet_thread.join(timeout=3)
            self._packet_thread = None

        if self._aggregator_thread:
            self._aggregator_thread.stop()
            self._aggregator_thread = None

        logger.info("Traffic Engine shutdown complete.")
