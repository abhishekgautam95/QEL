export type ChannelState = 'superposed' | 'confirmed' | 'voided' | 'intercepted';
export type MeasurementMode = 'born' | 'force_00' | 'force_11';
export type EventLevel = 'quantum' | 'info' | 'success' | 'warn' | 'critical';
export type TransportMode = 'direct_fiber' | 'repeater_mesh' | 'leo_satellite';

export interface HubNode {
  id: string;
  city: string;
  operator: string;
  lat: number;
  lon: number;
  balance: number;
  locked_balance: number;
  role: string;
}

export interface QuantumAsset {
  id: string;
  name: string;
  kind: 'key' | 'artifact' | 'packet';
  owner_node_id: string;
  status: 'anchored' | 'superposed';
  active_channel_id: string | null;
}

export interface StatevectorSnapshot {
  theta_deg: number;
  alpha_00: number;
  alpha_01: number;
  alpha_10: number;
  alpha_11: number;
  prob_00: number;
  prob_11: number;
  concurrence: number;
  chsh_s: number;
  bell_violated: boolean;
}

export interface LedgerTx {
  id: string;
  channel_id: string;
  block_index: number | null;
  sender_id: string;
  recipient_id: string;
  amount: number;
  leg: 'primary' | 'conjugate';
  leaf_hash: string;
  state: 'superposed' | 'settled' | 'void';
  created_at: number;
}

export interface QuantumChannel {
  channel_id: string;
  sender_id: string;
  recipient_id: string;
  amount: number;
  asset_id: string | null;
  qkd_session_id: string | null;
  qkd_auth_tag: string | null;
  pqc_sig_verified: boolean;
  pqc_public_key: string | null;
  transport_mode: TransportMode;
  depolarizing_p: number;
  route: string[];
  theta_deg: number;
  statevector: StatevectorSnapshot;
  state: ChannelState;
  measurement_outcome: string | null;
  measurement_roll: number | null;
  mined_block_index: number | null;
  created_at: number;
  collapsed_at: number | null;
}

export interface BlockValidatorAttestation {
  validator_id: string;
  city: string;
  public_key: string;
  signature_preview: string;
}

export interface BlockRecord {
  index: number;
  timestamp: number;
  nonce: number;
  previous_hash: string;
  merkle_root: string;
  block_hash: string;
  pqc_quorum?: BlockValidatorAttestation[];
  transactions: LedgerTx[];
}

export interface Bb84Pulse {
  index: number;
  alice_bit: number;
  alice_basis: 'Z' | 'X';
  eve_basis: 'Z' | 'X' | null;
  intercepted: boolean;
  bob_basis: 'Z' | 'X';
  bob_bit: number;
  basis_match: boolean;
  error: boolean;
}

export interface Bb84Session {
  session_id: string;
  protocol?: 'BB84' | 'E91';
  sender_id: string;
  recipient_id: string;
  transport_mode: TransportMode;
  distance_km: number;
  link_loss_db: number;
  realistic_optics: boolean;
  num_qubits: number;
  eve_present: boolean;
  eve_intercept_rate: number;
  eve_intercepts: number;
  sifted_length: number;
  mismatches: number;
  qber: number;
  chsh_s?: number | null;
  holevo_chi?: number | null;
  di_key_rate?: number | null;
  threshold: number;
  status: 'secure' | 'compromised';
  key_fingerprint: string | null;
  sifted_key_preview: string | null;
  final_secret_bits: number;
  consumed: boolean;
  consumed_channel_id: string | null;
  created_at: number;
  pulses: Bb84Pulse[];
}

export interface TelemetryEvent {
  id: number;
  timestamp: number;
  level: EventLevel;
  source: string;
  message: string;
  ref_id: string | null;
}

export interface ChshCorrelation {
  label: string;
  alice_angle_deg: number;
  bob_angle_deg: number;
  sign: string;
  e_theory: number;
  e_exp: number;
  std_err: number;
  same_count: number;
  diff_count: number;
}

export interface ChshResult {
  run_id: string;
  sender_id: string;
  recipient_id: string;
  transport_mode: TransportMode;
  distance_km: number;
  use_repeaters: boolean;
  repeater_path: string[];
  repeater_swaps: number;
  theta_deg: number;
  shots_per_setting: number;
  depolarizing_p: number;
  visibility: number;
  alice_angles_deg: number[];
  bob_angles_deg: number[];
  s_theory: number;
  s_exp: number;
  std_err: number;
  classical_bound: number;
  tsirelson_bound: number;
  bell_violated: boolean;
  sigma_margin: number;
  correlations: ChshCorrelation[];
  created_at: number;
}

export interface LinkNoiseInfo {
  sender_id: string;
  recipient_id: string;
  distance_km: number;
  noise_direct_p: number;
  noise_repeater_p: number;
  noise_satellite_p: number;
  max_s_direct: number;
  max_s_repeater: number;
  max_s_satellite: number;
  repeater_path: string[];
  repeater_swaps: number;
  repeater_distance_km: number;
  satellite_loss_db: number;
  satellite_oisl_hops: number;
}

export interface QuantumCovenant {
  covenant_id: string;
  title: string;
  beneficiary_label: string;
  beneficiary_node_id: string;
  underwriter_node_id: string;
  premium_chy: number;
  payout_chy: number;
  oracle_metric: string;
  threshold_value: number;
  state: 'superposed' | 'payout' | 'premium_retained';
  observed_value: number | null;
  outcome: string | null;
  created_at: number;
  resolved_at: number | null;
}

export interface LabMetrics {
  chain_length: number;
  pow_difficulty: number;
  pending_txs: number;
  total_channels: number;
  superposed_channels: number;
  confirmed_channels: number;
  voided_channels: number;
  intercepted_channels: number;
  pqc_verified_channels: number;
  bb84_runs: number;
  bb84_compromised: number;
  etsi_available_keys: number;
  chsh_runs: number;
  superposed_covenants: number;
  chain_valid: boolean;
}

export interface TokenomicsSnapshot {
  supply_cap_chy: number;
  circulating_chy: number;
  locked_escrow_chy: number;
  woven_rewards_chy: number;
  current_reward_chy: number;
  base_reward_chy: number;
  utilization_pct: number;
}

export interface LabSnapshot {
  workspace_id: string;
  nodes: HubNode[];
  assets: QuantumAsset[];
  channels: QuantumChannel[];
  blocks: BlockRecord[];
  pending_txs: LedgerTx[];
  bb84_sessions: Bb84Session[];
  chsh_runs: ChshResult[];
  covenants: QuantumCovenant[];
  links: LinkNoiseInfo[];
  tokenomics: TokenomicsSnapshot;
  events: TelemetryEvent[];
  metrics: LabMetrics;
}

export interface ChainAuditResponse {
  valid: boolean;
  blocks_checked: number;
  errors: string[];
}

export interface MerkleProofResponse {
  block_index: number;
  tx_id: string;
  leaf_hash: string;
  merkle_root: string;
  proof: Array<{ side: string; hash: string }>;
  verified: boolean;
}

export interface TamperSimulationResponse {
  block_index: number;
  original_merkle_root: string;
  tampered_merkle_root: string;
  original_block_hash: string;
  recomputed_block_hash: string;
  detected: boolean;
  summary: string;
}

export interface EtsiKeyItem {
  key_ID: string;
  key: string;
}

export interface EtsiKeyContainerResponse {
  keys: EtsiKeyItem[];
}

export interface EtsiStatusResponse {
  source_KME_ID: string;
  target_KME_ID: string;
  master_SAE_ID: string;
  slave_SAE_ID: string;
  key_size: number;
  stored_key_count: number;
  max_key_count: number;
  max_key_per_request: number;
}

export interface PqcWalletKeypair {
  algorithm: 'WOTS+-SHA256';
  secretSeed: string;
  pubSeed: string;
  publicKey: string;
  enclaveMode: 'webauthn-hardware' | 'webcrypto-local';
  credentialId?: string;
}

export interface ChshQasmBundleResponse {
  theta_deg: number;
  tsirelson_bound: number;
  ideal_s: number;
  combined_qasm3: string;
  circuits: Array<{
    name: string;
    sign: string;
    alice_angle_deg: number;
    bob_angle_deg: number;
    qasm3: string;
  }>;
  qiskit_script: string;
}

export interface ComplianceControlItem {
  control_id: string;
  framework: string;
  status: 'pass' | 'warn' | 'advisory' | 'fail';
  detail: string;
}

export interface ComplianceCorridorItem {
  corridor: string;
  distance_km: number;
  direct_fiber_s: number;
  repeater_mesh_s: number;
  leo_satellite_s: number;
  satellite_loss_db: number;
  recommended_transport: TransportMode;
  bell_certified: boolean;
}

export interface ComplianceReportResponse {
  workspace_id: string;
  generated_at: string;
  readiness_score: number;
  readiness_tier: string;
  standards_aligned: string[];
  controls: ComplianceControlItem[];
  corridors: ComplianceCorridorItem[];
}

export interface WeatherOracleResponse {
  node_id: string;
  city: string;
  lat: number;
  lon: number;
  rainfall_30d_mm: number;
  source: string;
  timestamp: number;
  pqc_algorithm: string;
  pqc_public_key: string;
  pqc_message: string;
  pqc_signature_preview: string;
  pqc_verified: boolean;
}

export interface DecoyAnalysisResponse {
  sender_id: string;
  recipient_id: string;
  transport_mode: TransportMode;
  distance_km: number;
  link_loss_db: number;
  channel_transmittance: number;
  mu: number;
  nu: number;
  pns_attack: boolean;
  signal_gain: number;
  signal_qber: number;
  y1_lower: number;
  e1_upper: number;
  q1_lower: number;
  key_rate_per_pulse_decoy: number;
  key_rate_per_pulse_gllp: number;
  secure_bps_decoy: number;
  secure_bps_gllp: number;
  pulse_rate_hz: number;
  decoy_ratio_observed: number;
  decoy_ratio_expected: number;
  pns_detected: boolean;
  verdict: string;
}

export interface HybridKeyResponse {
  key_ID: string;
  hybrid_key: string;
  combiner: string;
  qkd_component_fingerprint: string;
  pqc_component_source: 'client-supplied' | 'simulated-placeholder';
  pqc_component_fingerprint: string;
}

export interface CorridorBenchmarkRow {
  corridor: string;
  transport_mode: TransportMode;
  distance_km: number;
  depolarizing_p: number;
  link_loss_db: number;
  mean_s: number;
  std_s: number;
  certified_fraction: number;
  decoy_secure_bps: number;
}

export interface CorridorBenchmarkResponse {
  trials: number;
  shots_per_setting: number;
  classical_bound: number;
  tsirelson_bound: number;
  rows: CorridorBenchmarkRow[];
  recommended: Record<string, TransportMode>;
  summary: Record<string, { mean_certified_fraction: number; corridors_with_positive_key: number }>;
}

export interface CopilotMessage {
  role: 'user' | 'assistant';
  content: string;
}

export interface CopilotSuggestedAction {
  label: string;
  action: string;
}

export interface CopilotResponse {
  answer: string;
  provider: 'gemini' | 'local-analyzer';
  model: string;
  suggested_actions: CopilotSuggestedAction[];
}

export interface TriageFinding {
  severity: 'info' | 'warn' | 'critical';
  category: 'healthy' | 'intercept_resend' | 'high_link_loss' | 'chain_integrity' | 'low_key_buffer';
  corridor: string;
  detail: string;
  remediation: string;
  action?: string | null;
}

export interface TriageReportResponse {
  workspace_id: string;
  status: 'healthy' | 'watch' | 'alert';
  summary: string;
  scanned_qkd_runs: number;
  scanned_chsh_runs: number;
  findings: TriageFinding[];
}

export interface WsPayload {
  type: string;
  snapshot: LabSnapshot;
  channel_id?: string;
  state?: string;
  status?: string;
  bell_violated?: boolean;
}
