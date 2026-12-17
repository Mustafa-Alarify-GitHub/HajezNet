# نشر وربط موقع حاجز نت (`hajeznet.firesoft.dev`) عبر GitHub و Nginx

تم تجهيز ملف النشر الآلي [deploy.yml](file:///c:/Users/mu/Desktop/New%20folder/HajezNet/.github/workflows/deploy.yml) بنفس أسلوب موقع **FireSoft** بحيث يتم تحديث الموقع تلقائياً على السيرفر مع كل `git push origin main`.

## 1. إضافة GitHub Secrets في مستودع HajezNet
من مستودع `Mustafa-Alarify-GitHub/HajezNet` على GitHub:
**Settings → Secrets and variables → Actions → New repository secret**، وأضف نفس المفاتيح الثلاثة المستخدمة في FireSoft:
- `SERVER_HOST`
- `SERVER_USER`
- `SERVER_PASSWORD`

## 2. استنساخ المستودع على السيرفر (مرة واحدة فقط)
```bash
cd /var/www
sudo git clone https://github.com/Mustafa-Alarify-GitHub/HajezNet.git /var/www/hajeznet
sudo git -C /var/www/hajeznet config core.fileMode false
sudo chown -R www-data:www-data /var/www/hajeznet/website
```
*(إذا كان المستودع خاصاً Private، استخدم مفتاح SSH Deploy Key أو توكن GitHub: `https://<GITHUB_TOKEN>@github.com/Mustafa-Alarify-GitHub/HajezNet.git`).*

## 3. إعداد DNS  س
أضف سجل `A` لنطاق `firesoft.dev`:
- **Type:** `A`
- **Name:** `hajeznet`
- **Value:** عنوان الـ IP الخاص بسيرفر FireSoft

## 4. إعداد Nginx (`/etc/nginx/sites-available/hajeznet.firesoft.dev`)
لاحظ أن `root` يشير إلى `/var/www/hajeznet/website` فقط حتى تبقى ملفات الكود المصدري و`.git` معزولة وغير مكشوفة للويب:

```nginx
server {
    listen 80;
    listen [::]:80;
    server_name hajeznet.firesoft.dev;

    root /var/www/hajeznet/website;
    index index.html;

    gzip on;
    gzip_vary on;
    gzip_types text/plain text/css application/javascript application/json image/svg+xml application/xml;

    location / {
        try_files $uri $uri/ =404;
    }

    location /downloads/ {
        gzip off;
        sendfile on;
        tcp_nopush on;
        tcp_nodelay on;
        add_header Content-Disposition "attachment";
        add_header X-Content-Type-Options "nosniff";
        add_header Cache-Control "public, max-age=3600";
    }

    location = /assets/js/download-config.js {
        add_header Cache-Control "no-cache, must-revalidate";
    }

    location ~* \.(css|js|png|jpg|jpeg|ico|svg|webp|woff2)$ {
        expires 30d;
        add_header Cache-Control "public, immutable";
    }

    location ~ /\. {
        deny all;
    }
}
```

ثم فعّل الموقع وشهادة SSL عبر Certbot:
```bash
sudo ln -s /etc/nginx/sites-available/hajeznet.firesoft.dev /etc/nginx/sites-enabled/
sudo nginx -t && sudo systemctl reload nginx
sudo certbot --nginx -d hajeznet.firesoft.dev
```
