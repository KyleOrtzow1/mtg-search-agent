import hashlib
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

from jose import JWTError, jwt

from app.config import Settings

_ALGORITHM = "HS256"
_REFRESH_TYPE = "refresh"


class InvalidTokenError(Exception):
    pass


@dataclass
class RefreshTokenClaims:
    user_id: UUID
    jti: UUID


def hash_token_id(jti: UUID) -> str:
    return hashlib.sha256(str(jti).encode()).hexdigest()


def create_access_token(user_id: UUID, settings: Settings) -> str:
    now = datetime.now(UTC)
    expire = now + timedelta(minutes=settings.jwt_access_token_expire_minutes)
    claims = {"sub": str(user_id), "iat": int(now.timestamp()), "exp": int(expire.timestamp())}
    return jwt.encode(claims, settings.jwt_secret, algorithm=_ALGORITHM)


def decode_access_token(token: str, settings: Settings) -> UUID:
    try:
        claims = jwt.decode(token, settings.jwt_secret, algorithms=[_ALGORITHM])
    except JWTError as exc:
        raise InvalidTokenError(str(exc)) from exc
    if "type" in claims:
        raise InvalidTokenError("unexpected token type")
    sub = claims.get("sub")
    if not isinstance(sub, str):
        raise InvalidTokenError("missing sub claim")
    try:
        return UUID(sub)
    except ValueError as exc:
        raise InvalidTokenError("sub is not a UUID") from exc


def create_refresh_token(user_id: UUID, settings: Settings) -> tuple[str, UUID]:
    now = datetime.now(UTC)
    expire = now + timedelta(days=settings.jwt_refresh_token_expire_days)
    jti = uuid4()
    claims = {
        "sub": str(user_id),
        "iat": int(now.timestamp()),
        "exp": int(expire.timestamp()),
        "type": _REFRESH_TYPE,
        "jti": str(jti),
    }
    return jwt.encode(claims, settings.jwt_secret, algorithm=_ALGORITHM), jti


def decode_refresh_token(token: str, settings: Settings) -> RefreshTokenClaims:
    try:
        claims = jwt.decode(token, settings.jwt_secret, algorithms=[_ALGORITHM])
    except JWTError as exc:
        raise InvalidTokenError(str(exc)) from exc
    if claims.get("type") != _REFRESH_TYPE:
        raise InvalidTokenError("not a refresh token")
    sub = claims.get("sub")
    if not isinstance(sub, str):
        raise InvalidTokenError("missing sub claim")
    jti_str = claims.get("jti")
    if not isinstance(jti_str, str):
        raise InvalidTokenError("missing jti claim")
    try:
        user_id = UUID(sub)
    except ValueError as exc:
        raise InvalidTokenError("sub is not a UUID") from exc
    try:
        jti = UUID(jti_str)
    except ValueError as exc:
        raise InvalidTokenError("jti is not a UUID") from exc
    return RefreshTokenClaims(user_id=user_id, jti=jti)
