import { BookOpen, ExternalLink, ShieldCheck, X } from 'lucide-react';

interface WhitepaperModalProps {
  open: boolean;
  onClose: () => void;
}

const COMPARE = [
  ['Primary Role', 'Academic CLI Sim', 'Hardware Photonics Box', 'Classical L1 Ledger', 'Digital Twin + KMS + PQC Ledger'],
  ['Transport Physics', 'Custom scripts', 'Metro Fiber only', 'N/A (Classical)', 'Fiber + BSM Mesh + LEO Satellite'],
  ['Key Delivery API', 'None', 'ETSI GS QKD 014', 'ECDSA / Ed25519', 'ETSI GS QKD 014 + WOTS+-SHA256 PQC'],
  ['Security Basis', 'Simulation only', 'BB84 / COW QKD', 'Classical assumptions', 'Horodecki CHSH + Shor-Preskill + PQC'],
  ['Audit & Escrow', 'None', 'None', 'Smart contracts', 'Immutable Merkle + Atomic Escrow'],
];

const CHIMERA = [
  [
    'Phase 1 (Live)',
    'QEL Twin & Control Plane',
    'Months 0–12',
    '3D Fiber/Repeater/LEO Digital Twin, ETSI GS QKD 014 KMS API, WebAuthn + WOTS+-SHA256 PQC, Multi-Tenant Sandboxes.',
  ],
  [
    'Phase 2',
    'Enterprise Hybrid KMS Middleware',
    'Months 12–24',
    'Hardware QKD connectors (ID Quantique / Toshiba / C-DOT), NIST FIPS 203/204/205 HSM integration, bank & telecom pilots.',
  ],
  [
    'Phase 3',
    'Quantum-Certified Settlement Rail',
    'Years 2–5',
    'E91 Device-Independent CHSH-certified interbank & parametric covenant rail over metro QKD + LEO FSO constellations.',
  ],
];

export function WhitepaperModal({ open, onClose }: WhitepaperModalProps) {
  if (!open) return null;

  return (
    <div className="fixed inset-0 z-50 bg-black/75 backdrop-blur-sm flex items-center justify-center p-4">
      <div className="glass-panel rounded-2xl w-full max-w-2xl max-h-[85vh] border border-cyan-500/25 flex flex-col overflow-hidden animate-panel">
        <div className="px-5 py-3.5 border-b border-slate-800 flex items-center justify-between">
          <div className="flex items-center gap-2.5">
            <BookOpen size={17} className="text-cyan-300" />
            <div>
              <h2 className="text-sm font-semibold text-white">QEL Whitepaper v2.0 — Executive Digest</h2>
              <p className="text-[10px] font-mono text-slate-400">
                By Abhishek · Quantum Network Digital Twin, ETSI QKD 014 & Post-Quantum Settlement
              </p>
            </div>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="p-1.5 rounded-lg text-slate-400 hover:text-white hover:bg-white/5"
            aria-label="Close whitepaper"
          >
            <X size={16} />
          </button>
        </div>

        <div className="flex-1 overflow-y-auto p-5 space-y-5 text-xs text-slate-300 leading-relaxed lab-scroll">
          <section className="space-y-1.5">
            <h3 className="text-xs font-mono uppercase tracking-wider text-cyan-300 font-semibold">
              1. Three Architectural Pillars (No-Communication Compliant)
            </h3>
            <div className="grid grid-cols-1 sm:grid-cols-3 gap-2">
              {[
                [
                  '3D Quantum Digital Twin',
                  'Simulate 1550 nm fiber, Dijkstra BSM repeaters & 550 km LEO satellite FSO links with Horodecki CHSH certification.',
                ],
                [
                  'ETSI QKD 014 + WOTS+ PQC',
                  'Standard REST key delivery (/api/v1/keys/*) paired with WebAuthn enclave & 67-chain post-quantum signatures.',
                ],
                [
                  'Verifiable Settlement & Covenants',
                  'Atomic CHY escrow, one-time QKD HMAC binding, Merkle inclusion proofs, and oracle-triggered parametric covenants.',
                ],
              ].map(([t, d]) => (
                <div key={t} className="rounded-xl bg-[#050810] border border-slate-800 p-3">
                  <div className="font-semibold text-slate-100 text-[11.5px]">{t}</div>
                  <div className="text-[10.5px] text-slate-400 mt-1">{d}</div>
                </div>
              ))}
            </div>
          </section>

          <section className="space-y-2">
            <h3 className="text-xs font-mono uppercase tracking-wider text-cyan-300 font-semibold">
              2. Strategic Market Wedge & Competitive Matrix
            </h3>
            <div className="rounded-xl border border-slate-800 overflow-x-auto">
              <table className="w-full text-[10.5px] font-mono">
                <thead className="bg-[#050810] text-slate-400">
                  <tr>
                    <th className="text-left px-3 py-2">Dimension</th>
                    <th className="text-left px-3 py-2">NetSquid / QuISP</th>
                    <th className="text-left px-3 py-2">QKD Vendors</th>
                    <th className="text-left px-3 py-2">Legacy Chains</th>
                    <th className="text-left px-3 py-2 text-cyan-300">QEL Platform</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-800/70">
                  {COMPARE.map(([feat, sim, vendor, chain, qel]) => (
                    <tr key={feat} className="bg-slate-950/40">
                      <td className="px-3 py-1.5 text-slate-400">{feat}</td>
                      <td className="px-3 py-1.5">{sim}</td>
                      <td className="px-3 py-1.5">{vendor}</td>
                      <td className="px-3 py-1.5">{chain}</td>
                      <td className="px-3 py-1.5 text-cyan-200 font-semibold">{qel}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <p className="text-[10px] font-mono text-emerald-300/90 flex items-center gap-1.5">
              <ShieldCheck size={12} /> Strictly obeys the Quantum No-Communication Theorem: entanglement certifies non-local correlation & eavesdropper absence while authenticated classical channels coordinate settlement.
            </p>
          </section>

          <section className="space-y-2">
            <h3 className="text-xs font-mono uppercase tracking-wider text-cyan-300 font-semibold">
              3. Commercialization & Deep-Tech Roadmap
            </h3>
            <div className="space-y-2">
              {CHIMERA.map(([phase, name, dur, desc], idx) => (
                <div
                  key={phase}
                  className={`rounded-xl border p-3 flex items-start justify-between gap-3 ${
                    idx === 0
                      ? 'bg-cyan-950/20 border-cyan-400/40'
                      : 'bg-[#050810] border-slate-800'
                  }`}
                >
                  <div>
                    <div className="text-[11.5px] font-semibold text-white flex items-center gap-2">
                      <span className="font-mono text-[10px] text-cyan-300">{phase}</span>
                      {name}
                      {idx === 0 && (
                        <span className="px-1.5 py-0.5 rounded bg-emerald-500/15 border border-emerald-500/35 text-emerald-300 text-[9px] font-mono uppercase">
                          Implemented
                        </span>
                      )}
                    </div>
                    <p className="text-[10.5px] text-slate-400 mt-0.5">{desc}</p>
                  </div>
                  <span className="text-[10px] font-mono text-slate-500 shrink-0">{dur}</span>
                </div>
              ))}
            </div>
          </section>
        </div>

        <div className="px-5 py-3 border-t border-slate-800 bg-[#050810]/70 flex items-center justify-between text-[10.5px] font-mono">
          <span className="text-slate-400">Full Whitepaper v2.0 stored in repository root.</span>
          <a
            href="https://github.com/abhishekgautam95/QEL/blob/main/WHITEPAPER.md"
            target="_blank"
            rel="noreferrer"
            className="text-cyan-300 hover:text-cyan-200 flex items-center gap-1"
          >
            Open WHITEPAPER.md <ExternalLink size={11} />
          </a>
        </div>
      </div>
    </div>
  );
}
