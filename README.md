# QEL Lab — Quantum Entanglement Ledger

[![CI](https://github.com/abhishekgautam95/QEL/actions/workflows/ci.yml/badge.svg)](https://github.com/abhishekgautam95/QEL/actions/workflows/ci.yml)
![Python 3.11](https://img.shields.io/badge/python-3.11-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-0.115+-009688?logo=fastapi&logoColor=white)
![React 18](https://img.shields.io/badge/React-18-61DAFB?logo=react&logoColor=black)
![TypeScript](https://img.shields.io/badge/TypeScript-5.6-3178C6?logo=typescript&logoColor=white)
![Three.js](https://img.shields.io/badge/Three.js-WebGL-000000?logo=three.js&logoColor=white)

An interactive **Quantum Entanglement Ledger** lab that combines a pure-Python **2-qubit Bell-state, CHSH & BB84 QKD simulator** with a **verifiable SHA-256 Proof-of-Work & Merkle-tree ledger**, **distance-based Werner fiber noise**, and a **3D global network visualizer**.

> **Disclaimer:** QEL Lab simulates quantum mechanics, QKD, and ledger consensus locally in software for education, visualization, and experimentation. It does **not** perform physical quantum communication or provide production cryptographic guarantees.

---

## Architecture

```mermaid
flowchart LR
    subgraph Browser["Web Client (web/)"]
        Globe["3D Globe (Three.js)\nFresnel Glow + Photon Arcs"]
        Panels["Workbench Tabs\nCh · Bell · BB84 · Merkle · Stats · Log"]
    end

    subgraph Server["FastAPI Server (server/)"]
        API["REST API (/api/*)\n& WebSocket (/ws)"]
        Engine["QELLabEngine"]
        Quantum["quantum.py\nStatevector · Werner Noise\nCHSH · BB84 QKD"]
        Crypto["crypto.py\nSHA-256 PoW · Merkle Proofs"]
        DB[("SQLite (WAL)\nserver/data/qel_lab.db")]
    end

    Globe <-->|JSON / Live Snapshots| API
    Panels <-->|REST + WS Broadcast| API
    API --> Engine
    Engine --> Quantum
    Engine --> Crypto
    Engine --> DB
```

When `web/dist/` exists, FastAPI serves both the compiled SPA and the `/api/*` + `/ws` endpoints from a **single origin** (`:8000`).

---

## Key Features

| Area | What It Does |
| --- | --- |
| **Ch (Channels)** | Prepare tunable $\lvert\psi(\theta)\rangle = \text{CNOT}(0 \to 1)(R_y(\theta) \otimes I)\lvert 00\rangle$ **Chhaya (CHY)** transfer channels (**Anima** / **Corpus** legs) between **Weaver** nodes with a live SVG circuit, Bloch sphere, Werner noise `D(p)`, Born-rule collapse, or Eve interception. |
| **Cov (Quantum Covenants)** | Seeded with *Anjali's Monsoon Crop Insurance* — hold premiums & payouts in superposition and collapse to `PAYOUT` or `PREMIUM RETAINED` from a simulated satellite weather oracle. |
| **QRC Wallet (The Keystone)** | Interactive bio-integrated wallet prototype (`QRC` header button) with local cardiac/neural resonance waveform and simulated local SHA-256 authorization lock. |
| **Bell (CHSH Lab)** | Run empirical shot-by-shot CHSH Bell-inequality tests at optimal Horodecki angles across real great-circle hub distances. Toggle **Quantum Repeaters** to lift long-haul routes (e.g., Delhi ↔ San Francisco) back above the classical LHV limit ($S > 2.0$). |
| **BB84 (QKD)** | Execute `Z`/`X` basis-sifted key exchanges with optional **Eve intercept-resend** interference, live **QBER gauge** vs the `11.0%` Shor-Preskill limit, per-pulse basis grid, and bind secure key fingerprints to channels. |
| **Merkle (Ledger)** | Inspect PoW nonces, block hashes, and binary Merkle roots. Verify per-transaction **Merkle inclusion proofs** and run a non-destructive **Tamper Test** (`+9999 Q` forged clone) without corrupting live history. |
| **Stats (Analytics & Topology)** | View collapse distributions, **CHSH $S$** and **BB84 QBER** history charts, and dynamically add/remove custom quantum hubs (up to 12 total) directly on the 3D globe. |
| **Log (Telemetry)** | Real-time filterable event stream (`quantum`, `success`, `warn`, `critical`) broadcast over WebSockets. |

### 4 One-Click Guided Scenarios
Open the **Scenarios** dropdown in the top header bar to run:
1. **Secure Bell Transfer** — `BB84 → Bell channel → Merkle PoW mine → Born collapse`
2. **Eve Intercept Attack** — `Tokyo ↔ San Francisco` BB84 exchange with Eve enabled
3. **Direct vs Repeater CHSH** — Back-to-back `Delhi ↔ San Francisco` comparison ($S < 2$ vs $S > 2$)
4. **Merkle Tamper Audit** — Mined block check + non-destructive forged-amount detection

---

## Quick Start

### Option A — Single-Origin Server (Recommended)

```bash
chmod +x start.sh
./start.sh
```

Open **`http://127.0.0.1:8000`** (interactive OpenAPI docs at **`/docs`**).

### Option B — Development Mode (Hot Reload)

```bash
# Terminal 1 — FastAPI backend
cd server
python3 -m venv ../.venv
../.venv/bin/pip install -r requirements.txt
../.venv/bin/uvicorn app.main:app --reload --port 8000

# Terminal 2 — Vite + React frontend (proxies /api & /ws to :8000)
cd web
npm install
npm run dev
```

Open **`http://localhost:5173`**.

### Option C — Docker Compose

```bash
docker compose up --build
```

Open **`http://localhost:8000`** (persists SQLite data in the `qel_data` volume).

---

## Configuration

Copy `.env.example` to `.env` to customize defaults:

| Variable | Default | Description |
| --- | --- | --- |
| `QEL_HOST` | `0.0.0.0` | Bind address for Uvicorn |
| `QEL_PORT` | `8000` | Server port |
| `QEL_DB_PATH` | `server/data/qel_lab.db` | Path to SQLite database file |
| `QEL_POW_DIFFICULTY` | `2` | Required leading zeros for SHA-256 block PoW (`1`–`5`) |
| `QEL_CORS_ORIGINS` | `http://localhost:5173,http://127.0.0.1:5173` | Comma-separated allowed CORS origins |

---

## Testing & Verification

```bash
# Backend unit, physics, crypto, persistence & WebSocket tests
cd server && ../.venv/bin/pytest -v

# Frontend TypeScript check & production build (code-split vendor chunks)
cd web && npm run typecheck && npm run build
```

---

## Deep-Dive Documentation

- **[QEL Whitepaper (by Abhishek)](WHITEPAPER.md)** — Full vision paper covering *Chhaya (CHY)*, *Anima/Corpus* pairs, *QRC Wallets*, *Quantum Covenants*, and the *Project Chimera* roadmap.
- **[Architecture & Data Flow](docs/ARCHITECTURE.md)** — Backend layers, SQLite schema, immutable Merkle commitment design, and 3D globe rendering.
- **[Quantum Math & Noise Model](docs/QUANTUM_MATH.md)** — Statevector equations, Werner fiber attenuation, Horodecki CHSH sampling, and BB84 QBER derivations.
- **[REST & WebSocket API Reference](docs/API.md)** — Every endpoint, request/response contract, status codes, and `curl` examples.
- **[Contributing Guide](CONTRIBUTING.md)** — Local workflow, code quality checks, and PR guidelines.

---

## Project Layout

```text
QEL/
├── server/
│   ├── app/
│   │   ├── config.py        # Environment configuration
│   │   ├── quantum.py       # Statevector, Werner noise, CHSH & BB84 QKD
│   │   ├── crypto.py        # SHA-256 PoW, Merkle roots & proofs
│   │   ├── models.py        # Pydantic v2 schemas
│   │   ├── db.py            # SQLite WAL persistence & seed data
│   │   ├── engine.py        # Core QELLabEngine coordinator
│   │   ├── hub.py           # WebSocket broadcast manager
│   │   └── main.py          # FastAPI routes + SPA static serving
│   └── tests/
│       └── test_qel_lab.py  # 8 automated unit & integration tests
├── web/
│   └── src/
│       ├── lib/api.ts       # Typed REST client & reconnecting WS hook
│       └── components/      # GlobeLab, ChannelsPanel, ChshLabPanel, Bb84Panel,
│                            # LedgerPanel, AnalyticsPanel, EventFeed, QuantumCircuitSvg
├── docs/                    # Architecture, Quantum Math & API references
├── .github/workflows/ci.yml # GitHub Actions CI (pytest + typecheck + build)
├── Dockerfile               # Multi-stage production container
├── docker-compose.yml       # Compose service with persistent SQLite volume
└── start.sh                 # Single-origin build & launch helper
```
