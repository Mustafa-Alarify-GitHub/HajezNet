"""
HajezNet - Cross-Platform Build Script (Windows, Linux, macOS)
Builds standalone executables via PyInstaller for the current host OS:
- Windows: HajezNet.exe + HajezNetRescue.exe (with UAC manifest & WinDivert)
- Linux:   HajezNet + HajezNetRescue binaries
- macOS:   HajezNet.app bundle + HajezNetRescue
"""

import os
import sys
import subprocess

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
    print(f"=== Building HajezNet Executable for {sys.platform} ===")
    project_root = os.path.dirname(os.path.abspath(__file__))

    cmd = [
        sys.executable, "-m", "PyInstaller",
        "--name=HajezNet",
        "--windowed",
        "--noconfirm",
        "--clean",
    ]

    ico_file = os.path.join(project_root, "assets", "icon.ico")
    png_file = os.path.join(project_root, "assets", "icon.png")
    manifest_path = os.path.join(project_root, "uac_manifest.xml")

    if sys.platform == "win32":
        with open(manifest_path, "w", encoding="utf-8") as f:
            f.write(UAC_MANIFEST_XML)
        cmd.append(f"--manifest={manifest_path}")
        if os.path.exists(ico_file):
            cmd.append(f"--icon={ico_file}")
    elif os.path.exists(png_file):
        cmd.append(f"--icon={png_file}")

    cmd.extend([
        f"--add-data={os.path.join(project_root, 'assets')}{os.pathsep}assets",
        f"--add-data={os.path.join(project_root, 'ui', 'i18n')}{os.pathsep}ui/i18n",
        f"--add-data={os.path.join(project_root, 'ui', 'styles')}{os.pathsep}ui/styles",
    ])

    hidden_imports = [
        "psutil",
        "PySide6.QtCore",
        "PySide6.QtWidgets",
        "PySide6.QtGui",
        "sqlite3",
    ]

    if sys.platform == "win32":
        try:
            import pydivert
            windivert_dll_dir = os.path.join(os.path.dirname(pydivert.__file__), "windivert_dll")
            if os.path.exists(windivert_dll_dir):
                cmd.append(f"--add-data={windivert_dll_dir}{os.pathsep}pydivert/windivert_dll")
        except ImportError:
            pass
        hidden_imports.extend([
            "pydivert", "win32com", "win32com.client",
            "win32service", "win32serviceutil", "win32event", "win32api", "win32gui",
        ])

    for hi in hidden_imports:
        cmd.extend(["--hidden-import", hi])

    cmd.append(os.path.join(project_root, "main.py"))
    print(f"Executing: {' '.join(cmd)}")
    subprocess.run(cmd, check=True)

    rescue_cmd = [
        sys.executable, "-m", "PyInstaller", "--onefile", "--windowed", "--noconfirm",
        "--name=HajezNetRescue",
        "--distpath", os.path.join(project_root, "dist", "HajezNet"),
        os.path.join(project_root, "rescue.py"),
    ]
    if sys.platform == "win32":
        rescue_cmd.insert(-1, f"--manifest={manifest_path}")
        if os.path.exists(ico_file):
            rescue_cmd.insert(-1, f"--icon={ico_file}")
    subprocess.run(rescue_cmd, check=True)
    print("\n[SUCCESS] HajezNet build completed in dist/HajezNet/")


if __name__ == "__main__":
    build_pyinstaller()
