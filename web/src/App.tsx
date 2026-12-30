import { useEffect, useRef, useState } from 'react';
import {
  Activity,
  BarChart3,
  BookOpen,
  CheckCircle2,
  ChevronDown,
  CloudRain,
  Fingerprint,
  FlaskConical,
  GitBranch,
  HelpCircle,
  KeyRound,
  Layers,
  Play,
  RotateCcw,
  ShieldAlert,
  ShieldCheck,
  Sparkles,
  Terminal,
  X,
} from 'lucide-react';
import { connectLabSocket, getActiveWorkspaceId, labApi } from './lib/api';
import { pqcGenerateKeypair, pqcSignTransferIntent } from './lib/pqc';
import { AnalyticsPanel } from './components/AnalyticsPanel';
import { Bb84Panel } from './components/Bb84Panel';
import { ChannelsPanel } from './components/ChannelsPanel';
import { ChshLabPanel } from './components/ChshLabPanel';
import { CopilotDrawer } from './components/CopilotDrawer';
import { CovenantsPanel } from './components/CovenantsPanel';
import { EventFeed } from './components/EventFeed';
import { GlobeLab } from './components/GlobeLab';
import { LedgerPanel } from './components/LedgerPanel';
import { QrcWalletModal } from './components/QrcWalletModal';
import { WhitepaperModal } from './components/WhitepaperModal';
import { ChainAuditResponse, LabSnapshot, MeasurementMode, PqcWalletKeypair } from './types';

type Tab = 'channels' | 'covenants' | 'chsh' | 'bb84' | 'ledger' | 'stats' | 'log';

export default function App() {
  const [snap, setSnap] = useState<LabSnapshot | null>(null);
  const [online, setOnline] = useState(false);
  const [tab, setTab] = useState<Tab>('channels');
  const [eveMode, setEveMode] = useState(false);
  const [qrcOpen, setQrcOpen] = useState(false);
  const [paperOpen, setPaperOpen] = useState(false);
  const [copilotOpen, setCopilotOpen] = useState(false);
  const [helpOpen, setHelpOpen] = useState(false);
  const [qrcLocked, setQrcLocked] = useState(false);
  const [pqcKeypair, setPqcKeypair] = useState<PqcWalletKeypair | null>(null);
  const [scenariosOpen, setScenariosOpen] = useState(false);
  const [selectedAssetId, setSelectedAssetId] = useState<string | null>(null);
  const [audit, setAudit] = useState<ChainAuditResponse | null>(null);
  const [busy, setBusy] = useState(false);
  const [toast, setToast] = useState<{ text: string; tone: 'ok' | 'warn' | 'err' | 'info' } | null>(null);
  const [pulseKey, setPulseKey] = useState<{ id: number; tone: 'quantum' | 'ok' | 'warn' | 'eve' } | null>(null);
  const seq = useRef(0);
  const menuRef = useRef<HTMLDivElement>(null);
  const activeWs = getActiveWorkspaceId();

  const notify = (text: string, tone: 'ok' | 'warn' | 'err' | 'info' = 'info') => setToast({ text, tone });
  const pulse = (tone: 'quantum' | 'ok' | 'warn' | 'eve') => {
    seq.current += 1;
    setPulseKey({ id: seq.current, tone });
  };

  useEffect(() => {
    if (!toast) return;
    const t = window.setTimeout(() => setToast(null), 4400);
    return () => window.clearTimeout(t);
  }, [toast]);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      const tag = (e.target as HTMLElement | null)?.tagName;
      if (tag === 'INPUT' || tag === 'SELECT' || tag === 'TEXTAREA') return;
      if (e.key === 'Escape') {
        setScenariosOpen(false);
        setQrcOpen(false);
        setPaperOpen(false);
        setHelpOpen(false);
        setSelectedAssetId(null);
      } else if (e.key === '?') setHelpOpen((v) => !v);
      else if (e.key === '1') setTab('channels');
      else if (e.key === '2') setTab('covenants');
      else if (e.key === '3') setTab('chsh');
      else if (e.key === '4') setTab('bb84');
      else if (e.key === '5') setTab('ledger');
      else if (e.key === '6') setTab('stats');
      else if (e.key === '7') setTab('log');
      else if (e.key.toLowerCase() === 'e') setEveMode((v) => !v);
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, []);

  useEffect(() => {
    if (!scenariosOpen) return;
    const onClick = (e: MouseEvent) => {
      if (menuRef.current && !menuRef.current.contains(e.target as Node)) {
        setScenariosOpen(false);
      }
    };
    window.addEventListener('mousedown', onClick);
    return () => window.removeEventListener('mousedown', onClick);
  }, [scenariosOpen]);

  useEffect(() => {
    labApi
      .snapshot()
      .then(setSnap)
      .catch(() => notify('Cannot reach QEL Control Plane on :8000.', 'err'));

    return connectLabSocket(
      (msg) => {
        setSnap(msg.snapshot);
        if (msg.type === 'intercept') pulse('eve');
        else if (msg.type === 'channel_measured') pulse(msg.state === 'confirmed' ? 'ok' : 'warn');
        else if (msg.type === 'bb84_completed') pulse(msg.status === 'secure' ? 'ok' : 'eve');
        else if (msg.type === 'chsh_completed') pulse(msg.bell_violated ? 'ok' : 'warn');
        else if (msg.type === 'channel_created' || msg.type === 'block_mined' || msg.type === 'etsi_keys_issued')
          pulse('quantum');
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

  const forkPrivateSandbox = () => {
    const id = `sbx-${Math.random().toString(36).slice(2, 8)}`;
    const url = new URL(window.location.href);
    url.searchParams.set('ws', id);
    window.location.href = url.toString();
  };

  const runScenario = async (
    kind: 'leo_pqc_settlement' | 'priya_ravi' | 'bell_transfer' | 'eve_bb84' | 'repeater_compare' | 'tamper_audit'
  ) => {
    setScenariosOpen(false);
    await wrap(async () => {
      if (kind === 'leo_pqc_settlement') {
        const kp = pqcKeypair ?? (await pqcGenerateKeypair('webcrypto-local'));
        const qkd = await labApi.runBb84({
          sender_id: 'delhi',
          recipient_id: 'san-francisco',
          num_qubits: 64,
          eve_present: false,
          eve_intercept_rate: 0,
          transport_mode: 'leo_satellite',
          realistic_optics: true,
        });
        const signed = await pqcSignTransferIntent('delhi', 'san-francisco', 55, kp);
        const res = await labApi.createChannel({
          sender_id: 'delhi',
          recipient_id: 'san-francisco',
          amount: 55,
          theta_deg: 90,
          transport_mode: 'leo_satellite',
          qkd_session_id: qkd.status === 'secure' ? qkd.session_id : null,
          auto_mine: true,
          pqc_public_key: signed.publicKey,
          pqc_message: signed.message,
          pqc_signature: signed.signature,
        });
        // Rotate WOTS+ one-time keypair after signing
        setPqcKeypair(await pqcGenerateKeypair(kp.enclaveMode, kp.credentialId));
        await labApi.measureChannel(res.channel.channel_id, 'force_00');
        setTab('channels');
        notify('Flagship Demo: LEO 550 km FSO + BB84 HMAC + WOTS+-SHA256 PQC settled Delhi → SF!', 'ok');
      } else if (kind === 'priya_ravi') {
        if (!snap?.nodes.some((n) => n.id === 'new-york')) {
          await labApi.addNode({
            city: 'New York',
            operator: 'Ravi',
            lat: 40.7128,
            lon: -74.006,
            role: 'Edge Weaver',
          });
        }
        const res = await labApi.createChannel({
          sender_id: 'delhi',
          recipient_id: 'new-york',
          amount: 10,
          theta_deg: 90,
          transport_mode: 'leo_satellite',
          auto_mine: true,
        });
        await labApi.measureChannel(res.channel.channel_id, 'force_00');
        setTab('channels');
        notify('Priya (Delhi) → Ravi (New York): 10 CHY settled over LEO Satellite FSO link!', 'ok');
      } else if (kind === 'bell_transfer') {
        const qkd = await labApi.runBb84({
          sender_id: 'delhi',
          recipient_id: 'zurich',
          num_qubits: 48,
          eve_present: false,
          eve_intercept_rate: 0,
          transport_mode: 'repeater_mesh',
          realistic_optics: true,
        });
        const res = await labApi.createChannel({
          sender_id: 'delhi',
          recipient_id: 'zurich',
          amount: 50,
          theta_deg: 90,
          qkd_session_id: qkd.status === 'secure' ? qkd.session_id : null,
          transport_mode: 'repeater_mesh',
          auto_mine: true,
        });
        await labApi.measureChannel(res.channel.channel_id, 'born');
        setTab('channels');
        notify('Scenario: BB84 OTP HMAC → Bell channel → Merkle PoW → Born collapse complete!', 'ok');
      } else if (kind === 'eve_bb84') {
        const qkd = await labApi.runBb84({
          sender_id: 'tokyo',
          recipient_id: 'san-francisco',
          num_qubits: 48,
          eve_present: true,
          eve_intercept_rate: 1.0,
          transport_mode: 'direct_fiber',
          realistic_optics: true,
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
          transport_mode: 'direct_fiber',
        });
        const sat = await labApi.runChsh({
          sender_id: 'delhi',
          recipient_id: 'san-francisco',
          theta_deg: 90,
          shots_per_setting: 600,
          use_repeaters: false,
          transport_mode: 'leo_satellite',
        });
        setTab('chsh');
        notify(
          `Delhi↔SF (12,350 km): Direct Fiber S=${d.s_exp.toFixed(2)} vs LEO Satellite S=${sat.s_exp.toFixed(2)}!`,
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
          transport_mode: 'leo_satellite',
          auto_mine: true,
        });
        setTab('channels');
        notify(`${res.message} Measure it in Channels to collapse ownership.`, 'ok');
      }
    });
  };

  const m = snap?.metrics;

  return (
    <div className="flex flex-col h-screen bg-[#050810] text-slate-100 overflow-hidden">
      <header className="shrink-0 px-4 py-2.5 border-b border-slate-800/80 bg-[#070b16]/90 backdrop-blur-xl flex flex-wrap items-center justify-between gap-2.5 relative z-30">
        <div className="flex items-center gap-3">
          <div className="w-8 h-8 rounded-lg bg-gradient-to-br from-cyan-500/20 to-indigo-500/25 border border-cyan-400/35 shadow-[0_0_20px_rgba(34,211,238,0.18)] flex items-center justify-center font-mono font-bold text-xs text-cyan-200">
            Φ+
          </div>
          <div>
            <div className="flex items-center gap-2 leading-none">
              <h1 className="text-[15px] font-semibold tracking-tight text-white">QEL Control Plane</h1>
              <span className="px-1.5 py-0.5 rounded bg-cyan-500/10 border border-cyan-400/25 font-mono text-[9.5px] font-medium text-cyan-300">
                v3.5
              </span>
            </div>
            <p className="text-[10px] font-mono text-slate-400 mt-1">
              3D Quantum Twin · E91 DI-QKD · ETSI 014 · WOTS+ PQC-BFT
            </p>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-1.5 text-[10px] font-mono">
          <span
            className={`px-2.5 py-1 rounded-full border flex items-center gap-1.5 ${
              online
                ? 'bg-emerald-500/10 border-emerald-500/30 text-emerald-300'
                : 'bg-rose-500/10 border-rose-500/30 text-rose-300'
            }`}
          >
            <span
              className={`w-1.5 h-1.5 rounded-full ${
                online ? 'bg-emerald-400 animate-pulse' : 'bg-rose-400'
              }`}
            />
            {online ? 'LIVE' : 'OFFLINE'}
          </span>
          <button
            type="button"
            onClick={forkPrivateSandbox}
            title="Fork an isolated multi-tenant sandbox workspace URL (?ws=...)"
            className="glass-pill px-2.5 py-1 rounded-full text-slate-200 hover:border-cyan-400/50 hover:text-cyan-200 flex items-center gap-1.5 transition-colors"
          >
            <GitBranch size={11} className="text-cyan-400" />
            <span>{activeWs === 'default' ? 'Fork Sandbox' : activeWs}</span>
          </button>
          {m && (
            <>
              <span className="glass-pill px-2.5 py-1 rounded-full text-slate-200 flex items-center gap-1.5 tabular-nums">
                {m.chain_valid ? (
                  <ShieldCheck size={11} className="text-emerald-400" />
                ) : (
                  <ShieldAlert size={11} className="text-rose-400" />
                )}
                <span className="text-slate-400">Blk</span> {m.chain_length}
              </span>
              {m.pqc_verified_channels > 0 && (
                <span className="hidden md:inline-flex px-2.5 py-1 rounded-full bg-emerald-500/10 border border-emerald-500/30 text-emerald-200 tabular-nums">
                  {m.pqc_verified_channels} PQC
                </span>
              )}
              {m.intercepted_channels + m.bb84_compromised > 0 && (
                <span className="hidden md:inline-flex px-2.5 py-1 rounded-full bg-rose-500/15 border border-rose-500/35 text-rose-200 tabular-nums">
                  {m.intercepted_channels + m.bb84_compromised} Eve alert
                  {m.intercepted_channels + m.bb84_compromised > 1 ? 's' : ''}
                </span>
              )}
            </>
          )}
        </div>

        <div className="flex items-center gap-1.5 relative">
          <div className="relative" ref={menuRef}>
            <button
              type="button"
              disabled={busy}
              onClick={() => setScenariosOpen((v) => !v)}
              className="px-3 py-1.5 rounded-lg bg-cyan-500/15 hover:bg-cyan-500/25 border border-cyan-400/35 text-cyan-100 text-[11px] font-medium flex items-center gap-1.5 transition-colors disabled:opacity-40"
            >
              <Play size={12} className="text-cyan-300" />
              <span className="hidden sm:inline">Scenarios</span>
              <ChevronDown size={12} className={`transition-transform ${scenariosOpen ? 'rotate-180' : ''}`} />
            </button>
            {scenariosOpen && (
              <div className="absolute right-0 mt-2 w-76 rounded-xl glass-panel border-slate-700/80 z-40 p-1.5 space-y-0.5 text-left animate-panel">
                <div className="px-2.5 py-1 text-[9.5px] font-mono uppercase tracking-wider text-slate-500">
                  Guided Enterprise & Physics Scenarios
                </div>
                {[
                  [
                    'leo_pqc_settlement',
                    'LEO Satellite + WOTS+ PQC Settlement',
                    '550 km FSO + BB84 HMAC + 67-chain PQC sig',
                    'text-purple-300',
                  ],
                  ['repeater_compare', 'Fiber vs LEO Satellite CHSH', 'Delhi ↔ SF 12,350 km Bell certification', 'text-emerald-300'],
                  ['bell_transfer', 'BSM Mesh QKD-HMAC Transfer', 'BB84 OTP → BSM Mesh → Merkle PoW', 'text-cyan-300'],
                  ['priya_ravi', 'Priya → Ravi Cross-Border', 'Delhi → New York instant escrow settlement', 'text-sky-300'],
                  ['eve_bb84', 'Eve Intercept Attack', 'Tokyo ↔ SF BB84 QBER > 11% abort', 'text-rose-300'],
                  ['tamper_audit', 'Merkle Tamper Audit', 'Forged +9999 CHY clone verification', 'text-amber-300'],
                ].map(([id, title, sub, color]) => (
                  <button
                    key={id}
                    type="button"
                    onClick={() =>
                      void runScenario(
                        id as
                          | 'leo_pqc_settlement'
                          | 'priya_ravi'
                          | 'bell_transfer'
                          | 'eve_bb84'
                          | 'repeater_compare'
                          | 'tamper_audit'
                      )
                    }
                    className="w-full text-left px-2.5 py-2 rounded-lg hover:bg-white/[0.06] transition-colors"
                  >
                    <div className={`text-[12px] font-medium ${color}`}>{title}</div>
                    <div className="text-[10px] font-mono text-slate-400 mt-0.5">{sub}</div>
                  </button>
                ))}
              </div>
            )}
          </div>
          <button
            type="button"
            onClick={() => setCopilotOpen((v) => !v)}
            title="Open QEL AI Copilot"
            className={`px-2.5 py-1.5 rounded-lg text-[11px] font-medium flex items-center gap-1.5 transition-colors border ${
              copilotOpen
                ? 'bg-purple-500/20 border-purple-400/50 text-purple-100'
                : 'glass-pill text-slate-200 hover:border-purple-400/50 hover:text-purple-200'
            }`}
          >
            <Sparkles size={12} className="text-purple-300" /> <span className="hidden md:inline">AI</span>
          </button>
          <button
            type="button"
            onClick={() => setPaperOpen(true)}
            title="Open QEL Whitepaper v2.0 Digest"
            className="glass-pill px-2.5 py-1.5 rounded-lg text-[11px] font-medium text-slate-200 hover:border-cyan-400/50 hover:text-cyan-200 flex items-center gap-1.5 transition-colors"
          >
            <BookOpen size={12} /> <span className="hidden md:inline">Paper v2</span>
          </button>
          <button
            type="button"
            onClick={() => setQrcOpen(true)}
            title="Open QRC Keystone (WebAuthn + WOTS+-SHA256 Post-Quantum Signer)"
            className={`px-2.5 py-1.5 rounded-lg border text-[11px] font-medium flex items-center gap-1.5 transition-all ${
              qrcLocked && !pqcKeypair
                ? 'bg-amber-500/20 border-amber-400/50 text-amber-200'
                : pqcKeypair
                  ? 'bg-emerald-500/15 border-emerald-400/45 text-emerald-200'
                  : 'glass-pill text-cyan-200 hover:border-cyan-400/50'
            }`}
          >
            <Fingerprint size={12} /> <span className="hidden sm:inline">{pqcKeypair ? 'PQC Armed' : 'QRC'}</span>
          </button>
          <button
            type="button"
            onClick={() => setEveMode((v) => !v)}
            title="Toggle Eve Mode (shortcut: E)"
            className={`px-2.5 py-1.5 rounded-lg border text-[11px] font-medium flex items-center gap-1.5 transition-all ${
              eveMode
                ? 'bg-rose-600 border-rose-300/80 text-white shadow-[0_0_20px_rgba(244,63,94,0.35)]'
                : 'glass-pill text-rose-300 hover:border-rose-400/50 hover:text-rose-200'
            }`}
          >
            <ShieldAlert size={12} /> <span className="hidden sm:inline">{eveMode ? 'Eve ON' : 'Eve'}</span>
          </button>
          <button
            type="button"
            onClick={() => setHelpOpen(true)}
            className="glass-pill p-1.5 rounded-lg text-slate-300 hover:text-cyan-200 hover:border-cyan-400/40 transition-colors"
            title="Keyboard shortcuts & quick guide (?)"
            aria-label="Keyboard shortcuts"
          >
            <HelpCircle size={13} />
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
                notify(`Workspace '${activeWs}' reset to genesis state.`, 'info');
              })
            }
            className="glass-pill p-1.5 rounded-lg text-slate-300 hover:text-amber-200 hover:border-amber-400/40 transition-colors disabled:opacity-40"
            title="Reset Workspace"
            aria-label="Reset Workspace"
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
              activeSwapPath={
                snap.chsh_runs.find((r) => r.transport_mode !== 'direct_fiber' && r.repeater_path.length >= 2)
                  ?.repeater_path ?? []
              }
              eveMode={eveMode}
              selectedAssetId={selectedAssetId}
              pulseKey={pulseKey}
              onSelectAsset={setSelectedAssetId}
              onRouteAsset={(a, f, t) => void handleRouteAsset(a, f, t)}
            />
          ) : (
            <div className="flex-1 flex items-center justify-center font-mono text-xs text-slate-400 lab-bg">
              Connecting to QEL Control Plane…
            </div>
          )}
        </section>

        <section className="lg:w-[46%] xl:w-[43%] flex flex-col min-h-0 p-3.5 gap-3 bg-[#060a14]/90">
          <div className="grid grid-cols-7 gap-1 p-1 rounded-xl glass-panel shrink-0">
            {(
              [
                ['channels', 'Ch', Activity, m?.superposed_channels ?? 0, '1'],
                ['covenants', 'Cov', CloudRain, m?.superposed_covenants ?? 0, '2'],
                ['chsh', 'Bell', FlaskConical, 0, '3'],
                ['bb84', 'QKD', KeyRound, m?.etsi_available_keys ?? 0, '4'],
                ['ledger', 'Merkle', Layers, m?.pending_txs ?? 0, '5'],
                ['stats', 'Stats', BarChart3, 0, '6'],
                ['log', 'Log', Terminal, 0, '7'],
              ] as const
            ).map(([id, label, Icon, badge, shortcut]) => (
              <button
                key={id}
                type="button"
                title={`${label} (shortcut: ${shortcut})`}
                onClick={() => setTab(id)}
                className={`relative py-1.5 rounded-lg text-[11px] font-medium flex items-center justify-center gap-1 transition-all ${
                  tab === id
                    ? 'bg-cyan-500/15 text-cyan-100 border border-cyan-400/35 shadow-[inset_0_1px_0_rgba(255,255,255,0.06)]'
                    : 'text-slate-400 hover:text-slate-200 hover:bg-white/[0.04] border border-transparent'
                }`}
              >
                <Icon size={12} className={tab === id ? 'text-cyan-300' : ''} />
                <span>{label}</span>
                {badge > 0 && (
                  <span className="px-1 min-w-[14px] h-[14px] rounded-full bg-amber-500/25 text-amber-200 text-[9px] font-mono flex items-center justify-center">
                    {badge}
                  </span>
                )}
              </button>
            ))}
          </div>

          <div key={tab} className="flex-1 min-h-0 animate-panel">
            {snap && tab === 'channels' && (
              <ChannelsPanel
                nodes={snap.nodes}
                assets={snap.assets}
                channels={snap.channels}
                bb84Sessions={snap.bb84_sessions}
                links={snap.links}
                pendingCount={snap.pending_txs.length}
                pqcReady={Boolean(pqcKeypair)}
                busy={busy}
                onCreate={(payload) =>
                  wrap(async () => {
                    if (qrcLocked && !pqcKeypair) {
                      setQrcOpen(true);
                      notify('QRC Keystone locked — mint a WOTS+-SHA256 PQC key to authorize transfers.', 'warn');
                      return;
                    }
                    let pqcFields: {
                      pqc_public_key?: string;
                      pqc_message?: string;
                      pqc_signature?: string[];
                    } = {};
                    if (pqcKeypair) {
                      const signed = await pqcSignTransferIntent(
                        payload.sender_id,
                        payload.recipient_id,
                        payload.amount,
                        pqcKeypair
                      );
                      pqcFields = {
                        pqc_public_key: signed.publicKey,
                        pqc_message: signed.message,
                        pqc_signature: signed.signature,
                      };
                      // Strict Winternitz one-time signature hygiene: rotate key immediately
                      setPqcKeypair(
                        await pqcGenerateKeypair(pqcKeypair.enclaveMode, pqcKeypair.credentialId)
                      );
                    }
                    const res = await labApi.createChannel({ ...payload, ...pqcFields });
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
            {snap && tab === 'covenants' && (
              <CovenantsPanel
                nodes={snap.nodes}
                covenants={snap.covenants}
                busy={busy}
                onCreate={(payload) =>
                  wrap(async () => {
                    const cov = await labApi.createCovenant(payload);
                    notify(`Covenant '${cov.title}' woven & escrowed into superposition.`, 'ok');
                  })
                }
                onResolve={(id, rainfallMm) =>
                  wrap(async () => {
                    const cov = await labApi.resolveCovenant(id, rainfallMm);
                    notify(cov.outcome ?? `Covenant resolved: ${cov.state}`, cov.state === 'payout' ? 'ok' : 'info');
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
                onNotify={notify}
                onRun={(payload) =>
                  wrap(async () => {
                    const s = await labApi.runBb84(payload);
                    notify(
                      `BB84 (${s.transport_mode.replace('_', ' ')}): QBER ${(s.qber * 100).toFixed(1)}% (${s.status.toUpperCase()}).`,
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
                tokenomics={snap.tokenomics}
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
          className={`fixed top-16 left-1/2 -translate-x-1/2 z-50 max-w-lg px-3.5 py-2 rounded-xl border text-xs font-medium shadow-2xl backdrop-blur-xl flex items-center gap-2 animate-toast ${
            toast.tone === 'err'
              ? 'bg-rose-950/90 border-rose-400/60 text-rose-100'
              : toast.tone === 'warn'
                ? 'bg-amber-950/90 border-amber-400/60 text-amber-100'
                : toast.tone === 'ok'
                  ? 'bg-emerald-950/90 border-emerald-400/60 text-emerald-100'
                  : 'glass-panel border-cyan-400/40 text-cyan-100'
          }`}
        >
          {toast.tone === 'err' ? (
            <ShieldAlert size={14} className="shrink-0 text-rose-300" />
          ) : toast.tone === 'ok' ? (
            <CheckCircle2 size={14} className="shrink-0 text-emerald-300" />
          ) : (
            <Activity size={14} className="shrink-0 text-cyan-300" />
          )}
          <span className="leading-snug">{toast.text}</span>
          <button
            type="button"
            onClick={() => setToast(null)}
            className="ml-1 text-slate-400 hover:text-white shrink-0"
            aria-label="Dismiss notification"
          >
            <X size={13} />
          </button>
        </div>
      )}
      <QrcWalletModal
        open={qrcOpen}
        locked={qrcLocked}
        keypair={pqcKeypair}
        onClose={() => setQrcOpen(false)}
        onToggleLock={(next) => {
          setQrcLocked(next);
          if (next) setPqcKeypair(null);
        }}
        onUnlock={(kp) => {
          setPqcKeypair(kp);
          notify(
            `Keystone armed (${kp.enclaveMode}): WOTS+-SHA256 PQC key ready for next transfer.`,
            'ok'
          );
        }}
      />
      <WhitepaperModal open={paperOpen} onClose={() => setPaperOpen(false)} />
      <CopilotDrawer
        open={copilotOpen}
        onClose={() => setCopilotOpen(false)}
        onAction={(action) => {
          if (action === 'tab_ledger') {
            setTab('ledger');
            return;
          }
          if (action === 'benchmark_corridors') {
            setTab('chsh');
            void labApi.corridorBenchmark(6, 100).then((b) => {
              const best = b.summary.leo_satellite;
              notify(
                `Benchmark complete: LEO ${(best.mean_certified_fraction * 100).toFixed(0)}% Bell-certified (${b.rows.length} rows).`,
                'ok'
              );
            });
            return;
          }
          if (action === 'decoy_delhi_tokyo') {
            setTab('bb84');
            void labApi
              .decoyAnalysis({
                sender_id: 'delhi',
                recipient_id: 'tokyo',
                transport_mode: 'repeater_mesh',
                pns_attack: false,
              })
              .then((r) => notify(`Decoy Delhi↔Tokyo: ${r.secure_bps_decoy.toFixed(1)} bps (GLLP ${r.secure_bps_gllp.toFixed(1)} bps).`, 'ok'));
            return;
          }
          if (action === 'hybrid_delhi_zurich') {
            setTab('bb84');
            void labApi
              .etsiHybridKey('delhi', 'zurich', 'leo_satellite')
              .then((r) => notify(`Hybrid CatKDF key derived (${r.key_ID.slice(0, 8)}…).`, 'ok'));
          }
        }}
      />

      {helpOpen && (
        <div className="fixed inset-0 z-50 bg-black/70 backdrop-blur-sm flex items-center justify-center p-4">
          <div className="glass-panel rounded-2xl w-full max-w-md border border-cyan-500/25 p-5 space-y-4 animate-panel">
            <div className="flex items-center justify-between">
              <h2 className="text-sm font-semibold text-white flex items-center gap-2">
                <HelpCircle size={16} className="text-cyan-300" /> Keyboard Shortcuts & Quick Tour
              </h2>
              <button
                type="button"
                onClick={() => setHelpOpen(false)}
                className="p-1 rounded-lg text-slate-400 hover:text-white hover:bg-white/5"
                aria-label="Close shortcuts"
              >
                <X size={15} />
              </button>
            </div>
            <div className="grid grid-cols-2 gap-1.5 text-[11px] font-mono">
              {[
                ['1 – 7', 'Switch workbench tabs'],
                ['E', 'Toggle Eve Mode'],
                ['?', 'Toggle this help dialog'],
                ['Esc', 'Close modals / deselect'],
              ].map(([k, desc]) => (
                <div
                  key={k}
                  className="rounded-lg bg-[#050810] border border-slate-800 px-2.5 py-2 flex items-center justify-between gap-2 col-span-2"
                >
                  <span className="text-slate-300">{desc}</span>
                  <kbd className="px-2 py-0.5 rounded bg-slate-800 border border-slate-600 text-cyan-200 text-[10px]">
                    {k}
                  </kbd>
                </div>
              ))}
            </div>
            <p className="text-[10.5px] font-mono text-slate-400 leading-relaxed">
              Tip: Open <strong>QRC</strong> to mint a live <strong>WOTS+-SHA256</strong> post-quantum key, or click <strong>Fork Sandbox</strong> to spin up an isolated shareable workspace URL!
            </p>
          </div>
        </div>
      )}
    </div>
  );
}
