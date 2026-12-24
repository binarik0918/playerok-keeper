import hashlib
import hmac
import os

_ITERATIONS = 200_000


def hash_password(password: str) -> str:
    salt = os.urandom(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, _ITERATIONS)
    return f"{salt.hex()}:{digest.hex()}"


def check_password(password: str, stored: str) -> bool:
    try:
        salt, digest = stored.split(":")
        new = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt), _ITERATIONS)
        return hmac.compare_digest(new.hex(), digest)
    except ValueError:
        return False


def password_problem(password: str) -> str:
    if len(password) < 8:
        return "Минимум 8 символов."
    if password.isdigit() or password.isalpha():
        return "Используйте и буквы, и цифры."
    return ""
