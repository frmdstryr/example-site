import os
from datetime import timedelta

DATABASE_URL = os.environ.get("DATABASE_URL", "sqlite+aiosqlite:///data.db")
DEPLOYMENT = os.environ.get("DEPLOYMENT", "").lower() in {"1", "true", "yes"}

SITE_NAME = "North & Pine"

SESSION_COOKIE = "north_pine_session"
SESSION_LIFETIME = timedelta(days=14)
TWO_FACTOR_CHALLENGE_COOKIE = "north_pine_2fa"
TWO_FACTOR_CHALLENGE_LIFETIME = timedelta(minutes=5)
TWO_FACTOR_MAX_LOGIN_ATTEMPTS = 5

# Password
PASSWORD_HASH_ITERATIONS = 600_000
PASSWORD_HASH_ALGORITHM = "pbkdf2_sha256"
PASSWORD_SALT_BYTES = 16
PASSWORD_DERIVED_KEY_BYTES = 32
MAX_PASSWORD_LENGTH = 1024
MIN_PASSWORD_LENGTH = 8
PASSWORD_RESET_TOKEN_LIFETIME = timedelta(hours=1)

# Email
SMTP_HOST = os.environ.get("SMTP_HOST", "")
SMTP_PORT = int(os.environ.get("SMTP_PORT", "587"))
SMTP_USERNAME = os.environ.get("SMTP_USERNAME", "")
SMTP_PASSWORD = os.environ.get("SMTP_PASSWORD", "")
SMTP_FROM_EMAIL = os.environ.get("SMTP_FROM_EMAIL", "")
SMTP_USE_SSL = os.environ.get("SMTP_USE_SSL", "").lower() in {"1", "true", "yes"}
SMTP_STARTTLS = os.environ.get("SMTP_STARTTLS", "true").lower() in {"1", "true", "yes"}
PUBLIC_BASE_URL = os.environ.get("PUBLIC_BASE_URL", "").rstrip("/")
