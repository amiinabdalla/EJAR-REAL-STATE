"""Small, dependency-free password recovery and session authentication helpers."""
import hashlib
import hmac
import re
import secrets
import time
from urllib.parse import urlsplit

RESET_TTL = 900
_TOKEN = re.compile(r"([1-9][0-9]{0,15})\.([0-9]{1,12})\.([A-Za-z0-9_-]{43})\.([a-f0-9]{64})\Z")


def _mac(secret, purpose, value):
    key = secret.encode("utf-8") if isinstance(secret, str) else secret
    return hmac.new(key, (purpose + ":" + value).encode("utf-8"), hashlib.sha256).hexdigest()


def session_stamp(secret, user_id, password_hash):
    return _mac(secret, "ejar-session-v5", f"{user_id}:{password_hash}")


def issue_token(secret, user_id, password_hash, now=None):
    stamp = int(time.time() if now is None else now)
    payload = f"{user_id}.{stamp}.{secrets.token_urlsafe(32)}"
    return payload + "." + _mac(secret, "ejar-reset-v5", payload + ":" + password_hash)


def token_user_id(token, now=None):
    match = _TOKEN.fullmatch(token or "")
    if not match:
        return None
    age = int(time.time() if now is None else now) - int(match[2])
    if not 0 <= age < RESET_TTL:
        return None
    return int(match[1])


def verify_token(secret, token, user_id, password_hash, now=None):
    if token_user_id(token, now) != user_id:
        return False
    payload, signature = token.rsplit(".", 1)
    expected = _mac(secret, "ejar-reset-v5", payload + ":" + password_hash)
    return hmac.compare_digest(signature, expected)


def trusted_origin(value, production=False):
    """Use configured origin, never an inbound Host or forwarded host header."""
    parsed = urlsplit(value.strip())
    if (parsed.scheme not in ("http", "https") or not parsed.hostname or
            parsed.username or parsed.password or parsed.path not in ("", "/") or
            parsed.query or parsed.fragment):
        raise ValueError("PUBLIC_BASE_URL must be an origin, without path or credentials")
    if parsed.scheme != "https" and (production or parsed.hostname not in ("localhost", "127.0.0.1", "::1")):
        raise ValueError("PUBLIC_BASE_URL must use HTTPS outside local development")
    return parsed.scheme + "://" + parsed.netloc
