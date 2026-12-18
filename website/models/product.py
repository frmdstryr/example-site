from datetime import datetime
from decimal import Decimal as D

from atom.api import Bool, Bytes, Dict, ForwardTyped, Int, Str, Typed
from atomdb.sql import Relation, SQLModel


def _get_category():
    from .category import Category

    return Category


def _get_user():
    from .user import User

    return User


class Product(SQLModel):
    id = Int().tag(primary_key=True)
    name = Str().tag(length=100)
    active = Bool()
    slug = Str().tag(unique=True, length=120)
    price = Typed(D).tag(precision=10, scale=2, nullable=False)
    sale_price = Typed(D).tag(precision=10, scale=2)
    weight = Typed(D, ()).tag(precision=8, scale=2, nullable=False)
    description = Str()
    created_at = Typed(datetime, factory=datetime.utcnow)
    updated_at = Typed(datetime, factory=datetime.utcnow).tag(onupdate=datetime.utcnow)
    images = Relation(lambda: ProductImage)
    categories = Relation(_get_category, through=lambda: ProductCategory)
    reviews = Relation(lambda: ProductReview)

    async def load_related(self):
        await self.images.load()
        self.images.sort(key=lambda image: image.order)
        await self.categories.load()
        await self.reviews.load()

    class Meta:
        db_table = "product"


class ProductImage(SQLModel):
    id = Int().tag(primary_key=True)
    product = Typed(Product).tag(nullable=False, ondelete="CASCADE")
    url = Str().tag(length=300)
    description = Str().tag(length=100)
    display = Bool(True)
    order = Int()

    class Meta:
        db_table = "product_image"


class ProductCategory(SQLModel):
    id = Int().tag(primary_key=True)
    product = Typed(Product).tag(nullable=False, ondelete="CASCADE")
    category = ForwardTyped(_get_category).tag(nullable=False, ondelete="CASCADE")

    class Meta:
        unique_together = ("product", "category")
        db_table = "product_category"


class ProductReview(SQLModel):
    id = Int().tag(primary_key=True)
    name = Str().tag(length=500)
    rating = Int().tag(nullable=False)
    review = Str().tag(nullable=False)
    approved = Bool()
    product = Typed(Product).tag(nullable=False, ondelete="CASCADE")
    user = ForwardTyped(_get_user).tag(nullable=False, ondelete="SET NULL")
    created_at = Typed(datetime, factory=datetime.utcnow)
    updated_at = Typed(datetime, factory=datetime.utcnow).tag(onupdate=datetime.utcnow)

    class Meta:
        unique_together = ("user", "product")
        db_table = "product_review"
