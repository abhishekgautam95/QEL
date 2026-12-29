interface QuantumCircuitSvgProps {
  thetaDeg: number;
  noiseP: number;
  showChshBasis?: boolean;
  aliceAngleLabel?: string;
  bobAngleLabel?: string;
}

/**
 * Live 2-qubit entanglement circuit diagram:
 *   q0 (Alice): |0> --[Ry(θ)]--●--[D(p)]--[R(a)]--[M]
 *   q1 (Bob):   |0> -----------⊕--[D(p)]--[R(b)]--[M]
 */
export function QuantumCircuitSvg({
  thetaDeg,
  noiseP,
  showChshBasis = false,
  aliceAngleLabel = 'a/a′',
  bobAngleLabel = 'b/b′',
}: QuantumCircuitSvgProps) {
  const noiseColor =
    noiseP >= 0.29 ? '#fb7185' : noiseP >= 0.14 ? '#fbbf24' : '#34d399';
  const noiseFill =
    noiseP >= 0.29
      ? 'rgba(244,63,94,0.16)'
      : noiseP >= 0.14
        ? 'rgba(245,158,11,0.16)'
        : 'rgba(16,185,129,0.16)';

  const width = showChshBasis ? 460 : 370;

  return (
    <svg
      viewBox={`0 0 ${width} 106`}
      className="w-full h-auto block select-none"
      role="img"
      aria-label={`Quantum circuit with Ry(${thetaDeg}°) gate and depolarizing noise p=${noiseP.toFixed(2)}`}
    >
      {/* Wires */}
      <line x1="48" y1="32" x2={width - 20} y2="32" stroke="#475569" strokeWidth="1.6" />
      <line x1="48" y1="74" x2={width - 20} y2="74" stroke="#475569" strokeWidth="1.6" />

      {/* Initial states */}
      <text x="8" y="36" fill="#38bdf8" fontSize="11" fontFamily="monospace">
        q₀ |0⟩
      </text>
      <text x="8" y="78" fill="#818cf8" fontSize="11" fontFamily="monospace">
        q₁ |0⟩
      </text>

      {/* Ry(theta) gate */}
      <rect
        x="72"
        y="16"
        width="68"
        height="32"
        rx="6"
        fill="rgba(14,165,233,0.16)"
        stroke="#38bdf8"
        strokeWidth="1.5"
      />
      <text x="106" y="36" textAnchor="middle" fill="#e0f2fe" fontSize="11" fontFamily="monospace">
        Ry({Math.round(thetaDeg)}°)
      </text>

      {/* CNOT gate */}
      <line x1="176" y1="32" x2="176" y2="85" stroke="#a5b4fc" strokeWidth="1.8" />
      <circle cx="176" cy="32" r="5" fill="#818cf8" />
      <circle cx="176" cy="74" r="11" fill="#0f172a" stroke="#a5b4fc" strokeWidth="1.8" />
      <line x1="168" y1="74" x2="184" y2="74" stroke="#a5b4fc" strokeWidth="1.6" />
      <line x1="176" y1="66" x2="176" y2="82" stroke="#a5b4fc" strokeWidth="1.6" />
      <text x="176" y="13" textAnchor="middle" fill="#94a3b8" fontSize="9" fontFamily="monospace">
        CNOT
      </text>

      {/* Depolarizing noise channels D(p) */}
      <rect
        x="216"
        y="18"
        width="62"
        height="28"
        rx="5"
        fill={noiseFill}
        stroke={noiseColor}
        strokeWidth="1.4"
        strokeDasharray="4 2"
      />
      <text x="247" y="36" textAnchor="middle" fill={noiseColor} fontSize="10" fontFamily="monospace">
        D({noiseP.toFixed(2)})
      </text>

      <rect
        x="216"
        y="60"
        width="62"
        height="28"
        rx="5"
        fill={noiseFill}
        stroke={noiseColor}
        strokeWidth="1.4"
        strokeDasharray="4 2"
      />
      <text x="247" y="78" textAnchor="middle" fill={noiseColor} fontSize="10" fontFamily="monospace">
        D({noiseP.toFixed(2)})
      </text>
      <text x="247" y="102" textAnchor="middle" fill="#64748b" fontSize="8.5" fontFamily="monospace">
        Werner fiber noise
      </text>

      {/* Optional CHSH basis rotation gates */}
      {showChshBasis && (
        <>
          <rect
            x="302"
            y="18"
            width="58"
            height="28"
            rx="5"
            fill="rgba(99,102,241,0.16)"
            stroke="#818cf8"
            strokeWidth="1.4"
          />
          <text x="331" y="36" textAnchor="middle" fill="#e0e7ff" fontSize="10" fontFamily="monospace">
            R({aliceAngleLabel})
          </text>
          <rect
            x="302"
            y="60"
            width="58"
            height="28"
            rx="5"
            fill="rgba(99,102,241,0.16)"
            stroke="#818cf8"
            strokeWidth="1.4"
          />
          <text x="331" y="78" textAnchor="middle" fill="#e0e7ff" fontSize="10" fontFamily="monospace">
            R({bobAngleLabel})
          </text>
        </>
      )}

      {/* Measurement boxes */}
      {(() => {
        const mx = showChshBasis ? 384 : 306;
        return (
          <>
            <rect x={mx} y="18" width="34" height="28" rx="4" fill="#0f172a" stroke="#94a3b8" strokeWidth="1.4" />
            <path d={`M ${mx + 8} 38 A 9 9 0 0 1 ${mx + 26} 38`} fill="none" stroke="#e2e8f0" strokeWidth="1.3" />
            <line x1={mx + 17} y1="38" x2={mx + 24} y2="25" stroke="#38bdf8" strokeWidth="1.4" />

            <rect x={mx} y="60" width="34" height="28" rx="4" fill="#0f172a" stroke="#94a3b8" strokeWidth="1.4" />
            <path d={`M ${mx + 8} 80 A 9 9 0 0 1 ${mx + 26} 80`} fill="none" stroke="#e2e8f0" strokeWidth="1.3" />
            <line x1={mx + 17} y1="80" x2={mx + 24} y2="67" stroke="#818cf8" strokeWidth="1.4" />
          </>
        );
      })()}
    </svg>
  );
}
