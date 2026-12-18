from atom.api import ForwardTyped, Int, Str, Typed
from atomdb.sql import SQLModel


def _get_user():
    from .user import User

    return User


class Address(SQLModel):
    id = Int().tag(primary_key=True)
    first_name = Str().tag(length=50).tag(nullable=False)
    last_name = Str().tag(length=50).tag(nullable=False)
    company = Str().tag(length=100)
    phone_number = Str().tag(length=16)
    street_address = Str().tag(length=200).tag(nullable=False)
    state = ForwardTyped(lambda: AddressState).tag(nullable=False)
    city = Str().tag(length=100, nullable=False)
    zipcode = Str().tag(length=30, nullable=False)
    user = ForwardTyped(_get_user).tag(
        use_alter=True, nullable=False, ondelete="CASCADE"
    )

    class Meta:
        db_table = "address"


class AddressCountry(SQLModel):
    id = Int().tag(primary_key=True)
    name = Str().tag(length=50, unique=True, nullable=False)
    code = Str().tag(length=5, unique=True, nullable=False)

    class Meta:
        db_table = "address_country"


class AddressState(SQLModel):
    id = Int().tag(primary_key=True)
    name = Str().tag(length=50, nullable=False)
    code = Str().tag(length=5, nullable=False)
    country = Typed(AddressCountry).tag(nullable=False, ondelete="CASCADE")
    zipcode_pattern = Str().tag(length=100)

    class Meta:
        unique_together = ("code", "country")
        db_table = "address_state"
