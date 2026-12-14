# North & Pine — ecommerce demo

A small ecommerce storefront built with Bootstrap 5, enaml-web node templates, and Sanic.

## Run locally

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python -m website.app
```

Open <http://localhost:8000>. The catalog reads products and categories from the configured database; load the example records below to populate it. Cart data remains in-memory demo data, and account, contact, and checkout forms are templates only and do not submit orders or process payments.

## Load example products

With the project dependencies installed, load the example categories, products, and product images into the configured database. Some products have multiple images, and Apparel includes 13 products:

```bash
python -m website.load_products
```

By default, the command reads `data/products.yaml` and uses `DATABASE_URL` (or `sqlite+aiosqlite:///data.db`). Pass a different YAML file as the first argument to load another catalog.

## Pages

- `/` — storefront home
- `/shop` and `/category/<category>` — catalog / category listing
- `/products/<slug>` — product details
- `/cart` and `/checkout` — cart and checkout flow mockups
- `/favorites` and `/compare` — saved items and product comparison
- `/account` and `/customer/account/login/` — sign-in form mockup
- `/customer/account/create/` — account registration form mockup
- `/customer/account/forgot-password/` — password reset form mockup
- `/customer/account/logout/` — signed-out confirmation
- `/customer/account/` — account overview with sample details and recent orders
- `/about`, `/delivery`, `/faq`, `/contact` — store information pages
- `/journal` — editorial/blog page
- Unknown routes — enaml-web 404 page

## Project layout

- `website/views/*.enaml` — pages composed from enaml-web HTML nodes (no raw HTML template strings)
- `website/app.py` — Sanic routes and database setup
- `website/load_products.py` — YAML catalog importer
- `data/products.yaml` — sample categories, products, and image URLs
- `website/static/css/site.css` — Bootstrap customizations
