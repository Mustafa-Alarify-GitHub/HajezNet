"""Offline recovery entry point. The monitor and packet capture are never loaded."""
import sys

from core.firewall import FirewallManager
from core.instance import acquire_instance
from core.saver import policy_lock, watch
from core.windows_updates import WindowsUpdateManager
from db.storage import Storage


def preview(db, fw):
    lines = []
    try:
        for rule in fw.get_all_hajeznet_rules():
            lines.append(f"{rule['app']}  ·  {rule['direction']}  ·  {rule['name']}")
    except Exception as exc:
        lines.append(f"تعذّر فحص جدار الحماية: {exc}")
    for key in db.backup_names():
        lines.append(f"{key}  ·  {db.get_system_backup(key)}")
    for path, rule in db.get_all_app_rules().items():
        lines.append(f"{path}  ·  حظر {rule['block_mode']}  ·  ↓ {rule['dl_limit_kbps']} / ↑ {rule['ul_limit_kbps']} KB/s")
    if db.get_setting("whitelist_mode_enabled", False) or db.get_setting("saver_trial", None):
        lines.append("وضع توفير البيانات نشط")
    for profile in db.get_all_network_profiles():
        if profile["is_hotspot"] or profile["auto_limit_dl_kbps"] or profile["auto_limit_ul_kbps"]:
            lines.append(f"ملف شبكة تلقائي  ·  {profile['ssid']}")
    return lines


def main():
    if len(sys.argv) == 3 and sys.argv[1] == "--watch":
        watch(sys.argv[2])
        return
    import tkinter as tk
    from tkinter import messagebox, ttk
    from tkinter.scrolledtext import ScrolledText

    root = tk.Tk()
    root.title("HajezNet Rescue — إنقاذ الشبكة")
    root.geometry("760x440")
    root.minsize(490, 300)
    db = Storage.get_instance()
    fw = FirewallManager.get_instance()
    ttk.Label(root, text="تعديلات حاجز نت المسجّلة على هذا الجهاز", anchor="e",
              font=("Segoe UI", 14)).pack(fill="x", padx=16, pady=12)
    report = ScrolledText(root, wrap="word", font=("Segoe UI", 10))
    report.pack(padx=16, fill="both", expand=True)

    def refresh():
        report.configure(state="normal")
        report.delete("1.0", "end")
        report.insert("1.0", "\n".join(preview(db, fw)) or "لا توجد تعديلات مسجّلة.")
        report.configure(state="disabled")

    def restore():
        guard = acquire_instance()
        if guard is None:
            messagebox.showinfo(root.title(), "أغلق حاجز نت من أيقونته بجانب الساعة ثم أعد المحاولة حتى لا يعيد تطبيق القواعد أثناء الاستعادة.")
            return
        try:
            if not messagebox.askyesno(root.title(), "إزالة قواعد حاجز نت واستعادة إعدادات الشبكة المحفوظة؟"):
                return
            legacy = any(db.get_system_backup(k) for k in ("services", "metered_registry"))
            include = legacy and messagebox.askyesno(root.title(), "تطبيق نسخة الإصدار القديم أيضًا؟ قد تستبدل تغييرات أجريتها لاحقًا.")
            with policy_lock():
                count, errors = WindowsUpdateManager.get_instance().reset_all_to_defaults(include)
            refresh()
            if errors:
                messagebox.showwarning(root.title(), "تعذّرت استعادة البنود التالية:\n" + "\n".join(errors))
            else:
                messagebox.showinfo(root.title(), f"اكتملت الاستعادة. قواعد جدار الحماية المُزالة: {count}")
        except Exception as exc:
            messagebox.showerror(root.title(), str(exc))
        finally:
            guard.Close()

    controls = ttk.Frame(root)
    controls.pack(fill="x", padx=16, pady=12)
    ttk.Button(controls, text="استعادة الشبكة", command=restore).pack(side="right")
    ttk.Button(controls, text="تحديث القائمة", command=refresh).pack(side="right", padx=8)
    refresh()
    root.mainloop()


if __name__ == "__main__":
    main()
