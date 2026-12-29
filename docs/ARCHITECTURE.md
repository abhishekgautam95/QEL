# Architecture & Design

This document explains how **QEL Lab** coordinates quantum simulation, verifiable cryptography, SQLite persistence, and real-time 3D visualization.

---

## 1. End-to-End Lifecycle

```mermaid
sequenceDiagram
    participant UI as Web Client (React / Three.js)
    participant API as FastAPI (server/app/main.py)
    participant ENG as QELLabEngine
    participant Q as quantum.py / crypto.py
    participant DB as SQLite (WAL)
    participant WS as LiveHub (/ws)

    UI->>API: POST /api/channels (sender, recipient, θ, repeaters)
    API->>ENG: create_channel(...)
    ENG->>Q: haversine_km() → distance_to_depolarizing_p()
    ENG->>Q: prepare_entangled_state(θ, p)
    ENG->>Q: compute_leaf_hash() for primary & conjugate legs
    ENG->>DB: Persist channel + 2 pending txs + asset state
    opt auto_mine = true
        ENG->>Q: compute_merkle_root() + SHA-256 PoW loop
        ENG->>DB: Insert block & assign block_index
    end
    API->>WS: Broadcast {"type": "channel_created", "snapshot": ...}
    WS-->>UI: Push fresh LabSnapshot to all clients
```

---

## 2. Why Block Integrity Survives Wavefunction Collapse

In naive ledger simulations, mutating a transaction's state (`unobserved → settled`) inside a mined block silently breaks that block's SHA-256 hash.

QEL Lab separates **immutable commitment** from **mutable collapse state**:

- Each transaction leg (`primary` and `conjugate`) stores a `leaf_hash` computed solely over immutable fields:
  ```json
  {"id": "...", "channel_id": "...", "sender_id": "...", "recipient_id": "...", "amount": 50.0, "leg": "primary", "theta_deg": 90.0}
  ```
- Each block's `merkle_root` commits to the ordered `leaf_hash` list of its transactions.
- Each block's `block_hash` hashes `{index, timestamp, previous_hash, merkle_root, nonce}`.
- When a channel later collapses (`confirmed`, `voided`, or `intercepted`), only the mutable `state` columns and hub balances/asset owners update. Historical Merkle proofs and PoW hashes remain 100% verifiable.

---

## 3. SQLite Schema (`server/app/db.py`)

SQLite runs with `PRAGMA foreign_keys = ON` and `PRAGMA journal_mode = WAL` behind a re-entrant thread lock (`RLock`):

| Table | Purpose |
| --- | --- |
| `meta` | Seed flag and runtime metadata |
| `nodes` | Quantum hubs (`id`, `city`, `operator`, `lat`, `lon`, `balance`, `role`). Seeded with `delhi`, `zurich`, `san-francisco`, and `tokyo`. |
| `assets` | Trackable assets anchored at hubs (`genesis-key`, `bell-seal`, `data-packet`), with `status` (`anchored` \| `superposed`). |
| `blocks` | Mined blocks (`idx`, `timestamp`, `nonce`, `previous_hash`, `merkle_root`, `block_hash`). |
| `channels` | Entangled transfer channels storing gate angle `theta_deg`, serialized `statevector_json`, `state`, outcome, and optional `qkd_session_id`. |
| `txs` | Primary (`+amount`) and conjugate (`-amount`) legs with immutable `leaf_hash` and nullable `block_index` (`NULL` = mempool). |
| `bb84_sessions` | Full BB84 QKD runs including sifted length, mismatches, `qber`, status, fingerprint, and serialized per-pulse records. |
| `chsh_runs` | Empirical CHSH Bell tests including distance, noise `p`, visibility, shot count, and serialized 4-setting correlation breakdown. |
| `events` | Chronological telemetry log streamed into the UI Log tab. |

---

## 4. Non-Destructive Tamper Simulation

`POST /api/chain/tamper-test` clones a mined block's transaction leaves in memory, adds `+9999.0 Q` to the first transaction payload, recomputes both the **Merkle root** and **SHA-256 block hash**, and returns the divergence report while leaving SQLite untouched.

---

## 5. Frontend & 3D Globe Architecture (`web/`)

- **Accurate 3D-to-2D Projection (`GlobeLab.tsx`)**: Every animation frame reads each beacon's actual rotated world position via `mesh.getWorldPosition(vec)`, performs a front-face dot-product visibility check against the camera direction, and projects NDC coordinates so city badges and assets stay locked to the globe surface while orbiting.
- **Shaders & Arcs**: Includes a custom GLSL Fresnel atmospheric rim shader, procedural lat/lon graticule, tilted orbital rings, quadratic Bezier great-circle arcs colored by channel state, and animated photon spheres along active superposed links.
- **Bundle Splitting (`vite.config.ts`)**: Splits `react`/`react-dom` and `three` into dedicated vendor chunks so app code stays compact (~83 kB raw, ~21 kB gzip) with zero Vite chunk warnings.
- **Resilient Live Sync (`src/lib/api.ts`)**: Auto-reconnecting WebSocket client (`/ws`) retries every 2 seconds if the server restarts.

---

## 6. Single-Origin Production Serving

When `web/dist/` exists, `server/app/main.py` automatically:
1. Mounts `web/dist/assets` at `/assets`.
2. Serves `web/dist/<file>` safely (verifying resolved paths stay inside `web/dist/` to prevent path traversal).
3. Falls back to `index.html` for SPA routes while returning explicit `404` for unknown `/api/*` and `/ws` paths.
