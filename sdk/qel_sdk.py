"""QEL Python SDK — Zero-dependency client for the QEL Control Plane, ETSI GS QKD 014 & WOTS+ PQC.

Supports Python 3.10+ using standard-library `urllib`, `hashlib`, `json`, and `secrets`,
or an optional FastAPI/HTTPX client instance for in-process testing.
"""

from __future__ import annotations

import hashlib
import json
import secrets
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from typing import Any

WOTS_W = 16
WOTS_MSG_CHAINS = 64
WOTS_CSUM_CHAINS = 3
WOTS_TOTAL_CHAINS = WOTS_MSG_CHAINS + WOTS_CSUM_CHAINS


def _sha256_hex(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _wots_digits(message: str) -> list[int]:
    digest = _sha256_hex(message)
    msg_d = [int(ch, 16) for ch in digest]
    csum = sum((WOTS_W - 1) - d for d in msg_d)
    csum_d = [int(ch, 16) for ch in f"{csum:03x}"]
    return msg_d + csum_d


def _wots_chain(x_hex: str, start: int, steps: int, pub_seed: str, idx: int) -> str:
    cur = x_hex
    for step in range(start, start + steps):
        cur = _sha256_hex(f"WOTS16:{pub_seed}:{idx}:{step}:{cur}")
    return cur


@dataclass
class QELPqcKeypair:
    """Client-side Winternitz WOTS+-SHA256 one-time post-quantum keypair."""

    secret_seed: str
    pub_seed: str
    public_key: str

    @classmethod
    def generate(cls) -> "QELPqcKeypair":
        sk = secrets.token_hex(32)
        pk_s = secrets.token_hex(16)
        ends = [
            _wots_chain(_sha256_hex(f"WOTS16-SK:{sk}:{pk_s}:{i}"), 0, WOTS_W - 1, pk_s, i)
            for i in range(WOTS_TOTAL_CHAINS)
        ]
        return cls(secret_seed=sk, pub_seed=pk_s, public_key=f"{pk_s}:{_sha256_hex(':'.join(ends))}")

    def sign_transfer(self, sender_id: str, recipient_id: str, amount: float) -> dict[str, Any]:
        nonce = secrets.token_hex(8)
        msg = f"QEL-TRANSFER:{sender_id}:{recipient_id}:{float(amount):.4f}:{nonce}"
        digits = _wots_digits(msg)
        sig = [
            _wots_chain(
                _sha256_hex(f"WOTS16-SK:{self.secret_seed}:{self.pub_seed}:{i}"),
                0,
                d,
                self.pub_seed,
                i,
            )
            for i, d in enumerate(digits)
        ]
        return {
            "pqc_public_key": self.public_key,
            "pqc_message": msg,
            "pqc_signature": sig,
        }


class QELClientError(RuntimeError):
    def __init__(self, status_code: int, detail: str) -> None:
        super().__init__(f"QEL API HTTP {status_code}: {detail}")
        self.status_code = status_code
        self.detail = detail


class QELClient:
    """Enterprise & research Python SDK for QEL Digital Twin & ETSI QKD 014 Control Plane."""

    def __init__(
        self,
        base_url: str = "http://127.0.0.1:8000",
        workspace: str = "default",
        http_client: Any | None = None,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.workspace = workspace
        self._http_client = http_client

    def _headers(self) -> dict[str, str]:
        hdrs = {"Content-Type": "application/json"}
        if self.workspace and self.workspace != "default":
            hdrs["X-QEL-Workspace"] = self.workspace
        return hdrs

    def _request(self, method: str, path: str, body: dict[str, Any] | None = None, raw_text: bool = False) -> Any:
        if self._http_client is not None:
            res = self._http_client.request(method, path, json=body, headers=self._headers())
            if res.status_code >= 400:
                detail = res.text
                try:
                    detail = res.json().get("detail", detail)
                except Exception:
                    pass
                raise QELClientError(res.status_code, str(detail))
            return res.text if raw_text else res.json()

        url = f"{self.base_url}{path}"
        payload = json.dumps(body).encode("utf-8") if body is not None else None
        req = urllib.request.Request(url, data=payload, headers=self._headers(), method=method)
        try:
            with urllib.request.urlopen(req, timeout=15) as resp:
                raw = resp.read().decode("utf-8")
                return raw if raw_text else json.loads(raw)
        except urllib.error.HTTPError as exc:
            err_body = exc.read().decode("utf-8", errors="replace")
            try:
                err_body = json.loads(err_body).get("detail", err_body)
            except Exception:
                pass
            raise QELClientError(exc.code, str(err_body)) from exc

    def health(self) -> dict[str, Any]:
        return self._request("GET", "/api/health")

    def snapshot(self) -> dict[str, Any]:
        return self._request("GET", "/api/snapshot")

    # --- ETSI GS QKD 014 Key Management ---

    def etsi_status(self, master_sae: str, slave_sae: str) -> dict[str, Any]:
        q = urllib.parse.urlencode({"master_sae_id": master_sae})
        return self._request("GET", f"/api/v1/keys/{urllib.parse.quote(slave_sae)}/status?{q}")

    def etsi_enc_keys(
        self,
        master_sae: str,
        slave_sae: str,
        number: int = 1,
        transport_mode: str = "leo_satellite",
    ) -> dict[str, Any]:
        q = urllib.parse.urlencode({"master_sae_id": master_sae})
        return self._request(
            "POST",
            f"/api/v1/keys/{urllib.parse.quote(slave_sae)}/enc_keys?{q}",
            {"number": number, "size": 256, "transport_mode": transport_mode},
        )

    def etsi_dec_keys(self, master_sae: str, slave_sae: str, key_ids: list[str]) -> dict[str, Any]:
        q = urllib.parse.urlencode({"slave_sae_id": slave_sae})
        return self._request(
            "POST",
            f"/api/v1/keys/{urllib.parse.quote(master_sae)}/dec_keys?{q}",
            {"key_IDs": [{"key_ID": kid} for kid in key_ids]},
        )

    # --- Quantum Channels, BB84 & Post-Quantum Transfers ---

    def run_bb84(
        self,
        sender_id: str,
        recipient_id: str,
        num_qubits: int = 64,
        transport_mode: str = "leo_satellite",
        realistic_optics: bool = True,
        eve_present: bool = False,
    ) -> dict[str, Any]:
        return self._request(
            "POST",
            "/api/bb84",
            {
                "sender_id": sender_id,
                "recipient_id": recipient_id,
                "num_qubits": num_qubits,
                "transport_mode": transport_mode,
                "realistic_optics": realistic_optics,
                "eve_present": eve_present,
                "eve_intercept_rate": 1.0 if eve_present else 0.0,
            },
        )

    def transfer_pqc(
        self,
        sender_id: str,
        recipient_id: str,
        amount: float,
        transport_mode: str = "leo_satellite",
        bind_qkd: bool = True,
        measure_mode: str | None = "force_00",
    ) -> dict[str, Any]:
        """Execute a full WOTS+-SHA256 PQC-signed (+ optional one-time BB84 HMAC) transfer."""
        qkd_id = None
        if bind_qkd:
            qkd = self.run_bb84(sender_id, recipient_id, transport_mode=transport_mode)
            if qkd["status"] == "secure":
                qkd_id = qkd["session_id"]

        kp = QELPqcKeypair.generate()
        pqc_bundle = kp.sign_transfer(sender_id, recipient_id, amount)
        created = self._request(
            "POST",
            "/api/channels",
            {
                "sender_id": sender_id,
                "recipient_id": recipient_id,
                "amount": amount,
                "theta_deg": 90.0,
                "transport_mode": transport_mode,
                "qkd_session_id": qkd_id,
                "auto_mine": True,
                **pqc_bundle,
            },
        )
        if measure_mode is not None:
            ch_id = created["channel"]["channel_id"]
            measured = self._request("POST", "/api/channels/measure", {"channel_id": ch_id, "mode": measure_mode})
            return measured
        return created

    # --- CHSH, OpenQASM 3.0 & Enterprise Compliance ---

    def run_chsh(
        self,
        sender_id: str,
        recipient_id: str,
        transport_mode: str = "leo_satellite",
        theta_deg: float = 90.0,
        shots_per_setting: int = 600,
    ) -> dict[str, Any]:
        return self._request(
            "POST",
            "/api/chsh",
            {
                "sender_id": sender_id,
                "recipient_id": recipient_id,
                "theta_deg": theta_deg,
                "shots_per_setting": shots_per_setting,
                "use_repeaters": transport_mode == "repeater_mesh",
                "transport_mode": transport_mode,
            },
        )

    def export_chsh_qasm(self, theta_deg: float = 90.0) -> dict[str, Any]:
        return self._request("GET", f"/api/qasm/chsh?theta_deg={float(theta_deg)}")

    def compliance_report(self) -> dict[str, Any]:
        return self._request("GET", "/api/compliance/report")

    def compliance_markdown(self) -> str:
        return self._request("GET", "/api/export/compliance.md", raw_text=True)

    def run_e91(
        self,
        sender_id: str,
        recipient_id: str,
        num_pairs: int = 240,
        transport_mode: str = "leo_satellite",
        eve_present: bool = False,
    ) -> dict[str, Any]:
        return self._request(
            "POST",
            "/api/e91",
            {
                "sender_id": sender_id,
                "recipient_id": recipient_id,
                "num_pairs": num_pairs,
                "transport_mode": transport_mode,
                "eve_present": eve_present,
                "eve_intercept_rate": 1.0 if eve_present else 0.0,
            },
        )

    def weather_oracle(self, node_id: str, live: bool = True) -> dict[str, Any]:
        q = "true" if live else "false"
        return self._request("GET", f"/api/oracle/weather/{urllib.parse.quote(node_id)}?live={q}")

    def decoy_analysis(
        self,
        sender_id: str,
        recipient_id: str,
        transport_mode: str = "leo_satellite",
        mu: float = 0.5,
        nu: float = 0.1,
        pns_attack: bool = False,
    ) -> dict[str, Any]:
        """Run weak+vacuum decoy-state BB84 analysis with optional PNS attack simulation."""
        return self._request(
            "POST",
            "/api/qkd/decoy-analysis",
            {
                "sender_id": sender_id,
                "recipient_id": recipient_id,
                "transport_mode": transport_mode,
                "mu": mu,
                "nu": nu,
                "pns_attack": pns_attack,
            },
        )

    def etsi_hybrid_key(
        self,
        master_sae: str,
        slave_sae: str,
        transport_mode: str = "leo_satellite",
        pqc_shared_secret_hex: str | None = None,
    ) -> dict[str, Any]:
        """Derive a hybrid QKD + PQC key via the ETSI TS 103 744-inspired CatKDF combiner."""
        q = urllib.parse.urlencode({"master_sae_id": master_sae})
        body: dict[str, Any] = {"transport_mode": transport_mode}
        if pqc_shared_secret_hex is not None:
            body["pqc_shared_secret_hex"] = pqc_shared_secret_hex
        return self._request(
            "POST",
            f"/api/v1/keys/{urllib.parse.quote(slave_sae)}/hybrid_key?{q}",
            body,
        )

    def corridor_benchmark(self, trials: int = 12, shots_per_setting: int = 200) -> dict[str, Any]:
        """Run Monte-Carlo CHSH and decoy-state BB84 benchmarks across all corridors and transports."""
        q = urllib.parse.urlencode({"trials": int(trials), "shots_per_setting": int(shots_per_setting)})
        return self._request("GET", f"/api/benchmark/corridors?{q}")

    def copilot(self, question: str, history: list[dict[str, str]] | None = None) -> dict[str, Any]:
        """Ask the QEL AI Copilot (Gemini when GEMINI_API_KEY is set, else local telemetry analyzer)."""
        return self._request(
            "POST",
            "/api/ai/copilot",
            {"question": question, "history": history or []},
        )

    def triage(self) -> dict[str, Any]:
        """Run anomaly & attack triage across recent QKD sessions, CHSH runs, and ledger blocks."""
        return self._request("GET", "/api/ai/triage")
