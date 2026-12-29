from __future__ import annotations

from contextlib import asynccontextmanager
import csv
from datetime import datetime, timezone
import io
from pathlib import Path

from fastapi import FastAPI, HTTPException, Query, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles

from .config import load_config
from .db import LabDB
from .engine import LabError, QELLabEngine
from .hub import LiveHub
from .models import (
    Bb84Request,
    Bb84Session,
    ChainAuditResponse,
    ChshRequest,
    ChshResult,
    CreateChannelRequest,
    CreateCovenantRequest,
    CreateNodeRequest,
    HubNode,
    InterceptRequest,
    LabSnapshot,
    LinkNoiseInfo,
    MeasureChannelRequest,
    MerkleProofResponse,
    QuantumCovenant,
    ResolveCovenantRequest,
    TamperSimulationResponse,
)

cfg = load_config()
db = LabDB(cfg.db_path)
engine = QELLabEngine(db=db, pow_difficulty=cfg.pow_difficulty)
hub = LiveHub()


@asynccontextmanager
async def lifespan(_: FastAPI):
    yield
    db.close()


app = FastAPI(
    title="QEL Lab — Quantum Entanglement Ledger API",
    description="Bell-state & BB84-inspired simulation backed by a verifiable Merkle + PoW ledger.",
    version="3.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=list(cfg.cors_origins),
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


async def _emit(event_type: str, extra: dict | None = None) -> LabSnapshot:
    snap = engine.snapshot()
    msg: dict = {"type": event_type, "snapshot": snap.model_dump()}
    if extra:
        msg.update(extra)
    await hub.broadcast(msg)
    return snap


@app.get("/api/health")
def health() -> dict[str, str | int]:
    return {"status": "ok", "version": "3.0.0", "pow_difficulty": cfg.pow_difficulty}


@app.get("/api/snapshot", response_model=LabSnapshot)
def get_snapshot() -> LabSnapshot:
    return engine.snapshot()


@app.get("/api/export")
def export_report() -> JSONResponse:
    snap = engine.snapshot()
    payload = {
        "schema": "qel-lab-report/v1",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "audit": engine.audit_chain().model_dump(),
        "snapshot": snap.model_dump(),
    }
    return JSONResponse(
        content=payload,
        headers={"Content-Disposition": 'attachment; filename="qel-lab-report.json"'},
    )


@app.get("/api/export/chsh.csv")
def export_chsh_csv() -> Response:
    snap = engine.snapshot()
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(
        [
            "run_id",
            "sender_id",
            "recipient_id",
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
def export_bb84_csv() -> Response:
    snap = engine.snapshot()
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(
        [
            "session_id",
            "sender_id",
            "recipient_id",
            "num_qubits",
            "eve_present",
            "eve_intercept_rate",
            "sifted_length",
            "mismatches",
            "qber",
            "final_secret_bits",
            "status",
            "key_fingerprint",
        ]
    )
    for s in snap.bb84_sessions:
        writer.writerow(
            [
                s.session_id,
                s.sender_id,
                s.recipient_id,
                s.num_qubits,
                s.eve_present,
                s.eve_intercept_rate,
                s.sifted_length,
                s.mismatches,
                s.qber,
                s.final_secret_bits,
                s.status,
                s.key_fingerprint or "",
            ]
        )
    return Response(
        content=buf.getvalue(),
        media_type="text/csv",
        headers={"Content-Disposition": 'attachment; filename="qel-bb84-sessions.csv"'},
    )


@app.post("/api/channels", status_code=201)
async def create_channel(req: CreateChannelRequest) -> dict:
    try:
        ch, blk = engine.create_channel(
            sender_id=req.sender_id,
            recipient_id=req.recipient_id,
            amount=req.amount,
            theta_deg=req.theta_deg,
            asset_id=req.asset_id,
            qkd_session_id=req.qkd_session_id,
            use_repeaters=req.use_repeaters,
            auto_mine=req.auto_mine,
        )
    except LabError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc
    await _emit("channel_created", {"channel_id": ch.channel_id})
    return {
        "channel": ch.model_dump(),
        "mined_block": blk.model_dump() if blk else None,
        "message": f"Channel {ch.channel_id[:8]} entangled"
        + (f" & mined in Block #{blk.index}." if blk else " (pending mine)."),
    }


@app.post("/api/channels/measure")
async def measure_channel(req: MeasureChannelRequest) -> dict:
    try:
        ch = engine.measure_channel(req.channel_id, req.mode)
    except LabError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc
    await _emit("channel_measured", {"channel_id": ch.channel_id, "state": ch.state})
    return {
        "channel": ch.model_dump(),
        "message": f"Channel {ch.channel_id[:8]} collapsed to |{ch.measurement_outcome}⟩ ({ch.state.upper()}).",
    }


@app.post("/api/channels/intercept")
async def intercept(req: InterceptRequest) -> dict:
    try:
        msg, ch = engine.intercept(
            channel_id=req.channel_id,
            asset_id=req.asset_id,
            sender_id=req.sender_id,
            recipient_id=req.recipient_id,
            attacker=req.attacker,
        )
    except LabError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc
    await _emit("intercept", {"channel_id": req.channel_id, "asset_id": req.asset_id})
    return {"message": msg, "channel": ch.model_dump() if ch else None}


@app.post("/api/blocks/mine")
async def mine_block() -> dict:
    try:
        blk = engine.mine_block()
    except LabError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc
    await _emit("block_mined", {"block_index": blk.index})
    return {"block": blk.model_dump(), "message": f"Block #{blk.index} mined (nonce {blk.nonce})."}


@app.post("/api/bb84", response_model=Bb84Session, status_code=201)
async def run_bb84(req: Bb84Request) -> Bb84Session:
    try:
        session = engine.run_bb84(
            sender_id=req.sender_id,
            recipient_id=req.recipient_id,
            num_qubits=req.num_qubits,
            eve_present=req.eve_present,
            eve_intercept_rate=req.eve_intercept_rate,
        )
    except LabError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc
    await _emit("bb84_completed", {"session_id": session.session_id, "status": session.status})
    return session


@app.get("/api/network/links", response_model=list[LinkNoiseInfo])
def network_links() -> list[LinkNoiseInfo]:
    return engine.get_links()


@app.post("/api/nodes", response_model=HubNode, status_code=201)
async def add_node(req: CreateNodeRequest) -> HubNode:
    try:
        node = engine.add_node(
            city=req.city,
            operator=req.operator,
            lat=req.lat,
            lon=req.lon,
            balance=req.balance,
            role=req.role,
        )
    except LabError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc
    await _emit("node_added", {"node_id": node.id})
    return node


@app.delete("/api/nodes/{node_id}")
async def remove_node(node_id: str) -> dict[str, str]:
    try:
        city = engine.remove_node(node_id)
    except LabError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc
    await _emit("node_removed", {"node_id": node_id})
    return {"message": f"Hub {city} removed."}


@app.post("/api/covenants", response_model=QuantumCovenant, status_code=201)
async def create_covenant(req: CreateCovenantRequest) -> QuantumCovenant:
    try:
        cov = engine.create_covenant(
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
    await _emit("covenant_created", {"covenant_id": cov.covenant_id})
    return cov


@app.post("/api/covenants/resolve", response_model=QuantumCovenant)
async def resolve_covenant(req: ResolveCovenantRequest) -> QuantumCovenant:
    try:
        cov = engine.resolve_covenant(
            covenant_id=req.covenant_id,
            observed_rainfall_mm=req.observed_rainfall_mm,
        )
    except LabError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc
    await _emit("covenant_resolved", {"covenant_id": cov.covenant_id, "state": cov.state})
    return cov


@app.post("/api/chsh", response_model=ChshResult, status_code=201)
async def run_chsh(req: ChshRequest) -> ChshResult:
    try:
        res = engine.run_chsh(
            sender_id=req.sender_id,
            recipient_id=req.recipient_id,
            theta_deg=req.theta_deg,
            shots_per_setting=req.shots_per_setting,
            use_repeaters=req.use_repeaters,
            manual_noise_p=req.manual_noise_p,
        )
    except LabError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc
    await _emit("chsh_completed", {"run_id": res.run_id, "bell_violated": res.bell_violated})
    return res


@app.get("/api/chain/audit", response_model=ChainAuditResponse)
def audit_chain() -> ChainAuditResponse:
    return engine.audit_chain()


@app.get("/api/chain/proof/{tx_id}", response_model=MerkleProofResponse)
def merkle_proof(tx_id: str) -> MerkleProofResponse:
    try:
        return engine.get_merkle_proof(tx_id)
    except LabError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc


@app.post("/api/chain/tamper-test", response_model=TamperSimulationResponse)
async def tamper_test(block_index: int | None = Query(default=None)) -> TamperSimulationResponse:
    try:
        res = engine.simulate_tamper(block_index=block_index)
    except LabError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc
    await _emit("tamper_test", {"block_index": res.block_index})
    return res


@app.post("/api/reset", response_model=LabSnapshot)
async def reset() -> LabSnapshot:
    engine.reset()
    return await _emit("reset")


@app.websocket("/ws")
async def websocket_stream(ws: WebSocket) -> None:
    await hub.connect(ws)
    try:
        await ws.send_json({"type": "snapshot", "snapshot": engine.snapshot().model_dump()})
        while True:
            await ws.receive_text()
    except WebSocketDisconnect:
        hub.disconnect(ws)
    except Exception:
        hub.disconnect(ws)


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
