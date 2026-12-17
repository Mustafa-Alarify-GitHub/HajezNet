"""
HajezNet Official Windows Setup Wizard (HajezNet-Setup.exe)
Developed by FireSoft (https://hajeznet.firesoft.dev)
Single-file UAC installer that extracts HajezNet.exe + HajezNetRescue.exe,
creates Desktop & Start Menu shortcuts, optional auto-start (--minimized),
and registers HajezNet cleanly in Windows Add/Remove Programs.
"""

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
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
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


def write_uninstaller(install_dir: Path, start_menu_dir: Path, desktop_lnk: Path, startup_lnk: Path):
    uninstall_cmd = install_dir / "Uninstall-HajezNet.cmd"
    uninstall_cmd.write_text(
        "@echo off\r\n"
        "echo Removing HajezNet...\r\n"
        "taskkill /F /IM HajezNet.exe >nul 2>&1\r\n"
        f'if exist "{install_dir}\\HajezNetRescue.exe" (\r\n'
        "  echo Note: Run HajezNetRescue.exe before uninstalling if you want to revert firewall rules.\r\n"
        ")\r\n"
        f'del /F /Q "{desktop_lnk}" >nul 2>&1\r\n'
        f'del /F /Q "{startup_lnk}" >nul 2>&1\r\n'
        f'rmdir /S /Q "{start_menu_dir}" >nul 2>&1\r\n'
        'reg delete "HKLM\\SOFTWARE\\Microsoft\\Windows\\CurrentVersion\\Uninstall\\HajezNet" /f >nul 2>&1\r\n'
        f'start "" /min cmd /c "timeout /t 2 /nobreak >nul & rmdir /S /Q \\"{install_dir}\\""\r\n'
        "exit /b 0\r\n",
        encoding="utf-8",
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
            winreg.SetValueEx(key, "UninstallString", 0, winreg.REG_SZ, f'"{uninstall_cmd}"')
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

    uninstall_cmd = write_uninstaller(install_dir, start_menu_dir, desktop_lnk, startup_lnk)
    register_uninstall_entry(install_dir, uninstall_cmd, max(1, total_bytes // 1024))
    if progress_cb:
        progress_cb(100)
    return exe_path


def run_gui():
    import tkinter as tk
    from tkinter import filedialog, messagebox, ttk

    lang = {"code": "ar"}
    texts = {
        "ar": {
            "title": f"تثبيت حاجز نت (HajezNet v{VERSION}) — FireSoft",
            "heading": "معالج تثبيت حاجز نت (HajezNet)",
            "sub": f"الإصدار {VERSION} لويندوز 10 و 11 (64 بت) • تطوير FireSoft",
            "dir_lbl": "مسار التثبيت:",
            "browse": "استعراض...",
            "opt_desktop": "إنشاء اختصار على سطح المكتب",
            "opt_start": "إضافة اختصار في قائمة ابدأ (مع أداة الإنقاذ HajezNetRescue)",
            "opt_auto": "تشغيل تلقائي مصغّراً مع بدء ويندوز (--minimized)",
            "opt_launch": "تشغيل حاجز نت مباشرة بعد اكتمال التثبيت",
            "install": "تثبيت الآن",
            "installing": "جاري تثبيت الملفات وتهيئة الاختصارات...",
            "done_btn": "إنهاء",
            "cancel": "إلغاء",
            "done_msg": "تم تثبيت حاجز نت (HajezNet) بنجاح!",
            "lang_btn": "English",
        },
        "en": {
            "title": f"HajezNet v{VERSION} Setup — FireSoft",
            "heading": "HajezNet Setup Wizard",
            "sub": f"Version {VERSION} for Windows 10 / 11 (64-bit) • By FireSoft",
            "dir_lbl": "Installation Folder:",
            "browse": "Browse...",
            "opt_desktop": "Create Desktop shortcut",
            "opt_start": "Create Start Menu shortcuts (includes HajezNetRescue)",
            "opt_auto": "Start automatically minimized with Windows (--minimized)",
            "opt_launch": "Launch HajezNet after setup finishes",
            "install": "Install Now",
            "installing": "Installing files and creating shortcuts...",
            "done_btn": "Finish",
            "cancel": "Cancel",
            "done_msg": "HajezNet has been installed successfully!",
            "lang_btn": "العربية",
        },
    }

    root = tk.Tk()
    root.geometry("540x420")
    root.resizable(False, False)
    root.configure(bg="#0D1525")

    ico = resource_path("assets/icon.ico")
    if ico.exists():
        try:
            root.iconbitmap(str(ico))
        except Exception:
            pass

    style = ttk.Style(root)
    style.theme_use("clam")
    style.configure("TProgressbar", troughcolor="#152035", background="#147DF5", bordercolor="#2B3B59", lightcolor="#29A5FF", darkcolor="#147DF5")

    header = tk.Frame(root, bg="#13223F", height=84)
    header.pack(fill="x")
    header.pack_propagate(False)

    lbl_head = tk.Label(header, bg="#13223F", fg="#FFFFFF", font=("Segoe UI", 14, "bold"))
    lbl_head.pack(anchor="e", padx=20, pady=(14, 2))
    lbl_sub = tk.Label(header, bg="#13223F", fg="#7DD3FC", font=("Segoe UI", 9))
    lbl_sub.pack(anchor="e", padx=20)

    btn_lang = tk.Button(header, bg="#1C2E52", fg="#E2E8F0", relief="flat", font=("Segoe UI", 8, "bold"), padx=10, pady=3, cursor="hand2")
    btn_lang.place(x=16, y=16)

    body = tk.Frame(root, bg="#0D1525", padx=24, pady=18)
    body.pack(fill="both", expand=True)

    lbl_dir = tk.Label(body, bg="#0D1525", fg="#CBD5E1", font=("Segoe UI", 10, "bold"))
    lbl_dir.pack(anchor="e", pady=(0, 6))

    dir_row = tk.Frame(body, bg="#0D1525")
    dir_row.pack(fill="x", pady=(0, 14))
    default_dir = Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / "HajezNet"
    dir_var = tk.StringVar(value=str(default_dir))
    entry_dir = tk.Entry(dir_row, textvariable=dir_var, bg="#152035", fg="#FFFFFF", insertbackground="#FFFFFF", relief="flat", font=("Segoe UI", 10))
    entry_dir.pack(side="left", fill="x", expand=True, ipady=6, padx=(0, 8))

    def choose_dir():
        d = filedialog.askdirectory(initialdir=dir_var.get())
        if d:
            dir_var.set(str(Path(d) / "HajezNet") if Path(d).name.lower() != "hajeznet" else d)

    btn_browse = tk.Button(dir_row, command=choose_dir, bg="#1E2F4F", fg="#FFFFFF", relief="flat", font=("Segoe UI", 9, "bold"), padx=12, pady=5, cursor="hand2")
    btn_browse.pack(side="right")

    var_desktop = tk.BooleanVar(value=True)
    var_start = tk.BooleanVar(value=True)
    var_auto = tk.BooleanVar(value=False)
    var_launch = tk.BooleanVar(value=True)

    chk_opts = []
    for var in (var_desktop, var_start, var_auto, var_launch):
        c = tk.Checkbutton(
            body, variable=var, bg="#0D1525", fg="#E2E8F0", selectcolor="#147DF5",
            activebackground="#0D1525", activeforeground="#FFFFFF", font=("Segoe UI", 9)
        )
        c.pack(anchor="e", pady=3)
        chk_opts.append(c)

    lbl_status = tk.Label(body, text="", bg="#0D1525", fg="#7DD3FC", font=("Segoe UI", 9, "bold"))
    lbl_status.pack(anchor="e", pady=(10, 4))

    progress = ttk.Progressbar(body, mode="determinate", maximum=100)
    progress.pack(fill="x", pady=(0, 14))

    footer = tk.Frame(root, bg="#0D1525", padx=24, pady=12)
    footer.pack(fill="x")

    installed_exe = {"path": None}

    def start_install():
        if installed_exe["path"]:
            if var_launch.get() and installed_exe["path"].exists():
                subprocess.Popen([str(installed_exe["path"])], cwd=str(installed_exe["path"].parent))
            root.destroy()
            return

        btn_install.config(state="disabled")
        btn_cancel.config(state="disabled")
        btn_browse.config(state="disabled")
        lbl_status.config(text=texts[lang["code"]]["installing"])

        def worker():
            try:
                exe = perform_install(
                    Path(dir_var.get().strip()),
                    var_desktop.get(),
                    var_start.get(),
                    var_auto.get(),
                    progress_cb=lambda p: root.after(0, lambda v=p: progress.configure(value=v)),
                )
                installed_exe["path"] = exe

                def on_done():
                    lbl_status.config(text=texts[lang["code"]]["done_msg"], fg="#4ECA83")
                    btn_install.config(state="normal", text=texts[lang["code"]]["done_btn"], bg="#10B981")
                    btn_cancel.config(state="normal")

                root.after(0, on_done)
            except Exception as exc:
                root.after(0, lambda: (
                    messagebox.showerror("HajezNet Setup", str(exc)),
                    btn_install.config(state="normal"),
                    btn_cancel.config(state="normal"),
                    btn_browse.config(state="normal"),
                ))

        threading.Thread(target=worker, daemon=True).start()

    btn_install = tk.Button(footer, command=start_install, bg="#147DF5", fg="#FFFFFF", relief="flat", font=("Segoe UI", 10, "bold"), padx=24, pady=7, cursor="hand2")
    btn_install.pack(side="right")

    btn_cancel = tk.Button(footer, command=root.destroy, bg="#1C2C46", fg="#CBD5E1", relief="flat", font=("Segoe UI", 10), padx=16, pady=7, cursor="hand2")
    btn_cancel.pack(side="left")

    def apply_lang():
        t = texts[lang["code"]]
        anc = "e" if lang["code"] == "ar" else "w"
        root.title(t["title"])
        lbl_head.config(text=t["heading"])
        lbl_head.pack_configure(anchor=anc)
        lbl_sub.config(text=t["sub"])
        lbl_sub.pack_configure(anchor=anc)
        lbl_dir.config(text=t["dir_lbl"])
        lbl_dir.pack_configure(anchor=anc)
        btn_browse.config(text=t["browse"])
        for c, key in zip(chk_opts, ("opt_desktop", "opt_start", "opt_auto", "opt_launch")):
            c.config(text=t[key])
            c.pack_configure(anchor=anc)
        btn_install.config(text=t["done_btn"] if installed_exe["path"] else t["install"])
        btn_cancel.config(text=t["cancel"])
        btn_lang.config(text=t["lang_btn"])

    def toggle_lang():
        lang["code"] = "en" if lang["code"] == "ar" else "ar"
        apply_lang()

    btn_lang.config(command=toggle_lang)
    apply_lang()
    root.mainloop()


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
