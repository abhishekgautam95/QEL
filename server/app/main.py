from __future__ import annotations

from contextlib import asynccontextmanager
import csv
from datetime import datetime, timezone
import io
from pathlib import Path
import re
import threading

from fastapi import FastAPI, HTTPException, Query, Request, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles

from .ai import answer_copilot, run_anomaly_triage
from .compliance import build_compliance_report, render_compliance_markdown
from .config import load_config
from .crypto import pqc_keygen, pqc_sign, pqc_verify
from .db import LabDB
from .engine import LabError, QELLabEngine
from .hub import LiveHub
from .models import (
    Bb84Request,
    Bb84Session,
    ChainAuditResponse,
    ChshQasmBundleResponse,
    ChshRequest,
    ChshResult,
    ComplianceReportResponse,
    CopilotRequest,
    CopilotResponse,
    CorridorBenchmarkResponse,
    CreateChannelRequest,
    CreateCovenantRequest,
    CreateNodeRequest,
    DecoyAnalysisRequest,
    DecoyAnalysisResponse,
    E91Request,
    EtsiDecKeysRequest,
    EtsiEncKeysRequest,
    EtsiKeyContainerResponse,
    EtsiStatusResponse,
    HubNode,
    HybridKeyRequest,
    HybridKeyResponse,
    InterceptRequest,
    LabSnapshot,
    LinkNoiseInfo,
    MeasureChannelRequest,
    MerkleProofResponse,
    PqcVerifyRequest,
    QuantumCovenant,
    ResolveCovenantRequest,
    TamperSimulationResponse,
    TransportMode,
    TriageReportResponse,
    WeatherOracleResponse,
)

from .qasm import generate_channel_qasm3, generate_chsh_qasm3_bundle

cfg = load_config()
db = LabDB(cfg.db_path)
engine = QELLabEngine(db=db, pow_difficulty=cfg.pow_difficulty, workspace_id="default")
hub = LiveHub()

_WS_SLUG_RE = re.compile(r"^[a-zA-Z0-9_-]{2,32}$")
_workspaces_lock = threading.RLock()
_workspaces: dict[str, QELLabEngine] = {}
_MAX_SANDBOXES = 24


def _normalize_workspace_id(raw: str | None) -> str:
    if not raw:
        return "default"
    cleaned = raw.strip()
    if cleaned == "default":
        return "default"
    if not _WS_SLUG_RE.match(cleaned):
        raise HTTPException(
            status_code=400,
            detail="Invalid workspace ID (use 2-32 alphanumeric, hyphen, or underscore characters).",
        )
    return cleaned


def _get_engine(ws_id: str) -> QELLabEngine:
    if ws_id == "default":
        return engine
    with _workspaces_lock:
        existing = _workspaces.get(ws_id)
        if existing is not None:
            return existing
        if len(_workspaces) >= _MAX_SANDBOXES:
            oldest_key = next(iter(_workspaces))
            old_eng = _workspaces.pop(oldest_key)
            old_eng.db.close()
        ws_db_path = db.db_path.parent / "workspaces" / f"qel_{ws_id}.db"
        ws_db = LabDB(ws_db_path)
        ws_eng = QELLabEngine(db=ws_db, pow_difficulty=cfg.pow_difficulty, workspace_id=ws_id)
        _workspaces[ws_id] = ws_eng
        return ws_eng


def _req_engine(request: Request) -> QELLabEngine:
    raw = request.headers.get("x-qel-workspace") or request.query_params.get("workspace")
    return _get_engine(_normalize_workspace_id(raw))


@asynccontextmanager
async def lifespan(_: FastAPI):
    yield
    db.close()
    with _workspaces_lock:
        for ws_eng in _workspaces.values():
            ws_eng.db.close()
        _workspaces.clear()


app = FastAPI(
    title="QEL — Quantum Network Digital Twin & ETSI QKD / PQC Control Plane",
    description=(
        "3D Quantum Network Digital Twin, E91 Device-Independent & BB84 QKD, ETSI GS QKD 014 KMS, "
        "Winternitz WOTS+-SHA256 PQC-BFT quorum ledger, and PQC-signed satellite weather covenants."
    ),
    version="3.6.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=list(cfg.cors_origins),
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


async def _emit(eng: QELLabEngine, event_type: str, extra: dict | None = None) -> LabSnapshot:
    snap = eng.snapshot()
    msg: dict = {"type": event_type, "snapshot": snap.model_dump()}
    if extra:
        msg.update(extra)
    await hub.broadcast(msg, workspace_id=eng.workspace_id)
    return snap


@app.get("/api/health")
def health() -> dict[str, str | int | list[str]]:
    return {
        "status": "ok",
        "version": "3.6.0",
        "pow_difficulty": cfg.pow_difficulty,
        "standards": [
            "ETSI-GS-QKD-014",
            "E91-DI-QKD",
            "WOTS+-SHA256-PQC",
            "WOTS+-BFT-Quorum",
            "OpenQASM-3.0",
        ],
    }


@app.get("/api/snapshot", response_model=LabSnapshot)
def get_snapshot(request: Request) -> LabSnapshot:
    return _req_engine(request).snapshot()


@app.get("/api/export")
def export_report(request: Request) -> JSONResponse:
    eng = _req_engine(request)
    snap = eng.snapshot()
    payload = {
        "schema": "qel-lab-report/v1",
        "version": "3.6.0",
        "workspace_id": eng.workspace_id,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "audit": eng.audit_chain().model_dump(),
        "snapshot": snap.model_dump(),
    }
    return JSONResponse(
        content=payload,
        headers={"Content-Disposition": 'attachment; filename="qel-lab-report.json"'},
    )


@app.get("/api/export/chsh.csv")
def export_chsh_csv(request: Request) -> Response:
    snap = _req_engine(request).snapshot()
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(
        [
            "run_id",
            "sender_id",
            "recipient_id",
            "transport_mode",
            "distance_km",
            "use_repeaters",
            "repeater_path",
            "theta_deg",
            "shots_per_setting",
            "depolarizing_p",
            "visibility",
            "s_theory",
            "s_exp",
            "std_err",
            "sigma_margin",
            "bell_violated",
        ]
    )
    for r in snap.chsh_runs:
        writer.writerow(
            [
                r.run_id,
                r.sender_id,
                r.recipient_id,
                r.transport_mode,
                r.distance_km,
                r.use_repeaters,
                "->".join(r.repeater_path),
                r.theta_deg,
                r.shots_per_setting,
                r.depolarizing_p,
                r.visibility,
                r.s_theory,
                r.s_exp,
                r.std_err,
                r.sigma_margin,
                r.bell_violated,
            ]
        )
    return Response(
        content=buf.getvalue(),
        media_type="text/csv",
        headers={"Content-Disposition": 'attachment; filename="qel-chsh-runs.csv"'},
    )


@app.get("/api/export/bb84.csv")
def export_bb84_csv(request: Request) -> Response:
    snap = _req_engine(request).snapshot()
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(
        [
            "session_id",
            "sender_id",
            "recipient_id",
            "transport_mode",
            "distance_km",
            "link_loss_db",
            "num_qubits",
            "eve_present",
            "eve_intercept_rate",
            "sifted_length",
            "mismatches",
            "qber",
            "final_secret_bits",
            "status",
            "consumed",
            "key_fingerprint",
        ]
    )
    for s in snap.bb84_sessions:
        writer.writerow(
            [
                s.session_id,
                s.sender_id,
                s.recipient_id,
                s.transport_mode,
                s.distance_km,
                s.link_loss_db,
                s.num_qubits,
                s.eve_present,
                s.eve_intercept_rate,
                s.sifted_length,
                s.mismatches,
                s.qber,
                s.final_secret_bits,
                s.status,
                s.consumed,
                s.key_fingerprint or "",
            ]
        )
    return Response(
        content=buf.getvalue(),
        media_type="text/csv",
        headers={"Content-Disposition": 'attachment; filename="qel-bb84-sessions.csv"'},
    )


@app.post("/api/pqc/verify")
def verify_pqc_signature(req: PqcVerifyRequest) -> dict[str, bool | str]:
    valid = pqc_verify(req.message, req.signature, req.public_key)
    return {"valid": valid, "algorithm": "WOTS+-SHA256"}


@app.post("/api/pqc/keygen")
def generate_demo_pqc_key() -> dict[str, str]:
    return pqc_keygen()


@app.get("/api/qasm/chsh", response_model=ChshQasmBundleResponse)
def export_chsh_qasm(theta_deg: float = Query(default=90.0, ge=0.0, le=180.0)) -> ChshQasmBundleResponse:
    return ChshQasmBundleResponse(**generate_chsh_qasm3_bundle(theta_deg))


@app.get("/api/qasm/channel/{channel_id}")
def export_channel_qasm(channel_id: str, request: Request) -> dict[str, str | float]:
    snap = _req_engine(request).snapshot()
    ch = next((c for c in snap.channels if c.channel_id == channel_id), None)
    if ch is None:
        raise HTTPException(status_code=404, detail="Quantum channel not found.")
    return {
        "channel_id": ch.channel_id,
        "theta_deg": ch.theta_deg,
        "qasm3": generate_channel_qasm3(ch.theta_deg, ch.channel_id),
    }


@app.get("/api/compliance/report", response_model=ComplianceReportResponse)
def get_compliance_report(request: Request) -> ComplianceReportResponse:
    return build_compliance_report(_req_engine(request).snapshot())


@app.get("/api/export/compliance.md")
def export_compliance_markdown(request: Request) -> Response:
    rep = build_compliance_report(_req_engine(request).snapshot())
    md = render_compliance_markdown(rep)
    return Response(
        content=md,
        media_type="text/markdown; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="qel-ciso-compliance-audit.md"'},
    )


@app.post("/api/channels", status_code=201)
async def create_channel(req: CreateChannelRequest, request: Request) -> dict:
    eng = _req_engine(request)
    try:
        ch, blk = eng.create_channel(
            sender_id=req.sender_id,
            recipient_id=req.recipient_id,
            amount=req.amount,
            theta_deg=req.theta_deg,
            asset_id=req.asset_id,
            qkd_session_id=req.qkd_session_id,
            use_repeaters=req.use_repeaters,
            transport_mode=req.transport_mode,
            auto_mine=req.auto_mine,
            pqc_public_key=req.pqc_public_key,
            pqc_message=req.pqc_message,
            pqc_signature=req.pqc_signature,
        )
    except LabError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc
    await _emit(eng, "channel_created", {"channel_id": ch.channel_id})
    return {
        "channel": ch.model_dump(),
        "mined_block": blk.model_dump() if blk else None,
        "message": f"Channel {ch.channel_id[:8]} entangled ({ch.transport_mode.replace('_', ' ')})"
        + (" [PQC-VERIFIED]" if ch.pqc_sig_verified else "")
        + (f" & mined in Block #{blk.index}." if blk else " (pending mine)."),
    }


@app.post("/api/channels/measure")
async def measure_channel(req: MeasureChannelRequest, request: Request) -> dict:
    eng = _req_engine(request)
    try:
        ch = eng.measure_channel(req.channel_id, req.mode)
    except LabError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc
    await _emit(eng, "channel_measured", {"channel_id": ch.channel_id, "state": ch.state})
    return {
        "channel": ch.model_dump(),
        "message": f"Channel {ch.channel_id[:8]} collapsed to |{ch.measurement_outcome}⟩ ({ch.state.upper()}).",
    }


@app.post("/api/channels/intercept")
async def intercept(req: InterceptRequest, request: Request) -> dict:
    eng = _req_engine(request)
    try:
        msg, ch = eng.intercept(
            channel_id=req.channel_id,
            asset_id=req.asset_id,
            sender_id=req.sender_id,
            recipient_id=req.recipient_id,
            attacker=req.attacker,
        )
    except LabError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc
    await _emit(eng, "intercept", {"channel_id": req.channel_id, "asset_id": req.asset_id})
    return {"message": msg, "channel": ch.model_dump() if ch else None}


@app.post("/api/blocks/mine")
async def mine_block(request: Request) -> dict:
    eng = _req_engine(request)
    try:
        blk = eng.mine_block()
    except LabError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc
    await _emit(eng, "block_mined", {"block_index": blk.index})
    return {"block": blk.model_dump(), "message": f"Block #{blk.index} mined (nonce {blk.nonce})."}


@app.post("/api/bb84", response_model=Bb84Session, status_code=201)
async def run_bb84(req: Bb84Request, request: Request) -> Bb84Session:
    eng = _req_engine(request)
    try:
        session = eng.run_bb84(
            sender_id=req.sender_id,
            recipient_id=req.recipient_id,
            num_qubits=req.num_qubits,
            eve_present=req.eve_present,
            eve_intercept_rate=req.eve_intercept_rate,
            transport_mode=req.transport_mode,
            realistic_optics=req.realistic_optics,
        )
    except LabError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc
    await _emit(eng, "bb84_completed", {"session_id": session.session_id, "status": session.status})
    return session


@app.post("/api/e91", response_model=Bb84Session, status_code=201)
async def run_e91(req: E91Request, request: Request) -> Bb84Session:
    eng = _req_engine(request)
    try:
        session = eng.run_e91(
            sender_id=req.sender_id,
            recipient_id=req.recipient_id,
            num_pairs=req.num_pairs,
            eve_present=req.eve_present,
            eve_intercept_rate=req.eve_intercept_rate,
            transport_mode=req.transport_mode,
        )
    except LabError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc
    await _emit(eng, "bb84_completed", {"session_id": session.session_id, "status": session.status})
    return session


@app.post("/api/qkd/decoy-analysis", response_model=DecoyAnalysisResponse)
def decoy_state_analysis(req: DecoyAnalysisRequest, request: Request) -> DecoyAnalysisResponse:
    eng = _req_engine(request)
    try:
        return eng.analyze_decoy_bb84(
            sender_id=req.sender_id,
            recipient_id=req.recipient_id,
            transport_mode=req.transport_mode,
            mu=req.mu,
            nu=req.nu,
            pns_attack=req.pns_attack,
        )
    except LabError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc


@app.get("/api/benchmark/corridors", response_model=CorridorBenchmarkResponse)
def corridor_benchmark(
    request: Request,
    trials: int = Query(default=12, ge=3, le=50),
    shots_per_setting: int = Query(default=200, ge=50, le=1000),
) -> CorridorBenchmarkResponse:
    return _req_engine(request).benchmark_corridors(
        trials=trials,
        shots_per_setting=shots_per_setting,
    )


@app.post("/api/ai/copilot", response_model=CopilotResponse)
def ai_copilot(req: CopilotRequest, request: Request) -> CopilotResponse:
    eng = _req_engine(request)
    history = [m.model_dump() for m in req.history]
    result = answer_copilot(eng, question=req.question, history=history)
    return CopilotResponse(**result)


@app.get("/api/ai/triage", response_model=TriageReportResponse)
def ai_triage(request: Request) -> TriageReportResponse:
    return TriageReportResponse(**run_anomaly_triage(_req_engine(request)))


@app.get("/api/oracle/weather/{node_id}", response_model=WeatherOracleResponse)
async def fetch_weather_oracle(
    node_id: str,
    request: Request,
    live: bool = Query(default=True),
) -> WeatherOracleResponse:
    eng = _req_engine(request)
    try:
        res = eng.get_weather_oracle(node_id=node_id, allow_network=live)
    except LabError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc
    await _emit(eng, "oracle_fetched", {"node_id": node_id})
    return res


# ---------------------------------------------------------------------------
# ETSI GS QKD 014 Standard REST Key Delivery Interface
# ---------------------------------------------------------------------------


@app.get("/api/v1/keys/{slave_sae_id}/status", response_model=EtsiStatusResponse)
def etsi_qkd_status(
    slave_sae_id: str,
    request: Request,
    master_sae_id: str = Query(default="sae-delhi"),
) -> EtsiStatusResponse:
    eng = _req_engine(request)
    try:
        return eng.etsi_status(master_sae_id=master_sae_id, slave_sae_id=slave_sae_id)
    except LabError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc


@app.post("/api/v1/keys/{slave_sae_id}/enc_keys", response_model=EtsiKeyContainerResponse)
async def etsi_qkd_enc_keys(
    slave_sae_id: str,
    request: Request,
    req: EtsiEncKeysRequest | None = None,
    master_sae_id: str = Query(default="sae-delhi"),
) -> EtsiKeyContainerResponse:
    eng = _req_engine(request)
    num = req.number if req else 1
    mode: TransportMode = req.transport_mode if req else "leo_satellite"
    try:
        res = eng.etsi_enc_keys(
            master_sae_id=master_sae_id,
            slave_sae_id=slave_sae_id,
            number=num,
            transport_mode=mode,
        )
    except LabError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc
    await _emit(eng, "etsi_keys_issued", {"count": len(res.keys)})
    return res


@app.post("/api/v1/keys/{slave_sae_id}/hybrid_key", response_model=HybridKeyResponse)
async def etsi_qkd_hybrid_key(
    slave_sae_id: str,
    request: Request,
    req: HybridKeyRequest | None = None,
    master_sae_id: str = Query(default="sae-delhi"),
) -> HybridKeyResponse:
    eng = _req_engine(request)
    mode: TransportMode = req.transport_mode if req else "leo_satellite"
    pqc_hex = req.pqc_shared_secret_hex if req else None
    try:
        res = eng.etsi_hybrid_key(
            master_sae_id=master_sae_id,
            slave_sae_id=slave_sae_id,
            transport_mode=mode,
            pqc_shared_secret_hex=pqc_hex,
        )
    except LabError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc
    await _emit(eng, "etsi_hybrid_key_issued", {"key_ID": res.key_ID})
    return res


@app.post("/api/v1/keys/{master_sae_id}/dec_keys", response_model=EtsiKeyContainerResponse)
def etsi_qkd_dec_keys(
    master_sae_id: str,
    req: EtsiDecKeysRequest,
    request: Request,
    slave_sae_id: str = Query(default="sae-zurich"),
) -> EtsiKeyContainerResponse:
    eng = _req_engine(request)
    try:
        return eng.etsi_dec_keys(
            slave_sae_id=slave_sae_id,
            master_sae_id=master_sae_id,
            key_ids=[item.key_ID for item in req.key_IDs],
        )
    except LabError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc


@app.get("/api/network/links", response_model=list[LinkNoiseInfo])
def network_links(request: Request) -> list[LinkNoiseInfo]:
    return _req_engine(request).get_links()


@app.post("/api/nodes", response_model=HubNode, status_code=201)
async def add_node(req: CreateNodeRequest, request: Request) -> HubNode:
    eng = _req_engine(request)
    try:
        node = eng.add_node(
            city=req.city,
            operator=req.operator,
            lat=req.lat,
            lon=req.lon,
            balance=req.balance,
            role=req.role,
        )
    except LabError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc
    await _emit(eng, "node_added", {"node_id": node.id})
    return node


@app.delete("/api/nodes/{node_id}")
async def remove_node(node_id: str, request: Request) -> dict[str, str]:
    eng = _req_engine(request)
    try:
        city = eng.remove_node(node_id)
    except LabError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc
    await _emit(eng, "node_removed", {"node_id": node_id})
    return {"message": f"Hub {city} removed."}


@app.post("/api/covenants", response_model=QuantumCovenant, status_code=201)
async def create_covenant(req: CreateCovenantRequest, request: Request) -> QuantumCovenant:
    eng = _req_engine(request)
    try:
        cov = eng.create_covenant(
            title=req.title,
            beneficiary_label=req.beneficiary_label,
            beneficiary_node_id=req.beneficiary_node_id,
            underwriter_node_id=req.underwriter_node_id,
            premium_chy=req.premium_chy,
            payout_chy=req.payout_chy,
            threshold_value=req.threshold_value,
        )
    except LabError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc
    await _emit(eng, "covenant_created", {"covenant_id": cov.covenant_id})
    return cov


@app.post("/api/covenants/resolve", response_model=QuantumCovenant)
async def resolve_covenant(req: ResolveCovenantRequest, request: Request) -> QuantumCovenant:
    eng = _req_engine(request)
    try:
        cov = eng.resolve_covenant(
            covenant_id=req.covenant_id,
            observed_rainfall_mm=req.observed_rainfall_mm,
        )
    except LabError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc
    await _emit(eng, "covenant_resolved", {"covenant_id": cov.covenant_id, "state": cov.state})
    return cov


@app.post("/api/chsh", response_model=ChshResult, status_code=201)
async def run_chsh(req: ChshRequest, request: Request) -> ChshResult:
    eng = _req_engine(request)
    try:
        res = eng.run_chsh(
            sender_id=req.sender_id,
            recipient_id=req.recipient_id,
            theta_deg=req.theta_deg,
            shots_per_setting=req.shots_per_setting,
            use_repeaters=req.use_repeaters,
            transport_mode=req.transport_mode,
            manual_noise_p=req.manual_noise_p,
        )
    except LabError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc
    await _emit(eng, "chsh_completed", {"run_id": res.run_id, "bell_violated": res.bell_violated})
    return res


@app.get("/api/chain/audit", response_model=ChainAuditResponse)
def audit_chain(request: Request) -> ChainAuditResponse:
    return _req_engine(request).audit_chain()


@app.get("/api/chain/proof/{tx_id}", response_model=MerkleProofResponse)
def merkle_proof(tx_id: str, request: Request) -> MerkleProofResponse:
    try:
        return _req_engine(request).get_merkle_proof(tx_id)
    except LabError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc


@app.post("/api/chain/tamper-test", response_model=TamperSimulationResponse)
async def tamper_test(request: Request, block_index: int | None = Query(default=None)) -> TamperSimulationResponse:
    eng = _req_engine(request)
    try:
        res = eng.simulate_tamper(block_index=block_index)
    except LabError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc
    await _emit(eng, "tamper_test", {"block_index": res.block_index})
    return res


@app.post("/api/reset", response_model=LabSnapshot)
async def reset(request: Request) -> LabSnapshot:
    eng = _req_engine(request)
    eng.reset()
    return await _emit(eng, "reset")


@app.websocket("/ws")
async def websocket_stream(ws: WebSocket) -> None:
    raw_ws = ws.query_params.get("workspace")
    try:
        ws_id = _normalize_workspace_id(raw_ws)
    except HTTPException:
        ws_id = "default"
    eng = _get_engine(ws_id)
    await hub.connect(ws, workspace_id=ws_id)
    try:
        await ws.send_json({"type": "snapshot", "snapshot": eng.snapshot().model_dump()})
        while True:
            await ws.receive_text()
    except WebSocketDisconnect:
        hub.disconnect(ws, workspace_id=ws_id)
    except Exception:
        hub.disconnect(ws, workspace_id=ws_id)


# Optional single-origin static serving when web/dist has been built
_WEB_DIST = Path(__file__).resolve().parents[2] / "web" / "dist"
if _WEB_DIST.is_dir():
    _ASSETS_DIR = _WEB_DIST / "assets"
    if _ASSETS_DIR.is_dir():
        app.mount("/assets", StaticFiles(directory=str(_ASSETS_DIR)), name="assets")

    @app.get("/{full_path:path}", include_in_schema=False)
    def serve_spa(full_path: str):
        if full_path.startswith("api/") or full_path == "ws":
            raise HTTPException(status_code=404, detail="Not found")
        candidate = (_WEB_DIST / full_path).resolve()
        if full_path and candidate.is_file() and _WEB_DIST.resolve() in candidate.parents:
            return FileResponse(str(candidate))
        return FileResponse(str(_WEB_DIST / "index.html"))
