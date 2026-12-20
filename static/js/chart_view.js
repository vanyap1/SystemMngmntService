/* ChartView: popup with an XY chart a test step attached (@@CHART, see core/test_runner.clean_chart).
 * ChartView.open(base, file) loads /api/tests/chart/<base>/<file>. Linear / log axes, hover readout, drag-zoom,
 * hide curves by clicking the legend, CSV download. Colours come from CSS variables; curves beyond the first
 * alternate solid and dashed. */
const ChartView = {
    chart: null, hidden: new Set(), xlog: false, ylog: false, zoom: null, hover: null, drag: null, box: null,
    M: {l: 64, r: 14, t: 12, b: 38},
    DASH: [[], [7, 4], [2, 3], [10, 3, 2, 3]],
    VARS: ['--accent', '--info', '--warn', '--danger', '--code', '--git', '--text', '--text-dim'],

    async open(base, file) {
        let data;
        try { data = await App.api(`/api/tests/chart/${encodeURIComponent(base)}/${encodeURIComponent(file)}`); }
        catch (e) { toast('Chart: ' + e.message, true); return; }
        this.chart = data; this.hidden = new Set(); this.zoom = null; this.hover = null;
        this.xlog = !!data.xlog; this.ylog = !!data.ylog;
        document.getElementById('chart-xlog').checked = this.xlog;
        document.getElementById('chart-ylog').checked = this.ylog;
        document.getElementById('chart-title').textContent = data.title || 'Chart';
        document.getElementById('chart-overlay').classList.add('open');
        this.legend();
        this.bind();
        requestAnimationFrame(() => this.draw());
    },

    close() { document.getElementById('chart-overlay').classList.remove('open'); },
    isOpen() { return document.getElementById('chart-overlay').classList.contains('open'); },
    setLog(axis, on) { this[axis + 'log'] = on; this.zoom = null; this.draw(); },
    resetZoom() { this.zoom = null; this.draw(); },
    color(i) { return getComputedStyle(document.documentElement).getPropertyValue(this.VARS[i % this.VARS.length]).trim() || '#888'; },

    legend() {
        document.getElementById('chart-legend').innerHTML = this.chart.series.map((s, i) =>
            `<span class="chart-key${this.hidden.has(i) ? ' off' : ''}" onclick="ChartView.toggle(${i})">` +
            `<svg width="26" height="8"><line x1="0" y1="4" x2="26" y2="4" stroke="${this.color(i)}" stroke-width="2.5" ` +
            `stroke-dasharray="${this.DASH[i % this.DASH.length].join(' ')}"/></svg>${esc(s.name || 'curve ' + (i + 1))}</span>`).join('');
    },
    toggle(i) { this.hidden.has(i) ? this.hidden.delete(i) : this.hidden.add(i); this.legend(); this.draw(); },

    // ── geometry ──
    tx(v) { return this.xlog ? Math.log10(v) : v; },
    ty(v) { return this.ylog ? Math.log10(v) : v; },
    points(i) {      // drawable points of a curve in axis space
        return this.chart.series[i].points
            .filter(p => p[1] !== null && (!this.xlog || p[0] > 0) && (!this.ylog || p[1] > 0))
            .map(p => [this.tx(p[0]), this.ty(p[1]), p[0], p[1]]);
    },
    range() {
        if (this.zoom) return this.zoom;
        let x0 = Infinity, x1 = -Infinity, y0 = Infinity, y1 = -Infinity;
        this.chart.series.forEach((s, i) => { if (this.hidden.has(i)) return;
            for (const p of this.points(i)) { x0 = Math.min(x0, p[0]); x1 = Math.max(x1, p[0]); y0 = Math.min(y0, p[1]); y1 = Math.max(y1, p[1]); } });
        if (!isFinite(x0)) { x0 = 0; x1 = 1; y0 = 0; y1 = 1; }
        if (x0 === x1) { x0 -= 1; x1 += 1; }
        if (y0 === y1) { y0 -= 1; y1 += 1; }
        const pad = (y1 - y0) * 0.05;
        return {x0, x1, y0: y0 - pad, y1: y1 + pad};
    },
    ticks(a, b, log) {
        if (log) {
            const out = [];
            for (let e = Math.ceil(a); e <= Math.floor(b); e++) out.push(e);
            return out.length >= 2 ? out : this.ticks(a, b, false);
        }
        const span = b - a, raw = span / 7, mag = Math.pow(10, Math.floor(Math.log10(raw)));
        const step = [1, 2, 5, 10].map(m => m * mag).find(s => s >= raw);
        const out = [];
        for (let v = Math.ceil(a / step) * step; v <= b + step * 1e-9; v += step) out.push(+v.toPrecision(12));
        return out;
    },
    fmt(v, log) {
        const x = log ? Math.pow(10, v) : v, a = Math.abs(x);
        if (a === 0) return '0';
        const units = [[1e9, 'G'], [1e6, 'M'], [1e3, 'k'], [1, ''], [1e-3, 'm'], [1e-6, 'µ'], [1e-9, 'n']];
        const [m, s] = units.find(u => a >= u[0] * 0.9999) || units[units.length - 1];
        return +(x / m).toPrecision(3) + s;
    },

    // ── drawing ──
    draw() {
        if (!this.chart || !this.isOpen()) return;
        const cv = document.getElementById('chart-canvas'), wrap = document.getElementById('chart-wrap');
        const dpr = window.devicePixelRatio || 1, W = wrap.clientWidth, H = wrap.clientHeight;
        cv.width = W * dpr; cv.height = H * dpr; cv.style.width = W + 'px'; cv.style.height = H + 'px';
        const g = cv.getContext('2d'); g.setTransform(dpr, 0, 0, dpr, 0, 0); g.clearRect(0, 0, W, H);
        const css = getComputedStyle(document.documentElement), col = n => css.getPropertyValue(n).trim();
        const {l, r, t, b} = this.M, w = W - l - r, h = H - t - b, R = this.range();
        this.geo = {W, H, w, h, R};
        const X = v => l + (v - R.x0) / (R.x1 - R.x0) * w, Y = v => t + h - (v - R.y0) / (R.y1 - R.y0) * h;
        g.font = '11px ' + (col('--mono') || 'monospace'); g.lineWidth = 1;
        g.strokeStyle = col('--border'); g.fillStyle = col('--text-dim');
        g.textAlign = 'center'; g.textBaseline = 'top';
        for (const v of this.ticks(R.x0, R.x1, this.xlog)) {
            const x = Math.round(X(v)) + .5; g.beginPath(); g.moveTo(x, t); g.lineTo(x, t + h); g.stroke();
            g.fillText(this.fmt(v, this.xlog), x, t + h + 5);
        }
        g.textAlign = 'right'; g.textBaseline = 'middle';
        for (const v of this.ticks(R.y0, R.y1, this.ylog)) {
            const y = Math.round(Y(v)) + .5; g.beginPath(); g.moveTo(l, y); g.lineTo(l + w, y); g.stroke();
            g.fillText(this.fmt(v, this.ylog), l - 6, y);
        }
        g.strokeStyle = col('--border-strong'); g.strokeRect(l + .5, t + .5, w, h);
        g.fillStyle = col('--text-dim'); g.textAlign = 'center'; g.textBaseline = 'bottom';
        const c = this.chart;
        g.fillText([c.xlabel, c.xunit && `[${c.xunit}]`].filter(Boolean).join(' '), l + w / 2, H - 2);
        if (c.ylabel || c.yunit) {
            g.save(); g.translate(11, t + h / 2); g.rotate(-Math.PI / 2); g.textBaseline = 'top';
            g.fillText([c.ylabel, c.yunit && `[${c.yunit}]`].filter(Boolean).join(' '), 0, 0); g.restore();
        }
        g.save(); g.beginPath(); g.rect(l, t, w, h); g.clip();
        c.series.forEach((s, i) => {
            if (this.hidden.has(i)) return;
            g.strokeStyle = this.color(i); g.lineWidth = 1.8;
            g.setLineDash(this.DASH[i % this.DASH.length]);
            let open = false; g.beginPath();
            const pts = this.points(i);
            for (const p of pts) { const x = X(p[0]), y = Y(p[1]); open ? g.lineTo(x, y) : g.moveTo(x, y); open = true; }
            g.stroke();
            if (pts.length < 60) { g.setLineDash([]); g.fillStyle = this.color(i); for (const p of pts) g.fillRect(X(p[0]) - 2, Y(p[1]) - 2, 4, 4); }
        });
        g.restore(); g.setLineDash([]);
        if (this.hover !== null) {
            const x = X(this.hover.ax);
            g.strokeStyle = col('--text-mute'); g.beginPath(); g.moveTo(x + .5, t); g.lineTo(x + .5, t + h); g.stroke();
            for (const h2 of this.hover.pts) { g.fillStyle = this.color(h2.i); g.beginPath(); g.arc(x, Y(h2.ay), 3.5, 0, 7); g.fill(); }
        }
        if (this.box) {
            g.fillStyle = 'rgba(78,201,176,.12)'; g.strokeStyle = col('--accent');
            const [x0, x1] = [Math.min(this.box.x0, this.box.x1), Math.max(this.box.x0, this.box.x1)];
            const [y0, y1] = [Math.min(this.box.y0, this.box.y1), Math.max(this.box.y0, this.box.y1)];
            g.fillRect(x0, y0, x1 - x0, y1 - y0); g.strokeRect(x0 + .5, y0 + .5, x1 - x0, y1 - y0);
        }
    },

    // ── interaction ──
    bind() {
        if (this._bound) return; this._bound = true;
        const cv = document.getElementById('chart-canvas');
        const pos = e => { const r = cv.getBoundingClientRect(); return [e.clientX - r.left, e.clientY - r.top]; };
        cv.addEventListener('mousemove', e => {
            const [mx, my] = pos(e);
            if (this.drag) { this.box = {x0: this.drag[0], y0: this.drag[1], x1: mx, y1: my}; this.draw(); return; }
            this.setHover(mx);
        });
        cv.addEventListener('mouseleave', () => { this.hover = null; this.readout(null); this.draw(); });
        cv.addEventListener('mousedown', e => { this.drag = pos(e); });
        window.addEventListener('mouseup', e => {
            if (!this.drag) return;
            const b = this.box; this.drag = null; this.box = null;
            if (b && Math.abs(b.x1 - b.x0) > 8 && Math.abs(b.y1 - b.y0) > 8) {
                const {w, h, R} = this.geo, {l, t} = this.M, inv = (px, py) => [R.x0 + (px - l) / w * (R.x1 - R.x0), R.y0 + (t + h - py) / h * (R.y1 - R.y0)];
                const [xa, ya] = inv(Math.min(b.x0, b.x1), Math.max(b.y0, b.y1)), [xb, yb] = inv(Math.max(b.x0, b.x1), Math.min(b.y0, b.y1));
                this.zoom = {x0: xa, x1: xb, y0: ya, y1: yb};
            }
            this.draw();
        });
        cv.addEventListener('dblclick', () => this.resetZoom());
        window.addEventListener('resize', () => this.draw());
        App.onEscape(() => { if (this.isOpen()) { this.close(); return true; } });
    },
    setHover(mx) {
        const {w, R} = this.geo, ax = R.x0 + (mx - this.M.l) / w * (R.x1 - R.x0), pts = [];
        this.chart.series.forEach((s, i) => {
            if (this.hidden.has(i)) return;
            let best = null;
            for (const p of this.points(i)) if (best === null || Math.abs(p[0] - ax) < Math.abs(best[0] - ax)) best = p;
            if (best) pts.push({i, ax: best[0], ay: best[1], x: best[2], y: best[3]});
        });
        if (!pts.length) { this.hover = null; this.readout(null); return; }
        const near = pts.reduce((a, b) => Math.abs(b.ax - ax) < Math.abs(a.ax - ax) ? b : a);
        this.hover = {ax: near.ax, pts};
        this.readout(this.hover);
        this.draw();
    },
    readout(h) {
        const el = document.getElementById('chart-readout'), c = this.chart;
        if (!h) { el.textContent = 'Drag to zoom · double-click to reset · click a name to hide / show the curve'; return; }
        const u = (v, unit) => this.fmt(v, false) + (unit ? ' ' + unit : '');
        el.innerHTML = h.pts.map(p => `<span style="color:${this.color(p.i)}">${esc(c.series[p.i].name || 'curve')}</span> ` +
            `${esc(u(p.x, c.xunit))} → ${esc(u(p.y, c.yunit))}`).join(' &nbsp;·&nbsp; ');
    },

    csv() {
        const c = this.chart, rows = ['curve,x,y'];
        c.series.forEach(s => s.points.forEach(p => rows.push(`"${s.name.replace(/"/g, '""')}",${p[0]},${p[1] === null ? '' : p[1]}`)));
        const a = document.createElement('a');
        a.href = URL.createObjectURL(new Blob([rows.join('\n')], {type: 'text/csv'}));
        a.download = (c.title || 'chart').replace(/[^\w.-]+/g, '_') + '.csv';
        a.click(); URL.revokeObjectURL(a.href);
    },
};
