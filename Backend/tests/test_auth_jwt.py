"""Supabase JWT verification — ES256 via JWKS, legacy HS256, and failure modes."""

import io
import json
import time
import uuid

import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec
from fastapi import HTTPException
from jose import jwk, jwt

from app import auth

SUPABASE_URL = "https://unit-test.supabase.co"


def _ec_keypair(kid: str) -> tuple[str, dict]:
    """Return (private PEM, public JWK dict carrying `kid`)."""
    private = ec.generate_private_key(ec.SECP256R1())
    private_pem = private.private_bytes(
        serialization.Encoding.PEM,
        serialization.PrivateFormat.PKCS8,
        serialization.NoEncryption(),
    ).decode()
    public_pem = private.public_key().public_bytes(
        serialization.Encoding.PEM,
        serialization.PublicFormat.SubjectPublicKeyInfo,
    ).decode()
    public_jwk = jwk.construct(public_pem, "ES256").to_dict()
    public_jwk["kid"] = kid
    return private_pem, public_jwk


def _claims(**overrides) -> dict:
    now = int(time.time())
    base = {
        "sub": str(uuid.uuid4()),
        "email": "jwt-user@test.com",
        "aud": "authenticated",
        "iat": now,
        "exp": now + 600,
    }
    base.update(overrides)
    return base


class _FakeJwksEndpoint:
    """Stands in for urllib.request.urlopen; counts calls and can be taken down."""

    def __init__(self, keys: list[dict]):
        self.keys = keys
        self.calls = 0
        self.down = False

    def __call__(self, url, timeout=None):
        self.calls += 1
        if self.down:
            raise OSError("connection refused")
        return io.BytesIO(json.dumps({"keys": self.keys}).encode())


@pytest.fixture()
def jwks(monkeypatch):
    """Fresh JWKS cache + a fake endpoint serving one ES256 key (kid=k1)."""
    private_pem, public_jwk = _ec_keypair("k1")
    endpoint = _FakeJwksEndpoint([public_jwk])
    monkeypatch.setattr(auth.urllib.request, "urlopen", endpoint)
    monkeypatch.setattr(auth.settings, "supabase_url", SUPABASE_URL)
    monkeypatch.setattr(auth.settings, "supabase_jwt_secret", "")
    monkeypatch.setattr(auth, "_jwks_cache", None)
    monkeypatch.setattr(auth, "_jwks_fetched_at", 0.0)
    monkeypatch.setattr(auth, "_jwks_last_attempt_at", 0.0)
    endpoint.private_pem = private_pem
    return endpoint


def _es256(private_pem: str, kid: str = "k1", **claim_overrides) -> str:
    return jwt.encode(
        _claims(**claim_overrides), private_pem, algorithm="ES256", headers={"kid": kid}
    )


def _status(token: str) -> int:
    with pytest.raises(HTTPException) as exc:
        auth._decode_supabase_jwt(token)
    return exc.value.status_code


class TestAsymmetricTokens:
    def test_valid_es256_token_is_accepted(self, jwks):
        claims = auth._decode_supabase_jwt(_es256(jwks.private_pem))
        assert claims["email"] == "jwt-user@test.com"

    def test_jwks_is_cached_between_requests(self, jwks):
        for _ in range(5):
            auth._decode_supabase_jwt(_es256(jwks.private_pem))
        assert jwks.calls == 1

    def test_token_signed_by_another_key_is_rejected(self, jwks):
        attacker_pem, _ = _ec_keypair("k1")
        assert _status(_es256(attacker_pem)) == 401

    def test_expired_token_is_rejected(self, jwks):
        assert _status(_es256(jwks.private_pem, exp=int(time.time()) - 60)) == 401

    def test_wrong_audience_is_rejected(self, jwks):
        assert _status(_es256(jwks.private_pem, aud="anon")) == 401

    def test_unknown_kid_is_rejected_without_hammering_jwks(self, jwks):
        other_pem, _ = _ec_keypair("rotated")
        for _ in range(10):
            assert _status(_es256(other_pem, kid="made-up")) == 401
        # One normal fetch; the forced refreshes are throttled.
        assert jwks.calls == 1

    def test_rotated_key_is_picked_up_after_the_throttle_window(self, jwks, monkeypatch):
        auth._decode_supabase_jwt(_es256(jwks.private_pem))  # warm the cache
        new_pem, new_jwk = _ec_keypair("k2")
        jwks.keys.append(new_jwk)
        monkeypatch.setattr(auth, "_jwks_last_attempt_at", 0.0)  # window elapsed
        claims = auth._decode_supabase_jwt(_es256(new_pem, kid="k2"))
        assert claims["aud"] == "authenticated"
        assert jwks.calls == 2


class TestJwksOutage:
    def test_cold_cache_outage_returns_503_not_500(self, jwks):
        jwks.down = True
        assert _status(_es256(jwks.private_pem)) == 503
        # Retries are throttled while Supabase is unreachable
        assert _status(_es256(jwks.private_pem)) == 503
        assert jwks.calls == 1

    def test_warm_cache_keeps_working_through_an_outage(self, jwks, monkeypatch):
        auth._decode_supabase_jwt(_es256(jwks.private_pem))
        jwks.down = True
        # Cache has expired and the refresh fails — stale keys still verify.
        monkeypatch.setattr(auth, "_jwks_fetched_at", 0.0)
        monkeypatch.setattr(auth, "_jwks_last_attempt_at", 0.0)
        assert auth._decode_supabase_jwt(_es256(jwks.private_pem))["email"]


class TestLegacyAndUnsupported:
    def test_hs256_token_with_configured_secret(self, jwks, monkeypatch):
        monkeypatch.setattr(auth.settings, "supabase_jwt_secret", "legacy-secret")
        token = jwt.encode(_claims(), "legacy-secret", algorithm="HS256")
        assert auth._decode_supabase_jwt(token)["aud"] == "authenticated"
        assert jwks.calls == 0

    def test_hs256_token_without_secret_is_rejected(self, jwks):
        token = jwt.encode(_claims(), "anything", algorithm="HS256")
        assert _status(token) == 401

    def test_hs256_token_with_wrong_secret_is_rejected(self, jwks, monkeypatch):
        monkeypatch.setattr(auth.settings, "supabase_jwt_secret", "legacy-secret")
        token = jwt.encode(_claims(), "not-the-secret", algorithm="HS256")
        assert _status(token) == 401

    def test_unsupported_algorithm_is_rejected(self, jwks):
        token = jwt.encode(_claims(), "x" * 64, algorithm="HS512")
        assert _status(token) == 401

    def test_garbage_token_is_rejected(self, jwks):
        assert _status("not-a-jwt") == 401
