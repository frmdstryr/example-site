from datetime import datetime
from decimal import Decimal as D

from atom.api import Dict, ForwardInstance, Int, Str, Typed, observe
from atomdb.sql import Relation, SQLModel


def _get_user():
    from .user import User

    return User


def _get_product():
    from .product import Product

    return Product


class Cart(SQLModel):
    id = Int().tag(primary_key=True)
    user = ForwardInstance(_get_user)
    created_at = Typed(datetime, factory=datetime.utcnow)
    updated_at = Typed(datetime, factory=datetime.utcnow).tag(onupdate=datetime.utcnow)
    expires_at = Typed(datetime)
    items = Relation(lambda: CartItem)

    # Calculated fields
    total_amount = Typed(D).tag(store=False)
    total_weight = Typed(D).tag(store=False)

    def _default_total_amount(self):
        return sum(item.line_total for item in self.items)

    def _default_total_weight(self):
        return sum(item.line_weight for item in self.items)

    @observe("items")
    def _update_totals(self, change):
        self.total_amount = self._default_total_amount()
        self.total_weight = self._default_total_weight()

    class Meta:
        db_table = "cart"


class CartItem(SQLModel):
    id = Int().tag(primary_key=True)
    cart = Typed(Cart).tag(nullable=False)
    product = ForwardInstance(_get_product).tag(nullable=False)
    config = Dict()  # Product configuration
    quantity = Int(1).tag(nullable=False)
    created_at = Typed(datetime, factory=datetime.utcnow)

    # Calculated fields
    line_total = Typed(D).tag(store=False)
    line_weight = Typed(D).tag(store=False)

    def _default_line_total(self):
        product = self.product
        price = product.sale_price or product.price
        return price * self.quantity

    def _default_line_weight(self):
        return self.product.weight * self.quantity

    @observe("product", "quantity")
    def _update_totals(self, change):
        self.line_total = self._default_line_total()
        self.line_weight = self._default_line_weight()

    class Meta:
        db_table = "cart_item"
