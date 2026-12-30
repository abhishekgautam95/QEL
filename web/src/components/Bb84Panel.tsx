import { FormEvent, useState } from 'react';
import { Check, Copy, KeyRound, Radio, Satellite, Server, ShieldAlert, ShieldCheck } from 'lucide-react';
import { labApi } from '../lib/api';
import { Bb84Session, DecoyAnalysisResponse, EtsiKeyItem, HubNode, HybridKeyResponse, TransportMode } from '../types';

interface Bb84PanelProps {
  nodes: HubNode[];
  sessions: Bb84Session[];
  busy: boolean;
  onRun: (payload: {
    sender_id: string;
    recipient_id: string;
    num_qubits: number;
    eve_present: boolean;
    eve_intercept_rate: number;
    transport_mode: TransportMode;
    realistic_optics: boolean;
  }) => Promise<void>;
  onNotify: (msg: string, tone?: 'ok' | 'warn' | 'err' | 'info') => void;
}

export function Bb84Panel({ nodes, sessions, busy, onRun, onNotify }: Bb84PanelProps) {
  const [protocol, setProtocol] = useState<'BB84' | 'E91'>('E91');
  const [senderId, setSenderId] = useState('delhi');
  const [recipientId, setRecipientId] = useState('zurich');
  const [transportMode, setTransportMode] = useState<TransportMode>('leo_satellite');
  const [realisticOptics, setRealisticOptics] = useState(true);
  const [numQubits, setNumQubits] = useState(48);
  const [evePresent, setEvePresent] = useState(false);
  const [eveRate, setEveRate] = useState(1.0);
  const [copied, setCopied] = useState(false);
  const [etsiKey, setEtsiKey] = useState<EtsiKeyItem | null>(null);
  const [etsiLoading, setEtsiLoading] = useState(false);
  const [hybridKey, setHybridKey] = useState<HybridKeyResponse | null>(null);
  const [hybridLoading, setHybridLoading] = useState(false);
  const [decoyAttack, setDecoyAttack] = useState(false);
  const [decoyRes, setDecoyRes] = useState<DecoyAnalysisResponse | null>(null);
  const [decoyLoading, setDecoyLoading] = useState(false);
  const [e91Loading, setE91Loading] = useState(false);

  const latest = sessions[0] ?? null;
  const byId = new Map(nodes.map((n) => [n.id, n]));

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    if (protocol === 'E91') {
      setE91Loading(true);
      try {
        const s = await labApi.runE91({
          sender_id: senderId,
          recipient_id: recipientId,
          num_pairs: Math.max(120, numQubits * 4),
          eve_present: evePresent,
          eve_intercept_rate: eveRate,
          transport_mode: transportMode,
        });
        onNotify(
          `E91 DI-QKD: S=${(s.chsh_s ?? 0).toFixed(2)}, QBER=${(s.qber * 100).toFixed(1)}% (${s.status.toUpperCase()}).`,
          s.status === 'secure' ? 'ok' : 'err'
        );
      } catch (err) {
        onNotify(err instanceof Error ? err.message : 'E91 failed.', 'err');
      } finally {
        setE91Loading(false);
      }
      return;
    }
    await onRun({
      sender_id: senderId,
      recipient_id: recipientId,
      num_qubits: numQubits,
      eve_present: evePresent,
      eve_intercept_rate: eveRate,
      transport_mode: transportMode,
      realistic_optics: realisticOptics,
    });
  };

  const handleEtsiPull = async () => {
    setEtsiLoading(true);
    try {
      const res = await labApi.etsiEncKeys(senderId, recipientId, 1, transportMode);
      if (res.keys[0]) {
        setEtsiKey(res.keys[0]);
        onNotify(`ETSI GS QKD 014 issued 256-bit key (${res.keys[0].key_ID.slice(0, 8)}…).`, 'ok');
      }
    } catch (err) {
      onNotify(err instanceof Error ? err.message : 'ETSI QKD 014 request failed.', 'err');
    } finally {
      setEtsiLoading(false);
    }
  };

  const handleHybridPull = async () => {
    setHybridLoading(true);
    try {
      const res = await labApi.etsiHybridKey(senderId, recipientId, transportMode);
      setHybridKey(res);
      onNotify(`Hybrid CatKDF key derived (${res.key_ID.slice(0, 8)}…).`, 'ok');
    } catch (err) {
      onNotify(err instanceof Error ? err.message : 'Hybrid key derivation failed.', 'err');
    } finally {
      setHybridLoading(false);
    }
  };

  const handleDecoyRun = async (attackOverride?: boolean) => {
    const attack = attackOverride ?? decoyAttack;
    setDecoyLoading(true);
    try {
      const res = await labApi.decoyAnalysis({
        sender_id: senderId,
        recipient_id: recipientId,
        transport_mode: transportMode,
        mu: 0.5,
        nu: 0.1,
        pns_attack: attack,
      });
      setDecoyRes(res);
      onNotify(
        res.pns_detected
          ? `PNS attack exposed on ${senderId} ↔ ${recipientId} (${res.link_loss_db.toFixed(1)} dB).`
          : `Decoy-state BB84: ${res.secure_bps_decoy.toFixed(1)} bps (GLLP ${res.secure_bps_gllp.toFixed(1)} bps).`,
        res.pns_detected ? 'err' : res.secure_bps_decoy > 0 ? 'ok' : 'warn'
      );
    } catch (err) {
      onNotify(err instanceof Error ? err.message : 'Decoy-state analysis failed.', 'err');
    } finally {
      setDecoyLoading(false);
    }
  };

  return (
    <div className="flex flex-col gap-3.5 h-full overflow-y-auto lab-scroll pr-1">
      <form onSubmit={submit} className="rounded-xl bg-slate-900/70 border border-slate-800 p-3.5 space-y-3">
        <div className="flex items-center justify-between">
          <h2 className="text-xs font-mono uppercase tracking-wider text-sky-300 font-semibold flex items-center gap-1.5">
            <KeyRound size={14} /> E91 DI-QKD, BB84 & ETSI 014
          </h2>
          <div className="flex items-center gap-1 font-mono text-[9.5px]">
            {(['E91', 'BB84'] as const).map((p) => (
              <button
                key={p}
                type="button"
                onClick={() => setProtocol(p)}
                className={`px-2 py-0.5 rounded border ${
                  protocol === p
                    ? 'bg-cyan-500/20 border-cyan-400/50 text-cyan-200 font-semibold'
                    : 'bg-slate-950 border-slate-800 text-slate-400'
                }`}
              >
                {p === 'E91' ? 'E91 (Entangled)' : 'BB84'}
              </button>
            ))}
          </div>
        </div>

        <div className="grid grid-cols-2 gap-2">
          <label className="text-[10px] font-mono text-slate-400 flex flex-col gap-1">
            Master SAE (Alice)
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
                  {n.city} (sae-{n.id})
                </option>
              ))}
            </select>
          </label>
          <label className="text-[10px] font-mono text-slate-400 flex flex-col gap-1">
            Slave SAE (Bob)
            <select
              value={recipientId}
              onChange={(e) => setRecipientId(e.target.value)}
              className="bg-slate-950 border border-slate-700 rounded px-2 py-1.5 text-xs text-slate-100"
            >
              {nodes
                .filter((n) => n.id !== senderId)
                .map((n) => (
                  <option key={n.id} value={n.id}>
                    {n.city} (sae-{n.id})
                  </option>
                ))}
            </select>
          </label>
        </div>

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
              onClick={() => setTransportMode(id)}
              className={`py-1.5 px-2 rounded-lg border transition-colors flex items-center justify-center gap-1 ${
                transportMode === id
                  ? id === 'leo_satellite'
                    ? 'bg-purple-500/20 border-purple-400/50 text-purple-200 font-semibold'
                    : 'bg-sky-500/15 border-sky-400/50 text-sky-200 font-semibold'
                  : 'bg-slate-950 border-slate-800 text-slate-400 hover:text-slate-200'
              }`}
            >
              {id === 'leo_satellite' && <Satellite size={11} />}
              <span>{label}</span>
            </button>
          ))}
        </div>

        <div className="grid grid-cols-2 gap-2.5 items-center">
          <label className="text-[10px] font-mono text-slate-400 flex flex-col gap-1">
            Pulses: <strong className="text-sky-300">{numQubits}</strong>
            <input
              type="range"
              min="16"
              max="96"
              step="16"
              value={numQubits}
              onChange={(e) => setNumQubits(Number(e.target.value))}
              className="accent-sky-400"
            />
          </label>

          <div className="flex flex-col gap-1.5">
            <label className="flex items-center gap-2 text-[10px] font-mono cursor-pointer text-slate-300">
              <input
                type="checkbox"
                checked={realisticOptics}
                onChange={(e) => setRealisticOptics(e.target.checked)}
                className="accent-cyan-400"
              />
              <span>Realistic optical QBER</span>
            </label>
            <label className="flex items-center gap-2 text-[10px] font-mono cursor-pointer">
              <input
                type="checkbox"
                checked={evePresent}
                onChange={(e) => setEvePresent(e.target.checked)}
                className="accent-rose-500"
              />
              <span className={evePresent ? 'text-rose-300 font-semibold' : 'text-slate-300'}>
                Enable Eve Attack
              </span>
            </label>
          </div>
        </div>

        {evePresent && (
          <label className="text-[10px] font-mono text-rose-300 flex flex-col gap-1">
            Eve intercept rate: {(eveRate * 100).toFixed(0)}% (expected QBER ≈ {(eveRate * 25).toFixed(1)}%)
            <input
              type="range"
              min="0.2"
              max="1"
              step="0.1"
              value={eveRate}
              onChange={(e) => setEveRate(Number(e.target.value))}
              className="accent-rose-500"
            />
          </label>
        )}

        <button
          type="submit"
          disabled={busy || e91Loading}
          className="w-full py-1.5 rounded-md bg-sky-500 hover:bg-sky-400 text-slate-950 font-mono font-bold text-xs uppercase tracking-wide flex items-center justify-center gap-1.5 disabled:opacity-50"
        >
          <Radio size={13} />{' '}
          {protocol === 'E91'
            ? `Distill E91 Device-Independent Key (${Math.max(120, numQubits * 4)} pairs)`
            : 'Distill BB84 Session Key'}
        </button>
      </form>

      {/* Enterprise ETSI GS QKD 014 Live REST Tester */}
      <div className="rounded-xl bg-slate-900/60 border border-cyan-500/25 p-3 space-y-2">
        <div className="flex items-center justify-between gap-2">
          <div className="text-[10.5px] font-mono font-semibold text-cyan-200 flex items-center gap-1.5">
            <Server size={12} className="text-cyan-400" /> ETSI GS QKD 014 Enterprise KMS API
          </div>
          <div className="flex items-center gap-1">
            <button
              type="button"
              disabled={busy || hybridLoading}
              onClick={() => void handleHybridPull()}
              className="px-2 py-1 rounded bg-purple-500/15 hover:bg-purple-500/25 border border-purple-400/40 text-purple-100 text-[10px] font-mono disabled:opacity-50"
              title="Derive hybrid QKD + PQC key with HKDF-SHA256 CatKDF combiner"
            >
              {hybridLoading ? 'Mixing…' : 'Hybrid CatKDF'}
            </button>
            <button
              type="button"
              disabled={busy || etsiLoading}
              onClick={() => void handleEtsiPull()}
              className="px-2.5 py-1 rounded bg-cyan-500/15 hover:bg-cyan-500/25 border border-cyan-400/40 text-cyan-100 text-[10px] font-mono disabled:opacity-50"
            >
              {etsiLoading ? 'Drawing…' : 'POST /enc_keys'}
            </button>
          </div>
        </div>
        <div className="text-[9.5px] font-mono text-slate-400 truncate">
          Endpoint: /api/v1/keys/sae-{recipientId}/enc_keys?master_sae_id=sae-{senderId}
        </div>
        {etsiKey && (
          <div className="rounded-lg bg-[#050810] border border-slate-800 p-2 text-[9.5px] font-mono space-y-0.5">
            <div className="text-emerald-300">key_ID: {etsiKey.key_ID}</div>
            <div className="text-slate-300 truncate">key (256b base64): {etsiKey.key}</div>
          </div>
        )}
        {hybridKey && (
          <div className="rounded-lg bg-[#050810] border border-purple-500/30 p-2 text-[9.5px] font-mono space-y-0.5">
            <div className="text-purple-300">{hybridKey.combiner}</div>
            <div className="text-slate-300 truncate">hybrid_key: {hybridKey.hybrid_key}</div>
            <div className="text-slate-500">
              QKD {hybridKey.qkd_component_fingerprint} ∥ PQC {hybridKey.pqc_component_fingerprint} ({hybridKey.pqc_component_source})
            </div>
          </div>
        )}
      </div>

      {/* Decoy-State BB84 & PNS Attack Analyzer */}
      <div className="rounded-xl bg-slate-900/60 border border-amber-500/25 p-3 space-y-2">
        <div className="flex items-center justify-between gap-2">
          <div className="text-[10.5px] font-mono font-semibold text-amber-200 flex items-center gap-1.5">
            <ShieldAlert size={12} className="text-amber-400" /> Decoy-State BB84 &amp; PNS Defense
          </div>
          <div className="flex items-center gap-2">
            <label className="flex items-center gap-1 text-[9.5px] font-mono text-rose-300 cursor-pointer">
              <input
                type="checkbox"
                checked={decoyAttack}
                onChange={(e) => setDecoyAttack(e.target.checked)}
                className="accent-rose-500"
              />
              PNS
            </label>
            <button
              type="button"
              disabled={busy || decoyLoading}
              onClick={() => void handleDecoyRun()}
              className="px-2.5 py-1 rounded bg-amber-500/15 hover:bg-amber-500/25 border border-amber-400/40 text-amber-100 text-[10px] font-mono disabled:opacity-50"
            >
              {decoyLoading ? 'Analyzing…' : 'Analyze'}
            </button>
          </div>
        </div>
        {decoyRes && (
          <div
            className={`rounded-lg border p-2 text-[9.5px] font-mono space-y-1 ${
              decoyRes.pns_detected
                ? 'bg-rose-950/20 border-rose-500/40 text-rose-200'
                : decoyRes.secure_bps_decoy > 0
                  ? 'bg-emerald-950/15 border-emerald-500/35 text-emerald-200'
                  : 'bg-[#050810] border-slate-800 text-slate-300'
            }`}
          >
            <div className="flex items-center justify-between tabular-nums">
              <span>Loss: {decoyRes.link_loss_db.toFixed(1)} dB</span>
              <span>Decoy: {decoyRes.secure_bps_decoy.toFixed(1)} bps</span>
              <span>GLLP: {decoyRes.secure_bps_gllp.toFixed(1)} bps</span>
            </div>
            <div className="text-[9px] text-slate-400 tabular-nums">
              Y₁≥{decoyRes.y1_lower.toExponential(2)} · e₁≤{(decoyRes.e1_upper * 100).toFixed(2)}% · Q_ν/Q_μ={decoyRes.decoy_ratio_observed.toFixed(3)} (exp {decoyRes.decoy_ratio_expected.toFixed(3)})
            </div>
            <div className="text-[9px] leading-snug">{decoyRes.verdict}</div>
          </div>
        )}
      </div>

      {latest && (
        <div
          className={`rounded-xl border p-3.5 space-y-3 ${
            latest.status === 'secure'
              ? 'bg-emerald-950/15 border-emerald-500/40'
              : 'bg-rose-950/20 border-rose-500/40'
          }`}
        >
          <div className="flex items-center justify-between gap-2">
            <div className="flex items-center gap-1.5 text-xs font-mono font-semibold">
              {latest.status === 'secure' ? (
                <span className="text-emerald-300 flex items-center gap-1.5">
                  <ShieldCheck size={15} /> {latest.consumed ? 'Key Consumed (OTP)' : 'Key Ready in Pool'}
                </span>
              ) : (
                <span className="text-rose-300 flex items-center gap-1.5">
                  <ShieldAlert size={15} /> Eve Detected — Key Discarded
                </span>
              )}
            </div>
            <span className="text-[10px] font-mono text-slate-400">
              [{latest.protocol ?? 'BB84'}] {byId.get(latest.sender_id)?.city} ↔{' '}
              {byId.get(latest.recipient_id)?.city} · {latest.link_loss_db} dB
            </span>
          </div>

          {latest.protocol === 'E91' && latest.chsh_s != null && (
            <div className="rounded-lg bg-slate-950/85 border border-cyan-500/30 px-2.5 py-1.5 text-[9.5px] font-mono flex flex-wrap items-center justify-between gap-2 tabular-nums">
              <span className={latest.chsh_s > 2.0 ? 'text-emerald-300' : 'text-rose-300'}>
                CHSH S = <strong>{latest.chsh_s.toFixed(3)}</strong> ({latest.chsh_s > 2.0 ? 'DI Certified' : 'No Violation'})
              </span>
              <span className="text-slate-400">
                Holevo χ(E) = {(latest.holevo_chi ?? 1).toFixed(3)} · r_DI = {((latest.di_key_rate ?? 0) * 100).toFixed(1)}%
              </span>
            </div>
          )}

          <div className="space-y-1">
            <div className="flex justify-between text-[10px] font-mono tabular-nums">
              <span className="text-slate-300">
                QBER: <strong>{(latest.qber * 100).toFixed(1)}%</strong> ({latest.mismatches}/{latest.sifted_length} errors)
              </span>
              <span className="text-slate-400">Threshold: 11.0%</span>
            </div>
            <div className="relative h-2.5 rounded-full bg-slate-900 overflow-hidden border border-slate-800">
              <div
                className={latest.status === 'secure' ? 'h-full bg-emerald-400' : 'h-full bg-rose-500'}
                style={{ width: `${Math.min(100, (latest.qber / 0.4) * 100)}%` }}
              />
              <div
                className="absolute top-0 bottom-0 w-0.5 bg-amber-300"
                style={{ left: `${(0.11 / 0.4) * 100}%` }}
                title="11% Shor-Preskill threshold"
              />
            </div>
          </div>

          {latest.key_fingerprint && (
            <div className="space-y-2">
              <div className="grid grid-cols-3 gap-1.5 text-center font-mono text-[10px] tabular-nums">
                <div className="rounded-lg bg-[#050810] border border-slate-800 py-1.5">
                  <div className="text-[8.5px] text-slate-500">RAW PULSES</div>
                  <div className="text-slate-200 font-bold">{latest.num_qubits}</div>
                </div>
                <div className="rounded-lg bg-[#050810] border border-slate-800 py-1.5">
                  <div className="text-[8.5px] text-slate-500">SIFTED</div>
                  <div className="text-cyan-300 font-bold">{latest.sifted_length}</div>
                </div>
                <div className="rounded-lg bg-[#050810] border border-emerald-500/30 py-1.5">
                  <div className="text-[8.5px] text-slate-500">SECRET BITS</div>
                  <div className="text-emerald-300 font-bold">{latest.final_secret_bits}</div>
                </div>
              </div>
              <button
                type="button"
                onClick={() => {
                  void navigator.clipboard?.writeText(latest.key_fingerprint!);
                  setCopied(true);
                  window.setTimeout(() => setCopied(false), 1500);
                }}
                className="w-full text-left rounded-lg bg-slate-950/80 border border-emerald-500/30 hover:border-emerald-400/60 px-2.5 py-2 text-[10px] font-mono flex items-center justify-between gap-2 transition-colors"
                title="Click to copy sifted key fingerprint"
              >
                <div className="min-w-0">
                  <div className="text-slate-400">
                    SHA-256 Key Fingerprint ({latest.transport_mode.replace('_', ' ')})
                  </div>
                  <div className="text-emerald-300 break-all mt-0.5">{latest.key_fingerprint}</div>
                </div>
                {copied ? (
                  <Check size={13} className="text-emerald-400 shrink-0" />
                ) : (
                  <Copy size={13} className="text-slate-500 shrink-0" />
                )}
              </button>
            </div>
          )}

          {latest.status === 'compromised' && (
            <div className="rounded-lg bg-[#050810] border border-rose-500/35 p-2.5 flex items-center gap-3">
              <svg viewBox="0 0 110 48" className="w-24 shrink-0" role="img" aria-label="Soap bubble observer effect">
                <circle cx="24" cy="24" r="13" fill="rgba(244,63,94,0.12)" stroke="#fb7185" strokeWidth="1.2" strokeDasharray="3 3" />
                <circle cx="86" cy="24" r="13" fill="rgba(244,63,94,0.12)" stroke="#fb7185" strokeWidth="1.2" strokeDasharray="3 3" />
                <line x1="37" y1="24" x2="50" y2="24" stroke="#f43f5e" strokeWidth="1.2" strokeDasharray="2 2" />
                <line x1="60" y1="24" x2="73" y2="24" stroke="#f43f5e" strokeWidth="1.2" strokeDasharray="2 2" />
                <path d="M51 16 L59 32 M59 16 L51 32" stroke="#fda4af" strokeWidth="2" />
              </svg>
              <div className="text-[10px] font-mono text-rose-200/90 leading-snug">
                <strong>No-Cloning / Disturbance Detection:</strong> Eve’s measurement elevated QBER above 11.0%. Session aborted prior to key consumption.
              </div>
            </div>
          )}

          <div className="space-y-1">
            <div className="text-[10px] font-mono text-slate-400">
              Pulse Basis Sifting (first 24 qubits · green=match, red=error)
            </div>
            <div className="grid grid-cols-12 gap-1">
              {latest.pulses.slice(0, 24).map((p) => (
                <div
                  key={p.index}
                  title={`#${p.index} A:${p.alice_basis}(${p.alice_bit}) ${p.eve_basis ? `E:${p.eve_basis} ` : ''}B:${p.bob_basis}(${p.bob_bit})`}
                  className={`rounded px-0.5 py-1 text-center font-mono text-[9px] border ${
                    !p.basis_match
                      ? 'bg-slate-950/60 border-slate-800 text-slate-500'
                      : p.error
                        ? 'bg-rose-500/25 border-rose-400 text-rose-200 font-bold'
                        : 'bg-emerald-500/20 border-emerald-500/40 text-emerald-200'
                  }`}
                >
                  <div>{p.alice_basis}{p.bob_basis}</div>
                  <div>{p.alice_bit}/{p.bob_bit}</div>
                </div>
              ))}
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
