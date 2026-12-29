# Contributing to QEL Lab

Thanks for contributing! QEL Lab is intentionally lightweight and self-contained — keep changes focused, mathematically accurate, and well-tested.

## Local Setup

```bash
# Backend
python3 -m venv .venv
.venv/bin/pip install -r server/requirements.txt

# Frontend
cd web && npm ci
```

## Checks Before Opening a PR

CI runs these exact commands on every push and pull request to `main`:

```bash
# Backend tests
cd server && ../.venv/bin/pytest -v

# Frontend typecheck & production build
cd web && npm run typecheck && npm run build
```

## Conventions

- **Keep math honest:** When updating `server/app/quantum.py`, document formulas in `docs/QUANTUM_MATH.md` and cover limiting cases in `server/tests/test_qel_lab.py`.
- **Keep ledger history immutable:** Never mutate fields covered by `leaf_hash` after mining; store evolving observation states separately.
- **No heavy client deps unless justified:** Charts and circuit diagrams use lightweight inline SVG.
- **Note on Git object format:** This repository uses `sha256` Git objects to match the GitHub remote (`Git >= 2.39` recommended).
