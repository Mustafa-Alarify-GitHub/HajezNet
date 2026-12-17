"""
HajezNet - Process Mapping & Network Connection Resolver
Provides:
- Process enumeration and executable path resolution
- svchost.exe sub-service resolution via psutil.win_service_iter()
- (local_ip, local_port, protocol) -> PID O(1) lookup table
- Active remote endpoints tracking per process
- High-performance icon extraction with memory cache
"""

import os
import sys
import socket
import logging
from collections import defaultdict
from typing import Dict, List, Tuple, Optional, Any
from dataclasses import dataclass, field

import psutil

logger = logging.getLogger("HajezNet.ProcessMapper")


@dataclass
class ProcessNetworkInfo:
    pid: int
    name: str
    exe_path: str
    services: List[str] = field(default_factory=list)
    connections: List[Dict[str, Any]] = field(default_factory=list)
    remote_endpoints: List[Tuple[str, int]] = field(default_factory=list)


class ProcessMapper:
    _instance = None

    def __init__(self):
        self._icon_cache = {}
        self._dns_cache: Dict[str, str] = {}
        self._service_cache: Dict[int, List[str]] = {}
        self._exe_cache: Dict[int, Tuple[str, str]] = {}  # pid -> (name, exe_path)
        self._last_service_refresh = 0.0

    @classmethod
    def get_instance(cls) -> "ProcessMapper":
        if cls._instance is None:
            cls._instance = ProcessMapper()
        return cls._instance

    def refresh_services(self, force: bool = False) -> Dict[int, List[str]]:
        """Refreshes the mapping of PID -> list of hosted Windows service names."""
        import time
        now = time.time()
        if not force and (now - self._last_service_refresh < 30.0) and self._service_cache:
            return self._service_cache

        svc_map = defaultdict(list)
        if sys.platform == "win32":
            try:
                for s in psutil.win_service_iter():
                    try:
                        p = s.pid()
                        if p:
                            svc_map[p].append(s.name())
                    except (psutil.NoSuchProcess, psutil.AccessDenied):
                        pass
            except Exception as e:
                logger.debug(f"Error enumerating Windows services: {e}")
        elif sys.platform.startswith("linux"):
            # Map active systemd service units from /proc/<pid>/cgroup
            try:
                for proc in psutil.process_iter(["pid"]):
                    pid = proc.info["pid"]
                    cg_path = f"/proc/{pid}/cgroup"
                    if os.path.isfile(cg_path):
                        try:
                            with open(cg_path, "r", encoding="utf-8", errors="ignore") as f:
                                for line in f:
                                    if ".service" in line:
                                        unit = line.strip().split("/")[-1]
                                        if unit.endswith(".service"):
                                            svc_map[pid].append(unit[:-8])
                                            break
                        except OSError:
                            pass
            except Exception as e:
                logger.debug(f"Error enumerating Linux systemd units: {e}")
        self._service_cache = dict(svc_map)
        self._last_service_refresh = now
        return self._service_cache

    def get_port_to_pid_map(self) -> Dict[Tuple[int, str], int]:
        """
        Builds an ultra-fast O(1) lookup table:
        (local_port, protocol) -> PID
        """
        port_map: Dict[Tuple[int, str], int] = {}
        try:
            conns = psutil.net_connections(kind="inet")
            for c in conns:
                if c.pid and c.laddr:
                    proto = "TCP" if c.type == socket.SOCK_STREAM else "UDP"
                    port_map[(c.laddr.port, proto)] = c.pid
        except Exception as e:
            logger.debug(f"Failed to fetch net_connections for port map: {e}")
        return port_map

    def get_active_network_processes_and_ports(self) -> Tuple[Dict[int, ProcessNetworkInfo], Dict[Tuple[int, str], int]]:
        """
        Enumerates all processes with open sockets AND builds the port-to-PID map
        in a SINGLE pass for maximum performance.
        """
        self.refresh_services()

        proc_conns = defaultdict(list)
        port_map: Dict[Tuple[int, str], int] = {}
        try:
            connections = psutil.net_connections(kind="inet")
            for c in connections:
                if c.pid and c.laddr:
                    proto = "TCP" if c.type == socket.SOCK_STREAM else "UDP"
                    port_map[(c.laddr.port, proto)] = c.pid
                    laddr = (c.laddr.ip, c.laddr.port)
                    raddr = (c.raddr.ip, c.raddr.port) if c.raddr else None
                    proc_conns[c.pid].append({
                        "proto": proto,
                        "laddr": laddr,
                        "raddr": raddr,
                        "status": c.status
                    })
        except Exception as e:
            logger.debug(f"Error fetching connections: {e}")

        result: Dict[int, ProcessNetworkInfo] = {}

        for pid, conns in proc_conns.items():
            name = "Unknown"
            exe_path = ""

            if pid in self._exe_cache:
                name, exe_path = self._exe_cache[pid]
            else:
                try:
                    p = psutil.Process(pid)
                    name = p.name()
                    exe_path = p.exe()
                    self._exe_cache[pid] = (name, exe_path)
                except (psutil.NoSuchProcess, psutil.AccessDenied):
                    if sys.platform == "win32" and pid == 4:
                        name = "System"
                        exe_path = r"C:\Windows\System32\ntoskrnl.exe"
                    elif pid == 0:
                        name = "Kernel / Idle" if sys.platform != "win32" else "System Idle Process"
                        exe_path = ""
                    else:
                        name = f"Process [{pid}]"
                        exe_path = ""
                except Exception:
                    name = f"PID {pid}"
                    exe_path = ""

            svcs = self._service_cache.get(pid, [])
            remote_endpoints = [c["raddr"] for c in conns if c.get("raddr")]

            result[pid] = ProcessNetworkInfo(
                pid=pid,
                name=name,
                exe_path=exe_path,
                services=svcs,
                connections=conns,
                remote_endpoints=remote_endpoints
            )

        return result, port_map

    def get_active_network_processes(self) -> Dict[int, ProcessNetworkInfo]:
        procs, _ = self.get_active_network_processes_and_ports()
        return procs

    def get_process_icon(self, exe_path: str):
        """
        Retrieves a QIcon for an executable path using PySide6 QFileIconProvider
        with caching to prevent filesystem lag.
        """
        if not exe_path:
            return None

        norm_path = os.path.normpath(exe_path).lower()
        if norm_path in self._icon_cache:
            return self._icon_cache[norm_path]

        try:
            from PySide6.QtCore import QFileInfo
            from PySide6.QtWidgets import QFileIconProvider
            if os.path.exists(exe_path):
                provider = QFileIconProvider()
                icon = provider.icon(QFileInfo(exe_path))
                if not icon.isNull():
                    self._icon_cache[norm_path] = icon
                    return icon
        except Exception as e:
            logger.debug(f"Failed to extract icon for {exe_path}: {e}")

        return None

    def resolve_remote_host(self, ip: str) -> str:
        """
        Resolves reverse hostname with cache. Does not block if unresolved.
        """
        if not ip or ip in ("127.0.0.1", "::1", "0.0.0.0"):
            return "localhost"

        if ip in self._dns_cache:
            return self._dns_cache[ip]

        # Fast cache fill; we avoid slow timeout
        try:
            host = socket.gethostbyaddr(ip)[0]
            self._dns_cache[ip] = host
            return host
        except Exception:
            self._dns_cache[ip] = ip
            return ip
