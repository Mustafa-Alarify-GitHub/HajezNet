"""
HajezNet — Cross-Platform Release Packager
Produces:
  1. website/downloads/HajezNet-v1.0.0-Windows-x64.zip  (Portable Windows build)
  2. website/downloads/HajezNet-Setup.exe               (Standalone Windows Setup Wizard)
  3. website/downloads/HajezNet-v1.0.0-Linux.tar.gz     (Cross-platform Linux package + install.sh)
  4. website/downloads/HajezNet-v1.0.0-macOS.tar.gz     (Cross-platform macOS package + Install_HajezNet.command)
Updates website/assets/js/download-config.js with exact file sizes and URLs.
"""

import io
import json
import os
import subprocess
import sys
import tarfile
import zipfile
from pathlib import Path

VERSION = "1.0.0"
RELEASE_DATE_AR = "ديسمبر 2026"
RELEASE_DATE_EN = "December 2026"
RELEASE_ISO = "2026-12-17"

ROOT = Path(__file__).resolve().parent
DIST_DIR = ROOT / "dist" / "HajezNet"
WEBSITE_DIR = ROOT / "website"
DOWNLOADS_DIR = WEBSITE_DIR / "downloads"
CONFIG_JS_PATH = WEBSITE_DIR / "assets" / "js" / "download-config.js"

WIN_ZIP_NAME = f"HajezNet-v{VERSION}-Windows-x64.zip"
WIN_SETUP_NAME = "HajezNet-Setup.exe"
LINUX_TAR_NAME = f"HajezNet-v{VERSION}-Linux.tar.gz"
MACOS_TAR_NAME = f"HajezNet-v{VERSION}-macOS.tar.gz"

WIN_ZIP_PATH = DOWNLOADS_DIR / WIN_ZIP_NAME
WIN_SETUP_PATH = DOWNLOADS_DIR / WIN_SETUP_NAME
LINUX_TAR_PATH = DOWNLOADS_DIR / LINUX_TAR_NAME
MACOS_TAR_PATH = DOWNLOADS_DIR / MACOS_TAR_NAME

APP_SOURCE_FILES = [
    "main.py",
    "rescue.py",
    "requirements.txt",
    "README.md",
]
APP_SOURCE_DIRS = ["core", "db", "ui", "assets"]


def _size_mb(path: Path) -> float:
    return round(path.stat().st_size / (1024 * 1024), 1)


def _format_size(path: Path) -> tuple[str, str]:
    b = path.stat().st_size
    if b < 1024 * 1024:
        kb = max(1, round(b / 1024))
        return f"{kb} KB", f"{kb} كيلوبايت"
    mb = round(b / (1024 * 1024), 1)
    return f"{mb} MB", f"{mb} ميجابايت"


def _add_tar_bytes(tf: tarfile.TarFile, arcname: str, data: bytes, mode: int = 0o644):
    info = tarfile.TarInfo(name=arcname)
    info.size = len(data)
    info.mode = mode
    tf.addfile(info, io.BytesIO(data))


def _add_app_sources_to_tar(tf: tarfile.TarFile, prefix: str):
    for rel in APP_SOURCE_FILES:
        src = ROOT / rel
        if src.is_file():
            tf.add(src, arcname=f"{prefix}/app/{rel}")
    for d in APP_SOURCE_DIRS:
        base = ROOT / d
        if not base.is_dir():
            continue
        for p in sorted(base.rglob("*")):
            if p.is_file() and "__pycache__" not in p.parts and p.suffix != ".pyc":
                rel = p.relative_to(ROOT).as_posix()
                tf.add(p, arcname=f"{prefix}/app/{rel}")


def package_windows_zip():
    if not DIST_DIR.exists() or not (DIST_DIR / "HajezNet.exe").exists():
        raise FileNotFoundError(f"Compiled build not found at {DIST_DIR}. Run 'python build.py' first.")
    DOWNLOADS_DIR.mkdir(parents=True, exist_ok=True)
    if WIN_ZIP_PATH.exists() and WIN_ZIP_PATH.stat().st_size > 10_000_000:
        print(f"[SKIP] Reusing existing {WIN_ZIP_NAME} ({_size_mb(WIN_ZIP_PATH)} MB)")
        return
    print(f"[1/4] Packaging {WIN_ZIP_NAME} ...")
    with zipfile.ZipFile(WIN_ZIP_PATH, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as zf:
        for file_path in sorted(DIST_DIR.rglob("*")):
            if file_path.is_file():
                rel = file_path.relative_to(DIST_DIR)
                zf.write(file_path, (Path("HajezNet") / rel).as_posix())
    print(f"[OK] {WIN_ZIP_NAME} -> {_size_mb(WIN_ZIP_PATH)} MB")


def build_windows_setup_exe():
    print(f"[2/4] Building Windows Setup Installer -> {WIN_SETUP_NAME} ...")
    ico_file = ROOT / "assets" / "icon.ico"
    png_file = ROOT / "assets" / "icon.png"
    manifest_file = ROOT / "uac_manifest.xml"
    setup_script = ROOT / "installer" / "windows_setup.py"
    work_dir = ROOT / "build" / "setup_work"
    work_dir.mkdir(parents=True, exist_ok=True)

    # Pre-scale a 48x48 PNG for Tk PhotoImage so the Setup stub doesn't bundle Pillow/NumPy
    icon_48 = work_dir / "icon-48.png"
    if png_file.exists():
        from PIL import Image
        Image.open(png_file).convert("RGBA").resize((48, 48), Image.Resampling.LANCZOS).save(icon_48, "PNG")

    cmd = [
        sys.executable, "-m", "PyInstaller",
        "--onefile",
        "--windowed",
        "--noconfirm",
        "--clean",
        "--name=HajezNet-Setup",
        f"--distpath={DOWNLOADS_DIR}",
        f"--workpath={work_dir}",
        f"--specpath={work_dir}",
        f"--add-data={WIN_ZIP_PATH}{os.pathsep}payload",
        f"--add-data={ico_file}{os.pathsep}assets",
    ]
    if icon_48.exists():
        cmd.append(f"--add-data={icon_48}{os.pathsep}assets")
    if ico_file.exists():
        cmd.append(f"--icon={ico_file}")
    if manifest_file.exists():
        cmd.append(f"--manifest={manifest_file}")
    else:
        cmd.append("--uac-admin")
    cmd.append(str(setup_script))

    subprocess.run(cmd, check=True)
    print(f"[OK] {WIN_SETUP_NAME} -> {_size_mb(WIN_SETUP_PATH)} MB")


def package_linux_tar():
    print(f"[3/4] Packaging Linux release -> {LINUX_TAR_NAME} ...")
    prefix = f"HajezNet-v{VERSION}-Linux"
    with tarfile.open(LINUX_TAR_PATH, "w:gz") as tf:
        install_sh = (ROOT / "installer" / "linux" / "install.sh").read_text(encoding="utf-8").replace("\r\n", "\n").encode("utf-8")
        uninstall_sh = (ROOT / "installer" / "linux" / "uninstall.sh").read_text(encoding="utf-8").replace("\r\n", "\n").encode("utf-8")
        _add_tar_bytes(tf, f"{prefix}/install.sh", install_sh, mode=0o755)
        _add_tar_bytes(tf, f"{prefix}/uninstall.sh", uninstall_sh, mode=0o755)
        _add_app_sources_to_tar(tf, prefix)
    en, _ = _format_size(LINUX_TAR_PATH)
    print(f"[OK] {LINUX_TAR_NAME} -> {en}")


def package_macos_tar():
    print(f"[4/4] Packaging macOS release -> {MACOS_TAR_NAME} ...")
    prefix = f"HajezNet-v{VERSION}-macOS"
    with tarfile.open(MACOS_TAR_PATH, "w:gz") as tf:
        install_cmd = (ROOT / "installer" / "macos" / "Install_HajezNet.command").read_text(encoding="utf-8").replace("\r\n", "\n").encode("utf-8")
        _add_tar_bytes(tf, f"{prefix}/Install_HajezNet.command", install_cmd, mode=0o755)
        _add_app_sources_to_tar(tf, prefix)
    en, _ = _format_size(MACOS_TAR_PATH)
    print(f"[OK] {MACOS_TAR_NAME} -> {en}")


def write_download_config():
    CONFIG_JS_PATH.parent.mkdir(parents=True, exist_ok=True)
    setup_en, setup_ar = _format_size(WIN_SETUP_PATH)
    zip_en, zip_ar = _format_size(WIN_ZIP_PATH)
    lin_en, lin_ar = _format_size(LINUX_TAR_PATH)
    mac_en, mac_ar = _format_size(MACOS_TAR_PATH)

    config_data = {
        "appName": "HajezNet",
        "appNameAr": "حاجز نت",
        "version": VERSION,
        "releaseDateAr": RELEASE_DATE_AR,
        "releaseDateEn": RELEASE_DATE_EN,
        "releaseDateIso": RELEASE_ISO,
        "platforms": {
            "windows": {
                "setup": {
                    "fileName": WIN_SETUP_NAME,
                    "url": f"downloads/{WIN_SETUP_NAME}",
                    "absoluteUrl": f"https://hajeznet.firesoft.dev/downloads/{WIN_SETUP_NAME}",
                    "sizeBytes": WIN_SETUP_PATH.stat().st_size,
                    "sizeLabel": setup_en,
                    "sizeLabelAr": setup_ar,
                },
                "portable": {
                    "fileName": WIN_ZIP_NAME,
                    "url": f"downloads/{WIN_ZIP_NAME}",
                    "absoluteUrl": f"https://hajeznet.firesoft.dev/downloads/{WIN_ZIP_NAME}",
                    "sizeBytes": WIN_ZIP_PATH.stat().st_size,
                    "sizeLabel": zip_en,
                    "sizeLabelAr": zip_ar,
                },
            },
            "linux": {
                "fileName": LINUX_TAR_NAME,
                "url": f"downloads/{LINUX_TAR_NAME}",
                "absoluteUrl": f"https://hajeznet.firesoft.dev/downloads/{LINUX_TAR_NAME}",
                "sizeBytes": LINUX_TAR_PATH.stat().st_size,
                "sizeLabel": lin_en,
                "sizeLabelAr": lin_ar,
            },
            "macos": {
                "fileName": MACOS_TAR_NAME,
                "url": f"downloads/{MACOS_TAR_NAME}",
                "absoluteUrl": f"https://hajeznet.firesoft.dev/downloads/{MACOS_TAR_NAME}",
                "sizeBytes": MACOS_TAR_PATH.stat().st_size,
                "sizeLabel": mac_en,
                "sizeLabelAr": mac_ar,
            },
        },
    }

    js_content = (
        "/**\n"
        " * ==============================================================================\n"
        " * HajezNet - Multi-OS Release Metadata (Windows Setup & Portable, Linux, macOS)\n"
        " * Auto-generated by package_release.py\n"
        " * ==============================================================================\n"
        " */\n\n"
        f"window.HAJEZNET_RELEASE = {json.dumps(config_data, ensure_ascii=False, indent=2)};\n"
    )
    CONFIG_JS_PATH.write_text(js_content, encoding="utf-8")
    print(f"[OK] Updated {CONFIG_JS_PATH}")


def main():
    DOWNLOADS_DIR.mkdir(parents=True, exist_ok=True)
    package_windows_zip()
    build_windows_setup_exe()
    package_linux_tar()
    package_macos_tar()
    write_download_config()
    print("\n[SUCCESS] All multi-OS release packages generated in website/downloads/!")


if __name__ == "__main__":
    main()
