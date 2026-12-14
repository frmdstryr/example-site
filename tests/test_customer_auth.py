import unittest
from types import SimpleNamespace

from atomdb.sql import SQLModelManager
from sqlalchemy.ext.asyncio import create_async_engine

from website.models import api
from website.app import (
    SESSION_COOKIE,
    customer_account,
    customer_login_submit,
    customer_logout_submit,
)
from website.auth import hash_password
from website.models.user import User, UserSession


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


if __name__ == "__main__":
    unittest.main()
