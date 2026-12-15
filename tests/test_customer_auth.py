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
)
from website.auth import hash_password, verify_password
from website.models import api
from website.models.user import PasswordResetToken, User, UserSession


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
    reset_record = await PasswordResetToken.objects.get(user=user.id)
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
    assert await PasswordResetToken.objects.get(user=user.id) is None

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
