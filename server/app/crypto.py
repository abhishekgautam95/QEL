"""Cryptographic helpers: canonical SHA-256 hashing, Merkle roots, and proofs."""

from __future__ import annotations

import hashlib
import json
from typing import Any


def sha256_hex(data: bytes | str) -> str:
    raw = data.encode("utf-8") if isinstance(data, str) else data
    return hashlib.sha256(raw).hexdigest()


def canonical_json(obj: Any) -> str:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"))


def compute_leaf_hash(entry: dict[str, Any]) -> str:
    """Hash the immutable commitment payload of a single transaction leg."""
    return sha256_hex(canonical_json(entry))


def compute_merkle_root(leaf_hashes: list[str]) -> str:
    """Compute binary SHA-256 Merkle root (empty list hashes to sha256(''))."""
    if not leaf_hashes:
        return sha256_hex("GENESIS_EMPTY_MERKLE")
    level = list(leaf_hashes)
    while len(level) > 1:
        if len(level) % 2 == 1:
            level.append(level[-1])
        next_level: list[str] = []
        for i in range(0, len(level), 2):
            next_level.append(sha256_hex(f"{level[i]}:{level[i + 1]}"))
        level = next_level
    return level[0]


def generate_merkle_proof(leaf_hashes: list[str], target_index: int) -> list[dict[str, str]]:
    """Return sibling hashes with side ('left' | 'right') to verify a leaf against the root."""
    if not leaf_hashes or target_index < 0 or target_index >= len(leaf_hashes):
        return []
    proof: list[dict[str, str]] = []
    idx = target_index
    level = list(leaf_hashes)
    while len(level) > 1:
        if len(level) % 2 == 1:
            level.append(level[-1])
        if idx % 2 == 0:
            proof.append({"side": "right", "hash": level[idx + 1]})
        else:
            proof.append({"side": "left", "hash": level[idx - 1]})
        level = [sha256_hex(f"{level[i]}:{level[i + 1]}") for i in range(0, len(level), 2)]
        idx //= 2
    return proof


def verify_merkle_proof(leaf_hash: str, proof: list[dict[str, str]], root: str) -> bool:
    current = leaf_hash
    for step in proof:
        if step["side"] == "right":
            current = sha256_hex(f"{current}:{step['hash']}")
        else:
            current = sha256_hex(f"{step['hash']}:{current}")
    return current == root


def compute_block_hash(
    index: int,
    timestamp: float,
    previous_hash: str,
    merkle_root: str,
    nonce: int,
) -> str:
    header = {
        "index": index,
        "timestamp": round(timestamp, 6),
        "previous_hash": previous_hash,
        "merkle_root": merkle_root,
        "nonce": nonce,
    }
    return sha256_hex(canonical_json(header))
