from datetime import datetime, timedelta
import os
import enaml
from sanic import Sanic, response
from sanic.exceptions import NotFound
from web.core.app import WebApplication
from atomdb.sql import SQLModelManager
from sqlalchemy.ext.asyncio import create_async_engine

from website import settings
from website.auth import DUMMY_PASSWORD_HASH, verify_password
from website.models.category import Category
from website.models.product import Product
from website.models.user import User, UserSession

# enaml-web needs its application set up before importing .enaml views.
enaml_app = WebApplication()
with enaml.imports():
    from website.views.customer_account import (
        CustomerAccountPage,
        CustomerCreateAccountPage,
        CustomerForgotPasswordPage,
        CustomerLoginPage,
        CustomerLogoutPage,
    )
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
    engine = mgr.database = create_async_engine(settings.DATABASE_URL)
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
SESSION_COOKIE = "north_pine_session"
SESSION_LIFETIME = timedelta(days=14)


def cart_items():
    return [
        {**product, "quantity": CART[product["id"]]}
        for product in PRODUCTS
        if product["id"] in CART
    ]


def render(view):
    return response.html(view.render())


async def revoke_session(session_id):
    if not session_id:
        return
    sessions = await UserSession.objects.filter(id=session_id)
    if sessions:
        await sessions[0].delete()


async def get_session_user(request):
    session_id = request.cookies.get(SESSION_COOKIE)
    if not session_id:
        return None

    sessions = await UserSession.objects.filter(id=session_id)
    if not sessions:
        return None

    session = sessions[0]
    if datetime.now() - session.created > SESSION_LIFETIME:
        await session.delete()
        return None

    user = session.user
    if not user.enabled:
        await session.delete()
        return None
    return user


async def prepare_products(products):
    for product in products:
        await product.images.load()
        product.images.sort(key=lambda image: image.order)
        await product.categories.load()
    return products


async def products_by_slugs(product_slugs):
    products = []
    for product_slug in product_slugs:
        products.extend(
            await Product.objects.filter(slug=product_slug, active=True)
        )
    return await prepare_products(products)


@app.get("/")
async def home(request):
    products = await Product.objects.filter(active=True)
    await prepare_products(products)
    return response.html(CatalogPage(products=products, featured=True, title="Everyday essentials").render(request=request))


@app.get("/shop")
async def shop(request):
    category = request.args.get("category")
    if category:
        slug = category.strip().lower().replace(" ", "-")
        categories = await Category.objects.filter(slug=slug)
        products = await categories[0].products.load() if categories else []
        products = [product for product in products if product.active]
    else:
        products = await Product.objects.filter(active=True)
    await prepare_products(products)
    return response.html(CatalogPage(products=products, featured=False, title=category or "Shop all").render(request=request))


@app.get("/category/<category:str>")
async def category(request, category):
    slug = category.strip().lower().replace(" ", "-")
    categories = await Category.objects.filter(slug=slug)
    if not categories:
        raise NotFound("Category not found")
    category_model = categories[0]
    products = await category_model.products.load()
    products = [product for product in products if product.active]
    await prepare_products(products)
    return response.html(CatalogPage(products=products, featured=False, title=category_model.name).render(request=request))


@app.get("/products/<product_slug:str>")
async def product_detail(request, product_slug):
    products = await Product.objects.filter(slug=product_slug, active=True)
    if not products:
        raise NotFound("Product not found")
    product = (await prepare_products(products))[0]
    return response.html(ProductPage(product=product, title=product.name).render(request=request))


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


@app.get("/customer/account/login/")
async def customer_login(request):
    if await get_session_user(request):
        return response.redirect("/customer/account/")
    return render(CustomerLoginPage(title="Sign in"))


@app.post("/customer/account/login/")
async def customer_login_submit(request):
    email = request.form.get("email", "").strip().lower()
    password = request.form.get("password", "")
    users = await User.objects.filter(email=email) if email else []
    user = users[0] if users else None
    password_hash = (
        user.hashed_password
        if user and user.hashed_password
        else DUMMY_PASSWORD_HASH
    )
    password_valid = verify_password(password, password_hash)

    if not user or not user.enabled or not password_valid:
        page = CustomerLoginPage(
            title="Sign in",
            error_message="The email address or password is incorrect.",
        )
        return response.html(page.render(request=request), status=401)

    await revoke_session(request.cookies.get(SESSION_COOKIE))
    session = await UserSession.objects.create(user=user)
    result = response.redirect("/customer/account/")
    result.cookies.add_cookie(
        SESSION_COOKIE,
        session.id,
        path="/",
        max_age=int(SESSION_LIFETIME.total_seconds()),
        httponly=True,
        secure=request.scheme == "https",
        samesite="Lax",
    )
    return result


@app.get("/customer/account/forgot-password/")
async def customer_forgot_password(request):
    return render(CustomerForgotPasswordPage(title="Reset your password"))


@app.get("/customer/account/create/")
async def customer_create_account(request):
    return render(CustomerCreateAccountPage(title="Create an account"))


@app.get("/customer/account/logout/")
async def customer_logout(request):
    if await get_session_user(request):
        return response.redirect("/customer/account/")
    return render(CustomerLogoutPage(title="Signed out"))


@app.post("/customer/account/logout/")
async def customer_logout_submit(request):
    session_id = request.cookies.get(SESSION_COOKIE)
    await revoke_session(session_id)

    result = response.redirect("/customer/account/logout/")
    result.cookies.delete_cookie(SESSION_COOKIE, path="/")
    return result


@app.get("/customer/account/")
async def customer_account(request):
    user = await get_session_user(request)
    if not user:
        result = response.redirect("/customer/account/login/")
        if request.cookies.get(SESSION_COOKIE):
            result.cookies.delete_cookie(SESSION_COOKIE, path="/")
        return result
    page = CustomerAccountPage(
        title="My account",
        user_name=user.name,
        user_email=user.email,
    )
    return response.html(page.render(request=request))


@app.get("/favorites")
async def favorites(request):
    saved = await products_by_slugs(("everyday-sneakers", "minimal-watch"))
    return response.html(FavoritesPage(products=saved, title="Saved items").render(request=request))


@app.get("/compare")
async def compare(request):
    products = await products_by_slugs(
        ("everyday-sneakers", "canvas-backpack", "minimal-watch")
    )
    return response.html(ComparePage(products=products, title="Compare products").render(request=request))


@app.get("/journal")
async def journal(request):
    return render(BlogPage(title="The journal"))


@app.exception(NotFound)
async def not_found(request, exception):
    return response.html(NotFoundPage(title="Page not found").render(request=request), status=404)


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=8000, dev=True)
