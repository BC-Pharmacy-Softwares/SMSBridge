"""The settings password: only a salted hash of it is ever kept."""
import hashlib
import hmac
import os

ROUNDS = 200_000


def _digest(password: str, salt: bytes) -> bytes:
    return hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, ROUNDS)


def hash_password(password: str) -> str:
    salt = os.urandom(16)
    return f"{salt.hex()}:{_digest(password, salt).hex()}"


def check_password(password: str, stored: str) -> bool:
    try:
        salt, digest = (bytes.fromhex(part) for part in stored.split(":"))
    except ValueError:
        return False
    return hmac.compare_digest(_digest(password, salt), digest)
