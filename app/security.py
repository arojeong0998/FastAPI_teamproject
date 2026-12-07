import hashlib
import hmac
import secrets


def hash_pw(pw: str, salt: str | None = None) -> str:
    """PBKDF2-SHA256(10만 회) + 랜덤 salt. 저장 형식: '<salt>$<hash>'"""
    salt = salt or secrets.token_hex(8)
    return salt + "$" + hashlib.pbkdf2_hmac("sha256", pw.encode(), salt.encode(), 100_000).hex()


def verify_pw(pw: str, stored: str) -> bool:
    salt = stored.split("$", 1)[0]
    return hmac.compare_digest(hash_pw(pw, salt), stored)
