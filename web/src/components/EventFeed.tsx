import { useEffect, useRef, useState } from 'react';
import { Terminal } from 'lucide-react';
import { EventLevel, TelemetryEvent } from '../types';

const STYLE: Record<EventLevel, string> = {
  quantum: 'text-sky-300',
  info: 'text-slate-300',
  success: 'text-emerald-300',
  warn: 'text-amber-300',
  critical: 'text-rose-400 font-semibold',
};

export function EventFeed({ events }: { events: TelemetryEvent[] }) {
  const [filter, setFilter] = useState<'all' | EventLevel>('all');
  const endRef = useRef<HTMLDivElement>(null);
  const shown = filter === 'all' ? events : events.filter((e) => e.level === filter);

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [shown.length]);

  const ts = (n: number) => new Date(n * 1000).toISOString().split('T')[1].slice(0, 12);

  return (
    <div className="flex flex-col h-full rounded-xl bg-slate-950/90 border border-slate-800 overflow-hidden">
      <div className="px-3 py-2 border-b border-slate-800 bg-slate-900/60 flex flex-wrap items-center justify-between gap-2">
        <span className="text-[11px] font-mono uppercase tracking-wider text-sky-300 font-semibold flex items-center gap-1.5">
          <Terminal size={12} /> Telemetry Log
        </span>
        <div className="flex flex-wrap gap-1">
          {(['all', 'quantum', 'success', 'warn', 'critical'] as const).map((f) => (
            <button
              key={f}
              type="button"
              onClick={() => setFilter(f)}
              className={`px-1.5 py-0.5 rounded text-[9px] font-mono uppercase border ${
                filter === f
                  ? 'bg-sky-500/20 border-sky-400/50 text-sky-200'
                  : 'bg-slate-950 border-slate-800 text-slate-400 hover:text-slate-200'
              }`}
            >
              {f}
            </button>
          ))}
        </div>
      </div>
      <div className="flex-1 overflow-y-auto p-3 font-mono text-[11px] leading-relaxed lab-scroll space-y-1">
        {shown.map((ev) => (
          <div key={ev.id} className={STYLE[ev.level]}>
            <span className="text-slate-500 mr-1.5">[{ts(ev.timestamp)}]</span>
            <span className="text-slate-500 uppercase mr-1.5">{ev.source}:</span>
            {ev.message}
          </div>
        ))}
        <div ref={endRef} />
      </div>
    </div>
  );
}
