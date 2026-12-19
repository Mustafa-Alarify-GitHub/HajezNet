import sys
from pathlib import Path

installer_dir = Path(SPECPATH)
root = installer_dir.parent
icon = root / "assets" / "icon.ico"
manifest = root / "uac_manifest.xml"
payload = Path(sys.argv[1])

analysis = Analysis(
    [str(installer_dir / "windows_setup.py")],
    datas=[
        (str(payload), "payload"),
        (str(icon), "assets"),
        (str(installer_dir / "setup.qss"), "."),
        (str(installer_dir / "windows_uninstall.ps1"), "."),
        (str(installer_dir / "setup-hero.png"), "."),
    ],
)

# The setup uses Qt's raster widgets. Its payload separately includes the app runtime.
setup_binaries = [
    entry for entry in analysis.binaries
    if Path(entry[0]).name.lower() != "opengl32sw.dll"
]

exe = EXE(
    PYZ(analysis.pure),
    analysis.scripts,
    setup_binaries,
    analysis.datas,
    name="HajezNet-Setup",
    console=False,
    icon=str(icon),
    manifest=str(manifest) if manifest.is_file() else None,
    uac_admin=True,
)
