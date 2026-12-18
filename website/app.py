import json
import os
import secrets
import smtplib
from datetime import datetime
from decimal import Decimal
from urllib.parse import urlencode

import enaml
from atomdb.sql import SQLModelManager
from sanic import HTTPResponse, Sanic, response
from sanic.exceptions import NotFound
from sanic.request import Request
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import create_async_engine
from web.core.app import WebApplication

from website import settings
from website.auth import (
    DUMMY_PASSWORD_HASH,
    generate_totp_secret,
    get_login_challenge,
    get_session_user,
    hash_password,
    provisioning_uri,
    qr_code_data_uri,
    reset_token_hash,
    revoke_session,
    verify_password,
    verify_totp,
)
from website.emails import send_password_reset_email
from website.models.cart import Cart, CartItem
from website.models.category import Category
from website.models.product import Product
from website.models.user import (
    User,
    UserPasswordResetToken,
    UserSession,
    UserTOTPLoginChallenge,
    UserTwoFactorMethod,
)
from website.validators import _valid_email

# Retain the module-level aliases used by existing callers and tests.
SESSION_COOKIE = settings.SESSION_COOKIE
SESSION_LIFETIME = settings.SESSION_LIFETIME
CART_COOKIE = "north_pine_cart"
WISHLIST_COOKIE = "north_pine_wishlist"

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
        CustomerTwoFactorPage,
    )
    from website.views.blog import BlogPage
    from website.views.cart import CartPage
    from website.views.catalog import (
        CatalogPage,
        ComparePage,
        FavoritesPage,
        ProductPage,
    )
    from website.views.checkout import CheckoutPage
    from website.views.errors import NotFoundPage
    from website.views.site import (
        AboutPage,
        ContactPage,
        DeliveryPage,
        FaqPage,
    )

app = Sanic("north_and_pine")
app.static("/static", os.path.join(os.path.dirname(__file__), "static"), name="static")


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


async def get_cart(request: Request, create: bool = False) -> Cart | None:
    user = await get_session_user(request)
    cart_id = request.cookies.get(CART_COOKIE, "")
    cart = None
    if cart_id.isascii() and cart_id.isdecimal() and len(cart_id) <= 19:
        numeric_cart_id = int(cart_id)
        if 0 < numeric_cart_id <= 2**63 - 1:
            cart = await Cart.objects.get(id=numeric_cart_id)
        if cart and cart.user and (not user or cart.user.id != user.id):
            cart = None

    if cart is None and user:
        cart = await Cart.objects.get(user=user.id)

    if cart is None and create:
        cart = await Cart.objects.create(
            id=secrets.randbits(63) or 1,
            user=user,
        )
    elif cart and user and not cart.user:
        cart.user = user
        await cart.save(update_fields=["user"])

    return cart


async def cart_items(cart: Cart | None) -> list[dict]:
    if not cart:
        return []

    result = []
    items = await CartItem.objects.filter(cart=cart.id)
    for item in items:
        product = item.product
        await product.images.load()
        product.images.sort(key=lambda image: image.order)
        price = product.sale_price or product.price
        result.append(
            {
                "id": item.id,
                "product_id": product.id,
                "name": product.name,
                "price": price,
                "quantity": item.quantity,
                "subtotal": price * item.quantity,
                "image": product.images[0].url if product.images else "",
                "config": item.config or {},
                "config_json": json.dumps(item.config or {}, sort_keys=True),
            }
        )
    return result


def wishlist_product_ids(request: Request) -> list[int]:
    ids = []
    for value in request.cookies.get(WISHLIST_COOKIE, "").split(","):
        if not value.isascii() or not value.isdecimal() or len(value) > 19:
            continue
        product_id = int(value)
        if 0 < product_id <= 2**63 - 1 and product_id not in ids:
            ids.append(product_id)
        if len(ids) == 100:
            break
    return ids


def cart_response(request: Request, cart: Cart | None, location: str = "/cart"):
    result = response.redirect(location)
    if cart:
        result.cookies.add_cookie(
            CART_COOKIE,
            str(cart.id),
            path="/",
            max_age=int(SESSION_LIFETIME.total_seconds()),
            httponly=True,
            secure=request.scheme == "https",
            samesite="Lax",
        )
    return result


def render(view):
    return response.html(view.render())


async def prepare_products(products: list[Product]) -> list[Product]:
    for product in products:
        await product.load_related()
    return products


async def products_by_slugs(product_slugs: list[str]) -> list[Product]:
    products = await Product.objects.filter(slug__in=product_slugs, active=True)
    return await prepare_products(products)


async def create_session_response(request: Request, user: User) -> HTTPResponse:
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
        samesite="Strict",
    )
    result.cookies.delete_cookie(settings.TWO_FACTOR_CHALLENGE_COOKIE, path="/")
    return result


async def render_customer_account(
    request: Request, user: User, error_message: str = "", success_message: str = ""
) -> HTTPResponse:
    two_factor = await UserTwoFactorMethod.objects.get(user=user.id)
    qr_code = ""
    if two_factor and two_factor.pending_secret:
        uri = provisioning_uri(user.email, two_factor.pending_secret)
        qr_code = qr_code_data_uri(uri)
    page = CustomerAccountPage(
        title="My account",
        user_name=user.name,
        user_email=user.email,
        two_factor_enabled=bool(two_factor and two_factor.enabled),
        two_factor_pending=bool(two_factor and two_factor.pending_secret),
        two_factor_qr_code=qr_code,
        error_message=error_message,
        success_message=success_message,
    )
    result = response.html(page.render(request=request))
    result.headers["Cache-Control"] = "no-store"
    return result


@app.get("/")
async def home(request: Request) -> HTTPResponse:
    products = await Product.objects.filter(active=True).limit(12)
    await prepare_products(products)
    return response.html(
        CatalogPage(
            products=products, featured=True, title="Everyday essentials"
        ).render(request=request)
    )


@app.get("/shop")
async def shop(request: Request) -> HTTPResponse:
    if category_name := request.args.get("category"):
        slug = category_name.strip().lower().replace(" ", "-")
        if category := await Category.objects.get(slug=slug):
            products = await category.products.load()
            products = [product for product in products if product.active]
        else:
            products = []
    else:
        products = await Product.objects.filter(active=True)
    await prepare_products(products)
    return response.html(
        CatalogPage(
            products=products, featured=False, title=category or "Shop all"
        ).render(request=request)
    )


@app.get("/category/<slug:str>")
async def category(request: Request, slug: str) -> HTTPResponse:
    slug = slug.strip().lower().replace(" ", "-")
    category = await Category.objects.get(slug=slug)
    if not category:
        raise NotFound("Category not found")
    products = await category.products.load()
    products = [product for product in products if product.active]
    await prepare_products(products)
    return response.html(
        CatalogPage(products=products, featured=False, title=category.name).render(
            request=request
        )
    )


@app.get("/products/<slug:str>")
async def product_detail(request: Request, slug: str) -> HTTPResponse:
    product = await Product.objects.get(slug=slug, active=True)
    if not product:
        raise NotFound("Product not found")
    await product.load_related()
    return response.html(
        ProductPage(product=product, title=product.name).render(request=request)
    )


@app.get("/cart")
async def cart(request: Request) -> HTTPResponse:
    cart = await get_cart(request)
    items = await cart_items(cart)
    upsells = await Product.objects.filter(active=True)
    upsells = [
        product
        for product in upsells
        if product.id not in {item["product_id"] for item in items}
    ][:3]
    await prepare_products(upsells)
    discount_message = request.args.get("discount_message", "")
    shipping_message = request.args.get("shipping_message", "")
    message = request.args.get("message", "")
    subtotal = sum((item["subtotal"] for item in items), Decimal("0.00"))
    return response.html(
        CartPage(
            items=items,
            upsells=upsells,
            subtotal=subtotal,
            tax=Decimal("0.00"),
            total=subtotal,
            discount_message=discount_message,
            shipping_message=shipping_message,
            message=message,
            title="Your cart",
        ).render(request=request)
    )


@app.post("/cart/add/<product_id:int>")
async def cart_add(request: Request, product_id: int) -> HTTPResponse:
    product = await Product.objects.get(id=product_id, active=True)
    if not product:
        raise NotFound("Product not found")

    cart = await get_cart(request, create=True)
    try:
        config = json.loads(request.form.get("config", "{}"))
    except (TypeError, ValueError):
        config = None
    if not isinstance(config, dict):
        return cart_response(
            request, cart, "/cart?" + urlencode({"message": "Invalid configuration"})
        )

    quantity_text = request.form.get("quantity", "1")
    try:
        quantity = int(quantity_text)
    except (TypeError, ValueError):
        quantity = 0
    if not 1 <= quantity <= 99:
        return cart_response(
            request,
            cart,
            "/cart?" + urlencode({"message": "Quantity must be between 1 and 99"}),
        )

    item = await CartItem.objects.get(cart=cart.id, product=product.id, config=config)
    if item:
        item.quantity = min(99, item.quantity + quantity)
        await item.save(update_fields=["quantity"])
    else:
        await CartItem.objects.create(
            cart=cart,
            product=product,
            config=config,
            quantity=quantity,
        )
    return cart_response(request, cart)


@app.post("/cart/update/<item_id:int>")
async def cart_update(request: Request, item_id: int) -> HTTPResponse:
    cart = await get_cart(request)
    item = await CartItem.objects.get(id=item_id, cart=cart.id) if cart else None
    if not item:
        raise NotFound("Cart item not found")

    try:
        quantity = int(request.form.get("quantity", ""))
    except (TypeError, ValueError):
        quantity = 0
    if not 1 <= quantity <= 99:
        return cart_response(
            request,
            cart,
            "/cart?" + urlencode({"message": "Quantity must be between 1 and 99"}),
        )
    item.quantity = quantity
    await item.save(update_fields=["quantity"])
    return cart_response(request, cart)


@app.post("/cart/configure/<item_id:int>")
async def cart_configure(request: Request, item_id: int) -> HTTPResponse:
    cart = await get_cart(request)
    item = await CartItem.objects.get(id=item_id, cart=cart.id) if cart else None
    if not item:
        raise NotFound("Cart item not found")
    try:
        config = json.loads(request.form.get("config", "{}"))
    except (TypeError, ValueError):
        config = None
    if not isinstance(config, dict):
        return cart_response(
            request, cart, "/cart?" + urlencode({"message": "Invalid configuration"})
        )
    item.config = config
    await item.save(update_fields=["config"])
    return cart_response(request, cart)


@app.post("/cart/remove/<item_id:int>")
async def cart_remove(request: Request, item_id: int) -> HTTPResponse:
    cart = await get_cart(request)
    item = await CartItem.objects.get(id=item_id, cart=cart.id) if cart else None
    if not item:
        raise NotFound("Cart item not found")
    await item.delete()
    return cart_response(request, cart)


@app.post("/cart/wishlist/<item_id:int>")
async def cart_wishlist(request: Request, item_id: int) -> HTTPResponse:
    cart = await get_cart(request)
    item = await CartItem.objects.get(id=item_id, cart=cart.id) if cart else None
    if not item:
        raise NotFound("Cart item not found")

    wishlist = wishlist_product_ids(request)
    if item.product.id not in wishlist:
        wishlist.append(item.product.id)
    await item.delete()
    result = cart_response(request, cart, "/cart")
    result.cookies.add_cookie(
        WISHLIST_COOKIE,
        ",".join(str(product_id) for product_id in wishlist),
        path="/",
        max_age=int(SESSION_LIFETIME.total_seconds()),
        httponly=True,
        secure=request.scheme == "https",
        samesite="Lax",
    )
    return result


@app.post("/cart/discount")
async def cart_discount(request: Request) -> HTTPResponse:
    code = request.form.get("discount_code", "").strip()
    message = (
        "Discount codes aren't configured yet."
        if code
        else "Enter a discount code to apply it at checkout."
    )
    return response.redirect("/cart?" + urlencode({"discount_message": message}))


@app.post("/cart/shipping")
async def cart_shipping(request: Request) -> HTTPResponse:
    postal_code = request.form.get("postal_code", "").strip()
    message = (
        "Shipping rates are calculated at checkout."
        if postal_code
        else "Enter a postal code to estimate shipping."
    )
    return response.redirect("/cart?" + urlencode({"shipping_message": message}))


@app.get("/checkout")
async def checkout(request: Request) -> HTTPResponse:
    return response.html(
        CheckoutPage(
            items=await cart_items(await get_cart(request)), title="Checkout"
        ).render(request=request)
    )


@app.get("/about")
async def about(request: Request) -> HTTPResponse:
    return render(AboutPage(title="About us"))


@app.get("/delivery")
async def delivery(request: Request) -> HTTPResponse:
    return render(DeliveryPage(title="Delivery & returns"))


@app.get("/faq")
async def faq(request: Request) -> HTTPResponse:
    return render(FaqPage(title="Frequently asked questions"))


@app.get("/contact")
async def contact(request: Request) -> HTTPResponse:
    return render(ContactPage(title="Contact us"))


@app.get("/customer/account/login/")
async def customer_login(request: Request) -> HTTPResponse:
    if await get_session_user(request):
        return response.redirect("/customer/account/")
    return render(CustomerLoginPage(title="Sign in"))


@app.post("/customer/account/login/")
async def customer_login_submit(request: Request) -> HTTPResponse:
    email = request.form.get("email", "").strip().lower()
    password = request.form.get("password", "")
    user = await User.objects.get(email=email) if email else None
    password_hash = (
        user.hashed_password if user and user.hashed_password else DUMMY_PASSWORD_HASH
    )
    password_valid = verify_password(password, password_hash)

    if not user or not user.enabled or not password_valid:
        page = CustomerLoginPage(
            title="Sign in",
            error_message="The email address or password is incorrect.",
        )
        return response.html(page.render(request=request), status=401)

    two_factor = await UserTwoFactorMethod.objects.get(user=user.id)
    if two_factor and two_factor.enabled:
        challenge = await UserTOTPLoginChallenge.objects.create(
            id=secrets.token_urlsafe(32),
            user=user,
        )
        result = response.redirect("/customer/account/verify-2fa/")
        result.cookies.add_cookie(
            settings.TWO_FACTOR_CHALLENGE_COOKIE,
            challenge.id,
            path="/",
            max_age=int(settings.TWO_FACTOR_CHALLENGE_LIFETIME.total_seconds()),
            httponly=True,
            secure=request.scheme == "https",
            samesite="Strict",
        )
        return result

    return await create_session_response(request, user)


@app.get("/customer/account/verify-2fa/")
async def customer_two_factor_verify(request: Request) -> HTTPResponse:
    if not await get_login_challenge(request):
        result = response.redirect("/customer/account/login/")
        result.cookies.delete_cookie(settings.TWO_FACTOR_CHALLENGE_COOKIE, path="/")
        return result
    page = CustomerTwoFactorPage(title="Verify your sign-in")
    return response.html(page.render(request=request))


@app.post("/customer/account/verify-2fa/")
async def customer_two_factor_verify_submit(request: Request) -> HTTPResponse:
    challenge_data = await get_login_challenge(request)
    if not challenge_data:
        result = response.redirect("/customer/account/login/")
        result.cookies.delete_cookie(settings.TWO_FACTOR_CHALLENGE_COOKIE, path="/")
        return result

    challenge, two_factor = challenge_data
    code = request.form.get("code", "")
    if not verify_totp(two_factor.secret, code):
        challenge.attempts += 1
        if challenge.attempts >= settings.TWO_FACTOR_MAX_LOGIN_ATTEMPTS:
            await challenge.delete()
            page = CustomerTwoFactorPage(
                title="Verify your sign-in",
                error_message="Too many incorrect codes. Sign in again to retry.",
            )
            result = response.html(page.render(request=request), status=401)
            result.cookies.delete_cookie(settings.TWO_FACTOR_CHALLENGE_COOKIE, path="/")
            return result
        await challenge.save(update_fields=["attempts"])
        page = CustomerTwoFactorPage(
            title="Verify your sign-in",
            error_message="That verification code is incorrect. Try again.",
        )
        return response.html(page.render(request=request), status=401)

    await challenge.delete()
    return await create_session_response(request, challenge.user)


@app.get("/customer/account/forgot-password/")
async def customer_forgot_password(request: Request) -> HTTPResponse:
    return response.html(
        CustomerForgotPasswordPage(title="Reset your password").render(request=request)
    )


@app.post("/customer/account/forgot-password/")
async def customer_forgot_password_submit(request: Request) -> HTTPResponse:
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
        await UserPasswordResetToken.objects.delete(user=user.id)
        await UserPasswordResetToken.objects.create(
            user=user,
            token_hash=reset_token_hash(token),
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
            reset_token = await UserPasswordResetToken.objects.get(user=user.id)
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
async def customer_create_account_submit(request: Request) -> HTTPResponse:
    first_name = request.form.get("first_name", "").strip()
    last_name = request.form.get("last_name", "").strip()
    email = request.form.get("email", "").strip().lower()
    password = request.form.get("password", "")
    password_confirm = request.form.get("password_confirm", "")
    name = " ".join(part for part in (first_name, last_name) if part)

    error_message: str | None = None
    if not first_name or not last_name or len(name) > 100:
        error_message = (
            "Enter a first and last name totaling no more than 100 characters."
        )
    elif not _valid_email(email):
        error_message = "Enter a valid email address."
    elif settings.MIN_PASSWORD_LENGTH > len(password) > settings.MAX_PASSWORD_LENGTH:
        error_message = f"Password must contain between {settings.MIN_PASSWORD_LENGTH} and {settings.MAX_PASSWORD_LENGTH} characters."
    elif password != password_confirm:
        error_message = "The passwords do not match."
    elif await User.objects.filter(email=email).exists():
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
    if request.form.get("enable_two_factor", "").lower() in {"1", "true", "on"}:
        await UserTwoFactorMethod.objects.create(
            user=user,
            pending_secret=generate_totp_secret(),
            enabled=False,
        )
    return await create_session_response(request, user)


@app.get("/customer/account/reset-password/")
async def customer_reset_password(request):
    token = request.args.get("token", "")
    reset_token = (
        await UserPasswordResetToken.objects.get(token_hash=reset_token_hash(token))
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
    return response.html(
        page.render(request=request), status=200 if page.can_reset else 400
    )


@app.post("/customer/account/reset-password/")
async def customer_reset_password_submit(request):
    token = request.form.get("token", "")
    password = request.form.get("password", "")
    password_confirm = request.form.get("password_confirm", "")
    if token:
        reset_token = await UserPasswordResetToken.objects.get(
            token_hash=reset_token_hash(token)
        )
    else:
        reset_token = None
    if (
        not reset_token
        or reset_token.expires <= datetime.now()
        or not reset_token.user.enabled
    ):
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
    await UserSession.objects.filter(user=user.id).delete()
    await UserTOTPLoginChallenge.objects.filter(user=user.id).delete()
    return response.redirect("/customer/account/login/")


@app.get("/customer/account/logout/")
async def customer_logout(request: Request) -> HTTPResponse:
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
    return await render_customer_account(request, user)


@app.post("/customer/account/two-factor/setup/")
async def customer_two_factor_setup(request):
    user = await get_session_user(request)
    if not user:
        return response.redirect("/customer/account/login/")
    two_factor = await UserTwoFactorMethod.objects.get(user=user.id)
    if two_factor and two_factor.enabled:
        return response.redirect("/customer/account/")
    if two_factor:
        two_factor.pending_secret = generate_totp_secret()
        await two_factor.save(update_fields=["pending_secret"])
    else:
        await UserTwoFactorMethod.objects.create(
            user=user,
            pending_secret=generate_totp_secret(),
            enabled=False,
        )
    return response.redirect("/customer/account/")


@app.post("/customer/account/two-factor/enable/")
async def customer_two_factor_enable(request):
    user = await get_session_user(request)
    if not user:
        return response.redirect("/customer/account/login/")
    two_factor = await UserTwoFactorMethod.objects.get(user=user.id)
    if not two_factor or not two_factor.pending_secret:
        return await render_customer_account(
            request,
            user,
            error_message="Start two-factor setup before verifying a code.",
        )
    if not verify_totp(two_factor.pending_secret, request.form.get("code", "")):
        return await render_customer_account(
            request,
            user,
            error_message="That verification code is incorrect. Try again.",
        )
    two_factor.secret = two_factor.pending_secret
    two_factor.pending_secret = ""
    two_factor.enabled = True
    await two_factor.save(update_fields=["secret", "pending_secret", "enabled"])
    return await render_customer_account(
        request, user, success_message="Two-factor authentication is now enabled."
    )


@app.post("/customer/account/two-factor/disable/")
async def customer_two_factor_disable(request: Request) -> HTTPResponse:
    user = await get_session_user(request)
    if not user:
        return response.redirect("/customer/account/login/")
    two_factor = await UserTwoFactorMethod.objects.get(user=user.id)
    if not two_factor or not two_factor.enabled:
        return await render_customer_account(request, user)
    if not verify_totp(two_factor.secret, request.form.get("code", "")):
        return await render_customer_account(
            request,
            user,
            error_message="That verification code is incorrect. Try again.",
        )
    await two_factor.delete()
    return await render_customer_account(
        request, user, success_message="Two-factor authentication has been disabled."
    )


@app.get("/favorites")
async def favorites(request: Request) -> HTTPResponse:
    product_ids = wishlist_product_ids(request)
    saved = await Product.objects.filter(id__in=product_ids, active=True)
    saved = await prepare_products(saved)
    return response.html(
        FavoritesPage(products=saved, title="Saved items").render(request=request)
    )


@app.get("/compare")
async def compare(request: Request) -> HTTPResponse:
    products = await products_by_slugs(
        ("everyday-sneakers", "canvas-backpack", "minimal-watch")
    )
    return response.html(
        ComparePage(products=products, title="Compare products").render(request=request)
    )


@app.get("/journal")
async def journal(request: Request) -> HTTPResponse:
    return render(BlogPage(title="The journal"))


@app.exception(NotFound)
async def not_found(request: Request, exception: str | Exception) -> HTTPResponse:
    return response.html(
        NotFoundPage(title="Page not found").render(request=request), status=404
    )


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=8000, dev=True)
