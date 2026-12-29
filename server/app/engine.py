from __future__ import annotations

import json
import time
from uuid import uuid4

from .crypto import (
    compute_block_hash,
    compute_leaf_hash,
    compute_merkle_root,
    generate_merkle_proof,
    verify_merkle_proof,
)
from .db import LabDB
from .models import (
    Bb84Session,
    BlockRecord,
    ChainAuditResponse,
    ChshResult,
    HubNode,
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
)
from .quantum import (
    distance_to_depolarizing_p,
    find_repeater_path,
    haversine_km,
    measure_entangled_state,
    prepare_entangled_state,
    run_chsh_experiment,
    simulate_bb84,
)


class LabError(Exception):
    def __init__(self, message: str, status_code: int = 400) -> None:
        super().__init__(message)
        self.message = message
        self.status_code = status_code


CHY_SUPPLY_CAP = 1_000_000.0
CHY_BASE_WEAVE_REWARD = 50.0


class QELLabEngine:
    def __init__(self, db: LabDB, pow_difficulty: int = 2) -> None:
        self.db = db
        self.pow_difficulty = pow_difficulty
        self._target = "0" * pow_difficulty

    def _to_channel(self, row, mined_block_index: int | None) -> QuantumChannel:
        sv = json.loads(row["statevector_json"])
        return QuantumChannel(
            channel_id=row["channel_id"],
            sender_id=row["sender_id"],
            recipient_id=row["recipient_id"],
            amount=row["amount"],
            asset_id=row["asset_id"],
            qkd_session_id=row["qkd_session_id"],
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
        return Bb84Session(
            session_id=row["session_id"],
            sender_id=row["sender_id"],
            recipient_id=row["recipient_id"],
            num_qubits=row["num_qubits"],
            eve_present=bool(row["eve_present"]),
            eve_intercept_rate=row["eve_intercept_rate"],
            eve_intercepts=row["eve_intercepts"],
            sifted_length=row["sifted_length"],
            mismatches=row["mismatches"],
            qber=row["qber"],
            threshold=row["threshold"],
            status=row["status"],
            key_fingerprint=row["key_fingerprint"],
            sifted_key_preview=row["sifted_key_preview"],
            final_secret_bits=int(row["final_secret_bits"]) if "final_secret_bits" in row.keys() else 0,
            created_at=row["created_at"],
            pulses=json.loads(row["pulses_json"]),
        )

    def _channel_block(self, conn, channel_id: str) -> int | None:
        row = conn.execute(
            "SELECT MIN(block_index) AS idx FROM txs WHERE channel_id = ? AND block_index IS NOT NULL",
            (channel_id,),
        ).fetchone()
        return int(row["idx"]) if row and row["idx"] is not None else None

    def create_channel(
        self,
        sender_id: str,
        recipient_id: str,
        amount: float,
        theta_deg: float = 60.0,
        asset_id: str | None = None,
        qkd_session_id: str | None = None,
        use_repeaters: bool = False,
        auto_mine: bool = True,
    ) -> tuple[QuantumChannel, BlockRecord | None]:
        if sender_id == recipient_id:
            raise LabError("Sender and recipient must be different quantum hubs.")
        if amount <= 0:
            raise LabError("Amount must be positive.")

        amount = round(float(amount), 4)

        with self.db.lock():
            conn = self.db.conn
            sender = conn.execute("SELECT * FROM nodes WHERE id = ?", (sender_id,)).fetchone()
            recipient = conn.execute("SELECT * FROM nodes WHERE id = ?", (recipient_id,)).fetchone()
            if not sender or not recipient:
                raise LabError("Unknown quantum hub node.", status_code=404)
            if sender["balance"] < amount:
                raise LabError(
                    f"{sender['city']} has insufficient balance ({sender['balance']:.2f} < {amount:.2f} Q)."
                )
            dist_km = haversine_km(sender["lat"], sender["lon"], recipient["lat"], recipient["lon"])
            noise_p = distance_to_depolarizing_p(dist_km, use_repeaters=use_repeaters)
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

            if qkd_session_id:
                qkd = conn.execute("SELECT * FROM bb84_sessions WHERE session_id = ?", (qkd_session_id,)).fetchone()
                if not qkd:
                    raise LabError("Referenced BB84 session not found.", status_code=404)
                if qkd["status"] != "secure":
                    raise LabError("Cannot attach a compromised BB84 session key.")

            now = round(time.time(), 6)
            channel_id = uuid4().hex
            primary_id = uuid4().hex
            conjugate_id = uuid4().hex

            primary_leaf = compute_leaf_hash(
                {
                    "id": primary_id,
                    "channel_id": channel_id,
                    "sender_id": sender_id,
                    "recipient_id": recipient_id,
                    "amount": amount,
                    "leg": "primary",
                    "theta_deg": round(sv.theta_deg, 2),
                }
            )
            conjugate_leaf = compute_leaf_hash(
                {
                    "id": conjugate_id,
                    "channel_id": channel_id,
                    "sender_id": recipient_id,
                    "recipient_id": sender_id,
                    "amount": -amount,
                    "leg": "conjugate",
                    "theta_deg": round(sv.theta_deg, 2),
                }
            )

            conn.execute(
                """
                INSERT INTO channels (
                    channel_id, sender_id, recipient_id, amount, asset_id, qkd_session_id,
                    theta_deg, statevector_json, state, measurement_outcome, measurement_roll,
                    created_at, collapsed_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'superposed', NULL, NULL, ?, NULL)
                """,
                (
                    channel_id,
                    sender_id,
                    recipient_id,
                    amount,
                    asset_id,
                    qkd_session_id,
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

            asset_note = f" + {asset['name']}" if asset else ""
            self.db.log_event(
                "quantum",
                "entangle",
                f"Prepared |ψ({sv.theta_deg:.0f}°)⟩ on channel {channel_id[:8]}: "
                f"{sender['city']} → {recipient['city']} ({dist_km:.0f} km, p={noise_p:.2f}, "
                f"{amount:.0f} Q{asset_note}, P(|00⟩)={sv.prob_00 * 100:.1f}%, CHSH S={sv.chsh_s:.3f}).",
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

            conn.execute(
                "INSERT INTO blocks (idx, timestamp, nonce, previous_hash, merkle_root, block_hash) VALUES (?, ?, ?, ?, ?, ?)",
                (idx, ts, nonce, prev_hash, merkle_root, b_hash),
            )
            conn.execute("UPDATE txs SET block_index = ? WHERE block_index IS NULL", (idx,))

            # Proof-of-Existence Chhaya (CHY) weaving reward with smooth supply-cap decay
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
                f"Wove Block #{idx} (nonce={nonce}, reward={reward:.2f} CHY, merkle={merkle_root[:10]}…, txs={len(pending)}).",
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

            outcome, roll, sv = measure_entangled_state(ch["theta_deg"], mode)
            sender = conn.execute("SELECT * FROM nodes WHERE id = ?", (ch["sender_id"],)).fetchone()
            recipient = conn.execute("SELECT * FROM nodes WHERE id = ?", (ch["recipient_id"],)).fetchone()
            now = round(time.time(), 6)

            confirm = outcome == "00"
            insufficient = confirm and sender["balance"] < ch["amount"]
            if insufficient:
                confirm = False
                outcome = "11"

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
                detail = f"roll={roll:.3f} < P(|00⟩)={sv.prob_00:.3f}" if roll is not None else "forced |00⟩"
                self.db.log_event(
                    "success",
                    "measure",
                    f"Channel {channel_id[:8]} collapsed to |00⟩ ({detail}) → SETTLED "
                    f"{ch['amount']:.0f} Q from {sender['city']} to {recipient['city']}.",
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
                    else (f"roll={roll:.3f} ≥ P(|00⟩)={sv.prob_00:.3f}" if roll is not None else "forced |11⟩")
                )
                self.db.log_event(
                    "warn",
                    "measure",
                    f"Channel {channel_id[:8]} collapsed to |11⟩ ({reason}) → VOIDED; "
                    f"state preserved at {sender['city']}.",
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
            updated_ch: QuantumChannel | None = None

            if channel_id:
                ch = conn.execute("SELECT * FROM channels WHERE channel_id = ?", (channel_id,)).fetchone()
                if not ch:
                    raise LabError("Target channel not found.", status_code=404)
                if ch["state"] != "superposed":
                    raise LabError("Channel already collapsed; nothing to intercept.", status_code=409)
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
                    f"Coherence lost; both legs voided and asset anchored safely."
                )
                self.db.log_event("critical", "security", msg, channel_id, now)
                conn.commit()
                row = conn.execute("SELECT * FROM channels WHERE channel_id = ?", (channel_id,)).fetchone()
                updated_ch = self._to_channel(row, self._channel_block(conn, channel_id))
                return msg, updated_ch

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
    ) -> Bb84Session:
        if sender_id == recipient_id:
            raise LabError("Select two distinct hubs for BB84 key exchange.")
        with self.db.lock():
            conn = self.db.conn
            sender = conn.execute("SELECT * FROM nodes WHERE id = ?", (sender_id,)).fetchone()
            recipient = conn.execute("SELECT * FROM nodes WHERE id = ?", (recipient_id,)).fetchone()
            if not sender or not recipient:
                raise LabError("Unknown quantum hub node.", status_code=404)

            result = simulate_bb84(num_qubits, eve_present, eve_intercept_rate)
            session_id = uuid4().hex
            now = round(time.time(), 6)
            conn.execute(
                """
                INSERT INTO bb84_sessions (
                    session_id, sender_id, recipient_id, num_qubits, eve_present,
                    eve_intercept_rate, eve_intercepts, sifted_length, mismatches,
                    qber, threshold, status, key_fingerprint, sifted_key_preview,
                    final_secret_bits, pulses_json, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    session_id,
                    sender_id,
                    recipient_id,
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
                f"BB84 {sender['city']} ↔ {recipient['city']} ({result['num_qubits']} qubits, "
                f"Eve={'ON' if eve_present else 'OFF'}): sifted={result['sifted_length']}, "
                f"QBER={result['qber'] * 100:.1f}% → {result['status'].upper()}.",
                session_id,
                now,
            )
            conn.commit()
            row = conn.execute("SELECT * FROM bb84_sessions WHERE session_id = ?", (session_id,)).fetchone()
            return self._to_bb84(row)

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
                s_direct = prepare_entangled_state(90.0, depolarizing_p=p_direct).chsh_s
                s_rep = prepare_entangled_state(90.0, depolarizing_p=p_rep).chsh_s
                links.append(
                    LinkNoiseInfo(
                        sender_id=a.id,
                        recipient_id=b.id,
                        distance_km=round(dist, 1),
                        noise_direct_p=round(p_direct, 4),
                        noise_repeater_p=round(p_rep, 4),
                        max_s_direct=round(s_direct, 4),
                        max_s_repeater=round(s_rep, 4),
                        repeater_path=route["path"],
                        repeater_swaps=route["swaps"],
                        repeater_distance_km=route["total_distance_km"],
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
        manual_noise_p: float | None = None,
    ) -> ChshResult:
        if sender_id == recipient_id:
            raise LabError("Select two distinct quantum hubs for a CHSH Bell test.")
        with self.db.lock():
            conn = self.db.conn
            sender = conn.execute("SELECT * FROM nodes WHERE id = ?", (sender_id,)).fetchone()
            recipient = conn.execute("SELECT * FROM nodes WHERE id = ?", (recipient_id,)).fetchone()
            if not sender or not recipient:
                raise LabError("Unknown quantum hub node.", status_code=404)

            all_nodes = [dict(r) for r in conn.execute("SELECT * FROM nodes ORDER BY id ASC").fetchall()]
            route = find_repeater_path(all_nodes, sender_id, recipient_id)
            dist_km = haversine_km(sender["lat"], sender["lon"], recipient["lat"], recipient["lon"])
            noise_p = (
                float(manual_noise_p)
                if manual_noise_p is not None
                else (
                    route["depolarizing_p"]
                    if use_repeaters
                    else distance_to_depolarizing_p(dist_km, use_repeaters=False)
                )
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
                "distance_km": route["total_distance_km"] if use_repeaters else round(dist_km, 1),
                "use_repeaters": use_repeaters,
                "repeater_path": route["path"] if use_repeaters else [sender_id, recipient_id],
                "repeater_swaps": route["swaps"] if use_repeaters else 0,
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
                    1 if use_repeaters else 0,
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
                f"CHSH {sender['city']} ↔ {recipient['city']} ({dist_km:.0f} km, p={res['depolarizing_p']:.2f}, "
                f"θ={res['theta_deg']:.0f}°, {shots_per_setting} shots): "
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
                "INSERT INTO nodes (id, city, operator, lat, lon, balance, role) VALUES (?, ?, ?, ?, ?, ?, ?)",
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
        with self.db.lock():
            conn = self.db.conn
            b_node = conn.execute("SELECT * FROM nodes WHERE id = ?", (beneficiary_node_id,)).fetchone()
            u_node = conn.execute("SELECT * FROM nodes WHERE id = ?", (underwriter_node_id,)).fetchone()
            if not b_node or not u_node:
                raise LabError("Unknown Weaver node for Quantum Covenant.", status_code=404)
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
                    round(premium_chy, 4),
                    round(payout_chy, 4),
                    round(threshold_value, 2),
                    now,
                ),
            )
            self.db.log_event(
                "quantum",
                "covenant",
                f"Covenant created: {title.strip()} ({beneficiary_label.strip()}). "
                f"Trigger: rainfall < {threshold_value:.0f} mm → {payout_chy:.0f} CHY payout.",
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
        """Non-destructively mutate a cloned tx leaf in a mined block to prove detection."""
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

            leaves = [r["leaf_hash"] for r in rows]
            tampered_first = compute_leaf_hash(
                {
                    "id": rows[0]["id"],
                    "channel_id": rows[0]["channel_id"],
                    "sender_id": rows[0]["sender_id"],
                    "recipient_id": rows[0]["recipient_id"],
                    "amount": float(rows[0]["amount"]) + 9999.0,  # forged amount
                    "leg": rows[0]["leg"],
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
                f"Tamper test on Block #{block['idx']} (+9999 Q forged amount): "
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
                    f"Forging +9999 Q in Block #{block['idx']} invalidated both its Merkle root and "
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
                    transactions=tx_by_block.get(b["idx"], []),
                )
                for b in block_rows
            ]

            ch_rows = conn.execute("SELECT * FROM channels ORDER BY created_at DESC").fetchall()
            channels = [self._to_channel(r, ch_block_map.get(r["channel_id"])) for r in ch_rows]

            bb84_rows = conn.execute("SELECT * FROM bb84_sessions ORDER BY created_at DESC LIMIT 20").fetchall()
            bb84_sessions = [self._to_bb84(r) for r in bb84_rows]

            chsh_rows = conn.execute("SELECT payload_json FROM chsh_runs ORDER BY created_at DESC LIMIT 20").fetchall()
            chsh_runs = [ChshResult(**json.loads(r["payload_json"])) for r in chsh_rows]
            cov_rows = conn.execute("SELECT * FROM covenants ORDER BY created_at DESC").fetchall()
            covenants = [QuantumCovenant(**dict(r)) for r in cov_rows]
            links = self._compute_links(nodes)
            circulating = round(sum(n.balance for n in nodes), 4)
            rw_row = conn.execute("SELECT value FROM meta WHERE key = 'woven_rewards_chy'").fetchone()
            woven_rewards = float(rw_row["value"]) if rw_row else 0.0
            current_reward = round(CHY_BASE_WEAVE_REWARD * max(0.0, 1.0 - circulating / CHY_SUPPLY_CAP), 4)
            tokenomics = TokenomicsSnapshot(
                supply_cap_chy=CHY_SUPPLY_CAP,
                circulating_chy=circulating,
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
                bb84_runs=len(bb84_sessions),
                bb84_compromised=sum(1 for s in bb84_sessions if s.status == "compromised"),
                chsh_runs=len(chsh_runs),
                superposed_covenants=sum(1 for c in covenants if c.state == "superposed"),
                chain_valid=audit.valid,
            )

            return LabSnapshot(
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
