from __future__ import annotations

import math
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app import main as server_main
from app.crypto import (
    compute_merkle_root,
    generate_merkle_proof,
    pqc_keygen,
    pqc_sign,
    pqc_verify,
    verify_merkle_proof,
)
from app.db import LabDB
from app.engine import LabError, QELLabEngine
from app.quantum import (
    compute_leo_satellite_link,
    distance_to_depolarizing_p,
    find_repeater_path,
    haversine_km,
    prepare_entangled_state,
    run_chsh_experiment,
    simulate_bb84,
)


def test_statevector_bell_and_separable_limits() -> None:
    sep = prepare_entangled_state(0.0)
    assert math.isclose(sep.prob_00, 1.0, abs_tol=1e-6)
    assert math.isclose(sep.concurrence, 0.0, abs_tol=1e-6)
    assert math.isclose(sep.chsh_s, 2.0, abs_tol=1e-4)
    assert sep.bell_violated is False

    bell = prepare_entangled_state(90.0)
    assert math.isclose(bell.prob_00, 0.5, abs_tol=1e-6)
    assert math.isclose(bell.prob_11, 0.5, abs_tol=1e-6)
    assert math.isclose(bell.concurrence, 1.0, abs_tol=1e-4)
    assert math.isclose(bell.chsh_s, 2.0 * math.sqrt(2.0), abs_tol=1e-3)
    assert bell.bell_violated is True


def test_bb84_detects_eavesdropper_in_high_sample() -> None:
    clean = simulate_bb84(num_qubits=64, eve_present=False)
    assert clean["qber"] == 0.0
    assert clean["status"] == "secure"
    assert clean["key_fingerprint"] is not None
    assert clean["final_secret_bits"] > 0

    # Average QBER over multiple trials with Eve should clearly exceed 11%
    qbers = [simulate_bb84(num_qubits=64, eve_present=True, eve_intercept_rate=1.0)["qber"] for _ in range(12)]
    avg_qber = sum(qbers) / len(qbers)
    assert avg_qber > 0.15


def test_merkle_tree_proof_and_tamper_resistance() -> None:
    leaves = ["a" * 64, "b" * 64, "c" * 64]
    root = compute_merkle_root(leaves)
    for i, leaf in enumerate(leaves):
        proof = generate_merkle_proof(leaves, i)
        assert verify_merkle_proof(leaf, proof, root) is True
        assert verify_merkle_proof("f" * 64, proof, root) is False


@pytest.fixture()
def lab(tmp_path: Path) -> QELLabEngine:
    db = LabDB(tmp_path / "lab.db")
    eng = QELLabEngine(db=db, pow_difficulty=2)
    yield eng
    db.close()


def test_channel_lifecycle_merkle_proof_and_tamper_audit(lab: QELLabEngine) -> None:
    ch, blk = lab.create_channel(
        sender_id="delhi",
        recipient_id="zurich",
        amount=150.0,
        theta_deg=60.0,
        asset_id="genesis-key",
        auto_mine=True,
    )
    assert blk is not None
    assert blk.index == 2
    assert blk.block_hash.startswith("00")
    assert len(blk.transactions) == 2

    proof = lab.get_merkle_proof(blk.transactions[0].id)
    assert proof.verified is True
    assert proof.merkle_root == blk.merkle_root

    measured = lab.measure_channel(ch.channel_id, mode="force_00")
    assert measured.state == "confirmed"
    assert measured.measurement_outcome == "00"

    snap = lab.snapshot()
    nodes = {n.id: n for n in snap.nodes}
    assert nodes["delhi"].balance == pytest.approx(850.0 + snap.tokenomics.woven_rewards_chy)
    assert nodes["zurich"].balance == pytest.approx(1150.0)
    assert snap.tokenomics.woven_rewards_chy > 0
    assert snap.tokenomics.current_reward_chy < snap.tokenomics.base_reward_chy
    asset = next(a for a in snap.assets if a.id == "genesis-key")
    assert asset.owner_node_id == "zurich"
    assert asset.status == "anchored"

    assert lab.audit_chain().valid is True

    tamper = lab.simulate_tamper(block_index=2)
    assert tamper.detected is True
    assert tamper.original_merkle_root != tamper.tampered_merkle_root
    # Live DB stays valid after non-destructive tamper simulation
    assert lab.audit_chain().valid is True


def test_intercept_and_double_measure_guard(lab: QELLabEngine) -> None:
    ch, _ = lab.create_channel("tokyo", "san-francisco", 50.0, theta_deg=90.0, asset_id="data-packet", auto_mine=False)
    msg, intercepted = lab.intercept(channel_id=ch.channel_id)
    assert "EVE DETECTED" in msg
    assert intercepted is not None
    assert intercepted.state == "intercepted"

    with pytest.raises(LabError) as exc:
        lab.measure_channel(ch.channel_id, mode="born")
    assert exc.value.status_code == 409

    asset = next(a for a in lab.snapshot().assets if a.id == "data-packet")
    assert asset.owner_node_id == "tokyo"
    assert asset.status == "anchored"


def test_api_and_websocket_roundtrip(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    test_db = LabDB(tmp_path / "api.db")
    test_engine = QELLabEngine(db=test_db, pow_difficulty=2)
    monkeypatch.setattr(server_main, "db", test_db)
    monkeypatch.setattr(server_main, "engine", test_engine)

    try:
        with TestClient(server_main.app) as client:
            assert client.get("/api/health").status_code == 200
            with client.websocket_connect("/ws") as ws:
                assert ws.receive_json()["type"] == "snapshot"

                bb84 = client.post(
                    "/api/bb84",
                    json={"sender_id": "delhi", "recipient_id": "zurich", "num_qubits": 32, "eve_present": False},
                )
                assert bb84.status_code == 201
                assert bb84.json()["status"] == "secure"
                assert ws.receive_json()["type"] == "bb84_completed"

                ch = client.post(
                    "/api/channels",
                    json={
                        "sender_id": "delhi",
                        "recipient_id": "zurich",
                        "amount": 30,
                        "theta_deg": 90,
                        "qkd_session_id": bb84.json()["session_id"],
                        "auto_mine": True,
                    },
                )
                assert ch.status_code == 201
                channel_id = ch.json()["channel"]["channel_id"]
                assert ws.receive_json()["type"] == "channel_created"

                m = client.post("/api/channels/measure", json={"channel_id": channel_id, "mode": "force_00"})
                assert m.status_code == 200
                assert ws.receive_json()["type"] == "channel_measured"

                audit = client.get("/api/chain/audit")
                assert audit.status_code == 200
                assert audit.json()["valid"] is True

                reset = client.post("/api/reset")
                assert reset.status_code == 200
                assert reset.json()["metrics"]["chain_length"] == 1
    finally:
        test_db.close()


def test_chsh_distance_noise_and_repeaters(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    dist_short = haversine_km(28.6139, 77.2090, 47.3769, 8.5417)  # Delhi - Zurich ~6150 km
    dist_long = haversine_km(28.6139, 77.2090, 37.7749, -122.4194)  # Delhi - SF ~12350 km
    assert 5500 < dist_short < 6800
    assert 11500 < dist_long < 13000

    p_direct = distance_to_depolarizing_p(dist_long, use_repeaters=False)
    p_rep = distance_to_depolarizing_p(dist_long, use_repeaters=True)
    assert p_rep < p_direct

    chsh_ideal = run_chsh_experiment(theta_deg=90.0, shots_per_setting=2500, depolarizing_p=0.0)
    assert math.isclose(chsh_ideal["s_theory"], 2.0 * math.sqrt(2.0), abs_tol=1e-3)
    assert chsh_ideal["bell_violated"] is True
    assert chsh_ideal["s_exp"] > 2.5

    chsh_noisy = run_chsh_experiment(theta_deg=90.0, shots_per_setting=1000, depolarizing_p=0.45)
    assert chsh_noisy["s_theory"] < 2.0
    assert chsh_noisy["bell_violated"] is False

    test_db = LabDB(tmp_path / "chsh_api.db")
    test_engine = QELLabEngine(db=test_db, pow_difficulty=2)
    monkeypatch.setattr(server_main, "db", test_db)
    monkeypatch.setattr(server_main, "engine", test_engine)
    try:
        with TestClient(server_main.app) as client:
            links = client.get("/api/network/links")
            assert links.status_code == 200
            assert len(links.json()) == 6  # C(4,2) hub pairs

            run_direct = client.post(
                "/api/chsh",
                json={
                    "sender_id": "delhi",
                    "recipient_id": "san-francisco",
                    "theta_deg": 90,
                    "shots_per_setting": 500,
                    "use_repeaters": False,
                },
            )
            assert run_direct.status_code == 201
            assert run_direct.json()["s_theory"] < 2.0

            run_rep = client.post(
                "/api/chsh",
                json={
                    "sender_id": "delhi",
                    "recipient_id": "san-francisco",
                    "theta_deg": 90,
                    "shots_per_setting": 500,
                    "use_repeaters": True,
                },
            )
            assert run_rep.status_code == 201
            assert run_rep.json()["s_theory"] > 2.0
            assert run_rep.json()["depolarizing_p"] < run_direct.json()["depolarizing_p"]
    finally:
        test_db.close()


def test_dynamic_hub_topology(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    test_db = LabDB(tmp_path / "topo.db")
    test_engine = QELLabEngine(db=test_db, pow_difficulty=2)
    monkeypatch.setattr(server_main, "db", test_db)
    monkeypatch.setattr(server_main, "engine", test_engine)
    try:
        with TestClient(server_main.app) as client:
            created = client.post(
                "/api/nodes",
                json={"city": "Singapore", "operator": "Mei", "lat": 1.3521, "lon": 103.8198, "role": "Subsea Hub"},
            )
            assert created.status_code == 201
            assert created.json()["id"] == "singapore"

            links = client.get("/api/network/links").json()
            assert len(links) == 10  # C(5,2)

            # Duplicate rejected
            dup = client.post(
                "/api/nodes",
                json={"city": "Singapore", "operator": "Mei", "lat": 1.3521, "lon": 103.8198},
            )
            assert dup.status_code == 409

            # Core hub protected
            core_del = client.delete("/api/nodes/delhi")
            assert core_del.status_code == 400

            # Custom hub removable when unused
            ok_del = client.delete("/api/nodes/singapore")
            assert ok_del.status_code == 200
            assert len(client.get("/api/network/links").json()) == 6
    finally:
        test_db.close()


def test_repeater_pathfinding_and_export_endpoint(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    sample_nodes = [
        {"id": "delhi", "lat": 28.6139, "lon": 77.2090},
        {"id": "zurich", "lat": 47.3769, "lon": 8.5417},
        {"id": "san-francisco", "lat": 37.7749, "lon": -122.4194},
        {"id": "tokyo", "lat": 35.6762, "lon": 139.6503},
    ]
    route = find_repeater_path(sample_nodes, "delhi", "san-francisco")
    assert route["path"][0] == "delhi"
    assert route["path"][-1] == "san-francisco"
    assert 0.0 < route["depolarizing_p"] < 0.35

    test_db = LabDB(tmp_path / "export.db")
    test_engine = QELLabEngine(db=test_db, pow_difficulty=2)
    monkeypatch.setattr(server_main, "db", test_db)
    monkeypatch.setattr(server_main, "engine", test_engine)
    try:
        with TestClient(server_main.app) as client:
            r = client.get("/api/export")
            assert r.status_code == 200
            assert "attachment" in r.headers.get("content-disposition", "")
            data = r.json()
            assert data["schema"] == "qel-lab-report/v1"
            assert data["audit"]["valid"] is True
            assert len(data["snapshot"]["nodes"]) == 4

            chsh_csv = client.get("/api/export/chsh.csv")
            assert chsh_csv.status_code == 200
            assert "text/csv" in chsh_csv.headers["content-type"]
            assert "s_exp" in chsh_csv.text

            bb84_csv = client.get("/api/export/bb84.csv")
            assert bb84_csv.status_code == 200
            assert "text/csv" in bb84_csv.headers["content-type"]
            assert "final_secret_bits" in bb84_csv.text
    finally:
        test_db.close()


def test_quantum_covenant_crop_insurance_lifecycle(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    test_db = LabDB(tmp_path / "cov.db")
    test_engine = QELLabEngine(db=test_db, pow_difficulty=2)
    monkeypatch.setattr(server_main, "db", test_db)
    monkeypatch.setattr(server_main, "engine", test_engine)
    try:
        with TestClient(server_main.app) as client:
            snap = client.get("/api/snapshot").json()
            assert len(snap["covenants"]) == 1
            seeded = snap["covenants"][0]
            assert seeded["covenant_id"] == "anjali-monsoon-insurance"
            assert seeded["state"] == "superposed"

            # Drought (< 150 mm) -> PAYOUT
            res = client.post(
                "/api/covenants/resolve",
                json={"covenant_id": seeded["covenant_id"], "observed_rainfall_mm": 82.0},
            )
            assert res.status_code == 200
            assert res.json()["state"] == "payout"

            # Double-resolve blocked
            dup = client.post(
                "/api/covenants/resolve",
                json={"covenant_id": seeded["covenant_id"], "observed_rainfall_mm": 220.0},
            )
            assert dup.status_code == 409

            # New covenant resolving to PREMIUM_RETAINED (>= threshold)
            created = client.post(
                "/api/covenants",
                json={
                    "title": "Rabi Drought Cover",
                    "beneficiary_label": "Kiran",
                    "beneficiary_node_id": "tokyo",
                    "underwriter_node_id": "san-francisco",
                    "premium_chy": 20,
                    "payout_chy": 90,
                    "threshold_value": 100,
                },
            )
            assert created.status_code == 201
            retained = client.post(
                "/api/covenants/resolve",
                json={"covenant_id": created.json()["covenant_id"], "observed_rainfall_mm": 160.0},
            )
            assert retained.status_code == 200
            assert retained.json()["state"] == "premium_retained"
    finally:
        test_db.close()


def test_pqc_wots_sha256_signatures_and_channel_verification(lab: QELLabEngine) -> None:
    kp = pqc_keygen()
    msg = "QEL-TRANSFER:delhi:zurich:75.0000:nonce-1"
    sig = pqc_sign(msg, kp["secret_seed"], kp["pub_seed"])
    assert len(sig) == 67
    assert pqc_verify(msg, sig, kp["public_key"]) is True
    assert pqc_verify("QEL-TRANSFER:delhi:zurich:9999.0000:nonce-1", sig, kp["public_key"]) is False

    ch, _ = lab.create_channel(
        sender_id="delhi",
        recipient_id="zurich",
        amount=75.0,
        theta_deg=90.0,
        pqc_public_key=kp["public_key"],
        pqc_message=msg,
        pqc_signature=sig,
        auto_mine=False,
    )
    assert ch.pqc_sig_verified is True
    assert ch.pqc_public_key == kp["public_key"]

    with pytest.raises(LabError) as exc:
        lab.create_channel(
            sender_id="delhi",
            recipient_id="zurich",
            amount=80.0,
            theta_deg=90.0,
            pqc_public_key=kp["public_key"],
            pqc_message=msg,  # signed for 75.0, not 80.0
            pqc_signature=sig,
        )
    assert exc.value.status_code == 401


def test_escrow_prevents_double_spend_and_releases_on_collapse(lab: QELLabEngine) -> None:
    # Tokyo starts with 1000.0 CHY and 0.0 locked
    ch1, _ = lab.create_channel("tokyo", "san-francisco", 700.0, theta_deg=90.0, auto_mine=False)
    nodes = {n.id: n for n in lab.snapshot().nodes}
    assert nodes["tokyo"].locked_balance == pytest.approx(700.0)

    # Second 400.0 CHY superposed channel must fail (only 300.0 available)
    with pytest.raises(LabError) as exc:
        lab.create_channel("tokyo", "san-francisco", 400.0, theta_deg=90.0, auto_mine=False)
    assert "insufficient available balance" in exc.value.message

    # Voiding releases escrow cleanly
    lab.measure_channel(ch1.channel_id, mode="force_11")
    nodes_after = {n.id: n for n in lab.snapshot().nodes}
    assert nodes_after["tokyo"].locked_balance == pytest.approx(0.0)
    assert nodes_after["tokyo"].balance == pytest.approx(1000.0)


def test_leo_satellite_fso_and_one_time_bb84_hmac(lab: QELLabEngine) -> None:
    sat = compute_leo_satellite_link(12350.0)
    assert float(sat["depolarizing_p"]) < 0.15

    chsh_sat = lab.run_chsh(
        sender_id="delhi",
        recipient_id="san-francisco",
        theta_deg=90.0,
        shots_per_setting=600,
        transport_mode="leo_satellite",
    )
    assert chsh_sat.transport_mode == "leo_satellite"
    assert chsh_sat.s_theory > 2.4
    assert chsh_sat.bell_violated is True

    qkd = lab.run_bb84(
        sender_id="delhi",
        recipient_id="san-francisco",
        num_qubits=48,
        eve_present=False,
        transport_mode="leo_satellite",
        realistic_optics=True,
    )
    assert qkd.status == "secure"
    assert qkd.link_loss_db > 0

    # Wrong hub pair rejected
    with pytest.raises(LabError):
        lab.create_channel(
            sender_id="tokyo",
            recipient_id="zurich",
            amount=10.0,
            qkd_session_id=qkd.session_id,
            auto_mine=False,
        )

    # Matching hub pair consumes key and attaches HMAC
    ch, _ = lab.create_channel(
        sender_id="delhi",
        recipient_id="san-francisco",
        amount=25.0,
        transport_mode="leo_satellite",
        qkd_session_id=qkd.session_id,
        auto_mine=False,
    )
    assert ch.qkd_auth_tag is not None
    assert len(ch.qkd_auth_tag) == 32
    assert ch.depolarizing_p == pytest.approx(float(sat["depolarizing_p"]), abs=1e-3)

    # Reusing consumed one-time QKD key rejected with 409
    with pytest.raises(LabError) as replay_exc:
        lab.create_channel(
            sender_id="delhi",
            recipient_id="san-francisco",
            amount=15.0,
            qkd_session_id=qkd.session_id,
            auto_mine=False,
        )
    assert replay_exc.value.status_code == 409


def test_etsi_qkd_014_and_multi_workspace_isolation(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    test_db = LabDB(tmp_path / "etsi_default.db")
    test_engine = QELLabEngine(db=test_db, pow_difficulty=2, workspace_id="default")
    monkeypatch.setattr(server_main, "db", test_db)
    monkeypatch.setattr(server_main, "engine", test_engine)
    monkeypatch.setattr(server_main, "_workspaces", {})

    try:
        with TestClient(server_main.app) as client:
            st = client.get("/api/v1/keys/sae-zurich/status?master_sae_id=sae-delhi")
            assert st.status_code == 200
            assert st.json()["key_size"] == 256

            enc = client.post(
                "/api/v1/keys/sae-zurich/enc_keys?master_sae_id=sae-delhi",
                json={"number": 2, "size": 256, "transport_mode": "leo_satellite"},
            )
            assert enc.status_code == 200
            keys = enc.json()["keys"]
            assert len(keys) == 2

            dec = client.post(
                "/api/v1/keys/sae-delhi/dec_keys?slave_sae_id=sae-zurich",
                json={"key_IDs": [{"key_ID": keys[0]["key_ID"]}]},
            )
            assert dec.status_code == 200
            assert dec.json()["keys"][0]["key"] == keys[0]["key"]

            # Unauthorized third-party SAE rejected with 403
            unauth = client.post(
                "/api/v1/keys/sae-delhi/dec_keys?slave_sae_id=sae-tokyo",
                json={"key_IDs": [{"key_ID": keys[0]["key_ID"]}]},
            )
            assert unauth.status_code == 403

            # Isolated sandbox workspace does not pollute default workspace
            ws_headers = {"X-QEL-Workspace": "sandbox-alpha"}
            add_res = client.post(
                "/api/nodes",
                headers=ws_headers,
                json={"city": "London", "operator": "Arthur", "lat": 51.5, "lon": -0.12},
            )
            assert add_res.status_code == 201
            snap_ws = client.get("/api/snapshot", headers=ws_headers).json()
            snap_def = client.get("/api/snapshot").json()
            assert snap_ws["workspace_id"] == "sandbox-alpha"
            assert len(snap_ws["nodes"]) == 5
            assert len(snap_def["nodes"]) == 4
    finally:
        test_db.close()
        for ws_eng in list(server_main._workspaces.values()):
            ws_eng.db.close()


def test_openqasm3_and_ciso_compliance_endpoints(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    test_db = LabDB(tmp_path / "qasm_comp.db")
    test_engine = QELLabEngine(db=test_db, pow_difficulty=2, workspace_id="default")
    monkeypatch.setattr(server_main, "db", test_db)
    monkeypatch.setattr(server_main, "engine", test_engine)

    try:
        with TestClient(server_main.app) as client:
            qasm = client.get("/api/qasm/chsh?theta_deg=90")
            assert qasm.status_code == 200
            bundle = qasm.json()
            assert len(bundle["circuits"]) == 4
            assert "OPENQASM 3.0;" in bundle["combined_qasm3"]
            assert "QuantumCircuit" in bundle["qiskit_script"]

            rep_before = client.get("/api/compliance/report").json()
            assert 50 <= rep_before["readiness_score"] <= 100
            assert len(rep_before["corridors"]) == 6

            md = client.get("/api/export/compliance.md")
            assert md.status_code == 200
            assert "Quantum-Readiness" in md.text
    finally:
        test_db.close()


def test_python_sdk_end_to_end(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    import sys

    repo_root = Path(__file__).resolve().parents[2]
    if str(repo_root) not in sys.path:
        sys.path.insert(0, str(repo_root))
    from sdk.qel_sdk import QELClient

    test_db = LabDB(tmp_path / "sdk_default.db")
    test_engine = QELLabEngine(db=test_db, pow_difficulty=2, workspace_id="default")
    monkeypatch.setattr(server_main, "db", test_db)
    monkeypatch.setattr(server_main, "engine", test_engine)
    monkeypatch.setattr(server_main, "_workspaces", {})

    try:
        with TestClient(server_main.app) as raw_client:
            sdk_client = QELClient(workspace="sdk-pilot-1", http_client=raw_client)

            keys = sdk_client.etsi_enc_keys("sae-delhi", "sae-zurich", number=1)
            assert len(keys["keys"]) == 1

            settled = sdk_client.transfer_pqc("delhi", "san-francisco", amount=60.0, transport_mode="leo_satellite")
            assert settled["channel"]["state"] == "confirmed"
            assert settled["channel"]["pqc_sig_verified"] is True
            assert settled["channel"]["qkd_auth_tag"] is not None

            qasm = sdk_client.export_chsh_qasm(90.0)
            assert qasm["ideal_s"] == pytest.approx(2.8284, abs=1e-3)

            audit = sdk_client.compliance_report()
            assert audit["workspace_id"] == "sdk-pilot-1"
            assert audit["readiness_score"] >= 85
            assert audit["readiness_tier"] == "TIER-1 QUANTUM-READY"
    finally:
        test_db.close()
        for ws_eng in list(server_main._workspaces.values()):
            ws_eng.db.close()


def test_e91_device_independent_qkd_and_holevo_bound(lab: QELLabEngine) -> None:
    # Over 550 km LEO satellite, Delhi <-> SF (12,350 km) violates Bell S > 2 and distills DI key
    s_leo = lab.run_e91(
        sender_id="delhi",
        recipient_id="san-francisco",
        num_pairs=1200,
        eve_present=False,
        transport_mode="leo_satellite",
    )
    assert s_leo.protocol == "E91"
    assert s_leo.status == "secure"
    assert s_leo.chsh_s is not None and s_leo.chsh_s > 2.0
    assert s_leo.holevo_chi is not None and s_leo.holevo_chi < 0.75
    assert s_leo.final_secret_bits > 0

    # With Eve intercepting entangled pairs, CHSH S collapses below 2.0 -> compromised
    s_eve = lab.run_e91(
        sender_id="delhi",
        recipient_id="san-francisco",
        num_pairs=300,
        eve_present=True,
        eve_intercept_rate=1.0,
        transport_mode="leo_satellite",
    )
    assert s_eve.status == "compromised"
    assert s_eve.chsh_s is not None and s_eve.chsh_s < 2.0


def test_pqc_bft_quorum_block_attestations_and_audit(lab: QELLabEngine) -> None:
    _, blk = lab.create_channel("delhi", "zurich", amount=35.0, theta_deg=90.0, auto_mine=True)
    assert blk is not None
    assert len(blk.pqc_quorum) >= 3
    assert lab.audit_chain().valid is True

    # Corrupt one validator's WOTS+ public key in SQLite and verify audit_chain detects it
    import json

    row = lab.db.conn.execute("SELECT pqc_quorum_json FROM blocks WHERE idx = ?", (blk.index,)).fetchone()
    quorum = json.loads(row["pqc_quorum_json"])
    quorum[0]["public_key"] = "00" * 16 + ":" + "f" * 64
    lab.db.conn.execute(
        "UPDATE blocks SET pqc_quorum_json = ? WHERE idx = ?",
        (json.dumps(quorum), blk.index),
    )
    lab.db.conn.commit()

    audit_after = lab.audit_chain()
    assert audit_after.valid is False
    assert any("WOTS+-BFT validator signature invalid" in e for e in audit_after.errors)


def test_pqc_signed_weather_oracle_endpoint(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from sdk.qel_sdk import QELClient

    test_db = LabDB(tmp_path / "oracle.db")
    test_engine = QELLabEngine(db=test_db, pow_difficulty=2, workspace_id="default")
    monkeypatch.setattr(server_main, "db", test_db)
    monkeypatch.setattr(server_main, "engine", test_engine)

    try:
        with TestClient(server_main.app) as raw_client:
            sdk_client = QELClient(http_client=raw_client)
            oracle = sdk_client.weather_oracle("delhi", live=False)
            assert oracle["node_id"] == "delhi"
            assert oracle["pqc_verified"] is True
            assert oracle["pqc_algorithm"] == "WOTS+-SHA256"
            assert oracle["rainfall_30d_mm"] > 0
    finally:
        test_db.close()


def test_decoy_state_bb84_pns_detection_and_endpoint(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    test_db = LabDB(tmp_path / "decoy.db")
    test_engine = QELLabEngine(db=test_db, pow_difficulty=2, workspace_id="default")
    monkeypatch.setattr(server_main, "db", test_db)
    monkeypatch.setattr(server_main, "engine", test_engine)

    try:
        with TestClient(server_main.app) as client:
            honest = client.post(
                "/api/qkd/decoy-analysis",
                json={
                    "sender_id": "delhi",
                    "recipient_id": "tokyo",
                    "transport_mode": "repeater_mesh",
                    "mu": 0.5,
                    "nu": 0.1,
                    "pns_attack": False,
                },
            )
            assert honest.status_code == 200
            h = honest.json()
            assert h["pns_detected"] is False
            assert h["secure_bps_decoy"] > 0
            assert h["secure_bps_gllp"] == 0.0

            attack = client.post(
                "/api/qkd/decoy-analysis",
                json={
                    "sender_id": "delhi",
                    "recipient_id": "tokyo",
                    "transport_mode": "repeater_mesh",
                    "mu": 0.5,
                    "nu": 0.1,
                    "pns_attack": True,
                },
            )
            assert attack.status_code == 200
            a = attack.json()
            assert a["pns_detected"] is True
            assert a["key_rate_per_pulse_decoy"] == 0.0
    finally:
        test_db.close()


def test_etsi_hybrid_key_and_corridor_benchmark_endpoints(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    test_db = LabDB(tmp_path / "hybrid.db")
    test_engine = QELLabEngine(db=test_db, pow_difficulty=2, workspace_id="default")
    monkeypatch.setattr(server_main, "db", test_db)
    monkeypatch.setattr(server_main, "engine", test_engine)

    try:
        with TestClient(server_main.app) as client:
            # Simulated placeholder PQC secret
            r_sim = client.post(
                "/api/v1/keys/sae-zurich/hybrid_key?master_sae_id=sae-delhi",
                json={"transport_mode": "leo_satellite"},
            )
            assert r_sim.status_code == 200
            sim = r_sim.json()
            assert sim["pqc_component_source"] == "simulated-placeholder"
            assert len(sim["hybrid_key"]) == 44  # base64(32 bytes)

            # Client-supplied PQC KEM shared secret
            pqc_hex = "ab" * 32
            r_cli = client.post(
                "/api/v1/keys/sae-zurich/hybrid_key?master_sae_id=sae-delhi",
                json={"transport_mode": "leo_satellite", "pqc_shared_secret_hex": pqc_hex},
            )
            assert r_cli.status_code == 200
            cli = r_cli.json()
            assert cli["pqc_component_source"] == "client-supplied"
            assert cli["key_ID"] != sim["key_ID"]

            # Corridor benchmark (fast settings for unit test)
            r_bench = client.get("/api/benchmark/corridors?trials=3&shots_per_setting=50")
            assert r_bench.status_code == 200
            bench = r_bench.json()
            assert bench["trials"] == 3
            assert bench["classical_bound"] == 2.0
            assert len(bench["rows"]) > 0
            assert set(bench["summary"].keys()) == {"direct_fiber", "repeater_mesh", "leo_satellite"}

            # Python SDK wrappers for the same three endpoints
            from sdk.qel_sdk import QELClient

            sdk = QELClient(http_client=client)
            sdk_decoy = sdk.decoy_analysis("delhi", "tokyo", transport_mode="repeater_mesh", pns_attack=True)
            assert sdk_decoy["pns_detected"] is True
            sdk_hyb = sdk.etsi_hybrid_key("sae-delhi", "sae-zurich", pqc_shared_secret_hex="cd" * 32)
            assert sdk_hyb["pqc_component_source"] == "client-supplied"
            sdk_bench = sdk.corridor_benchmark(trials=3, shots_per_setting=50)
            assert sdk_bench["trials"] == 3
    finally:
        test_db.close()


def test_ai_copilot_local_fallback_endpoint(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    test_db = LabDB(tmp_path / "ai.db")
    test_engine = QELLabEngine(db=test_db, pow_difficulty=2, workspace_id="default")
    monkeypatch.setattr(server_main, "db", test_db)
    monkeypatch.setattr(server_main, "engine", test_engine)
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)

    try:
        with TestClient(server_main.app) as client:
            r1 = client.post(
                "/api/ai/copilot",
                json={"question": "Which corridor rescues decoy-state BB84?"},
            )
            assert r1.status_code == 200
            d1 = r1.json()
            assert d1["provider"] == "local-analyzer"
            assert "Delhi" in d1["answer"] and "Tokyo" in d1["answer"]
            assert any(a["action"] == "decoy_delhi_tokyo" for a in d1["suggested_actions"])

            r2 = client.post(
                "/api/ai/copilot",
                json={"question": "Summarize my CISO compliance score and gaps"},
            )
            assert r2.status_code == 200
            d2 = r2.json()
            assert "/100" in d2["answer"]

            # Clean triage + SDK parity
            from sdk.qel_sdk import QELClient

            sdk = QELClient(http_client=client)
            t_clean = sdk.triage()
            assert t_clean["status"] == "healthy"
            c_sdk = sdk.copilot("Explain hybrid CatKDF keys")
            assert c_sdk["provider"] == "local-analyzer"

            # Inject an Eve-compromised BB84 session -> triage escalates to alert
            test_engine.run_bb84(
                sender_id="delhi",
                recipient_id="tokyo",
                num_qubits=64,
                eve_present=True,
                eve_intercept_rate=1.0,
                transport_mode="leo_satellite",
            )
            t_alert = client.get("/api/ai/triage")
            assert t_alert.status_code == 200
            ta = t_alert.json()
            assert ta["status"] == "alert"
            assert any(f["category"] == "intercept_resend" for f in ta["findings"])
    finally:
        test_db.close()
