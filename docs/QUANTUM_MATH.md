# Quantum Math, Optical Link Budgets & Post-Quantum Cryptography

All physics and cryptographic primitives in [`server/app/quantum.py`](../server/app/quantum.py) and [`server/app/crypto.py`](../server/app/crypto.py) are implemented in pure Python (`math`, `hashlib`, `hmac`, `secrets`) with matching WebCrypto implementations in [`web/src/lib/pqc.ts`](../web/src/lib/pqc.ts).

---

## 1. Tunable Two-Qubit State Preparation

Each channel prepares a pure two-qubit state by applying $R_y(\theta)$ to qubit $q_0$ followed by $\text{CNOT}(q_0 \to q_1)$:

$$
\lvert 00 \rangle \xrightarrow{R_y(\theta) \otimes I} \cos\!\left(\frac{\theta}{2}\right)\lvert 00 \rangle + \sin\!\left(\frac{\theta}{2}\right)\lvert 10 \rangle \xrightarrow{\text{CNOT}} \cos\!\left(\frac{\theta}{2}\right)\lvert 00 \rangle + \sin\!\left(\frac{\theta}{2}\right)\lvert 11 \rangle
$$

- At $\theta = 0^\circ$ or $180^\circ$, the state is **separable** ($C = 0$, $S_{\max} = 2.000$).
- At $\theta = 90^\circ$, the state is the maximally entangled **Bell state** $\lvert \Phi^+ \rangle = \frac{1}{\sqrt{2}}(\lvert 00 \rangle + \lvert 11 \rangle)$ ($C = 1$, $S_{\max} = 2\sqrt{2} \approx 2.8284$).

---

## 2. Multi-Medium Werner Noise: Fiber vs. BSM Repeaters vs. LEO Satellite FSO

Hub distances $d$ (in km) are computed via the **Haversine** great-circle formula ($R_\oplus = 6371.0\text{ km}$). Decoherence is modeled as a 2-qubit **Werner state** with depolarizing probability $p \in [0, 0.95]$ and visibility $V = 1 - p$:

$$
\rho(\theta, p) = (1 - p)\lvert\psi(\theta)\rangle\langle\psi(\theta)\rvert + p\frac{I_4}{4}
$$

1. **Direct Terrestrial Fiber (`direct_fiber`):** Exponential attenuation $p(d) = 1 - e^{-d / L_{\text{eff}}}$ ($L_{\text{eff}} = 28{,}000\text{ km}$ visualization scale; nominal physical telecom loss $0.20\text{ dB/km}$ at $1550\text{ nm}$). Long intercontinental links (Delhi ↔ San Francisco, $12{,}350\text{ km}$) degrade to $V \approx 0.64 \implies S \approx 1.82 < 2.0$.
2. **Multi-Hop BSM Repeater Mesh (`repeater_mesh`):** Dijkstra shortest-path routing minimizing $-\log(V)$ across intermediate hubs with regenerated hop length ($4 \times L_{\text{eff}}$) and Bell-State Measurement swap fidelity penalty $F_{\text{BSM}}^{k} = 0.985^{k}$ for $k$ intermediate swaps.
3. **LEO Quantum Satellite Dual-Downlink (`leo_satellite`):** Models a *Micius*-class orbital platform at altitude $h = 550\text{ km}$. Because photons traverse only ~10 km of dense lower atmosphere per ground station and propagate through vacuum for the remaining slant range $R_s$ (bridged by a vacuum Optical Inter-Satellite Link, $F_{\text{OISL}} = 0.965$, when $d > 7{,}500\text{ km}$), end-to-end free-space loss stays ~28–38 dB (vs $>2{,}000\text{ dB}$ in unrepeated transoceanic fiber), preserving $V \approx 0.89\text{–}0.94 \implies S \approx 2.52\text{–}2.66 > 2.0$ across continents.

---

## 3. Optimal Horodecki CHSH Bell Certification

For Alice measuring along $\alpha$ and Bob along $\beta$ in the $X\text{-}Z$ plane:

$$
E_{\text{noisy}}(\alpha, \beta) = V\left(\cos\alpha\cos\beta + \sin\theta\sin\alpha\sin\beta\right)
$$

Using the optimal Horodecki angles $a = 0$, $a' = \frac{\pi}{2}$, $b = \arctan(\sin\theta)$, $b' = -\arctan(\sin\theta)$:

$$
S_{\text{theory}}(\theta, p) = V \cdot 2\sqrt{1 + \sin^2\theta}
$$

- **Classical Local Hidden Variable (LHV) bound:** $S \le 2.0$
- **Tsirelson quantum maximum:** $S \le 2\sqrt{2} \approx 2.8284$

---

## 4. BB84 QKD, Devetak-Winter Distillation & One-Time HMAC

Each BB84 session transmits $n \in [16, 128]$ pulses in random $Z/X$ bases with optional realistic optical misalignment/dark-count error rate $e_{\text{opt}}$ and Eve intercept-resend rate $r$:
- **Shor-Preskill Security Threshold:** $\text{QBER} \le 11.0\%$.
- **Devetak-Winter Secret Key Rate:** After sacrificing parity-check bits, distilled secret capacity scales with $1 - 2h_2(\text{QBER})$, where $h_2(x) = -x\log_2 x - (1-x)\log_2(1-x)$.
- **One-Time Key Policy:** Secure sessions derive a 256-bit privacy-amplified key used either once via **ETSI GS QKD 014** (`/api/v1/keys/*`) or once to compute an `HMAC-SHA256` authentication tag over a channel's immutable commitment leaf.

---

## 5. Post-Quantum Signatures: Winternitz WOTS+-SHA256 ($w = 16$)

`QRC Keystone` signs transfer intents (`QEL-TRANSFER:<sender>:<recipient>:<amount>:<nonce>`) using a 67-chain **Winternitz One-Time Signature** scheme (the foundational hash-chain primitive of **NIST FIPS 205 SLH-DSA** and **RFC 8391 XMSS**):

1. **Base-16 Encoding & Checksum:** The SHA-256 digest of the message yields $l_1 = 64$ hexadecimal nibbles $d_0, \dots, d_{63} \in [0, 15]$. The monotonically decreasing checksum

$$
C = \sum_{i=0}^{63} (15 - d_i) \in [0, 960]
$$

is encoded into $l_2 = 3$ hexadecimal nibbles $c_0, c_1, c_2$, yielding $l = 67$ digits $v_0, \dots, v_{66}$.
2. **Key Generation:** From `(secret_seed, pub_seed)`, chain secret $i$ is $sk_i = H(\text{WOTS16-SK} \parallel \text{secret\_seed} \parallel \text{pub\_seed} \parallel i)$, iterated $w - 1 = 15$ times through domain-separated step hashes $F^k(x)$ to produce $pk_i = F^{15}(sk_i)$. The compact public key is $\text{pub\_seed} \parallel H(pk_0 \parallel \dots \parallel pk_{66})$.
3. **Signing & Verification:** Signature element $\sigma_i = F^{v_i}(sk_i)$. The verifier computes $pk'_i = F^{15 - v_i}(\sigma_i)$ for all $67$ chains and checks $H(pk'_0 \parallel \dots \parallel pk'_{66}) = pk_{\text{root}}$. Any alteration to the message forces at least one message digit or checksum digit to decrease ($v'_j < v_j$), requiring preimage inversion of SHA-256—which remains exponentially hard even against quantum adversaries running Grover's algorithm.
