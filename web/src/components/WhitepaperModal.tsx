import { BookOpen, ExternalLink, X } from 'lucide-react';

interface WhitepaperModalProps {
  open: boolean;
  onClose: () => void;
}

const COMPARE = [
  ['Consensus', 'PoW', 'PoS', 'PoH', 'Proof-of-Existence'],
  ['Throughput', '~7 TPS', '~15–30 TPS', '~65,000 TPS', 'Parallel (Target)'],
  ['Security', 'Cryptographic', 'Cryptographic', 'Cryptographic', 'Quantum Physics'],
  ['Latency', '10–60 min', '13–15 s', '2.5 s', 'Instantaneous*'],
  ['Core Concept', 'Scarcity', 'Computation', 'Scalability', 'Existential'],
];

const CHIMERA = [
  ['Phase 0', 'Foundation & Pre-Seed', '3 mo', 'Whitepaper v2.1, Pitch Deck, Advisory Board, Legal Entity'],
  ['Phase 1', 'The Tangible Miracle', '9 mo', 'Oracle Engine (this app), Keystone QRC UI, Core Team, Community'],
  ['Phase 2', 'Assembling the Weavers', '24 mo', 'Research Lab Partnership, QRC v0.1 PoC, Closed Weaver Testnet'],
  ['Phase 3', 'The Genesis Weave', 'Ongoing', 'Public Testnet, Mainnet Launch, Grant Program, Enterprise Pilots'],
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
              <h2 className="text-sm font-semibold text-white">QEL Whitepaper — Executive Digest</h2>
              <p className="text-[10px] font-mono text-slate-400">
                By Abhishek · Post-Data Economy & Project Chimera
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
              1. Three Pillars
            </h3>
            <div className="grid grid-cols-1 sm:grid-cols-3 gap-2">
              {[
                ['Chhaya (CHY)', 'Entangled Anima (user) & Corpus (network) pair currency.'],
                ['QRC Wallet', 'Bio-integrated resonance chamber; biometrics stay strictly local.'],
                ['Quantum Covenants', 'Living contracts (e.g. Anjali’s crop insurance) collapsed by oracle data.'],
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
              2. Competitive Landscape (Vision)
            </h3>
            <div className="rounded-xl border border-slate-800 overflow-x-auto">
              <table className="w-full text-[10.5px] font-mono">
                <thead className="bg-[#050810] text-slate-400">
                  <tr>
                    <th className="text-left px-3 py-2">Feature</th>
                    <th className="text-left px-3 py-2">BTC</th>
                    <th className="text-left px-3 py-2">ETH</th>
                    <th className="text-left px-3 py-2">SOL</th>
                    <th className="text-left px-3 py-2 text-cyan-300">Chhaya (QEL)</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-800/70">
                  {COMPARE.map(([feat, btc, eth, sol, qel]) => (
                    <tr key={feat} className="bg-slate-950/40">
                      <td className="px-3 py-1.5 text-slate-400">{feat}</td>
                      <td className="px-3 py-1.5">{btc}</td>
                      <td className="px-3 py-1.5">{eth}</td>
                      <td className="px-3 py-1.5">{sol}</td>
                      <td className="px-3 py-1.5 text-cyan-200 font-semibold">{qel}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <p className="text-[10px] font-mono text-slate-500">
              *Per the No-Communication Theorem, classical coordination is still required for real-world outcome registration.
            </p>
          </section>

          <section className="space-y-2">
            <h3 className="text-xs font-mono uppercase tracking-wider text-cyan-300 font-semibold">
              3. Project Chimera Roadmap
            </h3>
            <div className="space-y-2">
              {CHIMERA.map(([phase, name, dur, desc]) => (
                <div
                  key={phase}
                  className={`rounded-xl border p-3 flex items-start justify-between gap-3 ${
                    phase === 'Phase 1'
                      ? 'bg-cyan-950/20 border-cyan-400/40'
                      : 'bg-[#050810] border-slate-800'
                  }`}
                >
                  <div>
                    <div className="text-[11.5px] font-semibold text-white flex items-center gap-2">
                      <span className="font-mono text-[10px] text-cyan-300">{phase}</span>
                      {name}
                      {phase === 'Phase 1' && (
                        <span className="px-1.5 py-0.5 rounded bg-emerald-500/15 border border-emerald-500/35 text-emerald-300 text-[9px] font-mono uppercase">
                          Active PoC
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
          <span className="text-slate-400">Full 11-section text stored in repository root.</span>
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
