# QEL — Quantum Network Digital Twin & ETSI QKD / PQC Control Plane

[![CI](https://github.com/abhishekgautam95/QEL/actions/workflows/ci.yml/badge.svg)](https://github.com/abhishekgautam95/QEL/actions/workflows/ci.yml)
![Python 3.11](https://img.shields.io/badge/python-3.11-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-0.115+-009688?logo=fastapi&logoColor=white)
![React 18](https://img.shields.io/badge/React-18-61DAFB?logo=react&logoColor=black)
![TypeScript](https://img.shields.io/badge/TypeScript-5.6-3178C6?logo=typescript&logoColor=white)
![Three.js](https://img.shields.io/badge/Three.js-WebGL-000000?logo=three.js&logoColor=white)

**QEL (`v3.2`)** is a full-stack **3D Quantum Network Digital Twin, ETSI GS QKD 014 Key Management Control Plane, and Post-Quantum Verifiable Settlement Ledger**. It combines pure-Python 2-qubit Bell-state, Horodecki CHSH, and BB84 QKD physics across **Direct Fiber, Dijkstra BSM Repeaters, and 550 km LEO Quantum Satellites** with **Winternitz WOTS+-SHA256** post-quantum signatures, **WebAuthn** hardware enclave binding, atomic escrow accounting, and multi-tenant sandboxes.

> **Simulation Notice:** Quantum statevectors, optical attenuation, LEO free-space downlinks, and BB84 pulses are simulated classically in software for network architecture planning, ETSI API integration testing, and R&D prototyping. Winternitz WOTS+-SHA256 post-quantum signatures, HMAC-SHA256 tags, and SHA-256 Merkle proofs are executed with real cryptographic primitives.

---

## Architecture

```mermaid
flowchart LR
    subgraph Browser["Web Client (web/)"]
        Globe["3D Globe + LEO Constellation\nFiber · BSM Mesh · 550 km FSO"]
        Keystone["QRC Keystone\nWebAuthn + WOTS+-SHA256 PQC"]
        Panels["Workbench Tabs\nCh · Cov · Bell · QKD · Merkle · Stats · Log"]
    end

    subgraph Server["FastAPI Control Plane (server/)"]
        API["REST (/api/*), ETSI QKD 014 (/api/v1/keys/*)\n& Scoped WebSockets (/ws)"]
        Engine["QELLabEngine\nMulti-Tenant Workspaces + Atomic Escrow"]
        Quantum["quantum.py\nStatevector · Fiber/BSM/LEO FSO\nHorodecki CHSH · BB84 Distillation"]
        Crypto["crypto.py\nWOTS+-SHA256 PQC · QKD-HMAC · Merkle Proofs"]
        DB[("SQLite (WAL)\nDefault + Sandbox DBs")]
    end

    Globe <-->|Live Snapshots| API
    Keystone -->|67-Chain PQC Signatures| API
    Panels <-->|REST + WS Broadcast| API
    API --> Engine
    Engine --> Quantum
    Engine --> Crypto
    Engine --> DB
```

When `web/dist/` exists, FastAPI serves both the compiled SPA and all `/api/*`, `/api/v1/keys/*`, and `/ws` endpoints from a **single origin** (`:8000`).

---

## Key Capabilities

| Module | What It Delivers |
| --- | --- |
| **3D Multi-Medium Digital Twin** | Compare **Direct Fiber**, **Dijkstra BSM Repeater Meshes**, and **550 km LEO Quantum Satellite FSO** links across global hubs with animated orbital satellites and photon arcs. |
| **ETSI GS QKD 014 KMS API** | Drop-in enterprise REST interface (`/api/v1/keys/{SAE}/status`, `/enc_keys`, `/dec_keys`) issuing base64 256-bit privacy-amplified QKD keys with strict one-time key consumption. |
| **QRC Keystone (WebAuthn + PQC)** | Hardware platform biometric challenge (`PublicKeyCredential`) unlocking a client-side **67-chain Winternitz WOTS+-SHA256** post-quantum signer verified on the backend with automatic one-time key rotation. |
| **Atomic Escrow & QKD-HMAC Channels** | Locks `locked_balance` during superposition (preventing double-spend races), binds unconsumed endpoint-matched BB84 keys via `HMAC-SHA256`, and preserves Werner link noise `p` through Born collapse. |
| **E91 / Horodecki CHSH Certifier** | Empirical shot-by-shot CHSH Bell-inequality testing ($S > 2.0$ vs $2\sqrt{2}$ Tsirelson bound) across fiber, BSM swaps, and LEO satellite passes. |
| **Quantum Covenants** | Bilateral escrowed parametric contracts (seeded with *Anjali's Monsoon Crop Insurance*) resolved atomically against weather oracle thresholds. |
| **Multi-Tenant URL Sandboxes** | Click **Fork Sandbox** (`?ws=sbx-...` / `X-QEL-Workspace` header) to spin up isolated SQLite + WebSocket team workspaces for concurrent demos. |
| **Decoy-State BB84 & Hybrid CatKDF** | `POST /api/qkd/decoy-analysis` (weak + vacuum decoy GYS estimator with PNS attack exposure), `POST /api/v1/keys/{SAE}/hybrid_key` (HKDF-SHA256 CatKDF combiner for QKD + PQC secrets), and `GET /api/benchmark/corridors` (Monte-Carlo CHSH + decoy benchmark). |

### 6 One-Click Guided Scenarios
Open **Scenarios** in the top bar to run:
1. **LEO Satellite + WOTS+ PQC Settlement** — `550 km LEO FSO BB84 → 67-chain WOTS+ PQC signature → QKD-HMAC escrow → Merkle PoW → Settle`
2. **Fiber vs LEO Satellite CHSH** — Back-to-back `Delhi ↔ San Francisco` (`12,350 km`) Bell certification ($S < 2$ on unrepeated fiber vs $S > 2.5$ via LEO FSO)
3. **BSM Mesh QKD-HMAC Transfer** — Multi-hop repeater key distillation + authenticated Bell channel
4. **Priya → Ravi Cross-Border** — `Delhi → New York` instant cross-border escrow settlement
5. **Eve Intercept Attack** — `Tokyo ↔ San Francisco` BB84 eavesdropping (`QBER > 11%` auto-abort)
6. **Merkle Tamper Audit** — Mined block audit + non-destructive `+9999 CHY` forged leaf detection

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

## Testing & Verification

```bash
# Backend physics, WOTS+ PQC, escrow, LEO satellite, ETSI QKD 014 & multi-workspace tests (14 tests)
cd server && ../.venv/bin/pytest -v

# Frontend TypeScript check & production build
cd web && npm run typecheck && npm run build
```

---

## Documentation & Startup Suite

- **[QEL Whitepaper v2.0](WHITEPAPER.md)** — No-Communication-compliant physics architecture, ETSI QKD 014 / PQC control plane wedge, and commercialization roadmap.
- **[12-Slide Seed Investor Pitch Deck](docs/PITCH_DECK.md)** — Problem, market sizing, competitive moat, SaaS → infra business model, and 18-month milestones.
- **[Non-Dilutive Grant & Accelerator Kit](docs/GRANTS.md)** — Ready-to-submit proposals for **Unitary Fund**, **CDL Quantum**, and **India National Quantum Mission (NQM)**.
- **[Python Developer SDK](sdk/README.md)** — Zero-dependency `QELClient` (`sdk/qel_sdk.py`) with built-in WOTS+-SHA256 PQC signing, ETSI QKD 014 key pulls, OpenQASM 3.0 export, and CISO audits.
- **[Architecture & Data Flow](docs/ARCHITECTURE.md)** — Immutable Merkle commitments, atomic escrow schema, and 3D WebGL projection.
- **[Quantum Math, LEO Optics & PQC](docs/QUANTUM_MATH.md)** — Statevector equations, Werner fiber vs LEO satellite link budgets, Horodecki CHSH, BB84 distillation, and WOTS+-SHA256 math.
- **[REST, ETSI QKD 014 & WebSocket API](docs/API.md)** — Complete endpoint reference including `/api/v1/keys/*`, `/api/qasm/*`, `/api/compliance/*`, and `X-QEL-Workspace` multi-tenancy.
