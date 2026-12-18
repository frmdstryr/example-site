from email.message import EmailMessage

import aiosmtplib
from sanic.log import logger

from website import settings


async def send_password_reset_email(email: str, reset_url: str):
    message = EmailMessage()
    message["Subject"] = f"Reset your {settings.SITE_NAME} password"
    message["From"] = settings.SMTP_FROM_EMAIL
    message["To"] = email
    message.set_content(
        f"Use this link to reset your {settings.SITE_NAME} password. "
        f"This link expires in {int(settings.PASSWORD_RESET_TOKEN_LIFETIME.total_seconds() // 60)} minutes:\n\n"
        f"{reset_url}\n"
    )

    if not settings.DEPLOYMENT:
        logger.debug(message)
        return
    async with aiosmtplib.SMTP(
        hostname=settings.SMTP_HOST,
        port=settings.SMTP_PORT,
        use_tls=settings.SMTP_USE_SSL,
        start_tls=settings.SMTP_STARTTLS and not settings.SMTP_USE_SSL,
        timeout=10,
    ) as smtp:
        await smtp.login(settings.SMTP_USERNAME, settings.SMTP_PASSWORD)
        await smtp.send_message(message)
