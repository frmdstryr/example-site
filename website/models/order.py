from datetime import datetime
from decimal import Decimal as D
from atom.api import Int, Str, Dict, Typed, ForwardInstance
from atomdb.sql import SQLModel

def _get_user():
    from .user import User
    return User

def _get_product():
    from .product import Product
    return Product


class Order(SQLModel):
    id = Int().tag(primary_key=True)
    user = ForwardInstance(_get_user)
    created = Typed(datetime, factory=datetime.now)
    total = Typed(D)

    class Meta:
        db_table = "order"


class OrderItem(SQLModel):
    id = Int().tag(primary_key=True)
    cart = Typed(Order)
    quantity = Int()
    price = Typed(D)
    product = ForwardInstance(_get_product).tag(nullable=False)
    config = Dict() # Product configuration

    class Meta:
        db_table = "order_item"

