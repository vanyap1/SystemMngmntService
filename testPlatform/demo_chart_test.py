"""Demo: steps with an attached chart (ts.attachChart) — a frequency response and a pulse; open them with the chart button."""
import math

from testStrategy import TestStrategy

ts = TestStrategy()


def steps():
    ts.section("Low-pass response")
    freqs = [10 ** (i / 10) for i in range(10, 51)]                          # 10 Hz … 100 kHz
    gain = [-10 * math.log10(1 + (f / 1000.0) ** 4) for f in freqs]          # 2nd order, 1 kHz corner
    ts.numericLimitTest("Gain at 100 Hz", round(gain[10], 2), -0.5, 0.5, "dB")
    ts.attachChart("Gain", {"measured": list(zip(freqs, gain)),
                            "limit": [(f, -3.0) for f in freqs]},
                   "frequency", "gain", xlog=True, xunit="Hz", yunit="dB")
    ts.section("Discharge pulse")
    t = [i * 5.0 for i in range(200)]                                        # µs
    ts.logResult("Pulse captured", True, "200 points")
    ts.attachChart("Discharge", {"side A": [(x, 2.0 * math.exp(-x / 300)) for x in t],
                                 "side B": [(x, 2.0 * math.exp(-x / 450)) for x in t]},
                   "time", "voltage", xunit="µs", yunit="V")


def finalize():
    ts.logResult("Fixture power off", True, "OK")


ts.run(steps, finalize)
