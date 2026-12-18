from datetime import datetime
from decimal import Decimal as D

from atom.api import Dict, Enum, ForwardInstance, Int, Str, Typed
from atomdb.sql import Relation, SQLModel


def _get_address():
    from .address import Address

    return Address


def _get_user():
    from .user import User

    return User


def _get_product():
    from .product import Product

    return Product


class Order(SQLModel):
    id = Int().tag(primary_key=True)
    user = ForwardInstance(_get_user)
    status = Enum(
        "pending", "paid", "shipped", "delivered", "cancelled", "refunded"
    ).tag(nullable=False, server_default="pending")
    subtotal = Typed(D).tag(precision=10, scale=2, nullable=False)
    tax = Typed(D, ()).tag(precision=10, scale=2, nullable=False)
    shipping_cost = Typed(D, ()).tag(precision=10, scale=2, nullable=False)
    total = Typed(D, ()).tag(precision=10, scale=2, nullable=False)
    notes = Str()
    shipping_address = ForwardInstance(_get_address).tag(nullable=False)
    billing_address = ForwardInstance(_get_address).tag(nullable=False)
    placed_at = Typed(datetime, factory=datetime.utcnow)
    updated_at = Typed(datetime, factory=datetime.utcnow).tag(onupdate=datetime.utcnow)
    items = Relation(lambda: OrderItem)

    class Meta:
        db_table = "order"


class OrderItem(SQLModel):
    id = Int().tag(primary_key=True)
    order = Typed(Order).tag(nullable=False)
    quantity = Int(1)
    unit_price = Typed(D).tag(precision=10, scale=2)
    product = ForwardInstance(_get_product).tag(nullable=False)
    config = Dict()  # Product configuration

    class Meta:
        db_table = "order_item"
