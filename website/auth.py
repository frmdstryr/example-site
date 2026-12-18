import base64
import hashlib
import hmac
import io
import secrets
import time
from datetime import datetime
from urllib.parse import quote, urlencode

import qrcode
from sanic import Request

from website import settings
from website.models.api import (
    User,
    UserSession,
    UserTOTPLoginChallenge,
    UserTwoFactorMethod,
)


async def revoke_session(session_id: int | None):
    if not session_id:
        return
    await UserSession.objects.delete(id=session_id)


async def get_session_user(request: Request) -> User | None:
    session_id = request.cookies.get(settings.SESSION_COOKIE)
    if not session_id:
        return None

    session = await UserSession.objects.get(id=session_id)
    if not session:
        return None

    if datetime.now() - session.created > settings.SESSION_LIFETIME:
        await session.delete()
        return None

    user = session.user
    if not user.enabled:
        await session.delete()
        return None
    return user


async def get_login_challenge(
    request: Request,
) -> tuple[UserTOTPLoginChallenge, UserTwoFactorMethod] | None:
    challenge_id = request.cookies.get(settings.TWO_FACTOR_CHALLENGE_COOKIE)
    if challenge_id:
        challenge = await UserTOTPLoginChallenge.objects.get(id=challenge_id)
    else:
        challenge = None
    if not challenge:
        return None
    if (
        datetime.now() - challenge.created > settings.TWO_FACTOR_CHALLENGE_LIFETIME
        or not challenge.user.enabled
    ):
        await challenge.delete()
        return None
    two_factor = await UserTwoFactorMethod.objects.get(user=challenge.user.id)
    if not two_factor or not two_factor.enabled or not two_factor.secret:
        await challenge.delete()
        return None
    return challenge, two_factor


def reset_token_hash(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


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
        f"{settings.PASSWORD_HASH_ALGORITHM}${rounds}" f"${salt_text}${key_text}"
    ).encode("ascii")


def _valid_password_length(password: str) -> bool:
    return password and (
        settings.MIN_PASSWORD_LENGTH <= len(password) <= settings.MAX_PASSWORD_LENGTH
    )


def hash_password(password: str) -> bytes:
    if not _valid_password_length(password):
        raise ValueError(
            f"Password must contain between {settings.MIN_PASSWORD_LENGTH} "
            f"and {settings.MAX_PASSWORD_LENGTH} characters"
        )

    return _encode_password(
        password,
        secrets.token_bytes(settings.PASSWORD_SALT_BYTES),
        settings.PASSWORD_HASH_ITERATIONS,
    )


def verify_password(password: str, stored_hash: bytes) -> bool:
    if not _valid_password_length(password):
        return False

    try:
        algorithm, rounds_text, salt_text, key_text = stored_hash.decode("ascii").split(
            "$"
        )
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


def generate_totp_secret() -> str:
    return base64.b32encode(secrets.token_bytes(20)).decode("ascii").rstrip("=")


def provisioning_uri(email: str, secret: str, issuer: str = "North & Pine") -> str:
    label = f"{quote(issuer, safe='')}:{quote(email, safe='')}"
    parameters = urlencode(
        {
            "secret": secret,
            "issuer": issuer,
            "algorithm": "SHA1",
            "digits": 6,
            "period": 30,
        }
    )
    return f"otpauth://totp/{label}?{parameters}"


def verify_totp(secret: str, code: str, at_time: float | None = None) -> bool:
    if not isinstance(code, str) or len(code) != 6 or not code.isdigit():
        return False

    try:
        key = base64.b32decode(secret + "=" * (-len(secret) % 8), casefold=True)
    except (ValueError, TypeError):
        return False
    if len(key) != 20:
        return False

    timestamp = time.time() if at_time is None else at_time
    counter = int(timestamp // 30)
    for offset in (-1, 0, 1):
        if counter + offset < 0:
            continue
        message = (counter + offset).to_bytes(8, "big")
        digest = hmac.new(key, message, hashlib.sha1).digest()
        index = digest[-1] & 0x0F
        value = int.from_bytes(digest[index : index + 4], "big") & 0x7FFFFFFF
        expected = f"{value % 1_000_000:06d}"
        if hmac.compare_digest(code, expected):
            return True
    return False


def qr_code_data_uri(uri: str) -> str:
    image = qrcode.make(uri)
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    encoded = base64.b64encode(buffer.getvalue()).decode("ascii")
    return f"data:image/png;base64,{encoded}"


DUMMY_PASSWORD_HASH = _encode_password(
    "north-pine-invalid-password",
    b"north-pine-salt!",
    settings.PASSWORD_HASH_ITERATIONS,
)
