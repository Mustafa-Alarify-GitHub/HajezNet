"""
HajezNet Release Packager
Packages dist/HajezNet into a clean portable Windows ZIP archive inside
website/downloads/, computes exact size & SHA-256 checksum, and updates
website/assets/js/download-config.js so the landing page stays in sync.
"""

import hashlib
import json
import os
import re
import zipfile
from datetime import datetime
from pathlib import Path

VERSION = "1.0.0"
RELEASE_DATE_AR = "ديسمبر 2026"
RELEASE_DATE_EN = "December 2026"
RELEASE_ISO = "2026-12-16"

ROOT = Path(__file__).resolve().parent
DIST_DIR = ROOT / "dist" / "HajezNet"
WEBSITE_DIR = ROOT / "website"
DOWNLOADS_DIR = WEBSITE_DIR / "downloads"
ARCHIVE_NAME = f"HajezNet-v{VERSION}-Windows-x64.zip"
ARCHIVE_PATH = DOWNLOADS_DIR / ARCHIVE_NAME
SHA_PATH = DOWNLOADS_DIR / f"{ARCHIVE_NAME}.sha256"
CONFIG_JS_PATH = WEBSITE_DIR / "assets" / "js" / "download-config.js"

QUICK_README = f"""========================================================================
  HajezNet (حاجز نت) v{VERSION} — Portable Windows 10/11 (64-bit)
  Developed by FireSoft (https://firesoft.dev)
  Official Website: https://hajeznet.firesoft.dev
========================================================================

[العربية — التشغيل السريع]
1. فك ضغط هذا الملف في مجلد ثابت (مثل: C:\\Apps\\HajezNet).
2. شغّل ملف HajezNet.exe واقبل رسالة صلاحيات المسؤول (UAC).
3. لبدء التشغيل التلقائي مع ويندوز:
   - أنشئ اختصاراً لملف HajezNet.exe
   - افتح نافذة التشغيل (Win + R) واكتب: shell:startup
   - ضع الاختصار داخله، ومن خصائص الاختصار أضف --minimized في نهاية خانة Target.
4. أداة الإنقاذ المستقلة: في حال احتجت لاستعادة إعدادات الشبكة والجدار الناري
   فوراً في أي وقت، شغّل HajezNetRescue.exe كمسؤول.

[English — Quick Start]
1. Extract this archive to a permanent folder (e.g. C:\\Apps\\HajezNet).
2. Run HajezNet.exe and approve the Windows UAC Administrator prompt.
3. Optional auto-start with Windows:
   - Create a shortcut to HajezNet.exe
   - Press Win + R, type shell:startup, and move the shortcut there
   - Append --minimized to the shortcut Target to start quietly in System Tray.
4. Offline Recovery: Run HajezNetRescue.exe as Administrator anytime to
   remove all HajezNet firewall rules and restore saved network settings.

Support & Inquiries (FireSoft):
- Website: https://hajeznet.firesoft.dev
- Email:   contact@firesoft.dev
- WhatsApp: https://wa.me/967774214447
"""


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest().upper()


def package_release():
    if not DIST_DIR.exists() or not (DIST_DIR / "HajezNet.exe").exists():
        raise FileNotFoundError(
            f"Compiled build not found at {DIST_DIR}. Run 'python build.py' first."
        )

    DOWNLOADS_DIR.mkdir(parents=True, exist_ok=True)
    CONFIG_JS_PATH.parent.mkdir(parents=True, exist_ok=True)

    print(f"Packaging {DIST_DIR} -> {ARCHIVE_PATH} ...")
    file_count = 0
    with zipfile.ZipFile(
        ARCHIVE_PATH,
        mode="w",
        compression=zipfile.ZIP_DEFLATED,
        compresslevel=9,
    ) as zf:
        zf.writestr("HajezNet/READ_ME_FIRST.txt", QUICK_README.encode("utf-8"))
        for file_path in sorted(DIST_DIR.rglob("*")):
            if file_path.is_file():
                rel = file_path.relative_to(DIST_DIR)
                arcname = Path("HajezNet") / rel
                zf.write(file_path, arcname.as_posix())
                file_count += 1

    size_bytes = ARCHIVE_PATH.stat().st_size
    size_mb = round(size_bytes / (1024 * 1024), 1)
    checksum = sha256_file(ARCHIVE_PATH)

    SHA_PATH.write_text(f"{checksum}  {ARCHIVE_NAME}\n", encoding="utf-8")

    config_data = {
        "appName": "HajezNet",
        "appNameAr": "حاجز نت",
        "version": VERSION,
        "releaseDateAr": RELEASE_DATE_AR,
        "releaseDateEn": RELEASE_DATE_EN,
        "releaseDateIso": RELEASE_ISO,
        "fileName": ARCHIVE_NAME,
        "primaryUrl": f"downloads/{ARCHIVE_NAME}",
        "absoluteDownloadUrl": f"https://hajeznet.firesoft.dev/downloads/{ARCHIVE_NAME}",
        "checksumFileUrl": f"downloads/{ARCHIVE_NAME}.sha256",
        "githubRepoUrl": "https://github.com/Mustafa-Alarify-GitHub/HajezNet",
        "githubReleasesUrl": "https://github.com/Mustafa-Alarify-GitHub/HajezNet/releases",
        "sizeBytes": size_bytes,
        "sizeLabel": f"{size_mb} MB",
        "sizeLabelAr": f"{size_mb} ميجابايت",
        "sha256": checksum,
        "osRequirement": "Windows 10 / 11 (64-bit)",
        "osRequirementAr": "ويندوز 10 / 11 (64 بت)",
        "architecture": "x64 (Portable — No Installer Required)",
        "architectureAr": "نسخة محمولة x64 (بدون تثبيت معقّد)",
        "includes": [
            "HajezNet.exe",
            "HajezNetRescue.exe",
            "WinDivert 64-bit Driver",
            "Arabic & English UI + Dark/Light Themes"
        ],
        "includesAr": [
            "HajezNet.exe — البرنامج الرئيسي بصلاحيات UAC",
            "HajezNetRescue.exe — أداة إنقاذ واستعادة الشبكة المستقلة",
            "محرك WinDivert 64-bit مدمج للقياس وتحديد السرعة",
            "واجهة عربية وإنجليزية + وضع ليلي ونهاري"
        ]
    }

    js_content = (
        "/**\n"
        " * ==============================================================================\n"
        " * HajezNet - Centralized Release & Download Metadata (download-config.js)\n"
        " * Auto-updated by package_release.py whenever a new Windows build is packaged.\n"
        " * ==============================================================================\n"
        " */\n\n"
        f"window.HAJEZNET_RELEASE = {json.dumps(config_data, ensure_ascii=False, indent=2)};\n"
    )
    CONFIG_JS_PATH.write_text(js_content, encoding="utf-8")

    print(f"[OK] Packed {file_count} files -> {ARCHIVE_NAME}")
    print(f"[OK] Size: {size_mb} MB ({size_bytes:,} bytes)")
    print(f"[OK] SHA-256: {checksum}")
    print(f"[OK] Config written to: {CONFIG_JS_PATH}")


if __name__ == "__main__":
    package_release()
