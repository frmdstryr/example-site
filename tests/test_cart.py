from decimal import Decimal
from types import SimpleNamespace

import pytest
import pytest_asyncio
from atomdb.sql import SQLModelManager
from sqlalchemy.ext.asyncio import create_async_engine

from website.app import (
    CART_COOKIE,
    WISHLIST_COOKIE,
    cart,
    cart_add,
    cart_configure,
    cart_remove,
    cart_update,
    cart_wishlist,
)
from website.models import api
from website.models.cart import Cart, CartItem
from website.models.product import Product


@pytest_asyncio.fixture
async def database():
    assert api
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    manager = SQLModelManager.instance()
    manager.database = engine
    manager.create_tables()
    async with engine.begin() as connection:
        await connection.run_sync(manager.metadata.create_all)

    yield

    await engine.dispose()


@pytest_asyncio.fixture
async def product(database):
    return await Product.objects.create(
        name="Test product",
        active=True,
        slug="test-product",
        price=Decimal("12.50"),
        weight=Decimal("1.00"),
        description="A test product",
    )


@pytest.mark.asyncio
async def test_cart_add_update_remove_and_render(product):
    request = SimpleNamespace(
        form={"quantity": "2", "config": '{"size": "M"}'},
        cookies={},
        scheme="http",
        args={},
    )
    added = await cart_add(request, product.id)
    cart_cookie = added.cookies.get_cookie(CART_COOKIE)
    assert added.status == 302
    assert cart_cookie is not None

    cart_id = int(cart_cookie.value)
    cart_items = await CartItem.objects.filter(cart=cart_id)
    assert len(cart_items) == 1
    assert cart_items[0].quantity == 2
    assert cart_items[0].config == {"size": "M"}

    request.cookies[CART_COOKIE] = cart_cookie.value
    request.form = {"quantity": "1", "config": '{"size": "M"}'}
    added_again = await cart_add(request, product.id)
    assert added_again.status == 302
    assert len(await CartItem.objects.filter(cart=cart_id)) == 1
    assert (await CartItem.objects.get(id=cart_items[0].id)).quantity == 3

    request.form = {"quantity": "3"}
    updated = await cart_update(request, cart_items[0].id)
    assert updated.status == 302
    assert (await CartItem.objects.get(id=cart_items[0].id)).quantity == 3

    request.form = {"config": '{"color": "blue"}'}
    configured = await cart_configure(request, cart_items[0].id)
    assert configured.status == 302
    configured_item = await CartItem.objects.get(id=cart_items[0].id)
    assert configured_item.config == {"color": "blue"}

    page = await cart(request)
    assert page.status == 200
    assert b"Test product" in page.body
    assert b"$37.50" in page.body

    removed = await cart_remove(request, cart_items[0].id)
    assert removed.status == 302
    assert await CartItem.objects.filter(cart=cart_id) == []


@pytest.mark.asyncio
async def test_cart_wishlist_moves_product_and_rejects_invalid_quantity(
    product,
):
    request = SimpleNamespace(
        form={"quantity": "1", "config": "{}"},
        cookies={},
        scheme="http",
        args={},
    )
    added = await cart_add(request, product.id)
    cart_cookie = added.cookies.get_cookie(CART_COOKIE)
    request.cookies[CART_COOKIE] = cart_cookie.value
    item = (await CartItem.objects.filter(cart=int(cart_cookie.value)))[0]

    request.form = {"quantity": "0"}
    invalid = await cart_update(request, item.id)
    assert invalid.status == 302
    assert (await CartItem.objects.get(id=item.id)).quantity == 1

    request.cookies[WISHLIST_COOKIE] = ""
    moved = await cart_wishlist(request, item.id)
    wishlist_cookie = moved.cookies.get_cookie(WISHLIST_COOKIE)
    assert wishlist_cookie is not None
    assert wishlist_cookie.value == str(product.id)
    assert await CartItem.objects.filter(cart=int(cart_cookie.value)) == []
    assert await Cart.objects.get(id=int(cart_cookie.value))
