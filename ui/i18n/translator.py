"""
HajezNet - Localization & Translation Engine
Supports dynamic switching between Arabic (RTL) and English (LTR).
"""

import os
import json
import logging
from typing import Dict, Any
from PySide6.QtCore import QObject, Signal, Qt
from PySide6.QtWidgets import QApplication

logger = logging.getLogger("HajezNet.Translator")

I18N_DIR = os.path.dirname(os.path.abspath(__file__))


class Translator(QObject):
    language_changed = Signal(str)  # 'ar' or 'en'
    _instance = None

    def __init__(self):
        super().__init__()
        self._current_lang = "ar"  # Default Arabic
        self._strings: Dict[str, str] = {}
        self.load_language(self._current_lang)

    @classmethod
    def get_instance(cls) -> "Translator":
        if cls._instance is None:
            cls._instance = Translator()
        return cls._instance

    @property
    def current_language(self) -> str:
        return self._current_lang

    def load_language(self, lang_code: str):
        if lang_code not in ("ar", "en"):
            lang_code = "ar"

        file_path = os.path.join(I18N_DIR, f"{lang_code}.json")
        try:
            with open(file_path, "r", encoding="utf-8") as f:
                self._strings = json.load(f)
            self._current_lang = lang_code
            logger.info(f"Loaded language: {lang_code}")
        except Exception as e:
            logger.error(f"Failed to load language {lang_code}: {e}")

    def switch_language(self, lang_code: str):
        if lang_code == self._current_lang:
            return

        self.load_language(lang_code)

        # Update Qt Application Layout Direction
        app = QApplication.instance()
        if app:
            if lang_code == "ar":
                app.setLayoutDirection(Qt.LayoutDirection.RightToLeft)
            else:
                app.setLayoutDirection(Qt.LayoutDirection.LeftToRight)

        self.language_changed.emit(lang_code)

    def tr(self, key: str, default: str = "") -> str:
        """Translates a key into current language."""
        return self._strings.get(key, default or key)

    def format_bytes(self, num_bytes: int) -> str:
        """Formats byte count cleanly with standard units (B, KB, MB, GB)."""
        if num_bytes < 1024:
            return f"{num_bytes} B"
        elif num_bytes < 1024 * 1024:
            return f"{num_bytes / 1024.0:.1f} KB"
        elif num_bytes < 1024 * 1024 * 1024:
            return f"{num_bytes / (1024.0 * 1024.0):.1f} MB"
        else:
            return f"{num_bytes / (1024.0 * 1024.0 * 1024.0):.2f} GB"

    def format_speed(self, speed_kbps: float) -> str:
        """Formats speed in KB/s or MB/s cleanly without BiDi flipping."""
        if speed_kbps < 1024.0:
            return f"{speed_kbps:.1f} KB/s"
        else:
            return f"{speed_kbps / 1024.0:.2f} MB/s"


def tr(key: str, default: str = "") -> str:
    """Convenience global translation function."""
    return Translator.get_instance().tr(key, default)
