import {
  Bb84Session,
  ChainAuditResponse,
  ChshQasmBundleResponse,
  ChshResult,
  ComplianceReportResponse,
  CopilotMessage,
  CopilotResponse,
  CorridorBenchmarkResponse,
  DecoyAnalysisResponse,
  EtsiKeyContainerResponse,
  EtsiStatusResponse,
  HybridKeyResponse,
  LabSnapshot,
  MeasurementMode,
  MerkleProofResponse,
  QuantumCovenant,
  TamperSimulationResponse,
  TransportMode,
  TriageReportResponse,
  WeatherOracleResponse,
  WsPayload,
} from '../types';

export function getActiveWorkspaceId(): string {
  if (typeof window === 'undefined') return 'default';
  const raw = new URLSearchParams(window.location.search).get('ws')?.trim();
  if (!raw || !/^[a-zA-Z0-9_-]{2,32}$/.test(raw)) return 'default';
  return raw;
}

export function withWorkspaceQuery(path: string): string {
  const ws = getActiveWorkspaceId();
  if (ws === 'default') return path;
  const sep = path.includes('?') ? '&' : '?';
  return `${path}${sep}workspace=${encodeURIComponent(ws)}`;
}

async function http<T>(url: string, init?: RequestInit): Promise<T> {
  const ws = getActiveWorkspaceId();
  const headers: Record<string, string> = {
    'Content-Type': 'application/json',
    ...(ws !== 'default' ? { 'X-QEL-Workspace': ws } : {}),
  };
  const res = await fetch(url, {
    ...init,
    headers: { ...headers, ...(init?.headers ?? {}) },
  });
  if (!res.ok) {
    let detail = `HTTP ${res.status}`;
    try {
      const data = await res.json();
      if (typeof data.detail === 'string') detail = data.detail;
    } catch {
      // ignore
    }
    throw new Error(detail);
  }
  return res.json() as Promise<T>;
}

export const labApi = {
  snapshot: () => http<LabSnapshot>('/api/snapshot'),
  createChannel: (payload: {
    sender_id: string;
    recipient_id: string;
    amount: number;
    theta_deg: number;
    asset_id?: string | null;
    qkd_session_id?: string | null;
    use_repeaters?: boolean;
    transport_mode?: TransportMode;
    auto_mine: boolean;
    pqc_public_key?: string | null;
    pqc_message?: string | null;
    pqc_signature?: string[] | null;
  }) =>
    http<{ channel: { channel_id: string; pqc_sig_verified: boolean }; message: string }>('/api/channels', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  measureChannel: (channel_id: string, mode: MeasurementMode = 'born') =>
    http<{ message: string; channel: { state: string } }>('/api/channels/measure', {
      method: 'POST',
      body: JSON.stringify({ channel_id, mode }),
    }),
  intercept: (payload: {
    channel_id?: string | null;
    asset_id?: string | null;
    sender_id?: string | null;
    recipient_id?: string | null;
  }) =>
    http<{ message: string }>('/api/channels/intercept', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  mine: () => http<{ message: string }>('/api/blocks/mine', { method: 'POST' }),
  runBb84: (payload: {
    sender_id: string;
    recipient_id: string;
    num_qubits: number;
    eve_present: boolean;
    eve_intercept_rate: number;
    transport_mode?: TransportMode;
    realistic_optics?: boolean;
  }) =>
    http<Bb84Session>('/api/bb84', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  etsiStatus: (masterSaeId: string, slaveSaeId: string) =>
    http<EtsiStatusResponse>(
      `/api/v1/keys/sae-${encodeURIComponent(slaveSaeId)}/status?master_sae_id=sae-${encodeURIComponent(masterSaeId)}`
    ),
  etsiEncKeys: (masterSaeId: string, slaveSaeId: string, number = 1, transport_mode: TransportMode = 'leo_satellite') =>
    http<EtsiKeyContainerResponse>(
      `/api/v1/keys/sae-${encodeURIComponent(slaveSaeId)}/enc_keys?master_sae_id=sae-${encodeURIComponent(masterSaeId)}`,
      {
        method: 'POST',
        body: JSON.stringify({ number, size: 256, transport_mode }),
      }
    ),
  runChsh: (payload: {
    sender_id: string;
    recipient_id: string;
    theta_deg: number;
    shots_per_setting: number;
    use_repeaters: boolean;
    transport_mode?: TransportMode;
    manual_noise_p?: number | null;
  }) =>
    http<ChshResult>('/api/chsh', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  auditChain: () => http<ChainAuditResponse>('/api/chain/audit'),
  merkleProof: (txId: string) => http<MerkleProofResponse>(`/api/chain/proof/${txId}`),
  tamperTest: (blockIndex?: number) =>
    http<TamperSimulationResponse>(
      blockIndex ? `/api/chain/tamper-test?block_index=${blockIndex}` : '/api/chain/tamper-test',
      { method: 'POST' }
    ),
  addNode: (payload: {
    city: string;
    operator: string;
    lat: number;
    lon: number;
    balance?: number;
    role?: string;
  }) =>
    http<{ id: string; city: string }>('/api/nodes', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  removeNode: (nodeId: string) =>
    http<{ message: string }>(`/api/nodes/${nodeId}`, { method: 'DELETE' }),
  createCovenant: (payload: {
    title: string;
    beneficiary_label: string;
    beneficiary_node_id: string;
    underwriter_node_id: string;
    premium_chy: number;
    payout_chy: number;
    threshold_value: number;
  }) =>
    http<QuantumCovenant>('/api/covenants', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  resolveCovenant: (covenant_id: string, observed_rainfall_mm: number) =>
    http<QuantumCovenant>('/api/covenants/resolve', {
      method: 'POST',
      body: JSON.stringify({ covenant_id, observed_rainfall_mm }),
    }),
  reset: () => http<LabSnapshot>('/api/reset', { method: 'POST' }),
  exportChshQasm: (thetaDeg: number) =>
    http<ChshQasmBundleResponse>(`/api/qasm/chsh?theta_deg=${encodeURIComponent(thetaDeg)}`),
  complianceReport: () => http<ComplianceReportResponse>('/api/compliance/report'),
  runE91: (payload: {
    sender_id: string;
    recipient_id: string;
    num_pairs: number;
    eve_present: boolean;
    eve_intercept_rate: number;
    transport_mode?: TransportMode;
  }) =>
    http<Bb84Session>('/api/e91', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  fetchWeatherOracle: (nodeId: string) =>
    http<WeatherOracleResponse>(`/api/oracle/weather/${encodeURIComponent(nodeId)}`),
  decoyAnalysis: (payload: {
    sender_id: string;
    recipient_id: string;
    transport_mode: TransportMode;
    mu?: number;
    nu?: number;
    pns_attack: boolean;
  }) =>
    http<DecoyAnalysisResponse>('/api/qkd/decoy-analysis', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  etsiHybridKey: (
    masterSaeId: string,
    slaveSaeId: string,
    transport_mode: TransportMode = 'leo_satellite',
    pqc_shared_secret_hex?: string
  ) =>
    http<HybridKeyResponse>(
      `/api/v1/keys/sae-${encodeURIComponent(slaveSaeId)}/hybrid_key?master_sae_id=sae-${encodeURIComponent(masterSaeId)}`,
      {
        method: 'POST',
        body: JSON.stringify(
          pqc_shared_secret_hex ? { transport_mode, pqc_shared_secret_hex } : { transport_mode }
        ),
      }
    ),
  corridorBenchmark: (trials = 6, shots_per_setting = 100) =>
    http<CorridorBenchmarkResponse>(
      `/api/benchmark/corridors?trials=${encodeURIComponent(trials)}&shots_per_setting=${encodeURIComponent(shots_per_setting)}`
    ),
  copilot: (question: string, history: CopilotMessage[] = []) =>
    http<CopilotResponse>('/api/ai/copilot', {
      method: 'POST',
      body: JSON.stringify({ question, history }),
    }),
  triage: () => http<TriageReportResponse>('/api/ai/triage'),
};

export function connectLabSocket(
  onPayload: (payload: WsPayload) => void,
  onStatus: (online: boolean) => void
): () => void {
  let closed = false;
  let ws: WebSocket | null = null;
  let timer: number | null = null;

  const open = () => {
    if (closed) return;
    const proto = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
    const wsPath = withWorkspaceQuery('/ws');
    ws = new WebSocket(`${proto}//${window.location.host}${wsPath}`);
    ws.onopen = () => !closed && onStatus(true);
    ws.onmessage = (e) => {
      if (closed) return;
      try {
        onPayload(JSON.parse(e.data) as WsPayload);
      } catch {
        // ignore
      }
    };
    ws.onclose = () => {
      if (closed) return;
      onStatus(false);
      timer = window.setTimeout(open, 2000);
    };
    ws.onerror = () => ws?.close();
  };
  open();
  return () => {
    closed = true;
    if (timer !== null) window.clearTimeout(timer);
    ws?.close();
  };
}
