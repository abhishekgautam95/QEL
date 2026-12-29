import { FormEvent, useState } from 'react';
import { Check, Copy, KeyRound, Radio, ShieldAlert, ShieldCheck } from 'lucide-react';
import { Bb84Session, HubNode } from '../types';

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
  }) => Promise<void>;
}

export function Bb84Panel({ nodes, sessions, busy, onRun }: Bb84PanelProps) {
  const [senderId, setSenderId] = useState('delhi');
  const [recipientId, setRecipientId] = useState('zurich');
  const [numQubits, setNumQubits] = useState(32);
  const [evePresent, setEvePresent] = useState(false);
  const [eveRate, setEveRate] = useState(1.0);
  const [copied, setCopied] = useState(false);

  const latest = sessions[0] ?? null;
  const byId = new Map(nodes.map((n) => [n.id, n]));

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    await onRun({
      sender_id: senderId,
      recipient_id: recipientId,
      num_qubits: numQubits,
      eve_present: evePresent,
      eve_intercept_rate: eveRate,
    });
  };

  return (
    <div className="flex flex-col gap-3.5 h-full overflow-y-auto lab-scroll pr-1">
      <form onSubmit={submit} className="rounded-xl bg-slate-900/70 border border-slate-800 p-3.5 space-y-3">
        <div className="flex items-center justify-between">
          <h2 className="text-xs font-mono uppercase tracking-wider text-sky-300 font-semibold flex items-center gap-1.5">
            <KeyRound size={14} /> BB84 Quantum Key Exchange
          </h2>
          <span className="text-[9px] font-mono text-slate-400">Shor-Preskill limit: 11.0%</span>
        </div>

        <div className="grid grid-cols-2 gap-2">
          <label className="text-[10px] font-mono text-slate-400 flex flex-col gap-1">
            Alice (Sender)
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
            Bob (Receiver)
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

        <div className="grid grid-cols-2 gap-3 items-center">
          <label className="text-[10px] font-mono text-slate-400 flex flex-col gap-1">
            Qubits: <strong className="text-sky-300">{numQubits}</strong>
            <input
              type="range"
              min="16"
              max="64"
              step="8"
              value={numQubits}
              onChange={(e) => setNumQubits(Number(e.target.value))}
              className="accent-sky-400"
            />
          </label>

          <label className="flex items-center gap-2 text-[11px] font-mono cursor-pointer px-2.5 py-2 rounded-lg border border-slate-700 bg-slate-950">
            <input
              type="checkbox"
              checked={evePresent}
              onChange={(e) => setEvePresent(e.target.checked)}
              className="accent-rose-500"
            />
            <span className={evePresent ? 'text-rose-300 font-semibold' : 'text-slate-300'}>
              Enable Eve (Intercept)
            </span>
          </label>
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
          disabled={busy}
          className="w-full py-1.5 rounded-md bg-sky-500 hover:bg-sky-400 text-slate-950 font-mono font-bold text-xs uppercase tracking-wide flex items-center justify-center gap-1.5 disabled:opacity-50"
        >
          <Radio size={13} /> Run BB84 Exchange
        </button>
      </form>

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
                  <ShieldCheck size={15} /> Channel Secure — Key Accepted
                </span>
              ) : (
                <span className="text-rose-300 flex items-center gap-1.5">
                  <ShieldAlert size={15} /> Eve Detected — Key Discarded
                </span>
              )}
            </div>
            <span className="text-[10px] font-mono text-slate-400">
              {byId.get(latest.sender_id)?.city} ↔ {byId.get(latest.recipient_id)?.city}
            </span>
          </div>

          {/* QBER Gauge */}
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
              {/* Devetak-Winter key distillation funnel */}
              <div className="grid grid-cols-3 gap-1.5 text-center font-mono text-[10px] tabular-nums">
                <div className="rounded-lg bg-[#050810] border border-slate-800 py-1.5">
                  <div className="text-[8.5px] text-slate-500">RAW QUBITS</div>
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
                  <div className="text-slate-400">Sifted Key SHA-256 Fingerprint</div>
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

          {/* Soap Bubble Observer Effect visual when Eve compromises the link */}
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
                <strong>Soap Bubble Effect:</strong> Eve’s probe popped the coherent state, spiking QBER above 11%. Key discarded automatically.
              </div>
            </div>
          )}

          {/* Photon basis comparison strip */}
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
