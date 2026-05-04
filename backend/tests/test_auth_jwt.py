import uuid
from datetime import UTC, datetime, timedelta

import pytest
from app.auth.jwt import (
    InvalidTokenError,
    RefreshTokenClaims,
    create_access_token,
    create_refresh_token,
    decode_access_token,
    decode_refresh_token,
    hash_token_id,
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
    token, jti = create_refresh_token(user_id, settings)
    claims = decode_refresh_token(token, settings)
    assert isinstance(claims, RefreshTokenClaims)
    assert claims.user_id == user_id
    assert claims.jti == jti


def test_refresh_jti_is_unique() -> None:
    settings = _settings()
    user_id = uuid.uuid4()
    _, jti1 = create_refresh_token(user_id, settings)
    _, jti2 = create_refresh_token(user_id, settings)
    assert jti1 != jti2


def test_refresh_missing_jti_rejected() -> None:
    settings = _settings()
    future = datetime.now(UTC) + timedelta(days=7)
    claims = {
        "sub": str(uuid.uuid4()),
        "iat": int(datetime.now(UTC).timestamp()),
        "exp": int(future.timestamp()),
        "type": "refresh",
    }
    token = jwt.encode(claims, settings.jwt_secret, algorithm="HS256")
    with pytest.raises(InvalidTokenError, match="missing jti"):
        decode_refresh_token(token, settings)


def test_access_token_rejected_as_refresh() -> None:
    settings = _settings()
    token = create_access_token(uuid.uuid4(), settings)
    with pytest.raises(InvalidTokenError, match="not a refresh token"):
        decode_refresh_token(token, settings)


def test_refresh_token_rejected_as_access() -> None:
    settings = _settings()
    token, _ = create_refresh_token(uuid.uuid4(), settings)
    with pytest.raises(InvalidTokenError, match="unexpected token type"):
        decode_access_token(token, settings)


def test_refresh_wrong_secret_rejected() -> None:
    settings = _settings(secret="secret-a-padded-to-thirty-two-bytes")
    other = _settings(secret="secret-b-padded-to-thirty-two-bytes")
    token, _ = create_refresh_token(uuid.uuid4(), settings)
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
        "jti": str(uuid.uuid4()),
    }
    token = jwt.encode(claims, settings.jwt_secret, algorithm="HS256")
    with pytest.raises(InvalidTokenError):
        decode_refresh_token(token, settings)


# --- hash helper tests ---


def test_hash_token_id_is_deterministic() -> None:
    jti = uuid.uuid4()
    assert hash_token_id(jti) == hash_token_id(jti)


def test_hash_token_id_length() -> None:
    assert len(hash_token_id(uuid.uuid4())) == 64


def test_hash_token_id_unique_per_jti() -> None:
    assert hash_token_id(uuid.uuid4()) != hash_token_id(uuid.uuid4())
