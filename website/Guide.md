# الدليل الشامل لمشروع حاجز نت (HajezNet) وطريقة إصدار نسخة جديدة

يشرح هذا الدليل كل ما يخص **حاجز نت (HajezNet)**: كيف يعمل البرنامج من الداخل، دور كل مجلد وملف، كيف يرتبط بالموقع التعريفي وموقع **FireSoft**، والخطوات العملية الدقيقة لإصدار أي نسخة جديدة (مثلاً `v1.1.0`) وبنائها ونشرها على السيرفر.

---

## 1. نظرة عامة على معمارية البرنامج

**حاجز نت (HajezNet)** هو تطبيق سطح مكتب مكتوب بلغة **Python** وواجهة **PySide6 (Qt6)** ويعمل **100% محلياً** على جهاز المستخدم بدون أي خوادم خارجية أو تتبع، مع دعم **Windows و Linux و macOS** واللغتين **العربية والإنجليزية** والوضعين **الليلي والنهاري**.

```mermaid
flowchart TD
    UI["طبقة الواجهة (ui/)\nPySide6 Fluent Dark & Light\nالمراقبة · التحديثات · الإحصائيات · الإعدادات"]
    MAIN["نقطة الدخول\nmain.py"]
    RESCUE["أداة الإنقاذ المستقلة\nrescue.py -> HajezNetRescue.exe"]
    DB["قاعدة البيانات المحلية (db/storage.py)\nSQLite: سجل الاستهلاك · القواعد · النسخ الاحتياطي"]

    subgraph CORE ["النواة الهندسية (core/)"]
        TRAFFIC["traffic_engine.py\nقياس السرعة وتحديدها (Token Bucket)"]
        FW["firewall.py\nالجدار الناري: Windows COM / Linux nft / macOS socketfilterfw"]
        UPD["windows_updates.py\nإيقاف التحديثات والاتصال المحدود"]
        SAVER["saver.py\nمفتاح توفير البيانات + تجربة الأمان 60 ثانية"]
        NET["network_profiles.py\nكشف Wi-Fi SSID والهوتسبوت"]
        ADMIN["admin.py & instance.py\nصلاحيات المسؤول + منع التكرار"]
    end

    MAIN --> UI
    MAIN --> CORE
    UI --> CORE
    UI --> DB
    CORE --> DB
    SAVER -. "يراقب تجربة 60 ثانية" .-> RESCUE
    RESCUE --> FW
    RESCUE --> UPD
    RESCUE --> DB
```

---

## 2. خريطة ملفات المشروع (ماذا يفعل كل ملف؟)

### أ) ملفات التشغيل الرئيسية
| الملف | الوظيفة |
| :--- | :--- |
| [main.py](file:///c:/Users/mu/Desktop/New%20folder/HajezNet/main.py) | نقطة تشغيل البرنامج الرئيسية: يطلب صلاحيات المسؤول (UAC/pkexec/osascript)، يمنع فتح نسختين في وقت واحد، يضبط اللغة، ويفتح النافذة الرئيسية (ويدعم `--minimized` للتشغيل المصغّر بجوار الساعة). |
| [rescue.py](file:///c:/Users/mu/Desktop/New%20folder/HajezNet/rescue.py) | أداة الإنقاذ المستقلة (`HajezNetRescue.exe`): تعمل بدون تحميل محرك الشبكة نهائياً؛ لها وظيفتان: (1) مراقبة تجربة وضع التوفير لمدة 60 ثانية والتراجع التلقائي لو انقطع الاتصال، (2) واجهة طوارئ تزيل كافة قواعد حاجز نت وتعيد إعدادات النظام المحفوظة بنقرة واحدة. |
| [requirements.txt](file:///c:/Users/mu/Desktop/New%20folder/HajezNet/requirements.txt) | حزم Python المطلوبة مع تحديد حزم ويندوز فقط (`pywin32` و`pydivert`) تلقائياً ليعمل `pip install -r requirements.txt` على ويندوز ولينكس وماك دون مشاكل. |

### ب) مجلد النواة (`core/`) — القلب التقني للبرنامج
| الملف | دوره على Windows | دوره على Linux و macOS |
| :--- | :--- | :--- |
| [traffic_engine.py](file:///c:/Users/mu/Desktop/New%20folder/HajezNet/core/traffic_engine.py) | يستخدم محرك **WinDivert** بوضع `SNIFF` السريع للمراقبة دون إبطاء، ويتحول لوضع الاعتراض مع خوارزمية **Token Bucket** فقط عند تحديد سرعة لتطبيق معين. | يعمل عبر قياس **psutil** المباشر دون الحاجة لمحرك WinDivert. |
| [firewall.py](file:///c:/Users/mu/Desktop/New%20folder/HajezNet/core/firewall.py) | يدير **Windows Firewall** عبر واجهة COM ويسمي جميع قواعده بالبادئة `HajezNet_` لعزلها وحذفها بنظافة. | على Linux يستخدم `nftables` أو `iptables`، وعلى macOS يستخدم `socketfilterfw`. |
| [windows_updates.py](file:///c:/Users/mu/Desktop/New%20folder/HajezNet/core/windows_updates.py) | يتحكم بـ `wuauserv`, `UsoSvc`, `BITS`, `DoSvc`، ويفعل الاتصال المحدود (Metered) في الريجستري، ويكشف محدّثات Google/Edge/OneDrive/Office/Adobe. | على Linux يدير `apt-daily.timer` و`unattended-upgrades` و`nmcli` metered، وعلى macOS يدير `softwareupdate` و`AutomaticDownload`. |
| [saver.py](file:///c:/Users/mu/Desktop/New%20folder/HajezNet/core/saver.py) | يدير **مفتاح توفير البيانات الشامل (القائمة البيضاء)** وقفل التزامن ومهلة التجربة الآمنة **60 ثانية** المرتبطة بـ `HajezNetRescue`. | نفس الآلية باستخدام أقفال `fcntl` وملف إشارة جاهزية للعمل بأمان تام. |
| [network_profiles.py](file:///c:/Users/mu/Desktop/New%20folder/HajezNet/core/network_profiles.py) | يكشف اسم شبكة الـ Wi-Fi عبر `netsh wlan` ويفعّل وضع التوفير تلقائياً عند الاتصال بهوتسبوت معرّف. | عبر `nmcli`/`iwgetid` على Linux و`networksetup` على macOS. |
| [process_mapper.py](file:///c:/Users/mu/Desktop/New%20folder/HajezNet/core/process_mapper.py) | يربط كل منفذ شبكة (`Port + TCP/UDP`) برقم العملية (`PID`) ومسار البرنامج وخدمات `svchost.exe`. | يربط المنافذ بالعمليات ويكشف وحدات `systemd` على Linux. |
| [admin.py](file:///c:/Users/mu/Desktop/New%20folder/HajezNet/core/admin.py) و[instance.py](file:///c:/Users/mu/Desktop/New%20folder/HajezNet/core/instance.py) | فحص وطلب UAC ومنع تكرار التشغيل عبر Windows Mutex. | فحص Root وطلب `pkexec` / `osascript` ومنع التكرار عبر `fcntl.flock`. |

### ج) قاعدة البيانات والواجهة والأيقونات
- **قاعدة البيانات ([db/storage.py](file:///c:/Users/mu/Desktop/New%20folder/HajezNet/db/storage.py)):** تحفظ سجل الاستهلاك اليومي، قواعد البرامج، القائمة البيضاء، ملفات الشبكات، وسجل النسخ الاحتياطي لإعدادات النظام قبل تعديلها. موقعها:
  - Windows: `%LOCALAPPDATA%\HajezNet\hajeznet.db`
  - Linux: `~/.local/share/HajezNet/hajeznet.db`
  - macOS: `~/Library/Application Support/HajezNet/hajeznet.db`
- **الواجهة (`ui/`):**
  - [main_window.py](file:///c:/Users/mu/Desktop/New%20folder/HajezNet/ui/main_window.py): الإطار الرئيسي والتنقل الجانبي ومفتاح توفير البيانات.
  - `ui/views/`: الشاشات الأربع ([monitor_view.py](file:///c:/Users/mu/Desktop/New%20folder/HajezNet/ui/views/monitor_view.py)، [updates_view.py](file:///c:/Users/mu/Desktop/New%20folder/HajezNet/ui/views/updates_view.py)، [analytics_view.py](file:///c:/Users/mu/Desktop/New%20folder/HajezNet/ui/views/analytics_view.py)، [settings_view.py](file:///c:/Users/mu/Desktop/New%20folder/HajezNet/ui/views/settings_view.py)) وسجل القواعد ([rule_history.py](file:///c:/Users/mu/Desktop/New%20folder/HajezNet/ui/views/rule_history.py)).
  - `ui/widgets/`: الأداة العائمة ([floating_monitor.py](file:///c:/Users/mu/Desktop/New%20folder/HajezNet/ui/widgets/floating_monitor.py)) وأيقونة صينية النظام ([tray_icon.py](file:///c:/Users/mu/Desktop/New%20folder/HajezNet/ui/widgets/tray_icon.py)).
  - `ui/i18n/`: ترجمات البرنامج ([ar.json](file:///c:/Users/mu/Desktop/New%20folder/HajezNet/ui/i18n/ar.json) و[en.json](file:///c:/Users/mu/Desktop/New%20folder/HajezNet/ui/i18n/en.json)).
  - `ui/styles/`: تنسيقات الوضع الليلي ([dark.qss](file:///c:/Users/mu/Desktop/New%20folder/HajezNet/ui/styles/dark.qss)) والنهاري ([light.qss](file:///c:/Users/mu/Desktop/New%20folder/HajezNet/ui/styles/light.qss)).
- **الأيقونات (`assets/`):** [icon.png](file:///c:/Users/mu/Desktop/New%20folder/HajezNet/assets/icon.png) و[icon.ico](file:///c:/Users/mu/Desktop/New%20folder/HajezNet/assets/icon.ico).

### د) البناء والتثبيت والموقع التعريفي
- [build.py](file:///c:/Users/mu/Desktop/New%20folder/HajezNet/build.py): يجمّع البرنامج بـ PyInstaller إلى `dist/HajezNet/HajezNet.exe` + `HajezNetRescue.exe`.
- [installer/windows_setup.py](file:///c:/Users/mu/Desktop/New%20folder/HajezNet/installer/windows_setup.py): واجهة معالج التثبيت الرسمي لويندوز (`HajezNet-Setup.exe`).
- [installer/linux/install.sh](file:///c:/Users/mu/Desktop/New%20folder/HajezNet/installer/linux/install.sh) و[installer/macos/Install_HajezNet.command](file:///c:/Users/mu/Desktop/New%20folder/HajezNet/installer/macos/Install_HajezNet.command): سكربتات التثبيت التلقائي للينكس وماك.
- [package_release.py](file:///c:/Users/mu/Desktop/New%20folder/HajezNet/package_release.py): يأخذ الناتج من `dist/HajezNet/` ويجهّز تلقائياً **كافة ملفات التحميل الـ 4** داخل `website/downloads/` ويحدّث [download-config.js](file:///c:/Users/mu/Desktop/New%20folder/HajezNet/website/assets/js/download-config.js) بالأحجام والروابط.
- `website/`: الموقع الرسمي لـ `hajeznet.firesoft.dev` ([index.html](file:///c:/Users/mu/Desktop/New%20folder/HajezNet/website/index.html)، [style.css](file:///c:/Users/mu/Desktop/New%20folder/HajezNet/website/assets/css/style.css)، [main.js](file:///c:/Users/mu/Desktop/New%20folder/HajezNet/website/assets/js/main.js)، [translations.js](file:///c:/Users/mu/Desktop/New%20folder/HajezNet/website/assets/js/translations.js)، ودليل النشر [DEPLOY.md](file:///c:/Users/mu/Desktop/New%20folder/HajezNet/website/DEPLOY.md)).
- معرض مشاريع FireSoft: مضاف كأول مشروع (`id: 7`) داخل [pages-data.js](file:///C:/Users/mu/Desktop/2/New%20folder/fireSoft/fireSoft/assets/js/pages-data.js) و[pages-controller.js](file:///C:/Users/mu/Desktop/2/New%20folder/fireSoft/fireSoft/assets/js/pages-controller.js) ببطاقة [project-hajeznet.svg](file:///C:/Users/mu/Desktop/2/New%20folder/fireSoft/fireSoft/assets/images/portfolio/project-hajeznet.svg).

---

## 3. كيف تعمل نسخة جديدة (Release) خطوة بخطوة؟

لنفترض أنك أضفت ميزة جديدة أو أصلحت خطأ وتريد إطلاق الإصدار **`1.1.0`**. اتبع هذه الخطوات بالترتيب:

```mermaid
flowchart LR
    S1["1. عدّل الكود وجرّب\npython main.py"] --> S2["2. شغّل الاختبارات\nunittest"]
    S2 --> S3["3. حدّث رقم الإصدار\nإلى 1.1.0"]
    S3 --> S4["4. ابنِ النسخة التنفيذية\npython build.py"]
    S4 --> S5["5. جهّز الحزم والمثبت\npython package_release.py"]
    S5 --> S6["6. ارفع مجلد website/\nإلى السيرفر"]
```

### الخطوة 1: عدّل الكود وجرّبه محلياً
افتح PowerShell (يفضّل كمسؤول) داخل مجلد المشروع:
```powershell
cd "c:\Users\mu\Desktop\New folder\HajezNet"
python main.py
```

### الخطوة 2: شغّل الاختبارات للتأكد من سلامة النواة
```powershell
python -m unittest discover -s tests -v
```
يجب أن تظهر النتيجة `OK` لجميع الاختبارات قبل البناء.

### الخطوة 3: غيّر رقم الإصدار إلى الرقم الجديد (مثلاً `1.1.0`)
غيّر `1.0.0` إلى `1.1.0` في هذه الأماكن المحددة فقط:
1. [package_release.py](file:///c:/Users/mu/Desktop/New%20folder/HajezNet/package_release.py#L20-L23) — عدّل `VERSION = "1.1.0"` وتاريخ الإصدار `RELEASE_DATE_AR` / `RELEASE_DATE_EN` / `RELEASE_ISO`.
2. [installer/windows_setup.py](file:///c:/Users/mu/Desktop/New%20folder/HajezNet/installer/windows_setup.py#L17) — عدّل `VERSION = "1.1.0"`.
3. [installer/linux/install.sh](file:///c:/Users/mu/Desktop/New%20folder/HajezNet/installer/linux/install.sh#L11) — عدّل رقم الإصدار في سطر العنوان.
4. [installer/macos/Install_HajezNet.command](file:///c:/Users/mu/Desktop/New%20folder/HajezNet/installer/macos/Install_HajezNet.command#L10) و[السطرين 44–45](file:///c:/Users/mu/Desktop/New%20folder/HajezNet/installer/macos/Install_HajezNet.command#L44-L45) (`CFBundleVersion` و`CFBundleShortVersionString`).
5. [website/index.html](file:///c:/Users/mu/Desktop/New%20folder/HajezNet/website/index.html#L59) — حدّث `softwareVersion` والروابط الاحتياطية في [الأسطر 335–337](file:///c:/Users/mu/Desktop/New%20folder/HajezNet/website/index.html#L335-L337) (أما الأزرار والأحجام فتتحدث تلقائياً من `download-config.js`).

> [!TIP]
> إذا كنت تبني إصلاحاً سريعاً على **نفس رقم الإصدار** (`1.0.0`)، احذف الملف القديم `website\downloads\HajezNet-v1.0.0-Windows-x64.zip` أولاً لأن `package_release.py` يعيد استخدام ملف الـ ZIP إذا وجده بنفس الاسم! أما عند تغيير رقم الإصدار إلى `1.1.0` فسيبني ملفاً جديداً تلقائياً (ويمكنك حذف ملفات `v1.0.0` القديمة من `website\downloads\`).

### الخطوة 4: ابنِ ملفات ويندوز التنفيذية (`HajezNet.exe` و`HajezNetRescue.exe`)
```powershell
python build.py
```
- ينتج عنه مجلد `dist\HajezNet\` محتوياً على `HajezNet.exe` و`HajezNetRescue.exe` ومكتبات PySide6 وWinDivert والأيقونات والترجمات.
- جرّب تشغيل `dist\HajezNet\HajezNet.exe` مباشرة للتأكد أن كل شيء يعمل بسلاسة قبل التغليف.

### الخطوة 5: جهّز المثبت الرسمي `HajezNet-Setup.exe` وحزم جميع الأنظمة
```powershell
python package_release.py
```
يقوم هذا السكربت تلقائياً بـ 5 مهام في أمر واحد:
1. يضغط `dist\HajezNet\` إلى `website\downloads\HajezNet-v1.1.0-Windows-x64.zip`.
2. يجمّع المعالج `installer\windows_setup.py` مدمجاً معه النسخة المضغوطة والأيقونة إلى `website\downloads\HajezNet-Setup.exe`.
3. يجهّز حزمة لينكس `website\downloads\HajezNet-v1.1.0-Linux.tar.gz`.
4. يجهّز حزمة ماك `website\downloads\HajezNet-v1.1.0-macOS.tar.gz`.
5. يحدّث [website/assets/js/download-config.js](file:///c:/Users/mu/Desktop/New%20folder/HajezNet/website/assets/js/download-config.js) تلقائياً برقم الإصدار الجديد والأحجام الدقيقة والروابط الجديدة لكل نظام!

### الخطوة 6: اختبر الموقع محلياً قبل النشر
```powershell
python -m http.server 8080 --directory "c:\Users\mu\Desktop\New folder\HajezNet\website"
```
افتح في متصفحك: `http://127.0.0.1:8080` وتأكد من رقم الإصدار الجديد وروابط التنزيل.

### الخطوة 7: ارفع الموقع على السيرفر (`hajeznet.firesoft.dev`)
- ارفع محتويات مجلد `website/` بالكامل إلى `/var/www/hajeznet` على سيرفر **FireSoft** (راجع إعدادات Nginx وCertbot الجاهزة في [DEPLOY.md](file:///c:/Users/mu/Desktop/New%20folder/HajezNet/website/DEPLOY.md)).
- ولا تنسَ دفع تحديثات مجلد `fireSoft` إلى مستودع FireSoft (`git push origin main`) حتى يظهر مشروع **حاجز نت** تلقائياً في معرض أعمال موقع فاير سوفت عبر خط النشر الآلي الموجود لديكم.

---

## 4. كيف تغيّر الأيقونة أو النصوص مستقبلاً؟

- **تغيير أيقونة التطبيق والموقع:**
  1. استبدل [assets/icon.png](file:///c:/Users/mu/Desktop/New%20folder/HajezNet/assets/icon.png) (`512×512` شفاف) و[assets/icon.ico](file:///c:/Users/mu/Desktop/New%20folder/HajezNet/assets/icon.ico).
  2. انسخهما إلى `website/assets/images/hajeznet-icon.png` و`website/assets/images/favicon.ico`.
  3. احذف الـ ZIP القديم من `website/downloads/` ثم شغّل `python build.py` يليه `python package_release.py`.
- **تعديل نصوص التطبيق:** عدّل [ui/i18n/ar.json](file:///c:/Users/mu/Desktop/New%20folder/HajezNet/ui/i18n/ar.json) و[ui/i18n/en.json](file:///c:/Users/mu/Desktop/New%20folder/HajezNet/ui/i18n/en.json).
- **تعديل نصوص الموقع التعريفي:** عدّل [website/assets/js/translations.js](file:///c:/Users/mu/Desktop/New%20folder/HajezNet/website/assets/js/translations.js).
- **بناء نسخ تنفيذية مستقلة (Standalone) على Linux و macOS تلقائياً:** يوجد ملف أتمتة جاهز داخل المستودع في [.github/workflows/build-releases.yml](file:///c:/Users/mu/Desktop/New%20folder/HajezNet/.github/workflows/build-releases.yml) يعمل عند دفع Tag جديد مثل `git tag v1.1.0` ثم `git push origin v1.1.0` أو بتشغيله يدوياً من Actions، ليبني حزم Windows وUbuntu وmacOS تلقائياً.
