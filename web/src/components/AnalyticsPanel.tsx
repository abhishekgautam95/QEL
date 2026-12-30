import { FormEvent, useState } from 'react';
import { BarChart3, Download, FileCheck2, Globe2, Plus, ShieldCheck, Trash2 } from 'lucide-react';
import { labApi, withWorkspaceQuery } from '../lib/api';
import {
  Bb84Session,
  ChshResult,
  ComplianceReportResponse,
  HubNode,
  LabMetrics,
  TokenomicsSnapshot,
} from '../types';

interface AnalyticsPanelProps {
  nodes: HubNode[];
  metrics: LabMetrics;
  tokenomics: TokenomicsSnapshot;
  chshRuns: ChshResult[];
  bb84Sessions: Bb84Session[];
  busy: boolean;
  onAddNode: (payload: {
    city: string;
    operator: string;
    lat: number;
    lon: number;
    role: string;
  }) => Promise<void>;
  onRemoveNode: (nodeId: string) => Promise<void>;
}

const CORE_IDS = new Set(['delhi', 'zurich', 'san-francisco', 'tokyo']);

const PRESET_HUBS = [
  { city: 'London', operator: 'Arthur', lat: 51.5072, lon: -0.1276, role: 'Atlantic Bridge' },
  { city: 'Singapore', operator: 'Mei', lat: 1.3521, lon: 103.8198, role: 'Subsea Relay' },
  { city: 'Sydney', operator: 'Liam', lat: -33.8688, lon: 151.2093, role: 'APAC Edge' },
  { city: 'New York', operator: 'Maya', lat: 40.7128, lon: -74.006, role: 'East Coast Hub' },
  { city: 'Bengaluru', operator: 'Rohan', lat: 12.9716, lon: 77.5946, role: 'Research Lab' },
];

export function AnalyticsPanel({
  nodes,
  metrics,
  tokenomics,
  chshRuns,
  bb84Sessions,
  busy,
  onAddNode,
  onRemoveNode,
}: AnalyticsPanelProps) {
  const [city, setCity] = useState('');
  const [operator, setOperator] = useState('');
  const [lat, setLat] = useState('0');
  const [lon, setLon] = useState('0');
  const [compliance, setCompliance] = useState<ComplianceReportResponse | null>(null);
  const [auditing, setAuditing] = useState(false);

  const existingIds = new Set(nodes.map((n) => n.id));
  const totalCh = Math.max(1, metrics.total_channels);
  const chshChrono = [...chshRuns].reverse().slice(-12);
  const bb84Chrono = [...bb84Sessions].reverse().slice(-12);

  const handleCustomSubmit = async (e: FormEvent) => {
    e.preventDefault();
    if (!city.trim() || !operator.trim()) return;
    await onAddNode({
      city: city.trim(),
      operator: operator.trim(),
      lat: Number(lat),
      lon: Number(lon),
      role: 'Custom Hub',
    });
    setCity('');
    setOperator('');
  };

  return (
    <div className="flex flex-col gap-3.5 h-full overflow-y-auto lab-scroll pr-1">
      {/* Enterprise CISO Quantum-Readiness & Compliance Dossier */}
      <div className="rounded-xl bg-slate-900/75 border border-cyan-500/30 p-3.5 space-y-2.5">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h2 className="text-xs font-mono uppercase tracking-wider text-cyan-300 font-semibold flex items-center gap-1.5">
            <ShieldCheck size={14} /> CISO Quantum-Readiness Audit
          </h2>
          <div className="flex items-center gap-1.5">
            <button
              type="button"
              disabled={busy || auditing}
              onClick={() => {
                setAuditing(true);
                void labApi
                  .complianceReport()
                  .then(setCompliance)
                  .finally(() => setAuditing(false));
              }}
              className="px-2.5 py-1 rounded bg-cyan-500/15 hover:bg-cyan-500/25 border border-cyan-400/45 text-[10px] font-mono text-cyan-100 flex items-center gap-1 disabled:opacity-50"
            >
              <FileCheck2 size={11} /> {auditing ? 'Scoring…' : 'Run NIST/ETSI Audit'}
            </button>
            <a
              href={withWorkspaceQuery('/api/export/compliance.md')}
              download="qel-ciso-compliance-audit.md"
              className="px-2 py-1 rounded bg-slate-800 hover:bg-slate-700 border border-slate-600 text-[9.5px] font-mono text-emerald-200 flex items-center gap-1"
              title="Download Executive Markdown Compliance Dossier"
            >
              <Download size={10} /> Audit .MD
            </a>
          </div>
        </div>
        {compliance ? (
          <div className="space-y-2">
            <div className="flex items-center justify-between rounded-lg bg-[#050810] border border-slate-800 px-3 py-2 font-mono">
              <div>
                <div className="text-[9px] text-slate-400 uppercase">Readiness Tier</div>
                <div className="text-xs font-semibold text-emerald-300">{compliance.readiness_tier}</div>
              </div>
              <div className="text-right tabular-nums">
                <div className="text-base font-bold text-cyan-200">{compliance.readiness_score}/100</div>
                <div className="text-[8.5px] text-slate-500">CNSA 2.0 · ETSI 014</div>
              </div>
            </div>
            <div className="space-y-1">
              {compliance.controls.map((c) => (
                <div
                  key={c.control_id}
                  className="rounded bg-slate-950/80 border border-slate-800/90 px-2.5 py-1.5 text-[9.5px] font-mono space-y-0.5"
                >
                  <div className="flex items-center justify-between">
                    <span className="text-slate-200 font-semibold">{c.control_id}</span>
                    <span
                      className={
                        c.status === 'pass'
                          ? 'text-emerald-300 uppercase'
                          : c.status === 'advisory'
                            ? 'text-cyan-300 uppercase'
                            : 'text-amber-300 uppercase'
                      }
                    >
                      {c.status}
                    </span>
                  </div>
                  <div className="text-slate-400 leading-snug">{c.detail}</div>
                </div>
              ))}
            </div>
          </div>
        ) : (
          <p className="text-[10px] font-mono text-slate-400">
            Evaluate live topology against <strong>NIST FIPS 205 (WOTS+)</strong>,{' '}
            <strong>ETSI GS QKD 014</strong>, <strong>LEO Satellite Continuity</strong>, and{' '}
            <strong>Merkle Escrow Solvency</strong>.
          </p>
        )}
      </div>

      {/* Channel outcome breakdown */}
      <div className="rounded-xl bg-slate-900/70 border border-slate-800 p-3.5 space-y-2.5">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h2 className="text-xs font-mono uppercase tracking-wider text-sky-300 font-semibold flex items-center gap-1.5">
            <BarChart3 size={14} /> Collapse Distribution
          </h2>
          <div className="flex items-center gap-1">
            <a
              href={withWorkspaceQuery('/api/export')}
              download="qel-lab-report.json"
              className="px-2 py-1 rounded bg-slate-800 hover:bg-slate-700 border border-slate-600 text-[9.5px] font-mono text-sky-200 flex items-center gap-1 transition-colors"
              title="Download full reproducible JSON lab report"
            >
              <Download size={10} /> JSON
            </a>
            <a
              href={withWorkspaceQuery('/api/export/chsh.csv')}
              download="qel-chsh-runs.csv"
              className="px-2 py-1 rounded bg-slate-800 hover:bg-slate-700 border border-slate-600 text-[9.5px] font-mono text-emerald-200 flex items-center gap-1 transition-colors"
              title="Download CHSH experiment runs as CSV"
            >
              CHSH CSV
            </a>
            <a
              href={withWorkspaceQuery('/api/export/bb84.csv')}
              download="qel-bb84-sessions.csv"
              className="px-2 py-1 rounded bg-slate-800 hover:bg-slate-700 border border-slate-600 text-[9.5px] font-mono text-cyan-200 flex items-center gap-1 transition-colors"
              title="Download BB84 QKD sessions as CSV"
            >
              BB84 CSV
            </a>
          </div>
        </div>

        <div className="h-3 rounded-full bg-slate-950 border border-slate-800 overflow-hidden flex">
          <div
            className="bg-amber-400/85 h-full"
            style={{ width: `${(metrics.superposed_channels / totalCh) * 100}%` }}
            title={`Superposed: ${metrics.superposed_channels}`}
          />
          <div
            className="bg-emerald-400/85 h-full"
            style={{ width: `${(metrics.confirmed_channels / totalCh) * 100}%` }}
            title={`Confirmed: ${metrics.confirmed_channels}`}
          />
          <div
            className="bg-slate-400/75 h-full"
            style={{ width: `${(metrics.voided_channels / totalCh) * 100}%` }}
            title={`Voided: ${metrics.voided_channels}`}
          />
          <div
            className="bg-rose-500/85 h-full"
            style={{ width: `${(metrics.intercepted_channels / totalCh) * 100}%` }}
            title={`Intercepted: ${metrics.intercepted_channels}`}
          />
        </div>

        <div className="grid grid-cols-4 gap-1.5 text-center font-mono text-[10px] tabular-nums">
          <div className="rounded bg-amber-950/25 border border-amber-500/30 py-1.5">
            <div className="text-amber-300 font-bold">{metrics.superposed_channels}</div>
            <div className="text-[8.5px] text-slate-400">Superp</div>
          </div>
          <div className="rounded bg-emerald-950/25 border border-emerald-500/30 py-1.5">
            <div className="text-emerald-300 font-bold">{metrics.confirmed_channels}</div>
            <div className="text-[8.5px] text-slate-400">Settled</div>
          </div>
          <div className="rounded bg-slate-950 border border-slate-700 py-1.5">
            <div className="text-slate-200 font-bold">{metrics.voided_channels}</div>
            <div className="text-[8.5px] text-slate-400">Voided</div>
          </div>
          <div className="rounded bg-rose-950/25 border border-rose-500/30 py-1.5">
            <div className="text-rose-300 font-bold">{metrics.intercepted_channels}</div>
            <div className="text-[8.5px] text-slate-400">Eve</div>
          </div>
        </div>
      </div>

      {/* The Chhaya Weave — Tokenomics & Supply Decay Curve */}
      <div className="glass-panel rounded-xl p-3.5 space-y-2.5">
        <div className="flex items-center justify-between">
          <h2 className="text-xs font-mono uppercase tracking-wider text-cyan-300 font-semibold">
            Chhaya (CHY) Weave Tokenomics
          </h2>
          <span className="text-[10px] font-mono text-slate-400 tabular-nums">
            {tokenomics.utilization_pct.toFixed(2)}% of cap
          </span>
        </div>
        <div className="grid grid-cols-4 gap-1.5 text-center font-mono text-[10px] tabular-nums">
          <div className="rounded-lg bg-[#050810] border border-slate-800 py-1.5">
            <div className="text-[8.5px] text-slate-500">CIRCULATING</div>
            <div className="text-cyan-200 font-bold">{tokenomics.circulating_chy.toFixed(0)}</div>
          </div>
          <div className="rounded-lg bg-[#050810] border border-amber-500/25 py-1.5">
            <div className="text-[8.5px] text-slate-500">ESCROWED</div>
            <div className="text-amber-300 font-bold">{tokenomics.locked_escrow_chy.toFixed(0)}</div>
          </div>
          <div className="rounded-lg bg-[#050810] border border-slate-800 py-1.5">
            <div className="text-[8.5px] text-slate-500">WOVEN</div>
            <div className="text-emerald-300 font-bold">+{tokenomics.woven_rewards_chy.toFixed(1)}</div>
          </div>
          <div className="rounded-lg bg-[#050810] border border-slate-800 py-1.5">
            <div className="text-[8.5px] text-slate-500">NEXT BLK</div>
            <div className="text-sky-300 font-bold">{tokenomics.current_reward_chy.toFixed(2)}</div>
          </div>
        </div>
        <svg viewBox="0 0 320 62" className="w-full h-auto block" role="img" aria-label="Chhaya weaving reward decay curve">
          <line x1="0" y1="54" x2="320" y2="54" stroke="#334155" strokeWidth="1" />
          {/* Decay curve R(s) = R0 * (1 - s/C) */}
          <path
            d="M 4 10 L 316 54"
            fill="none"
            stroke="#22d3ee"
            strokeWidth="2"
            strokeDasharray="4 2"
            opacity="0.7"
          />
          <circle
            cx={4 + (tokenomics.utilization_pct / 100) * 312}
            cy={10 + (tokenomics.utilization_pct / 100) * 44}
            r="4.5"
            fill="#10b981"
          />
          <text x="6" y="8" fill="#94a3b8" fontSize="8" fontFamily="monospace">
            {tokenomics.base_reward_chy} CHY/blk
          </text>
          <text x="314" y="50" textAnchor="end" fill="#64748b" fontSize="8" fontFamily="monospace">
            Cap: {(tokenomics.supply_cap_chy / 1_000_000).toFixed(1)}M CHY
          </text>
        </svg>
      </div>

      {/* CHSH S History Chart */}
      <div className="rounded-xl bg-slate-900/70 border border-slate-800 p-3.5 space-y-2">
        <div className="flex items-center justify-between text-[11px] font-mono">
          <span className="text-slate-200 font-semibold">CHSH S History</span>
          <span className="text-[9.5px] text-slate-400">Dashed: S=2.0 classical bound</span>
        </div>
        {chshChrono.length === 0 ? (
          <div className="text-[10px] font-mono text-slate-500 py-4 text-center">
            Run a Bell / CHSH test to populate trend chart.
          </div>
        ) : (
          <svg viewBox="0 0 320 96" className="w-full h-auto block">
            {/* Tsirelson line 2.828 */}
            <line x1="0" y1="8" x2="320" y2="8" stroke="#38bdf8" strokeWidth="0.8" strokeDasharray="3 3" opacity="0.55" />
            {/* Classical limit S=2.0 */}
            <line
              x1="0"
              y1={90 - (2.0 / 2.8284) * 82}
              x2="320"
              y2={90 - (2.0 / 2.8284) * 82}
              stroke="#fb7185"
              strokeWidth="1"
              strokeDasharray="4 3"
            />
            {chshChrono.map((r, i) => {
              const slot = 320 / Math.max(1, chshChrono.length);
              const bw = Math.max(8, slot * 0.62);
              const h = Math.min(82, (r.s_exp / 2.8284) * 82);
              const x = i * slot + (slot - bw) / 2;
              const y = 90 - h;
              return (
                <g key={r.run_id}>
                  <rect
                    x={x}
                    y={y}
                    width={bw}
                    height={h}
                    rx="3"
                    fill={r.bell_violated ? '#34d399' : '#fbbf24'}
                    opacity="0.88"
                  />
                  <text
                    x={x + bw / 2}
                    y={Math.max(10, y - 3)}
                    textAnchor="middle"
                    fill="#cbd5e1"
                    fontSize="8"
                    fontFamily="monospace"
                  >
                    {r.s_exp.toFixed(2)}
                  </text>
                </g>
              );
            })}
          </svg>
        )}
      </div>

      {/* BB84 QBER History Chart */}
      <div className="rounded-xl bg-slate-900/70 border border-slate-800 p-3.5 space-y-2">
        <div className="flex items-center justify-between text-[11px] font-mono">
          <span className="text-slate-200 font-semibold">BB84 QBER History</span>
          <span className="text-[9.5px] text-amber-300/80">Dashed: 11% threshold</span>
        </div>
        {bb84Chrono.length === 0 ? (
          <div className="text-[10px] font-mono text-slate-500 py-4 text-center">
            Run a BB84 exchange to populate QBER chart.
          </div>
        ) : (
          <svg viewBox="0 0 320 96" className="w-full h-auto block">
            <line
              x1="0"
              y1={90 - (0.11 / 0.45) * 82}
              x2="320"
              y2={90 - (0.11 / 0.45) * 82}
              stroke="#fbbf24"
              strokeWidth="1"
              strokeDasharray="4 3"
            />
            {bb84Chrono.map((s, i) => {
              const slot = 320 / Math.max(1, bb84Chrono.length);
              const bw = Math.max(8, slot * 0.62);
              const h = Math.max(3, Math.min(82, (s.qber / 0.45) * 82));
              const x = i * slot + (slot - bw) / 2;
              const y = 90 - h;
              return (
                <g key={s.session_id}>
                  <rect
                    x={x}
                    y={y}
                    width={bw}
                    height={h}
                    rx="3"
                    fill={s.status === 'secure' ? '#38bdf8' : '#fb7185'}
                    opacity="0.88"
                  />
                  <text
                    x={x + bw / 2}
                    y={Math.max(10, y - 3)}
                    textAnchor="middle"
                    fill="#cbd5e1"
                    fontSize="8"
                    fontFamily="monospace"
                  >
                    {(s.qber * 100).toFixed(0)}%
                  </text>
                </g>
              );
            })}
          </svg>
        )}
      </div>

      {/* Dynamic Network Topology */}
      <div className="rounded-xl bg-slate-900/70 border border-slate-800 p-3.5 space-y-2.5">
        <div className="flex items-center justify-between">
          <h2 className="text-xs font-mono uppercase tracking-wider text-sky-300 font-semibold flex items-center gap-1.5">
            <Globe2 size={14} /> Quantum Hub Topology ({nodes.length}/12)
          </h2>
        </div>

        <div className="flex flex-wrap gap-1.5">
          {PRESET_HUBS.map((p) => {
            const slug = p.city.toLowerCase().replace(/\s+/g, '-');
            const exists = existingIds.has(slug);
            return (
              <button
                key={p.city}
                type="button"
                disabled={busy || exists}
                onClick={() => void onAddNode(p)}
                className="px-2 py-1 rounded-md border text-[10px] font-mono flex items-center gap-1 bg-slate-950 border-slate-700 text-slate-200 hover:border-sky-400 hover:text-sky-200 disabled:opacity-35"
              >
                <Plus size={10} /> {p.city}
              </button>
            );
          })}
        </div>

        <form onSubmit={handleCustomSubmit} className="grid grid-cols-4 gap-1.5">
          <input
            value={city}
            onChange={(e) => setCity(e.target.value)}
            placeholder="City"
            className="bg-slate-950 border border-slate-700 rounded px-2 py-1 text-[11px] font-mono text-slate-100"
          />
          <input
            value={operator}
            onChange={(e) => setOperator(e.target.value)}
            placeholder="Operator"
            className="bg-slate-950 border border-slate-700 rounded px-2 py-1 text-[11px] font-mono text-slate-100"
          />
          <input
            type="number"
            step="0.1"
            value={lat}
            onChange={(e) => setLat(e.target.value)}
            placeholder="Lat"
            className="bg-slate-950 border border-slate-700 rounded px-2 py-1 text-[11px] font-mono text-slate-100"
          />
          <div className="flex gap-1">
            <input
              type="number"
              step="0.1"
              value={lon}
              onChange={(e) => setLon(e.target.value)}
              placeholder="Lon"
              className="w-full min-w-0 bg-slate-950 border border-slate-700 rounded px-2 py-1 text-[11px] font-mono text-slate-100"
            />
            <button
              type="submit"
              disabled={busy || !city.trim() || !operator.trim()}
              className="px-2 rounded bg-sky-500 text-slate-950 font-bold text-xs disabled:opacity-40 shrink-0"
              title="Add custom hub"
            >
              +
            </button>
          </div>
        </form>

        <div className="space-y-1">
          {nodes.map((n) => (
            <div
              key={n.id}
              className="flex items-center justify-between text-[10px] font-mono px-2 py-1 rounded bg-slate-950/70 border border-slate-800/80"
            >
              <span className="text-slate-200">
                {n.city} <span className="text-slate-500">({n.operator})</span> ·{' '}
                <span className="text-slate-400">
                  {n.lat.toFixed(1)}°, {n.lon.toFixed(1)}°
                </span>
              </span>
              {CORE_IDS.has(n.id) ? (
                <span className="text-[9px] uppercase text-sky-400/70">core</span>
              ) : (
                <button
                  type="button"
                  disabled={busy}
                  onClick={() => void onRemoveNode(n.id)}
                  className="text-rose-400 hover:text-rose-300 disabled:opacity-40"
                  title={`Remove ${n.city}`}
                >
                  <Trash2 size={11} />
                </button>
              )}
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}
