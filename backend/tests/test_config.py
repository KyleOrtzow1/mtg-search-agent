# ruff: noqa: E402 -- JWT_SECRET must be set before `app.*` imports trigger Settings()
import os

os.environ.setdefault("JWT_SECRET", "test-jwt-secret-thirty-two-bytes!!")

import pytest
from app.config import Settings
from pydantic import ValidationError

_VALID_JWT = "test-jwt-secret-thirty-two-bytes!!"
_PROD_ORIGINS = ["https://app.example.com"]
_PROD_KWARGS = dict(
    app_env="production",
    decision_api_key="sk-test",
    google_client_id="client-id",
    google_client_secret="client-secret",
    auth_cookie_secure=True,
    cors_allow_origins=_PROD_ORIGINS,
    jwt_secret=_VALID_JWT,
)


# ---------------------------------------------------------------------------
# CORS origin parsing
# ---------------------------------------------------------------------------


class TestCorsOriginParsing:
    def test_comma_separated_string_is_split(self) -> None:
        origins = "https://a.example.com,https://b.example.com"
        s = Settings(cors_allow_origins=origins, jwt_secret=_VALID_JWT)  # type: ignore[call-arg]
        assert s.cors_allow_origins == ["https://a.example.com", "https://b.example.com"]

    def test_whitespace_around_entries_is_stripped(self) -> None:
        origins = "  https://a.example.com , https://b.example.com  "
        s = Settings(cors_allow_origins=origins, jwt_secret=_VALID_JWT)  # type: ignore[call-arg]
        assert s.cors_allow_origins == ["https://a.example.com", "https://b.example.com"]

    def test_single_value_string_becomes_single_element_list(self) -> None:
        s = Settings(cors_allow_origins="https://app.example.com", jwt_secret=_VALID_JWT)  # type: ignore[call-arg]
        assert s.cors_allow_origins == ["https://app.example.com"]

    @pytest.mark.parametrize(
        "value",
        [
            "https://a.example.com, https://b.example.com",
            '["https://a.example.com", "https://b.example.com"]',
        ],
    )
    def test_environment_variable_can_be_commas_or_json(
        self, monkeypatch: pytest.MonkeyPatch, value: str
    ) -> None:
        monkeypatch.setenv("CORS_ALLOW_ORIGINS", value)
        s = Settings(jwt_secret=_VALID_JWT)
        assert s.cors_allow_origins == ["https://a.example.com", "https://b.example.com"]

    def test_empty_string_produces_empty_list(self) -> None:
        s = Settings(cors_allow_origins="", jwt_secret=_VALID_JWT)  # type: ignore[call-arg]
        assert s.cors_allow_origins == []

    def test_list_passthrough(self) -> None:
        origins = ["https://a.example.com", "https://b.example.com"]
        s = Settings(cors_allow_origins=origins, jwt_secret=_VALID_JWT)  # type: ignore[call-arg]
        assert s.cors_allow_origins == origins

    def test_invalid_type_raises(self) -> None:
        with pytest.raises(ValidationError, match="CORS_ALLOW_ORIGINS"):
            Settings(cors_allow_origins=12345, jwt_secret=_VALID_JWT)  # type: ignore[call-arg]


# ---------------------------------------------------------------------------
# Production validation — individual failures
# ---------------------------------------------------------------------------


class TestProductionValidation:
    def test_valid_production_config_succeeds(self) -> None:
        s = Settings(**_PROD_KWARGS)  # type: ignore[arg-type]
        assert s.is_production is True

    def test_rejects_empty_decision_api_key(self) -> None:
        kwargs = {**_PROD_KWARGS, "decision_api_key": ""}
        with pytest.raises(ValidationError, match="DECISION_API_KEY"):
            Settings(**kwargs)  # type: ignore[arg-type]

    def test_rejects_a_provider_that_cannot_run_every_model(self) -> None:
        kwargs = {**_PROD_KWARGS, "decision_provider": "fal"}
        with pytest.raises(ValidationError, match="DECISION_PROVIDER"):
            Settings(**kwargs)  # type: ignore[arg-type]

    def test_rejects_empty_google_client_id(self) -> None:
        kwargs = {**_PROD_KWARGS, "google_client_id": ""}
        with pytest.raises(ValidationError, match="GOOGLE_CLIENT_ID"):
            Settings(**kwargs)  # type: ignore[arg-type]

    def test_rejects_empty_google_client_secret(self) -> None:
        kwargs = {**_PROD_KWARGS, "google_client_secret": ""}
        with pytest.raises(ValidationError, match="GOOGLE_CLIENT_SECRET"):
            Settings(**kwargs)  # type: ignore[arg-type]

    def test_rejects_insecure_cookie_in_production(self) -> None:
        kwargs = {**_PROD_KWARGS, "auth_cookie_secure": False}
        with pytest.raises(ValidationError, match="AUTH_COOKIE_SECURE"):
            Settings(**kwargs)  # type: ignore[arg-type]

    def test_rejects_localhost_origin_in_production(self) -> None:
        kwargs = {**_PROD_KWARGS, "cors_allow_origins": ["http://localhost:3000"]}
        with pytest.raises(ValidationError, match="development origins"):
            Settings(**kwargs)  # type: ignore[arg-type]

    def test_rejects_127_0_0_1_origin_in_production(self) -> None:
        kwargs = {**_PROD_KWARGS, "cors_allow_origins": ["http://127.0.0.1:8000"]}
        with pytest.raises(ValidationError, match="development origins"):
            Settings(**kwargs)  # type: ignore[arg-type]

    def test_rejects_empty_cors_origins_in_production(self) -> None:
        kwargs = {**_PROD_KWARGS, "cors_allow_origins": []}
        with pytest.raises(ValidationError, match="CORS_ALLOW_ORIGINS must not be empty"):
            Settings(**kwargs)  # type: ignore[arg-type]

    def test_all_violations_reported_together(self) -> None:
        kwargs = dict(
            app_env="production",
            decision_api_key="",
            google_client_id="",
            google_client_secret="",
            auth_cookie_secure=False,
            cors_allow_origins=["http://localhost:3000"],
            jwt_secret=_VALID_JWT,
        )
        with pytest.raises(ValidationError) as exc_info:
            Settings(**kwargs)  # type: ignore[arg-type]
        msg = str(exc_info.value)
        assert "DECISION_API_KEY" in msg
        assert "GOOGLE_CLIENT_ID" in msg
        assert "GOOGLE_CLIENT_SECRET" in msg
        assert "AUTH_COOKIE_SECURE" in msg
        assert "development origins" in msg


# ---------------------------------------------------------------------------
# Development mode — production rules do NOT apply
# ---------------------------------------------------------------------------


class TestDevelopmentPermissiveness:
    def _dev_settings(self, **kwargs: object) -> Settings:
        return Settings(app_env="development", jwt_secret=_VALID_JWT, **kwargs)  # type: ignore[call-arg]

    def test_empty_decision_key_allowed_in_dev(self) -> None:
        s = self._dev_settings(decision_api_key="")
        assert s.decision_api_key == ""

    def test_empty_google_credentials_allowed_in_dev(self) -> None:
        s = self._dev_settings(google_client_id="", google_client_secret="")
        assert s.google_client_id == ""
        assert s.google_client_secret == ""

    def test_insecure_cookie_allowed_in_dev(self) -> None:
        s = self._dev_settings(auth_cookie_secure=False)
        assert s.auth_cookie_secure is False

    def test_localhost_cors_origin_allowed_in_dev(self) -> None:
        s = self._dev_settings(cors_allow_origins=["http://localhost:3000"])
        assert s.cors_allow_origins == ["http://localhost:3000"]

    def test_default_app_env_is_development(self) -> None:
        s = Settings(jwt_secret=_VALID_JWT)  # type: ignore[call-arg]
        assert s.app_env == "development"
        assert s.is_production is False

    def test_invalid_app_env_value_raises(self) -> None:
        with pytest.raises(ValidationError):
            Settings(app_env="prod", jwt_secret=_VALID_JWT)  # type: ignore[call-arg]
