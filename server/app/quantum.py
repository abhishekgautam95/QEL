"""Pure-Python 2-qubit statevector, Werner noise, CHSH Bell test & BB84 QKD primitives.

Provides mathematically accurate educational simulations of:
1. Tunable entangled 2-qubit states |psi(theta)> = cos(theta/2)|00> + sin(theta/2)|11>
   prepared via Ry(theta) on qubit 0 followed by CNOT(0 -> 1).
2. Haversine great-circle distance and fiber depolarizing Werner noise:
   rho(theta, p) = (1 - p)|psi(theta)><psi(theta)| + p * I_4 / 4.
3. Exact optimal Horodecki CHSH Bell inequality experiment with empirical shot sampling.
4. BB84 quantum key distribution with Z/X basis sifting, optional Eve intercept-resend,
   and QBER evaluation against the 11% Shor-Preskill security threshold.
"""

from __future__ import annotations

import hashlib
import math
import secrets
from dataclasses import dataclass
from typing import Literal

Basis = Literal["Z", "X"]
QBER_SECURITY_THRESHOLD = 0.11
EARTH_RADIUS_KM = 6371.0
# Effective unrepeated fiber attenuation length (chosen so ~6,000 km violates CHSH while ~12,000 km drops below S=2)
UNREPEATED_LENGTH_KM = 28000.0
REPEATER_ATTENUATION_FACTOR = 4.0


def _secure_uniform() -> float:
    return secrets.randbelow(10_000_000) / 10_000_000.0


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Compute great-circle distance between two lat/lon coordinates in kilometers."""
    p1 = math.radians(lat1)
    p2 = math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2.0) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2.0) ** 2
    return 2.0 * EARTH_RADIUS_KM * math.asin(min(1.0, math.sqrt(a)))


def distance_to_depolarizing_p(distance_km: float, use_repeaters: bool = False) -> float:
    """Map link distance to Werner depolarizing noise probability p in [0, 0.95]."""
    eff_len = UNREPEATED_LENGTH_KM * (REPEATER_ATTENUATION_FACTOR if use_repeaters else 1.0)
    p = 1.0 - math.exp(-max(0.0, distance_km) / eff_len)
    return min(0.95, max(0.0, p))


def find_repeater_path(
    nodes: list[dict],
    source_id: str,
    target_id: str,
    bsm_swap_fidelity: float = 0.985,
) -> dict:
    """Compute highest-visibility multi-hop entanglement swapping route via Dijkstra.

    Single-hop direct links use unrepeated attenuation (L=28,000 km).
    Multi-hop paths through intermediate Bell-state measurement (BSM) swap stations
    use regenerated hop length (L=112,000 km) multiplied by BSM swap fidelity per swap.
    """
    node_map = {n["id"]: n for n in nodes}
    if source_id not in node_map or target_id not in node_map or source_id == target_id:
        return {
            "path": [source_id, target_id],
            "hops": 1,
            "swaps": 0,
            "total_distance_km": 0.0,
            "visibility": 1.0,
            "depolarizing_p": 0.0,
        }

    # Maximize visibility <=> minimize -log(edge_visibility)
    import heapq

    eff_len = UNREPEATED_LENGTH_KM * REPEATER_ATTENUATION_FACTOR
    # Edge cost = hop distance / eff_len + (-log(bsm_swap_fidelity)) when entering next node
    swap_penalty = -math.log(max(0.5, min(1.0, bsm_swap_fidelity)))
    dist: dict[str, float] = {source_id: 0.0}
    prev: dict[str, str | None] = {source_id: None}
    pq: list[tuple[float, str]] = [(0.0, source_id)]

    while pq:
        cost, u = heapq.heappop(pq)
        if u == target_id:
            break
        if cost > dist.get(u, float("inf")):
            continue
        nu = node_map[u]
        for v, nv in node_map.items():
            if v == u:
                continue
            d_km = haversine_km(nu["lat"], nu["lon"], nv["lat"], nv["lon"])
            # Discourage absurdly long hops via swap penalty only for intermediate stops
            edge_cost = (d_km / eff_len) + (0.0 if v == target_id else swap_penalty)
            cand = cost + edge_cost
            if cand < dist.get(v, float("inf")):
                dist[v] = cand
                prev[v] = u
                heapq.heappush(pq, (cand, v))

    # Reconstruct path
    path: list[str] = []
    cur: str | None = target_id
    while cur is not None:
        path.append(cur)
        cur = prev.get(cur)
    path.reverse()

    if len(path) < 2:
        path = [source_id, target_id]

    total_km = 0.0
    visibility = 1.0
    for i in range(len(path) - 1):
        a = node_map[path[i]]
        b = node_map[path[i + 1]]
        hop_km = haversine_km(a["lat"], a["lon"], b["lat"], b["lon"])
        total_km += hop_km
        visibility *= math.exp(-hop_km / eff_len)

    swaps = max(0, len(path) - 2)
    visibility *= bsm_swap_fidelity ** swaps
    depolarizing_p = min(0.95, max(0.0, 1.0 - visibility))

    return {
        "path": path,
        "hops": len(path) - 1,
        "swaps": swaps,
        "total_distance_km": round(total_km, 1),
        "visibility": round(visibility, 4),
        "depolarizing_p": round(depolarizing_p, 4),
    }


def _apply_single_qubit_gate_q0(
    state: list[complex],
    m00: complex,
    m01: complex,
    m10: complex,
    m11: complex,
) -> list[complex]:
    a00, a01, a10, a11 = state
    return [
        m00 * a00 + m01 * a10,
        m00 * a01 + m01 * a11,
        m10 * a00 + m11 * a10,
        m10 * a01 + m11 * a11,
    ]


def _apply_cnot_0_to_1(state: list[complex]) -> list[complex]:
    return [state[0], state[1], state[3], state[2]]


@dataclass(frozen=True)
class EntangledState:
    theta_deg: float
    alpha_00: float
    alpha_01: float
    alpha_10: float
    alpha_11: float
    prob_00: float
    prob_11: float
    concurrence: float
    chsh_s: float
    bell_violated: bool

    def as_dict(self) -> dict[str, float | bool]:
        return {
            "theta_deg": round(self.theta_deg, 2),
            "alpha_00": round(self.alpha_00, 5),
            "alpha_01": round(self.alpha_01, 5),
            "alpha_10": round(self.alpha_10, 5),
            "alpha_11": round(self.alpha_11, 5),
            "prob_00": round(self.prob_00, 5),
            "prob_11": round(self.prob_11, 5),
            "concurrence": round(self.concurrence, 4),
            "chsh_s": round(self.chsh_s, 4),
            "bell_violated": self.bell_violated,
        }


def prepare_entangled_state(theta_deg: float, depolarizing_p: float = 0.0) -> EntangledState:
    """Prepare |psi(theta)> = CNOT(0->1)(Ry(theta) x I)|00> under optional Werner noise p."""
    clamped = max(0.0, min(180.0, float(theta_deg)))
    p = max(0.0, min(0.95, float(depolarizing_p)))
    visibility = 1.0 - p
    half = math.radians(clamped) / 2.0

    state: list[complex] = [1.0 + 0.0j, 0.0j, 0.0j, 0.0j]
    c = math.cos(half)
    s = math.sin(half)
    state = _apply_single_qubit_gate_q0(state, c, -s, s, c)
    state = _apply_cnot_0_to_1(state)

    prob_00_pure = abs(state[0]) ** 2
    prob_11_pure = abs(state[3]) ** 2
    # Werner state diagonal probabilities mix pure state with maximally mixed I_4 / 4
    prob_00 = visibility * prob_00_pure + p * 0.25
    prob_11 = visibility * prob_11_pure + p * 0.25
    pure_concurrence = abs(2.0 * state[0] * state[3] - 2.0 * state[1] * state[2])
    # Optimal Horodecki CHSH value for Werner-damped pure state: V * 2 * sqrt(1 + C^2)
    chsh_s = visibility * 2.0 * math.sqrt(1.0 + pure_concurrence * pure_concurrence)
    eff_concurrence = max(0.0, (visibility * (1.0 + 2.0 * pure_concurrence) - 1.0) / 2.0)

    return EntangledState(
        theta_deg=clamped,
        alpha_00=state[0].real,
        alpha_01=state[1].real,
        alpha_10=state[2].real,
        alpha_11=state[3].real,
        prob_00=prob_00,
        prob_11=prob_11,
        concurrence=eff_concurrence,
        chsh_s=chsh_s,
        bell_violated=chsh_s > 2.0001,
    )


def measure_entangled_state(
    theta_deg: float,
    mode: Literal["born", "force_00", "force_11"] = "born",
    depolarizing_p: float = 0.0,
) -> tuple[str, float | None, EntangledState]:
    """Perform projective measurement in the computational basis {|00>, |11>}."""
    state = prepare_entangled_state(theta_deg, depolarizing_p=depolarizing_p)
    if mode == "force_00":
        return "00", None, state
    if mode == "force_11":
        return "11", None, state
    roll = round(_secure_uniform(), 5)
    # Normalize over settled vs voided subspace probability
    p_confirm = state.prob_00 / max(1e-9, state.prob_00 + state.prob_11)
    outcome = "00" if roll < p_confirm else "11"
    return outcome, roll, state


def run_chsh_experiment(
    theta_deg: float = 90.0,
    shots_per_setting: int = 400,
    depolarizing_p: float = 0.0,
) -> dict:
    """Run an empirical CHSH Bell-inequality test using optimal Horodecki angles.

    For |psi(theta)> = cos(theta/2)|00> + sin(theta/2)|11> with Werner visibility V = 1 - p:
        E_noisy(a, b) = V * (cos(a)*cos(b) + sin(theta)*sin(a)*sin(b))
    Optimal angles:
        a = 0, a' = pi/2
        b = atan(sin(theta)), b' = -atan(sin(theta))
    CHSH statistic:
        S = |E(a, b) + E(a, b') + E(a', b) - E(a', b')|
    """
    clamped_theta = max(0.0, min(180.0, float(theta_deg)))
    shots = max(50, min(5000, int(shots_per_setting)))
    p = max(0.0, min(0.95, float(depolarizing_p)))
    visibility = 1.0 - p

    sin_t = math.sin(math.radians(clamped_theta))
    a_rad = 0.0
    ap_rad = math.pi / 2.0
    b_rad = math.atan(sin_t)
    bp_rad = -b_rad

    settings = [
        ("E(a, b)", a_rad, b_rad, +1.0),
        ("E(a, b')", a_rad, bp_rad, +1.0),
        ("E(a', b)", ap_rad, b_rad, +1.0),
        ("E(a', b')", ap_rad, bp_rad, -1.0),
    ]

    correlations: list[dict] = []
    s_theory_raw = 0.0
    s_exp_raw = 0.0
    var_s = 0.0

    for label, alpha, beta, sign in settings:
        e_pure = math.cos(alpha) * math.cos(beta) + sin_t * math.sin(alpha) * math.sin(beta)
        e_theory = visibility * e_pure
        prob_same = max(0.0, min(1.0, (1.0 + e_theory) / 2.0))

        same_count = 0
        for _ in range(shots):
            if _secure_uniform() < prob_same:
                same_count += 1
        diff_count = shots - same_count
        e_exp = (same_count - diff_count) / shots
        se_e = math.sqrt(max(0.0, 1.0 - e_exp * e_exp) / shots)

        s_theory_raw += sign * e_theory
        s_exp_raw += sign * e_exp
        var_s += se_e * se_e

        correlations.append(
            {
                "label": label,
                "alice_angle_deg": round(math.degrees(alpha), 1),
                "bob_angle_deg": round(math.degrees(beta), 1),
                "sign": "+" if sign > 0 else "-",
                "e_theory": round(e_theory, 4),
                "e_exp": round(e_exp, 4),
                "std_err": round(se_e, 4),
                "same_count": same_count,
                "diff_count": diff_count,
            }
        )

    s_theory = abs(s_theory_raw)
    s_exp = abs(s_exp_raw)
    std_err_s = math.sqrt(var_s)
    sigma_above_classical = (s_exp - 2.0) / std_err_s if std_err_s > 0 else 0.0

    return {
        "theta_deg": round(clamped_theta, 2),
        "shots_per_setting": shots,
        "depolarizing_p": round(p, 4),
        "visibility": round(visibility, 4),
        "alice_angles_deg": [round(math.degrees(a_rad), 1), round(math.degrees(ap_rad), 1)],
        "bob_angles_deg": [round(math.degrees(b_rad), 1), round(math.degrees(bp_rad), 1)],
        "s_theory": round(s_theory, 4),
        "s_exp": round(s_exp, 4),
        "std_err": round(std_err_s, 4),
        "classical_bound": 2.0,
        "tsirelson_bound": round(2.0 * math.sqrt(2.0), 4),
        "bell_violated": s_exp > 2.0,
        "sigma_margin": round(sigma_above_classical, 2),
        "correlations": correlations,
    }


def simulate_bb84(
    num_qubits: int = 32,
    eve_present: bool = False,
    eve_intercept_rate: float = 1.0,
) -> dict:
    """Run a realistic BB84 QKD key-exchange round with optional Eve intercept-resend."""
    n = max(16, min(64, int(num_qubits)))
    rate = max(0.0, min(1.0, float(eve_intercept_rate))) if eve_present else 0.0

    bases: tuple[Basis, Basis] = ("Z", "X")
    pulses: list[dict] = []
    alice_sifted: list[int] = []
    bob_sifted: list[int] = []
    mismatches = 0
    eve_intercepts = 0

    for idx in range(n):
        a_bit = secrets.randbelow(2)
        a_basis: Basis = bases[secrets.randbelow(2)]
        b_basis: Basis = bases[secrets.randbelow(2)]

        transmitted_bit = a_bit
        transmitted_basis = a_basis
        e_basis: Basis | None = None
        intercepted = False

        if eve_present and _secure_uniform() < rate:
            intercepted = True
            eve_intercepts += 1
            e_basis = bases[secrets.randbelow(2)]
            if e_basis != a_basis:
                transmitted_bit = secrets.randbelow(2)
                transmitted_basis = e_basis

        if b_basis == transmitted_basis:
            b_bit = transmitted_bit
        else:
            b_bit = secrets.randbelow(2)

        matched = a_basis == b_basis
        error = False
        if matched:
            alice_sifted.append(a_bit)
            bob_sifted.append(b_bit)
            if a_bit != b_bit:
                error = True
                mismatches += 1

        pulses.append(
            {
                "index": idx,
                "alice_bit": a_bit,
                "alice_basis": a_basis,
                "eve_basis": e_basis,
                "intercepted": intercepted,
                "bob_basis": b_basis,
                "bob_bit": b_bit,
                "basis_match": matched,
                "error": error,
            }
        )

    sifted_len = len(alice_sifted)
    qber = (mismatches / sifted_len) if sifted_len > 0 else 0.0
    secure = sifted_len > 0 and qber <= QBER_SECURITY_THRESHOLD
    key_fingerprint = None
    final_secret_bits = 0
    if secure:
        raw_bits = "".join(str(b) for b in alice_sifted).encode("utf-8")
        key_fingerprint = hashlib.sha256(raw_bits).hexdigest()[:24]
        # Binary entropy h(QBER) estimates information leaked to Eve / error correction cost
        h_q = (
            0.0
            if qber <= 0.0
            else (-qber * math.log2(qber) - (1.0 - qber) * math.log2(1.0 - qber))
        )
        # Remaining secret key length after parity check & privacy amplification (Devetak-Winter bound)
        check_bits = max(2, sifted_len // 4)
        usable = max(0, sifted_len - check_bits)
        final_secret_bits = max(0, int(round(usable * max(0.0, 1.0 - 2.0 * h_q))))

    return {
        "num_qubits": n,
        "eve_present": eve_present,
        "eve_intercept_rate": round(rate, 2),
        "eve_intercepts": eve_intercepts,
        "sifted_length": sifted_len,
        "mismatches": mismatches,
        "qber": round(qber, 4),
        "threshold": QBER_SECURITY_THRESHOLD,
        "status": "secure" if secure else "compromised",
        "key_fingerprint": key_fingerprint,
        "sifted_key_preview": "".join(str(b) for b in alice_sifted[:24]) if secure else None,
        "final_secret_bits": final_secret_bits,
        "pulses": pulses,
    }
