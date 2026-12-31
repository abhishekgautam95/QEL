"""QEL Copilot — Live telemetry-grounded AI assistant with Gemini + offline fallback.

Uses the Gemini REST API (`generateContent`) via stdlib `urllib.request` when
`GEMINI_API_KEY` is configured (zero extra required dependencies). Whenever no
API key is set or the upstream request fails, it falls back seamlessly to a
deterministic local analyzer grounded in the active workspace's live state.
"""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from typing import Any

from .compliance import build_compliance_report
from .quantum import analyze_decoy_state_bb84, estimate_optical_link_metrics, resolve_link_transport

DEFAULT_GEMINI_MODEL = "gemini-2.5-flash"


def _build_context_summary(engine: Any) -> tuple[dict[str, Any], str]:
    snap = engine.snapshot()
    compliance = build_compliance_report(snap)
    nodes = [n.model_dump() for n in snap.nodes]

    # Pre-check decoy-state rescue corridors (best few for concise grounding)
    decoy_highlights: list[dict[str, Any]] = []
    for i in range(len(nodes)):
        for j in range(i + 1, len(nodes)):
            a, b = nodes[i]["id"], nodes[j]["id"]
            for mode in ("repeater_mesh", "leo_satellite"):
                link = resolve_link_transport(nodes, a, b, mode)
                hops = max(1, len(link["route"]) - 1)
                opt = estimate_optical_link_metrics(link["distance_km"], mode, hops)
                d = analyze_decoy_state_bb84(opt["link_loss_db"])
                if d["secure_bps_decoy"] > 0:
                    decoy_highlights.append(
                        {
                            "corridor": f"{nodes[i]['city']} ↔ {nodes[j]['city']}",
                            "mode": mode,
                            "loss_db": opt["link_loss_db"],
                            "decoy_bps": d["secure_bps_decoy"],
                            "gllp_bps": d["secure_bps_gllp"],
                        }
                    )

    latest_chsh = [
        {
            "corridor": f"{r.sender_id} ↔ {r.recipient_id}",
            "mode": r.transport_mode,
            "s_exp": r.s_exp,
            "bell_violated": r.bell_violated,
            "p": r.depolarizing_p,
        }
        for r in snap.chsh_runs[:5]
    ]
    latest_qkd = [
        {
            "protocol": s.protocol,
            "corridor": f"{s.sender_id} ↔ {s.recipient_id}",
            "mode": s.transport_mode,
            "qber": s.qber,
            "chsh_s": s.chsh_s,
            "status": s.status,
            "eve_present": s.eve_present,
        }
        for s in snap.bb84_sessions[:6]
    ]
    city_by_id = {n["id"]: n["city"] for n in nodes}
    link_summary = [
        {
            "corridor": f"{city_by_id.get(l.sender_id, l.sender_id)} ↔ {city_by_id.get(l.recipient_id, l.recipient_id)}",
            "distance_km": l.distance_km,
            "fiber_p": l.noise_direct_p,
            "repeater_p": l.noise_repeater_p,
            "satellite_p": l.noise_satellite_p,
            "satellite_loss_db": l.satellite_loss_db,
        }
        for l in snap.links[:10]
    ]

    ctx = {
        "workspace_id": snap.workspace_id,
        "chain_valid": snap.metrics.chain_valid,
        "chain_length": snap.metrics.chain_length,
        "total_channels": snap.metrics.total_channels,
        "pqc_verified_channels": snap.metrics.pqc_verified_channels,
        "intercepted_channels": snap.metrics.intercepted_channels,
        "bb84_runs": snap.metrics.bb84_runs,
        "bb84_compromised": snap.metrics.bb84_compromised,
        "etsi_available_keys": snap.metrics.etsi_available_keys,
        "compliance_score": compliance.readiness_score,
        "compliance_tier": compliance.readiness_tier,
        "compliance_gaps": [
            {"id": c.control_id, "status": c.status, "detail": c.detail}
            for c in compliance.controls
            if c.status != "pass"
        ],
        "decoy_positive_corridors": decoy_highlights,
        "latest_chsh": latest_chsh,
        "latest_qkd": latest_qkd,
        "links": link_summary,
        "circulating_chy": snap.tokenomics.circulating_chy,
        "locked_escrow_chy": snap.tokenomics.locked_escrow_chy,
    }
    text = json.dumps(ctx, indent=2)
    return ctx, text


def _call_gemini(question: str, context_json: str, history: list[dict[str, str]]) -> tuple[str, str] | None:
    api_key = os.environ.get("GEMINI_API_KEY", "").strip()
    if not api_key:
        return None
    model = os.environ.get("QEL_GEMINI_MODEL", DEFAULT_GEMINI_MODEL).strip() or DEFAULT_GEMINI_MODEL
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={api_key}"

    system_instruction = (
        "You are QEL Copilot, a concise quantum-networking and post-quantum security engineer embedded in the "
        "QEL v3.6 Control Plane. Answer strictly using the live workspace telemetry JSON below. Cite concrete "
        "numbers (S values, dB loss, QBER, bps, readiness score). Remind users briefly that quantum channels are "
        "simulated while WOTS+-SHA256, HKDF/CatKDF, HMAC-SHA256, and Merkle proofs are real crypto. Keep replies "
        "under 140 words unless asked for detail.\n\nLIVE TELEMETRY:\n"
        f"{context_json}"
    )

    contents: list[dict[str, Any]] = []
    for turn in history[-6:]:
        role = "model" if turn.get("role") == "assistant" else "user"
        text = (turn.get("content") or "").strip()
        if text:
            contents.append({"role": role, "parts": [{"text": text}]})
    contents.append({"role": "user", "parts": [{"text": question}]})

    payload = {
        "system_instruction": {"parts": [{"text": system_instruction}]},
        "contents": contents,
        "generationConfig": {"temperature": 0.25, "maxOutputTokens": 400},
    }
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        parts = data["candidates"][0]["content"]["parts"]
        answer = "".join(p.get("text", "") for p in parts).strip()
        if answer:
            return answer, model
    except (urllib.error.URLError, KeyError, IndexError, json.JSONDecodeError, TimeoutError):
        return None
    return None


def _suggest_actions(question: str) -> list[dict[str, str]]:
    q = question.lower()
    actions: list[dict[str, str]] = []
    if any(k in q for k in ("decoy", "pns", "photon", "split", "gllp", "loss")):
        actions.append({"label": "Analyze Decoy (Delhi↔Tokyo)", "action": "decoy_delhi_tokyo"})
    if any(k in q for k in ("hybrid", "catkdf", "pqc", "etsi", "key", "kem")):
        actions.append({"label": "Derive Hybrid CatKDF Key", "action": "hybrid_delhi_zurich"})
    if any(k in q for k in ("chsh", "bell", "benchmark", "corridor", "fiber", "leo", "satellite")):
        actions.append({"label": "Run Corridor Benchmark", "action": "benchmark_corridors"})
    if any(k in q for k in ("compliance", "audit", "ciso", "score", "chain", "merkle")):
        actions.append({"label": "Open Merkle & Audit Tab", "action": "tab_ledger"})
    if not actions:
        actions = [
            {"label": "Run Corridor Benchmark", "action": "benchmark_corridors"},
            {"label": "Analyze Decoy (Delhi↔Tokyo)", "action": "decoy_delhi_tokyo"},
        ]
    return actions[:3]


def _local_analyze(question: str, ctx: dict[str, Any]) -> str:
    q = question.lower()

    if any(k in q for k in ("decoy", "pns", "photon", "gllp")):
        pos = ctx["decoy_positive_corridors"]
        if pos:
            top = pos[0]
            return (
                f"Under the GYS detector model, **{top['corridor']}** over **{top['mode']}** "
                f"({top['loss_db']:.2f} dB loss) is the standout decoy-state rescue link: "
                f"**{top['decoy_bps']:.1f} bps** with weak+vacuum decoys vs **{top['gllp_bps']:.1f} bps** "
                f"without decoys (GLLP). Toggle **PNS** in the QKD tab to verify that Eve blocking single-photon "
                f"pulses collapses the decoy gain ratio and triggers an abort."
            )
        return (
            "No corridor currently clears the GYS dark-count cutoff for positive asymptotic decoy-state key rate. "
            "Use **Repeater Mesh** or shorter links to lower channel loss below ~29 dB, or switch to **E91 DI-QKD** "
            "over LEO satellite for entanglement-certified key experiments."
        )

    if any(k in q for k in ("compliance", "audit", "ciso", "readiness", "gap")):
        gaps = ctx["compliance_gaps"]
        gap_txt = (
            "; ".join(f"{g['id']} ({g['status']})" for g in gaps[:3])
            if gaps
            else "no open control gaps"
        )
        return (
            f"Workspace `{ctx['workspace_id']}` scores **{ctx['compliance_score']}/100** "
            f"(**{ctx['compliance_tier']}**). Ledger integrity is **{'VALID' if ctx['chain_valid'] else 'INVALID'}** "
            f"across **{ctx['chain_length']}** block(s) with **{ctx['pqc_verified_channels']}** WOTS+ PQC-verified "
            f"channel(s). Items to review: {gap_txt}."
        )

    if any(k in q for k in ("chsh", "bell", "fiber", "leo", "satellite", "repeater", "bsm")):
        links = ctx["links"]
        if links:
            worst = max(links, key=lambda l: l["distance_km"])
            s_fiber = round(2.8284 * (1 - worst["fiber_p"]), 2)
            s_bsm = round(2.8284 * (1 - worst["repeater_p"]), 2)
            s_leo = round(2.8284 * (1 - worst["satellite_p"]), 2)
            return (
                f"On the longest corridor (**{worst['corridor']}**, {worst['distance_km']:.0f} km), "
                f"expected Horodecki CHSH S is **{s_fiber}** on unrepeated fiber (noise p={worst['fiber_p']:.2f}), "
                f"**{s_bsm}** on Dijkstra BSM repeaters (p={worst['repeater_p']:.2f}), and **{s_leo}** via "
                f"550 km LEO FSO (p={worst['satellite_p']:.2f}, {worst['satellite_loss_db']:.1f} dB). "
                f"Only links with **S > 2.0** certify entanglement. Click **Run Corridor Benchmark** in the Bell tab "
                f"for Monte-Carlo pass rates."
            )

    if any(k in q for k in ("hybrid", "catkdf", "etsi", "pqc", "wots", "key")):
        return (
            f"You have **{ctx['etsi_available_keys']}** unconsumed BB84/E91 session key(s) in the ETSI GS QKD 014 "
            f"buffer and **{ctx['pqc_verified_channels']}** WOTS+-SHA256 verified channel(s). "
            f"Use `POST /api/v1/keys/{{slave_sae_id}}/hybrid_key` (or **Hybrid CatKDF** in the QKD tab) to combine "
            f"a fresh 256-bit QKD key with a client-supplied or simulated PQC KEM secret via HKDF-SHA256 CatKDF."
        )

    if any(k in q for k in ("eve", "attack", "qber", "e91", "bb84", "compromis")):
        recent = ctx["latest_qkd"]
        if recent:
            r = recent[0]
            chsh_part = f", CHSH S={r['chsh_s']:.2f}" if r["chsh_s"] is not None else ""
            return (
                f"Latest QKD run: **{r['protocol']}** on **{r['corridor']}** ({r['mode']}) → "
                f"status **{r['status'].upper()}**, QBER **{(r['qber'] * 100):.1f}%**{chsh_part}. "
                f"Overall: **{ctx['bb84_compromised']}** compromised session(s) out of **{ctx['bb84_runs']}**, "
                f"and **{ctx['intercepted_channels']}** intercepted channel(s). QBER > 11% or CHSH S ≤ 2.0 aborts key distillation."
            )

    if any(k in q for k in ("chain", "merkle", "ledger", "block", "chy", "escrow")):
        return (
            f"Ledger status: **{'VALID' if ctx['chain_valid'] else 'INVALID'}** across **{ctx['chain_length']}** "
            f"block(s) with **{ctx['total_channels']}** total channel(s). Circulating supply is "
            f"**{ctx['circulating_chy']:.2f} CHY** (**{ctx['locked_escrow_chy']:.2f} CHY** locked in active escrow)."
        )

    return (
        f"Workspace `{ctx['workspace_id']}` summary: **{ctx['chain_length']}** block(s) "
        f"(chain **{'VALID' if ctx['chain_valid'] else 'INVALID'}**), **{ctx['compliance_score']}/100** "
        f"CISO readiness ({ctx['compliance_tier']}), **{ctx['etsi_available_keys']}** ETSI 014 keys ready, "
        f"and **{len(ctx['decoy_positive_corridors'])}** decoy-state positive-key corridor(s). "
        f"Ask me about **CHSH fiber vs LEO**, **decoy-state PNS attacks**, **hybrid CatKDF keys**, or **compliance gaps**."
    )


def answer_copilot(engine: Any, question: str, history: list[dict[str, str]] | None = None) -> dict[str, Any]:
    ctx, ctx_json = _build_context_summary(engine)
    q = question.strip()
    gem = _call_gemini(q, ctx_json, history or [])
    if gem is not None:
        answer, model = gem
        return {
            "answer": answer,
            "provider": "gemini",
            "model": model,
            "suggested_actions": _suggest_actions(q),
        }
    return {
        "answer": _local_analyze(q, ctx),
        "provider": "local-analyzer",
        "model": "qel-deterministic-v1",
        "suggested_actions": _suggest_actions(q),
    }


def run_anomaly_triage(engine: Any) -> dict[str, Any]:
    """Classify recent QKD, CHSH, and ledger telemetry into actionable security findings."""
    snap = engine.snapshot()
    city = {n.id: n.city for n in snap.nodes}
    findings: list[dict[str, Any]] = []

    if not snap.metrics.chain_valid:
        findings.append(
            {
                "severity": "critical",
                "category": "chain_integrity",
                "corridor": "Ledger",
                "detail": "Chain audit reported hash, Merkle root, or WOTS+-BFT quorum mismatch.",
                "remediation": "Inspect affected block in the Merkle tab and verify validator keys.",
                "action": "tab_ledger",
            }
        )

    for s in snap.bb84_sessions[:10]:
        corridor = f"{city.get(s.sender_id, s.sender_id)} ↔ {city.get(s.recipient_id, s.recipient_id)}"
        if s.status == "compromised" or s.eve_present:
            chsh_txt = f", CHSH S={s.chsh_s:.2f}" if s.chsh_s is not None else ""
            findings.append(
                {
                    "severity": "critical",
                    "category": "intercept_resend",
                    "corridor": corridor,
                    "detail": (
                        f"{s.protocol} session {s.session_id[:8]}… aborted "
                        f"(QBER={s.qber * 100:.1f}%{chsh_txt}, mode={s.transport_mode})."
                    ),
                    "remediation": "Discard session key, run decoy-state PNS check, and re-route via LEO FSO.",
                    "action": "decoy_delhi_tokyo",
                }
            )

    for r in snap.chsh_runs[:10]:
        corridor = f"{city.get(r.sender_id, r.sender_id)} ↔ {city.get(r.recipient_id, r.recipient_id)}"
        if not r.bell_violated:
            findings.append(
                {
                    "severity": "warn",
                    "category": "high_link_loss",
                    "corridor": corridor,
                    "detail": (
                        f"CHSH S={r.s_exp:.2f} ≤ 2.0 on {r.transport_mode} "
                        f"(depolarizing p={r.depolarizing_p:.2f})."
                    ),
                    "remediation": "Run corridor benchmark and switch to BSM repeater mesh or 550 km LEO FSO.",
                    "action": "benchmark_corridors",
                }
            )

    if snap.metrics.etsi_available_keys < 2:
        findings.append(
            {
                "severity": "info",
                "category": "low_key_buffer",
                "corridor": "ETSI KMS",
                "detail": f"Only {snap.metrics.etsi_available_keys} unconsumed QKD key(s) buffered for ETSI 014.",
                "remediation": "Pre-distill BB84/E91 keys or pull a hybrid CatKDF key on demand.",
                "action": "hybrid_delhi_zurich",
            }
        )

    if any(f["severity"] == "critical" for f in findings):
        status = "alert"
        summary = f"Alert: {sum(1 for f in findings if f['severity'] == 'critical')} critical anomaly finding(s) detected."
    elif any(f["severity"] == "warn" for f in findings):
        status = "watch"
        summary = f"Watch: {sum(1 for f in findings if f['severity'] == 'warn')} link-loss warning(s) detected."
    else:
        status = "healthy"
        summary = "All scanned QKD sessions, CHSH runs, and ledger blocks look healthy."

    return {
        "workspace_id": snap.workspace_id,
        "status": status,
        "summary": summary,
        "scanned_qkd_runs": min(10, len(snap.bb84_sessions)),
        "scanned_chsh_runs": min(10, len(snap.chsh_runs)),
        "findings": findings[:8],
    }
