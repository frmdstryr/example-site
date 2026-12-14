import base64
import hashlib
import hmac
import secrets

from website import settings

def _derive_key(password: str, salt: bytes, rounds: int) -> bytes:
    return hashlib.pbkdf2_hmac(
        "sha256",
        password.encode("utf-8"),
        salt,
        rounds,
        dklen=settings.PASSWORD_DERIVED_KEY_BYTES,
    )


def _encode_password(password: str, salt: bytes, rounds: int) -> bytes:
    derived_key = _derive_key(password, salt, rounds)
    salt_text = base64.urlsafe_b64encode(salt).decode("ascii")
    key_text = base64.urlsafe_b64encode(derived_key).decode("ascii")
    return (
        f"{settings.PASSWORD_HASH_ALGORITHM}${rounds}"
        f"${salt_text}${key_text}"
    ).encode("ascii")


def hash_password(password: str) -> bytes:
    if not password or len(password) > settings.MAX_PASSWORD_LENGTH:
        raise ValueError("Password must contain between 1 and 1024 characters")

    return _encode_password(
        password,
        secrets.token_bytes(settings.PASSWORD_SALT_BYTES),
        settings.PASSWORD_HASH_ITERATIONS,
    )


def verify_password(password: str, stored_hash: bytes) -> bool:
    if not password or len(password) > settings.MAX_PASSWORD_LENGTH:
        return False

    try:
        algorithm, rounds_text, salt_text, key_text = stored_hash.decode("ascii").split("$")
        rounds = int(rounds_text)
        salt = base64.urlsafe_b64decode(salt_text)
        expected_key = base64.urlsafe_b64decode(key_text)
    except (AttributeError, UnicodeDecodeError, ValueError):
        return False

    if (
        algorithm != settings.PASSWORD_HASH_ALGORITHM
        or not 100_000 <= rounds <= settings.PASSWORD_HASH_ITERATIONS
        or len(salt) != settings.PASSWORD_SALT_BYTES
        or len(expected_key) != settings.PASSWORD_DERIVED_KEY_BYTES
    ):
        return False

    derived_key = _derive_key(password, salt, rounds)
    return hmac.compare_digest(derived_key, expected_key)


DUMMY_PASSWORD_HASH = _encode_password(
    "north-pine-invalid-password",
    b"north-pine-salt!",
    settings.PASSWORD_HASH_ITERATIONS,
)
