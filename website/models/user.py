import uuid
from datetime import datetime
from atom.api import Int, Str, Dict, Bool, Bytes, Typed, ForwardInstance
from atomdb.sql import SQLModel, Relation

def _get_address():
    from .address import Address
    return Address

def _get_cart():
    from .cart import Cart
    return Cart

def _get_order():
    from .order import Order
    return Order

def _get_newsletter():
    from .newsletter import Newsletter
    return Newsletter


class User(SQLModel):
    id = Int().tag(primary_key=True)
    name = Str().tag(length=50)
    email = Str().tag(length=200, unique=True, nullable=False)
    enabled = Bool(True)
    verified = Bool()
    hashed_password = Bytes()
    default_shipping_address = ForwardInstance(_get_address)
    default_billing_address = ForwardInstance(_get_address)
    created = Typed(datetime, factory=datetime.now)
    addresses = Relation(_get_address)
    orders = Relation(_get_order)
    carts = Relation(_get_cart)
    sessions = Relation(lambda: UserSession)
    newsletters = Relation(_get_newsletter)

    class Meta:
        db_table = "user"


class UserSession(SQLModel):
    id = Str().tag(primary_key=True, length=36)
    user = Typed(User).tag(nullable=False)
    data = Dict()
    created = Typed(datetime, factory=datetime.now)

    def _default_id(self):
        return uuid.uuid4().hex

    class Meta:
        db_table = "user_session"


class PasswordResetToken(SQLModel):
    id = Int().tag(primary_key=True)
    user = Typed(User).tag(nullable=False, unique=True, ondelete="CASCADE")
    token_hash = Str().tag(nullable=False)
    expires = Typed(datetime).tag(nullable=False)
    created = Typed(datetime, factory=datetime.now)

    class Meta:
        db_table = "password_reset_token"


class UserTwoFactor(SQLModel):
    id = Int().tag(primary_key=True)
    user = Typed(User).tag(nullable=False, unique=True, ondelete="CASCADE")
    secret = Str()
    pending_secret = Str()
    enabled = Bool()

    class Meta:
        db_table = "user_two_factor"


class TOTPLoginChallenge(SQLModel):
    id = Str().tag(primary_key=True, length=64)
    user = Typed(User).tag(nullable=False, ondelete="CASCADE")
    attempts = Int()
    created = Typed(datetime, factory=datetime.now)

    class Meta:
        db_table = "totp_login_challenge"
