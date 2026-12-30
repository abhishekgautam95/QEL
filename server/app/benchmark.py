"""Monte-Carlo corridor benchmark across fiber, repeater mesh and LEO satellite transports.

For every hub pair and transport medium it repeats a finite-shot CHSH experiment
`trials` times, reporting mean/std of S and the fraction of runs that certify
entanglement (S > 2), plus the asymptotic decoy-state BB84 secure key rate.
Pure computation: nothing is written to the ledger.
"""

from __future__ import annotations

import math
import statistics

from .quantum import (
    analyze_decoy_state_bb84,
    estimate_optical_link_metrics,
    resolve_link_transport,
    run_chsh_experiment,
)

TRANSPORTS = ("direct_fiber", "repeater_mesh", "leo_satellite")


def run_corridor_benchmark(nodes: list[dict], trials: int = 12, shots_per_setting: int = 200) -> dict:
    trials = max(3, min(50, int(trials)))
    shots = max(50, min(1000, int(shots_per_setting)))
    city = {n["id"]: n["city"] for n in nodes}
    rows: list[dict] = []

    for i in range(len(nodes)):
        for j in range(i + 1, len(nodes)):
            a, b = nodes[i]["id"], nodes[j]["id"]
            for mode in TRANSPORTS:
                link = resolve_link_transport(nodes, a, b, mode)
                p = float(link["depolarizing_p"])
                s_vals = [
                    float(run_chsh_experiment(90.0, shots, p)["s_exp"]) for _ in range(trials)
                ]
                mean_s = statistics.fmean(s_vals)
                std_s = statistics.pstdev(s_vals) if len(s_vals) > 1 else 0.0
                hops = max(1, len(link["route"]) - 1)
                opt = estimate_optical_link_metrics(link["distance_km"], mode, hops)
                decoy = analyze_decoy_state_bb84(opt["link_loss_db"])
                rows.append(
                    {
                        "corridor": f"{city.get(a, a)} ↔ {city.get(b, b)}",
                        "transport_mode": mode,
                        "distance_km": float(link["distance_km"]),
                        "depolarizing_p": round(p, 4),
                        "link_loss_db": float(opt["link_loss_db"]),
                        "mean_s": round(mean_s, 4),
                        "std_s": round(std_s, 4),
                        "certified_fraction": round(sum(1 for s in s_vals if s > 2.0) / len(s_vals), 3),
                        "decoy_secure_bps": float(decoy["secure_bps_decoy"]),
                    }
                )

    def best_mode(corridor: str) -> str:
        cands = [r for r in rows if r["corridor"] == corridor]
        return max(cands, key=lambda r: (r["certified_fraction"], r["decoy_secure_bps"], r["mean_s"]))["transport_mode"]

    corridors = sorted({r["corridor"] for r in rows})
    summary = {
        mode: {
            "mean_certified_fraction": round(
                statistics.fmean(r["certified_fraction"] for r in rows if r["transport_mode"] == mode), 3
            ),
            "corridors_with_positive_key": sum(
                1 for r in rows if r["transport_mode"] == mode and r["decoy_secure_bps"] > 0
            ),
        }
        for mode in TRANSPORTS
    }
    return {
        "trials": trials,
        "shots_per_setting": shots,
        "classical_bound": 2.0,
        "tsirelson_bound": round(2.0 * math.sqrt(2.0), 4),
        "rows": rows,
        "recommended": {c: best_mode(c) for c in corridors},
        "summary": summary,
    }
