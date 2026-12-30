"""OpenQASM 3.0 and IBM Quantum Qiskit circuit exporters for QEL channels & Horodecki CHSH jobs.

Translates QEL's tunable 2-qubit state |psi(theta)> = CNOT(0->1)(Ry(theta) x I)|00>
and 4-setting Horodecki CHSH Bell certification angles into standards-compliant
OpenQASM 3.0 programs and executable `qiskit-ibm-runtime` Python scripts for
real superconducting or trapped-ion QPUs.
"""

from __future__ import annotations

import math


def horodecki_angles_rad(theta_deg: float) -> tuple[float, float, float, float]:
    """Return optimal Horodecki CHSH angles (a, a', b, b') in radians for |psi(theta)>."""
    clamped = max(0.0, min(180.0, float(theta_deg)))
    sin_t = math.sin(math.radians(clamped))
    a = 0.0
    ap = math.pi / 2.0
    b = math.atan(sin_t)
    bp = -b
    return a, ap, b, bp


def generate_channel_qasm3(theta_deg: float, channel_id: str | None = None) -> str:
    """Export OpenQASM 3.0 circuit preparing and measuring |psi(theta)> in Z basis."""
    clamped = max(0.0, min(180.0, float(theta_deg)))
    theta_rad = round(math.radians(clamped), 6)
    header_comment = (
        f"// QEL Channel {channel_id[:12]} — Tunable Bell State |psi({clamped:.1f} deg)>"
        if channel_id
        else f"// QEL Tunable Entangled State |psi({clamped:.1f} deg)>"
    )
    return "\n".join(
        [
            "OPENQASM 3.0;",
            'include "stdgates.inc";',
            header_comment,
            "qubit[2] q;",
            "bit[2] c;",
            "",
            f"ry({theta_rad}) q[0];",
            "cx q[0], q[1];",
            "barrier q;",
            "c[0] = measure q[0];",
            "c[1] = measure q[1];",
            "",
        ]
    )


def generate_chsh_qasm3_bundle(theta_deg: float = 90.0) -> dict[str, object]:
    """Export the 4-circuit OpenQASM 3.0 Horodecki CHSH Bell certification suite.

    To measure observable cos(phi)*Z + sin(phi)*X in the computational Z basis,
    we apply Ry(-phi) prior to Z-basis readout.
    """
    clamped = max(0.0, min(180.0, float(theta_deg)))
    theta_rad = round(math.radians(clamped), 6)
    a, ap, b, bp = horodecki_angles_rad(clamped)

    settings = [
        ("E_ab", "+", a, b),
        ("E_abp", "+", a, bp),
        ("E_apb", "+", ap, b),
        ("E_apbp", "-", ap, bp),
    ]

    circuits: list[dict[str, object]] = []
    combined_blocks: list[str] = []

    for name, sign, alpha, beta in settings:
        rot_a = round(-alpha, 6)
        rot_b = round(-beta, 6)
        lines = [
            "OPENQASM 3.0;",
            'include "stdgates.inc";',
            f"// Setting {name} (CHSH sign {sign}): Alice={math.degrees(alpha):.2f} deg, Bob={math.degrees(beta):.2f} deg",
            "qubit[2] q;",
            "bit[2] c;",
            f"ry({theta_rad}) q[0];",
            "cx q[0], q[1];",
            "barrier q;",
        ]
        if abs(rot_a) > 1e-9:
            lines.append(f"ry({rot_a}) q[0];")
        if abs(rot_b) > 1e-9:
            lines.append(f"ry({rot_b}) q[1];")
        lines.extend(
            [
                "c[0] = measure q[0];",
                "c[1] = measure q[1];",
            ]
        )
        qasm_str = "\n".join(lines) + "\n"
        circuits.append(
            {
                "name": name,
                "sign": sign,
                "alice_angle_deg": round(math.degrees(alpha), 2),
                "bob_angle_deg": round(math.degrees(beta), 2),
                "qasm3": qasm_str,
            }
        )
        combined_blocks.append(qasm_str)

    return {
        "theta_deg": round(clamped, 2),
        "tsirelson_bound": round(2.0 * math.sqrt(2.0), 4),
        "ideal_s": round(2.0 * math.sqrt(1.0 + math.sin(math.radians(clamped)) ** 2), 4),
        "combined_qasm3": "\n// --------------------------------------------------------\n\n".join(combined_blocks),
        "circuits": circuits,
        "qiskit_script": generate_chsh_qiskit_script(clamped),
    }


def generate_chsh_qiskit_script(theta_deg: float = 90.0, shots: int = 1024) -> str:
    """Generate a standalone Python Qiskit script for IBM Quantum hardware or AerSimulator."""
    clamped = max(0.0, min(180.0, float(theta_deg)))
    theta_rad = round(math.radians(clamped), 6)
    a, ap, b, bp = horodecki_angles_rad(clamped)
    return f'''"""QEL Horodecki CHSH Bell Certification Runner (Qiskit / IBM Quantum QPU).

Generated for |psi({clamped:.1f} deg)> = CNOT(0->1)(Ry({theta_rad}) x I)|00>.
Install: pip install qiskit qiskit-aer qiskit-ibm-runtime
"""

import math
from qiskit import QuantumCircuit, transpile
from qiskit_aer import AerSimulator

THETA = {theta_rad}
SHOTS = {int(shots)}
SETTINGS = [
    ("E(a, b)", +1.0, {round(a, 6)}, {round(b, 6)}),
    ("E(a, b')", +1.0, {round(a, 6)}, {round(bp, 6)}),
    ("E(a', b)", +1.0, {round(ap, 6)}, {round(b, 6)}),
    ("E(a', b')", -1.0, {round(ap, 6)}, {round(bp, 6)}),
]


def build_setting_circuit(alpha: float, beta: float) -> QuantumCircuit:
    qc = QuantumCircuit(2, 2)
    qc.ry(THETA, 0)
    qc.cx(0, 1)
    qc.barrier()
    if abs(alpha) > 1e-9:
        qc.ry(-alpha, 0)
    if abs(beta) > 1e-9:
        qc.ry(-beta, 1)
    qc.measure([0, 1], [0, 1])
    return qc


def main() -> None:
    # Replace AerSimulator() with QiskitRuntimeService().least_busy(operational=True) for real IBM QPU
    backend = AerSimulator()
    circuits = [build_setting_circuit(a_rad, b_rad) for _, _, a_rad, b_rad in SETTINGS]
    compiled = transpile(circuits, backend)
    result = backend.run(compiled, shots=SHOTS).result()

    s_val = 0.0
    for idx, (label, sign, _, _) in enumerate(SETTINGS):
        counts = result.get_counts(idx)
        same = counts.get("00", 0) + counts.get("11", 0)
        diff = counts.get("01", 0) + counts.get("10", 0)
        corr = (same - diff) / SHOTS
        s_val += sign * corr
        print(f"{{label:10s}} = {{corr:+.4f}}")

    s_abs = abs(s_val)
    verdict = "BELL VIOLATED (QUANTUM CERTIFIED)" if s_abs > 2.0 else "CLASSICAL BOUND"
    print(f"\\nCHSH S = {{s_abs:.4f}} (Tsirelson max = {{2 * math.sqrt(2):.4f}}) -> {{verdict}}")


if __name__ == "__main__":
    main()
'''
