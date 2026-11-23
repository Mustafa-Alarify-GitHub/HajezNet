"""
HajezNet - Windows UAC & Admin Privilege Management Module
Handles detection of administrative privileges and seamless UAC elevation.
"""

import sys
import os
import ctypes
import logging

logger = logging.getLogger("HajezNet.Admin")


def is_admin() -> bool:
    """
    Check if the current process is running with administrative privileges.
    """
    try:
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except Exception as e:
        logger.warning(f"Failed to check admin status via shell32: {e}")
        return False


def request_admin_elevation(extra_args: list = None) -> bool:
    """
    Request UAC elevation by re-launching the current script/binary with 'runas'.
    Returns True if the elevation request was dispatched, False if cancelled or failed.
    """
    if is_admin():
        logger.info("Process already running as administrator.")
        return True

    try:
        # Determine script or frozen executable
        if getattr(sys, "frozen", False):
            # PyInstaller or Nuitka executable
            executable = sys.executable
            args = extra_args or sys.argv[1:]
            params = " ".join(f'"{arg}"' for arg in args)
        else:
            executable = sys.executable
            script = os.path.abspath(sys.argv[0])
            args = [script] + (extra_args or sys.argv[1:])
            params = " ".join(f'"{arg}"' for arg in args)

        cwd = os.getcwd()

        # SW_SHOWNORMAL = 1
        hinstance = ctypes.windll.shell32.ShellExecuteW(
            None,
            "runas",
            executable,
            params,
            cwd,
            1
        )

        # HINSTANCE > 32 indicates success
        if int(hinstance) > 32:
            logger.info("UAC elevation request sent successfully.")
            return True
        else:
            logger.warning(f"UAC elevation failed or was denied by user (code {hinstance}).")
            return False

    except Exception as e:
        logger.error(f"Error launching elevated process: {e}")
        return False


def get_process_integrity_level() -> str:
    """
    Optional helper to return integrity level string for diagnostics.
    """
    return "Elevated (Administrator)" if is_admin() else "Standard User"
