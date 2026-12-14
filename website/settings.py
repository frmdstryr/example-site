import os
from datetime import timedelta

DATABASE_URL = os.environ.get("DATABASE_URL", "sqlite+aiosqlite:///data.db")

SITE_NAME = "North & Pine"

SESSION_COOKIE = "north_pine_session"
SESSION_LIFETIME = timedelta(days=14)

# Password
PASSWORD_HASH_ITERATIONS = 600_000
PASSWORD_HASH_ALGORITHM = "pbkdf2_sha256"
PASSWORD_SALT_BYTES = 16
PASSWORD_DERIVED_KEY_BYTES = 32
MAX_PASSWORD_LENGTH = 1024
