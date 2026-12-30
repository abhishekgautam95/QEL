import { FormEvent, useState } from 'react';
import { CloudRain, CheckCircle2, FileCode2, Satellite, ShieldCheck } from 'lucide-react';
import { labApi } from '../lib/api';
import { HubNode, QuantumCovenant, WeatherOracleResponse } from '../types';

interface CovenantsPanelProps {
  nodes: HubNode[];
  covenants: QuantumCovenant[];
  busy: boolean;
  onCreate: (payload: {
    title: string;
    beneficiary_label: string;
    beneficiary_node_id: string;
    underwriter_node_id: string;
    premium_chy: number;
    payout_chy: number;
    threshold_value: number;
  }) => Promise<void>;
  onResolve: (covenantId: string, rainfallMm: number) => Promise<void>;
}

export function CovenantsPanel({
  nodes,
  covenants,
  busy,
  onCreate,
  onResolve,
}: CovenantsPanelProps) {
  const [title, setTitle] = useState('Monsoon Drought Shield');
  const [beneficiary, setBeneficiary] = useState('Anjali');
  const [beneficiaryNode, setBeneficiaryNode] = useState('delhi');
  const [underwriterNode, setUnderwriterNode] = useState('zurich');
  const [premium, setPremium] = useState('25');
  const [payout, setPayout] = useState('120');
  const [threshold, setThreshold] = useState('150');
  const [rainfallById, setRainfallById] = useState<Record<string, number>>({});
  const [oracleById, setOracleById] = useState<Record<string, WeatherOracleResponse>>({});
  const [fetchingId, setFetchingId] = useState<string | null>(null);

  const byId = new Map(nodes.map((n) => [n.id, n]));

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    if (!title.trim()) return;
    await onCreate({
      title: title.trim(),
      beneficiary_label: beneficiary.trim() || 'Anjali',
      beneficiary_node_id: beneficiaryNode,
      underwriter_node_id: underwriterNode,
      premium_chy: Number(premium) || 25,
      payout_chy: Number(payout) || 120,
      threshold_value: Number(threshold) || 150,
    });
  };

  return (
    <div className="flex flex-col gap-3.5 h-full overflow-y-auto lab-scroll pr-1">
      <div className="space-y-2.5">
        <div className="flex items-center justify-between px-0.5">
          <h2 className="text-xs font-mono uppercase tracking-wider text-cyan-300 font-semibold flex items-center gap-1.5">
            <CloudRain size={14} /> Active Quantum Covenants ({covenants.length})
          </h2>
          <span className="text-[9.5px] font-mono text-slate-400">Satellite Weather Oracle</span>
        </div>

        {covenants.map((cov) => {
          const reading = rainfallById[cov.covenant_id] ?? 110;
          const willPayout = reading < cov.threshold_value;
          const bCity = byId.get(cov.beneficiary_node_id)?.city ?? cov.beneficiary_node_id;
          const uCity = byId.get(cov.underwriter_node_id)?.city ?? cov.underwriter_node_id;

          return (
            <div
              key={cov.covenant_id}
              className={`glass-panel rounded-xl p-3.5 space-y-2.5 ${
                cov.state === 'payout'
                  ? 'border-emerald-500/40'
                  : cov.state === 'premium_retained'
                    ? 'border-slate-600/50'
                    : 'border-amber-500/40'
              }`}
            >
              <div className="flex items-start justify-between gap-2">
                <div>
                  <div className="text-xs font-semibold text-white">{cov.title}</div>
                  <div className="text-[10px] font-mono text-slate-400 mt-0.5">
                    {cov.beneficiary_label} ({bCity}) ↔ Underwriter ({uCity})
                  </div>
                </div>
                <span
                  className={`px-2 py-0.5 rounded-full text-[9px] font-mono uppercase border ${
                    cov.state === 'payout'
                      ? 'bg-emerald-500/15 text-emerald-300 border-emerald-500/40'
                      : cov.state === 'premium_retained'
                        ? 'bg-slate-700/40 text-slate-200 border-slate-500/40'
                        : 'bg-amber-500/15 text-amber-300 border-amber-500/40'
                  }`}
                >
                  {cov.state === 'premium_retained' ? 'retained' : cov.state}
                </span>
              </div>

              <div className="grid grid-cols-3 gap-1.5 text-center font-mono text-[10px] tabular-nums">
                <div className="rounded-lg bg-[#050810] border border-slate-800 py-1.5">
                  <div className="text-slate-500 text-[8.5px]">PREMIUM</div>
                  <div className="text-slate-200 font-semibold">{cov.premium_chy} CHY</div>
                </div>
                <div className="rounded-lg bg-[#050810] border border-slate-800 py-1.5">
                  <div className="text-slate-500 text-[8.5px]">PAYOUT</div>
                  <div className="text-emerald-300 font-semibold">{cov.payout_chy} CHY</div>
                </div>
                <div className="rounded-lg bg-[#050810] border border-slate-800 py-1.5">
                  <div className="text-slate-500 text-[8.5px]">TRIGGER</div>
                  <div className="text-cyan-300 font-semibold">&lt; {cov.threshold_value} mm</div>
                </div>
              </div>

              {cov.state === 'superposed' ? (
                <div className="space-y-2 pt-0.5">
                  <div className="flex items-center justify-between text-[10px] font-mono">
                    <span className="text-slate-400">
                      Monsoon Rainfall Oracle: <strong className="text-cyan-200">{reading} mm</strong>
                    </span>
                    <span className={willPayout ? 'text-emerald-300' : 'text-slate-300'}>
                      → {willPayout ? 'PAYOUT' : 'PREMIUM RETAINED'}
                    </span>
                  </div>
                  <input
                    type="range"
                    min="0"
                    max="300"
                    step="5"
                    value={reading}
                    onChange={(e) =>
                      setRainfallById((prev) => ({
                        ...prev,
                        [cov.covenant_id]: Number(e.target.value),
                      }))
                    }
                    className="w-full"
                  />
                  {oracleById[cov.covenant_id] && (
                    <div className="rounded-lg bg-emerald-950/25 border border-emerald-500/35 px-2.5 py-1.5 text-[9.5px] font-mono text-emerald-200 space-y-0.5">
                      <div className="flex items-center justify-between">
                        <span>WOTS+-SHA256 Oracle Verified</span>
                        <span className="text-cyan-300">{oracleById[cov.covenant_id].source}</span>
                      </div>
                      <div className="text-slate-400 truncate">
                        sig: {oracleById[cov.covenant_id].pqc_signature_preview}
                      </div>
                    </div>
                  )}
                  <div className="grid grid-cols-2 gap-1.5">
                    <button
                      type="button"
                      disabled={busy || fetchingId === cov.covenant_id}
                      onClick={() => {
                        setFetchingId(cov.covenant_id);
                        void labApi
                          .fetchWeatherOracle(cov.beneficiary_node_id)
                          .then((res) => {
                            setOracleById((prev) => ({ ...prev, [cov.covenant_id]: res }));
                            setRainfallById((prev) => ({
                              ...prev,
                              [cov.covenant_id]: Math.round(res.rainfall_30d_mm),
                            }));
                          })
                          .finally(() => setFetchingId(null));
                      }}
                      className="py-1.5 px-2 rounded-lg bg-slate-800 hover:bg-slate-700 border border-cyan-500/35 text-cyan-200 font-mono text-[10px] flex items-center justify-center gap-1 disabled:opacity-50"
                    >
                      <Satellite size={11} />{' '}
                      {fetchingId === cov.covenant_id ? 'Querying…' : 'Live PQC Oracle'}
                    </button>
                    <button
                      type="button"
                      disabled={busy}
                      onClick={() => void onResolve(cov.covenant_id, reading)}
                      className="py-1.5 px-2 rounded-lg bg-cyan-500 hover:bg-cyan-400 text-slate-950 font-mono font-bold text-[10.5px] uppercase tracking-wide flex items-center justify-center gap-1 disabled:opacity-50"
                    >
                      <ShieldCheck size={12} /> Collapse
                    </button>
                  </div>
                </div>
              ) : (
                <div className="text-[10.5px] font-mono text-slate-300 bg-[#050810]/80 border border-slate-800 rounded-lg px-2.5 py-2 flex items-center gap-1.5">
                  <CheckCircle2 size={12} className="text-emerald-400 shrink-0" />
                  <span>{cov.outcome}</span>
                </div>
              )}
            </div>
          );
        })}
      </div>

      <form onSubmit={submit} className="glass-panel rounded-xl p-3.5 space-y-2.5">
        <h3 className="text-[11px] font-mono uppercase tracking-wider text-slate-300 font-semibold flex items-center gap-1.5">
          <FileCode2 size={13} className="text-cyan-300" /> New Crop Insurance Covenant
        </h3>
        <div className="grid grid-cols-2 gap-2">
          <input
            value={title}
            onChange={(e) => setTitle(e.target.value)}
            placeholder="Covenant title"
            className="qel-input px-2.5 py-1.5 text-xs text-slate-100"
          />
          <input
            value={beneficiary}
            onChange={(e) => setBeneficiary(e.target.value)}
            placeholder="Beneficiary"
            className="qel-input px-2.5 py-1.5 text-xs text-slate-100"
          />
        </div>
        <div className="grid grid-cols-2 gap-2">
          <select
            value={beneficiaryNode}
            onChange={(e) => setBeneficiaryNode(e.target.value)}
            className="qel-input px-2 py-1.5 text-xs text-slate-100"
          >
            {nodes.map((n) => (
              <option key={n.id} value={n.id}>
                Farmer: {n.city}
              </option>
            ))}
          </select>
          <select
            value={underwriterNode}
            onChange={(e) => setUnderwriterNode(e.target.value)}
            className="qel-input px-2 py-1.5 text-xs text-slate-100"
          >
            {nodes
              .filter((n) => n.id !== beneficiaryNode)
              .map((n) => (
                <option key={n.id} value={n.id}>
                  Pool: {n.city}
                </option>
              ))}
          </select>
        </div>
        <div className="grid grid-cols-3 gap-2">
          <label className="text-[9.5px] font-mono text-slate-400 flex flex-col gap-1">
            Premium (CHY)
            <input
              type="number"
              value={premium}
              onChange={(e) => setPremium(e.target.value)}
              className="qel-input px-2 py-1 text-xs text-slate-100 tabular-nums"
            />
          </label>
          <label className="text-[9.5px] font-mono text-slate-400 flex flex-col gap-1">
            Payout (CHY)
            <input
              type="number"
              value={payout}
              onChange={(e) => setPayout(e.target.value)}
              className="qel-input px-2 py-1 text-xs text-slate-100 tabular-nums"
            />
          </label>
          <label className="text-[9.5px] font-mono text-slate-400 flex flex-col gap-1">
            Threshold (mm)
            <input
              type="number"
              value={threshold}
              onChange={(e) => setThreshold(e.target.value)}
              className="qel-input px-2 py-1 text-xs text-slate-100 tabular-nums"
            />
          </label>
        </div>
        <button
          type="submit"
          disabled={busy}
          className="w-full py-1.5 rounded-lg bg-slate-800 hover:bg-slate-700 border border-slate-600 text-slate-100 font-mono text-[11px] font-semibold uppercase tracking-wide disabled:opacity-50"
        >
          Weave Covenant into Superposition
        </button>
      </form>
    </div>
  );
}
