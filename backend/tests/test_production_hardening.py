"""Unit and API tests for Stage 6.3.4 production hardening safeguards."""

from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest
from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.core.config import Settings, settings
from app.core.database import get_db
from app.core.rate_limit import InMemoryRateLimiter, rate_limit, rate_limiter
from app.main import app


def _valid_prod_kwargs() -> dict:
    return {
        "ENVIRONMENT": "production",
        "DEBUG": False,
        "DATABASE_URL": "postgresql+psycopg://user:pass@example.com:5432/db",
        "JWT_SECRET_KEY": "a" * 40,
        "CORS_ALLOWED_ORIGINS": ["https://twiggy-genie.vercel.app"],
        "EVAL_TOKEN_ENABLED": True,
        "EVAL_TOKEN_API_KEY": "b" * 32,
        "MCP_ALLOWED_HOSTS": ["twiggy-genie-backend.onrender.com"],
        "MCP_ALLOWED_ORIGINS": ["https://twiggy-genie-backend.onrender.com"],
    }


def test_production_settings_accept_strong_config():
    cfg = Settings(_env_file=None, **_valid_prod_kwargs())
    assert cfg.is_production is True
    assert cfg.CORS_ALLOWED_ORIGINS == ["https://twiggy-genie.vercel.app"]


@pytest.mark.parametrize(
    "override,match",
    [
        ({"JWT_SECRET_KEY": "short"}, "at least 32"),
        ({"JWT_SECRET_KEY": "changeme"}, "non-default"),
        ({"DATABASE_URL": ""}, "DATABASE_URL"),
        ({"CORS_ALLOWED_ORIGINS": ["*"]}, "non-wildcard"),
        ({"CORS_ALLOWED_ORIGINS": []}, "non-wildcard"),
        ({"MCP_ALLOWED_HOSTS": ["*"]}, "MCP_ALLOWED_HOSTS"),
        ({"MCP_ALLOWED_ORIGINS": ["*"]}, "MCP_ALLOWED_ORIGINS"),
        ({"EVAL_TOKEN_ENABLED": True, "EVAL_TOKEN_API_KEY": "too-short"}, "EVAL_TOKEN_API_KEY"),
    ],
)
def test_production_settings_reject_insecure_config(override: dict, match: str):
    kwargs = {**_valid_prod_kwargs(), **override}
    with pytest.raises(ValidationError, match=match):
        Settings(_env_file=None, **kwargs)


def test_production_allows_empty_eval_key_when_disabled():
    kwargs = {**_valid_prod_kwargs(), "EVAL_TOKEN_ENABLED": False, "EVAL_TOKEN_API_KEY": ""}
    cfg = Settings(_env_file=None, **kwargs)
    assert cfg.EVAL_TOKEN_ENABLED is False


def test_in_memory_rate_limiter_enforces_and_isolates():
    limiter = InMemoryRateLimiter(window_seconds=60.0)
    assert limiter.check("login:1.1.1.1", 2) == (True, 0)
    assert limiter.check("login:1.1.1.1", 2) == (True, 0)
    allowed, retry_after = limiter.check("login:1.1.1.1", 2)
    assert allowed is False
    assert retry_after >= 1
    # Different key stays unaffected.
    assert limiter.check("login:2.2.2.2", 2) == (True, 0)
    limiter.reset()
    assert limiter.check("login:1.1.1.1", 2) == (True, 0)


def test_rate_limit_dependency_ignores_spoofed_forwarded_for(monkeypatch):
    rate_limiter.reset()
    monkeypatch.setattr(settings, "RATE_LIMIT_ENABLED", True)
    monkeypatch.setattr(settings, "RATE_LIMIT_TRUST_PROXY_HEADERS", False)

    mini = FastAPI()
    dep = rate_limit("test_bucket", lambda: 1)

    @mini.get("/ping", dependencies=[Depends(dep)])
    def _ping():
        return {"ok": True}

    client = TestClient(mini)
    assert client.get("/ping", headers={"X-Forwarded-For": "10.0.0.1"}).status_code == 200
    res = client.get("/ping", headers={"X-Forwarded-For": "10.0.0.2"})
    assert res.status_code == 429
    assert int(res.headers["Retry-After"]) >= 1
    rate_limiter.reset()


def test_health_liveness_and_readiness_503_without_leakage():
    client = TestClient(app)
    live = client.get("/health")
    assert live.status_code == 200
    assert live.json()["status"] == "healthy"

    with patch(
        "app.main.test_database_connection",
        side_effect=RuntimeError("postgresql://secret_user:secret_pass@host/db failed"),
    ):
        db_res = client.get("/health/db")
    assert db_res.status_code == 503
    body = db_res.json()
    assert body["status"] == "error"
    assert "secret_pass" not in db_res.text
    assert "postgresql://" not in db_res.text


def test_cors_allows_configured_and_rejects_unknown_origin():
    client = TestClient(app)
    allowed = client.options(
        "/health",
        headers={
            "Origin": settings.CORS_ALLOWED_ORIGINS[0],
            "Access-Control-Request-Method": "GET",
        },
    )
    assert allowed.headers.get("access-control-allow-origin") == settings.CORS_ALLOWED_ORIGINS[0]

    rejected = client.options(
        "/health",
        headers={
            "Origin": "https://evil.example.com",
            "Access-Control-Request-Method": "GET",
        },
    )
    assert "access-control-allow-origin" not in rejected.headers


def test_eval_token_governance_disabled_and_api_key(monkeypatch):
    rate_limiter.reset()
    mock_db = MagicMock()
    app.dependency_overrides[get_db] = lambda: mock_db
    try:
        client = TestClient(app)
        payload = {
            "diet": "veg",
            "allergens": ["peanut"],
            "city": "Mumbai",
            "budget": 500,
        }

        # Disabled -> 404
        monkeypatch.setattr(settings, "EVAL_TOKEN_ENABLED", False)
        r_disabled = client.post("/api/eval/token", json=payload)
        assert r_disabled.status_code == 404

        # Enabled + API key required -> 403 on missing/wrong key
        monkeypatch.setattr(settings, "EVAL_TOKEN_ENABLED", True)
        monkeypatch.setattr(settings, "EVAL_TOKEN_API_KEY", "x" * 32)
        assert client.post("/api/eval/token", json=payload).status_code == 403
        assert (
            client.post(
                "/api/eval/token",
                json=payload,
                headers={"X-Eval-Key": "wrong-key"},
            ).status_code
            == 403
        )
    finally:
        app.dependency_overrides.clear()
        rate_limiter.reset()
