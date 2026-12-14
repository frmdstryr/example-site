import os
import enaml
from sanic import Sanic, response
from sanic.exceptions import NotFound
from web.core.app import WebApplication
from atomdb.sql import SQLModelManager

from website import settings

# enaml-web needs its application set up before importing .enaml views.
enaml_app = WebApplication()
with enaml.imports():
    from website.views.account import AccountPage
    from website.views.blog import BlogPage
    from website.views.catalog import CatalogPage, ProductPage, FavoritesPage, ComparePage
    from website.views.cart import CartPage
    from website.views.checkout import CheckoutPage
    from website.views.errors import NotFoundPage
    from website.views.site import (
        AboutPage,
        ContactPage,
        DeliveryPage,
        FaqPage,
    )

app = Sanic("north_and_pine")
app.static("/static", os.path.join(os.path.dirname(__file__), 'static'), name="static")

@app.before_server_start
async def attach_db(app):
    from website.models import api  # Import all models
    assert api
    mgr = SQLModelManager.instance()
    engine = mgr.database = mgr.create_engine(url=settings.DATABASE_URL)
    mgr.create_tables()
    async with engine.begin() as conn:
        await conn.run_sync(mgr.metadata.create_all)
    app.ctx.db = engine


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

CART = {1: 1, 3: 1}


def cart_items():
    return [
        {**product, "quantity": CART[product["id"]]}
        for product in PRODUCTS
        if product["id"] in CART
    ]


def render(view):
    return response.html(view.render())


@app.get("/")
async def home(request):
    return response.html(CatalogPage(products=PRODUCTS, featured=True, title="Everyday essentials").render(request=request))


@app.get("/shop")
async def shop(request):
    category = request.args.get("category")
    products = [item for item in PRODUCTS if not category or item["category"] == category]
    return response.html(CatalogPage(products=products, featured=False, title=category or "Shop all").render(request=request))


@app.get("/category/<category:str>")
async def category(request, category):
    products = [item for item in PRODUCTS if item["category"].lower() == category.lower()]
    return response.html(CatalogPage(products=products, featured=False, title=category).render(request=request))


@app.get("/products/<product_id:int>")
async def product_detail(request, product_id):
    product = next((item for item in PRODUCTS if item["id"] == product_id), None)
    if product is None:
        raise NotFound("Product not found")
    return response.html(ProductPage(product=product, title=product["name"]).render(request=request))


@app.get("/cart")
async def cart(request):
    return response.html(CartPage(items=cart_items(), title="Your cart").render(request=request))


@app.get("/checkout")
async def checkout(request):
    return response.html(CheckoutPage(items=cart_items(), title="Checkout").render(request=request))


@app.get("/about")
async def about(request):
    return render(AboutPage(title="About us"))


@app.get("/delivery")
async def delivery(request):
    return render(DeliveryPage(title="Delivery & returns"))


@app.get("/faq")
async def faq(request):
    return render(FaqPage(title="Frequently asked questions"))


@app.get("/contact")
async def contact(request):
    return render(ContactPage(title="Contact us"))


@app.get("/account")
async def account(request):
    return render(AccountPage(title="Your account"))


@app.get("/favorites")
async def favorites(request):
    saved = [PRODUCTS[0], PRODUCTS[2]]
    return response.html(FavoritesPage(products=saved, title="Saved items").render(request=request))


@app.get("/compare")
async def compare(request):
    return response.html(ComparePage(products=PRODUCTS[:3], title="Compare products").render(request=request))


@app.get("/journal")
async def journal(request):
    return render(BlogPage(title="The journal"))


@app.exception(NotFound)
async def not_found(request, exception):
    return response.html(NotFoundPage(title="Page not found").render(request=request), status=404)


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=8000, dev=True)
