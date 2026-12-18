# Kstore — Django REST Marketplace Backend

Kstore is a complete, MySQL-backed Django REST Framework API for an online market. It
provides JWT authentication, vendor-owned products, categories, nested product
specifications, image and 3D-model media, and first-party traffic analytics. Django serves
an Arabic storefront and keeps order management in Django Admin. The same-origin
development API workbench lives in the root `templates/` directory.
[Test the storefront intro](README_HERO_AUTOPLAY.md) · [Storefront routing guide](README_ROUTING_FIX.md) · [Client customization guide](CLIENT_CUSTOMIZATION_GUIDE.md)

The backend deliberately uses only:

- Django 5.2
- Django REST Framework
- djangorestframework-simplejwt
- django-cors-headers
- mysqlclient
- Pillow

No analytics, filtering, or specification library is required. Filtering, search,
traffic middleware, and dashboard statistics are implemented with Django ORM and DRF
primitives.

---

## Contents

1. [What is implemented](#1-what-is-implemented)
2. [Project structure](#2-project-structure)
3. [Setup and installation](#3-setup-and-installation)
4. [Environment configuration](#4-environment-configuration)
5. [Architecture](#5-architecture)
6. [API reference](#6-api-reference)
7. [Postman testing guide](#7-postman-testing-guide)
8. [Admin dashboard](#8-admin-dashboard)
9. [Client customization and extension guide](#9-client-customization-and-extension-guide)
10. [Production checklist](#10-production-checklist)
11. [Troubleshooting](#11-troubleshooting)

---

## 1. What is implemented

### Accounts

- `CustomUser` extending `AbstractUser`.
- Unique, required email.
- Phone number, address, and marketplace vendor flag.
- Registration with password confirmation and Django password validators.
- JWT login, refresh, and role claims.
- Authenticated profile retrieval and update.

### Store

- Categories with generated, unique slugs.
- Products owned by vendors, with pricing, discount pricing, inventory, and active state.
- Nested specifications such as material, weight, and dimensions.
- Product media supporting images and optional `.glb` / `.gltf` assets for Three.js.
- Order and order-item management in Django Admin.
- Public product/category browsing and vendor-restricted product management.
- Search, filtering, ordering, and pagination without third-party filter packages.
- Full Django Admin configuration with product specification/media inlines.

### Analytics

- Request-level `SiteVisit` records.
- Custom `TrafficAnalyticsMiddleware`.
- Excludes `/admin/`, `/static/`, `/media/`, and `/test-media/`.
- Resolves session users and Bearer-token users.
- Captures IP, path, method, timestamp, and user agent.
- Read-only raw visit log plus an admin statistics dashboard showing total visits,
  unique visitors, unique users, unique IPs, visits today, and most-visited endpoints.

### Storefront and development API workbench

- `/` opens with the muted workshop film, then reveals the catalog and custom-order links over its final gallery frame. [Workshop film guide](README_HERO_AUTOPLAY.md)
- `/products/` and `/products/<slug>/` serve the customer catalog and product detail pages.
- `/sign-in/` and `/register/` provide Django session authentication for the storefront.
- With `DEBUG=True`, `/api-lab/` serves the workbench through `templates/api_lab.html`.
- Register/login with JWT storage in `localStorage`.
- Automatic access-token refresh on a 401 response.
- Product browsing with search, category, in-stock, ordering, and pagination controls.
- Product creation with `FormData`, dynamic specifications, image upload, 3D upload, and
  featured-media selection.
- Raw JSON response viewer for debugging.

---

## 2. Project structure

```text
Kstore/
├── Kstore/
│   ├── __init__.py
│   ├── asgi.py
│   ├── middleware.py
│   ├── settings.py
│   ├── urls.py
│   └── wsgi.py
├── accounts/
│   ├── admin.py
│   ├── apps.py
│   ├── forms.py
│   ├── migrations/
│   │   ├── 0001_initial.py
│   │   └── __init__.py
│   ├── models.py
│   ├── serializers.py
│   ├── urls.py
│   └── views.py
├── store/
│   ├── admin.py
│   ├── apps.py
│   ├── migrations/
│   │   ├── 0001_initial.py
│   │   └── __init__.py
│   ├── models.py
│   ├── permissions.py
│   ├── serializers.py
│   ├── urls.py
│   ├── utils.py
│   └── views.py
├── analytics/
│   ├── admin.py
│   ├── apps.py
│   ├── middleware.py
│   ├── migrations/
│   │   ├── 0001_initial.py
│   │   └── __init__.py
│   ├── models.py
│   └── templates/
│       └── admin/
│           └── analytics/
│               └── sitevisit/
│                   └── change_list.html
├── templates/
│   ├── base.html
│   ├── index.html
│   └── store/
│       ├── product_detail.html
│       └── product_list.html
├── media/
│   └── .gitkeep
├── .gitignore
├── manage.py
├── README.md
├── README_ROUTING_FIX.md
└── requirements.txt
```

---

## 3. Setup and installation

### 3.1 Prerequisites

- Python 3.11 or newer.
- MySQL 8.0 or newer.
- A C build environment only if a `mysqlclient` wheel is unavailable for your platform.
- No Node.js is required for the backend or the temporary HTML harness.

### 3.2 Create the virtual environment

PowerShell:

```powershell
cd C:\Users\Lenovo\Kstore
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
```

If PowerShell blocks activation, allow scripts for the current user once:

```powershell
Set-ExecutionPolicy -Scope CurrentUser -ExecutionPolicy RemoteSigned
```

macOS/Linux:

```bash
cd /path/to/Kstore
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
pip install -r requirements.txt
```

### 3.3 Create the apps (fresh-project reference)

This repository already contains the three apps and their migrations. If you are
rebuilding the skeleton from an empty Django project, these are the exact commands:

```powershell
python manage.py startapp accounts
python manage.py startapp store
python manage.py startapp analytics
```

After creating them, keep the supplied app files rather than the empty `startapp`
defaults.

### 3.4 Create the MySQL database

Log in as a MySQL administrator:

```powershell
mysql -u root -p
```

Run:

```sql
CREATE DATABASE kstore_db
  CHARACTER SET utf8mb4
  COLLATE utf8mb4_unicode_ci;

CREATE USER 'kstore_user'@'127.0.0.1' IDENTIFIED BY 'change-this-strong-password';
GRANT ALL PRIVILEGES ON kstore_db.* TO 'kstore_user'@'127.0.0.1';
FLUSH PRIVILEGES;
EXIT;
```

The account host matches the default `DB_HOST=127.0.0.1`. If your database driver
connects over a Unix socket and resolves the host as `localhost`, create the same account
for `'kstore_user'@'localhost'` as well.

For a disposable development database you can instead use `root` and set
`DB_PASSWORD` to the root password. Never use a privileged database account in
production.

### 3.5 Configure the database environment

PowerShell:

```powershell
$env:DB_NAME="kstore_db"
$env:DB_USER="kstore_user"
$env:DB_PASSWORD="change-this-strong-password"
$env:DB_HOST="127.0.0.1"
$env:DB_PORT="3306"
```

Command Prompt:

```bat
set DB_NAME=kstore_db
set DB_USER=kstore_user
set DB_PASSWORD=change-this-strong-password
set DB_HOST=127.0.0.1
set DB_PORT=3306
```

macOS/Linux:

```bash
export DB_NAME=kstore_db
export DB_USER=kstore_user
export DB_PASSWORD='change-this-strong-password'
export DB_HOST=127.0.0.1
export DB_PORT=3306
```

These variables apply to the current terminal only. Set them again in each new shell,
or configure them in your process manager for deployment.

### 3.6 Apply migrations

Initial migrations for all three apps are included:

```powershell
python manage.py makemigrations accounts store analytics
python manage.py migrate
```

The first command should report “No changes detected” because the migration files are
already present. Running it is still useful after you edit a model.

### 3.7 Create an administrator

```powershell
python manage.py createsuperuser
```

Provide a username, email, and password. The email is required and must be unique.

### 3.8 Start the development server

```powershell
python manage.py runserver
```

Open:

- Storefront: <http://127.0.0.1:8000/>
- Development API workbench: <http://127.0.0.1:8000/api-lab/>
- Django Admin: <http://127.0.0.1:8000/admin/>
- Accounts API: <http://127.0.0.1:8000/api/accounts/>
- Store API: <http://127.0.0.1:8000/api/store/>

### 3.9 First API walkthrough

1. Sign in to Django Admin with the superuser.
2. Create at least one category under **Store → Categories**.
3. To test vendor-only behavior as a normal user, register through `/` or the API, then
   mark that user's **Is vendor** checkbox in **Accounts → Users**.
4. Return to `/`, sign in, and publish a product.
5. Open `/admin/analytics/sitevisit/` to see the traffic dashboard.

The superuser is staff and can create products even when `is_vendor` is false.

---

## 4. Environment configuration

`Kstore/settings.py` reads the following environment variables.

| Variable | Default | Purpose |
|---|---|---|
| `DJANGO_SECRET_KEY` | Development-only insecure key | Django signing and JWT signing key. Set a long random value in production. |
| `DJANGO_DEBUG` | `True` | Enable debug mode. Set `False` in production. |
| `DJANGO_ALLOWED_HOSTS` | `localhost,127.0.0.1,[::1]` | Comma-separated hostnames accepted by Django. |
| `DJANGO_TIME_ZONE` | `UTC` | Analytics dashboard local date and general timezone. |
| `DB_NAME` | `kstore_db` | MySQL database name. |
| `DB_USER` | `root` | MySQL user. |
| `DB_PASSWORD` | empty | MySQL password. |
| `DB_HOST` | `127.0.0.1` | MySQL host. |
| `DB_PORT` | `3306` | MySQL port. |
| `DB_CONN_MAX_AGE` | `60` | Persistent database connection lifetime in seconds. |
| `CORS_ALLOWED_ORIGINS` | localhost/127.0.0.1 on ports 3000 and 8000 | Comma-separated browser origins allowed to call the API. |
| `CORS_ALLOW_ALL_ORIGINS` | `False` | Insecure development escape hatch. Do not enable in production. |
| `CSRF_TRUSTED_ORIGINS` | Same defaults as CORS | Trusted origins for Django's CSRF checks. |
| `USE_X_FORWARDED_HOST` | `False` | Enable only behind a trusted reverse proxy that sets `X-Forwarded-Host`. |
| `SECURE_HSTS_SECONDS` | `0` | HSTS duration when `DEBUG=False`. |
| `SECURE_HSTS_INCLUDE_SUBDOMAINS` | `False` | HSTS subdomain policy. |
| `SECURE_HSTS_PRELOAD` | `False` | HSTS preload policy. |

Example production environment (values shown here are examples, not secrets to reuse):

```powershell
$env:DJANGO_DEBUG="False"
$env:DJANGO_SECRET_KEY="replace-with-a-long-random-secret"
$env:DJANGO_ALLOWED_HOSTS="api.example.com"
$env:CORS_ALLOWED_ORIGINS="https://www.example.com"
$env:CSRF_TRUSTED_ORIGINS="https://www.example.com"
$env:DB_NAME="kstore_db"
$env:DB_USER="kstore_user"
$env:DB_PASSWORD="replace-with-your-database-password"
$env:DB_HOST="127.0.0.1"
$env:DB_PORT="3306"
```

---

## 5. Architecture

### 5.1 Request lifecycle

A browser or Next.js request passes through the following layers:

```text
Client
  ↓
CorsMiddleware
  ↓
SessionMiddleware
  ↓
CommonMiddleware
  ↓
CsrfMiddleware
  ↓
AuthenticationMiddleware
  ↓
TrafficAnalyticsMiddleware
  ↓
DRF view
  ↓
JWTAuthentication or SessionAuthentication
  ↓
Permission class
  ↓
Serializer validation
  ↓
ORM / MySQL
  ↓
JSON response
```

`TrafficAnalyticsMiddleware` records the visit after the view returns. It resolves a
session user directly and decodes a Bearer access token when present, because DRF's JWT
authentication is lazy and normally runs inside the view. Analytics writes are wrapped
in a defensive `try/except`; an analytics outage must never fail the business request.

### 5.2 Accounts app

`accounts.models.CustomUser` extends `AbstractUser`. The default `username` field remains
the SimpleJWT login identifier; `email` is separate, required, unique, and normalized to
lowercase. `is_vendor` grants product-management permission. Staff and superusers always
have product-management permission regardless of `is_vendor`.

Registration returns the public profile, not tokens. The client then posts credentials to
`/api/accounts/login/`. Login returns an access token, a refresh token, and the user's
profile. Access tokens last 60 minutes; refresh tokens last 7 days. Custom claims include
`username`, `email`, `is_vendor`, and `is_staff`.

### 5.3 Store app

Models:

- `Category` → many `Product`
- `Product` → many `ProductSpecification`
- `Product` → many `ProductMedia`
- `Order` → many `OrderItem`
- `OrderItem` → one `Product`

A product references its owning vendor and category. Deleting a category with products is
blocked by `PROTECT`. Deleting a product referenced by an order is blocked by `PROTECT`;
the API returns `409 Conflict` and recommends deactivation instead.

`ProductMedia.image` and `ProductMedia.model_3d` are both optional individually, but at
least one must exist. The model has a database check constraint for this rule and the
serializer returns a field-level validation error for the same requirement. 3D files are
restricted to `.glb` and `.gltf` and a maximum of 50 MB. Images are limited to 10 MB.

### 5.4 Nested product serialization and multipart uploads

`ProductSerializer` always serializes:

- Vendor summary (`id`, `username`, `is_vendor`)
- Category ID and category summary
- All specifications
- All media, with both raw DRF file URLs and explicit `image_url` / `model_3d_url`
- Effective price and discount percentage

Writes use nested serializers. JSON requests can send:

```json
{
  "specifications": [
    {"spec_name": "Material", "spec_value": "Oak"}
  ]
}
```

Multipart requests can send indexed keys:

```text
specifications[0][spec_name] = Material
specifications[0][spec_value] = Oak
media[0][image]              = <file>
media[0][model_3d]           = <file>
media[0][is_Feature]         = true
```

For convenience, multipart requests may also send one media entry with top-level
`image`, `model_3d`, and `is_Feature` fields. A JSON-encoded `specifications` string is
accepted as an alternative to indexed specification fields.

On update, supplying `specifications` or `media` replaces that entire collection.
Omitting the field leaves the existing collection untouched. Sending an empty list
clears the collection. Updates are atomic.

### 5.5 Order administration

Staff with order permissions manage orders and inline items at `/admin/store/order/`.
The admin forms accept the total, item unit prices, quantities, and status. Staff update
stock quantities from the Product admin when processing an order. See the
[routing guide](README_ROUTING_FIX.md).

### 5.6 Permissions

| Operation | Anonymous | Customer | Vendor owner | Vendor non-owner | Staff |
|---|---:|---:|---:|---:|---:|
| Browse active products | Yes | Yes | Yes | Yes | Yes |
| View own inactive product | No | No | Yes | No | Yes |
| Create product | No | No | Yes | Yes | Yes |
| Update/delete own product | No | No | Yes | No | Yes |
| Create/update/delete category | No | No | No | No | Yes |
| Manage orders in Django Admin | No | No | No | No | With model permissions |

Global DRF permission is `IsAuthenticatedOrReadOnly`. Registration and login override it
with `AllowAny`. Product creation uses `IsVendorOrAdmin`; category writes use
`IsAdminOrReadOnly`. The storefront only shows active products.

### 5.7 Analytics app

`SiteVisit` stores one row per tracked request. Indexed fields include path, method,
timestamp, IP address plus timestamp, and user plus timestamp. Unique visitors on the
admin dashboard are computed as distinct signed-in users plus distinct anonymous IPs.
This avoids double-counting anonymous traffic while keeping the query portable across
MySQL versions.

---

## 6. API reference

### 6.1 Conventions

- Base URL in development: `http://127.0.0.1:8000`
- JSON API prefix: `/api/`
- Authenticated requests:

```http
Authorization: Bearer <access_token>
Content-Type: application/json
```

- Multipart product requests must **not** set `Content-Type` manually; the browser or
  Postman supplies the boundary.
- List endpoints are paginated with 12 objects per page unless stated otherwise.
- Paginated response shape:

```json
{
  "count": 27,
  "next": "http://127.0.0.1:8000/api/store/products/?page=2",
  "previous": null,
  "results": []
}
```

- All successful write responses are JSON. A successful delete returns `204 No Content`.
- Field validation failures return `400` with a field-to-message object.

### 6.2 Endpoint table

| Method | Endpoint | Auth | Description |
|---|---|---|---|
| `POST` | `/api/accounts/register/` | Public | Create an account. New accounts are customers, not vendors. |
| `POST` | `/api/accounts/login/` | Public | Obtain a JWT access/refresh pair and profile. |
| `POST` | `/api/accounts/token/refresh/` | Public | Exchange a refresh token for a new access token. |
| `GET` | `/api/accounts/profile/` | Bearer | Read the current profile. |
| `PUT` | `/api/accounts/profile/` | Bearer | Replace editable profile fields. |
| `PATCH` | `/api/accounts/profile/` | Bearer | Partially update the profile. |
| `GET` | `/api/store/categories/` | Public | Paginated category list. |
| `POST` | `/api/store/categories/` | Staff | Create a category. |
| `GET` | `/api/store/categories/{slug}/` | Public | Retrieve a category by slug. |
| `PUT` | `/api/store/categories/{slug}/` | Staff | Replace a category. |
| `PATCH` | `/api/store/categories/{slug}/` | Staff | Partially update a category. |
| `DELETE` | `/api/store/categories/{slug}/` | Staff | Delete a category if no products reference it. |
| `GET` | `/api/store/products/` | Public | Paginated product catalogue with filters. |
| `POST` | `/api/store/products/` | Vendor/staff | Create a product with nested specs/media. |
| `GET` | `/api/store/products/{slug}/` | Public / owner / staff | Retrieve a product. Inactive products are hidden from the public. |
| `PUT` | `/api/store/products/{slug}/` | Owner vendor/staff | Replace product fields and nested collections. |
| `PATCH` | `/api/store/products/{slug}/` | Owner vendor/staff | Partially update a product. |
| `DELETE` | `/api/store/products/{slug}/` | Owner vendor/staff | Delete a product unless an order references it. |
| `GET` | `/admin/store/order/` | Staff session with order permissions | Order management. |
| `GET` | `/admin/` | Staff session | Django Admin and analytics dashboard. |
| `GET` | `/` | Public | Workshop film and collection preview. |
| `GET` | `/products/` | Public | HTML catalog with category filtering. |
| `GET` | `/products/{slug}/` | Public | HTML product detail and media gallery. |
| `GET` | `/api-lab/` | Development | HTML API workbench. |

### 6.3 Registration

```http
POST /api/accounts/register/
Content-Type: application/json
```

```json
{
  "username": "vendor_one",
  "email": "vendor.one@example.com",
  "password": "Marketplace!2026",
  "password_confirm": "Marketplace!2026",
  "first_name": "Vera",
  "last_name": "One",
  "phone_number": "+1-555-0100",
  "address": "14 Market Street, Springfield"
}
```

Response `201 Created`:

```json
{
  "id": 2,
  "username": "vendor_one",
  "email": "vendor.one@example.com",
  "first_name": "Vera",
  "last_name": "One",
  "phone_number": "+1-555-0100",
  "address": "14 Market Street, Springfield",
  "is_vendor": false,
  "is_staff": false,
  "date_joined": "2026-12-01T10:00:00Z",
  "last_login": null
}
```

`is_vendor` is deliberately not writable through registration. Promote the user in Django
Admin at `/admin/accounts/customuser/`.

Validation rules:

- Username and email are unique (email comparison is case-insensitive).
- Password must pass Django's configured validators.
- `password` and `password_confirm` must match.
- Email is required.

### 6.4 Login

```http
POST /api/accounts/login/
Content-Type: application/json
```

```json
{
  "username": "vendor_one",
  "password": "Marketplace!2026"
}
```

Response `200 OK`:

```json
{
  "refresh": "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9...",
  "access": "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9...",
  "user": {
    "id": 2,
    "username": "vendor_one",
    "email": "vendor.one@example.com",
    "first_name": "Vera",
    "last_name": "One",
    "phone_number": "+1-555-0100",
    "address": "14 Market Street, Springfield",
    "is_vendor": false,
    "is_staff": false,
    "date_joined": "2026-12-01T10:00:00Z",
    "last_login": "2026-12-01T10:05:00Z"
  }
}
```

Use the `access` token in the `Authorization` header. Use the `refresh` token only against
the refresh endpoint.

### 6.5 Refresh access token

```http
POST /api/accounts/token/refresh/
Content-Type: application/json
```

```json
{
  "refresh": "<refresh_token>"
}
```

Response `200 OK`:

```json
{
  "access": "<new_access_token>"
}
```

Refresh-token rotation is disabled by default. Set `ROTATE_REFRESH_TOKENS` to `True` in
`SIMPLE_JWT` if your client can persist a newly returned refresh token.

### 6.6 Profile

```http
GET /api/accounts/profile/
Authorization: Bearer <access_token>
```

Update:

```http
PUT /api/accounts/profile/
Authorization: Bearer <access_token>
Content-Type: application/json
```

```json
{
  "email": "vendor.one@new-domain.example",
  "first_name": "Vera",
  "last_name": "One",
  "phone_number": "+1-555-0199",
  "address": "88 Commerce Avenue, Springfield"
}
```

`PATCH` accepts any subset. `username`, `is_vendor`, `is_staff`, `date_joined`, and
`last_login` are read-only. A `PUT` deliberately requires email because it is a required
field.

### 6.7 Categories

List (public):

```http
GET /api/store/categories/
```

Response:

```json
{
  "count": 1,
  "next": null,
  "previous": null,
  "results": [
    {
      "id": 1,
      "name": "Lighting",
      "slug": "lighting",
      "description": "Desk, floor, and pendant lighting.",
      "product_count": 4
    }
  ]
}
```

Create (staff):

```http
POST /api/store/categories/
Authorization: Bearer <staff_access_token>
Content-Type: application/json
```

```json
{
  "name": "Lighting",
  "slug": "lighting",
  "description": "Desk, floor, and pendant lighting."
}
```

`slug` is optional; when omitted or blank the model generates a unique slug. Reads use
the slug: `GET /api/store/categories/lighting/`.

Category filters:

| Query parameter | Example | Meaning |
|---|---|---|
| `search` or `q` | `?search=light` | Case-insensitive name/description search. |
| `ordering` | `?ordering=-product_count` | `name`, `-name`, `product_count`, `-product_count`, `id`, `-id`. |
| `page` | `?page=2` | Page number. |

### 6.8 Products

#### List and filter

```http
GET /api/store/products/
GET /api/store/products/?search=oak&category=lighting&in_stock=true&ordering=price
```

Supported filters:

| Query parameter | Example | Notes |
|---|---|---|
| `category` | `?category=lighting` or `?category=1` | Accepts category slug or ID. |
| `vendor` | `?vendor=vendor_one` or `?vendor=2` | Accepts username or user ID. |
| `min_price` | `?min_price=20.00` | Non-negative decimal. |
| `max_price` | `?max_price=250.00` | Non-negative decimal. |
| `in_stock` | `?in_stock=true` | `true`, `1`, `yes`, or `on`. `false` selects zero stock. |
| `featured` | `?featured=true` | Products with at least one featured media entry. |
| `is_active` | `?is_active=false` | Honored only for staff or vendors; vendors see only their own inactive rows. |
| `search` or `q` | `?search=walnut` | Searches title, description, category name, spec name, and spec value. |
| `ordering` | `?ordering=-price` | `price`, `created_at`, `title`, `stock_quantity`, `updated_at`, with or without `-`. |
| `page` | `?page=2` | Page number. |

Public requests only see active products. A vendor can see active products plus their own
inactive products. Staff can see everything.

#### Product response shape

```json
{
  "id": 7,
  "vendor": {
    "id": 2,
    "username": "vendor_one",
    "is_vendor": true
  },
  "category": 1,
  "category_detail": {
    "id": 1,
    "name": "Lighting",
    "slug": "lighting"
  },
  "title": "Walnut Desk Lamp",
  "slug": "walnut-desk-lamp",
  "description": "Hand-finished walnut lamp with a warm dimmable LED.",
  "price": "149.00",
  "discount_price": "119.00",
  "effective_price": "119.00",
  "discount_percentage": "20.13",
  "stock_quantity": 18,
  "is_active": true,
  "specifications": [
    {
      "id": 12,
      "spec_name": "Material",
      "spec_value": "Walnut"
    }
  ],
  "media": [
    {
      "id": 9,
      "image": "http://127.0.0.1:8000/media/products/images/2026/12/example.jpg",
      "image_url": "http://127.0.0.1:8000/media/products/images/2026/12/example.jpg",
      "model_3d": "http://127.0.0.1:8000/media/products/models3d/2026/12/example.glb",
      "model_3d_url": "http://127.0.0.1:8000/media/products/models3d/2026/12/example.glb",
      "is_Feature": true
    }
  ],
  "created_at": "2026-12-01T10:10:00Z",
  "updated_at": "2026-12-01T10:10:00Z"
}
```

#### Create with JSON (no files)

```http
POST /api/store/products/
Authorization: Bearer <vendor_or_staff_access_token>
Content-Type: application/json
```

```json
{
  "title": "Walnut Desk Lamp",
  "category": 1,
  "description": "Hand-finished walnut lamp with a warm dimmable LED.",
  "price": "149.00",
  "discount_price": "119.00",
  "stock_quantity": 18,
  "is_active": true,
  "specifications": [
    {"spec_name": "Material", "spec_value": "Walnut"},
    {"spec_name": "Weight", "spec_value": "1.4 kg"},
    {"spec_name": "Dimensions", "spec_value": "40 × 18 × 18 cm"}
  ]
}
```

A product may be created without media through JSON. To upload files, use the multipart
request below.

#### Create with multipart and files

```http
POST /api/store/products/
Authorization: Bearer <vendor_or_staff_access_token>
Content-Type: multipart/form-data (set automatically)
```

Postman **Body → form-data** fields:

| Key | Type | Value |
|---|---|---|
| `title` | Text | `Walnut Desk Lamp` |
| `category` | Text | `1` |
| `description` | Text | `Hand-finished walnut lamp with a warm dimmable LED.` |
| `price` | Text | `149.00` |
| `discount_price` | Text | `119.00` |
| `stock_quantity` | Text | `18` |
| `is_active` | Text | `true` |
| `specifications[0][spec_name]` | Text | `Material` |
| `specifications[0][spec_value]` | Text | `Walnut` |
| `specifications[1][spec_name]` | Text | `Weight` |
| `specifications[1][spec_value]` | Text | `1.4 kg` |
| `media[0][image]` | File | `lamp.jpg` |
| `media[0][model_3d]` | File | `lamp.glb` |
| `media[0][is_Feature]` | Text | `true` |

You can also use the shorthand fields `image`, `model_3d`, and `is_Feature` for a single
media row. Do not add a `slug` unless you want a specific URL; the model generates a
unique slug from the title when it is omitted.

#### Update

```http
PATCH /api/store/products/walnut-desk-lamp/
Authorization: Bearer <owner_vendor_or_staff_access_token>
Content-Type: application/json
```

```json
{
  "stock_quantity": 25,
  "discount_price": "109.00"
}
```

Sending `specifications` or `media` replaces the entire nested collection. Omitting them
preserves the current collection. Sending an empty array removes all entries. The vendor
field is never writable; ownership is set from the authenticated user on create.

#### Delete

```http
DELETE /api/store/products/walnut-desk-lamp/
Authorization: Bearer <owner_vendor_or_staff_access_token>
```

- `204 No Content` on success.
- `409 Conflict` if order items still reference the product. Deactivate with
  `PATCH {"is_active": false}` instead.

### 6.9 Orders

Manage order records in Django Admin at `/admin/store/order/`. Requests to the retired
`/api/store/orders/` collection and detail URLs return a JSON `404`.

### 6.10 Status codes

| Status | Meaning |
|---|---|
| `200` | Successful read, update, login, or token refresh. |
| `201` | Resource created. |
| `204` | Resource deleted. |
| `400` | Validation error or invalid filter. |
| `401` | Missing/expired token or invalid credentials. |
| `403` | Authenticated but not allowed (for example, a customer creating a product). |
| `404` | Object not found or hidden by queryset rules. |
| `409` | Protected product/category deletion. |
| `415` | Unsupported content type. |

---

## 7. Postman testing guide

### 7.1 Environment setup

Create a Postman environment with these variables:

| Variable | Initial value |
|---|---|
| `base_url` | `http://127.0.0.1:8000` |
| `access_token` | empty |
| `refresh_token` | empty |

Use `{{base_url}}/api/...` in request URLs. Use **Authorization → Bearer Token →
`{{access_token}}`** for authenticated requests.

### 7.2 Save tokens automatically on login

In the **Tests** tab of the login request:

```javascript
const body = pm.response.json();
pm.environment.set("access_token", body.access);
pm.environment.set("refresh_token", body.refresh);
```

### 7.3 Recommended request order

1. **Register** — `POST {{base_url}}/api/accounts/register/` with the registration body.
2. **Promote the user** — open Django Admin, edit the user, enable **Is vendor**, save.
3. **Login** — `POST {{base_url}}/api/accounts/login/`; let the Tests script save tokens.
4. **Profile** — `GET {{base_url}}/api/accounts/profile/` with Bearer auth.
5. **Create category** — log in as staff, then
   `POST {{base_url}}/api/store/categories/`.
6. **List categories** — `GET {{base_url}}/api/store/categories/`; copy the category ID.
7. **Create product** — use the multipart table above under `POST
   {{base_url}}/api/store/products/`.
8. **Browse products** — `GET {{base_url}}/api/store/products/?ordering=-created_at`.
9. **Refresh token** — `POST {{base_url}}/api/accounts/token/refresh/` with
    `{"refresh": "{{refresh_token}}"}`.
10. **Analytics** — sign in to Django Admin at `{{base_url}}/admin/analytics/sitevisit/`.

### 7.4 Checking a token manually

Decode the access token payload at JWT.io or with a local decoder. It contains
`user_id`, `username`, `email`, `is_vendor`, `is_staff`, `exp`, and standard JWT claims.
Never paste production tokens into third-party tools.

### 7.5 Postman multipart tips

- Select **Body → form-data**.
- Set file rows to type **File**, not **Text**.
- Keep the exact bracket syntax: `specifications[0][spec_name]`.
- Do not manually set the `Content-Type` header for multipart requests.
- Postman sends an empty file row if you add a row and leave the file unselected. Remove
  unused rows; the serializer treats an absent media field as no media.

---

## 8. Admin dashboard

Django Admin is available at `/admin/`. The following customizations are included:

### Accounts

- Users list shows username, email, name, vendor flag, staff flag, active flag, and join
  date.
- Vendor status can be toggled directly from the changelist.
- Marketplace fields are grouped with the standard user fields.
- Add-user form supports email and marketplace fields.

### Store

- Categories show active product counts.
- Products show vendor, category, price, discount, stock, and active state.
- Product edits include inline specification and media editors.
- Orders include inline order items and status filters.
- Raw specification, media, order-item models are also registered.

### Analytics

Open **Traffic Analytics → Site visits**. The changelist displays:

- Total visits
- Unique visitors (distinct signed-in users + distinct anonymous IPs)
- Visits today
- Unique IPs
- Most visited endpoints
- The raw timestamped request log

Visit rows are read-only and cannot be added or edited, preserving the audit trail. The
analytics dashboard template is
`analytics/templates/admin/analytics/sitevisit/change_list.html`; its statistics are
built by `analytics.admin.SiteVisitAdmin._build_statistics`.

---

## 9. Client customization and extension guide

### 9.1 Switch from the temporary HTML harness to Next.js

Files and settings to change:

1. **`Kstore/settings.py` → `CORS_ALLOWED_ORIGINS`**
   Add the exact Next.js origin, for example `http://localhost:3000` and
   `https://www.your-store.example`.
2. **`Kstore/settings.py` → `CSRF_TRUSTED_ORIGINS`**
   Add the same browser origins. JWT requests do not use CSRF, but Django's admin and any
   session-authenticated endpoints do.
3. **`Kstore/settings.py` → `ALLOWED_HOSTS`**
   Add the API hostname.
4. **`Kstore/urls.py`**
   The development API workbench is available at `/api-lab/` while `DEBUG=True`.
5. **Next.js API base URL**
   Set `NEXT_PUBLIC_API_URL=http://127.0.0.1:8000` in the frontend environment and build
   requests as `${process.env.NEXT_PUBLIC_API_URL}/api/...`.
6. **Token storage**
   The temporary harness uses `localStorage`. For production, prefer an HttpOnly,
   Secure, SameSite cookie issued by a Next.js route handler or an auth proxy. If you keep
   bearer tokens in browser memory, never place the refresh token in a JavaScript-readable
   long-lived store without considering XSS.
7. **Refresh flow**
   Intercept `401` responses, call `POST /api/accounts/token/refresh/`, replace the access
   token, and retry once. The pattern is implemented in
   `templates/api_lab.html → apiRequest()` and can be ported to an Axios interceptor.
8. **Login endpoint**
   Login uses `username`, not email. If the storefront should authenticate by email,
   change the authentication flow in `accounts/serializers.py` and `accounts/views.py`;
   keep the unique email field and either add a custom authentication backend or set a
   custom `USERNAME_FIELD` with a matching migration.
9. **Media URLs**
   `store/serializers.py → ProductMediaSerializer._absolute_file_url` uses
   `request.build_absolute_uri()`. Behind a reverse proxy, set
   `USE_X_FORWARDED_HOST=True` only when the proxy is trusted, or configure your proxy to
   forward the correct host. In production, serve `/media/` from object storage or a web
   server rather than Django.
10. **CORS for 3D assets**
   Do not restrict CORS to `/api/` if the Next.js storefront fetches `/media/` 3D files
   from another origin. The supplied configuration applies CORS to all paths.

### 9.2 Use the 3D assets with Three.js

The API returns `model_3d_url` for each media row. A typical React/Three.js loader:

```javascript
import { GLTFLoader } from "three/examples/jsm/loaders/GLTFLoader.js";

const loader = new GLTFLoader();
const media = product.media.find((entry) => entry.model_3d_url);

if (media) {
  loader.load(
    media.model_3d_url,
    (gltf) => {
      scene.add(gltf.scene);
    },
    undefined,
    (error) => {
      console.error("Unable to load 3D asset", error);
    }
  );
}
```

The backend accepts `.glb` and `.gltf` up to 50 MB. If your assets use Draco
compression, wire `DRACOLoader` on the frontend; no backend change is required.

### 9.3 Modify the product specification schema

The relevant locations are:

1. **`store/models.py → ProductSpecification`**
   Add typed fields such as `unit`, `display_order`, or `spec_group`. Keep the
   `product` foreign key and `spec_name`/`spec_value` semantics unless you are redesigning
   the API contract.
2. **`store/serializers.py → ProductSpecificationSerializer`**
   Add fields to `fields`; add validation methods if the new fields have constraints.
3. **`store/serializers.py → ProductSerializer.validate_specifications`**
   Update duplicate handling if the uniqueness key changes.
4. **`store/admin.py → ProductSpecificationInline`**
   Add the new fields to `fields` so vendors can edit them in Django Admin.
5. **`store/views.py → ProductViewSet.get_queryset`**
   Extend the `search` query to include any new searchable field.
6. **`templates/api_lab.html` / your frontend**
   Add inputs to the dynamic specification editor and append them to `FormData` with the
   same indexed key pattern.
7. Generate and apply a migration:

   ```powershell
   python manage.py makemigrations store
   python manage.py migrate
   ```

If you move from free-form strings to a fixed schema, add `choices` to a model field and
surface those choices in the serializer. Do not add a third-party specification package;
Django's field choices and validation are sufficient.

### 9.4 Add a payment-gateway webhook

The backend intentionally does not assume a payment provider. To add one:

1. Choose the route in **`store/urls.py`**, for example:

   ```python
   path("webhooks/payments/", PaymentWebhookAPIView.as_view(), name="payment-webhook")
   ```

2. Implement `PaymentWebhookAPIView` in **`store/views.py`** as an `APIView` with
   `permission_classes = [AllowAny]` and `authentication_classes = []`. Do not use a JWT;
   providers call server-to-server.
3. Read the raw request body with `request.body` **before** JSON parsing so you can verify
   the provider's HMAC/signature using a secret from an environment variable. Reject
   invalid signatures with `400` or `401`.
4. Make the handler idempotent. Store the provider's event ID in a small
   `PaymentEvent(event_id unique, order, processed_at)` model, or add a unique
   `payment_event_id` to `Order`. If the event was already processed, return `200` without
   changing state.
5. Inside `transaction.atomic()`, lock the order with
   `Order.objects.select_for_update().get(pk=...)` and validate the amount/currency against
   `Order.total_price`.
6. Update the order from the verified payment outcome. Keep the status update within
   the same transaction as the payment event.
7. Return a small JSON acknowledgement and a `2xx` status. Providers usually retry
   non-2xx responses.
8. Add the provider's webhook route to `CSRF_TRUSTED_ORIGINS` only if it is browser
   initiated; server-to-server webhooks are exempt from CSRF but still require signature
   verification.
9. Add the signing secret to your environment configuration and never commit it.

### 9.5 Customize analytics tracking rules

Files:

1. **`analytics/middleware.py`**
   - `EXCLUDED_PREFIXES` controls which paths are skipped.
   - `_should_track()` is the single place to add rules such as skipping `/health/`,
     `/favicon.ico`, or specific API prefixes.
   - `_get_client_ip()` controls proxy/IP handling.
   - `_get_user()` controls session and JWT attribution.
2. **`analytics/models.py → SiteVisit`**
   Add fields such as `response_status`, `referer`, `session_key`, or `duration_ms`.
   Update the middleware write call and create a migration.
3. **`Kstore/settings.py → MIDDLEWARE`**
   Keep `analytics.middleware.TrafficAnalyticsMiddleware` after
   `AuthenticationMiddleware`. If it is moved before authentication, session users will
   not be resolved.
4. **`analytics/admin.py → SiteVisitAdmin`**
   Update `list_display`, `search_fields`, and `_build_statistics` when adding metrics.
   The dashboard template is
   `analytics/templates/admin/analytics/sitevisit/change_list.html`.
5. **Privacy and retention**
   IP addresses and user agents are personal data in many jurisdictions. Decide on a
   retention period, add a scheduled purge management command if required, and document
   your analytics policy. The middleware intentionally does not store request bodies,
   query strings, or credentials.

### 9.6 Change JWT lifetimes or add blacklisting

Edit `SIMPLE_JWT` in **`Kstore/settings.py`**:

- `ACCESS_TOKEN_LIFETIME` default: 60 minutes.
- `REFRESH_TOKEN_LIFETIME` default: 7 days.
- `ROTATE_REFRESH_TOKENS`: currently `False`.
- `BLACKLIST_AFTER_ROTATION`: currently `False`.

To support logout/revocation, add `rest_framework_simplejwt.token_blacklist` to
`INSTALLED_APPS`, set both rotation options to `True` as appropriate, run
`python manage.py migrate`, and call the blacklist endpoint from a custom logout view.
This uses the already-installed SimpleJWT package; no new dependency is needed.

### 9.7 Serve media and static files

- Development: Django serves `/media/` through the `static()` block in `Kstore/urls.py`
  only while `DEBUG=True`.
- Production: run `python manage.py collectstatic`, serve `/static/` with Nginx or a CDN,
  and serve `/media/` from object storage (S3, Azure Blob, GCS) or your web server. Do not
  expose Django's development file server publicly.
- The `post_delete` receiver in `store/models.py` removes the physical image/3D files after
  the database deletion commits. If you move to object storage, verify that the configured
  storage backend implements `delete()` as expected.

---

## 10. Production checklist

- Set `DJANGO_DEBUG=False`.
- Set a strong, unique `DJANGO_SECRET_KEY`.
- Set exact `DJANGO_ALLOWED_HOSTS`, `CORS_ALLOWED_ORIGINS`, and
  `CSRF_TRUSTED_ORIGINS`.
- Use a dedicated MySQL user with only the privileges required for the application.
- Use `utf8mb4` and `STRICT_TRANS_TABLES` (the supplied `DATABASES["default"]["OPTIONS"]`
  already sets the SQL mode).
- Run `python manage.py check --deploy` and address warnings.
- Run all migrations during deployment, before starting workers.
- Use HTTPS and a trusted reverse proxy. Enable HSTS only after verifying HTTPS.
- Serve static and media files outside Django.
- Back up MySQL and media storage.
- Add API throttling in `REST_FRAMEWORK` for login and write endpoints.
- Consider adding `rest_framework_simplejwt.token_blacklist` for revocation.
- Keep access and refresh tokens out of logs. The test harness displays responses,
  including tokens, by design; production clients should not.
- Monitor failed logins, 5xx responses, and database connection limits.
- Configure log retention and analytics-data retention.

The supplied `requirements.txt` contains only the runtime dependencies requested for this
project. A production process manager or WSGI server is a deployment choice and is not
included.

---

## 11. Troubleshooting

### `django.db.utils.OperationalError: (1045, "Access denied for user ...")`

The MySQL credentials in `DB_USER` / `DB_PASSWORD` do not match the database user. Verify
them with:

```powershell
mysql -u kstore_user -p -h 127.0.0.1 -P 3306 kstore_db
```

### `ModuleNotFoundError: No module named 'MySQLdb'`

`mysqlclient` is not installed in the active virtual environment. Activate `.venv` and
run:

```powershell
pip install -r requirements.txt
```

On Windows, use a recent Python version with a published `mysqlclient` wheel. If pip tries
to compile from source, install the Microsoft C++ Build Tools and the MySQL client
development headers, then retry.

### `You have ... unapplied migration(s)`

Run:

```powershell
python manage.py migrate
```

### `AUTH_USER_MODEL` errors or “table accounts_customuser does not exist”

This project defines a custom user model. Do not switch `AUTH_USER_MODEL` after applying
migrations to a database that already has the default `auth.User` table. Recreate the
database or create a fresh MySQL schema for this project.

### `401 Unauthorized` on a product API request

- Confirm the header is `Authorization: Bearer <access_token>`.
- Confirm the token has not expired (60-minute access lifetime).
- Call `/api/accounts/token/refresh/` with the refresh token.
- Clear the test harness's localStorage with the **Sign out** button if a stale token
  remains.

### `403 Forbidden` when creating a product

The logged-in user has neither `is_vendor=True` nor `is_staff=True`. Sign in as the
superuser, or open Django Admin and promote the user. Customer registration intentionally
does not grant vendor rights.

### `400` when creating a product

Common causes:

- A specification row is missing its name or value.
- A category ID does not exist.
- `discount_price` exceeds `price`.
- An uploaded model is not `.glb`/`.gltf` or exceeds 50 MB.
- An image exceeds 10 MB.
- The media entry has neither an image nor a 3D file.
- Duplicate specification names are supplied.

Inspect the raw JSON console or the API response body; validation errors name the
offending field.

### No categories appear in the create form

Create at least one category in Django Admin at **Store → Categories**. Category creation
through the API is staff-only.

### CORS error in the browser

- Add the exact frontend origin, including scheme and port, to
  `CORS_ALLOWED_ORIGINS`.
- Confirm `corsheaders.middleware.CorsMiddleware` is above `CommonMiddleware` in
  `MIDDLEWARE`.
- Do not use `CORS_ALLOW_ALL_ORIGINS=True` in production.
- For media/3D requests, remember that CORS applies to `/media/` as well.

### Analytics dashboard is empty

The middleware skips `/admin/`, `/static/`, `/media/`, and `/test-media/`. Visit `/` or a product API
endpoint, then refresh `/admin/analytics/sitevisit/`. If the database migration has not
run, the middleware logs the failure and continues serving requests rather than crashing.

### Product deletion returns `409 Conflict`

The product is referenced by at least one order item. This is intentional historical
integrity protection. Set `is_active` to `false` instead of deleting the product.

### Static admin styling is missing

In development, `django.contrib.staticfiles` is installed and `runserver` serves static
files. In production, run `python manage.py collectstatic` and configure the web server or
CDN to serve `STATIC_ROOT`.
