# 0001. Verify Supabase tokens with PyJWT; require the issuer

- Status: Accepted
- Date: 2026-11-29

## Context

The API verified Supabase JWTs with python-jose 3.5.0. `pip-audit` reports an
advisory against it with no fixed release (PYSEC-2026-4298: asymmetric keys
accepted as HMAC secrets), and its `ecdsa` dependency has another unfixed
advisory (PYSEC-2026-1325). Our HS256 path passes only the configured
secret, so I believe the key-confusion issue was not reachable here, but
that was never proven with an attack test, and an unmaintained security
dependency is a standing risk.

Verification also never checked `iss`, and the algorithm was upper-cased
before comparison, so `EdDSA` became `EDDSA` and EdDSA tokens were always
rejected.

## Options considered

1. Keep python-jose and accept the advisories.
2. PyJWT with its `PyJWKClient`.
3. PyJWT for decoding, keeping our own JWKS fetch, cache and throttling.

## Decision

Option 3. PyJWT is actively maintained and covers ES256, RS256, EdDSA and
HS256 through `cryptography`. Our JWKS layer already has tested behaviour
that `PyJWKClient` would change: stale keys keep working through a Supabase
outage, a cold outage returns 503, and forced refreshes for unknown `kid`s
are throttled. So only the decode step moves.

Verification now:
- requires `exp`, `sub`, `aud` and `iss`;
- requires `iss == "<SUPABASE_URL>/auth/v1"`, the format Supabase documents
  in its JWT claims reference. `SUPABASE_JWT_ISSUER` overrides it for custom
  auth domains;
- binds each JWKS key to the token's algorithm before use, and compares
  algorithm names exactly (RFC 7515);
- allows 30 seconds of clock skew.

## Consequences

- `pip-audit` reports no known vulnerabilities in the locked dependencies.
- Tokens from another Supabase project, or minted without `iss`, are now
  rejected even if signed by a trusted key.
- **Risk:** if the deployed project uses a custom auth domain, every login
  fails until `SUPABASE_JWT_ISSUER` is set. Verify one real login after the
  first deploy.
- 20 tests cover valid, forged, expired, wrong-audience, wrong-issuer,
  unsigned (`alg: none`), rotated-key, outage and HS256 cases.
