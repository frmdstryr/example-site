import enaml
from sanic import Sanic, response
from sanic.exceptions import NotFound
from web.core.app import WebApplication

# enaml-web needs its application set up before importing .enaml views.
enaml_app = WebApplication()
with enaml.imports():
    from views import CartPage, CatalogPage, ProductPage

app = Sanic("north_and_pine")
app.static("/static", "./static", name="static")

PRODUCTS = [
    {
        "id": 1,
        "name": "Everyday Sneakers",
        "category": "Footwear",
        "price": 89.00,
        "description": "A comfortable everyday sneaker with a timeless, versatile profile.",
        "image": "https://images.unsplash.com/photo-1542291026-7eec264c27ff?auto=format&fit=crop&w=1000&q=85",
    },
    {
        "id": 2,
        "name": "Canvas Backpack",
        "category": "Accessories",
        "price": 64.00,
        "description": "A durable carry-all with room for daily essentials and weekend plans.",
        "image": "https://images.unsplash.com/photo-1553062407-98eeb64c6a62?auto=format&fit=crop&w=1000&q=85",
    },
    {
        "id": 3,
        "name": "Minimal Watch",
        "category": "Accessories",
        "price": 129.00,
        "description": "A clean, understated timepiece made to go anywhere.",
        "image": "https://images.unsplash.com/photo-1523275335684-37898b6baf30?auto=format&fit=crop&w=1000&q=85",
    },
    {
        "id": 4,
        "name": "Studio Headphones",
        "category": "Electronics",
        "price": 149.00,
        "description": "Comfortable over-ear listening with rich sound for every day.",
        "image": "https://images.unsplash.com/photo-1505740420928-5e560c06d30e?auto=format&fit=crop&w=1000&q=85",
    },
]

# Demonstration-only cart; replace with per-user persistent storage in a real shop.
CART = {1: 1, 3: 1}


@app.get("/")
async def home(request):
    view = CatalogPage(products=PRODUCTS, featured=True, title="Everyday essentials")
    return response.html(view.render(request=request))


@app.get("/shop")
async def shop(request):
    category = request.args.get("category")
    products = [item for item in PRODUCTS if not category or item["category"] == category]
    view = CatalogPage(products=products, featured=False, title="Shop all")
    return response.html(view.render(request=request))


@app.get("/products/<product_id:int>")
async def product_detail(request, product_id):
    product = next((item for item in PRODUCTS if item["id"] == product_id), None)
    if product is None:
        raise NotFound("Product not found")
    view = ProductPage(product=product, title=product["name"])
    return response.html(view.render(request=request))


@app.get("/cart")
async def cart(request):
    items = [
        {**product, "quantity": CART[product["id"]]}
        for product in PRODUCTS
        if product["id"] in CART
    ]
    view = CartPage(items=items, title="Your cart")
    return response.html(view.render(request=request))


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=8000, dev=True)
