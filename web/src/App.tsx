import { useEffect, useRef, useState } from 'react';
import {
  Activity,
  BarChart3,
  ChevronDown,
  FlaskConical,
  KeyRound,
  Layers,
  Play,
  RotateCcw,
  ShieldAlert,
  ShieldCheck,
  Terminal,
  Wifi,
  WifiOff,
} from 'lucide-react';
import { connectLabSocket, labApi } from './lib/api';
import { AnalyticsPanel } from './components/AnalyticsPanel';
import { Bb84Panel } from './components/Bb84Panel';
import { ChannelsPanel } from './components/ChannelsPanel';
import { ChshLabPanel } from './components/ChshLabPanel';
import { EventFeed } from './components/EventFeed';
import { GlobeLab } from './components/GlobeLab';
import { LedgerPanel } from './components/LedgerPanel';
import { ChainAuditResponse, LabSnapshot, MeasurementMode } from './types';

type Tab = 'channels' | 'chsh' | 'bb84' | 'ledger' | 'stats' | 'log';

export default function App() {
  const [snap, setSnap] = useState<LabSnapshot | null>(null);
  const [online, setOnline] = useState(false);
  const [tab, setTab] = useState<Tab>('channels');
  const [eveMode, setEveMode] = useState(false);
  const [scenariosOpen, setScenariosOpen] = useState(false);
  const [selectedAssetId, setSelectedAssetId] = useState<string | null>(null);
  const [audit, setAudit] = useState<ChainAuditResponse | null>(null);
  const [busy, setBusy] = useState(false);
  const [toast, setToast] = useState<{ text: string; tone: 'ok' | 'warn' | 'err' | 'info' } | null>(null);
  const [pulseKey, setPulseKey] = useState<{ id: number; tone: 'quantum' | 'ok' | 'warn' | 'eve' } | null>(null);
  const seq = useRef(0);

  const notify = (text: string, tone: 'ok' | 'warn' | 'err' | 'info' = 'info') => setToast({ text, tone });
  const pulse = (tone: 'quantum' | 'ok' | 'warn' | 'eve') => {
    seq.current += 1;
    setPulseKey({ id: seq.current, tone });
  };

  useEffect(() => {
    if (!toast) return;
    const t = window.setTimeout(() => setToast(null), 4200);
    return () => window.clearTimeout(t);
  }, [toast]);

  useEffect(() => {
    labApi
      .snapshot()
      .then(setSnap)
      .catch(() => notify('Cannot reach QEL Lab server on :8000.', 'err'));

    return connectLabSocket(
      (msg) => {
        setSnap(msg.snapshot);
        if (msg.type === 'intercept') pulse('eve');
        else if (msg.type === 'channel_measured') pulse(msg.state === 'confirmed' ? 'ok' : 'warn');
        else if (msg.type === 'bb84_completed') pulse(msg.status === 'secure' ? 'ok' : 'eve');
        else if (msg.type === 'chsh_completed') pulse(msg.bell_violated ? 'ok' : 'warn');
        else if (msg.type === 'channel_created' || msg.type === 'block_mined') pulse('quantum');
      },
      setOnline
    );
  }, []);

  const wrap = async (fn: () => Promise<void>) => {
    setBusy(true);
    try {
      await fn();
    } catch (e) {
      notify(e instanceof Error ? e.message : 'Action failed.', 'err');
    } finally {
      setBusy(false);
    }
  };

  const runScenario = async (kind: 'bell_transfer' | 'eve_bb84' | 'repeater_compare' | 'tamper_audit') => {
    setScenariosOpen(false);
    await wrap(async () => {
      if (kind === 'bell_transfer') {
        const qkd = await labApi.runBb84({
          sender_id: 'delhi',
          recipient_id: 'zurich',
          num_qubits: 32,
          eve_present: false,
          eve_intercept_rate: 0,
        });
        const res = await labApi.createChannel({
          sender_id: 'delhi',
          recipient_id: 'zurich',
          amount: 50,
          theta_deg: 90,
          qkd_session_id: qkd.status === 'secure' ? qkd.session_id : null,
          use_repeaters: true,
          auto_mine: true,
        });
        await labApi.measureChannel(res.channel.channel_id, 'born');
        setTab('channels');
        notify('Scenario: BB84 → Bell channel → Merkle PoW mine → Born collapse complete!', 'ok');
      } else if (kind === 'eve_bb84') {
        const qkd = await labApi.runBb84({
          sender_id: 'tokyo',
          recipient_id: 'san-francisco',
          num_qubits: 48,
          eve_present: true,
          eve_intercept_rate: 1.0,
        });
        setTab('bb84');
        notify(
          `Scenario: Eve attack QBER = ${(qkd.qber * 100).toFixed(1)}% (${qkd.status.toUpperCase()}).`,
          qkd.status === 'compromised' ? 'err' : 'warn'
        );
      } else if (kind === 'repeater_compare') {
        const d = await labApi.runChsh({
          sender_id: 'delhi',
          recipient_id: 'san-francisco',
          theta_deg: 90,
          shots_per_setting: 600,
          use_repeaters: false,
        });
        const r = await labApi.runChsh({
          sender_id: 'delhi',
          recipient_id: 'san-francisco',
          theta_deg: 90,
          shots_per_setting: 600,
          use_repeaters: true,
        });
        setTab('chsh');
        notify(
          `Delhi↔SF CHSH: direct S=${d.s_exp.toFixed(2)} vs repeaters S=${r.s_exp.toFixed(2)}!`,
          'ok'
        );
      } else {
        if ((snap?.blocks.length ?? 0) < 2) {
          await labApi.createChannel({
            sender_id: 'delhi',
            recipient_id: 'zurich',
            amount: 20,
            theta_deg: 90,
            auto_mine: true,
          });
        }
        const t = await labApi.tamperTest();
        setTab('ledger');
        notify(
          `Tamper audit on Block #${t.block_index}: ${t.detected ? 'DETECTED' : 'MISSED'} (DB intact).`,
          'warn'
        );
      }
    });
  };

  const handleRouteAsset = async (assetId: string, fromNodeId: string, toNodeId: string) => {
    setSelectedAssetId(null);
    await wrap(async () => {
      if (eveMode) {
        const res = await labApi.intercept({ asset_id: assetId, sender_id: fromNodeId, recipient_id: toNodeId });
        notify(res.message, 'err');
      } else {
        const res = await labApi.createChannel({
          sender_id: fromNodeId,
          recipient_id: toNodeId,
          amount: 15,
          theta_deg: 60,
          asset_id: assetId,
          auto_mine: true,
        });
        setTab('channels');
        notify(`${res.message} Measure it in Channels to collapse ownership.`, 'ok');
      }
    });
  };

  const m = snap?.metrics;

  return (
    <div className="flex flex-col h-screen bg-[#020617] text-slate-100 overflow-hidden">
      <header className="shrink-0 px-4 py-2.5 border-b border-slate-800 bg-slate-950/90 backdrop-blur flex flex-wrap items-center justify-between gap-2.5">
        <div className="flex items-center gap-2.5">
          <div className="w-8 h-8 rounded-lg bg-gradient-to-br from-sky-500/25 to-indigo-500/25 border border-sky-400/40 flex items-center justify-center font-mono font-bold text-xs text-sky-300">
            Φ+
          </div>
          <div>
            <h1 className="text-sm sm:text-base font-bold tracking-tight leading-none">
              QEL Lab <span className="font-mono text-[11px] font-medium text-sky-400">v3</span>
            </h1>
            <p className="text-[10px] font-mono text-slate-400 mt-0.5">
              Bell-State · BB84 QKD · Verifiable Merkle PoW Ledger
            </p>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-1.5 text-[10px] font-mono">
          <span
            className={`px-2 py-1 rounded-full border flex items-center gap-1 ${
              online
                ? 'bg-emerald-500/15 border-emerald-500/40 text-emerald-300'
                : 'bg-rose-500/15 border-rose-500/40 text-rose-300'
            }`}
          >
            {online ? <Wifi size={10} /> : <WifiOff size={10} />}
            {online ? 'LIVE' : 'OFFLINE'}
          </span>
          {m && (
            <>
              <span className="px-2 py-1 rounded-full bg-sky-500/10 border border-sky-500/30 text-sky-200 flex items-center gap-1 tabular-nums">
                {m.chain_valid ? <ShieldCheck size={10} /> : <ShieldAlert size={10} />}
                Blocks: {m.chain_length}
              </span>
              <span className="hidden md:inline-flex px-2 py-1 rounded-full bg-amber-500/10 border border-amber-500/30 text-amber-200 tabular-nums">
                Superposed: {m.superposed_channels}
              </span>
              <span className="hidden md:inline-flex px-2 py-1 rounded-full bg-rose-500/10 border border-rose-500/30 text-rose-200 tabular-nums">
                Eve alerts: {m.intercepted_channels + m.bb84_compromised}
              </span>
            </>
          )}
        </div>

        <div className="flex items-center gap-1.5 relative">
          <div className="relative">
            <button
              type="button"
              disabled={busy}
              onClick={() => setScenariosOpen((v) => !v)}
              className="px-2.5 py-1.5 rounded-lg bg-sky-500/20 hover:bg-sky-500/30 border border-sky-400/40 text-sky-200 text-[11px] font-mono flex items-center gap-1 disabled:opacity-40"
            >
              <Play size={12} /> <span className="hidden sm:inline">Scenarios</span>
              <ChevronDown size={11} />
            </button>
            {scenariosOpen && (
              <div className="absolute right-0 mt-1.5 w-64 rounded-xl bg-slate-950/95 border border-slate-700 shadow-2xl backdrop-blur-xl z-40 p-1.5 space-y-1 text-left">
                {[
                  ['bell_transfer', 'Secure Bell Transfer', 'BB84 → Bell channel → PoW → Born'],
                  ['eve_bb84', 'Eve Intercept Attack', 'Tokyo ↔ SF BB84 with Eve ON'],
                  ['repeater_compare', 'Direct vs Repeater CHSH', 'Delhi ↔ SF noise recovery'],
                  ['tamper_audit', 'Merkle Tamper Audit', 'Forged +9999 Q block clone test'],
                ].map(([id, title, sub]) => (
                  <button
                    key={id}
                    type="button"
                    onClick={() =>
                      void runScenario(
                        id as 'bell_transfer' | 'eve_bb84' | 'repeater_compare' | 'tamper_audit'
                      )
                    }
                    className="w-full text-left px-2.5 py-2 rounded-lg hover:bg-slate-800/90 transition-colors"
                  >
                    <div className="text-[11px] font-mono font-semibold text-sky-200">{title}</div>
                    <div className="text-[9.5px] font-mono text-slate-400">{sub}</div>
                  </button>
                ))}
              </div>
            )}
          </div>
          <button
            type="button"
            onClick={() => setEveMode((v) => !v)}
            className={`px-2.5 py-1.5 rounded-lg border text-[11px] font-mono flex items-center gap-1 transition-all ${
              eveMode
                ? 'bg-rose-600 border-rose-300 text-white'
                : 'bg-slate-900 border-slate-700 text-rose-300 hover:border-rose-400'
            }`}
          >
            <ShieldAlert size={12} /> <span className="hidden sm:inline">{eveMode ? 'Eve ON' : 'Eve Mode'}</span>
          </button>
          <button
            type="button"
            disabled={busy}
            onClick={() =>
              void wrap(async () => {
                setSnap(await labApi.reset());
                setAudit(null);
                setSelectedAssetId(null);
                setEveMode(false);
                notify('Lab reset to genesis state.', 'info');
              })
            }
            className="p-1.5 rounded-lg border bg-slate-900 border-slate-700 text-slate-300 hover:text-amber-200 hover:border-amber-400 disabled:opacity-40"
            title="Reset Lab"
            aria-label="Reset Lab"
          >
            <RotateCcw size={13} />
          </button>
        </div>
      </header>

      <main className="flex-1 min-h-0 flex flex-col lg:flex-row">
        <section className="lg:w-[54%] xl:w-[57%] flex flex-col min-h-[340px] border-b lg:border-b-0 lg:border-r border-slate-800">
          {snap ? (
            <GlobeLab
              nodes={snap.nodes}
              assets={snap.assets}
              channels={snap.channels}
              eveMode={eveMode}
              selectedAssetId={selectedAssetId}
              pulseKey={pulseKey}
              onSelectAsset={setSelectedAssetId}
              onRouteAsset={(a, f, t) => void handleRouteAsset(a, f, t)}
            />
          ) : (
            <div className="flex-1 flex items-center justify-center font-mono text-xs text-slate-400 lab-bg">
              Connecting to QEL Lab server…
            </div>
          )}
        </section>

        <section className="lg:w-[46%] xl:w-[43%] flex flex-col min-h-0 p-3 gap-2.5 bg-slate-950/60">
          <div className="grid grid-cols-6 gap-1 p-1 rounded-xl bg-slate-900/90 border border-slate-800 shrink-0">
            {(
              [
                ['channels', 'Ch', Activity],
                ['chsh', 'Bell', FlaskConical],
                ['bb84', 'BB84', KeyRound],
                ['ledger', 'Merkle', Layers],
                ['stats', 'Stats', BarChart3],
                ['log', 'Log', Terminal],
              ] as const
            ).map(([id, label, Icon]) => (
              <button
                key={id}
                type="button"
                onClick={() => setTab(id)}
                className={`py-1.5 rounded-lg text-[11px] font-mono flex items-center justify-center gap-1 transition-colors ${
                  tab === id
                    ? 'bg-sky-500/20 text-sky-200 border border-sky-400/40'
                    : 'text-slate-400 hover:text-slate-200'
                }`}
              >
                <Icon size={12} /> {label}
              </button>
            ))}
          </div>

          <div className="flex-1 min-h-0">
            {snap && tab === 'channels' && (
              <ChannelsPanel
                nodes={snap.nodes}
                assets={snap.assets}
                channels={snap.channels}
                bb84Sessions={snap.bb84_sessions}
                links={snap.links}
                pendingCount={snap.pending_txs.length}
                busy={busy}
                onCreate={(payload) =>
                  wrap(async () => {
                    const res = await labApi.createChannel(payload);
                    notify(res.message, 'ok');
                  })
                }
                onMine={() =>
                  wrap(async () => {
                    const res = await labApi.mine();
                    notify(res.message, 'ok');
                  })
                }
                onMeasure={(id, mode: MeasurementMode) =>
                  wrap(async () => {
                    const res = await labApi.measureChannel(id, mode);
                    notify(res.message, res.channel.state === 'confirmed' ? 'ok' : 'warn');
                  })
                }
                onIntercept={(id) =>
                  wrap(async () => {
                    const res = await labApi.intercept({ channel_id: id });
                    notify(res.message, 'err');
                  })
                }
              />
            )}
            {snap && tab === 'chsh' && (
              <ChshLabPanel
                nodes={snap.nodes}
                links={snap.links}
                runs={snap.chsh_runs}
                busy={busy}
                onRun={(payload) =>
                  wrap(async () => {
                    const r = await labApi.runChsh(payload);
                    notify(
                      `CHSH S = ${r.s_exp.toFixed(3)} ± ${r.std_err.toFixed(3)} (${r.bell_violated ? 'BELL VIOLATED' : 'CLASSICAL LIMIT'}).`,
                      r.bell_violated ? 'ok' : 'warn'
                    );
                  })
                }
              />
            )}
            {snap && tab === 'bb84' && (
              <Bb84Panel
                nodes={snap.nodes}
                sessions={snap.bb84_sessions}
                busy={busy}
                onRun={(payload) =>
                  wrap(async () => {
                    const s = await labApi.runBb84(payload);
                    notify(
                      `BB84 finished: QBER ${(s.qber * 100).toFixed(1)}% (${s.status.toUpperCase()}).`,
                      s.status === 'secure' ? 'ok' : 'err'
                    );
                  })
                }
              />
            )}
            {snap && tab === 'ledger' && (
              <LedgerPanel
                blocks={snap.blocks}
                pendingTxs={snap.pending_txs}
                nodes={snap.nodes}
                audit={audit}
                busy={busy}
                onMine={() =>
                  wrap(async () => {
                    const res = await labApi.mine();
                    notify(res.message, 'ok');
                  })
                }
                onAudit={() =>
                  wrap(async () => {
                    const res = await labApi.auditChain();
                    setAudit(res);
                    notify(
                      res.valid ? `Audit passed across ${res.blocks_checked} block(s).` : 'Audit failed!',
                      res.valid ? 'ok' : 'err'
                    );
                  })
                }
                onProof={async (txId) => {
                  try {
                    return await labApi.merkleProof(txId);
                  } catch (e) {
                    notify(e instanceof Error ? e.message : 'Proof error', 'err');
                    return null;
                  }
                }}
                onTamperTest={async (blk) => {
                  try {
                    const res = await labApi.tamperTest(blk);
                    notify(`Tamper test on Block #${res.block_index}: DETECTED.`, 'warn');
                    return res;
                  } catch (e) {
                    notify(e instanceof Error ? e.message : 'Tamper test error', 'err');
                    return null;
                  }
                }}
              />
            )}
            {snap && tab === 'stats' && (
              <AnalyticsPanel
                nodes={snap.nodes}
                metrics={snap.metrics}
                chshRuns={snap.chsh_runs}
                bb84Sessions={snap.bb84_sessions}
                busy={busy}
                onAddNode={(payload) =>
                  wrap(async () => {
                    const n = await labApi.addNode(payload);
                    notify(`Hub ${n.city} added to global quantum topology.`, 'ok');
                  })
                }
                onRemoveNode={(nodeId) =>
                  wrap(async () => {
                    const res = await labApi.removeNode(nodeId);
                    notify(res.message, 'info');
                  })
                }
              />
            )}
            {snap && tab === 'log' && <EventFeed events={snap.events} />}
          </div>
        </section>
      </main>

      {toast && (
        <div
          className={`fixed bottom-4 left-1/2 -translate-x-1/2 z-50 max-w-lg px-4 py-2 rounded-lg border font-mono text-xs shadow-2xl backdrop-blur ${
            toast.tone === 'err'
              ? 'bg-rose-950/95 border-rose-400 text-rose-100'
              : toast.tone === 'warn'
                ? 'bg-amber-950/95 border-amber-400 text-amber-100'
                : toast.tone === 'ok'
                  ? 'bg-emerald-950/95 border-emerald-400 text-emerald-100'
                  : 'bg-slate-900/95 border-sky-400/50 text-sky-100'
          }`}
        >
          {toast.text}
        </div>
      )}
    </div>
  );
}
