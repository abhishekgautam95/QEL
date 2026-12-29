from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

ChannelState = Literal["superposed", "confirmed", "voided", "intercepted"]
MeasurementMode = Literal["born", "force_00", "force_11"]
EventLevel = Literal["quantum", "info", "success", "warn", "critical"]


class HubNode(BaseModel):
    id: str
    city: str
    operator: str
    lat: float
    lon: float
    balance: float
    role: str


class QuantumAsset(BaseModel):
    id: str
    name: str
    kind: Literal["key", "artifact", "packet"]
    owner_node_id: str
    status: Literal["anchored", "superposed"]
    active_channel_id: str | None = None


class StatevectorSnapshot(BaseModel):
    theta_deg: float
    alpha_00: float
    alpha_01: float
    alpha_10: float
    alpha_11: float
    prob_00: float
    prob_11: float
    concurrence: float
    chsh_s: float
    bell_violated: bool


class LedgerTx(BaseModel):
    id: str
    channel_id: str
    block_index: int | None = None
    sender_id: str
    recipient_id: str
    amount: float
    leg: Literal["primary", "conjugate"]
    leaf_hash: str
    state: Literal["superposed", "settled", "void"]
    created_at: float


class QuantumChannel(BaseModel):
    channel_id: str
    sender_id: str
    recipient_id: str
    amount: float
    asset_id: str | None = None
    qkd_session_id: str | None = None
    theta_deg: float
    statevector: StatevectorSnapshot
    state: ChannelState
    measurement_outcome: str | None = None
    measurement_roll: float | None = None
    mined_block_index: int | None = None
    created_at: float
    collapsed_at: float | None = None


class BlockRecord(BaseModel):
    index: int
    timestamp: float
    nonce: int
    previous_hash: str
    merkle_root: str
    block_hash: str
    transactions: list[LedgerTx]


class Bb84Pulse(BaseModel):
    index: int
    alice_bit: int
    alice_basis: Literal["Z", "X"]
    eve_basis: Literal["Z", "X"] | None = None
    intercepted: bool
    bob_basis: Literal["Z", "X"]
    bob_bit: int
    basis_match: bool
    error: bool


class Bb84Session(BaseModel):
    session_id: str
    sender_id: str
    recipient_id: str
    num_qubits: int
    eve_present: bool
    eve_intercept_rate: float
    eve_intercepts: int
    sifted_length: int
    mismatches: int
    qber: float
    threshold: float
    status: Literal["secure", "compromised"]
    key_fingerprint: str | None = None
    sifted_key_preview: str | None = None
    final_secret_bits: int = 0
    created_at: float
    pulses: list[Bb84Pulse]


class TelemetryEvent(BaseModel):
    id: int
    timestamp: float
    level: EventLevel
    source: str
    message: str
    ref_id: str | None = None


class ChshCorrelation(BaseModel):
    label: str
    alice_angle_deg: float
    bob_angle_deg: float
    sign: str
    e_theory: float
    e_exp: float
    std_err: float
    same_count: int
    diff_count: int


class ChshResult(BaseModel):
    run_id: str
    sender_id: str
    recipient_id: str
    distance_km: float
    use_repeaters: bool
    repeater_path: list[str] = Field(default_factory=list)
    repeater_swaps: int = 0
    theta_deg: float
    shots_per_setting: int
    depolarizing_p: float
    visibility: float
    alice_angles_deg: list[float]
    bob_angles_deg: list[float]
    s_theory: float
    s_exp: float
    std_err: float
    classical_bound: float
    tsirelson_bound: float
    bell_violated: bool
    sigma_margin: float
    correlations: list[ChshCorrelation]
    created_at: float


class LinkNoiseInfo(BaseModel):
    sender_id: str
    recipient_id: str
    distance_km: float
    noise_direct_p: float
    noise_repeater_p: float
    max_s_direct: float
    max_s_repeater: float
    repeater_path: list[str]
    repeater_swaps: int
    repeater_distance_km: float


class ChshRequest(BaseModel):
    sender_id: str = "delhi"
    recipient_id: str = "zurich"
    theta_deg: float = Field(default=90.0, ge=0.0, le=180.0)
    shots_per_setting: int = Field(default=400, ge=50, le=5000)
    use_repeaters: bool = False
    manual_noise_p: float | None = Field(default=None, ge=0.0, le=0.95)


class QuantumCovenant(BaseModel):
    covenant_id: str
    title: str
    beneficiary_label: str
    beneficiary_node_id: str
    underwriter_node_id: str
    premium_chy: float
    payout_chy: float
    oracle_metric: str
    threshold_value: float
    state: Literal["superposed", "payout", "premium_retained"]
    observed_value: float | None = None
    outcome: str | None = None
    created_at: float
    resolved_at: float | None = None


class CreateCovenantRequest(BaseModel):
    title: str = Field(min_length=3, max_length=80)
    beneficiary_label: str = Field(default="Anjali", min_length=2, max_length=40)
    beneficiary_node_id: str = "delhi"
    underwriter_node_id: str = "zurich"
    premium_chy: float = Field(default=25.0, gt=0, le=100_000)
    payout_chy: float = Field(default=120.0, gt=0, le=100_000)
    threshold_value: float = Field(default=150.0, gt=0, le=5000)


class ResolveCovenantRequest(BaseModel):
    covenant_id: str
    observed_rainfall_mm: float = Field(ge=0.0, le=5000.0)


class TokenomicsSnapshot(BaseModel):
    supply_cap_chy: float
    circulating_chy: float
    woven_rewards_chy: float
    current_reward_chy: float
    base_reward_chy: float
    utilization_pct: float


class LabMetrics(BaseModel):
    chain_length: int
    pow_difficulty: int
    pending_txs: int
    total_channels: int
    superposed_channels: int
    confirmed_channels: int
    voided_channels: int
    intercepted_channels: int
    bb84_runs: int
    bb84_compromised: int
    chsh_runs: int
    superposed_covenants: int
    chain_valid: bool


class LabSnapshot(BaseModel):
    nodes: list[HubNode]
    assets: list[QuantumAsset]
    channels: list[QuantumChannel]
    blocks: list[BlockRecord]
    pending_txs: list[LedgerTx]
    bb84_sessions: list[Bb84Session]
    chsh_runs: list[ChshResult]
    covenants: list[QuantumCovenant]
    links: list[LinkNoiseInfo]
    tokenomics: TokenomicsSnapshot
    events: list[TelemetryEvent]
    metrics: LabMetrics


class CreateChannelRequest(BaseModel):
    sender_id: str
    recipient_id: str
    amount: float = Field(gt=0, le=1_000_000)
    theta_deg: float = Field(default=60.0, ge=5.0, le=175.0)
    asset_id: str | None = None
    qkd_session_id: str | None = None
    use_repeaters: bool = False
    auto_mine: bool = True


class MeasureChannelRequest(BaseModel):
    channel_id: str
    mode: MeasurementMode = "born"


class InterceptRequest(BaseModel):
    channel_id: str | None = None
    asset_id: str | None = None
    sender_id: str | None = None
    recipient_id: str | None = None
    attacker: str = "EVE_INTERCEPT_RESEND"


class CreateNodeRequest(BaseModel):
    city: str = Field(min_length=2, max_length=40)
    operator: str = Field(min_length=2, max_length=40)
    lat: float = Field(ge=-85.0, le=85.0)
    lon: float = Field(ge=-180.0, le=180.0)
    balance: float = Field(default=1000.0, ge=0.0, le=1_000_000.0)
    role: str = Field(default="Quantum Node", min_length=2, max_length=40)


class Bb84Request(BaseModel):
    sender_id: str = "delhi"
    recipient_id: str = "zurich"
    num_qubits: int = Field(default=32, ge=16, le=64)
    eve_present: bool = False
    eve_intercept_rate: float = Field(default=1.0, ge=0.0, le=1.0)


class ChainAuditResponse(BaseModel):
    valid: bool
    blocks_checked: int
    errors: list[str]


class TamperSimulationResponse(BaseModel):
    block_index: int
    original_merkle_root: str
    tampered_merkle_root: str
    original_block_hash: str
    recomputed_block_hash: str
    detected: bool
    summary: str


class MerkleProofResponse(BaseModel):
    block_index: int
    tx_id: str
    leaf_hash: str
    merkle_root: str
    proof: list[dict[str, str]]
    verified: bool
