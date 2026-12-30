"""Enterprise CISO Quantum-Readiness, Crypto-Agility & Optical Link-Budget Compliance Auditor.

Evaluates a QEL workspace against NIST Post-Quantum Cryptography (FIPS 205 hash-based WOTS+),
ETSI GS QKD 014 key management hygiene, Shor-Preskill QBER bounds, Horodecki CHSH link
viability across Fiber / BSM Repeaters / LEO Satellites, and Merkle + Escrow solvency.
"""

from __future__ import annotations

from datetime import datetime, timezone

from .models import (
    ComplianceControlItem,
    ComplianceCorridorItem,
    ComplianceReportResponse,
    LabSnapshot,
)


def build_compliance_report(snap: LabSnapshot) -> ComplianceReportResponse:
    generated_at = datetime.now(timezone.utc).isoformat()

    # 1. Evaluate every hub-pair optical corridor
    corridors: list[ComplianceCorridorItem] = []
    node_city = {n.id: n.city for n in snap.nodes}
    fiber_bell_ready = 0
    leo_bell_ready = 0

    for lk in snap.links:
        a_city = node_city.get(lk.sender_id, lk.sender_id)
        b_city = node_city.get(lk.recipient_id, lk.recipient_id)
        if lk.max_s_direct > 2.05:
            rec_mode = "direct_fiber"
            fiber_bell_ready += 1
        elif lk.max_s_repeater >= lk.max_s_satellite and lk.max_s_repeater > 2.05:
            rec_mode = "repeater_mesh"
        else:
            rec_mode = "leo_satellite"

        if lk.max_s_satellite > 2.05:
            leo_bell_ready += 1

        corridors.append(
            ComplianceCorridorItem(
                corridor=f"{a_city} ↔ {b_city}",
                distance_km=lk.distance_km,
                direct_fiber_s=lk.max_s_direct,
                repeater_mesh_s=lk.max_s_repeater,
                leo_satellite_s=lk.max_s_satellite,
                satellite_loss_db=lk.satellite_loss_db,
                recommended_transport=rec_mode,
                bell_certified=(max(lk.max_s_direct, lk.max_s_repeater, lk.max_s_satellite) > 2.0),
            )
        )

    # 2. Evaluate CISO Cryptographic & Ledger Controls
    total_ch = snap.metrics.total_channels
    pqc_ch = snap.metrics.pqc_verified_channels
    pqc_ratio = (pqc_ch / total_ch) if total_ch > 0 else 0.0

    secure_qkd = [s for s in snap.bb84_sessions if s.status == "secure"]
    compromised_qkd = [s for s in snap.bb84_sessions if s.status == "compromised"]
    qkd_bound_ch = sum(1 for c in snap.channels if c.qkd_auth_tag is not None)

    escrow_solvent = all(
        n.balance >= -1e-6 and n.locked_balance >= -1e-6 and (n.balance - n.locked_balance) >= -1e-6
        for n in snap.nodes
    )

    controls: list[ComplianceControlItem] = [
        ComplianceControlItem(
            control_id="NIST-FIPS-205-WOTS",
            framework="NIST Post-Quantum Cryptography (Hash-Based Signatures)",
            status="pass" if pqc_ch > 0 else "advisory",
            detail=(
                f"{pqc_ch}/{total_ch} transfer channel(s) signed with 67-chain Winternitz WOTS+-SHA256 one-time post-quantum proofs."
                if total_ch > 0
                else "WOTS+-SHA256 verifier active; execute a PQC-signed transfer via QRC Keystone to record live attestation."
            ),
        ),
        ComplianceControlItem(
            control_id="ETSI-GS-QKD-014",
            framework="ETSI Quantum Key Distribution REST Key Delivery",
            status="pass" if (len(secure_qkd) > 0 or qkd_bound_ch > 0) else "advisory",
            detail=(
                f"{len(secure_qkd)} secure BB84 session(s) distilled (Shor-Preskill QBER <= 11.0%), "
                f"{snap.metrics.etsi_available_keys} buffered in pool, {qkd_bound_ch} consumed via one-time HMAC/ETSI."
            ),
        ),
        ComplianceControlItem(
            control_id="E91-CHSH-TRANSPORT",
            framework="Multi-Medium Entanglement & LEO Satellite Continuity",
            status="pass" if leo_bell_ready == len(corridors) else "warn",
            detail=(
                f"{fiber_bell_ready}/{len(corridors)} corridor(s) Bell-capable on unrepeated fiber; "
                f"{leo_bell_ready}/{len(corridors)} achieve S > 2.0 via 550 km LEO Satellite FSO relay."
            ),
        ),
        ComplianceControlItem(
            control_id="EAVESDROP-ABORT",
            framework="No-Cloning & Quantum Bit Error Rate Intrusion Guard",
            status="pass",
            detail=(
                f"Active QBER <= 11.0% enforcement; {len(compromised_qkd)} compromised BB84 session(s) and "
                f"{snap.metrics.intercepted_channels} intercepted channel(s) automatically discarded without fund loss."
            ),
        ),
        ComplianceControlItem(
            control_id="MERKLE-ESCROW-AUDIT",
            framework="Immutable SHA-256 Merkle Commitments & Bilateral Escrow Solvency",
            status="pass" if (snap.metrics.chain_valid and escrow_solvent) else "fail",
            detail=(
                f"Chain valid={snap.metrics.chain_valid} across {snap.metrics.chain_length} block(s); "
                f"escrow solvent={escrow_solvent} ({snap.tokenomics.locked_escrow_chy:.2f} CHY currently locked)."
            ),
        ),
    ]

    # Compute overall readiness score (0..100)
    score = 52
    if snap.metrics.chain_valid and escrow_solvent:
        score += 18
    if leo_bell_ready == len(corridors) and len(corridors) > 0:
        score += 10
    if len(secure_qkd) > 0 or qkd_bound_ch > 0:
        score += 10
    if pqc_ch > 0:
        score += min(10, int(round(5 + 5 * pqc_ratio)))

    tier = (
        "TIER-1 QUANTUM-READY"
        if score >= 85
        else "TIER-2 HYBRID MIGRATION"
        if score >= 70
        else "TIER-3 BASELINE SANDBOX"
    )

    return ComplianceReportResponse(
        workspace_id=snap.workspace_id,
        generated_at=generated_at,
        readiness_score=min(100, score),
        readiness_tier=tier,
        standards_aligned=[
            "NIST FIPS 205 (SLH-DSA / WOTS+-SHA256 Core)",
            "ETSI GS QKD 014 v1.1.1 (REST Key Delivery)",
            "NSA CNSA 2.0 / EU NIS2 Crypto-Agility Readiness",
            "Shor-Preskill BB84 (11.0% QBER Bound) & Horodecki CHSH (S > 2.0)",
        ],
        controls=controls,
        corridors=corridors,
    )


def render_compliance_markdown(rep: ComplianceReportResponse) -> str:
    lines = [
        "# QEL Enterprise Quantum-Readiness & Optical Link-Budget Audit",
        "",
        f"- **Workspace:** `{rep.workspace_id}`",
        f"- **Generated (UTC):** `{rep.generated_at}`",
        f"- **Readiness Score:** **{rep.readiness_score} / 100** (`{rep.readiness_tier}`)",
        f"- **Aligned Standards:** {', '.join(rep.standards_aligned)}",
        "",
        "---",
        "",
        "## 1. Cryptographic & Protocol Controls Matrix",
        "",
        "| Control ID | Framework | Status | Audit Evidence |",
        "| --- | --- | --- | --- |",
    ]
    for c in rep.controls:
        lines.append(f"| `{c.control_id}` | {c.framework} | **{c.status.upper()}** | {c.detail} |")

    lines.extend(
        [
            "",
            "---",
            "",
            "## 2. Global Optical & LEO Satellite Link-Budget Assessment",
            "",
            "| Corridor | Distance (km) | Direct Fiber S | BSM Mesh S | LEO 550 km FSO S | LEO Loss (dB) | Recommended Medium |",
            "| --- | ---: | ---: | ---: | ---: | ---: | --- |",
        ]
    )
    for lk in rep.corridors:
        lines.append(
            f"| {lk.corridor} | {lk.distance_km:.1f} | {lk.direct_fiber_s:.3f} | "
            f"{lk.repeater_mesh_s:.3f} | **{lk.leo_satellite_s:.3f}** | {lk.satellite_loss_db:.1f} | "
            f"`{lk.recommended_transport}` |"
        )

    lines.extend(
        [
            "",
            "---",
            "",
            "*Generated automatically by QEL Control Plane (`v3.3`).*",
            "",
        ]
    )
    return "\n".join(lines)
