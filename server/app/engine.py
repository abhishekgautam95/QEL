from __future__ import annotations

import base64
import hashlib
import json
import secrets
import sqlite3
import time
from uuid import uuid4

from .benchmark import run_corridor_benchmark
from .crypto import (
    compute_block_hash,
    compute_leaf_hash,
    compute_merkle_root,
    compute_qkd_hmac,
    generate_merkle_proof,
    hybrid_combine_keys,
    pqc_keygen,
    pqc_sign,
    pqc_verify,
    verify_merkle_proof,
)
from .db import LabDB
from .models import (
    Bb84Session,
    BlockRecord,
    BlockValidatorAttestation,
    ChainAuditResponse,
    ChshResult,
    CorridorBenchmarkResponse,
    DecoyAnalysisResponse,
    EtsiKeyContainerResponse,
    EtsiKeyItem,
    EtsiStatusResponse,
    HubNode,
    HybridKeyResponse,
    LabMetrics,
    LabSnapshot,
    LedgerTx,
    LinkNoiseInfo,
    MeasurementMode,
    MerkleProofResponse,
    QuantumAsset,
    QuantumChannel,
    QuantumCovenant,
    StatevectorSnapshot,
    TamperSimulationResponse,
    TelemetryEvent,
    TokenomicsSnapshot,
    TransportMode,
    WeatherOracleResponse,
)
from .oracle import fetch_signed_weather_oracle
from .quantum import (
    analyze_decoy_state_bb84,
    compute_leo_satellite_link,
    distance_to_depolarizing_p,
    estimate_optical_link_metrics,
    find_repeater_path,
    haversine_km,
    measure_entangled_state,
    prepare_entangled_state,
    resolve_link_transport,
    run_chsh_experiment,
    simulate_bb84,
    simulate_e91_qkd,
)


class LabError(Exception):
    def __init__(self, message: str, status_code: int = 400) -> None:
        super().__init__(message)
        self.message = message
        self.status_code = status_code


CHY_SUPPLY_CAP = 1_000_000.0
CHY_BASE_WEAVE_REWARD = 50.0


def _normalize_sae_node_id(sae_id: str) -> str:
    cleaned = sae_id.strip().lower()
    for prefix in ("sae-", "kme-", "urn:etsi:qkd:sae:"):
        if cleaned.startswith(prefix):
            cleaned = cleaned[len(prefix) :]
    return cleaned


class QELLabEngine:
    def __init__(
        self,
        db: LabDB,
        pow_difficulty: int = 2,
        workspace_id: str = "default",
    ) -> None:
        self.db = db
        self.pow_difficulty = pow_difficulty
        self.workspace_id = workspace_id
        self._target = "0" * pow_difficulty

    def _to_channel(self, row, mined_block_index: int | None) -> QuantumChannel:
        keys = row.keys()
        sv = json.loads(row["statevector_json"])
        route_raw = row["route_json"] if "route_json" in keys and row["route_json"] else "[]"
        route = json.loads(route_raw) or [row["sender_id"], row["recipient_id"]]
        return QuantumChannel(
            channel_id=row["channel_id"],
            sender_id=row["sender_id"],
            recipient_id=row["recipient_id"],
            amount=row["amount"],
            asset_id=row["asset_id"],
            qkd_session_id=row["qkd_session_id"],
            qkd_auth_tag=row["qkd_auth_tag"] if "qkd_auth_tag" in keys else None,
            pqc_sig_verified=bool(row["pqc_sig_verified"]) if "pqc_sig_verified" in keys else False,
            pqc_public_key=row["pqc_public_key"] if "pqc_public_key" in keys else None,
            transport_mode=(row["transport_mode"] if "transport_mode" in keys and row["transport_mode"] else "direct_fiber"),
            depolarizing_p=float(row["depolarizing_p"]) if "depolarizing_p" in keys else 0.0,
            route=route,
            theta_deg=row["theta_deg"],
            statevector=StatevectorSnapshot(**sv),
            state=row["state"],
            measurement_outcome=row["measurement_outcome"],
            measurement_roll=row["measurement_roll"],
            mined_block_index=mined_block_index,
            created_at=row["created_at"],
            collapsed_at=row["collapsed_at"],
        )

    def _to_bb84(self, row) -> Bb84Session:
        keys = row.keys()
        return Bb84Session(
            session_id=row["session_id"],
            protocol=(row["protocol"] if "protocol" in keys and row["protocol"] else "BB84"),
            sender_id=row["sender_id"],
            recipient_id=row["recipient_id"],
            transport_mode=(row["transport_mode"] if "transport_mode" in keys and row["transport_mode"] else "direct_fiber"),
            distance_km=float(row["distance_km"]) if "distance_km" in keys else 0.0,
            link_loss_db=float(row["link_loss_db"]) if "link_loss_db" in keys else 0.0,
            realistic_optics=bool(row["realistic_optics"]) if "realistic_optics" in keys else False,
            num_qubits=row["num_qubits"],
            eve_present=bool(row["eve_present"]),
            eve_intercept_rate=row["eve_intercept_rate"],
            eve_intercepts=row["eve_intercepts"],
            sifted_length=row["sifted_length"],
            mismatches=row["mismatches"],
            qber=row["qber"],
            chsh_s=(float(row["chsh_s"]) if "chsh_s" in keys and row["chsh_s"] is not None else None),
            holevo_chi=(float(row["holevo_chi"]) if "holevo_chi" in keys and row["holevo_chi"] is not None else None),
            di_key_rate=(float(row["di_key_rate"]) if "di_key_rate" in keys and row["di_key_rate"] is not None else None),
            threshold=row["threshold"],
            status=row["status"],
            key_fingerprint=row["key_fingerprint"],
            sifted_key_preview=row["sifted_key_preview"],
            final_secret_bits=int(row["final_secret_bits"]) if "final_secret_bits" in keys else 0,
            consumed=bool(row["consumed"]) if "consumed" in keys else False,
            consumed_channel_id=row["consumed_channel_id"] if "consumed_channel_id" in keys else None,
            created_at=row["created_at"],
            pulses=json.loads(row["pulses_json"]),
        )

    @staticmethod
    def _parse_quorum_attestations(raw_json: str | None) -> list[BlockValidatorAttestation]:
        if not raw_json:
            return []
        items = json.loads(raw_json)
        out: list[BlockValidatorAttestation] = []
        for item in items:
            sig = item.get("signature", [])
            preview = f"{sig[0][:10]}…{sig[-1][:10]}" if sig else item.get("signature_preview", "")
            out.append(
                BlockValidatorAttestation(
                    validator_id=item["validator_id"],
                    city=item["city"],
                    public_key=item["public_key"],
                    signature_preview=preview,
                )
            )
        return out

    def _channel_block(self, conn, channel_id: str) -> int | None:
        row = conn.execute(
            "SELECT MIN(block_index) AS idx FROM txs WHERE channel_id = ? AND block_index IS NOT NULL",
            (channel_id,),
        ).fetchone()
        return int(row["idx"]) if row and row["idx"] is not None else None

    @staticmethod
    def _effective_transport(
        use_repeaters: bool,
        transport_mode: TransportMode | None,
    ) -> TransportMode:
        if transport_mode is not None:
            return transport_mode
        return "repeater_mesh" if use_repeaters else "direct_fiber"

    def create_channel(
        self,
        sender_id: str,
        recipient_id: str,
        amount: float,
        theta_deg: float = 60.0,
        asset_id: str | None = None,
        qkd_session_id: str | None = None,
        use_repeaters: bool = False,
        transport_mode: TransportMode | None = None,
        auto_mine: bool = True,
        pqc_public_key: str | None = None,
        pqc_message: str | None = None,
        pqc_signature: list[str] | None = None,
    ) -> tuple[QuantumChannel, BlockRecord | None]:
        if sender_id == recipient_id:
            raise LabError("Sender and recipient must be different quantum hubs.")
        if amount <= 0:
            raise LabError("Amount must be positive.")

        amount = round(float(amount), 4)
        mode = self._effective_transport(use_repeaters, transport_mode)

        # Optional Post-Quantum WOTS+-SHA256 transfer signature verification
        pqc_verified = False
        if any(x is not None for x in (pqc_public_key, pqc_message, pqc_signature)):
            if not (pqc_public_key and pqc_message and pqc_signature):
                raise LabError(
                    "Incomplete Post-Quantum signature bundle (require public_key, message, and signature).",
                    status_code=401,
                )
            expected_prefix = f"QEL-TRANSFER:{sender_id}:{recipient_id}:{amount:.4f}:"
            if not pqc_message.startswith(expected_prefix):
                raise LabError(
                    "PQC signed intent payload does not match channel sender, recipient, or amount.",
                    status_code=401,
                )
            if not pqc_verify(pqc_message, pqc_signature, pqc_public_key):
                raise LabError(
                    "Invalid Post-Quantum WOTS+-SHA256 authorization signature.",
                    status_code=401,
                )
            pqc_verified = True

        with self.db.lock():
            conn = self.db.conn
            sender = conn.execute("SELECT * FROM nodes WHERE id = ?", (sender_id,)).fetchone()
            recipient = conn.execute("SELECT * FROM nodes WHERE id = ?", (recipient_id,)).fetchone()
            if not sender or not recipient:
                raise LabError("Unknown quantum hub node.", status_code=404)

            locked = float(sender["locked_balance"]) if "locked_balance" in sender.keys() else 0.0
            available = round(float(sender["balance"]) - locked, 4)
            if available < amount:
                raise LabError(
                    f"{sender['city']} has insufficient available balance "
                    f"({available:.2f} available after {locked:.2f} escrowed < {amount:.2f} CHY)."
                )

            all_nodes = [dict(r) for r in conn.execute("SELECT * FROM nodes ORDER BY id ASC").fetchall()]
            link_res = resolve_link_transport(all_nodes, sender_id, recipient_id, mode)
            dist_km = float(link_res["distance_km"])
            noise_p = float(link_res["depolarizing_p"])
            route = list(link_res["route"])
            sv = prepare_entangled_state(theta_deg, depolarizing_p=noise_p)

            asset = None
            if asset_id:
                asset = conn.execute("SELECT * FROM assets WHERE id = ?", (asset_id,)).fetchone()
                if not asset:
                    raise LabError(f"Asset '{asset_id}' not found.", status_code=404)
                if asset["owner_node_id"] != sender_id:
                    raise LabError(f"{asset['name']} is anchored at {asset['owner_node_id']}, not {sender_id}.")
                if asset["status"] == "superposed":
                    raise LabError(f"{asset['name']} is already in an unobserved superposition.")

            qkd = None
            if qkd_session_id:
                qkd = conn.execute("SELECT * FROM bb84_sessions WHERE session_id = ?", (qkd_session_id,)).fetchone()
                if not qkd:
                    raise LabError("Referenced BB84 session not found.", status_code=404)
                if qkd["status"] != "secure":
                    raise LabError("Cannot attach a compromised BB84 session key.")
                if {qkd["sender_id"], qkd["recipient_id"]} != {sender_id, recipient_id}:
                    raise LabError(
                        "BB84 session endpoints do not match this channel's sender and recipient hubs."
                    )
                if "consumed" in qkd.keys() and bool(qkd["consumed"]):
                    raise LabError(
                        "BB84 session key has already been consumed (strict one-time key policy).",
                        status_code=409,
                    )

            now = round(time.time(), 6)
            channel_id = uuid4().hex
            primary_id = uuid4().hex
            conjugate_id = uuid4().hex

            primary_payload = {
                "id": primary_id,
                "channel_id": channel_id,
                "sender_id": sender_id,
                "recipient_id": recipient_id,
                "amount": amount,
                "leg": "primary",
                "theta_deg": round(sv.theta_deg, 2),
            }
            conjugate_payload = {
                "id": conjugate_id,
                "channel_id": channel_id,
                "sender_id": recipient_id,
                "recipient_id": sender_id,
                "amount": -amount,
                "leg": "conjugate",
                "theta_deg": round(sv.theta_deg, 2),
            }
            primary_leaf = compute_leaf_hash(primary_payload)
            conjugate_leaf = compute_leaf_hash(conjugate_payload)

            qkd_auth_tag = None
            if qkd is not None:
                km_hex = (
                    qkd["key_material_hex"]
                    if ("key_material_hex" in qkd.keys() and qkd["key_material_hex"])
                    else hashlib.sha256((qkd["key_fingerprint"] or channel_id).encode("utf-8")).hexdigest()
                )
                qkd_auth_tag = compute_qkd_hmac(km_hex, primary_payload)
                conn.execute(
                    "UPDATE bb84_sessions SET consumed = 1, consumed_channel_id = ? WHERE session_id = ?",
                    (channel_id, qkd_session_id),
                )

            # Atomic escrow lock on sender hub while channel remains in superposition
            conn.execute(
                "UPDATE nodes SET locked_balance = ROUND(locked_balance + ?, 4) WHERE id = ?",
                (amount, sender_id),
            )

            conn.execute(
                """
                INSERT INTO channels (
                    channel_id, sender_id, recipient_id, amount, asset_id, qkd_session_id,
                    qkd_auth_tag, pqc_sig_verified, pqc_public_key, transport_mode,
                    depolarizing_p, route_json, theta_deg, statevector_json, state,
                    measurement_outcome, measurement_roll, created_at, collapsed_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'superposed', NULL, NULL, ?, NULL)
                """,
                (
                    channel_id,
                    sender_id,
                    recipient_id,
                    amount,
                    asset_id,
                    qkd_session_id,
                    qkd_auth_tag,
                    1 if pqc_verified else 0,
                    pqc_public_key if pqc_verified else None,
                    mode,
                    noise_p,
                    json.dumps(route),
                    sv.theta_deg,
                    json.dumps(sv.as_dict()),
                    now,
                ),
            )
            conn.executemany(
                """
                INSERT INTO txs (
                    id, channel_id, block_index, sender_id, recipient_id,
                    amount, leg, leaf_hash, state, created_at
                ) VALUES (?, ?, NULL, ?, ?, ?, ?, ?, 'superposed', ?)
                """,
                [
                    (primary_id, channel_id, sender_id, recipient_id, amount, "primary", primary_leaf, now),
                    (conjugate_id, channel_id, recipient_id, sender_id, -amount, "conjugate", conjugate_leaf, now),
                ],
            )
            if asset:
                conn.execute(
                    "UPDATE assets SET status = 'superposed', active_channel_id = ? WHERE id = ?",
                    (channel_id, asset_id),
                )

            badges: list[str] = [mode.replace("_", " ")]
            if qkd_auth_tag:
                badges.append(f"QKD-HMAC:{qkd_auth_tag[:8]}")
            if pqc_verified:
                badges.append("WOTS+-PQC")
            asset_note = f" + {asset['name']}" if asset else ""
            self.db.log_event(
                "quantum",
                "entangle",
                f"Prepared |ψ({sv.theta_deg:.0f}°)⟩ on channel {channel_id[:8]} ({', '.join(badges)}): "
                f"{sender['city']} → {recipient['city']} ({dist_km:.0f} km, p={noise_p:.2f}, "
                f"{amount:.0f} CHY escrowed{asset_note}, P(|00⟩)={sv.prob_00 * 100:.1f}%, CHSH S={sv.chsh_s:.3f}).",
                channel_id,
                now,
            )
            conn.commit()

            mined_block = self.mine_block() if auto_mine else None
            row = conn.execute("SELECT * FROM channels WHERE channel_id = ?", (channel_id,)).fetchone()
            return self._to_channel(row, self._channel_block(conn, channel_id)), mined_block

    def mine_block(self) -> BlockRecord:
        with self.db.lock():
            conn = self.db.conn
            pending = conn.execute(
                "SELECT * FROM txs WHERE block_index IS NULL ORDER BY created_at ASC, id ASC"
            ).fetchall()
            if not pending:
                raise LabError("No pending transactions to mine.")

            last = conn.execute("SELECT * FROM blocks ORDER BY idx DESC LIMIT 1").fetchone()
            idx = int(last["idx"]) + 1
            prev_hash = last["block_hash"]
            ts = round(time.time(), 6)
            leaves = [r["leaf_hash"] for r in pending]
            merkle_root = compute_merkle_root(leaves)

            nonce = 0
            while True:
                b_hash = compute_block_hash(idx, ts, prev_hash, merkle_root, nonce)
                if b_hash.startswith(self._target):
                    break
                nonce += 1

            # Post-Quantum BFT Quorum Attestation: >= 2/3+1 Weaver validators sign block header via WOTS+-SHA256
            val_rows = conn.execute("SELECT id, city FROM nodes ORDER BY id ASC LIMIT 4").fetchall()
            quorum_count = min(len(val_rows), (2 * len(val_rows)) // 3 + 1)
            bft_msg = f"QEL-BFT-BLOCK:{idx}:{merkle_root}:{b_hash}"
            quorum_records: list[dict] = []
            for v in val_rows[:quorum_count]:
                kp = pqc_keygen()
                sig = pqc_sign(bft_msg, kp["secret_seed"], kp["pub_seed"])
                quorum_records.append(
                    {
                        "validator_id": v["id"],
                        "city": v["city"],
                        "public_key": kp["public_key"],
                        "message": bft_msg,
                        "signature": sig,
                    }
                )
            quorum_json = json.dumps(quorum_records)

            conn.execute(
                "INSERT INTO blocks (idx, timestamp, nonce, previous_hash, merkle_root, block_hash, pqc_quorum_json) VALUES (?, ?, ?, ?, ?, ?, ?)",
                (idx, ts, nonce, prev_hash, merkle_root, b_hash, quorum_json),
            )
            conn.execute("UPDATE txs SET block_index = ? WHERE block_index IS NULL", (idx,))

            circ_row = conn.execute("SELECT SUM(balance) AS total FROM nodes").fetchone()
            circ = float(circ_row["total"] or 0.0)
            remaining_ratio = max(0.0, 1.0 - circ / CHY_SUPPLY_CAP)
            reward = round(CHY_BASE_WEAVE_REWARD * remaining_ratio, 4)
            if reward > 0:
                primary_row = next((r for r in pending if r["leg"] == "primary"), pending[0])
                weaver_id = primary_row["sender_id"]
                conn.execute(
                    "UPDATE nodes SET balance = ROUND(balance + ?, 4) WHERE id = ?",
                    (reward, weaver_id),
                )
                prev_rw_row = conn.execute("SELECT value FROM meta WHERE key = 'woven_rewards_chy'").fetchone()
                prev_rw = float(prev_rw_row["value"]) if prev_rw_row else 0.0
                conn.execute(
                    "INSERT INTO meta (key, value) VALUES ('woven_rewards_chy', ?) "
                    "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                    (str(round(prev_rw + reward, 4)),),
                )

            self.db.log_event(
                "success",
                "pow",
                f"Wove Block #{idx} (WOTS+-BFT quorum={len(quorum_records)}/{len(val_rows)}, nonce={nonce}, reward={reward:.2f} CHY, merkle={merkle_root[:10]}…).",
                None,
                ts,
            )
            conn.commit()

            rows = conn.execute(
                "SELECT * FROM txs WHERE block_index = ? ORDER BY created_at ASC, id ASC",
                (idx,),
            ).fetchall()
            return BlockRecord(
                index=idx,
                timestamp=ts,
                nonce=nonce,
                previous_hash=prev_hash,
                merkle_root=merkle_root,
                block_hash=b_hash,
                pqc_quorum=self._parse_quorum_attestations(quorum_json),
                transactions=[LedgerTx(**dict(r)) for r in rows],
            )

    def measure_channel(
        self,
        channel_id: str,
        mode: MeasurementMode = "born",
    ) -> QuantumChannel:
        with self.db.lock():
            conn = self.db.conn
            ch = conn.execute("SELECT * FROM channels WHERE channel_id = ?", (channel_id,)).fetchone()
            if not ch:
                raise LabError("Quantum channel not found.", status_code=404)
            if ch["state"] != "superposed":
                raise LabError("Channel wavefunction has already collapsed.", status_code=409)

            noise_p = float(ch["depolarizing_p"]) if "depolarizing_p" in ch.keys() else 0.0
            outcome, roll, sv = measure_entangled_state(ch["theta_deg"], mode, depolarizing_p=noise_p)
            sender = conn.execute("SELECT * FROM nodes WHERE id = ?", (ch["sender_id"],)).fetchone()
            recipient = conn.execute("SELECT * FROM nodes WHERE id = ?", (ch["recipient_id"],)).fetchone()
            now = round(time.time(), 6)

            # Release sender escrow lock
            conn.execute(
                "UPDATE nodes SET locked_balance = MAX(0.0, ROUND(locked_balance - ?, 4)) WHERE id = ?",
                (ch["amount"], ch["sender_id"]),
            )

            confirm = outcome == "00"
            insufficient = confirm and sender["balance"] < ch["amount"]
            if insufficient:
                confirm = False
                outcome = "11"

            p_norm = sv.prob_00 / max(1e-9, sv.prob_00 + sv.prob_11)
            if confirm:
                new_state = "confirmed"
                conn.execute(
                    "UPDATE nodes SET balance = ROUND(balance - ?, 4) WHERE id = ?",
                    (ch["amount"], ch["sender_id"]),
                )
                conn.execute(
                    "UPDATE nodes SET balance = ROUND(balance + ?, 4) WHERE id = ?",
                    (ch["amount"], ch["recipient_id"]),
                )
                conn.execute(
                    "UPDATE txs SET state = 'settled' WHERE channel_id = ? AND leg = 'primary'",
                    (channel_id,),
                )
                conn.execute(
                    "UPDATE txs SET state = 'void' WHERE channel_id = ? AND leg = 'conjugate'",
                    (channel_id,),
                )
                if ch["asset_id"]:
                    conn.execute(
                        "UPDATE assets SET owner_node_id = ?, status = 'anchored', active_channel_id = NULL WHERE id = ?",
                        (ch["recipient_id"], ch["asset_id"]),
                    )
                detail = f"roll={roll:.3f} < P(|00⟩)={p_norm:.3f} (p={noise_p:.2f})" if roll is not None else "forced |00⟩"
                self.db.log_event(
                    "success",
                    "measure",
                    f"Channel {channel_id[:8]} collapsed to |00⟩ ({detail}) → SETTLED "
                    f"{ch['amount']:.0f} CHY from {sender['city']} to {recipient['city']}.",
                    channel_id,
                    now,
                )
            else:
                new_state = "voided"
                conn.execute("UPDATE txs SET state = 'void' WHERE channel_id = ?", (channel_id,))
                if ch["asset_id"]:
                    conn.execute(
                        "UPDATE assets SET status = 'anchored', active_channel_id = NULL WHERE id = ?",
                        (ch["asset_id"],),
                    )
                reason = (
                    "insufficient sender balance"
                    if insufficient
                    else (f"roll={roll:.3f} ≥ P(|00⟩)={p_norm:.3f} (p={noise_p:.2f})" if roll is not None else "forced |11⟩")
                )
                self.db.log_event(
                    "warn",
                    "measure",
                    f"Channel {channel_id[:8]} collapsed to |11⟩ ({reason}) → VOIDED; "
                    f"escrow unlocked at {sender['city']}.",
                    channel_id,
                    now,
                )

            conn.execute(
                """
                UPDATE channels
                SET state = ?, measurement_outcome = ?, measurement_roll = ?, collapsed_at = ?
                WHERE channel_id = ?
                """,
                (new_state, outcome, roll, now, channel_id),
            )
            conn.commit()
            updated = conn.execute("SELECT * FROM channels WHERE channel_id = ?", (channel_id,)).fetchone()
            return self._to_channel(updated, self._channel_block(conn, channel_id))

    def intercept(
        self,
        channel_id: str | None = None,
        asset_id: str | None = None,
        sender_id: str | None = None,
        recipient_id: str | None = None,
        attacker: str = "EVE_INTERCEPT_RESEND",
    ) -> tuple[str, QuantumChannel | None]:
        with self.db.lock():
            conn = self.db.conn
            now = round(time.time(), 6)

            if channel_id:
                ch = conn.execute("SELECT * FROM channels WHERE channel_id = ?", (channel_id,)).fetchone()
                if not ch:
                    raise LabError("Target channel not found.", status_code=404)
                if ch["state"] != "superposed":
                    raise LabError("Channel already collapsed; nothing to intercept.", status_code=409)
                conn.execute(
                    "UPDATE nodes SET locked_balance = MAX(0.0, ROUND(locked_balance - ?, 4)) WHERE id = ?",
                    (ch["amount"], ch["sender_id"]),
                )
                conn.execute(
                    "UPDATE channels SET state = 'intercepted', measurement_outcome = 'eve', collapsed_at = ? WHERE channel_id = ?",
                    (now, channel_id),
                )
                conn.execute("UPDATE txs SET state = 'void' WHERE channel_id = ?", (channel_id,))
                if ch["asset_id"]:
                    conn.execute(
                        "UPDATE assets SET status = 'anchored', active_channel_id = NULL WHERE id = ?",
                        (ch["asset_id"],),
                    )
                msg = (
                    f"[EVE DETECTED] {attacker} disturbed superposed channel {channel_id[:8]}. "
                    f"Coherence lost; escrow unlocked, both legs voided, and asset anchored safely."
                )
                self.db.log_event("critical", "security", msg, channel_id, now)
                conn.commit()
                row = conn.execute("SELECT * FROM channels WHERE channel_id = ?", (channel_id,)).fetchone()
                return msg, self._to_channel(row, self._channel_block(conn, channel_id))

            target = "quantum channel"
            if asset_id:
                asset = conn.execute("SELECT * FROM assets WHERE id = ?", (asset_id,)).fetchone()
                if asset:
                    target = f"{asset['name']} transfer"
            elif sender_id and recipient_id:
                target = f"{sender_id} → {recipient_id} transfer"
            msg = f"[EVE DETECTED] {attacker} attempted unauthorized measurement on {target}. Aborted."
            self.db.log_event("critical", "security", msg, None, now)
            conn.commit()
            return msg, None

    def run_bb84(
        self,
        sender_id: str,
        recipient_id: str,
        num_qubits: int = 32,
        eve_present: bool = False,
        eve_intercept_rate: float = 1.0,
        transport_mode: TransportMode = "direct_fiber",
        realistic_optics: bool = False,
    ) -> Bb84Session:
        if sender_id == recipient_id:
            raise LabError("Select two distinct hubs for BB84 key exchange.")
        with self.db.lock():
            conn = self.db.conn
            sender = conn.execute("SELECT * FROM nodes WHERE id = ?", (sender_id,)).fetchone()
            recipient = conn.execute("SELECT * FROM nodes WHERE id = ?", (recipient_id,)).fetchone()
            if not sender or not recipient:
                raise LabError("Unknown quantum hub node.", status_code=404)

            all_nodes = [dict(r) for r in conn.execute("SELECT * FROM nodes ORDER BY id ASC").fetchall()]
            link_res = resolve_link_transport(all_nodes, sender_id, recipient_id, transport_mode)
            hops = max(1, len(link_res["route"]) - 1)
            opt = estimate_optical_link_metrics(link_res["distance_km"], transport_mode, hops)
            chan_err = opt["expected_optical_qber"] if realistic_optics else 0.0

            result = simulate_bb84(
                num_qubits=num_qubits,
                eve_present=eve_present,
                eve_intercept_rate=eve_intercept_rate,
                channel_error_rate=chan_err,
            )
            session_id = uuid4().hex
            now = round(time.time(), 6)
            conn.execute(
                """
                INSERT INTO bb84_sessions (
                    session_id, sender_id, recipient_id, transport_mode, distance_km,
                    link_loss_db, realistic_optics, num_qubits, eve_present,
                    eve_intercept_rate, eve_intercepts, sifted_length, mismatches,
                    qber, threshold, status, key_fingerprint, key_material_hex,
                    sifted_key_preview, final_secret_bits, consumed, consumed_channel_id,
                    pulses_json, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0, NULL, ?, ?)
                """,
                (
                    session_id,
                    sender_id,
                    recipient_id,
                    transport_mode,
                    link_res["distance_km"],
                    opt["link_loss_db"],
                    1 if realistic_optics else 0,
                    result["num_qubits"],
                    1 if result["eve_present"] else 0,
                    result["eve_intercept_rate"],
                    result["eve_intercepts"],
                    result["sifted_length"],
                    result["mismatches"],
                    result["qber"],
                    result["threshold"],
                    result["status"],
                    result["key_fingerprint"],
                    result["key_material_hex"],
                    result["sifted_key_preview"],
                    result["final_secret_bits"],
                    json.dumps(result["pulses"]),
                    now,
                ),
            )
            level = "success" if result["status"] == "secure" else "critical"
            self.db.log_event(
                level,
                "bb84",
                f"BB84 {sender['city']} ↔ {recipient['city']} ({transport_mode.replace('_', ' ')}, "
                f"{link_res['distance_km']:.0f} km, {opt['link_loss_db']:.1f} dB, {result['num_qubits']}q, "
                f"Eve={'ON' if eve_present else 'OFF'}): sifted={result['sifted_length']}, "
                f"QBER={result['qber'] * 100:.1f}% → {result['status'].upper()}.",
                session_id,
                now,
            )
            conn.commit()
            row = conn.execute("SELECT * FROM bb84_sessions WHERE session_id = ?", (session_id,)).fetchone()
            return self._to_bb84(row)

    def run_e91(
        self,
        sender_id: str,
        recipient_id: str,
        num_pairs: int = 240,
        eve_present: bool = False,
        eve_intercept_rate: float = 1.0,
        transport_mode: TransportMode = "leo_satellite",
    ) -> Bb84Session:
        """Execute E91 Device-Independent Entanglement QKD & store certified key in pool."""
        if sender_id == recipient_id:
            raise LabError("Select two distinct hubs for E91 entanglement QKD.")
        with self.db.lock():
            conn = self.db.conn
            sender = conn.execute("SELECT * FROM nodes WHERE id = ?", (sender_id,)).fetchone()
            recipient = conn.execute("SELECT * FROM nodes WHERE id = ?", (recipient_id,)).fetchone()
            if not sender or not recipient:
                raise LabError("Unknown quantum hub node.", status_code=404)

            all_nodes = [dict(r) for r in conn.execute("SELECT * FROM nodes ORDER BY id ASC").fetchall()]
            link_res = resolve_link_transport(all_nodes, sender_id, recipient_id, transport_mode)
            hops = max(1, len(link_res["route"]) - 1)
            opt = estimate_optical_link_metrics(link_res["distance_km"], transport_mode, hops)

            result = simulate_e91_qkd(
                num_pairs=num_pairs,
                depolarizing_p=float(link_res["depolarizing_p"]),
                eve_present=eve_present,
                eve_intercept_rate=eve_intercept_rate,
            )
            session_id = uuid4().hex
            now = round(time.time(), 6)
            conn.execute(
                """
                INSERT INTO bb84_sessions (
                    session_id, protocol, sender_id, recipient_id, transport_mode,
                    distance_km, link_loss_db, realistic_optics, num_qubits, eve_present,
                    eve_intercept_rate, eve_intercepts, sifted_length, mismatches,
                    qber, chsh_s, holevo_chi, di_key_rate, threshold, status,
                    key_fingerprint, key_material_hex, sifted_key_preview,
                    final_secret_bits, consumed, consumed_channel_id, pulses_json, created_at
                ) VALUES (?, 'E91', ?, ?, ?, ?, ?, 1, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0, NULL, ?, ?)
                """,
                (
                    session_id,
                    sender_id,
                    recipient_id,
                    transport_mode,
                    link_res["distance_km"],
                    opt["link_loss_db"],
                    result["num_qubits"],
                    1 if result["eve_present"] else 0,
                    result["eve_intercept_rate"],
                    result["eve_intercepts"],
                    result["sifted_length"],
                    result["mismatches"],
                    result["qber"],
                    result["chsh_s"],
                    result["holevo_chi"],
                    result["di_key_rate"],
                    result["threshold"],
                    result["status"],
                    result["key_fingerprint"],
                    result["key_material_hex"],
                    result["sifted_key_preview"],
                    result["final_secret_bits"],
                    json.dumps(result["pulses"]),
                    now,
                ),
            )
            level = "success" if result["status"] == "secure" else "critical"
            self.db.log_event(
                level,
                "e91-qkd",
                f"E91 DI-QKD {sender['city']} ↔ {recipient['city']} ({transport_mode.replace('_', ' ')}, "
                f"S={result['chsh_s']:.3f}, χ={result['holevo_chi']:.3f}, QBER={result['qber'] * 100:.1f}%): "
                f"{result['status'].upper()} ({result['final_secret_bits']} DI bits).",
                session_id,
                now,
            )
            conn.commit()
            row = conn.execute("SELECT * FROM bb84_sessions WHERE session_id = ?", (session_id,)).fetchone()
            return self._to_bb84(row)

    def get_weather_oracle(self, node_id: str, allow_network: bool = True) -> WeatherOracleResponse:
        with self.db.lock():
            conn = self.db.conn
            node = conn.execute("SELECT * FROM nodes WHERE id = ?", (node_id,)).fetchone()
            if not node:
                raise LabError("Unknown Weaver hub for weather oracle.", status_code=404)
            data = fetch_signed_weather_oracle(
                node_id=node["id"],
                city=node["city"],
                lat=float(node["lat"]),
                lon=float(node["lon"]),
                allow_network=allow_network,
            )
            self.db.log_event(
                "info",
                "oracle",
                f"PQC-Signed Weather Oracle ({data['source']}): {node['city']} 30d rainfall = "
                f"{data['rainfall_30d_mm']} mm [WOTS+-VERIFIED].",
                node_id,
            )
            conn.commit()
            return WeatherOracleResponse(**data)

    # -----------------------------------------------------------------------
    # ETSI GS QKD 014 Standard Key Delivery Interface
    # -----------------------------------------------------------------------

    def _resolve_sae_pair(self, conn, master_sae_id: str, slave_sae_id: str) -> tuple[sqlite3.Row, sqlite3.Row]:
        m_id = _normalize_sae_node_id(master_sae_id)
        s_id = _normalize_sae_node_id(slave_sae_id)
        if m_id == s_id:
            raise LabError("Master SAE and Slave SAE must map to distinct quantum hubs.")
        m_node = conn.execute("SELECT * FROM nodes WHERE id = ?", (m_id,)).fetchone()
        s_node = conn.execute("SELECT * FROM nodes WHERE id = ?", (s_id,)).fetchone()
        if not m_node or not s_node:
            raise LabError(f"Unknown SAE hub mapping ('{m_id}' ↔ '{s_id}').", status_code=404)
        return m_node, s_node

    def etsi_status(self, master_sae_id: str, slave_sae_id: str) -> EtsiStatusResponse:
        with self.db.lock():
            conn = self.db.conn
            m_node, s_node = self._resolve_sae_pair(conn, master_sae_id, slave_sae_id)
            row = conn.execute(
                """
                SELECT COUNT(*) AS cnt FROM bb84_sessions
                WHERE status = 'secure' AND consumed = 0
                  AND ((sender_id = ? AND recipient_id = ?) OR (sender_id = ? AND recipient_id = ?))
                """,
                (m_node["id"], s_node["id"], s_node["id"], m_node["id"]),
            ).fetchone()
            return EtsiStatusResponse(
                source_KME_ID=f"kme-{m_node['id']}",
                target_KME_ID=f"kme-{s_node['id']}",
                master_SAE_ID=f"sae-{m_node['id']}",
                slave_SAE_ID=f"sae-{s_node['id']}",
                stored_key_count=int(row["cnt"] or 0),
            )

    def etsi_enc_keys(
        self,
        master_sae_id: str,
        slave_sae_id: str,
        number: int = 1,
        transport_mode: TransportMode = "leo_satellite",
    ) -> EtsiKeyContainerResponse:
        count = max(1, min(8, int(number)))
        with self.db.lock():
            conn = self.db.conn
            m_node, s_node = self._resolve_sae_pair(conn, master_sae_id, slave_sae_id)

            avail = list(
                conn.execute(
                    """
                    SELECT * FROM bb84_sessions
                    WHERE status = 'secure' AND consumed = 0
                      AND ((sender_id = ? AND recipient_id = ?) OR (sender_id = ? AND recipient_id = ?))
                    ORDER BY created_at ASC LIMIT ?
                    """,
                    (m_node["id"], s_node["id"], s_node["id"], m_node["id"], count),
                ).fetchall()
            )

            # Auto-distill fresh 64-qubit BB84 sessions on demand when buffer has < count keys
            while len(avail) < count:
                self.run_bb84(
                    sender_id=m_node["id"],
                    recipient_id=s_node["id"],
                    num_qubits=64,
                    eve_present=False,
                    transport_mode=transport_mode,
                    realistic_optics=True,
                )
                avail = list(
                    conn.execute(
                        """
                        SELECT * FROM bb84_sessions
                        WHERE status = 'secure' AND consumed = 0
                          AND ((sender_id = ? AND recipient_id = ?) OR (sender_id = ? AND recipient_id = ?))
                        ORDER BY created_at ASC LIMIT ?
                        """,
                        (m_node["id"], s_node["id"], s_node["id"], m_node["id"], count),
                    ).fetchall()
                )

            items: list[EtsiKeyItem] = []
            for s_row in avail[:count]:
                km_hex = (
                    s_row["key_material_hex"]
                    if ("key_material_hex" in s_row.keys() and s_row["key_material_hex"])
                    else hashlib.sha256((s_row["key_fingerprint"] or s_row["session_id"]).encode("utf-8")).hexdigest()
                )
                b64_key = base64.b64encode(bytes.fromhex(km_hex)).decode("ascii")
                conn.execute(
                    "UPDATE bb84_sessions SET consumed = 1, consumed_channel_id = 'etsi-qkd-014' WHERE session_id = ?",
                    (s_row["session_id"],),
                )
                items.append(EtsiKeyItem(key_ID=s_row["session_id"], key=b64_key))

            self.db.log_event(
                "success",
                "etsi-qkd",
                f"ETSI GS QKD 014 delivered {len(items)}×256-bit key(s) for sae-{m_node['id']} → sae-{s_node['id']}.",
                items[0].key_ID if items else None,
            )
            conn.commit()
            return EtsiKeyContainerResponse(keys=items)

    def etsi_hybrid_key(
        self,
        master_sae_id: str,
        slave_sae_id: str,
        transport_mode: TransportMode = "leo_satellite",
        pqc_shared_secret_hex: str | None = None,
    ) -> HybridKeyResponse:
        container = self.etsi_enc_keys(
            master_sae_id=master_sae_id,
            slave_sae_id=slave_sae_id,
            number=1,
            transport_mode=transport_mode,
        )
        qkd_item = container.keys[0]
        qkd_bytes = base64.b64decode(qkd_item.key.encode("ascii"))

        if pqc_shared_secret_hex:
            pqc_bytes = bytes.fromhex(pqc_shared_secret_hex)
            pqc_source = "client-supplied"
        else:
            pqc_bytes = secrets.token_bytes(32)
            pqc_source = "simulated-placeholder"

        m_id = _normalize_sae_node_id(master_sae_id)
        s_id = _normalize_sae_node_id(slave_sae_id)
        context = f"{m_id}->{s_id}:{qkd_item.key_ID}"
        combined = hybrid_combine_keys(qkd_bytes, pqc_bytes, context=context)

        with self.db.lock():
            self.db.log_event(
                "success",
                "etsi-qkd",
                f"Hybrid CatKDF key derived for sae-{m_id} → sae-{s_id} "
                f"(QKD {qkd_item.key_ID} + {pqc_source} PQC secret).",
                qkd_item.key_ID,
            )
            self.db.conn.commit()

        return HybridKeyResponse(
            key_ID=qkd_item.key_ID,
            hybrid_key=base64.b64encode(combined).decode("ascii"),
            combiner="HKDF-SHA256 CatKDF (ETSI TS 103 744-inspired)",
            qkd_component_fingerprint=hashlib.sha256(qkd_bytes).hexdigest()[:16],
            pqc_component_source=pqc_source,
            pqc_component_fingerprint=hashlib.sha256(pqc_bytes).hexdigest()[:16],
        )

    def analyze_decoy_bb84(
        self,
        sender_id: str,
        recipient_id: str,
        transport_mode: TransportMode = "leo_satellite",
        mu: float = 0.5,
        nu: float = 0.1,
        pns_attack: bool = False,
    ) -> DecoyAnalysisResponse:
        with self.db.lock():
            conn = self.db.conn
            if not conn.execute("SELECT 1 FROM nodes WHERE id = ?", (sender_id,)).fetchone():
                raise LabError(f"Unknown sender node '{sender_id}'.", status_code=404)
            if not conn.execute("SELECT 1 FROM nodes WHERE id = ?", (recipient_id,)).fetchone():
                raise LabError(f"Unknown recipient node '{recipient_id}'.", status_code=404)
            nodes = [dict(r) for r in conn.execute("SELECT * FROM nodes").fetchall()]

        link = resolve_link_transport(nodes, sender_id, recipient_id, transport_mode)
        hops = max(1, len(link["route"]) - 1)
        opt = estimate_optical_link_metrics(link["distance_km"], transport_mode, hops)
        result = analyze_decoy_state_bb84(
            link_loss_db=opt["link_loss_db"],
            mu=mu,
            nu=nu,
            pns_attack=pns_attack,
        )
        return DecoyAnalysisResponse(
            sender_id=sender_id,
            recipient_id=recipient_id,
            transport_mode=transport_mode,
            distance_km=float(link["distance_km"]),
            **result,
        )

    def benchmark_corridors(
        self,
        trials: int = 12,
        shots_per_setting: int = 200,
    ) -> CorridorBenchmarkResponse:
        with self.db.lock():
            nodes = [dict(r) for r in self.db.conn.execute("SELECT * FROM nodes ORDER BY id ASC").fetchall()]
        result = run_corridor_benchmark(nodes, trials=trials, shots_per_setting=shots_per_setting)
        return CorridorBenchmarkResponse(**result)

    def etsi_dec_keys(
        self,
        slave_sae_id: str,
        master_sae_id: str,
        key_ids: list[str],
    ) -> EtsiKeyContainerResponse:
        if not key_ids:
            raise LabError("At least one key_ID is required.")
        with self.db.lock():
            conn = self.db.conn
            m_node, s_node = self._resolve_sae_pair(conn, master_sae_id, slave_sae_id)
            expected_pair = {m_node["id"], s_node["id"]}
            items: list[EtsiKeyItem] = []
            for kid in key_ids:
                row = conn.execute("SELECT * FROM bb84_sessions WHERE session_id = ?", (kid,)).fetchone()
                if not row:
                    raise LabError(f"ETSI key_ID '{kid}' not found.", status_code=404)
                if row["status"] != "secure":
                    raise LabError(f"ETSI key_ID '{kid}' was compromised and discarded.", status_code=410)
                if {row["sender_id"], row["recipient_id"]} != expected_pair:
                    raise LabError(
                        f"Unauthorized SAE pair for key_ID '{kid}'.",
                        status_code=403,
                    )
                km_hex = (
                    row["key_material_hex"]
                    if ("key_material_hex" in row.keys() and row["key_material_hex"])
                    else hashlib.sha256((row["key_fingerprint"] or row["session_id"]).encode("utf-8")).hexdigest()
                )
                b64_key = base64.b64encode(bytes.fromhex(km_hex)).decode("ascii")
                items.append(EtsiKeyItem(key_ID=kid, key=b64_key))
            return EtsiKeyContainerResponse(keys=items)

    def _compute_links(self, nodes: list[HubNode]) -> list[LinkNoiseInfo]:
        raw_nodes = [n.model_dump() for n in nodes]
        links: list[LinkNoiseInfo] = []
        for i in range(len(nodes)):
            for j in range(i + 1, len(nodes)):
                a = nodes[i]
                b = nodes[j]
                dist = haversine_km(a.lat, a.lon, b.lat, b.lon)
                p_direct = distance_to_depolarizing_p(dist, use_repeaters=False)
                route = find_repeater_path(raw_nodes, a.id, b.id)
                p_rep = route["depolarizing_p"]
                sat = compute_leo_satellite_link(dist)
                p_sat = float(sat["depolarizing_p"])
                s_direct = prepare_entangled_state(90.0, depolarizing_p=p_direct).chsh_s
                s_rep = prepare_entangled_state(90.0, depolarizing_p=p_rep).chsh_s
                s_sat = prepare_entangled_state(90.0, depolarizing_p=p_sat).chsh_s
                links.append(
                    LinkNoiseInfo(
                        sender_id=a.id,
                        recipient_id=b.id,
                        distance_km=round(dist, 1),
                        noise_direct_p=round(p_direct, 4),
                        noise_repeater_p=round(p_rep, 4),
                        noise_satellite_p=round(p_sat, 4),
                        max_s_direct=round(s_direct, 4),
                        max_s_repeater=round(s_rep, 4),
                        max_s_satellite=round(s_sat, 4),
                        repeater_path=route["path"],
                        repeater_swaps=route["swaps"],
                        repeater_distance_km=route["total_distance_km"],
                        satellite_loss_db=float(sat["link_loss_db"]),
                        satellite_oisl_hops=int(sat["oisl_hops"]),
                    )
                )
        return links

    def run_chsh(
        self,
        sender_id: str,
        recipient_id: str,
        theta_deg: float = 90.0,
        shots_per_setting: int = 400,
        use_repeaters: bool = False,
        transport_mode: TransportMode | None = None,
        manual_noise_p: float | None = None,
    ) -> ChshResult:
        if sender_id == recipient_id:
            raise LabError("Select two distinct quantum hubs for a CHSH Bell test.")
        mode = self._effective_transport(use_repeaters, transport_mode)
        with self.db.lock():
            conn = self.db.conn
            sender = conn.execute("SELECT * FROM nodes WHERE id = ?", (sender_id,)).fetchone()
            recipient = conn.execute("SELECT * FROM nodes WHERE id = ?", (recipient_id,)).fetchone()
            if not sender or not recipient:
                raise LabError("Unknown quantum hub node.", status_code=404)

            all_nodes = [dict(r) for r in conn.execute("SELECT * FROM nodes ORDER BY id ASC").fetchall()]
            link_res = resolve_link_transport(all_nodes, sender_id, recipient_id, mode)
            dist_km = haversine_km(sender["lat"], sender["lon"], recipient["lat"], recipient["lon"])
            noise_p = (
                float(manual_noise_p)
                if manual_noise_p is not None
                else float(link_res["depolarizing_p"])
            )
            res = run_chsh_experiment(
                theta_deg=theta_deg,
                shots_per_setting=shots_per_setting,
                depolarizing_p=noise_p,
            )
            run_id = uuid4().hex
            now = round(time.time(), 6)
            record = {
                "run_id": run_id,
                "sender_id": sender_id,
                "recipient_id": recipient_id,
                "transport_mode": mode,
                "distance_km": float(link_res["distance_km"]),
                "use_repeaters": mode == "repeater_mesh",
                "repeater_path": list(link_res["route"]),
                "repeater_swaps": int(link_res["swaps"]),
                "created_at": now,
                **res,
            }
            conn.execute(
                """
                INSERT INTO chsh_runs (
                    run_id, sender_id, recipient_id, distance_km, use_repeaters,
                    theta_deg, shots_per_setting, depolarizing_p, visibility,
                    payload_json, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    run_id,
                    sender_id,
                    recipient_id,
                    record["distance_km"],
                    1 if mode != "direct_fiber" else 0,
                    res["theta_deg"],
                    res["shots_per_setting"],
                    res["depolarizing_p"],
                    res["visibility"],
                    json.dumps(record),
                    now,
                ),
            )
            level = "success" if res["bell_violated"] else "warn"
            verdict = "BELL VIOLATED" if res["bell_violated"] else "CLASSICAL LIMIT"
            self.db.log_event(
                level,
                "chsh",
                f"CHSH {sender['city']} ↔ {recipient['city']} ({mode.replace('_', ' ')}, {dist_km:.0f} km, "
                f"p={res['depolarizing_p']:.2f}, θ={res['theta_deg']:.0f}°, {shots_per_setting} shots): "
                f"S={res['s_exp']:.3f} ± {res['std_err']:.3f} → {verdict}.",
                run_id,
                now,
            )
            conn.commit()
            return ChshResult(**record)

    def get_links(self) -> list[LinkNoiseInfo]:
        with self.db.lock():
            nodes = [HubNode(**dict(r)) for r in self.db.conn.execute("SELECT * FROM nodes ORDER BY id ASC").fetchall()]
            return self._compute_links(nodes)

    def add_node(
        self,
        city: str,
        operator: str,
        lat: float,
        lon: float,
        balance: float = 1000.0,
        role: str = "Quantum Node",
    ) -> HubNode:
        slug = "-".join(city.lower().strip().split())
        node_id = "".join(ch for ch in slug if ch.isalnum() or ch == "-")
        if not node_id:
            raise LabError("Invalid city name for hub ID.")

        with self.db.lock():
            conn = self.db.conn
            if conn.execute("SELECT 1 FROM nodes WHERE id = ?", (node_id,)).fetchone():
                raise LabError(f"Hub '{city}' already exists on the network.", status_code=409)
            count = conn.execute("SELECT COUNT(*) AS c FROM nodes").fetchone()["c"]
            if count >= 12:
                raise LabError("Network limit reached (max 12 hubs).", status_code=400)

            conn.execute(
                "INSERT INTO nodes (id, city, operator, lat, lon, balance, locked_balance, role) VALUES (?, ?, ?, ?, ?, ?, 0.0, ?)",
                (node_id, city.strip(), operator.strip(), round(lat, 4), round(lon, 4), round(balance, 4), role.strip()),
            )
            self.db.log_event(
                "info",
                "network",
                f"Hub online: {city.strip()} ({operator.strip()}) at ({lat:.2f}°, {lon:.2f}°).",
                node_id,
            )
            conn.commit()
            row = conn.execute("SELECT * FROM nodes WHERE id = ?", (node_id,)).fetchone()
            return HubNode(**dict(row))

    def remove_node(self, node_id: str) -> str:
        core_ids = {"delhi", "zurich", "san-francisco", "tokyo"}
        if node_id in core_ids:
            raise LabError("Core genesis hubs cannot be removed.")
        with self.db.lock():
            conn = self.db.conn
            row = conn.execute("SELECT * FROM nodes WHERE id = ?", (node_id,)).fetchone()
            if not row:
                raise LabError("Quantum hub not found.", status_code=404)
            held_asset = conn.execute("SELECT name FROM assets WHERE owner_node_id = ?", (node_id,)).fetchone()
            if held_asset:
                raise LabError(f"Cannot remove {row['city']}: it anchors {held_asset['name']}.")
            active_ch = conn.execute(
                "SELECT 1 FROM channels WHERE (sender_id = ? OR recipient_id = ?) LIMIT 1",
                (node_id, node_id),
            ).fetchone()
            if active_ch:
                raise LabError(f"Cannot remove {row['city']}: referenced by channel history.")
            active_cov = conn.execute(
                "SELECT 1 FROM covenants WHERE (beneficiary_node_id = ? OR underwriter_node_id = ?) LIMIT 1",
                (node_id, node_id),
            ).fetchone()
            if active_cov:
                raise LabError(f"Cannot remove {row['city']}: referenced by covenant history.")

            conn.execute("DELETE FROM nodes WHERE id = ?", (node_id,))
            self.db.log_event("warn", "network", f"Hub offline: {row['city']} removed from topology.", node_id)
            conn.commit()
            return row["city"]

    def create_covenant(
        self,
        title: str,
        beneficiary_label: str,
        beneficiary_node_id: str,
        underwriter_node_id: str,
        premium_chy: float,
        payout_chy: float,
        threshold_value: float,
    ) -> QuantumCovenant:
        if beneficiary_node_id == underwriter_node_id:
            raise LabError("Beneficiary and underwriter must be distinct Weaver nodes.")
        prem = round(float(premium_chy), 4)
        pay = round(float(payout_chy), 4)
        if prem <= 0 or pay <= 0:
            raise LabError("Covenant premium and payout must be positive.")

        with self.db.lock():
            conn = self.db.conn
            b_node = conn.execute("SELECT * FROM nodes WHERE id = ?", (beneficiary_node_id,)).fetchone()
            u_node = conn.execute("SELECT * FROM nodes WHERE id = ?", (underwriter_node_id,)).fetchone()
            if not b_node or not u_node:
                raise LabError("Unknown Weaver node for Quantum Covenant.", status_code=404)

            b_avail = round(float(b_node["balance"]) - float(b_node["locked_balance"]), 4)
            u_avail = round(float(u_node["balance"]) - float(u_node["locked_balance"]), 4)
            if b_avail < prem:
                raise LabError(
                    f"Beneficiary hub {b_node['city']} lacks available balance for premium ({b_avail:.2f} < {prem:.2f} CHY)."
                )
            if u_avail < pay:
                raise LabError(
                    f"Underwriter hub {u_node['city']} lacks available balance to collateralize payout ({u_avail:.2f} < {pay:.2f} CHY)."
                )

            # Escrow both legs while covenant holds in superposition
            conn.execute(
                "UPDATE nodes SET locked_balance = ROUND(locked_balance + ?, 4) WHERE id = ?",
                (prem, beneficiary_node_id),
            )
            conn.execute(
                "UPDATE nodes SET locked_balance = ROUND(locked_balance + ?, 4) WHERE id = ?",
                (pay, underwriter_node_id),
            )

            cid = uuid4().hex[:16]
            now = round(time.time(), 6)
            conn.execute(
                """
                INSERT INTO covenants (
                    covenant_id, title, beneficiary_label, beneficiary_node_id,
                    underwriter_node_id, premium_chy, payout_chy, oracle_metric,
                    threshold_value, state, observed_value, outcome, created_at, resolved_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, 'rainfall_mm', ?, 'superposed', NULL, NULL, ?, NULL)
                """,
                (
                    cid,
                    title.strip(),
                    beneficiary_label.strip(),
                    beneficiary_node_id,
                    underwriter_node_id,
                    prem,
                    pay,
                    round(threshold_value, 2),
                    now,
                ),
            )
            self.db.log_event(
                "quantum",
                "covenant",
                f"Covenant created & escrowed: {title.strip()} ({beneficiary_label.strip()}). "
                f"Trigger: rainfall < {threshold_value:.0f} mm → {pay:.0f} CHY payout.",
                cid,
                now,
            )
            conn.commit()
            row = conn.execute("SELECT * FROM covenants WHERE covenant_id = ?", (cid,)).fetchone()
            return QuantumCovenant(**dict(row))

    def resolve_covenant(self, covenant_id: str, observed_rainfall_mm: float) -> QuantumCovenant:
        with self.db.lock():
            conn = self.db.conn
            cov = conn.execute("SELECT * FROM covenants WHERE covenant_id = ?", (covenant_id,)).fetchone()
            if not cov:
                raise LabError("Quantum Covenant not found.", status_code=404)
            if cov["state"] != "superposed":
                raise LabError("Quantum Covenant has already collapsed.", status_code=409)

            now = round(time.time(), 6)
            rainfall = round(float(observed_rainfall_mm), 2)
            trigger_met = rainfall < float(cov["threshold_value"])

            # Release bilateral escrows
            conn.execute(
                "UPDATE nodes SET locked_balance = MAX(0.0, ROUND(locked_balance - ?, 4)) WHERE id = ?",
                (cov["premium_chy"], cov["beneficiary_node_id"]),
            )
            conn.execute(
                "UPDATE nodes SET locked_balance = MAX(0.0, ROUND(locked_balance - ?, 4)) WHERE id = ?",
                (cov["payout_chy"], cov["underwriter_node_id"]),
            )

            if trigger_met:
                new_state = "payout"
                outcome = f"Drought verified ({rainfall:.0f} mm < {cov['threshold_value']:.0f} mm) — PAYOUT executed."
                conn.execute(
                    "UPDATE nodes SET balance = ROUND(balance - ?, 4) WHERE id = ?",
                    (cov["payout_chy"], cov["underwriter_node_id"]),
                )
                conn.execute(
                    "UPDATE nodes SET balance = ROUND(balance + ?, 4) WHERE id = ?",
                    (cov["payout_chy"], cov["beneficiary_node_id"]),
                )
                self.db.log_event(
                    "success",
                    "covenant",
                    f"Covenant '{cov['title']}' collapsed → PAYOUT ({cov['payout_chy']:.0f} CHY to {cov['beneficiary_label']}).",
                    covenant_id,
                    now,
                )
            else:
                new_state = "premium_retained"
                outcome = (
                    f"Adequate rainfall ({rainfall:.0f} mm ≥ {cov['threshold_value']:.0f} mm) — "
                    f"PREMIUM RETAINED by underwriter."
                )
                conn.execute(
                    "UPDATE nodes SET balance = ROUND(balance - ?, 4) WHERE id = ?",
                    (cov["premium_chy"], cov["beneficiary_node_id"]),
                )
                conn.execute(
                    "UPDATE nodes SET balance = ROUND(balance + ?, 4) WHERE id = ?",
                    (cov["premium_chy"], cov["underwriter_node_id"]),
                )
                self.db.log_event(
                    "info",
                    "covenant",
                    f"Covenant '{cov['title']}' collapsed → PREMIUM RETAINED ({cov['premium_chy']:.0f} CHY).",
                    covenant_id,
                    now,
                )

            conn.execute(
                """
                UPDATE covenants
                SET state = ?, observed_value = ?, outcome = ?, resolved_at = ?
                WHERE covenant_id = ?
                """,
                (new_state, rainfall, outcome, now, covenant_id),
            )
            conn.commit()
            updated = conn.execute("SELECT * FROM covenants WHERE covenant_id = ?", (covenant_id,)).fetchone()
            return QuantumCovenant(**dict(updated))

    def audit_chain(self) -> ChainAuditResponse:
        with self.db.lock():
            conn = self.db.conn
            blocks = conn.execute("SELECT * FROM blocks ORDER BY idx ASC").fetchall()
            errors: list[str] = []
            prev_hash = "0" * 64

            for expected_idx, block in enumerate(blocks, start=1):
                if block["idx"] != expected_idx:
                    errors.append(f"Index gap: expected #{expected_idx}, got #{block['idx']}.")
                if block["previous_hash"] != prev_hash:
                    errors.append(f"Block #{block['idx']} previous_hash link broken.")
                tx_rows = conn.execute(
                    "SELECT leaf_hash FROM txs WHERE block_index = ? ORDER BY created_at ASC, id ASC",
                    (block["idx"],),
                ).fetchall()
                leaves = [r["leaf_hash"] for r in tx_rows]
                recomputed_merkle = compute_merkle_root(leaves)
                if recomputed_merkle != block["merkle_root"]:
                    errors.append(f"Block #{block['idx']} Merkle root mismatch.")
                recomputed_hash = compute_block_hash(
                    block["idx"],
                    block["timestamp"],
                    block["previous_hash"],
                    block["merkle_root"],
                    block["nonce"],
                )
                if recomputed_hash != block["block_hash"]:
                    errors.append(f"Block #{block['idx']} block_hash mismatch.")
                if block["idx"] > 1 and not block["block_hash"].startswith(self._target):
                    errors.append(f"Block #{block['idx']} fails PoW difficulty {self.pow_difficulty}.")
                if "pqc_quorum_json" in block.keys() and block["pqc_quorum_json"]:
                    quorum_items = json.loads(block["pqc_quorum_json"])
                    expected_msg = f"QEL-BFT-BLOCK:{block['idx']}:{block['merkle_root']}:{block['block_hash']}"
                    for att in quorum_items:
                        if att.get("message") != expected_msg or not pqc_verify(
                            att["message"], att.get("signature", []), att.get("public_key", "")
                        ):
                            errors.append(
                                f"Block #{block['idx']} WOTS+-BFT validator signature invalid ({att.get('validator_id')})."
                            )
                prev_hash = block["block_hash"]

            return ChainAuditResponse(valid=len(errors) == 0, blocks_checked=len(blocks), errors=errors)

    def get_merkle_proof(self, tx_id: str) -> MerkleProofResponse:
        with self.db.lock():
            conn = self.db.conn
            tx = conn.execute("SELECT * FROM txs WHERE id = ?", (tx_id,)).fetchone()
            if not tx:
                raise LabError("Transaction not found.", status_code=404)
            if tx["block_index"] is None:
                raise LabError("Transaction is still pending in mempool (mine first).")
            block = conn.execute("SELECT * FROM blocks WHERE idx = ?", (tx["block_index"],)).fetchone()
            siblings = conn.execute(
                "SELECT id, leaf_hash FROM txs WHERE block_index = ? ORDER BY created_at ASC, id ASC",
                (tx["block_index"],),
            ).fetchall()
            leaves = [r["leaf_hash"] for r in siblings]
            target_idx = next(i for i, r in enumerate(siblings) if r["id"] == tx_id)
            proof = generate_merkle_proof(leaves, target_idx)
            verified = verify_merkle_proof(tx["leaf_hash"], proof, block["merkle_root"])
            return MerkleProofResponse(
                block_index=tx["block_index"],
                tx_id=tx_id,
                leaf_hash=tx["leaf_hash"],
                merkle_root=block["merkle_root"],
                proof=proof,
                verified=verified,
            )

    def simulate_tamper(self, block_index: int | None = None) -> TamperSimulationResponse:
        """Non-destructively mutate ONLY the amount (+9999) of a cloned tx leaf in a mined block."""
        with self.db.lock():
            conn = self.db.conn
            if block_index is not None:
                block = conn.execute("SELECT * FROM blocks WHERE idx = ?", (block_index,)).fetchone()
            else:
                block = conn.execute("SELECT * FROM blocks ORDER BY idx DESC LIMIT 1").fetchone()
            if not block:
                raise LabError("Block not found.", status_code=404)
            rows = conn.execute(
                "SELECT * FROM txs WHERE block_index = ? ORDER BY created_at ASC, id ASC",
                (block["idx"],),
            ).fetchall()
            if not rows:
                raise LabError(
                    "Block #1 is an empty genesis block. Create/mine a channel first to tamper-test a transaction."
                )

            first_tx = rows[0]
            ch_row = conn.execute(
                "SELECT theta_deg FROM channels WHERE channel_id = ?",
                (first_tx["channel_id"],),
            ).fetchone()
            theta_val = round(float(ch_row["theta_deg"]) if ch_row else 90.0, 2)

            leaves = [r["leaf_hash"] for r in rows]
            tampered_first = compute_leaf_hash(
                {
                    "id": first_tx["id"],
                    "channel_id": first_tx["channel_id"],
                    "sender_id": first_tx["sender_id"],
                    "recipient_id": first_tx["recipient_id"],
                    "amount": float(first_tx["amount"]) + 9999.0,
                    "leg": first_tx["leg"],
                    "theta_deg": theta_val,
                }
            )
            tampered_leaves = [tampered_first, *leaves[1:]]
            tampered_root = compute_merkle_root(tampered_leaves)
            recomputed_hash = compute_block_hash(
                block["idx"],
                block["timestamp"],
                block["previous_hash"],
                tampered_root,
                block["nonce"],
            )
            detected = (
                tampered_root != block["merkle_root"] and recomputed_hash != block["block_hash"]
            )
            self.db.log_event(
                "warn",
                "audit",
                f"Tamper test on Block #{block['idx']} (+9999 CHY forged amount): "
                f"Merkle root & PoW hash diverged — {'DETECTED' if detected else 'MISSED'} (live DB untouched).",
                None,
            )
            conn.commit()
            return TamperSimulationResponse(
                block_index=block["idx"],
                original_merkle_root=block["merkle_root"],
                tampered_merkle_root=tampered_root,
                original_block_hash=block["block_hash"],
                recomputed_block_hash=recomputed_hash,
                detected=detected,
                summary=(
                    f"Forging +9999 CHY in Block #{block['idx']} invalidated both its Merkle root and "
                    f"SHA-256 block hash. Live ledger remains clean and verified."
                ),
            )

    def snapshot(self) -> LabSnapshot:
        with self.db.lock():
            conn = self.db.conn
            nodes = [HubNode(**dict(r)) for r in conn.execute("SELECT * FROM nodes ORDER BY id ASC").fetchall()]
            assets = [QuantumAsset(**dict(r)) for r in conn.execute("SELECT * FROM assets ORDER BY id ASC").fetchall()]

            tx_by_block: dict[int, list[LedgerTx]] = {}
            pending_txs: list[LedgerTx] = []
            ch_block_map: dict[str, int] = {}
            for r in conn.execute("SELECT * FROM txs ORDER BY created_at ASC, id ASC").fetchall():
                tx = LedgerTx(**dict(r))
                if tx.block_index is None:
                    pending_txs.append(tx)
                else:
                    tx_by_block.setdefault(tx.block_index, []).append(tx)
                    prev = ch_block_map.get(tx.channel_id)
                    if prev is None or tx.block_index < prev:
                        ch_block_map[tx.channel_id] = tx.block_index

            block_rows = conn.execute("SELECT * FROM blocks ORDER BY idx DESC").fetchall()
            blocks = [
                BlockRecord(
                    index=b["idx"],
                    timestamp=b["timestamp"],
                    nonce=b["nonce"],
                    previous_hash=b["previous_hash"],
                    merkle_root=b["merkle_root"],
                    block_hash=b["block_hash"],
                    pqc_quorum=self._parse_quorum_attestations(
                        b["pqc_quorum_json"] if "pqc_quorum_json" in b.keys() else None
                    ),
                    transactions=tx_by_block.get(b["idx"], []),
                )
                for b in block_rows
            ]

            ch_rows = conn.execute("SELECT * FROM channels ORDER BY created_at DESC").fetchall()
            channels = [self._to_channel(r, ch_block_map.get(r["channel_id"])) for r in ch_rows]

            bb84_rows = conn.execute("SELECT * FROM bb84_sessions ORDER BY created_at DESC LIMIT 20").fetchall()
            bb84_sessions = [self._to_bb84(r) for r in bb84_rows]

            etsi_row = conn.execute(
                "SELECT COUNT(*) AS cnt FROM bb84_sessions WHERE status = 'secure' AND consumed = 0"
            ).fetchone()
            etsi_keys = int(etsi_row["cnt"] or 0)

            chsh_rows = conn.execute("SELECT payload_json FROM chsh_runs ORDER BY created_at DESC LIMIT 20").fetchall()
            chsh_runs = [ChshResult(**json.loads(r["payload_json"])) for r in chsh_rows]
            cov_rows = conn.execute("SELECT * FROM covenants ORDER BY created_at DESC").fetchall()
            covenants = [QuantumCovenant(**dict(r)) for r in cov_rows]
            links = self._compute_links(nodes)
            circulating = round(sum(n.balance for n in nodes), 4)
            locked_total = round(sum(n.locked_balance for n in nodes), 4)
            rw_row = conn.execute("SELECT value FROM meta WHERE key = 'woven_rewards_chy'").fetchone()
            woven_rewards = float(rw_row["value"]) if rw_row else 0.0
            current_reward = round(CHY_BASE_WEAVE_REWARD * max(0.0, 1.0 - circulating / CHY_SUPPLY_CAP), 4)
            tokenomics = TokenomicsSnapshot(
                supply_cap_chy=CHY_SUPPLY_CAP,
                circulating_chy=circulating,
                locked_escrow_chy=locked_total,
                woven_rewards_chy=round(woven_rewards, 4),
                current_reward_chy=current_reward,
                base_reward_chy=CHY_BASE_WEAVE_REWARD,
                utilization_pct=round((circulating / CHY_SUPPLY_CAP) * 100.0, 3),
            )

            ev_rows = conn.execute("SELECT * FROM events ORDER BY id DESC LIMIT 120").fetchall()
            events = [TelemetryEvent(**dict(r)) for r in reversed(ev_rows)]

            audit = self.audit_chain()
            metrics = LabMetrics(
                chain_length=len(blocks),
                pow_difficulty=self.pow_difficulty,
                pending_txs=len(pending_txs),
                total_channels=len(channels),
                superposed_channels=sum(1 for c in channels if c.state == "superposed"),
                confirmed_channels=sum(1 for c in channels if c.state == "confirmed"),
                voided_channels=sum(1 for c in channels if c.state == "voided"),
                intercepted_channels=sum(1 for c in channels if c.state == "intercepted"),
                pqc_verified_channels=sum(1 for c in channels if c.pqc_sig_verified),
                bb84_runs=len(bb84_sessions),
                bb84_compromised=sum(1 for s in bb84_sessions if s.status == "compromised"),
                etsi_available_keys=etsi_keys,
                chsh_runs=len(chsh_runs),
                superposed_covenants=sum(1 for c in covenants if c.state == "superposed"),
                chain_valid=audit.valid,
            )

            return LabSnapshot(
                workspace_id=self.workspace_id,
                nodes=nodes,
                assets=assets,
                channels=channels,
                blocks=blocks,
                pending_txs=pending_txs,
                bb84_sessions=bb84_sessions,
                chsh_runs=chsh_runs,
                covenants=covenants,
                links=links,
                tokenomics=tokenomics,
                events=events,
                metrics=metrics,
            )

    def reset(self) -> LabSnapshot:
        self.db.reset()
        return self.snapshot()
