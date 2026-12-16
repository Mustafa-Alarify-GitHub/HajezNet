"""
HajezNet - Standalone Windows Executable Build Script
Supports PyInstaller with embedded UAC administrator execution manifest.
Bundles WinDivert driver binaries, styles, and i18n language files.
"""

import os
import sys
import subprocess
import shutil

UAC_MANIFEST_XML = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<assembly xmlns="urn:schemas-microsoft-com:asm.v1" manifestVersion="1.0">
  <trustInfo xmlns="urn:schemas-microsoft-com:asm.v3">
    <security>
      <requestedPrivileges>
        <requestedExecutionLevel level="requireAdministrator" uiAccess="false"/>
      </requestedPrivileges>
    </security>
  </trustInfo>
  <compatibility xmlns="urn:schemas-microsoft-com:compatibility.v1">
    <application>
      <!-- Windows 10 & Windows 11 -->
      <supportedOS Id="{8e0f7a12-bfb3-4fe8-b9a5-48fd50a15a9a}"/>
    </application>
  </compatibility>
</assembly>
"""


def build_pyinstaller():
    print("=== Building HajezNet Standalone Executable ===")

    project_root = os.path.dirname(os.path.abspath(__file__))
    manifest_path = os.path.join(project_root, "uac_manifest.xml")

    # Write UAC manifest
    with open(manifest_path, "w", encoding="utf-8") as f:
        f.write(UAC_MANIFEST_XML)

    # Locate pydivert package directory to bundle WinDivert DLL and SYS
    import pydivert
    pydivert_dir = os.path.dirname(pydivert.__file__)
    windivert_dll_dir = os.path.join(pydivert_dir, "windivert_dll")

    # Prepare PyInstaller command
    ico_file = os.path.join(project_root, "assets", "icon.ico")
    cmd = [
        sys.executable, "-m", "PyInstaller",
        "--name=HajezNet",
        "--windowed",
        "--noconfirm",
        "--clean",
        f"--manifest={manifest_path}",
    ]

    if os.path.exists(ico_file):
        cmd.append(f"--icon={ico_file}")

    # Add data folders
    cmd.extend([
        f"--add-data={os.path.join(project_root, 'assets')}{os.pathsep}assets",
        f"--add-data={os.path.join(project_root, 'ui', 'i18n')}{os.pathsep}ui/i18n",
        f"--add-data={os.path.join(project_root, 'ui', 'styles')}{os.pathsep}ui/styles",
    ])

    # Include WinDivert binaries if present
    if os.path.exists(windivert_dll_dir):
        cmd.append(f"--add-data={windivert_dll_dir}{os.pathsep}pydivert/windivert_dll")

    # Hidden imports
    hidden_imports = [
        "pydivert",
        "psutil",
        "win32com",
        "win32com.client",
        "win32service",
        "win32serviceutil",
        "win32event",
        "win32api",
        "win32gui",
        "PySide6.QtCore",
        "PySide6.QtWidgets",
        "PySide6.QtGui",
        "sqlite3"
    ]
    for hi in hidden_imports:
        cmd.extend(["--hidden-import", hi])

    cmd.append(os.path.join(project_root, "main.py"))

    print(f"Executing: {' '.join(cmd)}")
    subprocess.run(cmd, check=True)
    rescue_cmd = [sys.executable, "-m", "PyInstaller", "--onefile", "--windowed", "--noconfirm",
                  "--name=HajezNetRescue", f"--manifest={manifest_path}",
                  "--distpath", os.path.join(project_root, "dist", "HajezNet"),
                  os.path.join(project_root, "rescue.py")]
    if os.path.exists(ico_file):
        rescue_cmd.insert(-1, f"--icon={ico_file}")
    subprocess.run(rescue_cmd, check=True)
    print("\n[SUCCESS] HajezNet build completed! Executable is located in dist/HajezNet/")


if __name__ == "__main__":
    build_pyinstaller()
