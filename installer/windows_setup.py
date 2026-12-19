"""
HajezNet Official Windows Setup Wizard (HajezNet-Setup.exe)
Developed by FireSoft (https://hajeznet.firesoft.dev)
Single-file UAC installer that extracts HajezNet.exe + HajezNetRescue.exe,
creates Desktop & Start Menu shortcuts, optional auto-start (--minimized),
and registers HajezNet cleanly in Windows Add/Remove Programs.
"""

import json
import os
import sys
import shutil
import threading
import subprocess
import zipfile
from pathlib import Path

VERSION = "1.0.0"
PUBLISHER = "FireSoft"
WEBSITE = "https://hajeznet.firesoft.dev"
PAYLOAD_NAME = f"HajezNet-v{VERSION}-Windows-x64.zip"

def resource_path(rel: str) -> Path:
    if hasattr(sys, "_MEIPASS"):
        return Path(sys._MEIPASS) / rel
    base = Path(__file__).resolve().parent
    if Path(rel).parts[0] == "assets":
        base = base.parent
    return base / rel


def create_shortcut(target: Path, link_path: Path, args: str = "", icon: Path = None, workdir: Path = None):
    link_path.parent.mkdir(parents=True, exist_ok=True)
    ps_script = (
        f'$ws = New-Object -ComObject WScript.Shell; '
        f'$s = $ws.CreateShortcut("{str(link_path)}"); '
        f'$s.TargetPath = "{str(target)}"; '
        f'$s.WorkingDirectory = "{str(workdir or target.parent)}"; '
    )
    if args:
        ps_script += f'$s.Arguments = "{args}"; '
    if icon and icon.exists():
        ps_script += f'$s.IconLocation = "{str(icon)}"; '
    ps_script += '$s.Save()'
    subprocess.run(
        ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", ps_script],
        capture_output=True,
        creationflags=subprocess.CREATE_NO_WINDOW if hasattr(subprocess, "CREATE_NO_WINDOW") else 0,
    )


def write_uninstaller(install_dir: Path, installed_files: list[Path], start_menu_dir: Path,
                      desktop_lnk: Path, startup_lnk: Path):
    uninstall_cmd = install_dir / "Uninstall-HajezNet.cmd"
    uninstall_script = uninstall_cmd.with_suffix(".ps1")
    directories = {parent for path in installed_files for parent in path.parents if parent != Path(".")}
    manifest = {
        "files": [str(path) for path in installed_files],
        "directories": [str(path) for path in sorted(directories, key=lambda path: (-len(path.parts), str(path)))],
        "shortcuts": [str(path) for path in (
            desktop_lnk, startup_lnk, start_menu_dir / "HajezNet — حاجز نت.lnk",
            start_menu_dir / "HajezNet Rescue (إنقاذ الشبكة).lnk",
        )],
        "startMenu": str(start_menu_dir),
    }
    script = resource_path("windows_uninstall.ps1").read_text(encoding="utf-8")
    uninstall_script.write_text(
        f"$manifest = @'\n{json.dumps(manifest)}\n'@ | ConvertFrom-Json\n\n{script}",
        encoding="utf-8-sig",
    )
    uninstall_cmd.write_text(
        "@echo off\n"
        "setlocal DisableDelayedExpansion\n"
        'set "HAJEZNET_UNINSTALL=%~dp0Uninstall-HajezNet.ps1"\n'
        'cd /d "%SystemRoot%" || exit /b 1\n'
        'start "" "%SystemRoot%\\System32\\WindowsPowerShell\\v1.0\\powershell.exe" '
        '-NoProfile -ExecutionPolicy Bypass -File "%HAJEZNET_UNINSTALL%"\n'
        "exit /b %errorlevel%\n",
        encoding="ascii",
        newline="\r\n",
    )
    return uninstall_cmd


def register_uninstall_entry(install_dir: Path, uninstall_cmd: Path, size_kb: int):
    try:
        import winreg
        key_path = r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall\HajezNet"
        with winreg.CreateKey(winreg.HKEY_LOCAL_MACHINE, key_path) as key:
            winreg.SetValueEx(key, "DisplayName", 0, winreg.REG_SZ, "HajezNet — حاجز نت")
            winreg.SetValueEx(key, "DisplayVersion", 0, winreg.REG_SZ, VERSION)
            winreg.SetValueEx(key, "Publisher", 0, winreg.REG_SZ, PUBLISHER)
            winreg.SetValueEx(key, "URLInfoAbout", 0, winreg.REG_SZ, WEBSITE)
            winreg.SetValueEx(key, "InstallLocation", 0, winreg.REG_SZ, str(install_dir))
            winreg.SetValueEx(key, "DisplayIcon", 0, winreg.REG_SZ, str(install_dir / "HajezNet.exe"))
            powershell = Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32" / "WindowsPowerShell" / "v1.0" / "powershell.exe"
            uninstall_command = f'"{powershell}" -NoProfile -ExecutionPolicy Bypass -File "{uninstall_cmd.with_suffix(".ps1")}"'
            winreg.SetValueEx(key, "UninstallString", 0, winreg.REG_SZ, uninstall_command)
            winreg.SetValueEx(key, "EstimatedSize", 0, winreg.REG_DWORD, size_kb)
            winreg.SetValueEx(key, "NoModify", 0, winreg.REG_DWORD, 1)
            winreg.SetValueEx(key, "NoRepair", 0, winreg.REG_DWORD, 1)
    except Exception:
        pass


def perform_install(install_dir: Path, desktop_shortcut: bool, start_menu: bool, autostart: bool, progress_cb=None):
    payload_zip = resource_path(f"payload/{PAYLOAD_NAME}")
    if not payload_zip.exists():
        raise FileNotFoundError(f"Installer payload not found: {payload_zip}")

    install_dir.mkdir(parents=True, exist_ok=True)
    total_bytes = 0
    installed_files = []

    with zipfile.ZipFile(payload_zip, "r") as zf:
        members = [m for m in zf.infolist() if not m.is_dir()]
        total = max(1, len(members))
        for idx, member in enumerate(members, 1):
            parts = Path(member.filename).parts
            rel_parts = parts[1:] if parts and parts[0].lower() == "hajeznet" else parts
            if not rel_parts:
                continue
            out_path = install_dir.joinpath(*rel_parts)
            out_path.parent.mkdir(parents=True, exist_ok=True)
            with zf.open(member, "r") as src, out_path.open("wb") as dst:
                shutil.copyfileobj(src, dst)
            installed_files.append(Path(*rel_parts))
            total_bytes += member.file_size
            if progress_cb:
                progress_cb(int((idx / total) * 90))

    exe_path = install_dir / "HajezNet.exe"
    rescue_path = install_dir / "HajezNetRescue.exe"
    icon_path = install_dir / "_internal" / "assets" / "icon.ico"
    if not icon_path.exists():
        icon_path = exe_path

    public_desktop = Path(os.environ.get("PUBLIC", r"C:\Users\Public")) / "Desktop"
    user_desktop = Path(os.path.expanduser("~")) / "Desktop"
    desktop_dir = user_desktop if user_desktop.exists() else public_desktop
    desktop_lnk = desktop_dir / "HajezNet.lnk"

    start_menu_dir = Path(os.environ.get("ProgramData", r"C:\ProgramData")) / "Microsoft" / "Windows" / "Start Menu" / "Programs" / "HajezNet"
    startup_dir = Path(os.environ.get("APPDATA", os.path.expanduser("~"))) / "Microsoft" / "Windows" / "Start Menu" / "Programs" / "Startup"
    startup_lnk = startup_dir / "HajezNet.lnk"

    if desktop_shortcut:
        create_shortcut(exe_path, desktop_lnk, icon=icon_path)
    if start_menu:
        create_shortcut(exe_path, start_menu_dir / "HajezNet — حاجز نت.lnk", icon=icon_path)
        if rescue_path.exists():
            create_shortcut(rescue_path, start_menu_dir / "HajezNet Rescue (إنقاذ الشبكة).lnk", icon=icon_path)
    if autostart:
        create_shortcut(exe_path, startup_lnk, args="--minimized", icon=icon_path)

    uninstall_cmd = write_uninstaller(install_dir, installed_files, start_menu_dir, desktop_lnk, startup_lnk)
    register_uninstall_entry(install_dir, uninstall_cmd, max(1, total_bytes // 1024))
    if progress_cb:
        progress_cb(100)
    return exe_path


def run_gui():
    from PySide6.QtCore import QPointF, QRectF, Qt, QThread, Signal
    from PySide6.QtGui import QColor, QFont, QIcon, QPainter, QPalette, QPen, QPixmap, QPolygonF
    from PySide6.QtWidgets import (
        QApplication, QCheckBox, QFileDialog, QFrame, QHBoxLayout, QLabel, QLineEdit,
        QMessageBox, QProgressBar, QProxyStyle, QPushButton, QScrollArea, QStyle, QVBoxLayout, QWidget,
    )

    texts = {
        "ar": {
            "title": f"تثبيت حاجز نت v{VERSION} — FireSoft",
            "heading": 'معالج تثبيت <span style="color:#5ccaff">حاجز نت</span>',
            "version": f'الإصدار <span dir="ltr">v{VERSION}</span> • لويندوز 10 و11 (64 بت)',
            "developer": 'تطوير فريق <a href="https://firesoft.dev/" style="color:#63ceff">FireSoft</a>',
            "directory": "مسار التثبيت:",
            "browse": "استعراض…",
            "options": (
                "إنشاء اختصار على سطح المكتب",
                "إضافة اختصار في قائمة ابدأ مع أداة إنقاذ الشبكة",
                "تشغيل تلقائي مصغّرًا مع بدء ويندوز",
                "تشغيل حاجز نت مباشرة بعد اكتمال التثبيت",
            ),
            "install": "تثبيت الآن",
            "retry": "إعادة المحاولة",
            "finish": "إنهاء",
            "cancel": "إلغاء",
            "close": "إغلاق",
            "ready": "جاهز لتثبيت حاجز نت",
            "installing": "جارٍ تثبيت الملفات وتهيئة الاختصارات…",
            "done": "تم تثبيت حاجز نت بنجاح",
            "failed": "تعذّر إكمال التثبيت",
            "invalid_path": "أدخل مسار تثبيت مطلقًا أو اختر مجلدًا من زر الاستعراض.",
            "launch_error": "تعذّر تشغيل حاجز نت.",
            "language": "English",
        },
        "en": {
            "title": f"HajezNet v{VERSION} Setup — FireSoft",
            "heading": '<span style="color:#5ccaff">HajezNet</span> Setup Wizard',
            "version": f"Version v{VERSION} • Windows 10 and 11 (64-bit)",
            "developer": 'Developed by the <a href="https://firesoft.dev/" style="color:#63ceff">FireSoft</a> team',
            "directory": "Installation folder:",
            "browse": "Browse…",
            "options": (
                "Create a desktop shortcut",
                "Add Start menu shortcuts for HajezNet and Rescue",
                "Start minimized automatically with Windows",
                "Launch HajezNet after setup finishes",
            ),
            "install": "Install now",
            "retry": "Try again",
            "finish": "Finish",
            "cancel": "Cancel",
            "close": "Close",
            "ready": "Ready to install HajezNet",
            "installing": "Installing files and creating shortcuts…",
            "done": "HajezNet was installed successfully",
            "failed": "Setup could not finish",
            "invalid_path": "Enter an absolute installation path or choose a folder with Browse.",
            "launch_error": "HajezNet could not start.",
            "language": "العربية",
        },
    }

    class SetupStyle(QProxyStyle):
        def drawPrimitive(self, element, option, painter, widget=None):
            if element != QStyle.PrimitiveElement.PE_IndicatorCheckBox:
                super().drawPrimitive(element, option, painter, widget)
                return
            state = option.state
            checked = bool(state & QStyle.StateFlag.State_On)
            enabled = bool(state & QStyle.StateFlag.State_Enabled)
            rect = QRectF(option.rect).adjusted(1, 1, -1, -1)
            painter.save()
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            painter.setPen(QPen(QColor("#33baff" if checked else "#4d79a4"), 1.4))
            painter.setBrush(QColor(("#087aef" if enabled else "#285982") if checked else "#0c203a"))
            painter.drawRoundedRect(rect, 4, 4)
            if checked:
                tick = QPolygonF([
                    QPointF(rect.left() + rect.width() * x, rect.top() + rect.height() * y)
                    for x, y in ((.23, .51), (.43, .70), (.77, .32))
                ])
                painter.setPen(QPen(QColor("#f2f8ff"), 2, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
                painter.drawPolyline(tick)
            painter.restore()

    class InstallWorker(QThread):
        progress = Signal(int)
        installed = Signal(object)
        failed = Signal(str)

        def __init__(self, directory, options, parent):
            super().__init__(parent)
            self.directory = directory
            self.options = options

        def run(self):
            try:
                exe = perform_install(self.directory, *self.options, progress_cb=self.progress.emit)
            except Exception as exc:
                self.failed.emit(str(exc))
            else:
                self.installed.emit(exe)

    class SetupWindow(QWidget):
        def __init__(self):
            super().__init__()
            self.language = "ar"
            self.status = "ready"
            self.worker = None
            self.installed_exe = None
            self.setObjectName("setupWindow")
            self.setWindowIcon(QIcon(str(resource_path("assets/icon.ico"))))
            screen = self.screen().availableGeometry()
            self.setMinimumWidth(min(600, screen.width() - 16))
            self.setMinimumHeight(min(480, screen.height() - 48))

            outer = QVBoxLayout(self)
            outer.setContentsMargins(24, 14, 24, 20)
            outer.setSpacing(14)
            scroll = QScrollArea()
            scroll.setObjectName("setupScroll")
            scroll.setWidgetResizable(True)
            scroll.setFrameShape(QFrame.Shape.NoFrame)
            outer.addWidget(scroll, 1)

            page = QWidget()
            scroll.setWidget(page)
            page_layout = QVBoxLayout(page)
            page_layout.setContentsMargins(0, 0, 0, 0)
            page_layout.setSpacing(8)

            compact = screen.height() < 800
            narrow = screen.width() < 960
            hero = QHBoxLayout()
            hero.setSpacing(14)
            page_layout.addLayout(hero)

            logo = QLabel()
            logo.setObjectName("setupLogo")
            logo_size = 60 if narrow else 76
            logo.setFixedSize(logo_size, logo_size)
            logo.setAlignment(Qt.AlignmentFlag.AlignCenter)
            logo.setPixmap(QIcon(str(resource_path("assets/icon.ico"))).pixmap(logo_size - 16))
            hero.addWidget(logo)

            title_block = QVBoxLayout()
            title_block.setSpacing(6)
            hero.addLayout(title_block, 1)
            title_block.addStretch()
            self.heading = QLabel()
            self.heading.setObjectName("setupHeading")
            self.heading.setTextFormat(Qt.TextFormat.RichText)
            self.heading.setWordWrap(True)
            self.heading.setStyleSheet(f"font-size: {27 if narrow else 34}px;")
            title_block.addWidget(self.heading)
            self.subtitle = QLabel()
            self.subtitle.setObjectName("setupSubtitle")
            self.subtitle.setWordWrap(True)
            self.subtitle.setTextFormat(Qt.TextFormat.RichText)
            self.subtitle.setOpenExternalLinks(True)
            self.subtitle.setTextInteractionFlags(Qt.TextInteractionFlag.TextBrowserInteraction)
            title_block.addWidget(self.subtitle)
            title_block.addStretch()

            art = QLabel()
            pixmap = QPixmap(str(resource_path("setup-hero.png")))
            if not pixmap.isNull():
                art.setPixmap(pixmap.scaled(
                    190 if narrow else 258, 140 if compact else 178,
                    Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation,
                ))
                hero.addWidget(art)

            self.language_button = QPushButton()
            self.language_button.setObjectName("languageButton")
            self.language_button.clicked.connect(self.toggle_language)
            hero.addWidget(self.language_button, alignment=Qt.AlignmentFlag.AlignTop)

            panel = QFrame()
            panel.setObjectName("setupPanel")
            page_layout.addWidget(panel, 1)
            panel_layout = QVBoxLayout(panel)
            panel_layout.setContentsMargins(23, 16, 23, 16)
            panel_layout.setSpacing(12)

            self.path_label = QLabel()
            self.path_label.setObjectName("pathLabel")
            panel_layout.addWidget(self.path_label)
            path_row = QHBoxLayout()
            path_row.setSpacing(12)
            panel_layout.addLayout(path_row)
            self.browse = QPushButton()
            self.browse.clicked.connect(self.choose_directory)
            path_row.addWidget(self.browse)
            default = Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / "HajezNet"
            self.directory = QLineEdit(str(default))
            self.directory.setLayoutDirection(Qt.LayoutDirection.LeftToRight)
            self.directory.setAlignment(Qt.AlignmentFlag.AlignLeft)
            self.path_label.setBuddy(self.directory)
            path_row.addWidget(self.directory, 1)

            choices = QFrame()
            choices.setObjectName("setupChoices")
            panel_layout.addWidget(choices, 1)
            choices_layout = QVBoxLayout(choices)
            choices_layout.setContentsMargins(14, 3, 14, 3)
            choices_layout.setSpacing(0)
            self.options = []
            self.option_labels = []
            for glyph, checked in zip(("\ue7f4", "\ue80a", "\ue7e8", "\ue768"), (True, True, False, True)):
                if self.options:
                    line = QFrame()
                    line.setObjectName("setupDivider")
                    line.setFixedHeight(1)
                    choices_layout.addWidget(line)
                row = QHBoxLayout()
                row.setContentsMargins(7, 0, 7, 0)
                row.setSpacing(13)
                choices_layout.addLayout(row, 1)
                icon = QLabel(glyph)
                icon.setObjectName("setupOptionIcon")
                icon.setFont(QFont("Segoe MDL2 Assets", 17))
                icon.setFixedWidth(30)
                row.addWidget(icon)
                label = QLabel()
                label.setWordWrap(True)
                label.setMinimumHeight(38 if compact else 43)
                row.addWidget(label, 1)
                checkbox = QCheckBox()
                checkbox.setChecked(checked)
                label.setBuddy(checkbox)
                row.addWidget(checkbox)
                self.option_labels.append(label)
                self.options.append(checkbox)

            status_box = QFrame()
            status_box.setObjectName("setupStatus")
            panel_layout.addWidget(status_box)
            status_layout = QVBoxLayout(status_box)
            status_layout.setContentsMargins(15, 10, 15, 12)
            status_layout.setSpacing(9)
            self.status_label = QLabel()
            self.status_label.setObjectName("setupStatusLabel")
            status_layout.addWidget(self.status_label)
            progress_row = QHBoxLayout()
            progress_row.setSpacing(12)
            status_layout.addLayout(progress_row)
            self.progress = QProgressBar()
            self.progress.setRange(0, 100)
            self.progress.setValue(0)
            self.progress.setTextVisible(False)
            self.progress.setInvertedAppearance(False)
            progress_row.addWidget(self.progress, 1)
            self.percent = QLabel("0%")
            self.percent.setLayoutDirection(Qt.LayoutDirection.LeftToRight)
            self.percent.setMinimumWidth(43)
            self.percent.setAlignment(Qt.AlignmentFlag.AlignCenter)
            progress_row.addWidget(self.percent)
            self.progress.valueChanged.connect(lambda value: self.percent.setText(f"{value}%"))

            footer = QHBoxLayout()
            outer.addLayout(footer)
            self.install = QPushButton()
            self.install.setObjectName("setupInstall")
            self.install.clicked.connect(self.start_install)
            footer.addWidget(self.install)
            footer.addStretch()
            self.cancel = QPushButton()
            self.cancel.setObjectName("setupCancel")
            self.cancel.clicked.connect(self.close)
            footer.addWidget(self.cancel)

            self.apply_language()
            width = min(1100, screen.width() - 32)
            height = min(775, screen.height() - 48)
            self.resize(width, height)
            self.move(screen.center() - self.rect().center())

        @property
        def t(self):
            return texts[self.language]

        def apply_language(self):
            direction = Qt.LayoutDirection.RightToLeft if self.language == "ar" else Qt.LayoutDirection.LeftToRight
            self.setLayoutDirection(direction)
            t = self.t
            self.setWindowTitle(t["title"])
            self.heading.setText(t["heading"])
            self.subtitle.setText(f'{t["version"]} &nbsp;•&nbsp; {t["developer"]}')
            self.language_button.setText(t["language"])
            self.path_label.setText(t["directory"])
            self.directory.setAccessibleName(t["directory"])
            self.browse.setText(t["browse"])
            for label, checkbox, text in zip(self.option_labels, self.options, t["options"]):
                label.setText(text)
                checkbox.setAccessibleName(text)
            self.apply_status()

        def apply_status(self):
            self.status_label.setText(self.t[self.status])
            self.install.setText(self.t[{"failed": "retry", "done": "finish"}.get(self.status, "install")])
            self.cancel.setText(self.t["close" if self.status == "done" else "cancel"])

        def toggle_language(self):
            self.language = "en" if self.language == "ar" else "ar"
            self.apply_language()

        def choose_directory(self):
            folder = QFileDialog.getExistingDirectory(self, self.t["directory"], self.directory.text())
            if folder:
                folder = Path(folder)
                self.directory.setText(str(folder if folder.name.lower() == "hajeznet" else folder / "HajezNet"))

        def start_install(self):
            if self.worker is not None:
                return
            if self.installed_exe is not None:
                if self.options[-1].isChecked():
                    try:
                        subprocess.Popen([str(self.installed_exe)], cwd=self.installed_exe.parent)
                    except OSError as exc:
                        QMessageBox.warning(self, self.windowTitle(), f'{self.t["launch_error"]}\n{exc}')
                        return
                self.close()
                return

            path = Path(self.directory.text().strip())
            if not path.is_absolute():
                QMessageBox.warning(self, self.windowTitle(), self.t["invalid_path"])
                self.directory.setFocus()
                return

            self.progress.setValue(0)
            self.status = "installing"
            self.apply_status()
            for control in (self.directory, self.browse, self.install, self.cancel, *self.options):
                control.setEnabled(False)
            self.worker = InstallWorker(path, tuple(option.isChecked() for option in self.options[:3]), self)
            self.worker.progress.connect(self.progress.setValue)
            self.worker.installed.connect(self.install_succeeded)
            self.worker.failed.connect(self.install_failed)
            self.worker.finished.connect(self.worker_finished)
            self.worker.start()

        def install_succeeded(self, exe):
            self.installed_exe = exe
            self.status = "done"
            self.progress.setValue(100)
            self.apply_status()

        def install_failed(self, message):
            self.status = "failed"
            self.apply_status()
            QMessageBox.critical(self, self.windowTitle(), f'{self.t["failed"]}\n{message}')

        def worker_finished(self):
            self.worker.deleteLater()
            self.worker = None
            if self.status == "failed":
                for control in (self.directory, self.browse, *self.options):
                    control.setEnabled(True)
            else:
                self.options[-1].setEnabled(True)
            self.install.setEnabled(True)
            self.cancel.setEnabled(True)

        def closeEvent(self, event):
            if self.worker is not None:
                event.ignore()
            else:
                super().closeEvent(event)

    app = QApplication(sys.argv)
    app.setStyle(SetupStyle("Fusion"))
    app.setFont(QFont("Segoe UI", 11))
    palette = app.palette()
    for role, color in (
        (QPalette.ColorRole.Window, "#091a31"),
        (QPalette.ColorRole.WindowText, "#f1f6ff"),
        (QPalette.ColorRole.Base, "#0e2645"),
        (QPalette.ColorRole.Text, "#f1f6ff"),
        (QPalette.ColorRole.Button, "#12345b"),
        (QPalette.ColorRole.ButtonText, "#f1f6ff"),
        (QPalette.ColorRole.Highlight, "#0b81f1"),
    ):
        palette.setColor(role, QColor(color))
    app.setPalette(palette)
    style = resource_path("setup.qss")
    app.setStyleSheet(style.read_text(encoding="utf-8"))
    window = SetupWindow()
    window.show()
    if sys.platform == "win32":
        import ctypes
        dark = ctypes.c_int(1)
        ctypes.windll.dwmapi.DwmSetWindowAttribute(
            ctypes.c_void_p(int(window.winId())), 20, ctypes.byref(dark), ctypes.sizeof(dark)
        )
    app.exec()


def main():
    if "--silent" in sys.argv:
        target = Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / "HajezNet"
        for i, arg in enumerate(sys.argv):
            if arg == "--dir" and i + 1 < len(sys.argv):
                target = Path(sys.argv[i + 1])
        perform_install(target, desktop_shortcut=True, start_menu=True, autostart=False)
        return
    run_gui()


if __name__ == "__main__":
    main()
