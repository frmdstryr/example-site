from datetime import datetime

from atom.api import Bool, ForwardInstance, Int, Str, Typed
from atomdb.sql import Relation, SQLModel


def _get_user():
    from .user import User

    return User


class Newsletter(SQLModel):
    id = Int().tag(primary_key=True)
    name = Str().tag(length=50, nullable=False)
    description = Str().tag(nullable=False)
    active = Bool()
    created_at = Typed(datetime, factory=datetime.utcnow)

    class Meta:
        db_table = "newsletter"


class NewsletterSubscriber(SQLModel):
    id = Int().tag(primary_key=True)
    newsletter = Typed(Newsletter).tag(nullable=False, ondelete="CASCADE")
    email = Str().tag(length=100, nullable=False)
    user = ForwardInstance(_get_user).tag(nullable=True, ondelete="CASCADE")
    created = Typed(datetime, factory=datetime.utcnow)

    class Meta:
        db_table = "newsletter_subscriber"
        unique_together = ("newsletter", "email")
