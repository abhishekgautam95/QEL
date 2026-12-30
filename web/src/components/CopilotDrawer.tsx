import { FormEvent, useState } from 'react';
import { Send, Sparkles, X } from 'lucide-react';
import { labApi } from '../lib/api';
import { CopilotMessage, CopilotSuggestedAction } from '../types';

interface CopilotDrawerProps {
  open: boolean;
  onClose: () => void;
  onAction: (action: string) => void;
}

interface ThreadItem extends CopilotMessage {
  provider?: string;
  model?: string;
  actions?: CopilotSuggestedAction[];
}

const QUICK_PROMPTS = [
  'Why does fiber fail CHSH vs LEO?',
  'Which corridor rescues decoy BB84?',
  'Summarize my CISO compliance gaps',
  'How do hybrid CatKDF keys work?',
];

export function CopilotDrawer({ open, onClose, onAction }: CopilotDrawerProps) {
  const [input, setInput] = useState('');
  const [busy, setBusy] = useState(false);
  const [messages, setMessages] = useState<ThreadItem[]>([
    {
      role: 'assistant',
      provider: 'ready',
      content:
        'Ask me about your live QEL telemetry — CHSH fiber vs LEO, decoy-state BB84 & PNS attacks, hybrid CatKDF keys, or CISO compliance gaps.',
      actions: [
        { label: 'Analyze Decoy (Delhi↔Tokyo)', action: 'decoy_delhi_tokyo' },
        { label: 'Run Corridor Benchmark', action: 'benchmark_corridors' },
      ],
    },
  ]);

  if (!open) return null;

  const ask = async (question: string) => {
    const q = question.trim();
    if (!q || busy) return;
    setInput('');
    const history: CopilotMessage[] = messages.slice(-6).map((m) => ({ role: m.role, content: m.content }));
    setMessages((prev) => [...prev, { role: 'user', content: q }]);
    setBusy(true);
    try {
      const res = await labApi.copilot(q, history);
      setMessages((prev) => [
        ...prev,
        {
          role: 'assistant',
          content: res.answer,
          provider: res.provider,
          model: res.model,
          actions: res.suggested_actions,
        },
      ]);
    } catch (err) {
      setMessages((prev) => [
        ...prev,
        {
          role: 'assistant',
          provider: 'error',
          content: err instanceof Error ? err.message : 'Copilot request failed.',
        },
      ]);
    } finally {
      setBusy(false);
    }
  };

  const handleSubmit = (e: FormEvent) => {
    e.preventDefault();
    void ask(input);
  };

  return (
    <div className="fixed bottom-4 right-4 z-50 w-[370px] max-w-[calc(100vw-2rem)] h-[470px] max-h-[calc(100vh-5rem)] rounded-2xl glass-panel border border-cyan-500/35 shadow-[0_20px_60px_rgba(0,0,0,0.65)] flex flex-col overflow-hidden animate-panel">
      <div className="shrink-0 px-3.5 py-2.5 border-b border-slate-800/90 bg-[#070b16]/95 flex items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <div className="w-6 h-6 rounded-md bg-gradient-to-br from-cyan-500/25 to-purple-500/25 border border-cyan-400/40 flex items-center justify-center">
            <Sparkles size={13} className="text-cyan-300" />
          </div>
          <div>
            <div className="text-[12px] font-semibold text-white leading-none">QEL Copilot</div>
            <div className="text-[9px] font-mono text-slate-400 mt-0.5">
              Gemini (if configured) · Local telemetry fallback
            </div>
          </div>
        </div>
        <div className="flex items-center gap-1">
          <button
            type="button"
            disabled={busy}
            onClick={() => {
              setBusy(true);
              void labApi
                .triage()
                .then((res) => {
                  const lines = [
                    `[${res.status.toUpperCase()}] ${res.summary}`,
                    ...res.findings.map((f) => `• ${f.severity.toUpperCase()} (${f.corridor}): ${f.detail} → ${f.remediation}`),
                  ];
                  const acts = res.findings
                    .filter((f) => f.action)
                    .slice(0, 3)
                    .map((f) => ({ label: f.category.replace('_', ' '), action: f.action! }));
                  setMessages((prev) => [
                    ...prev,
                    {
                      role: 'assistant',
                      provider: 'local-analyzer',
                      model: 'triage-v1',
                      content: lines.join('\n'),
                      actions: acts,
                    },
                  ]);
                })
                .finally(() => setBusy(false));
            }}
            className="px-2 py-0.5 rounded-md bg-amber-500/15 hover:bg-amber-500/25 border border-amber-400/35 text-amber-200 font-mono text-[9.5px] disabled:opacity-50"
            title="Scan recent QKD, CHSH, and ledger telemetry for anomalies"
          >
            Triage
          </button>
          <button
            type="button"
            onClick={onClose}
            className="p-1 rounded-md text-slate-400 hover:text-white hover:bg-slate-800/80 transition-colors"
            aria-label="Close QEL Copilot"
          >
            <X size={14} />
          </button>
        </div>
      </div>

      <div className="flex-1 overflow-y-auto lab-scroll p-3 space-y-2.5">
        {messages.map((m, i) => (
          <div
            key={i}
            className={`flex flex-col gap-1 ${m.role === 'user' ? 'items-end' : 'items-start'}`}
          >
            <div
              className={`max-w-[92%] rounded-xl px-3 py-2 text-[11.5px] leading-relaxed whitespace-pre-wrap ${
                m.role === 'user'
                  ? 'bg-cyan-500/20 border border-cyan-400/35 text-cyan-50'
                  : 'bg-slate-900/90 border border-slate-800 text-slate-200'
              }`}
            >
              {m.content}
            </div>
            {m.role === 'assistant' && m.provider && m.provider !== 'ready' && (
              <span className="text-[9px] font-mono text-slate-500 px-1">
                {m.provider === 'gemini' ? `Gemini · ${m.model}` : m.provider === 'local-analyzer' ? 'Local Analyzer (offline)' : 'Error'}
              </span>
            )}
            {m.actions && m.actions.length > 0 && (
              <div className="flex flex-wrap gap-1 pt-0.5">
                {m.actions.map((a) => (
                  <button
                    key={`${i}-${a.action}`}
                    type="button"
                    onClick={() => onAction(a.action)}
                    className="px-2 py-0.5 rounded-full bg-purple-500/15 hover:bg-purple-500/25 border border-purple-400/35 text-purple-200 font-mono text-[9.5px] transition-colors"
                  >
                    {a.label}
                  </button>
                ))}
              </div>
            )}
          </div>
        ))}
        {busy && (
          <div className="text-[10px] font-mono text-cyan-300 px-1 animate-pulse">Analyzing live workspace…</div>
        )}
      </div>

      <div className="shrink-0 px-3 pt-1.5 pb-2 border-t border-slate-800/80 bg-[#070b16]/90 space-y-2">
        <div className="flex gap-1 overflow-x-auto pb-0.5 lab-scroll">
          {QUICK_PROMPTS.map((p) => (
            <button
              key={p}
              type="button"
              disabled={busy}
              onClick={() => void ask(p)}
              className="shrink-0 px-2 py-1 rounded-full bg-slate-900 hover:bg-slate-800 border border-slate-700 text-[9.5px] font-mono text-slate-300 whitespace-nowrap disabled:opacity-50"
            >
              {p}
            </button>
          ))}
        </div>
        <form onSubmit={handleSubmit} className="flex items-center gap-1.5">
          <input
            type="text"
            value={input}
            onChange={(e) => setInput(e.target.value)}
            placeholder="Ask about CHSH, decoy BB84, PQC…"
            className="flex-1 bg-slate-950 border border-slate-700 rounded-lg px-2.5 py-1.5 text-[11.5px] text-slate-100 placeholder:text-slate-500 focus:outline-none focus:border-cyan-400/60"
          />
          <button
            type="submit"
            disabled={busy || !input.trim()}
            className="p-2 rounded-lg bg-cyan-500 hover:bg-cyan-400 text-slate-950 disabled:opacity-40 transition-colors"
            aria-label="Send message"
          >
            <Send size={13} />
          </button>
        </form>
      </div>
    </div>
  );
}
