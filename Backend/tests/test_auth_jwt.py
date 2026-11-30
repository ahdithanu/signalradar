"""Supabase JWT verification — ES256/EdDSA via JWKS, legacy HS256, and failure modes."""

import base64
import io
import json
import time
import uuid

import jwt
import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec, ed25519
from fastapi import HTTPException
from jwt.algorithms import ECAlgorithm, OKPAlgorithm

from app import auth

SUPABASE_URL = "https://unit-test.supabase.co"
ISSUER = f"{SUPABASE_URL}/auth/v1"  # what Supabase puts in `iss`
HS256_SECRET = "legacy-hs256-secret-" + "x" * 32  # >= 32 bytes, like a real one


def _pem(private) -> str:
    return private.private_bytes(
        serialization.Encoding.PEM,
        serialization.PrivateFormat.PKCS8,
        serialization.NoEncryption(),
    ).decode()


def _ec_keypair(kid: str) -> tuple[str, dict]:
    """Return (private PEM, public JWK dict carrying `kid`) for ES256."""
    private = ec.generate_private_key(ec.SECP256R1())
    public_jwk = ECAlgorithm.to_jwk(private.public_key(), as_dict=True)
    public_jwk.update({"kid": kid, "alg": "ES256", "use": "sig"})
    return _pem(private), public_jwk


def _ed25519_keypair(kid: str) -> tuple[str, dict]:
    """Return (private PEM, public JWK dict carrying `kid`) for EdDSA."""
    private = ed25519.Ed25519PrivateKey.generate()
    public_jwk = OKPAlgorithm.to_jwk(private.public_key(), as_dict=True)
    public_jwk.update({"kid": kid, "alg": "EdDSA", "use": "sig"})
    return _pem(private), public_jwk


def _claims(**overrides) -> dict:
    now = int(time.time())
    base = {
        "sub": str(uuid.uuid4()),
        "email": "jwt-user@test.com",
        "aud": "authenticated",
        "iss": ISSUER,
        "iat": now,
        "exp": now + 600,
    }
    base.update(overrides)
    return {k: v for k, v in base.items() if v is not None}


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
    monkeypatch.setattr(auth.settings, "supabase_jwt_issuer", "", raising=False)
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


def _b64(data: dict) -> str:
    raw = json.dumps(data, separators=(",", ":")).encode()
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode()


class TestAsymmetricTokens:
    def test_valid_es256_token_is_accepted(self, jwks):
        claims = auth._decode_supabase_jwt(_es256(jwks.private_pem))
        assert claims["email"] == "jwt-user@test.com"

    def test_valid_eddsa_token_is_accepted(self, jwks):
        ed_pem, ed_jwk = _ed25519_keypair("ed1")
        jwks.keys.append(ed_jwk)
        token = jwt.encode(_claims(), ed_pem, algorithm="EdDSA", headers={"kid": "ed1"})
        assert auth._decode_supabase_jwt(token)["aud"] == "authenticated"

    def test_jwks_is_cached_between_requests(self, jwks):
        for _ in range(5):
            auth._decode_supabase_jwt(_es256(jwks.private_pem))
        assert jwks.calls == 1

    def test_token_signed_by_another_key_is_rejected(self, jwks):
        attacker_pem, _ = _ec_keypair("k1")
        assert _status(_es256(attacker_pem)) == 401

    def test_expired_token_is_rejected(self, jwks):
        assert _status(_es256(jwks.private_pem, exp=int(time.time()) - 120)) == 401

    def test_wrong_audience_is_rejected(self, jwks):
        assert _status(_es256(jwks.private_pem, aud="anon")) == 401

    def test_token_from_another_issuer_is_rejected(self, jwks):
        other = "https://someone-else.supabase.co/auth/v1"
        assert _status(_es256(jwks.private_pem, iss=other)) == 401

    def test_token_without_issuer_is_rejected(self, jwks):
        assert _status(_es256(jwks.private_pem, iss=None)) == 401

    def test_configured_issuer_overrides_the_default(self, jwks, monkeypatch):
        # Projects on a custom auth domain issue tokens with that domain.
        custom = "https://auth.example.com/auth/v1"
        monkeypatch.setattr(auth.settings, "supabase_jwt_issuer", custom)
        assert auth._decode_supabase_jwt(_es256(jwks.private_pem, iss=custom))["iss"] == custom
        assert _status(_es256(jwks.private_pem)) == 401  # default issuer no longer accepted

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
        monkeypatch.setattr(auth.settings, "supabase_jwt_secret", HS256_SECRET)
        token = jwt.encode(_claims(), HS256_SECRET, algorithm="HS256")
        assert auth._decode_supabase_jwt(token)["aud"] == "authenticated"
        assert jwks.calls == 0

    def test_hs256_token_from_another_issuer_is_rejected(self, jwks, monkeypatch):
        monkeypatch.setattr(auth.settings, "supabase_jwt_secret", HS256_SECRET)
        token = jwt.encode(
            _claims(iss="https://someone-else.supabase.co/auth/v1"),
            HS256_SECRET,
            algorithm="HS256",
        )
        assert _status(token) == 401

    def test_hs256_token_without_secret_is_rejected(self, jwks):
        token = jwt.encode(_claims(), "anything-" + "y" * 32, algorithm="HS256")
        assert _status(token) == 401

    def test_hs256_token_with_wrong_secret_is_rejected(self, jwks, monkeypatch):
        monkeypatch.setattr(auth.settings, "supabase_jwt_secret", HS256_SECRET)
        token = jwt.encode(_claims(), "not-the-secret-" + "z" * 32, algorithm="HS256")
        assert _status(token) == 401

    def test_unsupported_algorithm_is_rejected(self, jwks):
        token = jwt.encode(_claims(), "x" * 64, algorithm="HS512")
        assert _status(token) == 401

    def test_unsigned_alg_none_token_is_rejected(self, jwks):
        token = f"{_b64({'alg': 'none', 'typ': 'JWT'})}.{_b64(_claims())}."
        assert _status(token) == 401

    def test_garbage_token_is_rejected(self, jwks):
        assert _status("not-a-jwt") == 401
