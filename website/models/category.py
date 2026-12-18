from atom.api import Bytes, ForwardInstance, Int, Str, Typed
from atomdb.sql import Relation, SQLModel


def _get_product_model():
    from .product import Product

    return Product


def _get_product_category_model():
    from .product import ProductCategory

    return ProductCategory


class Category(SQLModel):
    id = Int().tag(primary_key=True)
    name = Str().tag(length=100)
    slug = Str().tag(unique=True, length=120)
    description = Str()
    parent = ForwardInstance(lambda: Category)
    products = Relation(_get_product_model, through=_get_product_category_model)
    images = Relation(lambda: CategoryImage)

    class Meta:
        db_table = "category"


class CategoryImage(SQLModel):
    id = Int().tag(primary_key=True)
    category = Typed(Category).tag(nullable=False, ondelete="CASCADE")
    order = Int()
    url = Str().tag(length=300)
    description = Str().tag(length=100)

    class Meta:
        db_table = "category_image"
