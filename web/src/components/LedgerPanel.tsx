import { useState } from 'react';
import { Check, CheckCircle2, Copy, FileKey2, Layers, Pickaxe, ShieldAlert, ShieldCheck } from 'lucide-react';
import {
  BlockRecord,
  ChainAuditResponse,
  HubNode,
  LedgerTx,
  MerkleProofResponse,
  TamperSimulationResponse,
} from '../types';

interface LedgerPanelProps {
  blocks: BlockRecord[];
  pendingTxs: LedgerTx[];
  nodes: HubNode[];
  audit: ChainAuditResponse | null;
  busy: boolean;
  onMine: () => Promise<void>;
  onAudit: () => Promise<void>;
  onProof: (txId: string) => Promise<MerkleProofResponse | null>;
  onTamperTest: (blockIndex?: number) => Promise<TamperSimulationResponse | null>;
}

export function LedgerPanel({
  blocks,
  pendingTxs,
  nodes,
  audit,
  busy,
  onMine,
  onAudit,
  onProof,
  onTamperTest,
}: LedgerPanelProps) {
  const [activeProof, setActiveProof] = useState<MerkleProofResponse | null>(null);
  const [tamperResult, setTamperResult] = useState<TamperSimulationResponse | null>(null);
  const [copiedHash, setCopiedHash] = useState<string | null>(null);
  const byId = new Map(nodes.map((n) => [n.id, n]));

  const copyText = (value: string) => {
    void navigator.clipboard?.writeText(value);
    setCopiedHash(value);
    window.setTimeout(() => setCopiedHash((prev) => (prev === value ? null : prev)), 1500);
  };

  return (
    <div className="flex flex-col gap-3 h-full overflow-y-auto lab-scroll pr-1">
      <div className="rounded-xl bg-slate-900/70 border border-slate-800 p-3 flex flex-wrap items-center justify-between gap-2">
        <div className="text-xs font-mono">
          {audit === null || audit.valid ? (
            <span className="text-emerald-300 flex items-center gap-1.5">
              <ShieldCheck size={14} /> Merkle & PoW Valid
              {audit && <span className="text-slate-400">({audit.blocks_checked} blks)</span>}
            </span>
          ) : (
            <span className="text-rose-300 flex items-center gap-1.5">
              <ShieldAlert size={14} /> {audit.errors.length} error(s)
            </span>
          )}
        </div>
        <div className="flex flex-wrap gap-1.5">
          <button
            type="button"
            disabled={busy}
            onClick={() => void onAudit()}
            className="px-2 py-1 rounded bg-slate-800 hover:bg-slate-700 border border-slate-600 text-[10px] font-mono text-slate-200 disabled:opacity-50"
          >
            Audit Chain
          </button>
          <button
            type="button"
            disabled={busy || blocks.length < 2}
            onClick={() => {
              void onTamperTest().then((res) => res && setTamperResult(res));
            }}
            className="px-2 py-1 rounded bg-amber-500/15 hover:bg-amber-500/25 border border-amber-500/40 text-[10px] font-mono text-amber-200 disabled:opacity-40"
          >
            Tamper Test
          </button>
          <button
            type="button"
            disabled={busy || pendingTxs.length === 0}
            onClick={() => void onMine()}
            className="px-2 py-1 rounded bg-indigo-500/25 hover:bg-indigo-500/35 border border-indigo-400/40 text-[10px] font-mono text-indigo-200 flex items-center gap-1 disabled:opacity-40"
          >
            <Pickaxe size={11} /> Mine ({pendingTxs.length})
          </button>
        </div>
      </div>

      {tamperResult && (
        <div className="rounded-xl bg-amber-950/20 border border-amber-500/40 p-3 text-[10px] font-mono space-y-1.5">
          <div className="flex items-center justify-between">
            <span className="text-amber-300 font-semibold uppercase">
              Tamper Simulation — Block #{tamperResult.block_index} ({tamperResult.detected ? 'DETECTED' : 'MISSED'})
            </span>
            <button type="button" onClick={() => setTamperResult(null)} className="text-slate-400 hover:text-white">
              Dismiss
            </button>
          </div>
          <p className="text-slate-300">{tamperResult.summary}</p>
          <div className="text-slate-400 truncate">orig merkle: {tamperResult.original_merkle_root}</div>
          <div className="text-rose-300 truncate">fake merkle: {tamperResult.tampered_merkle_root}</div>
        </div>
      )}

      {activeProof && (
        <div className="rounded-xl bg-sky-950/20 border border-sky-500/40 p-3 text-[10px] font-mono space-y-1.5">
          <div className="flex items-center justify-between">
            <span className="text-sky-300 font-semibold flex items-center gap-1">
              <CheckCircle2 size={12} /> Merkle Proof — Block #{activeProof.block_index} (
              {activeProof.verified ? 'VERIFIED' : 'FAILED'})
            </span>
            <button type="button" onClick={() => setActiveProof(null)} className="text-slate-400 hover:text-white">
              Close
            </button>
          </div>
          <div className="text-slate-300 truncate">leaf: {activeProof.leaf_hash}</div>
          <div className="text-slate-300 truncate">root: {activeProof.merkle_root}</div>
          {activeProof.proof.map((step, i) => (
            <div key={i} className="text-slate-400 truncate">
              step {i + 1} ({step.side}): {step.hash}
            </div>
          ))}
        </div>
      )}

      {blocks.map((blk) => (
        <div key={blk.index} className="rounded-xl bg-slate-900/65 border border-slate-800 p-3 space-y-2">
          <div className="flex items-center justify-between text-xs font-mono">
            <span className="text-sky-300 font-semibold flex items-center gap-1.5">
              <Layers size={13} /> Block #{blk.index}
              {blk.index === 1 && (
                <span className="px-1.5 py-0.5 text-[9px] uppercase rounded bg-sky-500/15 border border-sky-500/30 text-sky-200">
                  Genesis
                </span>
              )}
              {blk.pqc_quorum && blk.pqc_quorum.length > 0 && (
                <span
                  className="px-1.5 py-0.5 text-[9px] uppercase rounded bg-emerald-500/15 border border-emerald-500/35 text-emerald-300"
                  title={`WOTS+-SHA256 BFT Quorum: ${blk.pqc_quorum.map((q) => q.city).join(', ')}`}
                >
                  {blk.pqc_quorum.length} WOTS+-BFT
                </span>
              )}
            </span>
            <span className="text-[10px] text-slate-400 tabular-nums">nonce: {blk.nonce}</span>
          </div>
          <div className="text-[9.5px] font-mono text-slate-400 space-y-1">
            <button
              type="button"
              onClick={() => copyText(blk.block_hash)}
              className="w-full text-left truncate flex items-center gap-1.5 hover:text-cyan-200 transition-colors"
              title="Click to copy block hash"
            >
              {copiedHash === blk.block_hash ? (
                <Check size={10} className="text-emerald-400 shrink-0" />
              ) : (
                <Copy size={10} className="text-slate-600 shrink-0" />
              )}
              <span className="truncate">
                hash: <span className="text-slate-200">{blk.block_hash}</span>
              </span>
            </button>
            <button
              type="button"
              onClick={() => copyText(blk.merkle_root)}
              className="w-full text-left truncate flex items-center gap-1.5 hover:text-indigo-200 transition-colors"
              title="Click to copy Merkle root"
            >
              {copiedHash === blk.merkle_root ? (
                <Check size={10} className="text-emerald-400 shrink-0" />
              ) : (
                <Copy size={10} className="text-slate-600 shrink-0" />
              )}
              <span className="truncate">
                merkle: <span className="text-indigo-300">{blk.merkle_root}</span>
              </span>
            </button>
            <div className="truncate pl-4 text-slate-500">prev: {blk.previous_hash}</div>
          </div>

          {blk.transactions.length > 0 && (
            <div className="pt-1.5 border-t border-slate-800/80 space-y-1">
              {blk.transactions.map((tx) => (
                <div
                  key={tx.id}
                  className="rounded bg-slate-950/75 border border-slate-800 px-2 py-1 text-[10px] font-mono flex items-center justify-between gap-2"
                >
                  <div className="min-w-0 truncate">
                    <span className="text-slate-500 mr-1">{tx.leg === 'primary' ? 'ANIMA' : 'CORPUS'}</span>
                    <span className="text-slate-200">
                      {byId.get(tx.sender_id)?.city ?? tx.sender_id} →{' '}
                      {byId.get(tx.recipient_id)?.city ?? tx.recipient_id}
                    </span>{' '}
                    <span className={tx.amount >= 0 ? 'text-sky-300' : 'text-rose-300'}>
                      {tx.amount >= 0 ? `+${tx.amount}` : tx.amount} CHY
                    </span>
                  </div>
                  <div className="flex items-center gap-1.5 shrink-0">
                    <button
                      type="button"
                      onClick={() => void onProof(tx.id).then((res) => res && setActiveProof(res))}
                      className="text-indigo-300 hover:text-indigo-200 flex items-center gap-0.5"
                      title="Inspect Merkle inclusion proof"
                    >
                      <FileKey2 size={11} /> Proof
                    </button>
                    <span
                      className={`px-1.5 py-0.5 rounded border text-[9px] uppercase ${
                        tx.state === 'settled'
                          ? 'bg-emerald-500/20 text-emerald-300 border-emerald-500/40'
                          : tx.state === 'void'
                            ? 'bg-rose-500/20 text-rose-300 border-rose-500/40'
                            : 'bg-amber-500/20 text-amber-300 border-amber-500/40'
                      }`}
                    >
                      {tx.state}
                    </span>
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      ))}
    </div>
  );
}
