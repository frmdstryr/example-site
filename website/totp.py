import base64
import hashlib
import hmac
import io
import secrets
import time
from urllib.parse import quote, urlencode

import qrcode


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
