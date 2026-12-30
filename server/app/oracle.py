"""Live Post-Quantum Signed Satellite / Open-Meteo Weather Oracle for Quantum Covenants.

Queries real 30-day cumulative precipitation (mm) at a Weaver hub's geographic
(lat, lon) coordinates via Open-Meteo's public meteorological API (with deterministic
climatological fallback in air-gapped or offline environments) and signs the observation
with a 67-chain Winternitz WOTS+-SHA256 Post-Quantum Oracle Attestation.
"""

from __future__ import annotations

import json
import math
import time
import urllib.request

from .crypto import pqc_keygen, pqc_sign, pqc_verify


def _climatology_fallback_mm(lat: float, lon: float) -> float:
    """Deterministic regional 30-day rainfall baseline (mm) when offline."""
    # Tropical / monsoon belt peaks near |lat| ~ 15-28 deg
    lat_factor = math.exp(-((abs(lat) - 22.0) ** 2) / 420.0)
    lon_mod = 0.85 + 0.30 * math.sin(math.radians(lon))
    return round(max(12.0, min(280.0, 118.0 * lat_factor * lon_mod)), 2)


def fetch_signed_weather_oracle(
    node_id: str,
    city: str,
    lat: float,
    lon: float,
    allow_network: bool = True,
) -> dict[str, object]:
    """Fetch 30-day cumulative precipitation (mm) and attach a WOTS+-SHA256 PQC attestation."""
    rainfall_mm: float | None = None
    source = "climatology-fallback"

    if allow_network:
        url = (
            "https://api.open-meteo.com/v1/forecast"
            f"?latitude={lat:.4f}&longitude={lon:.4f}"
            "&daily=precipitation_sum&past_days=30&forecast_days=1&timezone=UTC"
        )
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "QEL-Oracle/3.4"})
            with urllib.request.urlopen(req, timeout=3.5) as resp:
                data = json.loads(resp.read().decode("utf-8"))
                vals = data.get("daily", {}).get("precipitation_sum", [])
                numeric = [float(v) for v in vals if v is not None]
                if numeric:
                    rainfall_mm = round(sum(numeric), 2)
                    source = "open-meteo-live"
        except Exception:
            rainfall_mm = None

    if rainfall_mm is None:
        rainfall_mm = _climatology_fallback_mm(lat, lon)

    ts = round(time.time(), 3)
    kp = pqc_keygen()
    payload_msg = f"QEL-ORACLE:{node_id}:{lat:.4f},{lon:.4f}:rainfall_30d_mm={rainfall_mm:.2f}:src={source}:ts={ts}"
    sig = pqc_sign(payload_msg, kp["secret_seed"], kp["pub_seed"])
    verified = pqc_verify(payload_msg, sig, kp["public_key"])

    return {
        "node_id": node_id,
        "city": city,
        "lat": lat,
        "lon": lon,
        "rainfall_30d_mm": rainfall_mm,
        "source": source,
        "timestamp": ts,
        "pqc_algorithm": "WOTS+-SHA256",
        "pqc_public_key": kp["public_key"],
        "pqc_message": payload_msg,
        "pqc_signature_preview": f"{sig[0][:16]}…{sig[-1][:16]}",
        "pqc_verified": verified,
    }
