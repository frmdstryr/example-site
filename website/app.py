import asyncio
import hashlib
import re
import secrets
import smtplib
import ssl
from datetime import datetime
from email.message import EmailMessage
import os
from urllib.parse import urlencode
import enaml
from sanic import Sanic, response
from sanic.exceptions import NotFound
from web.core.app import WebApplication
from atomdb.sql import SQLModelManager
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy.exc import IntegrityError

from website import settings
from website.auth import DUMMY_PASSWORD_HASH, hash_password, verify_password
from website.models.category import Category
from website.models.product import Product
from website.models.user import PasswordResetToken, User, UserSession

# Retain the module-level aliases used by existing callers and tests.
SESSION_COOKIE = settings.SESSION_COOKIE
SESSION_LIFETIME = settings.SESSION_LIFETIME

# enaml-web needs its application set up before importing .enaml views.
enaml_app = WebApplication()
with enaml.imports():
    from website.views.account import (
        CustomerAccountPage,
        CustomerCreateAccountPage,
        CustomerForgotPasswordPage,
        CustomerLoginPage,
        CustomerLogoutPage,
        CustomerPasswordResetPage,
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

def cart_items():
    return [
        {**product, "quantity": CART[product["id"]]}
        for product in PRODUCTS
        if product["id"] in CART
    ]


def render(view):
    return response.html(view.render())


def _send_password_reset_email(email, reset_url):
    message = EmailMessage()
    message["Subject"] = "Reset your North & Pine password"
    message["From"] = settings.SMTP_FROM_EMAIL
    message["To"] = email
    message.set_content(
        "Use this link to reset your North & Pine password. "
        f"This link expires in {int(settings.PASSWORD_RESET_TOKEN_LIFETIME.total_seconds() // 60)} minutes:\n\n"
        f"{reset_url}\n"
    )

    smtp_class = smtplib.SMTP_SSL if settings.SMTP_USE_SSL else smtplib.SMTP
    context = ssl.create_default_context()
    with smtp_class(
        settings.SMTP_HOST,
        settings.SMTP_PORT,
        timeout=10,
        **({"context": context} if settings.SMTP_USE_SSL else {}),
    ) as smtp:
        if settings.SMTP_STARTTLS and not settings.SMTP_USE_SSL:
            smtp.starttls(context=context)
        if settings.SMTP_USERNAME:
            smtp.login(settings.SMTP_USERNAME, settings.SMTP_PASSWORD)
        smtp.send_message(message)


async def send_password_reset_email(email, reset_url):
    await asyncio.to_thread(_send_password_reset_email, email, reset_url)


def _valid_email(email):
    return (
        len(email) <= 200
        and re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email) is not None
    )


def _reset_token_hash(token):
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


async def revoke_session(session_id):
    if not session_id:
        return
    await UserSession.objects.delete(id=session_id)


async def get_session_user(request):
    session_id = request.cookies.get(settings.SESSION_COOKIE)
    if not session_id:
        return None

    session = await UserSession.objects.get(id=session_id)
    if not session:
        return None

    if datetime.now() - session.created > settings.SESSION_LIFETIME:
        await session.delete()
        return None

    user = session.user
    if not user.enabled:
        await session.delete()
        return None
    return user


async def prepare_products(products):
    for product in products:
        await product.load_related()
    return products


async def products_by_slugs(product_slugs):
    products = await Product.objects.filter(slug__in=product_slugs, active=True)
    return await prepare_products(products)


async def create_session_response(request, user):
    await revoke_session(request.cookies.get(settings.SESSION_COOKIE))
    session = await UserSession.objects.create(user=user)
    result = response.redirect("/customer/account/")
    result.cookies.add_cookie(
        settings.SESSION_COOKIE,
        session.id,
        path="/",
        max_age=int(settings.SESSION_LIFETIME.total_seconds()),
        httponly=True,
        secure=request.scheme == "https",
        samesite="Lax",
    )
    return result


@app.get("/")
async def home(request):
    products = await Product.objects.filter(active=True).limit(12)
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
    category = await Category.objects.get(slug=slug)
    if not category:
        raise NotFound("Category not found")
    products = await category.products.load()
    products = [product for product in products if product.active]
    await prepare_products(products)
    return response.html(CatalogPage(products=products, featured=False, title=category_model.name).render(request=request))


@app.get("/products/<product_slug:str>")
async def product_detail(request, product_slug):
    product = await Product.objects.get(slug=product_slug, active=True)
    if not product:
        raise NotFound("Product not found")
    await product.load_related()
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
    user = await User.objects.get(email=email) if email else None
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

    return await create_session_response(request, user)


@app.get("/customer/account/forgot-password/")
async def customer_forgot_password(request):
    return response.html(
        CustomerForgotPasswordPage(title="Reset your password").render(request=request)
    )


@app.post("/customer/account/forgot-password/")
async def customer_forgot_password_submit(request):
    email = request.form.get("email", "").strip().lower()
    if (
        not settings.SMTP_HOST
        or not settings.SMTP_FROM_EMAIL
        or not settings.PUBLIC_BASE_URL
    ):
        page = CustomerForgotPasswordPage(
            title="Reset your password",
            error_message="Password reset email is not configured. Please contact the site administrator.",
        )
        return response.html(page.render(request=request), status=503)

    user = await User.objects.get(email=email) if _valid_email(email) else None
    if user and user.enabled:
        token = secrets.token_urlsafe(32)
        old_token = await PasswordResetToken.objects.get(user=user.id)
        if old_token:
            await old_token.delete()
        await PasswordResetToken.objects.create(
            user=user,
            token_hash=_reset_token_hash(token),
            expires=datetime.now() + settings.PASSWORD_RESET_TOKEN_LIFETIME,
        )
        reset_url = (
            f"{settings.PUBLIC_BASE_URL}/customer/account/reset-password/"
            f"?{urlencode({'token': token})}"
        )
        try:
            await send_password_reset_email(email, reset_url)
        except (OSError, smtplib.SMTPException):
            app.logger.exception("Failed to deliver a password reset email")
            reset_token = await PasswordResetToken.objects.get(user=user.id)
            if reset_token:
                await reset_token.delete()
            page = CustomerForgotPasswordPage(
                title="Reset your password",
                error_message="We couldn't send the reset email. Please try again later.",
            )
            return response.html(page.render(request=request), status=503)

    page = CustomerForgotPasswordPage(
        title="Reset your password",
        success_message="If an enabled account exists for that email, a password reset link has been sent.",
    )
    return response.html(page.render(request=request))


@app.get("/customer/account/create/")
async def customer_create_account(request):
    if await get_session_user(request):
        return response.redirect("/customer/account/")
    return response.html(
        CustomerCreateAccountPage(title="Create an account").render(request=request)
    )


@app.post("/customer/account/create/")
async def customer_create_account_submit(request):
    first_name = request.form.get("first_name", "").strip()
    last_name = request.form.get("last_name", "").strip()
    email = request.form.get("email", "").strip().lower()
    password = request.form.get("password", "")
    password_confirm = request.form.get("password_confirm", "")
    name = " ".join(part for part in (first_name, last_name) if part)

    error_message = None
    if not first_name or not last_name or len(name) > 50:
        error_message = "Enter a first and last name totaling no more than 50 characters."
    elif not _valid_email(email):
        error_message = "Enter a valid email address."
    elif not password or len(password) > settings.MAX_PASSWORD_LENGTH:
        error_message = f"Password must contain between 1 and {settings.MAX_PASSWORD_LENGTH} characters."
    elif password != password_confirm:
        error_message = "The passwords do not match."
    elif await User.objects.get(email=email):
        error_message = "An account with that email address already exists."

    if error_message:
        page = CustomerCreateAccountPage(
            title="Create an account",
            error_message=error_message,
        )
        return response.html(page.render(request=request), status=400)

    try:
        user = await User.objects.create(
            name=name,
            email=email,
            enabled=True,
            verified=False,
            hashed_password=hash_password(password),
        )
    except IntegrityError:
        if not await User.objects.get(email=email):
            raise
        page = CustomerCreateAccountPage(
            title="Create an account",
            error_message="An account with that email address already exists.",
        )
        return response.html(page.render(request=request), status=400)
    return await create_session_response(request, user)


@app.get("/customer/account/reset-password/")
async def customer_reset_password(request):
    token = request.args.get("token", "")
    reset_token = (
        await PasswordResetToken.objects.get(token_hash=_reset_token_hash(token))
        if token
        else None
    )
    if reset_token and reset_token.expires <= datetime.now():
        await reset_token.delete()
        reset_token = None
    page = CustomerPasswordResetPage(
        title="Choose a new password",
        token=token,
        can_reset=bool(reset_token and reset_token.user.enabled),
    )
    return response.html(page.render(request=request), status=200 if page.can_reset else 400)


@app.post("/customer/account/reset-password/")
async def customer_reset_password_submit(request):
    token = request.form.get("token", "")
    password = request.form.get("password", "")
    password_confirm = request.form.get("password_confirm", "")
    reset_token = (
        await PasswordResetToken.objects.get(token_hash=_reset_token_hash(token))
        if token
        else None
    )
    if not reset_token or reset_token.expires <= datetime.now() or not reset_token.user.enabled:
        if reset_token:
            await reset_token.delete()
        page = CustomerPasswordResetPage(
            title="Choose a new password",
            can_reset=False,
        )
        return response.html(page.render(request=request), status=400)

    if not password or len(password) > settings.MAX_PASSWORD_LENGTH:
        error_message = f"Password must contain between 1 and {settings.MAX_PASSWORD_LENGTH} characters."
    elif password != password_confirm:
        error_message = "The passwords do not match."
    else:
        error_message = ""

    if error_message:
        page = CustomerPasswordResetPage(
            title="Choose a new password",
            token=token,
            error_message=error_message,
        )
        return response.html(page.render(request=request), status=400)

    user = reset_token.user
    user.hashed_password = hash_password(password)
    await user.save(update_fields=["hashed_password"])
    await reset_token.delete()
    sessions = await UserSession.objects.filter(user=user.id)
    for session in sessions:
        await session.delete()
    return response.redirect("/customer/account/login/")


@app.get("/customer/account/logout/")
async def customer_logout(request):
    if await get_session_user(request):
        return response.redirect("/customer/account/")
    return render(CustomerLogoutPage(title="Signed out"))


@app.post("/customer/account/logout/")
async def customer_logout_submit(request):
    session_id = request.cookies.get(settings.SESSION_COOKIE)
    await revoke_session(session_id)

    result = response.redirect("/customer/account/logout/")
    result.cookies.delete_cookie(settings.SESSION_COOKIE, path="/")
    return result


@app.get("/customer/account/")
async def customer_account(request):
    user = await get_session_user(request)
    if not user:
        result = response.redirect("/customer/account/login/")
        if request.cookies.get(settings.SESSION_COOKIE):
            result.cookies.delete_cookie(settings.SESSION_COOKIE, path="/")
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
