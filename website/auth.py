import base64
import hashlib
import hmac
import secrets


PASSWORD_HASH_ITERATIONS = 600_000
PASSWORD_HASH_ALGORITHM = "pbkdf2_sha256"
PASSWORD_SALT_BYTES = 16
PASSWORD_DERIVED_KEY_BYTES = 32
MAX_PASSWORD_LENGTH = 1024


def _derive_key(password: str, salt: bytes, rounds: int) -> bytes:
    return hashlib.pbkdf2_hmac(
        "sha256",
        password.encode("utf-8"),
        salt,
        rounds,
        dklen=PASSWORD_DERIVED_KEY_BYTES,
    )


def _encode_password(password: str, salt: bytes, rounds: int) -> bytes:
    derived_key = _derive_key(password, salt, rounds)
    salt_text = base64.urlsafe_b64encode(salt).decode("ascii")
    key_text = base64.urlsafe_b64encode(derived_key).decode("ascii")
    return (
        f"{PASSWORD_HASH_ALGORITHM}${rounds}"
        f"${salt_text}${key_text}"
    ).encode("ascii")


def hash_password(password: str) -> bytes:
    if not password or len(password) > MAX_PASSWORD_LENGTH:
        raise ValueError("Password must contain between 1 and 1024 characters")

    return _encode_password(
        password,
        secrets.token_bytes(PASSWORD_SALT_BYTES),
        PASSWORD_HASH_ITERATIONS,
    )


def verify_password(password: str, stored_hash: bytes) -> bool:
    if not password or len(password) > MAX_PASSWORD_LENGTH:
        return False

    try:
        algorithm, rounds_text, salt_text, key_text = stored_hash.decode("ascii").split("$")
        rounds = int(rounds_text)
        salt = base64.urlsafe_b64decode(salt_text)
        expected_key = base64.urlsafe_b64decode(key_text)
    except (AttributeError, UnicodeDecodeError, ValueError):
        return False

    if (
        algorithm != PASSWORD_HASH_ALGORITHM
        or not 100_000 <= rounds <= PASSWORD_HASH_ITERATIONS
        or len(salt) != PASSWORD_SALT_BYTES
        or len(expected_key) != PASSWORD_DERIVED_KEY_BYTES
    ):
        return False

    derived_key = _derive_key(password, salt, rounds)
    return hmac.compare_digest(derived_key, expected_key)


DUMMY_PASSWORD_HASH = _encode_password(
    "north-pine-invalid-password",
    b"north-pine-salt!",
    PASSWORD_HASH_ITERATIONS,
)
