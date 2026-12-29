interface BlochSphereSvgProps {
  thetaDeg: number;
  noiseP: number;
}

/**
 * Reduced single-qubit Bloch sphere projection for Alice's qubit rho_A = Tr_B(rho(theta, p)).
 *
 * For |psi(theta)> = cos(theta/2)|00> + sin(theta/2)|11> under Werner visibility V = 1 - p:
 *   r_A = (0, 0, V * cos(theta))
 *   Purity Tr(rho_A^2) = (1 + |r_A|^2) / 2
 *
 * At theta=90° (exact Bell state |Phi+>), r_A sits at the origin (purity 0.50) —
 * visualizing maximal entanglement directly!
 */
export function BlochSphereSvg({ thetaDeg, noiseP }: BlochSphereSvgProps) {
  const rad = (thetaDeg * Math.PI) / 180;
  const visibility = 1 - noiseP;
  const rz = visibility * Math.cos(rad);
  const purity = (1 + rz * rz) / 2;

  const cx = 56;
  const cy = 54;
  const radius = 36;
  const tipY = cy - rz * radius;

  const vecColor = Math.abs(rz) < 0.2 ? '#a5b4fc' : rz >= 0 ? '#34d399' : '#fb7185';

  return (
    <div className="flex flex-col items-center shrink-0">
      <svg
        viewBox="0 0 112 108"
        className="w-24 h-auto block select-none"
        role="img"
        aria-label={`Reduced Bloch sphere r_z=${rz.toFixed(2)}, purity=${purity.toFixed(2)}`}
      >
        {/* Outer sphere */}
        <circle cx={cx} cy={cy} r={radius} fill="rgba(15,23,42,0.75)" stroke="#38bdf8" strokeOpacity="0.4" strokeWidth="1.2" />
        {/* Equator ellipse */}
        <ellipse cx={cx} cy={cy} rx={radius} ry={10} fill="none" stroke="#64748b" strokeWidth="0.9" strokeDasharray="3 2" />
        {/* Z axis */}
        <line x1={cx} y1={cy - radius - 4} x2={cx} y2={cy + radius + 4} stroke="#475569" strokeWidth="0.9" />
        {/* Basis labels */}
        <text x={cx} y="12" textAnchor="middle" fill="#cbd5e1" fontSize="9" fontFamily="monospace">|0⟩</text>
        <text x={cx} y="102" textAnchor="middle" fill="#cbd5e1" fontSize="9" fontFamily="monospace">|1⟩</text>
        {/* Reduced Bloch vector */}
        <line x1={cx} y1={cy} x2={cx} y2={tipY} stroke={vecColor} strokeWidth="2.4" strokeLinecap="round" />
        <circle cx={cx} cy={tipY} r={4.2} fill={vecColor} />
        <circle cx={cx} cy={cy} r={2} fill="#94a3b8" />
      </svg>
      <div className="text-[9px] font-mono text-slate-400 tabular-nums leading-tight text-center -mt-0.5">
        <div>r<sub>z</sub>={rz.toFixed(2)}</div>
        <div>Tr(ρ<sub>A</sub>²)={purity.toFixed(2)}</div>
      </div>
    </div>
  );
}
