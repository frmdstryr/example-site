import argparse
import asyncio
from decimal import Decimal
from pathlib import Path

import yaml
from atomdb.sql import SQLModelManager
from sqlalchemy.ext.asyncio import create_async_engine

from website import settings
from website.models import api  # noqa: F401
from website.models.category import Category
from website.models.product import Product, ProductCategory, ProductImage

DEFAULT_DATA_FILE = (
    Path(__file__).resolve().parent.parent.parent / "data" / "products.yaml"
)


def load_data(path):
    with path.open(encoding="utf-8") as data_file:
        data = yaml.safe_load(data_file)
    if not isinstance(data, dict) or not isinstance(data.get("categories"), list):
        raise ValueError("The YAML file must contain a 'categories' list")
    return data["categories"]


async def load_products(path):
    categories = load_data(path)
    manager = SQLModelManager.instance()
    manager.create_tables()
    engine = manager.database = create_async_engine(settings.DATABASE_URL)

    try:
        async with engine.begin() as connection:
            await connection.run_sync(manager.metadata.create_all)

        for category_data in categories:
            category, _ = await Category.objects.get_or_create(
                name=category_data["name"],
                slug=category_data["slug"],
                description=category_data["description"],
            )
            for product_data in category_data["products"]:
                product, _ = await Product.objects.get_or_create(
                    name=product_data["name"],
                    slug=product_data["slug"],
                    active=True,
                    price=Decimal(str(product_data["price"])),
                    description=product_data["description"],
                )
                await ProductCategory.objects.get_or_create(
                    product=product,
                    category=category,
                )
                for order, image_url in enumerate(product_data.get("images", [])):
                    await ProductImage.objects.get_or_create(
                        product=product,
                        url=image_url,
                        description=product_data["name"],
                        display=order == 0,
                        order=order,
                    )
    finally:
        await engine.dispose()


def main():
    parser = argparse.ArgumentParser(description="Load example products from YAML")
    parser.add_argument(
        "data_file",
        nargs="?",
        type=Path,
        default=DEFAULT_DATA_FILE,
        help=f"YAML input file (default: {DEFAULT_DATA_FILE})",
    )
    args = parser.parse_args()
    asyncio.run(load_products(args.data_file))


if __name__ == "__main__":
    main()
