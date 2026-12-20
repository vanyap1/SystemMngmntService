# Filter ATE — test plan (simplest variant)

**UUT:** passive low-pass DC power filter (FB1 ACM9070-701-2PL-TL01, L1 4.7 µH, C1/C3/C5 470 µF 16 V, C2/C4 10 nF, XT30 P1/P2)
**Variant:** *simplest to implement* (7 pogos, one small custom PCB, existing instruments). The *best can do* variant is kept as the upgrade path (section 12).
**Status:** concept, rev 0.1 (2026-10-21). All limits are **starting values from a tolerance model** and must be replaced with golden-board data before release.

---

## 0. Files in this folder

| Path | Content |
|---|---|
| `test_plan.md` | this document |
| `drawings/01_block_diagram.png/.svg` | system block diagram |
| `drawings/02_ate_schematic.png/.svg` | full ATE wiring schematic (UUT, pogos, fixture PCB, instruments) |
| `drawings/03_fx-pcb1_sheet1_signal_path.png/.svg` | custom PCB, sheet 1: relay contacts, pulse FETs, discharge, TVS, connectors |
| `drawings/04_fx-pcb1_sheet2_control.png/.svg` | custom PCB, sheet 2: 12 V supply, relay coils, gate driver |
| `test_steps/T0.png … T8.png` | one picture per test step: active path, relay states, expected signals with limits |
| `limits/starting_limits.csv` | numeric starting limits per step |
| `limits/mask_forward_dB.csv`, `mask_reverse_dB.csv` | frequency-response masks (f, low, high) |
| `limits/detection_matrix.json` | which seeded defect fails which step (computed) |
| `tools/filter_model.py` | behavioural model of UUT + fixture (AC sweeps, pulse transients, charge/droop) |
| `tools/make_figures.py` | regenerates every picture, mask and limit: `python make_figures.py` |
| `tools/ate_schematic.py`, `pcb_schematic.py`, `symbols.py` | drawing code |

`make_figures.py` needs numpy, scipy, matplotlib. Change part values in `filter_model.GOLDEN`, rerun, and every picture and limit updates.

---

## 1. Test strategy in one paragraph

The UUT can only be touched by GKS-100 pogos, so the test runs at ≤ 0.1 A DC and short self-powered pulses instead of high-current bias. Each net gets a **force** contact on the XT30 solder-side pin and, where needed, a **sense** contact on the test pad. Current never flows through a sense pogo, so pogo contact resistance does not enter any measurement. Five measurement types do the work:

1. **Forward sweep:** generator into the input, transfer to the output.
2. **Reverse sweep:** generator into the output, input open.
3. **Charge ramp and self-discharge** at 2 V and 12 V.
4. **Forward pulse:** output shorted, C1 drives L1.
5. **Reverse pulse:** input shorted, current through both FB1 windings.

Pass/fail compares against golden masks and scalar limits. No model fitting is needed in production.

---

## 2. UUT and modelling assumptions

The expected signals in this plan come from `tools/filter_model.py`. Values marked *assumed* are placeholders until datasheets and golden boards are in.

| Part | Value used | Source |
|---|---|---|
| FB1 winding inductance / coupling | 5 µH per winding, k = 0.995 (50 nH DM leakage) | **assumed**, check TDK datasheet |
| FB1 DCR / ferrite loss | 3 mΩ / 200 Ω parallel | assumed |
| L1 | 4.7 µH, DCR 8 mΩ, Isat 20 A (soft) | Isat **assumed** |
| C1, C3, C5 | 470 µF, ESR 80 mΩ, ESL 12 nH | ESR/ESL assumed |
| C2, C4 | 10 nF, ESR 10 mΩ, ESL 1 nH | assumed |
| Electrolytic leakage (all 3) | 3 µA @ 2 V, 30 µA @ 12 V (1 s after charge) | assumed |
| Scope load per channel | 1 MΩ ‖ 65 pF (1× coax) | typical |
| Pogo contact | 15 mΩ | typical, GKS-100 |
| Tolerances (Monte-Carlo, 300 runs) | L1 ±20 %, C ±20 %, Lw ±30 %, C2/C4 ±10 %, ESR ×0.6…1.8 | assumed |

**Topology assumption to verify:** P1.M (input minus) reaches GND **only** through FB1 winding 2 (pins 1→4). The schematic shows GND symbols next to P1 and P2. If these are mounting pads tied to GND, and P1.M is also tied to GND directly, the reverse-pulse phasing test (T6) loses its meaning.

---

## 3. Equipment and fixture

### 3.1 Instruments (all existing)

| Instrument | Use | Interface |
|---|---|---|
| Siglent SDG1032X | CH1: sine sweep for T2/T3. CH2: single 5 V / 2 ms gate pulse for T5/T6 | USB/LAN, SCPI |
| Siglent SDS802X HD | CH1 = S1 (TP1), CH2 = S3 (TP3); Bode/FRA, DC means, single-shot captures | USB/LAN, SCPI |
| Rigol DP711 | 0.1 A constant-current charging to 0.5 / 1.5 / 2 / 12 V; current readback | USB, SCPI |
| Waveshare Modbus RTU IO | DO1..DO5 (transistor, sinking) → relay coils K1..K5 | RS485 Modbus (use an isolated USB-RS485 adapter) |
| 12 V DC adapter | fixture PCB supply (coils, gate driver) | — |

### 3.2 Custom fixture PCB FX-PCB1 — BOM

| Ref | Part | Qty | Note |
|---|---|---|---|
| K1–K5 | Panasonic TQ2-12V (2 Form C, 2 A) | 5 | K3, K4: both poles in parallel |
| Q1, Q2 | logic-level N-MOSFET ≥ 30 V, Rds(on) ≤ 3 mΩ @ 10 V, pulse ID ≥ 100 A (e.g. IRLB3034PBF) | 2 | |
| Rp1, Rp2 | 0.2 Ω 2512 metal-strip, pulse-rated, 2 in parallel each = 0.1 Ω | 4 | energy per pulse < 5 mJ |
| RDIS | 22 Ω 3 W wirewound | 1 | 12 V → 0.55 A, 0.1 J |
| D1 | SMBJ15A TVS across F3–F4 | 1 | |
| U1 | Microchip TC4427A dual non-inverting gate driver | 1 | |
| RG1, RG2 / RGS1, RGS2 | 4.7 Ω / 10 kΩ | 2+2 | |
| R10 / R11, R12 | 100 Ω / 10 kΩ | 1+2 | gate inputs held low when idle |
| D2 / F1 | SS14 / 0.5 A PTC | 1+1 | 12 V input protection |
| D3–D7 | 1N4148 flyback | 5 | |
| C10 / C11 / C12 | 100 µF 25 V / 4.7 µF 25 V / 100 nF | 1+1+1 | |
| J1, J2 | PCB BNC | 2 | SDG CH1, CH2 |
| J3 | 2-pole terminal or 4 mm sockets | 1 | DP711 + / − |
| J4 | 4-pole terminal 5.08 mm | 1 | pogo harness F1..F4 |
| J5 / J6 | DC barrel / 7-pole terminal | 1+1 | 12 V in / Waveshare DO1..DO5, COM |

### 3.3 Pogo block

| Pogo | Lands on | Net | Role | Max current |
|---|---|---|---|---|
| F1 | P1 pin P (XT30 solder side) | input + | force | 7 A pulse (T6) |
| F2 | P1 pin M | input − | force | 7 A pulse (T6) |
| F3 | P2 pin P | output + | force | 12 A pulse (T5) |
| F4 | P2 pin M | GND | force + fixture GND star | 12 A pulse (T5) |
| S1 | TP1 | input + | sense → scope CH1 | ~0 |
| S3 | TP3 | output + | sense → scope CH2 | ~0 |
| S4 | TP4 | GND | scope reference (both coax shields) | ~0 |
| — | TP2 | input − | **not contacted** | — |

7 × GKS-100 pogos. Choose the tip style for XT30 pins vs. flat pads from the probe catalogue. The pulse currents above are the values at V0 = 2 V (T5) and 1.5 V (T6). Confirm the GKS-100 **pulse** rating before raising V0.

---

## 4. Drawings

### 4.1 Block diagram
![Block diagram](drawings/01_block_diagram.png)

### 4.2 ATE wiring schematic
![ATE schematic](drawings/02_ate_schematic.png)

### 4.3 FX-PCB1 schematic
![FX-PCB1 sheet 1](drawings/03_fx-pcb1_sheet1_signal_path.png)
![FX-PCB1 sheet 2](drawings/04_fx-pcb1_sheet2_control.png)

### 4.4 Relay map

| Relay | Name | Waveshare DO | De-energised (0) | Energised (1) |
|---|---|---|---|---|
| K1 | GEN_EN | DO1 | SDG CH1 disconnected | SDG CH1 → K2 common |
| K2 | GEN_SEL | DO2 | generator → F1 (forward) | generator → F3 (reverse) |
| K3 | PSU_EN | DO3 | DP711 disconnected | DP711 + → F3 |
| K4 | DISCH_n | DO4 | **22 Ω across F3–F4 (safe state)** | discharge open |
| K5 | PULSE_SEL | DO5 | SDG CH2 → U1 INA → Q1 (forward pulse) | → U1 INB → Q2 (reverse pulse) |

---

## 5. Safety rules and software interlocks

1. **Safe state = all coils off.** K4 then puts 22 Ω across the output, and both gate inputs are held low. The UUT discharges with τ ≈ 31 ms even if the PC, Waveshare or 12 V supply dies.
2. **Relays switch dry.** Before any relay changes state: SDG outputs OFF, DP711 output OFF or current settled < 1 mA, no pulse armed.
3. **K2 and K5 change only while K1 = 0 and no pulse is armed.**
4. **Pulse interlock (T5/T6):** fire only if K1 = 0, K3 = 0, K4 = 1 and |S3| ≤ V0 + 0.1 V. Never fire above 4.2 V.
5. **12 V step (T7) only after T4 passed.** T4 is what catches a reversed electrolytic at a harmless 2 V.
6. **Abort path:** any exception → SDG OFF, DP711 OFF, all coils off, wait 300 ms, check |S3| < 0.1 V before the fixture opens.

---

## 6. Sequence overview

| Step | Name | Relays K1 K2 K3 K4 K5 | Main measurement | Time |
|---|---|---|---|---|
| T0 | Discharge / residual check | 0 F1 0 0 Q1 | \|S1\|, \|S3\| < 0.1 V | 0.35 s |
| T1 | Contact & short at 0.5 V | 0 F1 1 1 Q1 | S1, S3 = 0.5 V; I → 0 | 0.45 s |
| T2 | Forward sweep 100 Hz–100 kHz | 1 F1 0 1 Q1 | \|S3/S1\| mask | ≈ 6 s |
| T3 | Reverse sweep 1 kHz–30 MHz | 1 F3 0 1 Q1 | \|S1/S3\| mask incl. C2 RF signature | ≈ 8 s |
| T4 | Charge ramp 2 V + 2 V droop | 0 F1 1→0 1 Q1 | C_total; droop rate | 2.1 s |
| T5 | Forward pulse V0 = 2 V | 0 F1 0 1 Q1 | t½(S1), S3 jump, L1 roll-off | 0.2 s |
| T6 | Reverse pulse V0 = 1.5 V | 0 F1 0 1 Q2 | S3 @ 50/100 µs, S1 peak | 0.2 s |
| T7 | Charge 12 V + 12 V droop | 0 F1 1→0 1 Q1 | droop rate | 3.2 s |
| T8 | Final discharge | 0 F1 0 0 Q1 | \|S3\| < 0.1 V | 0.35 s |
| | | | **total incl. overhead** | **≈ 25 s** |

Each picture below has the same layout:

- **Top:** the ATE schematic with the active current path in orange and the scope sense in purple. Relays are drawn in their actual state; everything not involved is greyed.
- **Middle:** sub-steps with relay states.
- **Bottom:** expected signals, starting limits (grey bands or red bars) and typical defect signatures.

---

## 7. Test steps

### T0 — Safety: discharge and residual-voltage check
![T0](test_steps/T0.png)

**Purpose.** Make sure the UUT is not charged (for example from a previous aborted run) before any relay closes. Each run also proves that K4's NC contact and RDIS are intact.
**Procedure.** All coils off for 300 ms, then read the scope DC mean on S1 and S3.
**Limits.** |S1|, |S3| < 0.1 V. On a fail, abort without switching any relay.

### T1 — Contact and short check at 0.5 V
![T1](test_steps/T1.png)

**Purpose.** In one step:
- the F3 and F4 force contacts are proven (charge flows)
- S3 and S4 are proven (S3 reads the set voltage)
- S1 is proven, together with the DC path through L1 and FB1 winding 1
- a P–GND short is caught (the DP711 stays in CC mode and the voltage stays at ≈ 0)

**Procedure.**
1. DP711 output OFF, set 0.50 V / 0.10 A.
2. Close K3, open K4.
3. DP711 output ON, wait 100 ms (τ ≈ 7 ms).
4. Read S1 and S3 (DC mean) and the DP711 current.
5. DP711 OFF, open K3, discharge 200 ms.

**Limits.** S1, S3 = 0.47–0.53 V. DP711 current < 5 mA. On a fail, stop: no sweep makes sense without contacts.

### T2 — Forward sweep (generator → F1, H = S3/S1)
![T2](test_steps/T2.png)

**Purpose.** F2 is left open, so FB1 winding 1 is in the path alone with its full common-mode inductance. The sweep therefore characterises FB1 (wrong or missing part), the C1 and output banks, and the overall ladder. The S1 amplitude also proves the F1 contact.
**Procedure.**
1. SDG OFF, close K1 (K2 = F1).
2. Run a Bode sweep 100 Hz – 100 kHz, 31 points (10/decade), SDG 10 Vpp (HiZ setting), input = CH1, output = CH2, averaging 4–16.

**Limits.** |H| inside `limits/mask_forward_dB.csv` (Monte-Carlo envelope ±1.5 dB). S1 at 1 kHz = 2–30 mV peak (F1 contact).
**Signal level.** S1 is only ≈ 4–8 mV peak near the 1.5 kHz resonance. Use averaging, or replace the built-in Bode with a Python-stepped sweep (set frequency, wait, read Vpp/phase). If the noise is too high, an op-amp buffer on FX-PCB1 is the upgrade (section 12).

### T3 — Reverse sweep (generator → F3, input open, H = S1/S3)
![T3](test_steps/T3.png)

**Purpose.** With the output driven and the input open, H is a simple divider: L1 in series, C1 ‖ C2 in shunt. The output caps drop out. This sweep gives the cleanest view of:
- L1 value: resonance ≈ 2.9 kHz
- C1 value and ESR: peak height
- C2 (10 nF): an anti-resonance with C1's ESL around 8–14 MHz, about 15 dB high. It disappears when C2 is missing.

**Procedure.**
1. K2 → F3 (with the SDG output OFF), close K1.
2. Run a Bode sweep 1 kHz – 30 MHz, 36 points, 10 Vpp, input = CH2 (S3), output = CH1 (S1).

**Limits.** |H| inside `limits/mask_reverse_dB.csv`: ±2 dB below 3 MHz, ±4 dB above. **The RF part of the mask must come from golden boards plus deliberately depopulated boards (C2 removed).** The model is not good enough above a few MHz: ferrite loss and coax capacitance both matter there.
**Signal level.** S3 is ≈ 4 mV peak at 3 kHz and ≈ 100 mV at 14 MHz.

### T4 — Charge ramp to 2 V and 2 V self-discharge
![T4](test_steps/T4.png)

**Purpose.**
- C_total = C1 + C3 + C5 comes from the 0.1 A ramp slope (I/C).
- A reversed or damaged electrolytic shows up as large leakage at a harmless 2 V, before T7 applies 12 V.

**Procedure.**
1. DP711 2.00 V / 0.10 A ON. Capture the S3 ramp in single shot (5 ms/div). Fit the slope between 20 % and 80 %.
2. Soak 1 s.
3. Open K3.
4. Record the S3 droop for 1 s (offset 2.000 V, 5 mV/div, high-resolution acquisition).

**Limits.** C_total 1.10–1.72 mF (nominal 1.41 mF). Droop ≤ 15 mV/s (nominal 5 mV/s, of which 4 µA is the scope's own 2 × 1 MΩ load). A reversed cap (mA-level leakage) droops at > 1 V/s.

### T5 — Forward pulse: Q1 shorts the output, C1 drives L1
![T5](test_steps/T5.png)

**Purpose.**
- The output caps dump into Rp1. The S3 voltage jump right after the edge gives their ESR.
- C1 then discharges through L1. The L1 voltage is S1 − S3 and its current is −C1·dS1/dt, so L1 = (S1 − S3)/(di/dt) can be computed point by point. A wrong, low-current L1 (Isat ≈ 3 A) shows a clear inductance roll-off.

**Procedure.**
1. Recharge to 2.00 V, open K3. Check S3 ≤ 2.1 V.
2. K5 = Q1. Arm the scope in single shot (trigger S3 falling at 1.5 V, 50 µs/div).
3. SDG CH2 single pulse, 5 V / 2 ms. Capture S1 and S3.

**Limits (starting).**
- t½(S1) = 85–128 µs (nominal 108 µs)
- S3 at 2 µs = 1.25–1.71 V (nominal 1.52 V)
- L1 roll-off L(i_max)/L(0.5 A) ≥ 0.97 (golden ≈ 1.00, Isat 3 A part ≈ 0.39)

**Coverage limit.** At V0 = 2 V the L1 peak current is ≈ 4 A, while F3/F4 carry ≈ 12 A peak. This screens for a wrong part, not for the full rated Isat. V0 = 4 V doubles it (≈ 8 A in L1, ≈ 23 A in the pogos), but only after the pogo pulse rating is validated. Verifying the full Isat stays in incoming inspection.

### T6 — Reverse pulse: Q2 shorts the input, current through both FB1 windings
![T6](test_steps/T6.png)

**Purpose.** This is the FB1 phasing check, the only step that sees it:
- **Correct phasing:** the DM fluxes cancel, only ≈ 50 nH of leakage is in the loop, and C1 dumps in < 1 µs.
- **Reversed winding:** the full ≈ 4 × Lw of common-mode inductance is in the loop, everything slows down, and S3 stays high much longer.

The step also proves the F1 and F2 contacts.
**Procedure.**
1. DP711 1.50 V / 0.10 A, charge, open K3. K5 = Q2.
2. Check S3 ≤ 1.6 V. Arm the scope (trigger S1 rising at 0.2 V, 20 µs/div).
3. Fire the pulse.
4. Set K5 back to Q1.

**Limits (starting).**
- S3 at 50 µs = 1.02–1.32 V
- S3 at 100 µs = 0.72–1.01 V (reversed phasing ≈ 1.25 V)
- S1 peak = 0.81–1.12 V

**Note.** S1 = V(F1) includes the voltage across FB1 winding 2, because F2 is not sensed. So S1 alone is not a clean current measurement; S3 is the discriminating signal. Sensing TP2 (S2) would fix this (best variant).

### T7 — Charge to 12 V and 12 V self-discharge
![T7](test_steps/T7.png)

**Purpose.** Leakage at a realistic working voltage (16 V parts), to find a single leaky cap that passes at 2 V. Runs only if T4 passed.
**Procedure.**
1. DP711 12.00 V / 0.10 A ON (≈ 170 ms ramp). Repeat the C_total check from the ramp.
2. Soak 1 s.
3. Open K3.
4. Record the S3 droop for 2 s (offset 12.00 V, 10 mV/div).

**Limits.** Droop ≤ 117 mV/s (nominal 39 mV/s: 30 µA cap leakage + 24 µA scope load + TVS). Electrolytic leakage depends strongly on soak time and temperature. **Set this limit from golden boards measured at the same soak time.**

### T8 — Final discharge and release
![T8](test_steps/T8.png)

DP711 OFF, all coils off → RDIS. Wait 300 ms (≈ 10 τ from 12 V), check |S3| < 0.1 V, then open the fixture.

---

## 8. Starting limits (from `limits/starting_limits.csv`)

| Step | Measurement | Low | High | Unit |
|---|---|---|---|---|
| T0 | S1, S3 residual | −0.1 | 0.1 | V |
| T1 | S1, S3 DC at 0.5 V | 0.47 | 0.53 | V |
| T1 | DP711 current after 100 ms | 0 | 5 | mA |
| T2 | forward \|H\| | mask | mask | dB |
| T2 | S1 level at 1 kHz | 2 | 30 | mV pk |
| T3 | reverse \|H\| (≤ 3 MHz / > 3 MHz) | mask ±2 dB | mask ±4 dB | dB |
| T4 | C_total | 1.10 | 1.72 | mF |
| T4 | droop at 2 V | 0 | 15.2 | mV/s |
| T5 | t½(S1) | 85.4 | 128.3 | µs |
| T5 | S3 at 2 µs | 1.25 | 1.71 | V |
| T5 | L1 roll-off ratio | 0.966 | 1.03 | – |
| T6 | S3 at 50 µs | 1.02 | 1.32 | V |
| T6 | S3 at 100 µs | 0.72 | 1.01 | V |
| T6 | S1 peak | 0.81 | 1.12 | V |
| T7 | droop at 12 V | 0 | 117 | mV/s |
| T8 | S3 residual | −0.1 | 0.1 | V |

**How to replace them:**
1. Measure ≥ 30 golden boards, 3 insertions each.
2. Set each limit to mean ± max(6σ, the model tolerance span).
3. Build the masks as the per-frequency envelope of the golden curves ± margin.
4. Run seeded-defect boards (section 9) and confirm each one fails where the matrix says it should.

---

## 9. Defect coverage

Computed by `make_figures.py`: each seeded defect is simulated and checked against the starting limits above.

| Defect | T1 | T2 | T3 | T4 | T5 | T6 | T7 | Caught |
|---|---|---|---|---|---|---|---|---|
| golden (false-fail check) | pass | pass | pass | pass | pass | pass | pass | **no false fail** |
| L1 2.2 µH (wrong part) | · | · | ✅ | · | · | · | · | yes |
| L1 low Isat (3 A part) | · | · | · | · | ✅ | · | · | yes |
| C1 missing | · | ✅ | ✅ | ✅ | ✅ | ✅ | · | yes |
| C5 missing | · | ✅ | · | ✅ | ✅ | ✅ | · | yes |
| C2 missing | · | · | ✅ | · | · | · | · | yes (golden-board RF mask) |
| C4 missing | · | · | · | · | · | · | · | **no** |
| C1 high ESR (0.5 Ω) | · | ✅ | ✅ | · | · | · | · | yes |
| FB1 wrong part (Lw 1 µH) | · | ✅ | ✅ | · | · | · | · | yes |
| FB1 phasing reversed | · | · | · | · | · | ✅ | · | yes |
| Electrolytic reversed | · | · | · | ✅ | · | · | ✅ | yes (T7 skipped after T4 fail) |
| Output short / P–GND bridge | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | yes (sequence stops at T1) |
| One leaky cap (+200 µA @ 12 V) | · | · | · | · | · | · | ✅ | yes |

**Not covered by this variant:**
- **C4 (10 nF on the output):** it sits across the driven port in both sweeps.
- **Solder-joint resistance in the FB1/L1 path:** only opens and gross faults show up.
- **XT30 mating surfaces:** only the solder joints are in the test path.
- **L1 saturation above ≈ 4 A** (≈ 8 A at V0 = 4 V).

These are what the *best can do* upgrades add (section 12).

**Seeded-defect boards to build for validation:**
- C2 removed
- C4 removed
- C1 removed
- one 470 µF fitted reversed (test at ≤ 2 V only!)
- FB1 rotated 180°
- L1 replaced with a small 4.7 µH SMD inductor (low Isat)
- L1 replaced with 2.2 µH

---

## 10. Measurement notes

- **Grounding.** The fixture PCB GND ties to the UUT **only through F4**. The scope references (both coax shields) tie only at S4. SDG and DP711 returns go to the PCB GND bus. Mains earth still links SDG and scope, so keep the coax short (≤ 0.5 m) and the F3/F4 and F1/F2 harness pairs twisted.
- **Bode implementation.** The scope's built-in Bode/FRA is the quickest start. For production, a Python-stepped sweep gives control over settling, averaging and per-point auto-ranging, and stores the raw points in the OpenHTF record.
- **Pulse captures.** Use single-shot, 12-bit mode, ≥ 10 MSa/s, and save both channels as an attachment. Compute features in Python (t½, value at fixed times, L(i) from a smoothed derivative).
- **Leakage.** Droop is dominated by soak time and temperature. Keep the soak time fixed, and log the ambient temperature with the result.

---

## 11. Open points

1. **FB1 data.** Get the ACM9070-701-2PL winding inductance, coupling, DCR and saturating imbalance current from TDK, then update `filter_model.GOLDEN` and rerun.
2. **L1 data.** Part number, DCR and Isat. These decide whether V0 = 2 V is enough for T5.
3. **P1/P2 GND symbols.** Confirm that P1.M is not tied to GND except through FB1 (section 2).
4. **GKS-100 pulse rating.** Check the datasheet for 12 A, about 100 µs pulses. Measure tip wear after a few thousand cycles before raising V0.
5. **Waveshare DO type.** Confirm the outputs are sinking (or sourcing) and their current rating, and wire J6 COM accordingly.
6. **Signal-to-noise.** Check T2 and T3 at 4–8 mV levels on the real setup. If repeatability is worse than ±0.5 dB, add the buffer (section 12).

---

## 12. Upgrade path to the *best can do* variant (in order of value per effort)

1. **Chopped Kelvin resistance (µΩ-level joint check).** Add a current-steering MOSFET to FX-PCB1 and use F/S pairs on the same nets. This adds FB1/L1 joint resistance.
2. **S2 sense pogo on TP2.** Gives a clean F1/F2 pulse current in T6 and makes the balanced FB1 measurement possible.
3. **Power op-amp buffer (e.g. OPA548 class) between SDG CH1 and K1.** Raises the sweep signals about 10× for better repeatability.
4. **V-I reference-resistor sweeps with DC bias through a choke.** Add the FB1 common-mode saturation knee and the per-bank ESR split.
5. **RF output signature for C4.** A dedicated 1–30 MHz port measurement at F3/S3 against golden boards.
