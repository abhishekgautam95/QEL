import { FormEvent, useState } from 'react';
import { Check, Code2, Copy, FlaskConical, Satellite, ShieldAlert, ShieldCheck, Waves } from 'lucide-react';
import { labApi } from '../lib/api';
import { ChshQasmBundleResponse, ChshResult, CorridorBenchmarkResponse, HubNode, LinkNoiseInfo, TransportMode } from '../types';
import { BlochSphereSvg } from './BlochSphereSvg';
import { QuantumCircuitSvg } from './QuantumCircuitSvg';

interface ChshLabPanelProps {
  nodes: HubNode[];
  links: LinkNoiseInfo[];
  runs: ChshResult[];
  busy: boolean;
  onRun: (payload: {
    sender_id: string;
    recipient_id: string;
    theta_deg: number;
    shots_per_setting: number;
    use_repeaters: boolean;
    transport_mode: TransportMode;
    manual_noise_p?: number | null;
  }) => Promise<void>;
}

function findLink(links: LinkNoiseInfo[], a: string, b: string): LinkNoiseInfo | undefined {
  return links.find(
    (l) => (l.sender_id === a && l.recipient_id === b) || (l.sender_id === b && l.recipient_id === a)
  );
}

export function ChshLabPanel({ nodes, links, runs, busy, onRun }: ChshLabPanelProps) {
  const [senderId, setSenderId] = useState('delhi');
  const [recipientId, setRecipientId] = useState('san-francisco');
  const [thetaDeg, setThetaDeg] = useState(90);
  const [shots, setShots] = useState(400);
  const [transportMode, setTransportMode] = useState<TransportMode>('leo_satellite');
  const [overrideNoise, setOverrideNoise] = useState(false);
  const [manualP, setManualP] = useState(0.1);
  const [qasmBundle, setQasmBundle] = useState<ChshQasmBundleResponse | null>(null);
  const [codeLang, setCodeLang] = useState<'qasm3' | 'qiskit'>('qasm3');
  const [copiedCode, setCopiedCode] = useState(false);
  const [bench, setBench] = useState<CorridorBenchmarkResponse | null>(null);
  const [benchLoading, setBenchLoading] = useState(false);

  const byId = new Map(nodes.map((n) => [n.id, n]));
  const link = findLink(links, senderId, recipientId);
  const activeNoiseP = overrideNoise
    ? manualP
    : link
      ? transportMode === 'leo_satellite'
        ? link.noise_satellite_p
        : transportMode === 'repeater_mesh'
          ? link.noise_repeater_p
          : link.noise_direct_p
      : 0;
  const visibility = 1 - activeNoiseP;
  const sinT = Math.sin((thetaDeg * Math.PI) / 180);
  const sPreview = visibility * 2 * Math.sqrt(1 + sinT * sinT);

  const latest = runs[0] ?? null;

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    await onRun({
      sender_id: senderId,
      recipient_id: recipientId,
      theta_deg: thetaDeg,
      shots_per_setting: shots,
      use_repeaters: transportMode === 'repeater_mesh',
      transport_mode: transportMode,
      manual_noise_p: overrideNoise ? manualP : null,
    });
  };

  return (
    <div className="flex flex-col gap-3.5 h-full overflow-y-auto lab-scroll pr-1">
      <form onSubmit={submit} className="rounded-xl bg-slate-900/70 border border-slate-800 p-3.5 space-y-3">
        <div className="flex items-center justify-between gap-2">
          <h2 className="text-xs font-mono uppercase tracking-wider text-sky-300 font-semibold flex items-center gap-1.5">
            <FlaskConical size={14} /> E91 / CHSH Entanglement Certifier
          </h2>
          {link && (
            <span className="text-[10px] font-mono text-slate-400 tabular-nums">
              {link.distance_km.toFixed(0)} km · V={(visibility * 100).toFixed(0)}%
            </span>
          )}
        </div>

        <div className="grid grid-cols-2 gap-2">
          <label className="text-[10px] font-mono text-slate-400 flex flex-col gap-1">
            Hub A (Alice)
            <select
              value={senderId}
              onChange={(e) => {
                const v = e.target.value;
                setSenderId(v);
                if (v === recipientId) {
                  const other = nodes.find((n) => n.id !== v);
                  if (other) setRecipientId(other.id);
                }
              }}
              className="bg-slate-950 border border-slate-700 rounded px-2 py-1.5 text-xs text-slate-100"
            >
              {nodes.map((n) => (
                <option key={n.id} value={n.id}>
                  {n.city}
                </option>
              ))}
            </select>
          </label>
          <label className="text-[10px] font-mono text-slate-400 flex flex-col gap-1">
            Hub B (Bob)
            <select
              value={recipientId}
              onChange={(e) => setRecipientId(e.target.value)}
              className="bg-slate-950 border border-slate-700 rounded px-2 py-1.5 text-xs text-slate-100"
            >
              {nodes
                .filter((n) => n.id !== senderId)
                .map((n) => (
                  <option key={n.id} value={n.id}>
                    {n.city}
                  </option>
                ))}
            </select>
          </label>
        </div>

        {/* 3-Way Transport Medium Selector */}
        <div className="grid grid-cols-3 gap-1.5 font-mono text-[10px]">
          {(
            [
              ['direct_fiber', 'Direct Fiber'],
              ['repeater_mesh', 'BSM Repeaters'],
              ['leo_satellite', 'LEO Satellite'],
            ] as const
          ).map(([id, label]) => (
            <button
              key={id}
              type="button"
              disabled={overrideNoise}
              onClick={() => setTransportMode(id)}
              className={`py-1.5 px-2 rounded-lg border transition-colors flex items-center justify-center gap-1 disabled:opacity-40 ${
                transportMode === id && !overrideNoise
                  ? id === 'leo_satellite'
                    ? 'bg-purple-500/20 border-purple-400/50 text-purple-200 font-semibold'
                    : 'bg-emerald-500/15 border-emerald-400/50 text-emerald-200 font-semibold'
                  : 'bg-slate-950 border-slate-800 text-slate-400 hover:text-slate-200'
              }`}
            >
              {id === 'leo_satellite' && <Satellite size={11} />}
              <span>{label}</span>
            </button>
          ))}
        </div>

        <div className="rounded-lg bg-slate-950/90 border border-slate-800 px-2 py-2 flex items-center gap-2">
          <div className="flex-1 min-w-0">
            <QuantumCircuitSvg thetaDeg={thetaDeg} noiseP={activeNoiseP} showChshBasis />
          </div>
          <BlochSphereSvg thetaDeg={thetaDeg} noiseP={activeNoiseP} />
        </div>

        {link && !overrideNoise && transportMode === 'repeater_mesh' && link.repeater_swaps > 0 && (
          <div className="text-[10px] font-mono text-emerald-300 bg-emerald-950/25 border border-emerald-500/30 rounded px-2.5 py-1">
            Swap route ({link.repeater_swaps} BSM):{' '}
            {link.repeater_path.map((id) => byId.get(id)?.city ?? id).join(' → ')}
          </div>
        )}
        {link && !overrideNoise && transportMode === 'leo_satellite' && (
          <div className="text-[10px] font-mono text-purple-200 bg-purple-950/25 border border-purple-500/30 rounded px-2.5 py-1">
            LEO 550 km dual-downlink FSO ({link.satellite_loss_db} dB
            {link.satellite_oisl_hops > 0 ? `, ${link.satellite_oisl_hops} vacuum OISL hop` : ', single pass'})
          </div>
        )}

        <div className="grid grid-cols-2 gap-3">
          <label className="text-[10px] font-mono text-slate-400 flex flex-col gap-1">
            Angle θ: <strong className="text-sky-300">{thetaDeg}°</strong>
            <input
              type="range"
              min="0"
              max="180"
              step="5"
              value={thetaDeg}
              onChange={(e) => setThetaDeg(Number(e.target.value))}
              className="accent-sky-400"
            />
          </label>
          <label className="text-[10px] font-mono text-slate-400 flex flex-col gap-1">
            Shots / setting
            <select
              value={shots}
              onChange={(e) => setShots(Number(e.target.value))}
              className="bg-slate-950 border border-slate-700 rounded px-2 py-1 text-xs text-slate-100"
            >
              <option value={100}>100 shots (noisy)</option>
              <option value={400}>400 shots</option>
              <option value={1000}>1,000 shots</option>
              <option value={2500}>2,500 shots (tight σ)</option>
            </select>
          </label>
        </div>

        <label className="flex items-center gap-2 text-[10.5px] font-mono px-2.5 py-1.5 rounded-lg border bg-slate-950 border-slate-700 text-slate-300 cursor-pointer">
          <input
            type="checkbox"
            checked={overrideNoise}
            onChange={(e) => setOverrideNoise(e.target.checked)}
            className="accent-amber-400"
          />
          Override with manual Werner noise p
        </label>

        {overrideNoise && (
          <label className="text-[10px] font-mono text-amber-300 flex flex-col gap-1">
            Depolarizing noise p = {manualP.toFixed(2)} (Werner visibility V = {(1 - manualP).toFixed(2)})
            <input
              type="range"
              min="0"
              max="0.8"
              step="0.02"
              value={manualP}
              onChange={(e) => setManualP(Number(e.target.value))}
              className="accent-amber-400"
            />
          </label>
        )}

        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="text-[10px] font-mono text-slate-400 tabular-nums">
            Expected S ={' '}
            <strong className={sPreview > 2.0 ? 'text-emerald-300' : 'text-amber-300'}>
              {sPreview.toFixed(3)}
            </strong>{' '}
            {sPreview > 2.0 ? '(> 2.0 quantum)' : '(≤ 2.0 classical)'}
          </div>
          <div className="flex items-center gap-1.5">
            <button
              type="button"
              disabled={busy}
              onClick={() => {
                if (qasmBundle && qasmBundle.theta_deg === thetaDeg) {
                  setQasmBundle(null);
                  return;
                }
                void labApi.exportChshQasm(thetaDeg).then(setQasmBundle);
              }}
              className="px-2.5 py-1.5 rounded-md bg-slate-800 hover:bg-slate-700 border border-slate-600 text-cyan-200 font-mono text-[10.5px] flex items-center gap-1 disabled:opacity-50"
              title="Export OpenQASM 3.0 & IBM Quantum Qiskit circuits"
            >
              <Code2 size={12} /> QPU Code
            </button>
            <button
              type="submit"
              disabled={busy}
              className="px-3.5 py-1.5 rounded-md bg-sky-500 hover:bg-sky-400 text-slate-950 font-mono font-bold text-xs uppercase tracking-wide flex items-center gap-1.5 disabled:opacity-50"
            >
              <Waves size={13} /> Sample CHSH
            </button>
          </div>
        </div>
      </form>

      {qasmBundle && (
        <div className="rounded-xl bg-slate-900/80 border border-cyan-500/35 p-3 space-y-2">
          <div className="flex items-center justify-between gap-2">
            <div className="flex items-center gap-1 font-mono text-[10px]">
              <button
                type="button"
                onClick={() => setCodeLang('qasm3')}
                className={`px-2 py-0.5 rounded border ${
                  codeLang === 'qasm3'
                    ? 'bg-cyan-500/20 border-cyan-400/50 text-cyan-200'
                    : 'bg-slate-950 border-slate-800 text-slate-400'
                }`}
              >
                OpenQASM 3.0
              </button>
              <button
                type="button"
                onClick={() => setCodeLang('qiskit')}
                className={`px-2 py-0.5 rounded border ${
                  codeLang === 'qiskit'
                    ? 'bg-purple-500/20 border-purple-400/50 text-purple-200'
                    : 'bg-slate-950 border-slate-800 text-slate-400'
                }`}
              >
                IBM Qiskit QPU
              </button>
            </div>
            <button
              type="button"
              onClick={() => {
                const txt = codeLang === 'qasm3' ? qasmBundle.combined_qasm3 : qasmBundle.qiskit_script;
                void navigator.clipboard?.writeText(txt);
                setCopiedCode(true);
                window.setTimeout(() => setCopiedCode(false), 1500);
              }}
              className="px-2 py-0.5 rounded bg-slate-800 hover:bg-slate-700 border border-slate-600 text-[10px] font-mono text-slate-200 flex items-center gap-1"
            >
              {copiedCode ? <Check size={11} className="text-emerald-400" /> : <Copy size={11} />}
              {copiedCode ? 'Copied' : 'Copy'}
            </button>
          </div>
          <pre className="max-h-48 overflow-auto rounded-lg bg-[#050810] border border-slate-800 p-2.5 text-[9.5px] font-mono text-slate-300 leading-relaxed lab-scroll">
            {codeLang === 'qasm3' ? qasmBundle.combined_qasm3 : qasmBundle.qiskit_script}
          </pre>
        </div>
      )}

      {latest && (
        <div
          className={`rounded-xl border p-3.5 space-y-3 ${
            latest.bell_violated
              ? 'bg-emerald-950/15 border-emerald-500/40'
              : 'bg-amber-950/15 border-amber-500/40'
          }`}
        >
          <div className="flex items-center justify-between gap-2">
            <div className="text-xs font-mono font-semibold flex items-center gap-1.5">
              {latest.bell_violated ? (
                <span className="text-emerald-300 flex items-center gap-1.5">
                  <ShieldCheck size={15} /> Bell Inequality Violated!
                </span>
              ) : (
                <span className="text-amber-300 flex items-center gap-1.5">
                  <ShieldAlert size={15} /> Within Classical Bound
                </span>
              )}
            </div>
            <span className="text-[10px] font-mono text-slate-400">
              {byId.get(latest.sender_id)?.city} ↔ {byId.get(latest.recipient_id)?.city} ·{' '}
              {latest.transport_mode.replace('_', ' ')}
            </span>
          </div>

          <div className="grid grid-cols-3 gap-2 text-center font-mono tabular-nums">
            <div className="rounded bg-slate-950/80 border border-slate-800 p-2">
              <div className="text-[9px] text-slate-400 uppercase">Empirical S</div>
              <div className={`text-sm font-bold ${latest.bell_violated ? 'text-emerald-300' : 'text-amber-300'}`}>
                {latest.s_exp.toFixed(3)}
              </div>
              <div className="text-[9px] text-slate-500">± {latest.std_err.toFixed(3)}</div>
            </div>
            <div className="rounded bg-slate-950/80 border border-slate-800 p-2">
              <div className="text-[9px] text-slate-400 uppercase">Theory S</div>
              <div className="text-sm font-bold text-sky-300">{latest.s_theory.toFixed(3)}</div>
              <div className="text-[9px] text-slate-500">V={latest.visibility.toFixed(2)}</div>
            </div>
            <div className="rounded bg-slate-950/80 border border-slate-800 p-2">
              <div className="text-[9px] text-slate-400 uppercase">Margin</div>
              <div className={`text-sm font-bold ${latest.sigma_margin > 0 ? 'text-indigo-300' : 'text-rose-300'}`}>
                {latest.sigma_margin >= 0 ? `+${latest.sigma_margin.toFixed(1)}` : latest.sigma_margin.toFixed(1)}σ
              </div>
              <div className="text-[9px] text-slate-500">vs S=2.0</div>
            </div>
          </div>

          <div className="space-y-1">
            <div className="relative h-3 rounded-full bg-slate-900 border border-slate-800 overflow-hidden">
              <div
                className={`h-full transition-all ${latest.bell_violated ? 'bg-gradient-to-r from-sky-500 to-emerald-400' : 'bg-amber-500/80'}`}
                style={{ width: `${Math.min(100, (latest.s_exp / latest.tsirelson_bound) * 100)}%` }}
              />
              <div
                className="absolute top-0 bottom-0 w-0.5 bg-rose-400"
                style={{ left: `${(2.0 / latest.tsirelson_bound) * 100}%` }}
                title="Classical LHV bound S = 2.0"
              />
              <div
                className="absolute top-0 bottom-0 w-0.5 bg-white/80"
                style={{ left: `${Math.min(100, (latest.s_theory / latest.tsirelson_bound) * 100)}%` }}
                title={`Theoretical S = ${latest.s_theory}`}
              />
            </div>
            <div className="flex justify-between text-[9px] font-mono text-slate-500 tabular-nums">
              <span>0.0</span>
              <span className="text-rose-300">Classical LHV (2.00)</span>
              <span className="text-sky-300">Tsirelson (2.828)</span>
            </div>
          </div>

          <div className="rounded-lg border border-slate-800 overflow-hidden">
            <table className="w-full text-[10px] font-mono tabular-nums">
              <thead className="bg-slate-950/90 text-slate-400">
                <tr>
                  <th className="text-left px-2 py-1">Setting</th>
                  <th className="text-right px-2 py-1">Angles</th>
                  <th className="text-right px-2 py-1">Theory</th>
                  <th className="text-right px-2 py-1">Sampled</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/70">
                {latest.correlations.map((c) => (
                  <tr key={c.label} className="bg-slate-950/40 text-slate-200">
                    <td className="px-2 py-1">
                      <span className="text-slate-500 mr-1">{c.sign}</span>
                      {c.label}
                    </td>
                    <td className="text-right px-2 py-1 text-slate-400">
                      ({c.alice_angle_deg}°, {c.bob_angle_deg}°)
                    </td>
                    <td className="text-right px-2 py-1 text-sky-300">{c.e_theory.toFixed(3)}</td>
                    <td className="text-right px-2 py-1">
                      {c.e_exp.toFixed(3)} <span className="text-slate-500">±{c.std_err.toFixed(2)}</span>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {runs.length > 1 && (
        <div className="space-y-1.5">
          <div className="text-[10px] font-mono uppercase tracking-wider text-slate-500 px-0.5">
            Recent CHSH Experiments ({runs.length})
          </div>
          {runs.slice(1, 5).map((r) => (
            <div
              key={r.run_id}
              className="rounded-lg bg-slate-900/50 border border-slate-800 px-2.5 py-1.5 text-[10px] font-mono flex items-center justify-between gap-2 tabular-nums"
            >
              <span className="text-slate-300 truncate">
                {byId.get(r.sender_id)?.city} ↔ {byId.get(r.recipient_id)?.city} · p={r.depolarizing_p.toFixed(2)} (
                {r.transport_mode === 'leo_satellite'
                  ? 'LEO'
                  : r.transport_mode === 'repeater_mesh'
                    ? 'BSM'
                    : 'fiber'}
                )
              </span>
              <span className={r.bell_violated ? 'text-emerald-300 font-semibold' : 'text-amber-300'}>
                S={r.s_exp.toFixed(3)}
              </span>
            </div>
          ))}
        </div>
      )}
      {/* Monte-Carlo Corridor Benchmark */}
      <div className="rounded-xl bg-slate-900/60 border border-indigo-500/25 p-3 space-y-2">
        <div className="flex items-center justify-between gap-2">
          <div className="text-[10.5px] font-mono font-semibold text-indigo-200">
            Corridor Benchmark (Fiber · BSM · LEO)
          </div>
          <button
            type="button"
            disabled={busy || benchLoading}
            onClick={() => {
              setBenchLoading(true);
              void labApi
                .corridorBenchmark(6, 100)
                .then(setBench)
                .finally(() => setBenchLoading(false));
            }}
            className="px-2.5 py-1 rounded bg-indigo-500/15 hover:bg-indigo-500/25 border border-indigo-400/40 text-indigo-100 text-[10px] font-mono disabled:opacity-50"
          >
            {benchLoading ? 'Running…' : bench ? 'Re-run' : 'Run MC'}
          </button>
        </div>
        {bench && (
          <div className="space-y-2 text-[9.5px] font-mono">
            <div className="grid grid-cols-3 gap-1.5 text-center tabular-nums">
              {(['direct_fiber', 'repeater_mesh', 'leo_satellite'] as const).map((mode) => {
                const s = bench.summary[mode];
                return (
                  <div key={mode} className="rounded bg-slate-950/80 border border-slate-800 p-1.5">
                    <div className="text-[8.5px] text-slate-400 uppercase">{mode.replace('_', ' ')}</div>
                    <div className="text-indigo-200 font-bold">
                      {s ? `${(s.mean_certified_fraction * 100).toFixed(0)}% cert` : '—'}
                    </div>
                    <div className="text-[8.5px] text-slate-500">
                      {s ? `${s.corridors_with_positive_key} key+` : ''}
                    </div>
                  </div>
                );
              })}
            </div>
            <div className="max-h-40 overflow-auto rounded border border-slate-800 lab-scroll">
              <table className="w-full text-left border-collapse tabular-nums">
                <thead className="bg-slate-950/90 text-slate-400 sticky top-0">
                  <tr>
                    <th className="px-1.5 py-1">Corridor</th>
                    <th className="px-1.5 py-1">Mode</th>
                    <th className="px-1.5 py-1 text-right">⟨S⟩</th>
                    <th className="px-1.5 py-1 text-right">Cert</th>
                    <th className="px-1.5 py-1 text-right">bps</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-800/70">
                  {bench.rows.slice(0, 18).map((r) => (
                    <tr key={`${r.corridor}-${r.transport_mode}`} className="text-slate-300">
                      <td className="px-1.5 py-1 truncate max-w-[110px]">{r.corridor}</td>
                      <td className="px-1.5 py-1 text-slate-400">
                        {r.transport_mode === 'leo_satellite'
                          ? 'LEO'
                          : r.transport_mode === 'repeater_mesh'
                            ? 'BSM'
                            : 'Fiber'}
                      </td>
                      <td className={`px-1.5 py-1 text-right ${r.mean_s > 2 ? 'text-emerald-300' : 'text-amber-300'}`}>
                        {r.mean_s.toFixed(2)}
                      </td>
                      <td className="px-1.5 py-1 text-right">{(r.certified_fraction * 100).toFixed(0)}%</td>
                      <td className="px-1.5 py-1 text-right">{r.decoy_secure_bps.toFixed(0)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
