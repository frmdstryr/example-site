import base64
import hashlib
import hmac
import time
from types import SimpleNamespace
from unittest.mock import AsyncMock
from urllib.parse import parse_qs, urlparse

import pytest
import pytest_asyncio
from atomdb.sql import SQLModelManager
from sqlalchemy.ext.asyncio import create_async_engine

from website import settings
from website.app import (
    SESSION_COOKIE,
    customer_account,
    customer_create_account_submit,
    customer_forgot_password_submit,
    customer_login_submit,
    customer_logout_submit,
    customer_reset_password,
    customer_reset_password_submit,
    customer_two_factor_disable,
    customer_two_factor_enable,
    customer_two_factor_setup,
    customer_two_factor_verify_submit,
)
from website.auth import hash_password, verify_password, verify_totp
from website.models import api
from website.models.user import (
    User,
    UserPasswordResetToken,
    UserSession,
    UserTwoFactorMethod,
)


def _totp_code(secret, at_time=None):
    key = base64.b32decode(secret + "=" * (-len(secret) % 8))
    counter = int((time.time() if at_time is None else at_time) // 30)
    digest = hmac.new(key, counter.to_bytes(8, "big"), hashlib.sha1).digest()
    offset = digest[-1] & 0x0F
    value = int.from_bytes(digest[offset : offset + 4], "big") & 0x7FFFFFFF
    return f"{value % 1_000_000:06d}"


@pytest_asyncio.fixture
async def database():
    assert api
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    manager = SQLModelManager.instance()
    manager.database = engine
    manager.create_tables()
    async with engine.begin() as connection:
        await connection.run_sync(manager.metadata.create_all)

    yield

    await engine.dispose()


@pytest.mark.asyncio
async def test_login_creates_session_and_logout_revokes_it(database):
    user = await User.objects.create(
        name="Test Customer",
        email="customer@example.com",
        enabled=True,
        hashed_password=hash_password("correct horse battery staple"),
    )

    invalid_login = await customer_login_submit(
        SimpleNamespace(
            form={"email": user.email, "password": "incorrect"},
            cookies={},
            scheme="http",
        )
    )
    assert invalid_login.status == 401
    assert not await UserSession.objects.all()

    login = await customer_login_submit(
        SimpleNamespace(
            form={
                "email": user.email,
                "password": "correct horse battery staple",
            },
            cookies={},
            scheme="http",
        )
    )
    assert login.status == 302
    session_cookie = login.cookies.get_cookie(SESSION_COOKIE)
    assert session_cookie is not None
    session_id = session_cookie.value
    assert len(await UserSession.objects.filter(id=session_id)) == 1

    request = SimpleNamespace(
        cookies={SESSION_COOKIE: session_id},
        scheme="http",
    )
    dashboard = await customer_account(request)
    assert dashboard.status == 200
    assert b"Test Customer" in dashboard.body
    assert b"customer@example.com" in dashboard.body

    logout = await customer_logout_submit(request)
    assert logout.status == 302
    assert await UserSession.objects.filter(id=session_id) == []
    assert logout.cookies.get_cookie(SESSION_COOKIE).max_age == 0
    assert (await customer_account(request)).status == 302


@pytest.mark.asyncio
async def test_account_creation_validates_and_creates_a_signed_in_user(database):
    request = SimpleNamespace(
        form={
            "first_name": "Taylor",
            "last_name": "Customer",
            "email": "Taylor.Customer@example.com",
            "password": "a strong password",
            "password_confirm": "a strong password",
        },
        cookies={},
        scheme="http",
    )
    created = await customer_create_account_submit(request)
    assert created.status == 302
    user = await User.objects.get(email="taylor.customer@example.com")
    assert user.name == "Taylor Customer"
    assert user.enabled
    assert verify_password("a strong password", user.hashed_password)
    assert created.cookies.get_cookie(SESSION_COOKIE) is not None

    duplicate = await customer_create_account_submit(request)
    assert duplicate.status == 400
    assert len(await User.objects.filter(email=user.email)) == 1


@pytest.mark.asyncio
async def test_two_factor_signup_setup_and_login_challenge(database):
    created = await customer_create_account_submit(
        SimpleNamespace(
            form={
                "first_name": "Taylor",
                "last_name": "Customer",
                "email": "2fa@example.com",
                "password": "a strong password",
                "password_confirm": "a strong password",
                "enable_two_factor": "on",
            },
            cookies={},
            scheme="http",
        )
    )
    user = await User.objects.get(email="2fa@example.com")
    two_factor = await UserTwoFactorMethod.objects.get(user=user.id)
    assert created.status == 302
    assert two_factor.pending_secret
    assert not two_factor.enabled

    account = await customer_account(
        SimpleNamespace(
            cookies={SESSION_COOKIE: created.cookies.get_cookie(SESSION_COOKIE).value},
            scheme="http",
        )
    )
    assert account.status == 200
    assert b"data:image/png;base64," in account.body

    enabled = await customer_two_factor_enable(
        SimpleNamespace(
            form={"code": _totp_code(two_factor.pending_secret)},
            cookies={SESSION_COOKIE: created.cookies.get_cookie(SESSION_COOKIE).value},
            scheme="http",
        )
    )
    assert enabled.status == 200
    two_factor = await UserTwoFactorMethod.objects.get(user=user.id)
    assert two_factor.enabled
    assert not two_factor.pending_secret

    await customer_logout_submit(
        SimpleNamespace(
            cookies={SESSION_COOKIE: created.cookies.get_cookie(SESSION_COOKIE).value},
            scheme="http",
        )
    )
    login = await customer_login_submit(
        SimpleNamespace(
            form={"email": user.email, "password": "a strong password"},
            cookies={},
            scheme="http",
        )
    )
    assert login.status == 302
    assert login.headers["location"] == "/customer/account/verify-2fa/"
    challenge_cookie = login.cookies.get_cookie(settings.TWO_FACTOR_CHALLENGE_COOKIE)
    assert challenge_cookie is not None
    assert await UserSession.objects.filter(user=user.id) == []

    invalid = await customer_two_factor_verify_submit(
        SimpleNamespace(
            form={"code": "invalid"},
            cookies={settings.TWO_FACTOR_CHALLENGE_COOKIE: challenge_cookie.value},
            scheme="http",
        )
    )
    assert invalid.status == 401
    assert await UserSession.objects.filter(user=user.id) == []

    verified = await customer_two_factor_verify_submit(
        SimpleNamespace(
            form={"code": _totp_code(two_factor.secret)},
            cookies={settings.TWO_FACTOR_CHALLENGE_COOKIE: challenge_cookie.value},
            scheme="http",
        )
    )
    assert verified.status == 302
    assert verified.cookies.get_cookie(SESSION_COOKIE) is not None
    assert await UserSession.objects.filter(user=user.id)


@pytest.mark.asyncio
async def test_two_factor_can_be_enabled_and_disabled_from_account_settings(database):
    user = await User.objects.create(
        name="Test Customer",
        email="settings@example.com",
        enabled=True,
        hashed_password=hash_password("correct horse battery staple"),
    )
    session = await UserSession.objects.create(user=user)
    request_cookies = {SESSION_COOKIE: session.id}

    setup = await customer_two_factor_setup(
        SimpleNamespace(cookies=request_cookies, scheme="http")
    )
    assert setup.status == 302
    two_factor = await UserTwoFactorMethod.objects.get(user=user.id)
    assert two_factor.pending_secret

    enabled = await customer_two_factor_enable(
        SimpleNamespace(
            form={"code": _totp_code(two_factor.pending_secret)},
            cookies=request_cookies,
            scheme="http",
        )
    )
    assert enabled.status == 200
    two_factor = await UserTwoFactorMethod.objects.get(user=user.id)
    assert two_factor.enabled

    disabled = await customer_two_factor_disable(
        SimpleNamespace(
            form={"code": _totp_code(two_factor.secret)},
            cookies=request_cookies,
            scheme="http",
        )
    )
    assert disabled.status == 200
    assert await UserTwoFactorMethod.objects.get(user=user.id) is None


@pytest.mark.asyncio
async def test_totp_matches_rfc_6238_sha1_vector():
    secret = "GEZDGNBVGY3TQOJQGEZDGNBVGY3TQOJQ"
    assert verify_totp(secret, "287082", at_time=59)
    assert not verify_totp(secret, "287083", at_time=59)
    assert not verify_totp(secret, "not-a-code", at_time=59)


@pytest.mark.asyncio
async def test_password_reset_sends_one_time_link_and_revokes_sessions(
    database, monkeypatch
):
    user = await User.objects.create(
        name="Test Customer",
        email="customer@example.com",
        enabled=True,
        hashed_password=hash_password("old password"),
    )
    session = await UserSession.objects.create(user=user)
    request = SimpleNamespace(
        form={"email": user.email},
        cookies={},
        scheme="http",
    )
    monkeypatch.setattr(settings, "SMTP_HOST", "smtp.example.com")
    monkeypatch.setattr(settings, "SMTP_FROM_EMAIL", "store@example.com")
    monkeypatch.setattr(settings, "PUBLIC_BASE_URL", "https://shop.example.com")
    send_email = AsyncMock()
    monkeypatch.setattr("website.app.send_password_reset_email", send_email)

    sent = await customer_forgot_password_submit(request)
    unknown = await customer_forgot_password_submit(
        SimpleNamespace(
            form={"email": "not-registered@example.com"},
            cookies={},
            scheme="http",
        )
    )
    assert sent.status == 200
    assert unknown.status == sent.status
    assert b"If an enabled account exists" in unknown.body
    send_email.assert_awaited_once()

    reset_url = send_email.await_args.args[1]
    token = parse_qs(urlparse(reset_url).query)["token"][0]
    reset_record = await UserPasswordResetToken.objects.get(user=user.id)
    assert reset_record.token_hash != token
    reset_form = await customer_reset_password(SimpleNamespace(args={"token": token}))
    assert reset_form.status == 200

    mismatch = await customer_reset_password_submit(
        SimpleNamespace(
            form={
                "token": token,
                "password": "new password",
                "password_confirm": "different password",
            }
        )
    )
    assert mismatch.status == 400

    reset = await customer_reset_password_submit(
        SimpleNamespace(
            form={
                "token": token,
                "password": "new password",
                "password_confirm": "new password",
            }
        )
    )
    assert reset.status == 302
    user = await User.objects.get(email=user.email)
    assert verify_password("new password", user.hashed_password)
    assert not verify_password("old password", user.hashed_password)
    assert await UserSession.objects.filter(user=user.id) == []
    assert await UserPasswordResetToken.objects.get(user=user.id) is None

    reused = await customer_reset_password_submit(
        SimpleNamespace(
            form={
                "token": token,
                "password": "another password",
                "password_confirm": "another password",
            }
        )
    )
    assert reused.status == 400
    assert (
        await customer_reset_password(SimpleNamespace(args={"token": token}))
    ).status == 400
