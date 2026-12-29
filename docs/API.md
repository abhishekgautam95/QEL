# REST & WebSocket API Reference

Base URL: `http://127.0.0.1:8000` (interactive OpenAPI UI available at `/docs`).

---

## Health & State

### `GET /api/health`
Returns server status, version, and configured PoW difficulty.

```bash
curl http://127.0.0.1:8000/api/health
```

```json
{"status": "ok", "version": "3.0.0", "pow_difficulty": 2}
```

### `GET /api/snapshot`
Returns the full `LabSnapshot` (`nodes`, `assets`, `channels`, `blocks`, `pending_txs`, `bb84_sessions`, `chsh_runs`, `links`, `events`, `metrics`).

### `GET /api/export`
Downloads a complete, timestamped JSON lab report (`qel-lab-report.json`, schema `qel-lab-report/v1`) including the chain integrity audit and full snapshot.

### `GET /api/export/chsh.csv`
Downloads empirical CHSH Bell-inequality experiment history as CSV (`qel-chsh-runs.csv`).

### `GET /api/export/bb84.csv`
Downloads BB84 QKD session history (including `final_secret_bits` and `qber`) as CSV (`qel-bb84-sessions.csv`).

### `POST /api/reset`
Resets SQLite state back to genesis (4 core hubs, 3 anchored assets, empty Block #1) and broadcasts `reset` on `/ws`.

---

## Quantum Channels

### `POST /api/channels` — `201 Created`
Creates a tunable Bell-state transfer channel (primary `+amount` and conjugate `-amount` legs). Automatically computes link distance and Werner noise `p`.

```bash
curl -X POST http://127.0.0.1:8000/api/channels \
  -H "Content-Type: application/json" \
  -d '{
    "sender_id": "delhi",
    "recipient_id": "zurich",
    "amount": 50,
    "theta_deg": 90,
    "asset_id": null,
    "qkd_session_id": null,
    "use_repeaters": true,
    "auto_mine": true
  }'
```

Errors: `400` (same hub, invalid amount, insufficient balance, compromised QKD key), `404` (unknown hub/asset/QKD session).

### `POST /api/channels/measure` — `200 OK`
Collapses a `superposed` channel via Born rule (`"born"`) or deterministic basis (`"force_00"` | `"force_11"`).

```bash
curl -X POST http://127.0.0.1:8000/api/channels/measure \
  -H "Content-Type: application/json" \
  -d '{"channel_id": "<id>", "mode": "born"}'
```

Errors: `404` (not found), `409` (already collapsed).

### `POST /api/channels/intercept` — `200 OK`
Simulates Eve disturbing a channel or an in-flight asset transfer. Voids both legs and keeps any asset anchored at the sender.

```bash
curl -X POST http://127.0.0.1:8000/api/channels/intercept \
  -H "Content-Type: application/json" \
  -d '{"channel_id": "<id>", "attacker": "EVE_INTERCEPT_RESEND"}'
```

---

## BB84 QKD & CHSH Bell Lab

### `POST /api/bb84` — `201 Created`
Runs a BB84 key-exchange round (`num_qubits`: `16`–`64`, `eve_intercept_rate`: `0.0`–`1.0`).

```bash
curl -X POST http://127.0.0.1:8000/api/bb84 \
  -H "Content-Type: application/json" \
  -d '{
    "sender_id": "tokyo",
    "recipient_id": "san-francisco",
    "num_qubits": 48,
    "eve_present": true,
    "eve_intercept_rate": 1.0
  }'
```

### `POST /api/chsh` — `201 Created`
Runs an empirical Horodecki CHSH Bell-inequality test (`shots_per_setting`: `50`–`5000`, optional `manual_noise_p`: `0.0`–`0.95`).

```bash
curl -X POST http://127.0.0.1:8000/api/chsh \
  -H "Content-Type: application/json" \
  -d '{
    "sender_id": "delhi",
    "recipient_id": "san-francisco",
    "theta_deg": 90,
    "shots_per_setting": 600,
    "use_repeaters": true
  }'
```

---

## Ledger, Merkle Proofs & Audits

### `POST /api/blocks/mine` — `200 OK`
Mines all pending transactions into a new Merkle + SHA-256 PoW block. Returns `400` if mempool is empty.

### `GET /api/chain/audit` — `200 OK`
Verifies every block's index sequence, `previous_hash` chain link, recomputed `merkle_root`, `block_hash`, and PoW difficulty target.

### `GET /api/chain/proof/{tx_id}` — `200 OK`
Generates and verifies the binary Merkle inclusion proof for a mined transaction leg.

### `POST /api/chain/tamper-test?block_index=<optional>` — `200 OK`
Non-destructively mutates a cloned transaction amount (`+9999 Q`) in the specified (or latest) mined block and reports Merkle root / block hash divergence.

---

## Network Topology

### `GET /api/network/links` — `200 OK`
Returns pairwise great-circle distances (`distance_km`), direct vs repeater Werner noise (`p`), and max Bell $S$ across all active hubs.

### `POST /api/nodes` — `201 Created`
Adds a custom hub (max 12 hubs). Body: `city`, `operator`, `lat` (`-85..85`), `lon` (`-180..180`), optional `balance` (`1000.0`), `role`.

### `DELETE /api/nodes/{node_id}` — `200 OK`
Removes an unused custom hub. Core hubs (`delhi`, `zurich`, `san-francisco`, `tokyo`) and hubs anchoring assets or referenced by channel history cannot be removed (`400`).

---

## WebSocket Stream (`/ws`)

Connect to `ws://127.0.0.1:8000/ws`.

On connect, the server sends an initial payload:
```json
{"type": "snapshot", "snapshot": { "...": "LabSnapshot" }}
```

Subsequent events broadcast automatically to all connected clients with the updated `snapshot`:
- `channel_created`
- `channel_measured`
- `intercept`
- `block_mined`
- `bb84_completed`
- `chsh_completed`
- `tamper_test`
- `node_added`
- `node_removed`
- `reset`
