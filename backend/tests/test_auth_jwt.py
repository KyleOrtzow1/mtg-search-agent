import uuid
from datetime import UTC, datetime, timedelta

import pytest
from app.auth.jwt import (
    InvalidTokenError,
    create_access_token,
    create_refresh_token,
    decode_access_token,
    decode_refresh_token,
)
from app.config import Settings
from jose import jwt


def _settings(
    secret: str = "test-jwt-secret-thirty-two-bytes!!",
    expire_minutes: int = 30,
) -> Settings:
    return Settings(jwt_secret=secret, jwt_access_token_expire_minutes=expire_minutes)


def test_round_trip() -> None:
    settings = _settings()
    user_id = uuid.uuid4()
    token = create_access_token(user_id, settings)
    assert decode_access_token(token, settings) == user_id


def test_wrong_secret_rejected() -> None:
    settings = _settings(secret="secret-a-padded-to-thirty-two-bytes")
    other = _settings(secret="secret-b-padded-to-thirty-two-bytes")
    token = create_access_token(uuid.uuid4(), settings)
    with pytest.raises(InvalidTokenError):
        decode_access_token(token, other)


def test_expired_token_rejected() -> None:
    settings = _settings()
    past = datetime.now(UTC) - timedelta(minutes=5)
    claims = {
        "sub": str(uuid.uuid4()),
        "iat": int(past.timestamp()),
        "exp": int(past.timestamp()) + 1,
    }
    token = jwt.encode(claims, settings.jwt_secret, algorithm="HS256")
    with pytest.raises(InvalidTokenError):
        decode_access_token(token, settings)


def test_tampered_token_rejected() -> None:
    settings = _settings()
    token = create_access_token(uuid.uuid4(), settings)
    tampered = token[:-4] + ("abcd" if token[-4:] != "abcd" else "efgh")
    with pytest.raises(InvalidTokenError):
        decode_access_token(tampered, settings)


def test_missing_sub_rejected() -> None:
    settings = _settings()
    claims = {"exp": int((datetime.now(UTC) + timedelta(minutes=5)).timestamp())}
    token = jwt.encode(claims, settings.jwt_secret, algorithm="HS256")
    with pytest.raises(InvalidTokenError):
        decode_access_token(token, settings)


# --- refresh token tests ---


def test_refresh_round_trip() -> None:
    settings = _settings()
    user_id = uuid.uuid4()
    token = create_refresh_token(user_id, settings)
    assert decode_refresh_token(token, settings) == user_id


def test_access_token_rejected_as_refresh() -> None:
    settings = _settings()
    token = create_access_token(uuid.uuid4(), settings)
    with pytest.raises(InvalidTokenError, match="not a refresh token"):
        decode_refresh_token(token, settings)


def test_refresh_token_rejected_as_access() -> None:
    settings = _settings()
    token = create_refresh_token(uuid.uuid4(), settings)
    with pytest.raises(InvalidTokenError, match="unexpected token type"):
        decode_access_token(token, settings)


def test_refresh_wrong_secret_rejected() -> None:
    settings = _settings(secret="secret-a-padded-to-thirty-two-bytes")
    other = _settings(secret="secret-b-padded-to-thirty-two-bytes")
    token = create_refresh_token(uuid.uuid4(), settings)
    with pytest.raises(InvalidTokenError):
        decode_refresh_token(token, other)


def test_refresh_expired_rejected() -> None:
    settings = _settings()
    past = datetime.now(UTC) - timedelta(days=8)
    claims = {
        "sub": str(uuid.uuid4()),
        "iat": int(past.timestamp()),
        "exp": int(past.timestamp()) + 1,
        "type": "refresh",
    }
    token = jwt.encode(claims, settings.jwt_secret, algorithm="HS256")
    with pytest.raises(InvalidTokenError):
        decode_refresh_token(token, settings)
