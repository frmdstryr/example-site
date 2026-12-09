# North & Pine — ecommerce demo

A small ecommerce storefront built with Bootstrap 5, enaml-web node templates, and Sanic.

## Run locally

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python app.py
```

Open <http://localhost:8000>. Product and cart data are in-memory demo data; account, contact, and checkout forms are templates only and do not submit orders or process payments.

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

- `views.enaml` — pages composed from enaml-web HTML nodes (no raw HTML template strings)
- `app.py` — Sanic routes and sample data
- `static/css/site.css` — Bootstrap customizations

Bootstrap CSS and its bundle are loaded from jsDelivr.
