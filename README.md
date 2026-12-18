# North & Pine — ecommerce demo

A small ecommerce storefront built with Bootstrap 5, enaml-web node templates, and Sanic.

## Run locally

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python -m website.app
```

Open <http://localhost:8000>. The catalog reads products and categories from the configured database; load the example records below to populate it. Account creation, login, logout, password reset, and carts use database-backed records. Guest carts are associated with an opaque browser cookie, and wishlist entries are stored in a browser cookie. Taxes, shipping rates, and discount codes are not configured, so the cart shows their checkout status without applying estimates or discounts. Password reset emails require `SMTP_HOST`, `SMTP_FROM_EMAIL`, and `PUBLIC_BASE_URL`; configure `SMTP_PORT`, `SMTP_USERNAME`, `SMTP_PASSWORD`, `SMTP_USE_SSL`, and `SMTP_STARTTLS` as needed. Contact and checkout forms do not submit orders or process payments.
Customers can opt into authenticator-app two-factor authentication during signup or later from their account page. Setup remains pending until a scanned TOTP code is verified; sign-in then requires a password and a six-digit authenticator code.

## Load example products

With the project dependencies installed, load the example categories, products, and product images into the configured database. Some products have multiple images, and Apparel includes 13 products:

```bash
python -m website.loaders.load_products
```

By default, the command reads `data/products.yaml` and uses `DATABASE_URL` (or `sqlite+aiosqlite:///data.db`). Pass a different YAML file as the first argument to load another catalog.

## Run tests

Install the development dependencies and run the test suite with pytest:

```bash
pip install -r requirements-dev.txt
pytest
```

## Pages

- `/` — storefront home
- `/shop` and `/category/<category>` — catalog / category listing
- `/products/<slug>` — product details
- `/cart` — database-backed cart, item configuration, wishlist, and recommendations
- `/checkout` — checkout form mockup; no order or payment is processed
- `/favorites` and `/compare` — saved items and product comparison
- `/customer/account/login/` — sign-in form
- `/customer/account/create/` — account registration
- `/customer/account/forgot-password/` — request a password reset email
- `/customer/account/reset-password/` — set a new password from a reset link
- `/customer/account/logout/` — signed-out confirmation and session revocation
- `/customer/account/` — signed-in account overview with sample order/address details
- `/customer/account/verify-2fa/` — second-factor sign-in verification
- `/about`, `/delivery`, `/faq`, `/contact` — store information pages
- `/journal` — editorial/blog page
- Unknown routes — enaml-web 404 page

## Project layout

- `website/views/*.enaml` — pages composed from enaml-web HTML nodes (no raw HTML template strings)
- `website/app.py` — Sanic routes and database setup
- `website/loaders/*.py` — YAML data importers
- `website/static/css/site.css` — Bootstrap customizations
- `data/*.yaml` — sample site data (eg, categories, products, and image URLs)
