import argparse
import asyncio
from decimal import Decimal
from pathlib import Path

import yaml
from atomdb.sql import SQLModelManager
from sqlalchemy.ext.asyncio import create_async_engine

from website import auth, settings
from website.models import api  # noqa: F401
from website.models.address import Address, AddressCountry, AddressState
from website.models.user import User

DEFAULT_DATA_FILE = (
    Path(__file__).resolve().parent.parent.parent / "data" / "users.yaml"
)


def load_data(path):
    with path.open(encoding="utf-8") as data_file:
        data = yaml.safe_load(data_file)
    if not isinstance(data, dict) or not isinstance(data.get("users"), list):
        raise ValueError("The YAML file must contain a 'users' list")
    return data["users"]


async def load_users(path):
    users = load_data(path)
    manager = SQLModelManager.instance()
    manager.create_tables()
    engine = manager.database = create_async_engine(settings.DATABASE_URL)

    try:
        async with engine.begin() as connection:
            await connection.run_sync(manager.metadata.create_all)

        states_by_code = {
            it.code: it
            for it in await AddressState.objects.select_related("country").all()
        }

        for user_data in users:
            user, _ = await User.objects.get_or_create(
                name=user_data["name"],
                email=user_data["email"],
                enabled=user_data["enabled"],
                verified=user_data["verified"],
                hashed_password=auth.hash_password(user_data["email"]),
            )
            for address_data in user_data["addresses"]:
                address, _ = await Address.objects.get_or_create(
                    first_name=address_data["first_name"],
                    last_name=address_data["last_name"],
                    company=address_data["company"] or "",
                    phone_number=address_data["phone_number"] or "",
                    street_address=address_data["street_address"] or "",
                    state=states_by_code[address_data["state"]],
                    city=address_data["city"],
                    zipcode=address_data["zipcode"],
                    user=user,
                )
    finally:
        await engine.dispose()


def main():
    parser = argparse.ArgumentParser(description="Load example users from YAML")
    parser.add_argument(
        "data_file",
        nargs="?",
        type=Path,
        default=DEFAULT_DATA_FILE,
        help=f"YAML input file (default: {DEFAULT_DATA_FILE})",
    )
    args = parser.parse_args()
    asyncio.run(load_users(args.data_file))


if __name__ == "__main__":
    main()
