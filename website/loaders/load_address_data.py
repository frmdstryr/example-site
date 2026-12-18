import argparse
import asyncio
from decimal import Decimal
from pathlib import Path

import yaml
from atomdb.sql import SQLModelManager
from sqlalchemy.ext.asyncio import create_async_engine

from website import settings
from website.models import api  # noqa: F401
from website.models.address import AddressCountry, AddressState

DEFAULT_DATA_FILE = (
    Path(__file__).resolve().parent.parent.parent / "data" / "address_data.yaml"
)


def load_data(path):
    with path.open(encoding="utf-8") as data_file:
        data = yaml.safe_load(data_file)
    if (
        not isinstance(data, dict)
        or not isinstance(data.get("countries"), list)
        or not isinstance(data.get("states"), list)
    ):
        raise ValueError("The YAML file must contain a 'countries' and 'states' list")
    return data["countries"], data["states"]


async def load_address_data(path):
    countries, states = load_data(path)
    manager = SQLModelManager.instance()
    manager.create_tables()
    engine = manager.database = create_async_engine(settings.DATABASE_URL)

    try:
        async with engine.begin() as connection:
            await connection.run_sync(manager.metadata.create_all)

        countries_by_code = {}
        for country_data in countries:
            country, _ = await AddressCountry.objects.get_or_create(
                name=country_data["name"],
                code=country_data["code"],
            )
            countries_by_code[country.code] = country

        for state_data in states:
            await AddressState.objects.get_or_create(
                name=state_data["name"],
                code=state_data["code"],
                zipcode_pattern=state_data["zipcode_pattern"],
                country=countries_by_code[state_data["country"]],
            )
    finally:
        await engine.dispose()


def main():
    parser = argparse.ArgumentParser(description="Load address data from YAML")
    parser.add_argument(
        "data_file",
        nargs="?",
        type=Path,
        default=DEFAULT_DATA_FILE,
        help=f"YAML input file (default: {DEFAULT_DATA_FILE})",
    )
    args = parser.parse_args()
    asyncio.run(load_address_data(args.data_file))


if __name__ == "__main__":
    main()
