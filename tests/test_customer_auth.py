import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch
from urllib.parse import parse_qs, urlparse

from atomdb.sql import SQLModelManager
from sqlalchemy.ext.asyncio import create_async_engine

from website import settings
from website.models import api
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
from website.models.user import PasswordResetToken, User, UserSession


class CustomerAuthTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.assertTrue(api)
        self.engine = create_async_engine("sqlite+aiosqlite:///:memory:")
        manager = SQLModelManager.instance()
        manager.database = self.engine
        manager.create_tables()
        async with self.engine.begin() as connection:
            await connection.run_sync(manager.metadata.create_all)

    async def asyncTearDown(self):
        await self.engine.dispose()

    async def test_login_creates_session_and_logout_revokes_it(self):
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
        self.assertEqual(invalid_login.status, 401)
        self.assertFalse(await UserSession.objects.all())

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
        self.assertEqual(login.status, 302)
        session_cookie = login.cookies.get_cookie(SESSION_COOKIE)
        self.assertIsNotNone(session_cookie)
        session_id = session_cookie.value
        self.assertEqual(len(await UserSession.objects.filter(id=session_id)), 1)

        request = SimpleNamespace(
            cookies={SESSION_COOKIE: session_id},
            scheme="http",
        )
        dashboard = await customer_account(request)
        self.assertEqual(dashboard.status, 200)
        self.assertIn(b"Test Customer", dashboard.body)
        self.assertIn(b"customer@example.com", dashboard.body)

        logout = await customer_logout_submit(request)
        self.assertEqual(logout.status, 302)
        self.assertEqual(await UserSession.objects.filter(id=session_id), [])
        self.assertEqual(logout.cookies.get_cookie(SESSION_COOKIE).max_age, 0)
        self.assertEqual((await customer_account(request)).status, 302)

    async def test_account_creation_validates_and_creates_a_signed_in_user(self):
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
        self.assertEqual(created.status, 302)
        user = await User.objects.get(email="taylor.customer@example.com")
        self.assertEqual(user.name, "Taylor Customer")
        self.assertTrue(user.enabled)
        self.assertTrue(verify_password("a strong password", user.hashed_password))
        self.assertIsNotNone(created.cookies.get_cookie(SESSION_COOKIE))

        duplicate = await customer_create_account_submit(request)
        self.assertEqual(duplicate.status, 400)
        self.assertEqual(len(await User.objects.filter(email=user.email)), 1)

    async def test_password_reset_sends_one_time_link_and_revokes_sessions(self):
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
        with (
            patch.object(settings, "SMTP_HOST", "smtp.example.com"),
            patch.object(settings, "SMTP_FROM_EMAIL", "store@example.com"),
            patch.object(settings, "PUBLIC_BASE_URL", "https://shop.example.com"),
            patch(
                "website.app.send_password_reset_email",
                new_callable=AsyncMock,
            ) as send_email,
        ):
            sent = await customer_forgot_password_submit(request)
            unknown = await customer_forgot_password_submit(
                SimpleNamespace(
                    form={"email": "not-registered@example.com"},
                    cookies={},
                    scheme="http",
                )
            )

        self.assertEqual(sent.status, 200)
        self.assertEqual(unknown.status, sent.status)
        self.assertIn(b"If an enabled account exists", unknown.body)
        send_email.assert_awaited_once()

        reset_url = send_email.await_args.args[1]
        token = parse_qs(urlparse(reset_url).query)["token"][0]
        reset_record = await PasswordResetToken.objects.get(user=user.id)
        self.assertNotEqual(reset_record.token_hash, token)
        reset_form = await customer_reset_password(
            SimpleNamespace(args={"token": token})
        )
        self.assertEqual(reset_form.status, 200)

        mismatch = await customer_reset_password_submit(
            SimpleNamespace(
                form={
                    "token": token,
                    "password": "new password",
                    "password_confirm": "different password",
                }
            )
        )
        self.assertEqual(mismatch.status, 400)

        reset = await customer_reset_password_submit(
            SimpleNamespace(
                form={
                    "token": token,
                    "password": "new password",
                    "password_confirm": "new password",
                }
            )
        )
        self.assertEqual(reset.status, 302)
        user = await User.objects.get(email=user.email)
        self.assertTrue(verify_password("new password", user.hashed_password))
        self.assertFalse(verify_password("old password", user.hashed_password))
        self.assertEqual(await UserSession.objects.filter(user=user.id), [])
        self.assertIsNone(await PasswordResetToken.objects.get(user=user.id))

        reused = await customer_reset_password_submit(
            SimpleNamespace(
                form={
                    "token": token,
                    "password": "another password",
                    "password_confirm": "another password",
                }
            )
        )
        self.assertEqual(reused.status, 400)
        self.assertEqual(
            (await customer_reset_password(SimpleNamespace(args={"token": token}))).status,
            400,
        )


if __name__ == "__main__":
    unittest.main()
