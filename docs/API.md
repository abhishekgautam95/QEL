# REST, ETSI GS QKD 014 & WebSocket API Reference

Base URL: `http://127.0.0.1:8000` (interactive OpenAPI UI at `/docs`).

## Multi-Tenant Workspace Isolation

Pass header `X-QEL-Workspace: <sandbox-id>` (or query `?workspace=<sandbox-id>`, `2–32` alphanumeric/`-`/`_` chars) on any REST request or `/ws?workspace=<sandbox-id>` WebSocket connection to operate inside an isolated SQLite + broadcast room sandbox. Omitting the header uses the `"default"` workspace.

---

## ETSI GS QKD 014 Key Delivery API

Standardized REST endpoints enabling enterprise routers, KMS clients, and applications to consume 256-bit quantum-distilled keys between Secure Application Entities (`sae-delhi`, `sae-zurich`, `sae-san-francisco`, `sae-tokyo`, or custom hubs).

### `GET /api/v1/keys/{slave_sae_id}/status?master_sae_id=sae-delhi`
Returns key pool metadata (`source_KME_ID`, `target_KME_ID`, `key_size: 256`, `stored_key_count`).

### `POST /api/v1/keys/{slave_sae_id}/enc_keys?master_sae_id=sae-delhi`
Draws `number` (`1–8`) unconsumed 256-bit base64 keys (automatically distilling fresh 64-qubit BB84 sessions over `transport_mode` when the pool is empty) and marks them consumed.

```bash
curl -X POST "http://127.0.0.1:8000/api/v1/keys/sae-zurich/enc_keys?master_sae_id=sae-delhi" \
  -H "Content-Type: application/json" \
  -d '{"number": 1, "size": 256, "transport_mode": "leo_satellite"}'
```

### `POST /api/v1/keys/{master_sae_id}/dec_keys?slave_sae_id=sae-zurich`
Retrieves matching 256-bit base64 decryption keys by `key_ID` for the authorized peer SAE (`403` if an unauthorized SAE requests another link's key).

---

## Post-Quantum Cryptography (WOTS+-SHA256)

### `POST /api/pqc/keygen`
Generates a fresh 67-chain Winternitz `WOTS+-SHA256` keypair (`secret_seed`, `pub_seed`, `public_key`).

### `POST /api/pqc/verify`
Verifies a 67-element `WOTS+-SHA256` signature array against `message` and `public_key`.

---

## Health, Snapshots & Reproducible Exports

- `GET /api/health` — Server status, version (`3.6.0`), PoW difficulty, and supported cryptographic standards.
- `GET /api/snapshot` — Full `LabSnapshot` including `workspace_id`, `nodes` (with `locked_balance`), `channels`, `blocks`, `bb84_sessions`, `chsh_runs`, `covenants`, `links` (fiber, repeater & LEO satellite metrics), `tokenomics`, `events`, and `metrics`.
- `GET /api/export` — Reproducible JSON audit + snapshot bundle (`qel-lab-report.json`).
- `GET /api/export/chsh.csv` & `GET /api/export/bb84.csv` — Empirical CSV telemetry exports.
- `POST /api/reset` — Resets the active workspace to genesis state.

---

## Quantum Channels & Atomic Escrow

### `POST /api/channels` — `201 Created`
Prepares an entangled transfer channel, atomically locks `amount` in sender `locked_balance`, optionally verifies a `WOTS+-SHA256` post-quantum signature (`pqc_public_key`, `pqc_message`, `pqc_signature`), and optionally consumes an endpoint-matched `qkd_session_id` to attach an `HMAC-SHA256` `qkd_auth_tag`.

- `transport_mode`: `"direct_fiber"` | `"repeater_mesh"` | `"leo_satellite"`
- Errors: `400` (insufficient available balance, mismatched BB84 hubs), `401` (invalid PQC signature), `404` (unknown hub/asset/session), `409` (replayed/consumed QKD key).

### `POST /api/channels/measure` — `200 OK`
Collapses a `superposed` channel using its stored link `depolarizing_p` (`"born"`, `"force_00"`, or `"force_11"`) and settles or unlocks sender escrow.

### `POST /api/channels/intercept` — `200 OK`
Simulates Eve disturbing an active channel, unlocking sender escrow and keeping assets anchored safely.

---

## BB84 QKD, CHSH Certifier, Covenants & Merkle Ledger

- `POST /api/bb84` — Runs a `16–128` pulse BB84 exchange over `direct_fiber`, `repeater_mesh`, or `leo_satellite` with optional `realistic_optics` and `eve_present`.
- `POST /api/chsh` — Runs empirical Horodecki CHSH Bell certification across `direct_fiber`, `repeater_mesh`, or `leo_satellite`.
- `POST /api/covenants` & `POST /api/covenants/resolve` — Creates bilateral-escrowed parametric Quantum Covenants and collapses them against oracle readings.
- `POST /api/blocks/mine`, `GET /api/chain/audit`, `GET /api/chain/proof/{tx_id}`, `POST /api/chain/tamper-test` — Mines pending leaves, audits chain hashes, generates binary Merkle proofs, and runs non-destructive `+9999 CHY` tamper detection.
- `GET /api/network/links`, `POST /api/nodes`, `DELETE /api/nodes/{node_id}` — Inspects pairwise link budgets and manages up to 12 global hubs.

---

## v3.5 Additions: Decoy-State BB84, Hybrid CatKDF & Corridor Benchmarks

### `POST /api/qkd/decoy-analysis` — `200 OK`
Weak + vacuum decoy-state BB84 secure key-rate estimator using GYS detector parameters (`μ` signal, `ν` weak decoy, optional `pns_attack` photon-number-splitting simulation). Returns `y1_lower`, `e1_upper`, `secure_bps_decoy` vs. no-decoy `secure_bps_gllp`, decoy ratio check, `pns_detected`, and a verdict string.

### `POST /api/v1/keys/{slave_sae_id}/hybrid_key` — `200 OK`
Draws a fresh 256-bit ETSI GS QKD 014 key and mixes it with a PQC KEM shared secret (`pqc_shared_secret_hex` if client-supplied, or a simulated 32-byte placeholder) via an HKDF-SHA256 CatKDF combiner inspired by ETSI TS 103 744. Returns `key_ID`, base64 `hybrid_key`, `combiner`, `qkd_component_fingerprint`, `pqc_component_source`, and `pqc_component_fingerprint`.

### `GET /api/benchmark/corridors` — `200 OK`
Pure-computation Monte-Carlo benchmark (`trials` 3–50, `shots_per_setting` 50–1000) running finite-shot CHSH certification and decoy-state BB84 across all hub pairs and transport modes (`direct_fiber`, `repeater_mesh`, `leo_satellite`). Returns per-corridor rows, recommended transport per corridor, and mode summaries.

---

## v3.6 Additions: QEL AI Copilot & Anomaly Triage

### `POST /api/ai/copilot` — `200 OK`
Telemetry-grounded QEL assistant. Uses Gemini (`generateContent`) when `GEMINI_API_KEY` is configured (model override via `QEL_GEMINI_MODEL`), and automatically falls back to a deterministic local analyzer when offline or unconfigured. Returns `answer`, `provider` (`"gemini"` | `"local-analyzer"`), `model`, and `suggested_actions`.

### `GET /api/ai/triage` — `200 OK`
Scans recent BB84/E91 sessions, CHSH runs, ETSI key buffers, and chain audit status, classifying findings into `intercept_resend`, `high_link_loss`, `chain_integrity`, or `low_key_buffer` with overall status (`"healthy"` | `"watch"` | `"alert"`) and remediation actions.
