# QEL — Non-Dilutive Grant & Accelerator Application Kit

Ready-to-submit application narratives tailored for the three highest-leverage quantum ecosystem programs.

---

## 1. Unitary Fund Microgrant Application ($4,000 – $10,000 Non-Dilutive)
*Portal: https://unitary.fund/grants/*

### Project Title
**QEL: Open-Source Multi-Medium Quantum Network Simulator, ETSI GS QKD 014 Test Harness & OpenQASM 3.0 Exporter**

### Short Summary (2–3 Sentences)
QEL is a zero-bloat, open-source Python + WebGL quantum networking workbench that simulates 2-qubit entanglement, Horodecki CHSH Bell certification, and Shor-Preskill BB84 key distillation across terrestrial fiber, Dijkstra Bell-State Measurement (BSM) repeaters, and 550 km LEO free-space optical satellites. It exposes a standards-compliant **ETSI GS QKD 014** REST key-delivery interface, exports **OpenQASM 3.0 / Qiskit** circuits for real QPU execution, and includes a zero-dependency Python SDK (`sdk/qel_sdk.py`).

### Why This Matters to the Open-Source Quantum Ecosystem
Today, developers building quantum-safe applications face a wide gap between low-level discrete-event physics packages (`NetSquid`, `SeQUeNCe`) and real commercial QKD / QPU interfaces:
1. **Drop-In ETSI GS QKD 014 Mock Server:** Software engineers can develop and CI-test ETSI QKD 014 client integrations (`/api/v1/keys/{SAE}/enc_keys` & `/dec_keys`) locally in Docker without physical photonics appliances.
2. **Unified Fiber + Repeater + LEO Satellite Link Budgets:** Visualizes why unrepeated fiber fails CHSH ($S < 2$) over continental distances while BSM swaps and 550 km LEO downlinks preserve Bell violations ($S > 2.5$).
3. **Direct OpenQASM 3.0 Bridge:** Exports 4-setting Horodecki CHSH circuits straight to OpenQASM 3.0 and `qiskit-ibm-runtime`.

### 3-Month Grant Deliverables
1. Publish standalone PyPI package (`pip install qel-twin`) with CLI server and async Python SDK.
2. Add decoy-state BB84, E91 entanglement-based QKD finite-key bounds, and noisy density-matrix Kraus channel plugins.
3. Add live QPU execution adapter for IBM Quantum & IonQ hardware backends with published benchmark notebooks.

---

## 2. Creative Destruction Lab (CDL — Quantum Stream) / Duality Accelerator
*Focus: Venture-Scale Commercial Wedge & Enterprise Pilots*

### Venture Description
**QEL** builds the **simulation digital twin and vendor-neutral key/settlement control plane** for enterprises migrating to quantum-safe infrastructure. Telecom architects, defense planners, and tier-1 banks use QEL to model hybrid terrestrial-fiber and LEO-satellite QKD topologies, test **ETSI GS QKD 014** + **NIST Post-Quantum** key workflows in isolated cloud sandboxes, generate **CISO CNSA 2.0 / NIS2 Quantum-Readiness Audits**, and authenticate high-value financial settlements and parametric covenants.

### Competitive Advantage
- **Immediate Software Margin & Zero Hardware CapEx:** Unlike photonics hardware startups requiring $50M+ and 7-year fab cycles, QEL monetizes *today* as B2B SaaS & middleware across every bank and carrier preparing for PQC/QKD compliance.
- **Standards-Native Architecture:** Native support for ETSI GS QKD 014, Winternitz WOTS+-SHA256 hash-based post-quantum signatures (NIST FIPS 205 building block), WebAuthn hardware enclaves, and OpenQASM 3.0.

### Proposed CDL Session Objectives (8 Months)
- **Session 1:** Validate enterprise link-budget & KMS sandbox requirements with 10 telecom and banking cryptography leads.
- **Session 2:** Sign 2 paid pilot LOIs (1 telecom QKD testbed, 1 BFSI PQC migration team).
- **Session 3:** Integrate southbound driver with physical ID Quantique / Toshiba QKD hardware in a university partner lab and close $1.5M Pre-Seed.

---

## 3. India National Quantum Mission (NQM) — Quantum Communications Thematic Hub Proposal
*Alignment: Department of Science & Technology (DST) / Quantum Communications Hub (IIT Madras / C-DOT Ecosystem)*

### Proposal Title
**Indigenous Multi-Medium Fiber & LEO Satellite QKD Network Digital Twin, ETSI GS QKD 014 KMS Control Plane, and Quantum-Authenticated Parametric Rural Finance Testbed**

### Strategic Alignment With NQM Objectives
1. **National Backbone & ISRO LEO FSO Planning:** Models Indian and global ground hubs (Delhi, Bengaluru, international corridors) across $1550\text{ nm}$ telecom fiber, multi-hop BSM repeaters, and $550\text{ km}$ LEO free-space optical downlinks.
2. **Indigenous ETSI GS QKD 014 Software Stack:** Provides an open, auditable Indian KMS & crypto-agility testbed compatible with C-DOT and domestic QKD hardware initiatives.
3. **Societal Impact Use-Case (Parametric Monsoon Crop Insurance):** Includes live bilateral-escrowed **Quantum Covenants** (*Anjali's Monsoon Crop Insurance*) demonstrating fraud-proof, post-quantum-authenticated agricultural payout settlement for Indian farmers and insurers.
