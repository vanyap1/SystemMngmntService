"""Passive DC power filter (FB1 common-mode choke, C1/C2, L1 4.7 µH, C3/C4/C5) on the filter fixture.

Side A = filter input (TP1 +, TP2 -), side B = filter output (TP3 +, TP4 GND). The fixture switches the PSU,
the generator (direct and to the pulse FETs) and 22 Ω discharge resistors to each side; the scope sees A on CH1
and B on CH2. Steps: discharge, contact at 0.5 V, charge ramp (C_total) and 2 V self-discharge, forward and
reverse FET pulses, forward and reverse frequency sweeps, 12 V self-discharge, final discharge.

Limits that depend on the board (sweeps, pulses) are compared with a golden reference stored in
data/filter_golden.json: run the sequence on a known good filter with the serial number GOLDEN
(``python3 filter_test.py --sn GOLDEN``) to (re)write it. Without the file those steps only record the
measurement. Every sweep / pulse is also saved as CSV in data/ (filter_<serial>_<time>_*.csv).
Component experiments (remove C2, jumper L1 ...): run with another serial and compare with the golden curves.
"""
import json
import math
import os
import time

from instruments.modbus import ModbusRTU
from instruments.scpi import InstrumentError
from instruments.param_file import data_path
from instruments.siglent_sdg1032x import SIGLENT_SDG1032X
from instruments.siglent_sds804xhd import SIGLENT_SDS804XHD
from instruments.siglent_spd1305x import SIGLENT_SPD1305X
from testStrategy import TestStrategy

# ── Station ─────────────────────────────────────────────────────────────
CH_A = int(os.environ.get("FILTER_CH_A", 1))          # scope channel on side A (filter input)
CH_B = int(os.environ.get("FILTER_CH_B", 2))          # scope channel on side B (filter output)
MODBUS_PORT, MODBUS_BAUD, MODBUS_UNIT = "/dev/ttyUSB0", 9600, 1

# Coil numbers of the Waveshare relay board (Rel1…Rel8 = coils 0…7)
REL = {"psu_a": 0, "psu_b": 1, "fet_a": 2, "fet_b": 3, "sg_a": 4, "sg_b": 5, "dis_a": 6, "dis_b": 7}

# ── Test parameters ─────────────────────────────────────────────────────
CHARGE_I = 0.1                       # A, PSU current limit while charging (ramp slope = I / C)
V_SMALL, V_LOW, V_HIGH = 0.5, 2.0, 12.0
V_PULSE = 2.0                        # pre-charge voltage of the FET pulse tests
C_TOTAL = (1.00e-3, 2.20e-3)         # F, fallback range without a golden value (3 × 470 µF, loose)
DROOP_2V = 0.0152                    # V/s, limit of the self-discharge at 2 V
DROOP_12V = 0.15                     # V/s, limit at 12 V
SWEEP_VPP = 20.0                     # V into Hi-Z, the generator is loaded by the filter capacitors
SWEEP_TOL_DB = 6.0                   # tolerance of a sweep point against the golden curve
PULSE_TOL = 0.30                     # relative tolerance of pulse features against the golden values
FWD_RANGE, REV_RANGE, PTS_PER_DEC = (100.0, 100e3), (1e3, 10e6), 4
GOLDEN_FILE = data_path("filter_golden.json")

ts = TestStrategy()
scope = SIGLENT_SDS804XHD("192.168.1.75")
gen = SIGLENT_SDG1032X("192.168.1.73")
psu = SIGLENT_SPD1305X("192.168.1.74")
mb = ModbusRTU(MODBUS_PORT, MODBUS_BAUD, unit=MODBUS_UNIT)

learn = ts.serial.upper() == "GOLDEN"
golden = {}
if os.path.exists(GOLDEN_FILE):
    with open(GOLDEN_FILE, encoding="utf-8") as _f:
        golden = json.load(_f)
new_golden = {}
stamp = time.strftime("%Y%m%d_%H%M%S")
tag = f"filter_{ts.serial or 'noserial'}_{stamp}"
state = {}


# ── Fixture ─────────────────────────────────────────────────────────────
def relays(**kw):
    """Switch relays by name (1/0); everything else stays."""
    for name, on in kw.items():
        mb.writeCoil(REL[name], 1 if on else 0)
    time.sleep(0.03)


def sources_off():
    gen.allOff()
    psu.off()


def discharge(seconds=0.6):
    """Everything off, both 22 Ω resistors on for a while, then released."""
    sources_off()
    mb.writeCoils(0, [0, 0, 0, 0, 0, 0, 1, 1])
    time.sleep(seconds)
    mb.writeCoils(0, [0] * 8)


def meas(item, ch):
    """scope.measure() that survives a scope which does not answer for a moment (busy after a setting change)."""
    for _ in range(3):
        try:
            return scope.measure(item, ch)
        except Exception:
            time.sleep(1.0)
    return None


def dc(ch):
    """DC level of a channel: the mean of the screen read as a waveform from the stopped scope (the scope's simple
    MEAN measurement is sometimes several seconds behind a setting change)."""
    for _ in range(3):
        try:
            time.sleep(0.5)                            # let the screen refresh after the last change
            scope.stop()
            _, v = scope.getWaveform(ch, 400)
            scope.run()
            return sum(v) / len(v)
        except Exception:
            try:
                scope.run()
            except Exception:
                pass
            time.sleep(1.0)
    return None


def screen(seconds_per_div, trig_ch=None, level_v=0.0):
    """Timebase for what is shown now; free-running (AUTO) so the screen is always alive."""
    scope.setTimeOffset(0)
    scope.setTimebase(seconds_per_div)
    scope.setTriggerMode("AUTO")
    if trig_ch:
        scope.setTrigger(trig_ch, level_v, "RISing", "AUTO")
    scope.run()


def fresh(item, ch, wait=0.8):
    """Simple measurement after a setting change: wait, discard one reading, return the next."""
    time.sleep(wait)
    meas(item, ch)
    time.sleep(0.3)
    return meas(item, ch)


def view(ch, vmax, fine=None):
    """DC view of a channel: coarse (vmax fits), or ±84 mV around ``fine`` volts (scale 20 mV/div, offset ≤ 8 V)."""
    scope.setCoupling(ch, "DC")
    if fine is None or fine > 7.9:
        scope.setOffset(ch, 0)
        scope.fitScale(ch, 2 * vmax)
    else:
        scope.setScale(ch, 0.02)
        scope.setOffset(ch, -fine)
    time.sleep(0.8)


def charge(volts, amps=CHARGE_I, side="a", hold=0.5):
    """Charge the filter from the PSU through side A or B (the two sides are DC-connected through the filter),
    then open the relay *before* the PSU goes off (the PSU's own output capacitor must not share the charge)."""
    name = "psu_" + side
    psu.setVoltage(volts)
    psu.setCurrent(amps)
    relays(**{name: 1})
    psu.on()
    time.sleep(hold)
    relays(**{name: 0})
    psu.off()


def reading_ok():
    return dc(CH_A) is not None and dc(CH_B) is not None


# ── Signal helpers ──────────────────────────────────────────────────────
def interp_cross(t, v, level, start=0, falling=True):
    """Time at which the trace crosses ``level`` after index ``start`` (linear interpolation) or None."""
    for i in range(max(start, 1), len(v)):
        a, b = v[i - 1], v[i]
        if (falling and a > level >= b) or (not falling and a < level <= b):
            return t[i - 1] + (t[i] - t[i - 1]) * (a - level) / (a - b) if a != b else t[i]
    return None


def value_at(t, v, t0):
    """Trace value at time t0 (nearest sample)."""
    if not t or t0 < t[0] or t0 > t[-1]:
        return None
    return v[min(range(len(t)), key=lambda i: abs(t[i] - t0))]


def thin(t, *traces, n=800, scale=1.0):
    """At most ~n points per trace for a chart: (t·scale, v) pairs, evenly decimated."""
    step = max(1, len(t) // n)
    return [[(t[i] * scale, tr[i]) for i in range(0, len(t), step)] for tr in traces]


def save_csv(name, header, rows):
    path = data_path(f"{tag}_{name}.csv")
    with open(path, "w", encoding="utf-8") as f:
        f.write(",".join(header) + "\n")
        for r in rows:
            f.write(",".join("" if x is None else f"{x:.6g}" for x in r) + "\n")
    return os.path.basename(path)


def vs_golden(name, key, value, tol, unit="", relative=True):
    """Compare one number with the golden value: ±tol (relative: fraction, else absolute). Learn mode stores it."""
    if value is None:
        ts.logError(name, "no value")
        return False
    if learn:
        new_golden[key] = value
        return ts.logResult(name, True, f"golden := {value:.6g} {unit}")
    ref = golden.get(key)
    if ref is None:
        return ts.logResult(name, True, f"{value:.6g} {unit} (no golden value)")
    span = abs(ref) * tol if relative else tol
    return ts.numericLimitTestInclusive(name, round(value, 6), round(ref - span, 6), round(ref + span, 6), unit)


# ── Steps ───────────────────────────────────────────────────────────────
def step_setup():
    ts.section("Setup")
    scope.write("CHDR OFF")             # answers without the "C2:WF" style prefix
    ts.logResult("Scope", True, scope.checkModel())
    ts.logResult("Generator", True, gen.checkModel())
    ts.logResult("PSU", True, psu.checkModel())
    ts.logResult("Relay board", len(mb.readCoils(0, 8)) == 8, "Modbus RTU answers")
    state["trigger"] = scope.getTriggerMode()
    mb.writeCoils(0, [0] * 8)
    sources_off()
    psu.setSense4Wire(False)                      # no sense wires on the fixture
    for c in (CH_A, CH_B):
        scope.setChannel(c, True)
        scope.setProbe(c, 1)
        scope.setBandwidthLimit(c, False)
        scope.setCoupling(c, "DC")
    scope.setTriggerMode("AUTO")
    scope.run()
    gen.setLoad(1, "HZ")
    gen.setLoad(2, "HZ")
    discharge(0.6)
    view(CH_A, 1)
    view(CH_B, 1)
    screen(5e-3)
    time.sleep(0.5)
    a, b = dc(CH_A), dc(CH_B)
    ts.numericLimitTestInclusive("Residual voltage A", a, -0.1, 0.1, "V")
    ts.numericLimitTestInclusive("Residual voltage B", b, -0.1, 0.1, "V")


def step_contact():
    ts.section(f"Contact and short check at {V_SMALL} V")
    view(CH_A, V_SMALL)
    view(CH_B, V_SMALL)
    screen(5e-3)
    psu.setVoltage(V_SMALL)
    psu.setCurrent(CHARGE_I)
    relays(psu_a=1)
    psu.on()
    time.sleep(0.6)
    a, b, i = dc(CH_A), dc(CH_B), psu.getCurrent()
    relays(psu_a=0)
    psu.off()
    ts.numericLimitTestInclusive("Side A voltage", a, 0.9 * V_SMALL, 1.06 * V_SMALL, "V")
    ts.numericLimitTestInclusive("Side B voltage", b, 0.9 * V_SMALL, 1.06 * V_SMALL, "V")
    ts.numericLimitTestInclusive("PSU current (leakage)", i, -0.001, 0.005, "A")
    discharge(0.4)
    low = [n for n, x in (("A", a), ("B", b)) if x is None or x < 0.5 * V_SMALL]
    if low:                                        # open filter path / no contact: charging and sweeps are pointless
        ts.logResult("DC path through the filter", False,
                     f"side {' and '.join(low)} does not follow the supply: the remaining steps are skipped")
    return not low


def step_ramp():
    ts.section(f"Charge ramp to {V_LOW} V and self-discharge")
    view(CH_B, V_LOW * 1.2)
    scope.setTimebase(5e-3)
    scope.setTimeOffset(0.02)                      # window ≈ -5 … +45 ms around the trigger
    scope.setTrigger(CH_B, 0.15 * V_LOW, "RISing", "SINGle")
    time.sleep(0.5)
    psu.setVoltage(V_LOW)
    psu.setCurrent(CHARGE_I)
    relays(psu_a=1)
    psu.on()
    ok = scope.waitTriggered(4)
    t, v = read_wave(CH_B, 2000)
    ts.booleanTest("Ramp captured", ok)
    t20 = interp_cross(t, v, 0.2 * V_LOW, falling=False)
    t80 = interp_cross(t, v, 0.8 * V_LOW, falling=False)
    cap = None
    if t20 is not None and t80 is not None and t80 > t20:
        cap = CHARGE_I * (t80 - t20) / (0.6 * V_LOW)
    if golden.get("c_total_uF") or learn:
        vs_golden("C_total (C1+C3+C5)", "c_total_uF", None if cap is None else cap * 1e6, 0.15, "µF")
        cap_ok = cap is not None and (learn or abs(cap * 1e6 - golden["c_total_uF"]) <= 0.15 * golden["c_total_uF"])
    else:
        cap_ok = cap is not None and C_TOTAL[0] <= cap <= C_TOTAL[1]
        ts.numericLimitTestInclusive("C_total (C1+C3+C5)", None if cap is None else round(cap * 1e6, 1),
                                     C_TOTAL[0] * 1e6, C_TOTAL[1] * 1e6, "µF")
    save_csv("ramp", ["t_s", "v_B"], zip(t, v))
    (ramp_pts,) = thin(t, v, scale=1e3)
    ts.attachChart("Charge ramp, side B", {"B": ramp_pts}, "time", "voltage", xunit="ms", yunit="V")
    scope.setTriggerMode("AUTO")
    scope.run()
    time.sleep(0.8)                                # soak at the PSU voltage
    relays(psu_a=0)
    psu.off()
    view(CH_B, V_LOW, fine=V_LOW)
    screen(5e-3)
    time.sleep(0.5)
    v1, t1 = dc(CH_B), time.monotonic()
    time.sleep(2.0)
    v2, t2 = dc(CH_B), time.monotonic()
    state["ramp_ok"] = cap_ok
    if v1 is None or v2 is None:
        ts.logError("Self-discharge at 2 V", "no reading")
    else:
        ts.numericLimitTestInclusive("Self-discharge at 2 V", round((v1 - v2) / (t2 - t1), 4), -0.005, DROOP_2V, "V/s")
        ts.numericLimitTestInclusive("Voltage after charge", v1, 0.95 * V_LOW, 1.05 * V_LOW, "V")
    discharge(0.5)


def capture_pulse(fet, short_ch, other_ch, label):
    """Pre-charge to V_PULSE, then one 2 ms gate pulse of the FET on one side; both sides recorded."""
    ts.section(f"Pulse: {label}")
    scope.setTriggerMode("AUTO")
    scope.run()
    charge(V_PULSE, 0.3)
    screen(5e-3)
    for c in (CH_A, CH_B):
        view(c, V_PULSE * 1.1)
    time.sleep(0.4)
    start = dc(short_ch)
    ts.numericLimitTestInclusive("Pre-charge", start, 0.95 * V_PULSE, 1.05 * V_PULSE, "V")
    if start is None or start < 0.8 * V_PULSE:
        return None
    gen.pulse(2, 100, 5.0, 2e-3, offset=2.5, on=False)
    gen.setLevels(2, 0.0, 5.0)                      # idle = low (a mid-level idle would half-open the opto / FET)
    gen.burst(2, 1, "MAN")
    gen.on(2)                                       # first the output (it may fire once), relay still open
    time.sleep(0.3)
    relays(**{fet: 1})
    time.sleep(0.2)
    start = dc(short_ch)
    if not ts.numericLimitTestInclusive("Charge kept with the FET relay closed", start, 0.95 * V_PULSE, 1.05 * V_PULSE, "V"):
        gen.off(2)
        relays(**{fet: 0})
        return None
    scope.setTimeOffset(0)
    scope.setTimebase(500e-6)
    scope.setTrigger(short_ch, 0.85 * start, "FALLing", "SINGle")
    time.sleep(0.5)
    gen.trigger(2)
    ok = wait_stop(3)
    gen.off(2)
    relays(**{fet: 0})
    ts.booleanTest("Pulse captured", ok)
    data = None
    if ok:                                           # read the acquisition before the scope runs again
        tt, vs = read_wave(short_ch, 4000)
        _, vo = read_wave(other_ch, 4000)
        data = (start, tt, vs, vo)
    scope.setTriggerMode("AUTO")
    scope.run()
    return data


def wait_stop(timeout):
    """waitTriggered() that survives a scope which is busy for a moment right after the trigger."""
    end = time.time() + timeout + 8
    while time.time() < end:
        try:
            return scope.waitTriggered(timeout)
        except Exception:
            time.sleep(0.5)
    return False


def pulse_features(start, tt, vs, vo):
    te = interp_cross(tt, vs, 0.9 * start)
    t_end = (te if te is not None else tt[0]) + 1.8e-3          # the 2 ms gate closes after this: its edge glitches
    last_high = max((i for i, x in enumerate(vs) if x > 0.5 * start and tt[i] < t_end), default=0)  # (and the early ones)
    th = interp_cross(tt, vs, 0.5 * start, start=last_high) if last_high < len(vs) - 1 else None
    f = {"t_half_us": None if (te is None or th is None) else (th - te) * 1e6,
         "v_min": min(vs), "v_other_peak": max(vo) - min(vo[: max(1, len(vo) // 10)])}
    if te is not None:
        for us in (50, 200, 500):
            x = value_at(tt, vs, te + us * 1e-6)
            f[f"v_short_{us}us"] = x
    return f


def step_pulse(fet, short_ch, other_ch, key, label):
    got = capture_pulse(fet, short_ch, other_ch, label)
    discharge(0.5)
    if got is None:
        return
    start, tt, vs, vo = got
    save_csv(key, ["t_s", "v_short", "v_other"], zip(tt, vs, vo))
    f = pulse_features(start, tt, vs, vo)
    ts.numericLimitTestInclusive("Short-circuited side reached", f["v_min"], -1.0, 0.9 * start, "V")
    short_pts, other_pts = thin(tt, vs, vo, scale=1e6)
    ts.attachChart(f"Pulse: {label}", {"short-circuited side": short_pts, "other side": other_pts},
                   "time from trigger", "voltage", xunit="µs", yunit="V")
    for name, unit in (("t_half_us", "µs"), ("v_short_50us", "V"), ("v_short_200us", "V"), ("v_short_500us", "V"),
                       ("v_other_peak", "V")):
        if name == "v_other_peak":                      # a few tens of mV of coupling: absolute tolerance
            vs_golden(f"{label}: {name}", f"{key}.{name}", f.get(name), 0.05, unit, relative=False)
        else:
            vs_golden(f"{label}: {name}", f"{key}.{name}", f.get(name), PULSE_TOL, unit)


def read_wave(ch, points):
    """getWaveform() that retries when the scope is busy and does not answer for a few seconds."""
    for attempt in range(3):
        try:
            return scope.getWaveform(ch, points)
        except Exception:
            if attempt == 2:
                raise
            time.sleep(2.0)


def lockin(t, v, f):
    """Amplitude (V peak) of the component at frequency f in a recorded trace (Hann window): everything at other
    frequencies — the fixture's switching noise, the scope's own noise — is rejected."""
    n = len(t)
    w = [0.5 - 0.5 * math.cos(2 * math.pi * k / (n - 1)) for k in range(n)]
    c = sum(v[k] * w[k] * math.cos(2 * math.pi * f * t[k]) for k in range(n))
    q = sum(v[k] * w[k] * math.sin(2 * math.pi * f * t[k]) for k in range(n))
    return 2 * math.hypot(c, q) / sum(w)


def measure_tone(chs, f, hints):
    """Peak amplitude of the generator tone on each channel + the noise next to it (same record, at 0.73 f and
    1.37 f). The vertical scale follows the signal; the records are read from the stopped scope."""
    periods = 10 if f < 1e6 else 40
    scope.setTimebase(max(periods / (10 * f), 2e-9))
    out, scales = {}, {}
    for c in chs:
        scope.setCoupling(c, "AC")
        scope.setOffset(c, 0)
        scales[c] = scope.fitScale(c, 2 * hints[c])
    for _ in range(6):
        time.sleep(0.7)
        for attempt in range(3):                           # an empty acquisition: let the scope run again
            scope.stop()
            try:
                rec = {c: read_wave(c, 6000) for c in chs}
                break
            except InstrumentError:
                if attempt == 2:
                    raise
            finally:
                scope.run()
            time.sleep(1.5)
        again = False
        for c in chs:
            t, v = rec[c]
            scale = scales[c]
            amp = lockin(t, v, f)
            peak = max(abs(x) for x in v)                  # tone + noise: the scale must hold all of it
            clipped = peak > 3.9 * scale
            out[c] = {"amp": amp, "noise": max(lockin(t, v, f * 0.73), lockin(t, v, f * 1.37)), "clipped": clipped}
            hints[c] = peak
            want = scope.fitScale(c, 2 * max(peak, 1e-4)) if not clipped else scope.fitScale(c, 100 * scale)
            if want != scale:
                again = True
            scales[c] = want
        if not again:
            break
    return out


def freqs(lo, hi):
    n = int(round(math.log10(hi / lo) * PTS_PER_DEC))
    return [lo * 10 ** (i / PTS_PER_DEC) for i in range(n + 1)]


def step_sweep(sg_relay, in_ch, out_ch, rng, key, label):
    ts.section(f"Sweep: {label}")
    gen.sine(1, rng[0], SWEEP_VPP, on=False)
    relays(**{sg_relay: 1})
    gen.on(1)
    rows = []
    hints = {in_ch: 0.01, out_ch: 0.001}
    try:
        gen.setFrequency(1, rng[0])
        measure_tone((in_ch, out_ch), rng[0], hints)    # warm-up: the first record after switching on is not settled
        for f in freqs(*rng):
            gen.setFrequency(1, f)
            m = measure_tone((in_ch, out_ch), f, hints)
            a, o = m[in_ch], m[out_ch]
            good = (not a["clipped"] and not o["clipped"] and a["amp"] > 3 * a["noise"] and o["amp"] > 3 * o["noise"])
            db = 20 * math.log10(o["amp"] / a["amp"]) if good else None
            rows.append((f, a["amp"], o["amp"], db, max(o["noise"], 1e-9)))
    finally:
        gen.allOff()
        relays(**{sg_relay: 0})
    name = save_csv(key, ["f_Hz", "v_in_peak", "v_out_peak", "gain_dB", "out_noise_peak"], rows)
    valid = [r for r in rows if r[3] is not None]
    ts.numericLimitTestInclusive("Valid points", len(valid), 3, len(rows), f"of {len(rows)}")
    ts.attachChart(f"Sweep levels: {label}", {"input (driven) side": [(r[0], r[1] * 1e3) for r in rows if r[1]],
                                               "output side": [(r[0], r[2] * 1e3) for r in rows if r[2]],
                                               "noise next to the tone (output)": [(r[0], r[4] * 1e3) for r in rows]},
                   "frequency", "level", xlog=True, ylog=True, xunit="Hz", yunit="mV peak")
    gain = {"measured": [(r[0], r[3]) for r in rows]}
    if golden.get(key) and not learn:
        gain["golden"] = sorted((float(k), v) for k, v in golden[key].items())
    ts.logResult("Curve saved", True, name)
    ts.attachChart(f"Gain: {label}", gain, "frequency", "gain", xlog=True, xunit="Hz", yunit="dB")
    if learn:
        new_golden[key] = {f"{r[0]:.6g}": r[3] for r in valid}
        ts.logResult("Golden curve", True, f"{len(valid)} points stored")
        return
    ref = golden.get(key)
    if not ref:
        ts.logResult("Golden curve", True, "none yet (run with serial GOLDEN on a good filter)")
        return
    worst, at, n = 0.0, None, 0
    for f, _, _, db, _ in valid:
        g = ref.get(f"{f:.6g}")
        if g is None:
            continue
        n += 1
        if abs(db - g) > worst:
            worst, at = abs(db - g), f
    ts.numericLimitTestInclusive("Worst deviation from golden", round(worst, 2), 0, SWEEP_TOL_DB, "dB")
    if at:
        ts.logResult("Worst point", worst <= SWEEP_TOL_DB, f"{at:.6g} Hz of {n} compared")


def step_high_voltage():
    ts.section(f"Self-discharge at {V_HIGH} V")
    if not state.get("ramp_ok"):
        ts.logResult("12 V step skipped", False, "the 2 V charge check did not pass")
        return
    scope.setTriggerMode("AUTO")
    scope.run()
    view(CH_B, V_HIGH * 1.1)
    screen(5e-3)
    charge(V_HIGH, CHARGE_I, hold=1.2)
    v1, t1 = dc(CH_B), time.monotonic()
    time.sleep(2.0)
    v2, t2 = dc(CH_B), time.monotonic()
    if v1 is None or v2 is None:
        ts.logError("Self-discharge at 12 V", "no reading")
    else:
        ts.numericLimitTestInclusive("Voltage after charge", v1, 0.95 * V_HIGH, 1.05 * V_HIGH, "V")
        ts.numericLimitTestInclusive("Self-discharge at 12 V", round((v1 - v2) / (t2 - t1), 4), -0.02, DROOP_12V, "V/s")
    discharge(0.8)
    discharge(0.5)                                  # electrolytics recover some voltage (dielectric absorption)
    view(CH_A, 1)
    view(CH_B, 1)
    screen(5e-3)
    time.sleep(0.5)
    ts.numericLimitTestInclusive("Final residual A", dc(CH_A), -0.15, 0.15, "V")
    ts.numericLimitTestInclusive("Final residual B", dc(CH_B), -0.15, 0.15, "V")


def steps():
    step_setup()
    if not step_contact():
        return
    step_ramp()
    step_pulse("fet_b", CH_B, CH_A, "pulse_fwd", "forward pulse (output shorted)")
    step_pulse("fet_a", CH_A, CH_B, "pulse_rev", "reverse pulse (input shorted)")
    step_sweep("sg_a", CH_A, CH_B, FWD_RANGE, "sweep_fwd", "forward A → B")
    step_sweep("sg_b", CH_B, CH_A, REV_RANGE, "sweep_rev", "reverse B → A")
    step_high_voltage()
    if learn and new_golden:
        golden.update(new_golden)
        with open(GOLDEN_FILE, "w", encoding="utf-8") as f:
            json.dump(golden, f, indent=1, sort_keys=True)
        ts.logResult("Golden file written", True, os.path.basename(GOLDEN_FILE))


def finalize():
    try:
        gen.allOff()
    finally:
        try:
            psu.off()
        finally:
            try:
                discharge(0.8)
            finally:
                try:
                    for c in (CH_A, CH_B):                 # leave a readable screen: DC, 1 V/div, 10 ms/div
                        scope.setCoupling(c, "DC")
                        scope.setOffset(c, 0)
                        scope.setScale(c, 1.0)
                    scope.setTimeOffset(0)
                    scope.setTimebase(10e-3)
                    scope.setTriggerMode("AUTO")
                    scope.run()
                finally:
                    for dev in (scope, gen, psu, mb):
                        try:
                            dev.close()
                        except Exception:
                            pass


if __name__ == "__main__":
    ts.run(steps, finalize)
