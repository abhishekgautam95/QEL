import {
  Bb84Session,
  ChainAuditResponse,
  ChshResult,
  LabSnapshot,
  MeasurementMode,
  MerkleProofResponse,
  QuantumCovenant,
  TamperSimulationResponse,
  WsPayload,
} from '../types';

async function http<T>(url: string, init?: RequestInit): Promise<T> {
  const res = await fetch(url, {
    headers: { 'Content-Type': 'application/json', ...(init?.headers ?? {}) },
    ...init,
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
    auto_mine: boolean;
  }) =>
    http<{ channel: { channel_id: string }; message: string }>('/api/channels', {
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
  }) =>
    http<Bb84Session>('/api/bb84', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  runChsh: (payload: {
    sender_id: string;
    recipient_id: string;
    theta_deg: number;
    shots_per_setting: number;
    use_repeaters: boolean;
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
    ws = new WebSocket(`${proto}//${window.location.host}/ws`);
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
