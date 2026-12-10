"""JWT autentifikacija i autorizacija zajednicka za sve servise.

* Token izdaje auth-service (HS256, zajednicka tajna JWT_SECRET).
* Svaki servis lokalno proverava potpis i rok vazenja, a zatim pita auth-service
  da li je sesija (claim ``sid``) i dalje aktivna. Tako odjava odmah vazi u celom sistemu
  (uz kratak kes od AUTH_CACHE_SECONDS sekundi).
* Servis-servis pozivi koriste zaglavlje ``X-Internal-Token``.
"""
from __future__ import annotations

import hmac
import os
import threading
import time
import uuid
from dataclasses import dataclass
from typing import Optional

import httpx
import jwt
from fastapi import Depends, Header, HTTPException, Query, status

ALGORITHM = "HS256"


def _secret() -> str:
    return os.getenv("JWT_SECRET", "dev-secret-change-me-please-32-chars")


@dataclass
class CurrentUser:
    id: int
    username: str
    role: str = "user"
    sid: str = ""
    token: str = ""

    @property
    def is_admin(self) -> bool:
        return self.role == "admin"


def create_access_token(user_id: int, username: str, role: str, sid: str,
                        ttl_minutes: Optional[int] = None) -> str:
    ttl = ttl_minutes if ttl_minutes is not None else int(os.getenv("JWT_TTL_MINUTES", "240"))
    now = int(time.time())
    payload = {
        "sub": str(user_id),
        "username": username,
        "role": role,
        "sid": sid,
        "iat": now,
        "exp": now + ttl * 60,
        "jti": uuid.uuid4().hex,
    }
    return jwt.encode(payload, _secret(), algorithm=ALGORITHM)


def decode_token(token: str) -> dict:
    try:
        return jwt.decode(token, _secret(), algorithms=[ALGORITHM])
    except jwt.ExpiredSignatureError:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Sesija je istekla, prijavite se ponovo")
    except jwt.InvalidTokenError:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Neispravan token")


_cache: dict[str, float] = {}
_cache_lock = threading.Lock()


def clear_session_cache() -> None:
    with _cache_lock:
        _cache.clear()


def _session_active(token: str) -> bool:
    """Pita auth-service da li je sesija aktivna (nije odjavljena)."""
    if os.getenv("AUTH_SESSION_CHECK", "remote") == "off":
        return True
    ttl = float(os.getenv("AUTH_CACHE_SECONDS", "2"))
    now = time.monotonic()
    with _cache_lock:
        exp = _cache.get(token)
        if exp and exp > now:
            return True
    url = os.getenv("AUTH_SERVICE_URL", "http://auth-service:8000")
    try:
        resp = httpx.get(f"{url}/auth/validate", headers={"Authorization": f"Bearer {token}"}, timeout=3.0)
    except httpx.HTTPError:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "Servis za autentifikaciju nije dostupan")
    if resp.status_code == 200:
        with _cache_lock:
            if len(_cache) > 10000:
                _cache.clear()
            _cache[token] = now + ttl
        return True
    return False


def user_from_token(token: str, check_session: bool = True) -> CurrentUser:
    claims = decode_token(token)
    if check_session and not _session_active(token):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Sesija nije aktivna, prijavite se ponovo")
    return CurrentUser(
        id=int(claims["sub"]),
        username=claims.get("username", ""),
        role=claims.get("role", "user"),
        sid=claims.get("sid", ""),
        token=token,
    )


def extract_bearer(authorization: Optional[str]) -> Optional[str]:
    if not authorization:
        return None
    parts = authorization.split(" ", 1)
    if len(parts) != 2 or parts[0].lower() != "bearer" or not parts[1].strip():
        return None
    return parts[1].strip()


def get_current_user(authorization: Optional[str] = Header(default=None)) -> CurrentUser:
    token = extract_bearer(authorization)
    if not token:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Potrebna je prijava",
                            headers={"WWW-Authenticate": "Bearer"})
    return user_from_token(token)


def get_user_header_or_query(authorization: Optional[str] = Header(default=None),
                             token: Optional[str] = Query(default=None)) -> CurrentUser:
    """Za <audio src=...> koji ne može da posalje Authorization zaglavlje."""
    raw = extract_bearer(authorization) or token
    if not raw:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Potrebna je prijava")
    return user_from_token(raw)


def require_admin(user: CurrentUser = Depends(get_current_user)) -> CurrentUser:
    if not user.is_admin:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Potrebna su administratorska prava")
    return user


def internal_token() -> str:
    return os.getenv("INTERNAL_TOKEN", "dev-internal-token")


def internal_headers() -> dict:
    return {"X-Internal-Token": internal_token()}


def is_internal(value: Optional[str]) -> bool:
    return bool(value) and hmac.compare_digest(value, internal_token())


def require_internal(x_internal_token: Optional[str] = Header(default=None)) -> bool:
    if not is_internal(x_internal_token):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Interni endpoint")
    return True


def get_user_or_internal(authorization: Optional[str] = Header(default=None),
                         x_internal_token: Optional[str] = Header(default=None)) -> Optional[CurrentUser]:
    """Vraca None za interni (servisni) poziv, inace prijavljenog korisnika."""
    if is_internal(x_internal_token):
        return None
    return get_current_user(authorization)
