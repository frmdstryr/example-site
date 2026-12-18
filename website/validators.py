import re


def _valid_email(email: str) -> bool:
    return (
        len(email) <= 200
        and re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email) is not None
    )
