"""
HajezNet - Cross-Platform Privilege & Elevation Management Module
Supports:
- Windows: UAC detection (IsUserAnAdmin) and ShellExecuteW 'runas' elevation
- Linux: EUID == 0 detection and pkexec elevation (preserving DISPLAY / WAYLAND_DISPLAY)
- macOS: EUID == 0 detection and AppleScript Administrator Privileges elevation
"""

import sys
import os
import shlex
import shutil
import subprocess
import logging

logger = logging.getLogger("HajezNet.Admin")


def is_admin() -> bool:
    """Check if the current process is running with administrative/root privileges."""
    if sys.platform == "win32":
        try:
            import ctypes
            return bool(ctypes.windll.shell32.IsUserAnAdmin())
        except Exception as e:
            logger.warning(f"Failed to check admin status via shell32: {e}")
            return False
    try:
        return os.geteuid() == 0
    except AttributeError:
        return False


def request_admin_elevation(extra_args: list = None) -> bool:
    """
    Request elevation by re-launching the current script/binary with admin/root privileges.
    Returns True if an elevated process was launched, False if cancelled or unsupported.
    """
    if is_admin():
        logger.info("Process already running with elevated privileges.")
        return True

    args = list(extra_args) if extra_args is not None else list(sys.argv[1:])

    if sys.platform == "win32":
        try:
            import ctypes
            if getattr(sys, "frozen", False):
                executable = sys.executable
                params = " ".join(f'"{arg}"' for arg in args)
            else:
                executable = sys.executable
                script = os.path.abspath(sys.argv[0])
                params = " ".join(f'"{arg}"' for arg in ([script] + args))

            hinstance = ctypes.windll.shell32.ShellExecuteW(
                None, "runas", executable, params, os.getcwd(), 1
            )
            if int(hinstance) > 32:
                logger.info("Windows UAC elevation request dispatched.")
                return True
            logger.warning(f"UAC elevation denied or failed (code {hinstance}).")
            return False
        except Exception as e:
            logger.error(f"Error launching elevated Windows process: {e}")
            return False

    cmd = [sys.executable] if getattr(sys, "frozen", False) else [sys.executable, os.path.abspath(sys.argv[0])]
    cmd.extend(args)

    if sys.platform == "darwin":
        try:
            shell_cmd = " ".join(shlex.quote(c) for c in cmd) + " >/dev/null 2>&1 &"
            apple_script = f'do shell script {shlex.quote(shell_cmd)} with administrator privileges'
            res = subprocess.run(["osascript", "-e", apple_script], capture_output=True, text=True)
            if res.returncode == 0:
                logger.info("macOS administrator elevation dispatched.")
                return True
            logger.warning(f"macOS elevation declined: {res.stderr.strip()}")
            return False
        except Exception as e:
            logger.error(f"Error launching elevated macOS process: {e}")
            return False

    # Linux (pkexec preferred for GUI environments)
    try:
        pkexec = shutil.which("pkexec")
        if not pkexec:
            logger.warning("pkexec not found on Linux; continuing in standard user mode.")
            return False
        env_args = ["env"]
        for key in ("DISPLAY", "XAUTHORITY", "WAYLAND_DISPLAY", "XDG_RUNTIME_DIR", "QT_QPA_PLATFORM"):
            val = os.environ.get(key)
            if val:
                env_args.append(f"{key}={val}")
        subprocess.Popen([pkexec] + env_args + cmd)
        logger.info("Linux pkexec elevation dispatched.")
        return True
    except Exception as e:
        logger.error(f"Error launching elevated Linux process: {e}")
        return False


def get_process_integrity_level() -> str:
    """Return human-readable privilege status."""
    if is_admin():
        return "Elevated (Administrator)" if sys.platform == "win32" else "Elevated (Root)"
    return "Standard User"
