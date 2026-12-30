# QEL Python SDK (`sdk/qel_sdk.py`)

Zero-dependency Python 3.10+ SDK for automating **QEL Digital Twin simulations**, **ETSI GS QKD 014 key delivery**, **Winternitz `WOTS+-SHA256` post-quantum channel transfers**, **OpenQASM 3.0 / Qiskit QPU exports**, and **Enterprise CISO Quantum-Readiness Audits**.

## Quick Example

```python
from sdk.qel_sdk import QELClient

# Connect to an isolated multi-tenant sandbox workspace
client = QELClient("http://127.0.0.1:8000", workspace="bank-pilot-1")

# 1. Pull a 256-bit quantum-distilled key via ETSI GS QKD 014
keys = client.etsi_enc_keys("sae-delhi", "sae-zurich", number=1, transport_mode="leo_satellite")
print("ETSI Key ID:", keys["keys"][0]["key_ID"])

# 2. Execute a 67-chain WOTS+-SHA256 PQC-signed + BB84-HMAC transfer over 550 km LEO FSO
res = client.transfer_pqc("delhi", "san-francisco", amount=100.0, transport_mode="leo_satellite")
print(res["message"])

# 3. Export OpenQASM 3.0 & Qiskit scripts for IBM Quantum QPUs
qasm_bundle = client.export_chsh_qasm(theta_deg=90.0)
print(qasm_bundle["combined_qasm3"])

# 4. Generate Enterprise CISO Quantum-Readiness Score & Markdown Audit
audit = client.compliance_report()
print(f"Readiness: {audit['readiness_score']}/100 ({audit['readiness_tier']})")

# 5. Decoy-State BB84 & Photon-Number-Splitting (PNS) attack analysis
decoy = client.decoy_analysis("delhi", "tokyo", transport_mode="repeater_mesh", pns_attack=True)
print("PNS detected:", decoy["pns_detected"], "|", decoy["verdict"])

# 6. Hybrid QKD + PQC key via ETSI TS 103 744-inspired CatKDF combiner
hyb = client.etsi_hybrid_key("sae-delhi", "sae-zurich", transport_mode="leo_satellite")
print("Hybrid key:", hyb["hybrid_key"])

# 7. Monte-Carlo CHSH & decoy-state benchmark across all corridors and transports
bench = client.corridor_benchmark(trials=12, shots_per_setting=200)
print("Summary:", bench["summary"])
```
