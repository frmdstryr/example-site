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

With the project dependencies installed, load the example categories and products into the configured database:

```bash
python -m website.load_products
```

By default, the command reads `data/products.yaml` and uses `DATABASE_URL` (or `sqlite+aiosqlite:///data.db`). Pass a different YAML file as the first argument to load another catalog.

## Pages

- `/` — storefront home
- `/shop` and `/category/<category>` — catalog / category listing
- `/products/<id>` — product details
- `/cart` and `/checkout` — cart and checkout flow mockups
- `/favorites` and `/compare` — saved items and product comparison
- `/account` — sign-in form mockup
- `/about`, `/delivery`, `/faq`, `/contact` — store information pages
- `/journal` — editorial/blog page
- Unknown routes — enaml-web 404 page

## Project layout

- `website/views/*.enaml` — pages composed from enaml-web HTML nodes (no raw HTML template strings)
- `website/app.py` — Sanic routes and sample data
- `website/static/css/site.css` — Bootstrap customizations
