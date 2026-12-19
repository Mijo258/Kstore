# Local Development Restore Guide

This rollback removes the Render/Aiven deployment scaffolding and restores the
project to a clean local-development setup (`DEBUG = True`) while keeping every
feature from Stages 1–7 intact.

All commands below are for **you to run manually**. Nothing in this repository
executes them automatically.

---

## 1. What changed

| File | Rollback |
| --- | --- |
| `Kstore/settings.py` | Set `DEBUG = True`; `ALLOWED_HOSTS = ['127.0.0.1', 'localhost', '*']`; removed `RENDER_EXTERNAL_HOSTNAME` logic, `WhiteNoiseMiddleware`, `STATICFILES_STORAGE`, `dj_database_url`, and `CSRF_TRUSTED_ORIGINS = ['https://*.onrender.com']`; restored local MySQL `DATABASES`; restored local static/media settings; restored console email backend with env-driven SMTP settings instead of a hard-coded SMTP password. |
| `Kstore/__init__.py` | Prefers native `mysqlclient`; falls back to `pymysql.install_as_MySQLdb()` only when `MySQLdb` is unavailable. |
| `requirements.txt` | Removed deployment-only `gunicorn`, `whitenoise`, and `dj-database-url`; kept `mysqlclient`, `Pillow`, `pymysql`, and `cryptography`. |
| `README_LOCAL_RESTORE.md` | This guide. |

No models, views, templates, cart logic, services, email templates, WhatsApp
numbers, typography, or admin features were modified.

> **Security note:** The previous settings file contained a hard-coded Gmail app
> password. It has been removed, but you should revoke/rotate that app password
> in your Google Account and keep future SMTP credentials in environment
> variables only.

---

## 2. Remove deployment artifacts (manual)

From the project root:

```bash
rm -f build.sh
rm -rf staticfiles/
```

PowerShell equivalents:

```powershell
Remove-Item -Force -ErrorAction SilentlyContinue build.sh
Remove-Item -Recurse -Force -ErrorAction SilentlyContinue staticfiles
```

With `DEBUG = True` and `STATICFILES_STORAGE` removed, Django serves static
assets (CSS, JS, fonts, hero video and images) directly from `static/` during
`runserver`; `collectstatic` is no longer required for local development.

If you also have an unused virtualenv copy of removed packages, refresh it:

```bash
pip uninstall -y gunicorn whitenoise dj-database-url
```

---

## 3. Verify local MySQL connectivity

Make sure your local MySQL server is running and that the database exists.
The default local connection is:

- `NAME`: `kstore_db`
- `USER`: `root`
- `PASSWORD`: `27oCt2004.mijo` (override with `DB_PASSWORD` if different)
- `HOST`: `127.0.0.1`
- `PORT`: `3306`

Run:

```bash
python manage.py check
```

If your local MySQL password differs, set it for the session before running:

```bash
set DB_PASSWORD=your_local_password
```

```powershell
$env:DB_PASSWORD = "your_local_password"
```

Then verify migrations are current:

```bash
python manage.py migrate
```

---

## 4. Launch the local server

```bash
python manage.py runserver
```

Open:

```text
http://127.0.0.1:8000/
```

Admin dashboard:

```text
http://127.0.0.1:8000/admin/
```

---

## 5. Local verification checklist

- [ ] `python manage.py check` reports no errors and connects to local MySQL.
- [ ] `http://127.0.0.1:8000/` loads the home page with the hero video playing,
      poster image available, and Thmanyah Serif Display headings.
- [ ] Browser Network tab shows `/static/store/theme.css`,
      `/static/store/storefront.css`, `/static/store/cart.css`, and
      `/static/fonts/*` returning **200** without running `collectstatic`.
- [ ] `/products/` and a product detail page load product images from `/media/`.
- [ ] Adding an item to the cart opens the slide-over cart drawer; quantity
      updates and removal work.
- [ ] `/checkout/` renders the responsive form, validates Kuwait phone numbers,
      and completes a Cash on Delivery test order.
- [ ] Order confirmation `/checkout/success/<order_number>/` renders the receipt
      and the WhatsApp link targets `https://wa.me/201507155118`.
- [ ] Cancel/refresh console shows the invoice email rendered by the console
      email backend for a test checkout.
- [ ] `/admin/` loads the Glassy Admin dashboard, order list, granular status
      actions, and product management.
- [ ] Light/Dark theme toggle, email/phone LTR input isolation, footer
      «Powered by Mijo» button, and mobile responsive layout still work.

---

## 6. Optional: local-only SMTP test

To send real email during local testing, set environment variables instead of
hard-coding credentials:

```bash
set DJANGO_EMAIL_BACKEND=django.core.mail.backends.smtp.EmailBackend
set EMAIL_HOST=smtp.gmail.com
set EMAIL_PORT=587
set EMAIL_HOST_USER=your_account@gmail.com
set EMAIL_HOST_PASSWORD=your_app_password
set EMAIL_USE_TLS=True
```

Leave these unset to return to terminal console email output.
