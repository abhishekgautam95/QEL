"""Cryptographic helpers: SHA-256 Merkle proofs, QKD HMACs, and Post-Quantum WOTS+-SHA256."""

from __future__ import annotations

import hashlib
import hmac
import json
import secrets
from typing import Any

WOTS_W = 16
WOTS_MSG_CHAINS = 64
WOTS_CSUM_CHAINS = 3
WOTS_TOTAL_CHAINS = WOTS_MSG_CHAINS + WOTS_CSUM_CHAINS  # 67 chains


def sha256_hex(data: bytes | str) -> str:
    raw = data.encode("utf-8") if isinstance(data, str) else data
    return hashlib.sha256(raw).hexdigest()


def canonical_json(obj: Any) -> str:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"))


def compute_leaf_hash(entry: dict[str, Any]) -> str:
    """Hash the immutable commitment payload of a single transaction leg."""
    return sha256_hex(canonical_json(entry))


def compute_qkd_hmac(key_material_hex: str, payload: dict[str, Any]) -> str:
    """Authenticate a transaction channel commitment using distilled BB84/ETSI QKD key material."""
    key_bytes = bytes.fromhex(key_material_hex)
    msg_bytes = canonical_json(payload).encode("utf-8")
    return hmac.new(key_bytes, msg_bytes, hashlib.sha256).hexdigest()[:32]


def hkdf_sha256(ikm: bytes, salt: bytes, info: bytes, length: int = 32) -> bytes:
    """RFC 5869 HKDF with SHA-256."""
    prk = hmac.new(salt or b"\x00" * 32, ikm, hashlib.sha256).digest()
    okm = b""
    block = b""
    counter = 1
    while len(okm) < length:
        block = hmac.new(prk, block + info + bytes([counter]), hashlib.sha256).digest()
        okm += block
        counter += 1
    return okm[:length]


def hybrid_combine_keys(qkd_key: bytes, pqc_secret: bytes, context: str) -> bytes:
    """Concatenation combiner for a QKD key and a post-quantum KEM shared secret.

    Modeled on the CatKDF construction in ETSI TS 103 744: both secrets are
    length-prefixed, concatenated and fed to HKDF-SHA256 with a context-bound
    salt, so the output stays secret as long as *either* input remains secret.
    (Illustrative implementation; not a certified TS 103 744 module.)
    """

    def lp(b: bytes) -> bytes:
        return len(b).to_bytes(2, "big") + b

    ikm = lp(qkd_key) + lp(pqc_secret)
    salt = hashlib.sha256(f"QEL-HYBRID-SALT:{context}".encode("utf-8")).digest()
    info = b"QEL-HYBRID-CatKDF-v1:" + context.encode("utf-8")
    return hkdf_sha256(ikm, salt, info, 32)


def compute_merkle_root(leaf_hashes: list[str]) -> str:
    """Compute binary SHA-256 Merkle root (empty list hashes to GENESIS_EMPTY_MERKLE)."""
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


# ---------------------------------------------------------------------------
# Post-Quantum Hash-Based Signatures: Winternitz WOTS+-SHA256 (w=16, 67 chains)
# Core cryptographic primitive underlying NIST FIPS 205 (SLH-DSA / SPHINCS+)
# and RFC 8391 (XMSS). Quantum-resistant against Shor's algorithm.
# ---------------------------------------------------------------------------


def _wots_msg_digits(message: str) -> list[int]:
    """Map an arbitrary string to 64 base-16 message digits + 3 base-16 checksum digits."""
    digest_hex = sha256_hex(message)
    msg_digits = [int(ch, 16) for ch in digest_hex]
    csum = sum((WOTS_W - 1) - d for d in msg_digits)
    csum_hex = f"{csum:03x}"
    csum_digits = [int(ch, 16) for ch in csum_hex]
    return msg_digits + csum_digits


def _wots_chain(x_hex: str, start: int, steps: int, pub_seed: str, chain_idx: int) -> str:
    """Iterate domain-separated WOTS+-SHA256 hash chain `steps` times from `start`."""
    cur = x_hex
    for step in range(start, start + steps):
        cur = sha256_hex(f"WOTS16:{pub_seed}:{chain_idx}:{step}:{cur}")
    return cur


def pqc_keygen(secret_seed: str | None = None, pub_seed: str | None = None) -> dict[str, str]:
    """Generate a WOTS+-SHA256 post-quantum keypair (`public_key` = `<pub_seed>:<pk_root>`)."""
    sk_seed = secret_seed or secrets.token_hex(32)
    pk_seed = pub_seed or secrets.token_hex(16)
    pk_ends: list[str] = []
    for i in range(WOTS_TOTAL_CHAINS):
        sk_i = sha256_hex(f"WOTS16-SK:{sk_seed}:{pk_seed}:{i}")
        pk_ends.append(_wots_chain(sk_i, 0, WOTS_W - 1, pk_seed, i))
    pk_digest = sha256_hex(":".join(pk_ends))
    return {
        "algorithm": "WOTS+-SHA256",
        "secret_seed": sk_seed,
        "pub_seed": pk_seed,
        "public_key": f"{pk_seed}:{pk_digest}",
    }


def pqc_sign(message: str, secret_seed: str, pub_seed: str) -> list[str]:
    """Sign `message` into 67 WOTS+-SHA256 chain hashes."""
    digits = _wots_msg_digits(message)
    sig: list[str] = []
    for i, d in enumerate(digits):
        sk_i = sha256_hex(f"WOTS16-SK:{secret_seed}:{pub_seed}:{i}")
        sig.append(_wots_chain(sk_i, 0, d, pub_seed, i))
    return sig


def pqc_verify(message: str, signature: list[str], public_key: str) -> bool:
    """Verify a 67-chain WOTS+-SHA256 post-quantum signature against `<pub_seed>:<pk_root>`."""
    if not public_key or ":" not in public_key or len(signature) != WOTS_TOTAL_CHAINS:
        return False
    pub_seed, expected_digest = public_key.split(":", 1)
    if not pub_seed or len(expected_digest) != 64:
        return False
    digits = _wots_msg_digits(message)
    derived_ends: list[str] = []
    for i, d in enumerate(digits):
        sig_i = signature[i]
        if not isinstance(sig_i, str) or len(sig_i) != 64:
            return False
        derived_ends.append(_wots_chain(sig_i, d, (WOTS_W - 1) - d, pub_seed, i))
    derived_digest = sha256_hex(":".join(derived_ends))
    return hmac.compare_digest(derived_digest, expected_digest)
