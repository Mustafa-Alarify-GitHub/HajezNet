# نشر موقع حاجز نت على `hajeznet.firesoft.dev`

تم تصميم الموقع كملفات ثابتة فائقة السرعة متوافقة تماماً مع بنية النشر الخاصة بـ **FireSoft** على خادم Nginx.

## 1. إعداد DNS
أضف سجل `A` (أو `CNAME`) لنطاق `firesoft.dev`:
- **Type:** `A`
- **Name:** `hajeznet`
- **Value:** عنوان الـ IP الخاص بسيرفر FireSoft

## 2. إعداد Nginx على السيرفر
ضع محتويات مجلد `website/` في `/var/www/hajeznet` ثم أنشئ ملف `/etc/nginx/sites-available/hajeznet.firesoft.dev`:

```nginx
server {
    listen 80;
    server_name hajeznet.firesoft.dev;

    root /var/www/hajeznet;
    index index.html;

    location / {
        try_files $uri $uri/ =404;
    }

    # تقديم ملفات التنزيل مباشرة بسرعة عالية
    location /downloads/ {
        add_header Content-Disposition "attachment";
        add_header X-Content-Type-Options "nosniff";
        sendfile on;
        tcp_nopush on;
    }

    location ~* \.(css|js|png|ico|svg|webp|woff2)$ {
        expires 30d;
        add_header Cache-Control "public, immutable";
    }
}
```

ثم فعّل الموقع وشهادة SSL عبر Certbot:
```bash
sudo ln -s /etc/nginx/sites-available/hajeznet.firesoft.dev /etc/nginx/sites-enabled/
sudo nginx -t && sudo systemctl reload nginx
sudo certbot --nginx -d hajeznet.firesoft.dev
```

## 3. تحديث إصدار التحميل مستقبلاً
بعد بناء نسخة جديدة عبر `python build.py`، شغّل:
```powershell
python package_release.py
```
سيقوم السكربت تلقائياً بضغط النسخة الجديدة داخل `website/downloads/` وحساب بصمة `SHA-256` وتحديث ملف `website/assets/js/download-config.js`.
