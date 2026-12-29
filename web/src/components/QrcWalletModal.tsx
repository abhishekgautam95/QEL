import { useState } from 'react';
import { Fingerprint, Lock, ShieldCheck, X } from 'lucide-react';

interface QrcWalletModalProps {
  open: boolean;
  locked: boolean;
  onClose: () => void;
  onUnlock: (signature: string) => void;
  onToggleLock: (next: boolean) => void;
}

/**
 * "The Keystone" — Interactive prototype of the Quantum Resonance Chamber (QRC)
 * bio-integrated wallet described in the QEL Whitepaper.
 *
 * Privacy guarantee (simulated): Biometric waveform processing stays strictly
 * local inside the browser; only a derived SHA-256 authorization token is emitted.
 */
export function QrcWalletModal({
  open,
  locked,
  onClose,
  onUnlock,
  onToggleLock,
}: QrcWalletModalProps) {
  const [syncing, setSyncing] = useState(false);
  const [signature, setSignature] = useState<string | null>(null);

  if (!open) return null;

  const handleBioSync = async () => {
    setSyncing(true);
    await new Promise((r) => window.setTimeout(r, 950));
    const seed = `QRC-KEYSTONE:${Date.now()}:${Math.random().toString(36).slice(2)}`;
    let hash = '';
    if (window.crypto?.subtle) {
      const buf = await window.crypto.subtle.digest('SHA-256', new TextEncoder().encode(seed));
      hash = Array.from(new Uint8Array(buf))
        .map((b) => b.toString(16).padStart(2, '0'))
        .join('')
        .slice(0, 32);
    } else {
      hash = seed.slice(0, 24);
    }
    setSignature(hash);
    setSyncing(false);
    onUnlock(hash);
  };

  return (
    <div className="fixed inset-0 z-50 bg-black/70 backdrop-blur-sm flex items-center justify-center p-4">
      <div className="glass-panel rounded-2xl w-full max-w-md border border-cyan-500/30 p-5 space-y-4 animate-panel">
        <div className="flex items-start justify-between gap-2">
          <div className="flex items-center gap-2.5">
            <div className="w-9 h-9 rounded-xl bg-cyan-500/15 border border-cyan-400/35 flex items-center justify-center text-cyan-300">
              <Fingerprint size={18} />
            </div>
            <div>
              <h2 className="text-sm font-semibold text-white">QRC Wallet — The Keystone</h2>
              <p className="text-[10.5px] font-mono text-slate-400">
                Simulated bio-integrated chamber · Anima (CHY) custody
              </p>
            </div>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="p-1 rounded-lg text-slate-400 hover:text-white hover:bg-white/5"
            aria-label="Close QRC Wallet"
          >
            <X size={16} />
          </button>
        </div>

        {/* Simulated cardiac / neural resonance waveform */}
        <div className="rounded-xl bg-[#050810] border border-slate-800 p-3 space-y-2">
          <div className="flex items-center justify-between text-[10px] font-mono">
            <span className="text-slate-400">Coherence Chamber Resonance</span>
            <span className={locked ? 'text-amber-300' : 'text-emerald-300'}>
              {syncing ? 'SYNCING…' : locked ? 'LOCKED' : 'BIO-SYNCED'}
            </span>
          </div>
          <svg viewBox="0 0 320 56" className="w-full h-14 block">
            <path
              d="M0 28 L42 28 L52 10 L64 46 L76 6 L88 42 L98 28 L152 28 L162 14 L174 44 L186 8 L198 40 L208 28 L262 28 L272 16 L284 40 L294 28 L320 28"
              fill="none"
              stroke={syncing ? '#f59e0b' : locked ? '#64748b' : '#22d3ee'}
              strokeWidth="2"
              strokeLinecap="round"
              strokeLinejoin="round"
              className={syncing ? 'animate-pulse' : ''}
            />
          </svg>
          <p className="text-[10px] font-mono text-slate-400 leading-relaxed">
            <Lock size={10} className="inline mr-1 text-emerald-400" />
            Privacy model: Biometric patterns are simulated locally inside this device and never
            transmitted to any Weaver node. Only the derived authorization hash is exposed.
          </p>
        </div>

        {signature && (
          <div className="rounded-lg bg-emerald-950/25 border border-emerald-500/35 px-3 py-2 text-[10px] font-mono">
            <div className="text-emerald-300 font-semibold flex items-center gap-1">
              <ShieldCheck size={12} /> Local Chamber Signature Active
            </div>
            <div className="text-slate-300 break-all mt-0.5">{signature}</div>
          </div>
        )}

        <div className="flex items-center justify-between gap-2 pt-1">
          <label className="flex items-center gap-2 text-[11px] font-mono text-slate-300 cursor-pointer">
            <input
              type="checkbox"
              checked={locked}
              onChange={(e) => onToggleLock(e.target.checked)}
              className="accent-cyan-400"
            />
            Require sync lock
          </label>
          <button
            type="button"
            disabled={syncing}
            onClick={() => void handleBioSync()}
            className="px-4 py-2 rounded-lg bg-cyan-500 hover:bg-cyan-400 text-slate-950 font-mono font-bold text-xs uppercase tracking-wide flex items-center gap-1.5 disabled:opacity-50"
          >
            <Fingerprint size={14} /> {syncing ? 'Resonating…' : 'Bio-Sync & Unlock'}
          </button>
        </div>
      </div>
    </div>
  );
}
