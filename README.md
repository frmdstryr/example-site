# North & Pine — ecommerce demo

A small ecommerce storefront built with Bootstrap 5, enaml-web node templates, and Sanic.

## Run locally

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python app.py
```

Open <http://localhost:8000>. The demo includes a home/catalog page, product details, category filtering, and a sample cart. Product and cart data are in-memory examples; checkout and cart mutation are intentionally not implemented.

## Project layout

- `views.enaml` — pages built from enaml-web HTML nodes (no raw HTML template strings)
- `app.py` — Sanic routes and sample data
- `static/css/site.css` — small Bootstrap customization

Bootstrap CSS and its bundle are loaded from jsDelivr.
