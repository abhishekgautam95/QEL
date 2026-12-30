import { useState } from 'react';
import { Cpu, Fingerprint, KeyRound, Lock, RefreshCw, ShieldCheck, X } from 'lucide-react';
import { authenticateHardwareEnclave, pqcGenerateKeypair } from '../lib/pqc';
import { PqcWalletKeypair } from '../types';

interface QrcWalletModalProps {
  open: boolean;
  locked: boolean;
  keypair: PqcWalletKeypair | null;
  onClose: () => void;
  onUnlock: (kp: PqcWalletKeypair) => void;
  onToggleLock: (next: boolean) => void;
}

/**
 * "The Keystone" — Hardware-Enclave & Winternitz WOTS+-SHA256 Post-Quantum Signer.
 *
 * Uses WebAuthn Platform Biometrics (TouchID / Windows Hello / Passkey) when available
 * in a secure browser context to unlock a client-side WOTS+-SHA256 (67-chain hash-based
 * post-quantum signature, NIST FIPS 205 SLH-DSA building block) verified by FastAPI.
 */
export function QrcWalletModal({
  open,
  locked,
  keypair,
  onClose,
  onUnlock,
  onToggleLock,
}: QrcWalletModalProps) {
  const [syncing, setSyncing] = useState(false);

  if (!open) return null;

  const handleBioSync = async () => {
    setSyncing(true);
    try {
      const enclave = await authenticateHardwareEnclave();
      const kp = await pqcGenerateKeypair(enclave.mode, enclave.credentialId);
      onUnlock(kp);
    } finally {
      setSyncing(false);
    }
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
              <h2 className="text-sm font-semibold text-white">QRC Keystone — PQC Hardware Signer</h2>
              <p className="text-[10.5px] font-mono text-slate-400">
                WebAuthn Biometric Enclave · WOTS+-SHA256 Post-Quantum Key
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

        <div className="rounded-xl bg-[#050810] border border-slate-800 p-3 space-y-2">
          <div className="flex items-center justify-between text-[10px] font-mono">
            <span className="text-slate-400 flex items-center gap-1">
              <Cpu size={11} className="text-cyan-400" /> Post-Quantum Enclave Status
            </span>
            <span className={locked && !keypair ? 'text-amber-300' : keypair ? 'text-emerald-300' : 'text-slate-400'}>
              {syncing
                ? 'DERIVING 67 WOTS+ CHAINS…'
                : keypair
                  ? keypair.enclaveMode === 'webauthn-hardware'
                    ? 'WEBAUTHN HARDWARE READY'
                    : 'WEBCRYPTO PQC READY'
                  : locked
                    ? 'LOCKED (REQUIRED)'
                    : 'UNLOCKED (OPTIONAL PQC)'}
            </span>
          </div>
          <svg viewBox="0 0 320 56" className="w-full h-14 block">
            <path
              d="M0 28 L42 28 L52 10 L64 46 L76 6 L88 42 L98 28 L152 28 L162 14 L174 44 L186 8 L198 40 L208 28 L262 28 L272 16 L284 40 L294 28 L320 28"
              fill="none"
              stroke={syncing ? '#f59e0b' : keypair ? '#10b981' : locked ? '#64748b' : '#22d3ee'}
              strokeWidth="2"
              strokeLinecap="round"
              strokeLinejoin="round"
              className={syncing ? 'animate-pulse' : ''}
            />
          </svg>
          <p className="text-[10px] font-mono text-slate-400 leading-relaxed">
            <Lock size={10} className="inline mr-1 text-emerald-400" />
            Zero-knowledge custody: Private seeds stay inside browser memory. Every transfer signs a
            67-chain <strong>Winternitz WOTS+-SHA256</strong> one-time post-quantum proof verified by
            FastAPI and automatically rotates to a fresh keypair after use.
          </p>
        </div>

        {keypair && (
          <div className="rounded-lg bg-emerald-950/25 border border-emerald-500/35 px-3 py-2 text-[10px] font-mono space-y-1">
            <div className="text-emerald-300 font-semibold flex items-center justify-between">
              <span className="flex items-center gap-1">
                <ShieldCheck size={12} /> Active WOTS+-SHA256 Public Key
              </span>
              <span className="text-[9px] text-cyan-300 uppercase">{keypair.enclaveMode}</span>
            </div>
            <div className="text-slate-300 break-all">{keypair.publicKey}</div>
            {keypair.credentialId && (
              <div className="text-slate-400 flex items-center gap-1">
                <KeyRound size={10} /> Passkey ID: {keypair.credentialId}
              </div>
            )}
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
            Enforce PQC signature
          </label>
          <button
            type="button"
            disabled={syncing}
            onClick={() => void handleBioSync()}
            className="px-4 py-2 rounded-lg bg-cyan-500 hover:bg-cyan-400 text-slate-950 font-mono font-bold text-xs uppercase tracking-wide flex items-center gap-1.5 disabled:opacity-50"
          >
            {keypair ? <RefreshCw size={13} /> : <Fingerprint size={14} />}
            {syncing ? 'Deriving…' : keypair ? 'Rotate PQC Key' : 'Bio-Sync & Mint PQC Key'}
          </button>
        </div>
      </div>
    </div>
  );
}
