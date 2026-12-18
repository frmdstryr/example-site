import uuid
from datetime import datetime

from atom.api import Bool, Bytes, Dict, ForwardInstance, Int, Str, Typed
from atomdb.sql import Relation, SQLModel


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
    name = Str().tag(length=100)
    email = Str().tag(length=200, unique=True, nullable=False)
    enabled = Bool(True)
    verified = Bool()
    hashed_password = Bytes()
    default_shipping_address = ForwardInstance(_get_address)
    default_billing_address = ForwardInstance(_get_address)
    created_at = Typed(datetime, factory=datetime.utcnow)
    updated_at = Typed(datetime, factory=datetime.utcnow).tag(onupdate=datetime.utcnow)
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
    created = Typed(datetime, factory=datetime.utcnow)

    def _default_id(self):
        return uuid.uuid4().hex

    class Meta:
        db_table = "user_session"


class UserPasswordResetToken(SQLModel):
    id = Int().tag(primary_key=True)
    user = Typed(User).tag(nullable=False, unique=True, ondelete="CASCADE")
    token_hash = Str().tag(nullable=False)
    expires = Typed(datetime).tag(nullable=False)
    created = Typed(datetime, factory=datetime.utcnow)

    class Meta:
        db_table = "user_password_reset_token"


class UserTwoFactorMethod(SQLModel):
    id = Int().tag(primary_key=True)
    user = Typed(User).tag(nullable=False, unique=True, ondelete="CASCADE")
    secret = Str().tag(length=64)
    pending_secret = Str().tag(length=6)
    enabled = Bool()

    class Meta:
        db_table = "user_two_factor_method"


class UserTOTPLoginChallenge(SQLModel):
    id = Str().tag(primary_key=True, length=64)
    user = Typed(User).tag(nullable=False, ondelete="CASCADE")
    attempts = Int()
    created = Typed(datetime, factory=datetime.utcnow)

    class Meta:
        db_table = "user_totp_login_challenge"
