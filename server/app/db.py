from __future__ import annotations

import sqlite3
import threading
import time
from pathlib import Path
from typing import Any

from .crypto import compute_block_hash, compute_merkle_root

# (id, city, operator, lat, lon, balance, locked_balance, role)
# Note: Delhi locks 25.0 CHY (premium) and Zurich locks 120.0 CHY (payout) for SEED_COVENANT.
SEED_NODES = [
    ("delhi", "Delhi", "Abhishek", 28.6139, 77.2090, 1000.0, 25.0, "Genesis Weaver"),
    ("zurich", "Zurich", "Elena", 47.3769, 8.5417, 1000.0, 120.0, "Bell Weaver"),
    ("san-francisco", "San Francisco", "Pia", 37.7749, -122.4194, 1000.0, 0.0, "Edge Weaver"),
    ("tokyo", "Tokyo", "Ankit", 35.6762, 139.6503, 1000.0, 0.0, "QKD Weaver"),
]

SEED_ASSETS = [
    ("genesis-key", "Genesis Key", "key", "delhi", "anchored", None),
    ("bell-seal", "Bell Seal", "artifact", "zurich", "anchored", None),
    ("data-packet", "Data Packet", "packet", "tokyo", "anchored", None),
]

SEED_COVENANT = (
    "anjali-monsoon-insurance",
    "Anjali's Monsoon Crop Insurance",
    "Anjali (Farmer)",
    "delhi",
    "zurich",
    25.0,
    120.0,
    "rainfall_mm",
    150.0,
    "superposed",
    None,
    None,
)


class LabDB:
    """Thread-safe SQLite store for QEL Lab with automatic column migration."""

    def __init__(self, db_path: Path) -> None:
        self.db_path = db_path
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._conn = sqlite3.connect(str(db_path), check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        with self._lock:
            self._conn.execute("PRAGMA foreign_keys = ON;")
            self._conn.execute("PRAGMA journal_mode = WAL;")
            self._create_schema()
            self._ensure_columns()
            if not self._seeded():
                self.reset()

    def close(self) -> None:
        with self._lock:
            self._conn.close()

    def lock(self) -> threading.RLock:
        return self._lock

    @property
    def conn(self) -> sqlite3.Connection:
        return self._conn

    def _create_schema(self) -> None:
        self._conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS meta (
                key TEXT PRIMARY KEY,
                value TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS nodes (
                id TEXT PRIMARY KEY,
                city TEXT NOT NULL,
                operator TEXT NOT NULL,
                lat REAL NOT NULL,
                lon REAL NOT NULL,
                balance REAL NOT NULL,
                locked_balance REAL NOT NULL DEFAULT 0.0,
                role TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS assets (
                id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                kind TEXT NOT NULL,
                owner_node_id TEXT NOT NULL,
                status TEXT NOT NULL,
                active_channel_id TEXT,
                FOREIGN KEY(owner_node_id) REFERENCES nodes(id)
            );
            CREATE TABLE IF NOT EXISTS blocks (
                idx INTEGER PRIMARY KEY,
                timestamp REAL NOT NULL,
                nonce INTEGER NOT NULL,
                previous_hash TEXT NOT NULL,
                merkle_root TEXT NOT NULL,
                block_hash TEXT NOT NULL,
                pqc_quorum_json TEXT NOT NULL DEFAULT '[]'
            );
            CREATE TABLE IF NOT EXISTS channels (
                channel_id TEXT PRIMARY KEY,
                sender_id TEXT NOT NULL,
                recipient_id TEXT NOT NULL,
                amount REAL NOT NULL,
                asset_id TEXT,
                qkd_session_id TEXT,
                qkd_auth_tag TEXT,
                pqc_sig_verified INTEGER NOT NULL DEFAULT 0,
                pqc_public_key TEXT,
                transport_mode TEXT NOT NULL DEFAULT 'direct_fiber',
                depolarizing_p REAL NOT NULL DEFAULT 0.0,
                route_json TEXT NOT NULL DEFAULT '[]',
                theta_deg REAL NOT NULL,
                statevector_json TEXT NOT NULL,
                state TEXT NOT NULL,
                measurement_outcome TEXT,
                measurement_roll REAL,
                created_at REAL NOT NULL,
                collapsed_at REAL,
                FOREIGN KEY(sender_id) REFERENCES nodes(id),
                FOREIGN KEY(recipient_id) REFERENCES nodes(id)
            );
            CREATE TABLE IF NOT EXISTS txs (
                id TEXT PRIMARY KEY,
                channel_id TEXT NOT NULL,
                block_index INTEGER,
                sender_id TEXT NOT NULL,
                recipient_id TEXT NOT NULL,
                amount REAL NOT NULL,
                leg TEXT NOT NULL,
                leaf_hash TEXT NOT NULL,
                state TEXT NOT NULL,
                created_at REAL NOT NULL,
                FOREIGN KEY(channel_id) REFERENCES channels(channel_id),
                FOREIGN KEY(block_index) REFERENCES blocks(idx)
            );
            CREATE TABLE IF NOT EXISTS bb84_sessions (
                session_id TEXT PRIMARY KEY,
                protocol TEXT NOT NULL DEFAULT 'BB84',
                sender_id TEXT NOT NULL,
                recipient_id TEXT NOT NULL,
                transport_mode TEXT NOT NULL DEFAULT 'direct_fiber',
                distance_km REAL NOT NULL DEFAULT 0.0,
                link_loss_db REAL NOT NULL DEFAULT 0.0,
                realistic_optics INTEGER NOT NULL DEFAULT 0,
                num_qubits INTEGER NOT NULL,
                eve_present INTEGER NOT NULL,
                eve_intercept_rate REAL NOT NULL,
                eve_intercepts INTEGER NOT NULL,
                sifted_length INTEGER NOT NULL,
                mismatches INTEGER NOT NULL,
                qber REAL NOT NULL,
                chsh_s REAL,
                holevo_chi REAL,
                di_key_rate REAL,
                threshold REAL NOT NULL,
                status TEXT NOT NULL,
                key_fingerprint TEXT,
                key_material_hex TEXT,
                sifted_key_preview TEXT,
                final_secret_bits INTEGER NOT NULL DEFAULT 0,
                consumed INTEGER NOT NULL DEFAULT 0,
                consumed_channel_id TEXT,
                pulses_json TEXT NOT NULL,
                created_at REAL NOT NULL
            );
            CREATE TABLE IF NOT EXISTS chsh_runs (
                run_id TEXT PRIMARY KEY,
                sender_id TEXT NOT NULL,
                recipient_id TEXT NOT NULL,
                distance_km REAL NOT NULL,
                use_repeaters INTEGER NOT NULL,
                theta_deg REAL NOT NULL,
                shots_per_setting INTEGER NOT NULL,
                depolarizing_p REAL NOT NULL,
                visibility REAL NOT NULL,
                payload_json TEXT NOT NULL,
                created_at REAL NOT NULL
            );
            CREATE TABLE IF NOT EXISTS covenants (
                covenant_id TEXT PRIMARY KEY,
                title TEXT NOT NULL,
                beneficiary_label TEXT NOT NULL,
                beneficiary_node_id TEXT NOT NULL,
                underwriter_node_id TEXT NOT NULL,
                premium_chy REAL NOT NULL,
                payout_chy REAL NOT NULL,
                oracle_metric TEXT NOT NULL,
                threshold_value REAL NOT NULL,
                state TEXT NOT NULL,
                observed_value REAL,
                outcome TEXT,
                created_at REAL NOT NULL,
                resolved_at REAL,
                FOREIGN KEY(beneficiary_node_id) REFERENCES nodes(id),
                FOREIGN KEY(underwriter_node_id) REFERENCES nodes(id)
            );
            CREATE TABLE IF NOT EXISTS events (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                timestamp REAL NOT NULL,
                level TEXT NOT NULL,
                source TEXT NOT NULL,
                message TEXT NOT NULL,
                ref_id TEXT
            );
            """
        )
        self._conn.commit()

    def _ensure_columns(self) -> None:
        """Non-destructively migrate older SQLite schemas in-place."""
        migrations: dict[str, list[tuple[str, str]]] = {
            "nodes": [("locked_balance", "REAL NOT NULL DEFAULT 0.0")],
            "blocks": [("pqc_quorum_json", "TEXT NOT NULL DEFAULT '[]'")],
            "channels": [
                ("qkd_auth_tag", "TEXT"),
                ("pqc_sig_verified", "INTEGER NOT NULL DEFAULT 0"),
                ("pqc_public_key", "TEXT"),
                ("transport_mode", "TEXT NOT NULL DEFAULT 'direct_fiber'"),
                ("depolarizing_p", "REAL NOT NULL DEFAULT 0.0"),
                ("route_json", "TEXT NOT NULL DEFAULT '[]'"),
            ],
            "bb84_sessions": [
                ("protocol", "TEXT NOT NULL DEFAULT 'BB84'"),
                ("transport_mode", "TEXT NOT NULL DEFAULT 'direct_fiber'"),
                ("distance_km", "REAL NOT NULL DEFAULT 0.0"),
                ("link_loss_db", "REAL NOT NULL DEFAULT 0.0"),
                ("realistic_optics", "INTEGER NOT NULL DEFAULT 0"),
                ("chsh_s", "REAL"),
                ("holevo_chi", "REAL"),
                ("di_key_rate", "REAL"),
                ("key_material_hex", "TEXT"),
                ("final_secret_bits", "INTEGER NOT NULL DEFAULT 0"),
                ("consumed", "INTEGER NOT NULL DEFAULT 0"),
                ("consumed_channel_id", "TEXT"),
            ],
        }
        for table, cols in migrations.items():
            existing = {
                row["name"]
                for row in self._conn.execute(f"PRAGMA table_info({table})").fetchall()
            }
            for col_name, col_ddl in cols:
                if col_name not in existing:
                    self._conn.execute(f"ALTER TABLE {table} ADD COLUMN {col_name} {col_ddl}")
        self._conn.commit()

    def _seeded(self) -> bool:
        row = self._conn.execute("SELECT value FROM meta WHERE key = 'seeded'").fetchone()
        return bool(row and row["value"] == "1")

    def log_event(
        self,
        level: str,
        source: str,
        message: str,
        ref_id: str | None = None,
        timestamp: float | None = None,
    ) -> dict[str, Any]:
        ts = round(timestamp if timestamp is not None else time.time(), 6)
        cur = self._conn.execute(
            "INSERT INTO events (timestamp, level, source, message, ref_id) VALUES (?, ?, ?, ?, ?)",
            (ts, level, source, message, ref_id),
        )
        return {
            "id": int(cur.lastrowid),
            "timestamp": ts,
            "level": level,
            "source": source,
            "message": message,
            "ref_id": ref_id,
        }

    def reset(self) -> None:
        with self._lock:
            self._conn.executescript(
                """
                DELETE FROM txs;
                DELETE FROM channels;
                DELETE FROM blocks;
                DELETE FROM bb84_sessions;
                DELETE FROM chsh_runs;
                DELETE FROM covenants;
                DELETE FROM assets;
                DELETE FROM nodes;
                DELETE FROM events;
                DELETE FROM meta;
                """
            )
            self._conn.executemany(
                "INSERT INTO nodes (id, city, operator, lat, lon, balance, locked_balance, role) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                SEED_NODES,
            )
            self._conn.executemany(
                "INSERT INTO assets (id, name, kind, owner_node_id, status, active_channel_id) VALUES (?, ?, ?, ?, ?, ?)",
                SEED_ASSETS,
            )
            now = round(time.time(), 6)
            genesis_prev = "0" * 64
            genesis_merkle = compute_merkle_root([])
            genesis_hash = compute_block_hash(1, now, genesis_prev, genesis_merkle, 0)
            self._conn.execute(
                "INSERT INTO blocks (idx, timestamp, nonce, previous_hash, merkle_root, block_hash) VALUES (?, ?, ?, ?, ?, ?)",
                (1, now, 0, genesis_prev, genesis_merkle, genesis_hash),
            )
            self._conn.execute(
                """
                INSERT INTO covenants (
                    covenant_id, title, beneficiary_label, beneficiary_node_id,
                    underwriter_node_id, premium_chy, payout_chy, oracle_metric,
                    threshold_value, state, observed_value, outcome, created_at, resolved_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, NULL)
                """,
                (*SEED_COVENANT, now),
            )
            self._conn.executemany(
                "INSERT INTO meta (key, value) VALUES (?, ?)",
                [("seeded", "1"), ("woven_rewards_chy", "0.0")],
            )
            self.log_event(
                "quantum",
                "genesis",
                "QEL Control Plane initialized. Genesis block #1 woven with ETSI QKD 014 & WOTS+-SHA256 PQC support.",
                None,
                now,
            )
            self.log_event(
                "info",
                "network",
                "Weaver nodes online: Delhi, Zurich, San Francisco, Tokyo (+ LEO Satellite FSO relay).",
                None,
                now,
            )
            self.log_event(
                "quantum",
                "covenant",
                "Quantum Covenant seeded & escrowed: Anjali's Monsoon Crop Insurance (< 150 mm).",
                SEED_COVENANT[0],
                now,
            )
            self._conn.commit()
