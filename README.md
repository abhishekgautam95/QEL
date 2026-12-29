# QEL Lab — Quantum Entanglement Ledger

A clean-slate interactive **Bell-state, CHSH & BB84 QKD lab** paired with a **verifiable SHA-256 Proof-of-Work & Merkle-tree ledger**, **distance-based Werner depolarizing noise**, and a **3D global network visualizer**.

> **Note:** QEL Lab simulates quantum mechanics and QKD locally in pure Python for education and experimentation. It does not perform physical quantum communication or replace production cryptography.

## Features

- **2-Qubit Statevector & Bell Channels** — Prepare $|\psi(\theta)\rangle = \text{CNOT}(0 \to 1)(R_y(\theta) \otimes I)|00\rangle$, inspect live amplitudes, concurrence, and Horodecki CHSH $S$, and collapse via Born rule or forced basis.
- **Distance-Based Werner Noise & Repeaters** — Real Haversine great-circle distances between hubs drive depolarizing noise $p = 1 - e^{-d/L_{\text{eff}}}$; toggle **Quantum Repeaters** to restore Bell violation ($S > 2.0$) on long-haul routes like Delhi ↔ San Francisco.
- **Empirical CHSH Bell-Inequality Lab** — Sample shot-by-shot correlations at optimal Horodecki angles with live SVG circuit diagram, error bars ($\sigma_S$), classical LHV (`2.0`) vs Tsirelson (`2.828`) meter, and persisted run history.
- **BB84 QKD Simulator** — `Z`/`X` basis sifting, configurable Eve intercept-resend rate, QBER gauge vs the `11.0%` Shor-Preskill limit, and SHA-256 key binding.
- **Verifiable PoW + Merkle Ledger** — Canonical leaf hashes, binary Merkle roots, per-transaction inclusion proofs, and non-destructive **Tamper Test** (`+9999 Q` forged clone).
- **Dynamic Global Topology & 3D Globe** — Fresnel atmospheric globe with animated photon arcs, clickable asset routing, live add/remove custom hubs (up to 12), and SVG analytics charts.
- **4 One-Click Guided Scenarios** — *Secure Bell Transfer*, *Eve Intercept Attack*, *Direct vs Repeater CHSH*, and *Merkle Tamper Audit*.

## Architecture

```
QEL/
├── server/              # FastAPI + WebSockets + SQLite (single-origin SPA serving when web/dist exists)
│   ├── app/
│   │   ├── quantum.py   # Statevector, Werner noise, Haversine distance, CHSH sampling, BB84 QKD
│   │   ├── crypto.py    # SHA-256 leaf hashing, Merkle tree roots, proofs & verification
│   │   ├── db.py        # Thread-safe SQLite store (WAL mode)
│   │   ├── engine.py    # QELLabEngine coordinator
│   │   ├── hub.py       # WebSocket broadcast hub
│   │   └── main.py      # FastAPI REST + /ws + optional SPA fallback
│   └── tests/           # Pytest suite (quantum math, BB84, CHSH, Merkle, topology, WS)
├── web/                 # React 18 + Vite + TypeScript + Tailwind + Three.js
├── Dockerfile           # Multi-stage single-container build
├── docker-compose.yml   # Compose setup with persistent SQLite volume
├── start.sh             # Single-origin build & launch helper
└── .github/workflows/   # CI running pytest + typecheck + vite build
```

## Quick Start

### Option A — Single-Origin Server (Recommended)

```bash
chmod +x start.sh
./start.sh
```

Open `http://127.0.0.1:8000` (API docs at `/docs`).

### Option B — Development Mode (Hot Reload)

```bash
# Terminal 1 — FastAPI server
cd server
../.venv/bin/uvicorn app.main:app --reload --port 8000

# Terminal 2 — Vite dev server (proxies /api & /ws to :8000)
cd web
npm install
npm run dev
```

Open `http://localhost:5173`.

### Option C — Docker Compose

```bash
docker compose up --build
```

Open `http://localhost:8000`.

### Run Tests & Checks

```bash
cd server && ../.venv/bin/pytest -v
cd web && npm run typecheck && npm run build
```
