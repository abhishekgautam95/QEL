# Quantum Math & Noise Model

All simulations in [`server/app/quantum.py`](../server/app/quantum.py) are implemented in pure Python using standard-library `math`, `cmath`, `hashlib`, and `secrets` (no external quantum SDK required).

---

## 1. Tunable Two-Qubit State Preparation

Each channel prepares a pure two-qubit state by applying $R_y(\theta)$ to qubit $q_0$ followed by $\text{CNOT}(q_0 \to q_1)$:

$$
\lvert 00 \rangle \xrightarrow{R_y(\theta) \otimes I} \cos\!\left(\frac{\theta}{2}\right)\lvert 00 \rangle + \sin\!\left(\frac{\theta}{2}\right)\lvert 10 \rangle \xrightarrow{\text{CNOT}} \cos\!\left(\frac{\theta}{2}\right)\lvert 00 \rangle + \sin\!\left(\frac{\theta}{2}\right)\lvert 11 \rangle
$$

- At $\theta = 0^\circ$ or $180^\circ$, the state is **separable** ($C = 0$, $S_{\max} = 2.000$).
- At $\theta = 90^\circ$, the state is the maximally entangled **Bell state** $\lvert \Phi^+ \rangle = \frac{1}{\sqrt{2}}(\lvert 00 \rangle + \lvert 11 \rangle)$ ($C = 1$, $S_{\max} = 2\sqrt{2} \approx 2.8284$).

In the QEL transfer protocol, computational-basis measurement maps outcomes as:
- $\lvert 00 \rangle$ → **CONFIRMED** (primary leg settles, conjugate leg voided, asset transfers).
- $\lvert 11 \rangle$ → **VOIDED** (both legs voided, state and asset preserved at sender).

---

## 2. Distance-Based Werner Depolarizing Noise

Hub distances $d$ (in km) are computed with the **Haversine** great-circle formula ($R_\oplus = 6371.0\text{ km}$).

Fiber loss and decoherence are modeled as a **Werner state** with depolarizing probability $p \in [0, 0.95]$ and visibility $V = 1 - p$:

$$
\rho(\theta, p) = (1 - p)\lvert\psi(\theta)\rangle\langle\psi(\theta)\rvert + p\frac{I_4}{4}
$$

Distance maps to noise via:

$$
p(d) = \min\!\left(0.95,\; 1 - e^{-d / L_{\text{eff}}}\right)
$$

- **Direct fiber:** $L_{\text{eff}} = 28{,}000\text{ km}$
- **With quantum repeaters:** $L_{\text{eff}} = 4 \times 28{,}000 = 112{,}000\text{ km}$

Under this calibration:
- **Delhi ↔ Zurich** (~6,150 km): direct $p \approx 0.20 \implies V \approx 0.80 \implies S \approx 2.27 > 2.0$ (Bell-capable).
- **Delhi ↔ San Francisco** (~12,350 km): direct $p \approx 0.36 \implies V \approx 0.64 \implies S \approx 1.82 < 2.0$ (drops below classical limit). Enabling **Quantum Repeaters** lowers $p \approx 0.10 \implies S \approx 2.53 > 2.0$.

Effective diagonal probabilities and mixed-state concurrence:

$$
P(00) = V \cos^2\!\left(\frac{\theta}{2}\right) + \frac{p}{4}, \qquad P(11) = V \sin^2\!\left(\frac{\theta}{2}\right) + \frac{p}{4}
$$

$$
C_{\text{pure}} = \lvert\sin\theta\rvert, \qquad C_{\text{eff}} = \max\!\left(0,\; \frac{V(1 + 2C_{\text{pure}}) - 1}{2}\right)
$$

---

## 3. Optimal Horodecki CHSH Bell Test

For measuring Alice along angle $\alpha$ and Bob along angle $\beta$ in the $X\text{-}Z$ plane:

$$
E_{\text{noisy}}(\alpha, \beta) = V\left(\cos\alpha\cos\beta + \sin\theta\sin\alpha\sin\beta\right)
$$

Using the optimal Horodecki angles:
- $a = 0$, $a' = \frac{\pi}{2}$
- $b = \arctan(\sin\theta)$, $b' = -\arctan(\sin\theta)$

The CHSH statistic is:

$$
S = \left\lvert E(a, b) + E(a, b') + E(a', b) - E(a', b') \right\rvert
$$

With theoretical value:

$$
S_{\text{theory}}(\theta, p) = V \cdot 2\sqrt{1 + \sin^2\theta}
$$

- **Classical Local Hidden Variable (LHV) bound:** $S \le 2.0$
- **Tsirelson quantum maximum:** $S \le 2\sqrt{2} \approx 2.8284$

During empirical sampling of $N$ shots per setting, correlated outcomes $xy \in \{+1, -1\}$ are drawn with $P(xy = +1) = \frac{1 + E_i}{2}$. Standard error is propagated from the 4 binomial variances:

$$
\sigma_S = \sqrt{\sum_{i=1}^{4} \frac{1 - (E_i^{\text{exp}})^2}{N}}, \qquad z = \frac{S_{\text{exp}} - 2.0}{\sigma_S}
$$

---

## 4. BB84 Quantum Key Distribution

Each BB84 session simulates $n \in [16, 64]$ photon pulses:
1. Alice chooses random bit $b_A \in \{0, 1\}$ and basis $\in \{Z, X\}$.
2. When **Eve** is enabled with intercept rate $r$, each pulse is intercepted with probability $r$ in a random basis $E \in \{Z, X\}$. If $E \neq A$, the qubit state is randomized in basis $E$.
3. Bob measures in a random basis $\in \{Z, X\}$.
4. After basis sifting (keeping indices where Alice's and Bob's bases match), the **Quantum Bit Error Rate** is:

$$
\text{QBER} = \frac{\text{mismatches}}{\text{sifted length}}
$$

- Expected QBER with no eavesdropper: **$0\%$**
- Expected QBER with Eve intercepting at rate $r$: **$\approx 25\% \cdot r$**
- Security threshold (asymptotic Shor-Preskill limit): **$11.0\%$**
  - $\text{QBER} \le 0.11 \implies$ `secure` (outputs SHA-256 fingerprint of sifted key)
  - $\text{QBER} > 0.11 \implies$ `compromised` (key discarded)

---

## 5. Caveats

- No real qubits, photons, or entanglement distribution hardware are involved; correlations are sampled classically from exact quantum probability distributions.
- The `UNREPEATED_LENGTH_KM` constant is tuned for global visualization clarity rather than matching a specific commercial fiber attenuation (e.g., ~0.2 dB/km at 1550 nm).
- In real BB84 deployments, error correction, privacy amplification, and authenticated classical channels are required in addition to QBER estimation.
