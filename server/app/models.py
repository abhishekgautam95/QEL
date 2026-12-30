from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

ChannelState = Literal["superposed", "confirmed", "voided", "intercepted"]
MeasurementMode = Literal["born", "force_00", "force_11"]
EventLevel = Literal["quantum", "info", "success", "warn", "critical"]
TransportMode = Literal["direct_fiber", "repeater_mesh", "leo_satellite"]


class HubNode(BaseModel):
    id: str
    city: str
    operator: str
    lat: float
    lon: float
    balance: float
    locked_balance: float = 0.0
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
    qkd_auth_tag: str | None = None
    pqc_sig_verified: bool = False
    pqc_public_key: str | None = None
    transport_mode: TransportMode = "direct_fiber"
    depolarizing_p: float = 0.0
    route: list[str] = Field(default_factory=list)
    theta_deg: float
    statevector: StatevectorSnapshot
    state: ChannelState
    measurement_outcome: str | None = None
    measurement_roll: float | None = None
    mined_block_index: int | None = None
    created_at: float
    collapsed_at: float | None = None


class BlockValidatorAttestation(BaseModel):
    validator_id: str
    city: str
    public_key: str
    signature_preview: str


class BlockRecord(BaseModel):
    index: int
    timestamp: float
    nonce: int
    previous_hash: str
    merkle_root: str
    block_hash: str
    pqc_quorum: list[BlockValidatorAttestation] = Field(default_factory=list)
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
    protocol: Literal["BB84", "E91"] = "BB84"
    sender_id: str
    recipient_id: str
    transport_mode: TransportMode = "direct_fiber"
    distance_km: float = 0.0
    link_loss_db: float = 0.0
    realistic_optics: bool = False
    num_qubits: int
    eve_present: bool
    eve_intercept_rate: float
    eve_intercepts: int
    sifted_length: int
    mismatches: int
    qber: float
    chsh_s: float | None = None
    holevo_chi: float | None = None
    di_key_rate: float | None = None
    threshold: float
    status: Literal["secure", "compromised"]
    key_fingerprint: str | None = None
    sifted_key_preview: str | None = None
    final_secret_bits: int = 0
    consumed: bool = False
    consumed_channel_id: str | None = None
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
    transport_mode: TransportMode = "direct_fiber"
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
    noise_satellite_p: float = 0.0
    max_s_direct: float
    max_s_repeater: float
    max_s_satellite: float = 0.0
    repeater_path: list[str]
    repeater_swaps: int
    repeater_distance_km: float
    satellite_loss_db: float = 0.0
    satellite_oisl_hops: int = 0


class ChshRequest(BaseModel):
    sender_id: str = "delhi"
    recipient_id: str = "zurich"
    theta_deg: float = Field(default=90.0, ge=0.0, le=180.0)
    shots_per_setting: int = Field(default=400, ge=50, le=5000)
    use_repeaters: bool = False
    transport_mode: TransportMode | None = None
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
    locked_escrow_chy: float = 0.0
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
    pqc_verified_channels: int = 0
    bb84_runs: int
    bb84_compromised: int
    etsi_available_keys: int = 0
    chsh_runs: int
    superposed_covenants: int
    chain_valid: bool


class LabSnapshot(BaseModel):
    workspace_id: str = "default"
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
    transport_mode: TransportMode | None = None
    auto_mine: bool = True
    pqc_public_key: str | None = None
    pqc_message: str | None = None
    pqc_signature: list[str] | None = None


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
    num_qubits: int = Field(default=32, ge=16, le=128)
    eve_present: bool = False
    eve_intercept_rate: float = Field(default=1.0, ge=0.0, le=1.0)
    transport_mode: TransportMode = "direct_fiber"
    realistic_optics: bool = False


class E91Request(BaseModel):
    sender_id: str = "delhi"
    recipient_id: str = "san-francisco"
    num_pairs: int = Field(default=240, ge=96, le=600)
    eve_present: bool = False
    eve_intercept_rate: float = Field(default=1.0, ge=0.0, le=1.0)
    transport_mode: TransportMode = "leo_satellite"


class DecoyAnalysisRequest(BaseModel):
    sender_id: str = "delhi"
    recipient_id: str = "san-francisco"
    transport_mode: TransportMode = "leo_satellite"
    mu: float = Field(default=0.5, ge=0.05, le=1.0)
    nu: float = Field(default=0.1, ge=0.01, le=0.8)
    pns_attack: bool = False


class DecoyAnalysisResponse(BaseModel):
    sender_id: str
    recipient_id: str
    transport_mode: TransportMode
    distance_km: float
    link_loss_db: float
    channel_transmittance: float
    mu: float
    nu: float
    pns_attack: bool
    signal_gain: float
    signal_qber: float
    y1_lower: float
    e1_upper: float
    q1_lower: float
    key_rate_per_pulse_decoy: float
    key_rate_per_pulse_gllp: float
    secure_bps_decoy: float
    secure_bps_gllp: float
    pulse_rate_hz: float
    decoy_ratio_observed: float
    decoy_ratio_expected: float
    pns_detected: bool
    verdict: str


class HybridKeyRequest(BaseModel):
    transport_mode: TransportMode = "leo_satellite"
    pqc_shared_secret_hex: str | None = Field(default=None, min_length=32, max_length=256, pattern=r"^[0-9a-fA-F]+$")


class HybridKeyResponse(BaseModel):
    key_ID: str
    hybrid_key: str
    combiner: str
    qkd_component_fingerprint: str
    pqc_component_source: Literal["client-supplied", "simulated-placeholder"]
    pqc_component_fingerprint: str


class CorridorBenchmarkRow(BaseModel):
    corridor: str
    transport_mode: TransportMode
    distance_km: float
    depolarizing_p: float
    link_loss_db: float
    mean_s: float
    std_s: float
    certified_fraction: float
    decoy_secure_bps: float


class CorridorBenchmarkResponse(BaseModel):
    trials: int
    shots_per_setting: int
    classical_bound: float
    tsirelson_bound: float
    rows: list[CorridorBenchmarkRow]
    recommended: dict[str, TransportMode]
    summary: dict[str, dict[str, float | int]]


class CopilotMessage(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(min_length=1, max_length=2000)


class CopilotRequest(BaseModel):
    question: str = Field(min_length=2, max_length=1000)
    history: list[CopilotMessage] = Field(default_factory=list, max_length=12)


class CopilotSuggestedAction(BaseModel):
    label: str
    action: str


class CopilotResponse(BaseModel):
    answer: str
    provider: Literal["gemini", "local-analyzer"]
    model: str
    suggested_actions: list[CopilotSuggestedAction] = Field(default_factory=list)


class TriageFinding(BaseModel):
    severity: Literal["info", "warn", "critical"]
    category: Literal["healthy", "intercept_resend", "high_link_loss", "chain_integrity", "low_key_buffer"]
    corridor: str
    detail: str
    remediation: str
    action: str | None = None


class TriageReportResponse(BaseModel):
    workspace_id: str
    status: Literal["healthy", "watch", "alert"]
    summary: str
    scanned_qkd_runs: int
    scanned_chsh_runs: int
    findings: list[TriageFinding] = Field(default_factory=list)


class WeatherOracleResponse(BaseModel):
    node_id: str
    city: str
    lat: float
    lon: float
    rainfall_30d_mm: float
    source: str
    timestamp: float
    pqc_algorithm: str
    pqc_public_key: str
    pqc_message: str
    pqc_signature_preview: str
    pqc_verified: bool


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


# ---------------------------------------------------------------------------
# ETSI GS QKD 014 (REST-based Key Delivery API) Standard Schemas
# ---------------------------------------------------------------------------


class EtsiStatusResponse(BaseModel):
    source_KME_ID: str
    target_KME_ID: str
    master_SAE_ID: str
    slave_SAE_ID: str
    key_size: int = 256
    stored_key_count: int
    max_key_count: int = 64
    max_key_per_request: int = 8
    max_key_size: int = 256
    min_key_size: int = 256


class EtsiEncKeysRequest(BaseModel):
    number: int = Field(default=1, ge=1, le=8)
    size: int = Field(default=256, ge=256, le=256)
    transport_mode: TransportMode = "leo_satellite"


class EtsiKeyItem(BaseModel):
    key_ID: str
    key: str


class EtsiKeyContainerResponse(BaseModel):
    keys: list[EtsiKeyItem]


class EtsiKeyIdRef(BaseModel):
    key_ID: str


class EtsiDecKeysRequest(BaseModel):
    key_IDs: list[EtsiKeyIdRef]


class PqcVerifyRequest(BaseModel):
    message: str
    public_key: str
    signature: list[str]


# ---------------------------------------------------------------------------
# OpenQASM 3.0 / Qiskit Export & Enterprise CISO Compliance Schemas
# ---------------------------------------------------------------------------


class QasmCircuitItem(BaseModel):
    name: str
    sign: str
    alice_angle_deg: float
    bob_angle_deg: float
    qasm3: str


class ChshQasmBundleResponse(BaseModel):
    theta_deg: float
    tsirelson_bound: float
    ideal_s: float
    combined_qasm3: str
    circuits: list[QasmCircuitItem]
    qiskit_script: str


class ComplianceControlItem(BaseModel):
    control_id: str
    framework: str
    status: Literal["pass", "warn", "advisory", "fail"]
    detail: str


class ComplianceCorridorItem(BaseModel):
    corridor: str
    distance_km: float
    direct_fiber_s: float
    repeater_mesh_s: float
    leo_satellite_s: float
    satellite_loss_db: float
    recommended_transport: TransportMode
    bell_certified: bool


class ComplianceReportResponse(BaseModel):
    workspace_id: str
    generated_at: str
    readiness_score: int
    readiness_tier: str
    standards_aligned: list[str]
    controls: list[ComplianceControlItem]
    corridors: list[ComplianceCorridorItem]
