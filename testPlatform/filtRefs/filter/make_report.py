"""Draw the CSV files of one filter_test.py run as SVG charts (no third-party packages).

    python3 make_report.py                     # the newest run found in data/
    python3 make_report.py filter_SN1_20261220_150000    # a run by its file prefix

Writes data/<prefix>_charts/{ramp,pulse_fwd,pulse_rev,gain_fwd,gain_rev,levels_fwd,levels_rev}.svg.
The golden curves (data/filter_golden.json) are drawn dashed in the gain charts.
"""
import csv
import glob
import json
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, "data")
COLORS = ["#1b9e77", "#1f78b4", "#d95f02", "#7570b3", "#666666"]


def read(path):
    with open(path, encoding="utf-8") as f:
        rows = list(csv.reader(f))
    head, body = rows[0], rows[1:]
    cols = {h: [float(r[i]) if r[i] != "" else None for r in body] for i, h in enumerate(head)}
    return cols


def ticks(a, b, log):
    if log:
        lo, hi = math.ceil(a), math.floor(b)
        t = list(range(lo, hi + 1))
        return t if len(t) >= 2 else ticks(a, b, False)
    raw = (b - a) / 7
    mag = 10 ** math.floor(math.log10(raw))
    step = next(m * mag for m in (1, 2, 5, 10) if m * mag >= raw)
    v, out = math.ceil(a / step) * step, []
    while v <= b + step * 1e-9:
        out.append(round(v, 12))
        v += step
    return out


def fmt(v, log):
    x = 10 ** v if log else v
    a = abs(x)
    if a == 0:
        return "0"
    for m, s in ((1e9, "G"), (1e6, "M"), (1e3, "k"), (1, ""), (1e-3, "m"), (1e-6, "u")):
        if a >= m * 0.9999:
            return f"{x / m:.3g}{s}"
    return f"{x:.3g}"


def chart(path, title, series, xlabel, ylabel, xlog=False, ylog=False):
    """series = [(name, [(x, y), ...], dashed)]"""
    W, H, L, R, T, B = 900, 460, 72, 20, 38, 56
    pts = []
    for name, p, dash in series:
        q = [(math.log10(x) if xlog else x, math.log10(y) if ylog else y)
             for x, y in p if y is not None and (not xlog or x > 0) and (not ylog or y > 0)]
        pts.append(q)
    xs = [x for q in pts for x, _ in q] or [0, 1]
    ys = [y for q in pts for _, y in q] or [0, 1]
    x0, x1, y0, y1 = min(xs), max(xs), min(ys), max(ys)
    if x0 == x1:
        x0, x1 = x0 - 1, x1 + 1
    if y0 == y1:
        y0, y1 = y0 - 1, y1 + 1
    pad = (y1 - y0) * 0.05
    y0, y1 = y0 - pad, y1 + pad
    X = lambda v: L + (v - x0) / (x1 - x0) * (W - L - R)
    Y = lambda v: T + (H - T - B) - (v - y0) / (y1 - y0) * (H - T - B)
    o = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" font-family="sans-serif" font-size="12">',
         f'<rect width="{W}" height="{H}" fill="#fff"/>',
         f'<text x="{W / 2}" y="22" text-anchor="middle" font-size="15" font-weight="bold">{title}</text>']
    for v in ticks(x0, x1, xlog):
        x = X(v)
        o.append(f'<line x1="{x:.1f}" y1="{T}" x2="{x:.1f}" y2="{H - B}" stroke="#ddd"/>')
        o.append(f'<text x="{x:.1f}" y="{H - B + 16}" text-anchor="middle" fill="#444">{fmt(v, xlog)}</text>')
    for v in ticks(y0, y1, ylog):
        y = Y(v)
        o.append(f'<line x1="{L}" y1="{y:.1f}" x2="{W - R}" y2="{y:.1f}" stroke="#ddd"/>')
        o.append(f'<text x="{L - 6}" y="{y + 4:.1f}" text-anchor="end" fill="#444">{fmt(v, ylog)}</text>')
    o.append(f'<rect x="{L}" y="{T}" width="{W - L - R}" height="{H - T - B}" fill="none" stroke="#888"/>')
    o.append(f'<text x="{(L + W - R) / 2}" y="{H - 22}" text-anchor="middle">{xlabel}</text>')
    o.append(f'<text transform="translate(16 {(T + H - B) / 2}) rotate(-90)" text-anchor="middle">{ylabel}</text>')
    for i, ((name, _, dash), q) in enumerate(zip(series, pts)):
        c = COLORS[i % len(COLORS)]
        da = ' stroke-dasharray="7 4"' if dash else ""
        d = " ".join(f"{'M' if k == 0 else 'L'}{X(x):.1f} {Y(y):.1f}" for k, (x, y) in enumerate(q))
        o.append(f'<path d="{d}" fill="none" stroke="{c}" stroke-width="2"{da}/>')
        if len(q) < 60:
            o += [f'<circle cx="{X(x):.1f}" cy="{Y(y):.1f}" r="2.8" fill="{c}"/>' for x, y in q]
        lx = L + 10 + i * 190
        o.append(f'<line x1="{lx}" y1="{H - 6}" x2="{lx + 24}" y2="{H - 6}" stroke="{c}" stroke-width="2"{da}/>')
        o.append(f'<text x="{lx + 30}" y="{H - 2}" fill="#222">{name}</text>')
    o.append("</svg>")
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(o))


def newest_prefix():
    files = sorted(glob.glob(os.path.join(DATA, "filter_*_sweep_fwd.csv")), key=os.path.getmtime)
    if not files:
        sys.exit("no filter_*_sweep_fwd.csv in data/ - run filter_test.py first")
    return os.path.basename(files[-1])[: -len("_sweep_fwd.csv")]


def main():
    prefix = sys.argv[1] if len(sys.argv) > 1 else newest_prefix()
    out = os.path.join(DATA, prefix + "_charts")
    os.makedirs(out, exist_ok=True)
    golden = {}
    gp = os.path.join(DATA, "filter_golden.json")
    if os.path.exists(gp):
        with open(gp, encoding="utf-8") as f:
            golden = json.load(f)
    p = lambda n: os.path.join(DATA, f"{prefix}_{n}.csv")
    if os.path.exists(p("ramp")):
        d = read(p("ramp"))
        chart(os.path.join(out, "ramp.svg"), "Charge ramp, side B (0.1 A limit)",
              [("B", [(t * 1e3, v) for t, v in zip(d["t_s"], d["v_B"])], False)], "time, ms", "voltage, V")
    for key, label in (("pulse_fwd", "forward pulse, output (B) shorted"), ("pulse_rev", "reverse pulse, input (A) shorted")):
        if os.path.exists(p(key)):
            d = read(p(key))
            chart(os.path.join(out, key + ".svg"), "FET pulse: " + label,
                  [("short-circuited side", [(t * 1e6, v) for t, v in zip(d["t_s"], d["v_short"])], False),
                   ("other side", [(t * 1e6, v) for t, v in zip(d["t_s"], d["v_other"])], False)],
                  "time from trigger, us", "voltage, V")
    for key, tag, label in (("sweep_fwd", "fwd", "forward A -> B"), ("sweep_rev", "rev", "reverse B -> A")):
        if not os.path.exists(p(key)):
            continue
        d = read(p(key))
        gain = [(f, g) for f, g in zip(d["f_Hz"], d["gain_dB"])]
        series = [("measured", gain, False)]
        if golden.get(key):
            series.append(("golden", sorted((float(k), v) for k, v in golden[key].items()), True))
        chart(os.path.join(out, f"gain_{tag}.svg"), "Gain " + label, series, "frequency, Hz", "gain, dB", xlog=True)
        chart(os.path.join(out, f"levels_{tag}.svg"), "Tone levels " + label,
              [("driven side", list(zip(d["f_Hz"], [v * 1e3 for v in d["v_in_peak"]])), False),
               ("output side", list(zip(d["f_Hz"], [v * 1e3 for v in d["v_out_peak"]])), False),
               ("noise next to tone", list(zip(d["f_Hz"], [v * 1e3 for v in d["out_noise_peak"]])), True)],
              "frequency, Hz", "level, mV peak", xlog=True, ylog=True)
    print(out)


if __name__ == "__main__":
    main()
