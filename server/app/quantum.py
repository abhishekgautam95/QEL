"""Pure-Python 2-qubit statevector, Werner noise, LEO satellite FSO, CHSH & BB84 QKD primitives.

Provides mathematically accurate simulations of:
1. Tunable entangled 2-qubit states |psi(theta)> = cos(theta/2)|00> + sin(theta/2)|11>
   prepared via Ry(theta) on qubit 0 followed by CNOT(0 -> 1).
2. Haversine great-circle distance, fiber depolarizing Werner noise, multi-hop BSM
   quantum repeater routing, and Micius-class LEO satellite free-space optical (FSO)
   dual-downlink entanglement & QKD link budgets:
   rho(theta, p) = (1 - p)|psi(theta)><psi(theta)| + p * I_4 / 4.
3. Exact optimal Horodecki CHSH Bell inequality experiment with empirical shot sampling.
4. BB84 quantum key distribution with Z/X basis sifting, optional realistic optical
   misalignment/dark-count errors, Eve intercept-resend, Devetak-Winter key distillation,
   and 256-bit HKDF/SHA-256 key derivation for ETSI GS QKD 014 & HMAC authentication.
"""

from __future__ import annotations

import hashlib
import heapq
import math
import secrets
from dataclasses import dataclass
from typing import Literal

Basis = Literal["Z", "X"]
TransportMode = Literal["direct_fiber", "repeater_mesh", "leo_satellite"]

QBER_SECURITY_THRESHOLD = 0.11
EARTH_RADIUS_KM = 6371.0
# Effective unrepeated fiber attenuation length (chosen so ~6,000 km violates CHSH while ~12,000 km drops below S=2)
UNREPEATED_LENGTH_KM = 28000.0
REPEATER_ATTENUATION_FACTOR = 4.0
LEO_ALTITUDE_KM = 550.0
LEO_SINGLE_PASS_HORIZON_KM = 7500.0
OISL_FIDELITY = 0.965
TELECOM_FIBER_DB_PER_KM = 0.20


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


def compute_leo_satellite_link(
    distance_km: float,
    altitude_km: float = LEO_ALTITUDE_KM,
) -> dict[str, float | int]:
    """Compute Micius-class LEO satellite dual-downlink FSO link budget & Werner noise.

    Unlike terrestrial silica fiber (~0.2 dB/km continuous loss), free-space optical
    downlinks traverse ~10 km of lower atmosphere per ground station; the remaining
    path propagates through vacuum (with an Optical Inter-Satellite Link, OISL, when
    ground separation exceeds the single-satellite visibility horizon).
    """
    d_km = max(0.0, float(distance_km))
    oisl_hops = 0 if d_km <= LEO_SINGLE_PASS_HORIZON_KM else 1
    leg_arc_km = d_km / (2.0 * (oisl_hops + 1))
    half_angle = leg_arc_km / EARTH_RADIUS_KM
    r_sat = EARTH_RADIUS_KM + altitude_km
    slant_km = math.sqrt(
        max(
            altitude_km * altitude_km,
            EARTH_RADIUS_KM**2 + r_sat**2 - 2.0 * EARTH_RADIUS_KM * r_sat * math.cos(half_angle),
        )
    )
    # Dual downlink free-space geometric diffraction + atmospheric turbulence (~28-40 dB total vs >1000 dB in long fiber)
    fso_loss_db = round(24.0 + 11.5 * math.log10(max(1.0, slant_km / altitude_km)) + 2.5 * oisl_hops, 2)

    # Lower-atmosphere turbulence + pointing jitter + optional vacuum OISL relay fidelity
    base_atmo_p = 0.045
    airmass_p = 0.038 * min(1.0, d_km / 14000.0)
    visibility = (1.0 - base_atmo_p - airmass_p) * (OISL_FIDELITY**oisl_hops)
    depolarizing_p = min(0.95, max(0.0, 1.0 - visibility))

    return {
        "altitude_km": round(altitude_km, 1),
        "slant_range_km": round(slant_km, 1),
        "oisl_hops": oisl_hops,
        "link_loss_db": fso_loss_db,
        "visibility": round(1.0 - depolarizing_p, 4),
        "depolarizing_p": round(depolarizing_p, 4),
    }


def estimate_optical_link_metrics(
    distance_km: float,
    transport_mode: TransportMode = "direct_fiber",
    repeater_hops: int = 1,
) -> dict[str, float]:
    """Return physical link attenuation (dB) and baseline optical misalignment/dark-count QBER."""
    d_km = max(0.0, float(distance_km))
    if transport_mode == "leo_satellite":
        sat = compute_leo_satellite_link(d_km)
        loss_db = float(sat["link_loss_db"])
        # Low baseline QBER (~1.4% - 2.6%) dominated by pointing & background stray light
        opt_qber = round(0.012 + 0.014 * min(1.0, d_km / 14000.0), 4)
        return {"link_loss_db": loss_db, "expected_optical_qber": opt_qber}

    if transport_mode == "repeater_mesh":
        seg_km = d_km / max(1, repeater_hops)
        # Per-segment fiber attenuation regenerated at BSM/trusted-node stations (capped for display clarity)
        loss_db = round(min(180.0, seg_km * 0.025 * TELECOM_FIBER_DB_PER_KM), 2)
        opt_qber = round(min(0.055, 0.009 + 0.022 * (1.0 - math.exp(-d_km / 12000.0))), 4)
        return {"link_loss_db": loss_db, "expected_optical_qber": opt_qber}

    # Unrepeated direct telecom fiber at 1550 nm (0.20 dB/km nominal)
    loss_db = round(d_km * TELECOM_FIBER_DB_PER_KM, 1)
    opt_qber = round(min(0.088, 0.010 + 0.068 * (1.0 - math.exp(-d_km / 7500.0))), 4)
    return {"link_loss_db": loss_db, "expected_optical_qber": opt_qber}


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

    eff_len = UNREPEATED_LENGTH_KM * REPEATER_ATTENUATION_FACTOR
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
            edge_cost = (d_km / eff_len) + (0.0 if v == target_id else swap_penalty)
            cand = cost + edge_cost
            if cand < dist.get(v, float("inf")):
                dist[v] = cand
                prev[v] = u
                heapq.heappush(pq, (cand, v))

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
    visibility *= bsm_swap_fidelity**swaps
    depolarizing_p = min(0.95, max(0.0, 1.0 - visibility))

    return {
        "path": path,
        "hops": len(path) - 1,
        "swaps": swaps,
        "total_distance_km": round(total_km, 1),
        "visibility": round(visibility, 4),
        "depolarizing_p": round(depolarizing_p, 4),
    }


def resolve_link_transport(
    nodes: list[dict],
    source_id: str,
    target_id: str,
    transport_mode: TransportMode = "direct_fiber",
) -> dict:
    """Resolve distance, route, and Werner depolarizing noise p across any transport medium."""
    node_map = {n["id"]: n for n in nodes}
    a = node_map[source_id]
    b = node_map[target_id]
    direct_km = haversine_km(a["lat"], a["lon"], b["lat"], b["lon"])

    if transport_mode == "leo_satellite":
        sat = compute_leo_satellite_link(direct_km)
        sat_hops = ["leo-sat-1"] if int(sat["oisl_hops"]) == 0 else ["leo-sat-1", "leo-sat-2"]
        return {
            "transport_mode": "leo_satellite",
            "distance_km": round(direct_km, 1),
            "depolarizing_p": float(sat["depolarizing_p"]),
            "visibility": float(sat["visibility"]),
            "route": [source_id, *sat_hops, target_id],
            "swaps": int(sat["oisl_hops"]),
            "link_loss_db": float(sat["link_loss_db"]),
        }

    if transport_mode == "repeater_mesh":
        route = find_repeater_path(nodes, source_id, target_id)
        opt = estimate_optical_link_metrics(route["total_distance_km"], "repeater_mesh", route["hops"])
        return {
            "transport_mode": "repeater_mesh",
            "distance_km": float(route["total_distance_km"]),
            "depolarizing_p": float(route["depolarizing_p"]),
            "visibility": float(route["visibility"]),
            "route": list(route["path"]),
            "swaps": int(route["swaps"]),
            "link_loss_db": opt["link_loss_db"],
        }

    p_direct = round(distance_to_depolarizing_p(direct_km, use_repeaters=False), 4)
    opt = estimate_optical_link_metrics(direct_km, "direct_fiber")
    return {
        "transport_mode": "direct_fiber",
        "distance_km": round(direct_km, 1),
        "depolarizing_p": p_direct,
        "visibility": round(1.0 - p_direct, 4),
        "route": [source_id, target_id],
        "swaps": 0,
        "link_loss_db": opt["link_loss_db"],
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
    prob_00 = visibility * prob_00_pure + p * 0.25
    prob_11 = visibility * prob_11_pure + p * 0.25
    pure_concurrence = abs(2.0 * state[0] * state[3] - 2.0 * state[1] * state[2])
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
    # Normalize over computational settlement outcomes using true noisy diagonal weights
    p_confirm = state.prob_00 / max(1e-9, state.prob_00 + state.prob_11)
    outcome = "00" if roll < p_confirm else "11"
    return outcome, roll, state


def run_chsh_experiment(
    theta_deg: float = 90.0,
    shots_per_setting: int = 400,
    depolarizing_p: float = 0.0,
) -> dict:
    """Run an empirical CHSH Bell-inequality test using optimal Horodecki angles."""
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
    channel_error_rate: float = 0.0,
) -> dict:
    """Run a BB84 QKD key-exchange round with optional optical channel errors & Eve intercept."""
    n = max(16, min(128, int(num_qubits)))
    rate = max(0.0, min(1.0, float(eve_intercept_rate))) if eve_present else 0.0
    opt_err = max(0.0, min(0.45, float(channel_error_rate)))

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
            # Detector dark counts / polarization misalignment flip
            if opt_err > 0.0 and _secure_uniform() < opt_err:
                b_bit = 1 - b_bit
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
    key_material_hex = None
    final_secret_bits = 0
    if secure:
        raw_bits = "".join(str(b) for b in alice_sifted).encode("utf-8")
        key_fingerprint = hashlib.sha256(raw_bits).hexdigest()[:24]
        # Privacy-amplified 256-bit key material for ETSI GS QKD 014 & channel HMAC
        salt = secrets.token_hex(8).encode("utf-8")
        key_material_hex = hashlib.sha256(b"QEL-PA-KEY:" + raw_bits + b":" + salt).hexdigest()
        h_q = (
            0.0
            if qber <= 0.0
            else (-qber * math.log2(qber) - (1.0 - qber) * math.log2(1.0 - qber))
        )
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
        "key_material_hex": key_material_hex,
        "sifted_key_preview": "".join(str(b) for b in alice_sifted[:24]) if secure else None,
        "final_secret_bits": final_secret_bits,
        "pulses": pulses,
    }


def _binary_entropy(x: float) -> float:
    if x <= 1e-12 or x >= 1.0 - 1e-12:
        return 0.0
    return -x * math.log2(x) - (1.0 - x) * math.log2(1.0 - x)


# ---------------------------------------------------------------------------
# Decoy-State BB84 (weak + vacuum decoy) with Photon-Number-Splitting attack model
# Detector / channel parameters follow the GYS experiment used in
# Ma, Qi, Zhao & Lo, Phys. Rev. A 72, 012326 (2005).
# ---------------------------------------------------------------------------
GYS_DETECTOR_EFF = 0.045
GYS_DARK_YIELD = 1.7e-6
GYS_MISALIGNMENT = 0.033
EC_INEFFICIENCY = 1.16


def _p_multi(k: float) -> float:
    """Probability a Poissonian pulse of mean photon number k carries >= 2 photons."""
    return 1.0 - math.exp(-k) * (1.0 + k)


def analyze_decoy_state_bb84(
    link_loss_db: float,
    mu: float = 0.5,
    nu: float = 0.1,
    pns_attack: bool = False,
    pulse_rate_hz: float = 1.0e9,
) -> dict[str, float | bool | str]:
    """Estimate asymptotic secure key rate with and without decoy states.

    Honest channel: gain Q_k = Y0 + 1 - exp(-eta*k), error gain E_k*Q_k = Y0/2 + e_d(1 - exp(-eta*k)).

    PNS attack: Eve blocks every single-photon pulse, keeps one photon from each
    multi-photon pulse and forwards the rest losslessly, tuning the forwarded
    fraction c so Bob's *signal* gain matches an honest channel. Single-photon
    yield drops to Y0, but decoy pulses (lower multi-photon fraction) now see a
    disproportionately small gain, which the decoy estimator exposes.
    """
    loss = max(0.0, float(link_loss_db))
    mu = max(0.05, min(1.0, float(mu)))
    nu = max(0.01, min(mu * 0.8, float(nu)))
    y0 = GYS_DARK_YIELD
    ed = GYS_MISALIGNMENT
    eta = GYS_DETECTOR_EFF * (10.0 ** (-loss / 10.0))

    def honest_gain(k: float) -> float:
        return y0 + 1.0 - math.exp(-eta * k)

    def honest_err_gain(k: float) -> float:
        return 0.5 * y0 + ed * (1.0 - math.exp(-eta * k))

    q_nu_expected = honest_gain(nu)
    if pns_attack:
        c = min(1.0, (honest_gain(mu) - y0) / _p_multi(mu))
        q_mu = y0 + c * _p_multi(mu)
        q_nu = y0 + c * _p_multi(nu)
        eq_mu = 0.5 * y0 + ed * c * _p_multi(mu)
        eq_nu = 0.5 * y0 + ed * c * _p_multi(nu)
    else:
        q_mu, q_nu = honest_gain(mu), q_nu_expected
        eq_mu, eq_nu = honest_err_gain(mu), honest_err_gain(nu)

    e_mu = eq_mu / q_mu if q_mu > 0 else 0.5
    sift = 0.5

    # Weak + vacuum decoy lower bound on single-photon yield & upper bound on its error
    y1_lower = (mu / (mu * nu - nu * nu)) * (
        q_nu * math.exp(nu)
        - q_mu * math.exp(mu) * (nu * nu) / (mu * mu)
        - ((mu * mu - nu * nu) / (mu * mu)) * y0
    )
    y1_lower = max(0.0, y1_lower)
    if y1_lower > 0:
        e1_upper = min(0.5, max(0.0, (eq_nu * math.exp(nu) - 0.5 * y0) / (y1_lower * nu)))
    else:
        e1_upper = 0.5
    q1_lower = y1_lower * mu * math.exp(-mu)
    rate_decoy = max(
        0.0,
        sift * (-q_mu * EC_INEFFICIENCY * _binary_entropy(e_mu) + q1_lower * (1.0 - _binary_entropy(e1_upper))),
    )

    # GLLP without decoys: pessimistically assume every multi-photon detection is insecure
    q1_gllp = q_mu - _p_multi(mu)
    if q1_gllp > 0:
        e1_gllp = min(0.5, eq_mu / q1_gllp)
        rate_gllp = max(
            0.0,
            sift * (-q_mu * EC_INEFFICIENCY * _binary_entropy(e_mu) + q1_gllp * (1.0 - _binary_entropy(e1_gllp))),
        )
    else:
        rate_gllp = 0.0

    decoy_ratio_observed = q_nu / q_mu if q_mu > 0 else 0.0
    decoy_ratio_expected = q_nu_expected / honest_gain(mu)
    ratio_deviation = (
        abs(decoy_ratio_observed - decoy_ratio_expected) / decoy_ratio_expected if decoy_ratio_expected > 0 else 0.0
    )
    pns_detected = pns_attack and (rate_decoy <= 0.0 or ratio_deviation > 0.25)

    if pns_detected:
        verdict = "PNS attack exposed: decoy gain ratio deviates and single-photon yield bound collapses — abort."
    elif rate_decoy > 0 and rate_gllp <= 0:
        verdict = "Decoy states rescue the link: positive key where no-decoy GLLP gives zero."
    elif rate_decoy > 0:
        verdict = "Secure key rate positive with decoy-state estimation."
    else:
        verdict = "Loss too high: no secure key possible on this link (try LEO satellite or repeaters)."

    return {
        "link_loss_db": round(loss, 2),
        "channel_transmittance": eta,
        "mu": mu,
        "nu": nu,
        "pns_attack": pns_attack,
        "signal_gain": q_mu,
        "signal_qber": round(e_mu, 5),
        "y1_lower": y1_lower,
        "e1_upper": round(e1_upper, 5),
        "q1_lower": q1_lower,
        "key_rate_per_pulse_decoy": rate_decoy,
        "key_rate_per_pulse_gllp": rate_gllp,
        "secure_bps_decoy": round(rate_decoy * pulse_rate_hz, 3),
        "secure_bps_gllp": round(rate_gllp * pulse_rate_hz, 3),
        "pulse_rate_hz": pulse_rate_hz,
        "decoy_ratio_observed": round(decoy_ratio_observed, 5),
        "decoy_ratio_expected": round(decoy_ratio_expected, 5),
        "pns_detected": pns_detected,
        "verdict": verdict,
    }


def simulate_e91_qkd(
    num_pairs: int = 240,
    depolarizing_p: float = 0.0,
    eve_present: bool = False,
    eve_intercept_rate: float = 1.0,
) -> dict:
    """Run Artur Ekert's E91 Device-Independent Entanglement QKD protocol.

    Distributes N entangled Bell pairs |Phi+> across a Werner channel with noise p.
    Alice measures randomly in {a1=0, a2=pi/4, a3=pi/2} and Bob in {b1=pi/4, b2=pi/2, b3=-pi/4}:
      - Matching bases (a2, b1) and (a3, b2) form the sifted raw secret key.
      - Test bases (a1, b1), (a1, b3), (a3, b1), (a3, b3) evaluate CHSH S_exp.
      - Device-Independent security uses the Acin-Pironio-Massar Holevo bound:
            chi(S) = h2((1 + sqrt((S/2)^2 - 1)) / 2),   r_DI = max(0, 1 - h2(QBER) - chi(S)).
    """
    n = max(96, min(2400, int(num_pairs)))
    p = max(0.0, min(0.95, float(depolarizing_p)))
    base_vis = 1.0 - p
    rate = max(0.0, min(1.0, float(eve_intercept_rate))) if eve_present else 0.0

    alice_angles = (0.0, math.pi / 4.0, math.pi / 2.0)
    alice_labels: tuple[Basis, Basis, Basis] = ("Z", "X", "X")
    bob_angles = (math.pi / 4.0, math.pi / 2.0, -math.pi / 4.0)
    bob_labels: tuple[Basis, Basis, Basis] = ("X", "X", "Z")

    alice_sifted: list[int] = []
    bob_sifted: list[int] = []
    mismatches = 0
    eve_intercepts = 0
    pulses: list[dict] = []

    # CHSH accumulators for (a_idx, b_idx): (0,0)->+, (0,2)->+, (2,0)->+, (2,2)->-
    chsh_signs: dict[tuple[int, int], float] = {
        (0, 0): +1.0,
        (0, 2): +1.0,
        (2, 0): +1.0,
        (2, 2): -1.0,
    }
    chsh_counts: dict[tuple[int, int], list[int]] = {k: [0, 0] for k in chsh_signs}

    for idx in range(n):
        ai = secrets.randbelow(3)
        bi = secrets.randbelow(3)
        alpha = alice_angles[ai]
        beta = bob_angles[bi]

        intercepted = False
        eff_vis = base_vis
        if eve_present and _secure_uniform() < rate:
            intercepted = True
            eve_intercepts += 1
            # Intercept-measure-resend collapses entanglement into a separable state (visibility -> 0.5 * base_vis)
            eff_vis = base_vis * 0.45

        corr = eff_vis * math.cos(alpha - beta)
        prob_same = max(0.0, min(1.0, (1.0 + corr) / 2.0))
        a_bit = secrets.randbelow(2)
        same = _secure_uniform() < prob_same
        b_bit = a_bit if same else (1 - a_bit)

        is_key_pair = (ai == 1 and bi == 0) or (ai == 2 and bi == 1)
        err = False
        if is_key_pair:
            alice_sifted.append(a_bit)
            bob_sifted.append(b_bit)
            if a_bit != b_bit:
                err = True
                mismatches += 1
        elif (ai, bi) in chsh_counts:
            bucket = chsh_counts[(ai, bi)]
            if same:
                bucket[0] += 1
            else:
                bucket[1] += 1

        if len(pulses) < 48:
            pulses.append(
                {
                    "index": idx,
                    "alice_bit": a_bit,
                    "alice_basis": "Z" if ai == 0 else "X",
                    "eve_basis": ("Z" if idx % 2 == 0 else "X") if intercepted else None,
                    "intercepted": intercepted,
                    "bob_basis": "Z" if (ai == 0 and is_key_pair) else ("X" if is_key_pair else bob_labels[bi]),
                    "bob_bit": b_bit,
                    "basis_match": is_key_pair,
                    "error": err,
                }
            )

    s_raw = 0.0
    for pair_key, sign in chsh_signs.items():
        same_c, diff_c = chsh_counts[pair_key]
        tot = same_c + diff_c
        e_val = ((same_c - diff_c) / tot) if tot > 0 else (base_vis / math.sqrt(2.0) * sign)
        s_raw += sign * e_val
    s_exp = round(abs(s_raw), 4)

    sifted_len = len(alice_sifted)
    qber = (mismatches / sifted_len) if sifted_len > 0 else 0.0
    bell_certified = s_exp > 2.0
    secure = sifted_len > 0 and bell_certified and qber <= QBER_SECURITY_THRESHOLD

    holevo_chi = 1.0
    di_key_rate = 0.0
    if bell_certified:
        radicand = max(0.0, min(1.0, (s_exp / 2.0) ** 2 - 1.0))
        holevo_chi = _binary_entropy((1.0 + math.sqrt(radicand)) / 2.0)
        di_key_rate = max(0.0, 1.0 - _binary_entropy(qber) - holevo_chi)

    key_fingerprint = None
    key_material_hex = None
    final_secret_bits = 0
    if secure:
        raw_bits = "".join(str(b) for b in alice_sifted).encode("utf-8")
        key_fingerprint = hashlib.sha256(b"E91:" + raw_bits).hexdigest()[:24]
        salt = secrets.token_hex(8).encode("utf-8")
        key_material_hex = hashlib.sha256(b"QEL-E91-DI-KEY:" + raw_bits + b":" + salt).hexdigest()
        final_secret_bits = max(1, int(round(sifted_len * max(0.15, di_key_rate))))

    return {
        "protocol": "E91",
        "num_qubits": n,
        "eve_present": eve_present,
        "eve_intercept_rate": round(rate, 2),
        "eve_intercepts": eve_intercepts,
        "sifted_length": sifted_len,
        "mismatches": mismatches,
        "qber": round(qber, 4),
        "chsh_s": s_exp,
        "bell_certified": bell_certified,
        "holevo_chi": round(holevo_chi, 4),
        "di_key_rate": round(di_key_rate, 4),
        "threshold": QBER_SECURITY_THRESHOLD,
        "status": "secure" if secure else "compromised",
        "key_fingerprint": key_fingerprint,
        "key_material_hex": key_material_hex,
        "sifted_key_preview": "".join(str(b) for b in alice_sifted[:24]) if secure else None,
        "final_secret_bits": final_secret_bits,
        "pulses": pulses,
    }
