# 0002. Hash-locked Python dependencies with pip-tools

- Status: Accepted
- Date: 2026-11-29

## Context

`requirements.txt` pinned only direct dependencies, and mixed in test tools
that shipped in the production image. Transitive versions floated, so
Render, Docker, CI and developer machines could each run different code.
At the Phase 0 audit, the developer machine ran FastAPI 0.139 against a
pinned 0.115.12 and python-jose 3.3.0 against a pinned 3.5.0. Starlette
0.46.2, pulled in by the pinned FastAPI, had 7 advisories.

## Options considered

1. Keep top-level pins only.
2. `pip freeze` output as the lock.
3. pip-tools: `requirements.in` → hash-locked `requirements.txt`.
4. uv, Poetry or PDM with their own lock formats.

## Decision

Option 3. It keeps the file Render, Docker and CI already read
(`requirements.txt`), so no deploy command changes. It records every
transitive version with hashes, and adds one small tool rather than a new
project manager.

- `requirements.in`: direct runtime dependencies, with compatible-release
  ranges. Security floors carry a comment naming the advisory.
- `requirements-dev.in` → `requirements-dev.txt`: test tooling, constrained
  to the runtime lock so tests run the exact production versions.
- Regenerate with
  `pip-compile --generate-hashes --strip-extras --allow-unsafe requirements.in`
  (pip-tools 7.x, Python 3.13), then the same for `requirements-dev.in`.
  pip-compile keeps existing pins unless a constraint forces a change, so
  upgrades are deliberate.

## Consequences

- `pip install -r requirements.txt` refuses any file whose hash differs,
  which blocks tampered or substituted packages.
- Upgraded for security: FastAPI 0.165.0 / Starlette 1.10.0, python-dotenv
  1.2.4, pytest 9.2.0. pytest-asyncio was unused and is gone.
- The production image no longer contains test tools, and no longer needs
  gcc or libpq headers.
- Upgrades now take two commands. CI's `pip-audit` job flags when one is
  needed.
- **The lock is only as portable as the machine that compiled it.**
  pip-compile resolves environment markers for the platform it runs on.
  The first lock was compiled on macOS arm64. SQLAlchemy requires `greenlet`
  only on Linux and some other architectures, so `greenlet` was left out.
  Every Linux install then failed in hash mode: CI, the Docker image, and
  Render's `pip install -r requirements.txt`, because pip switches to hash
  checking whenever a file contains hashes.

  The fix: `requirements.in` lists `greenlet` directly. CI installs from the
  lock on Linux, so a future gap shows up on the pull request, not at deploy
  time. To check a regenerated lock for Linux from a Mac:
  `uv pip install --dry-run --require-hashes --python-platform x86_64-manylinux_2_28 --python-version 3.13 --target /tmp/x -r requirements.txt -r requirements-dev.txt`.
