import { FormEvent, useEffect, useState } from 'react';
import { Atom, CheckCircle2, Eye, Pickaxe, ShieldAlert, XCircle } from 'lucide-react';
import { Bb84Session, HubNode, LinkNoiseInfo, MeasurementMode, QuantumAsset, QuantumChannel } from '../types';
import { BlochSphereSvg } from './BlochSphereSvg';
import { QuantumCircuitSvg } from './QuantumCircuitSvg';

interface ChannelsPanelProps {
  nodes: HubNode[];
  assets: QuantumAsset[];
  channels: QuantumChannel[];
  bb84Sessions: Bb84Session[];
  links: LinkNoiseInfo[];
  pendingCount: number;
  busy: boolean;
  onCreate: (payload: {
    sender_id: string;
    recipient_id: string;
    amount: number;
    theta_deg: number;
    asset_id?: string | null;
    qkd_session_id?: string | null;
    use_repeaters: boolean;
    auto_mine: boolean;
  }) => Promise<void>;
  onMine: () => Promise<void>;
  onMeasure: (channelId: string, mode: MeasurementMode) => Promise<void>;
  onIntercept: (channelId: string) => Promise<void>;
}

export function ChannelsPanel({
  nodes,
  assets,
  channels,
  bb84Sessions,
  links,
  pendingCount,
  busy,
  onCreate,
  onMine,
  onMeasure,
  onIntercept,
}: ChannelsPanelProps) {
  const [senderId, setSenderId] = useState('delhi');
  const [recipientId, setRecipientId] = useState('zurich');
  const [amount, setAmount] = useState('40');
  const [thetaDeg, setThetaDeg] = useState(90);
  const [assetId, setAssetId] = useState('');
  const [qkdId, setQkdId] = useState('');
  const [useRepeaters, setUseRepeaters] = useState(false);
  const [autoMine, setAutoMine] = useState(true);

  const byId = new Map(nodes.map((n) => [n.id, n]));
  const assetById = new Map(assets.map((a) => [a.id, a]));
  const eligibleAssets = assets.filter((a) => a.owner_node_id === senderId && a.status === 'anchored');
  const secureKeys = bb84Sessions.filter((s) => s.status === 'secure');
  const linkInfo = links.find(
    (l) =>
      (l.sender_id === senderId && l.recipient_id === recipientId) ||
      (l.sender_id === recipientId && l.recipient_id === senderId)
  );
  const noiseP = linkInfo ? (useRepeaters ? linkInfo.noise_repeater_p : linkInfo.noise_direct_p) : 0;

  useEffect(() => {
    if (assetId && !eligibleAssets.some((a) => a.id === assetId)) setAssetId('');
  }, [senderId, assetId, eligibleAssets]);

  // Real Werner-damped statevector preview matching server quantum.py
  const rad = (thetaDeg * Math.PI) / 180;
  const visibility = 1 - noiseP;
  const a00 = Math.cos(rad / 2);
  const a11 = Math.sin(rad / 2);
  const p00 = visibility * a00 * a00 + noiseP * 0.25;
  const pureC = Math.abs(Math.sin(rad));
  const concurrence = Math.max(0, (visibility * (1 + 2 * pureC) - 1) / 2);
  const chshS = visibility * 2 * Math.sqrt(1 + pureC * pureC);

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    const num = Number(amount);
    if (!Number.isFinite(num) || num <= 0) return;
    await onCreate({
      sender_id: senderId,
      recipient_id: recipientId,
      amount: num,
      theta_deg: thetaDeg,
      asset_id: assetId || null,
      qkd_session_id: qkdId || null,
      use_repeaters: useRepeaters,
      auto_mine: autoMine,
    });
  };

  return (
    <div className="flex flex-col gap-3.5 h-full overflow-y-auto lab-scroll pr-1">
      <form onSubmit={submit} className="rounded-xl bg-slate-900/70 border border-slate-800 p-3.5 space-y-3">
        <div className="flex items-center justify-between gap-2">
          <h2 className="text-xs font-mono uppercase tracking-wider text-sky-300 font-semibold flex items-center gap-1.5">
            <Atom size={14} /> Prepare Bell-State Channel
          </h2>
          {pendingCount > 0 && (
            <button
              type="button"
              disabled={busy}
              onClick={() => void onMine()}
              className="px-2 py-1 rounded bg-indigo-500/20 border border-indigo-400/40 text-indigo-200 text-[10px] font-mono flex items-center gap-1 hover:bg-indigo-500/30 disabled:opacity-50"
            >
              <Pickaxe size={11} /> Mine ({pendingCount})
            </button>
          )}
        </div>

        <div className="grid grid-cols-2 gap-2">
          <label className="text-[10px] font-mono text-slate-400 flex flex-col gap-1">
            Sender Hub
            <select
              value={senderId}
              onChange={(e) => {
                const next = e.target.value;
                setSenderId(next);
                if (next === recipientId) {
                  const other = nodes.find((n) => n.id !== next);
                  if (other) setRecipientId(other.id);
                }
              }}
              className="bg-slate-950 border border-slate-700 rounded px-2 py-1.5 text-xs text-slate-100 focus:outline-none focus:border-sky-400"
            >
              {nodes.map((n) => (
                <option key={n.id} value={n.id}>
                  {n.city} ({n.balance.toFixed(0)} CHY)
                </option>
              ))}
            </select>
          </label>
          <label className="text-[10px] font-mono text-slate-400 flex flex-col gap-1">
            Recipient Hub
            <select
              value={recipientId}
              onChange={(e) => setRecipientId(e.target.value)}
              className="bg-slate-950 border border-slate-700 rounded px-2 py-1.5 text-xs text-slate-100 focus:outline-none focus:border-sky-400"
            >
              {nodes
                .filter((n) => n.id !== senderId)
                .map((n) => (
                  <option key={n.id} value={n.id}>
                    {n.city} ({n.operator})
                  </option>
                ))}
            </select>
          </label>
        </div>

        <div className="grid grid-cols-3 gap-2">
          <label className="text-[10px] font-mono text-slate-400 flex flex-col gap-1">
            Amount (CHY)
            <input
              type="number"
              min="1"
              value={amount}
              onChange={(e) => setAmount(e.target.value)}
              className="bg-slate-950 border border-slate-700 rounded px-2 py-1.5 text-xs text-slate-100 tabular-nums focus:outline-none focus:border-sky-400"
            />
          </label>
          <label className="text-[10px] font-mono text-slate-400 flex flex-col gap-1">
            Asset
            <select
              value={assetId}
              onChange={(e) => setAssetId(e.target.value)}
              className="bg-slate-950 border border-slate-700 rounded px-2 py-1.5 text-xs text-slate-100 focus:outline-none focus:border-sky-400"
            >
              <option value="">None</option>
              {eligibleAssets.map((a) => (
                <option key={a.id} value={a.id}>
                  {a.name}
                </option>
              ))}
            </select>
          </label>
          <label className="text-[10px] font-mono text-slate-400 flex flex-col gap-1">
            BB84 Key
            <select
              value={qkdId}
              onChange={(e) => setQkdId(e.target.value)}
              className="bg-slate-950 border border-slate-700 rounded px-2 py-1.5 text-xs text-slate-100 focus:outline-none focus:border-sky-400"
            >
              <option value="">Optional</option>
              {secureKeys.map((k) => (
                <option key={k.session_id} value={k.session_id}>
                  {k.key_fingerprint?.slice(0, 8)}…
                </option>
              ))}
            </select>
          </label>
        </div>

        {/* Live statevector Ry(theta) + CNOT preview */}
        <div className="rounded-lg bg-slate-950/80 border border-slate-800 p-2.5 space-y-2">
          <div className="flex items-center justify-between text-[10px] font-mono">
            <span className="text-slate-400">
              Gate angle <strong className="text-sky-300">θ = {thetaDeg}°</strong>
              {thetaDeg === 90 && <span className="ml-1.5 text-emerald-300">(Exact Bell |Φ+⟩)</span>}
            </span>
            <span className={chshS > 2.01 ? 'text-indigo-300 font-semibold' : 'text-slate-500'}>
              CHSH S = {chshS.toFixed(3)}
            </span>
          </div>
          <input
            type="range"
            min="10"
            max="170"
            step="5"
            value={thetaDeg}
            onChange={(e) => setThetaDeg(Number(e.target.value))}
            className="w-full accent-sky-400"
          />
          <div className="text-[10px] font-mono text-slate-300 flex flex-wrap items-center justify-between gap-1 tabular-nums">
            <span>
              |ψ⟩ = <strong className="text-emerald-300">{a00.toFixed(2)}</strong>|00⟩ +{' '}
              <strong className="text-rose-300">{a11.toFixed(2)}</strong>|11⟩
            </span>
            <span className="text-slate-400">
              P(00)={(p00 * 100).toFixed(0)}% · C={concurrence.toFixed(2)}
            </span>
          </div>
          <div className="flex items-center gap-2">
            <div className="flex-1 min-w-0">
              <QuantumCircuitSvg thetaDeg={thetaDeg} noiseP={noiseP} />
            </div>
            <BlochSphereSvg thetaDeg={thetaDeg} noiseP={noiseP} />
          </div>
          {linkInfo && (
            <div className="text-[9.5px] font-mono text-slate-400 flex flex-wrap items-center justify-between gap-1">
              <span>
                {useRepeaters && linkInfo.repeater_swaps > 0
                  ? `Swap: ${linkInfo.repeater_path.map((id) => byId.get(id)?.city ?? id).join(' → ')}`
                  : `Link: ${linkInfo.distance_km.toFixed(0)} km`}{' '}
                · p={noiseP.toFixed(2)}
              </span>
              <span className={chshS > 2.0 ? 'text-emerald-300' : 'text-amber-300'}>
                {chshS > 2.0 ? 'Bell-capable' : 'Enable repeaters for S>2'}
              </span>
            </div>
          )}
        </div>

        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-3">
            <label className="flex items-center gap-1.5 text-[10.5px] font-mono text-slate-300 cursor-pointer">
              <input
                type="checkbox"
                checked={useRepeaters}
                onChange={(e) => setUseRepeaters(e.target.checked)}
                className="rounded border-slate-600 bg-slate-950 text-emerald-500"
              />
              Repeaters
            </label>
            <label className="flex items-center gap-1.5 text-[10.5px] font-mono text-slate-300 cursor-pointer">
              <input
                type="checkbox"
                checked={autoMine}
                onChange={(e) => setAutoMine(e.target.checked)}
                className="rounded border-slate-600 bg-slate-950 text-sky-500"
              />
              Auto-mine
            </label>
          </div>
          <button
            type="submit"
            disabled={busy}
            className="px-3.5 py-1.5 rounded-md bg-sky-500 hover:bg-sky-400 text-slate-950 font-mono font-bold text-xs uppercase tracking-wide disabled:opacity-50"
          >
            Entangle
          </button>
        </div>
      </form>

      {/* Channel List */}
      <div className="space-y-2">
        <h3 className="text-[11px] font-mono uppercase tracking-wider text-slate-400 font-semibold px-0.5">
          Quantum Channels ({channels.length})
        </h3>
        {channels.length === 0 ? (
          <div className="rounded-xl border border-dashed border-slate-800 p-6 text-center text-xs font-mono text-slate-500">
            No entangled channels yet. Prepare one above or run a guided scenario in the header.
          </div>
        ) : (
          channels.map((ch) => {
            const s = byId.get(ch.sender_id);
            const r = byId.get(ch.recipient_id);
            const a = ch.asset_id ? assetById.get(ch.asset_id) : undefined;
            const tone =
              ch.state === 'confirmed'
                ? 'border-emerald-500/40 bg-emerald-950/15'
                : ch.state === 'superposed'
                  ? 'border-amber-500/40 bg-amber-950/15'
                  : 'border-rose-500/40 bg-rose-950/15';

            return (
              <div key={ch.channel_id} className={`rounded-xl border p-3 space-y-2 ${tone}`}>
                <div className="flex items-start justify-between gap-2">
                  <div>
                    <div className="text-xs font-mono font-semibold text-slate-100">
                      {s?.city ?? ch.sender_id} → {r?.city ?? ch.recipient_id}{' '}
                      <span className="text-sky-300 tabular-nums">{ch.amount.toFixed(0)} CHY</span>
                    </div>
                    <div className="text-[10px] font-mono text-slate-400 flex flex-wrap gap-x-2 mt-0.5">
                      <span>ch:{ch.channel_id.slice(0, 8)}</span>
                      <span>θ={ch.theta_deg.toFixed(0)}°</span>
                      <span>S={ch.statevector.chsh_s.toFixed(2)}</span>
                      {ch.mined_block_index && <span className="text-indigo-300">Blk #{ch.mined_block_index}</span>}
                      {a && <span className="text-amber-200">+ {a.name}</span>}
                      {ch.qkd_session_id && <span className="text-emerald-300">QKD-bound</span>}
                    </div>
                  </div>
                  <span
                    className={`px-2 py-0.5 rounded-full text-[9px] font-mono uppercase border ${
                      ch.state === 'confirmed'
                        ? 'bg-emerald-500/20 text-emerald-300 border-emerald-500/40'
                        : ch.state === 'superposed'
                          ? 'bg-amber-500/20 text-amber-300 border-amber-500/40'
                          : 'bg-rose-500/20 text-rose-300 border-rose-500/40'
                    }`}
                  >
                    {ch.state}
                  </span>
                </div>

                {/* Amplitude probability bar */}
                <div className="space-y-1">
                  <div className="h-1.5 rounded-full bg-slate-800 overflow-hidden flex">
                    <div className="bg-emerald-400/80" style={{ width: `${ch.statevector.prob_00 * 100}%` }} />
                    <div className="bg-rose-400/70" style={{ width: `${ch.statevector.prob_11 * 100}%` }} />
                  </div>
                  <div className="flex justify-between text-[9px] font-mono text-slate-400 tabular-nums">
                    <span>|00⟩ Anima settle: {(ch.statevector.prob_00 * 100).toFixed(1)}%</span>
                    <span>|11⟩ Corpus void: {(ch.statevector.prob_11 * 100).toFixed(1)}%</span>
                  </div>
                </div>

                {ch.state === 'superposed' && (
                  <div className="flex flex-wrap gap-1.5">
                    <button
                      type="button"
                      disabled={busy}
                      onClick={() => void onMeasure(ch.channel_id, 'born')}
                      className="flex-1 px-2 py-1 rounded bg-amber-500/20 border border-amber-400/50 text-amber-200 hover:bg-amber-500/30 text-[10px] font-mono flex items-center justify-center gap-1 disabled:opacity-50"
                    >
                      <Eye size={11} /> Measure (Born)
                    </button>
                    <button
                      type="button"
                      disabled={busy}
                      onClick={() => void onMeasure(ch.channel_id, 'force_00')}
                      className="px-2 py-1 rounded bg-emerald-500/15 border border-emerald-500/40 text-emerald-300 hover:bg-emerald-500/25 text-[10px] font-mono flex items-center gap-1 disabled:opacity-50"
                    >
                      <CheckCircle2 size={11} /> |00⟩
                    </button>
                    <button
                      type="button"
                      disabled={busy}
                      onClick={() => void onMeasure(ch.channel_id, 'force_11')}
                      className="px-2 py-1 rounded bg-slate-800 border border-slate-600 text-slate-300 hover:bg-slate-700 text-[10px] font-mono flex items-center gap-1 disabled:opacity-50"
                    >
                      <XCircle size={11} /> |11⟩
                    </button>
                    <button
                      type="button"
                      disabled={busy}
                      onClick={() => void onIntercept(ch.channel_id)}
                      className="px-2 py-1 rounded bg-rose-500/15 border border-rose-500/40 text-rose-300 hover:bg-rose-500/25 text-[10px] font-mono flex items-center gap-1 disabled:opacity-50"
                    >
                      <ShieldAlert size={11} /> Eve
                    </button>
                  </div>
                )}
              </div>
            );
          })
        )}
      </div>
    </div>
  );
}
