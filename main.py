"""
HajezNet - Main Entrypoint & Application Bootstrap
Initializes:
- High-DPI display scaling
- Windows Single-Instance Mutex
- PySide6 Application lifecycle & Segoe UI Typography
- UAC elevation check & MainWindow execution
"""

import sys
import os
import logging
import argparse

# Setup logging
LOG_FORMAT = "%(asctime)s [%(levelname)s] [%(name)s]: %(message)s"
logging.basicConfig(level=logging.INFO, format=LOG_FORMAT)
logger = logging.getLogger("HajezNet")

from PySide6.QtCore import Qt, QCoreApplication
from PySide6.QtWidgets import QApplication
from PySide6.QtGui import QFont, QFontDatabase

from core.admin import is_admin, request_admin_elevation
from ui.main_window import MainWindow
from ui.i18n.translator import Translator
from db.storage import Storage

SINGLE_INSTANCE_MUTEX_NAME = "HajezNet_SingleInstance_Mutex_2026"


def acquire_single_instance_mutex():
    """Uses win32event to ensure only one instance of HajezNet runs."""
    try:
        import win32event
        import win32api
        import winerror

        mutex = win32event.CreateMutex(None, False, SINGLE_INSTANCE_MUTEX_NAME)
        if win32api.GetLastError() == winerror.ERROR_ALREADY_EXISTS:
            logger.warning("Another instance of HajezNet is already running.")
            return None
        return mutex
    except Exception as e:
        logger.debug(f"Mutex creation note: {e}")
        return True


def main():
    parser = argparse.ArgumentParser(description="HajezNet - Network Monitor & Firewall Guard")
    parser.add_argument("--minimized", action="store_true", help="Start minimized to the system tray")
    parser.add_argument("--no-elevation-prompt", action="store_true", help="Do not prompt for UAC elevation on startup")
    parser.add_argument("--elevated-attempted", action="store_true", help="Internal flag indicating UAC prompt already attempted")
    args, _ = parser.parse_known_args()

    # 1. Check Admin elevation: if not elevated and not forbidden, prompt UAC
    if not is_admin() and not args.no_elevation_prompt and not args.elevated_attempted:
        logger.info("Not running as administrator. Prompting UAC elevation...")
        elevated = request_admin_elevation(extra_args=["--elevated-attempted"] + (["--minimized"] if args.minimized else []))
        if elevated:
            logger.info("Elevated instance launched. Exiting non-elevated bootstrap.")
            sys.exit(0)
        else:
            logger.info("User declined UAC prompt. Proceeding in Standard User mode with elevation banner.")

    # 2. Single Instance Check (acquired only by the active instance)
    mutex = acquire_single_instance_mutex()
    if mutex is None:
        print("HajezNet is already running. Check your system tray.")
        sys.exit(0)

    # 3. Create Qt Application
    app = QApplication(sys.argv)
    app.setApplicationName("HajezNet")
    app.setOrganizationName("HajezNet")

    # Set Default Font
    font = QFont("Segoe UI", 10)
    font.setStyleHint(QFont.StyleHint.SansSerif)
    app.setFont(font)

    # Initialize Storage and Language
    storage = Storage.get_instance()
    translator = Translator.get_instance()
    saved_lang = storage.get_setting("language", "ar")
    translator.switch_language(saved_lang)

    # Create & Show Main Window
    window = MainWindow()

    # Register fail-safe aboutToQuit hook
    app.aboutToQuit.connect(window.clean_exit)

    if not args.minimized:
        window.show()
    else:
        logger.info("Started minimized to system tray.")

    sys.exit(app.exec())


if __name__ == "__main__":
    main()
