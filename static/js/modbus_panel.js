/* ==========================================================================
   Modbus widget panel (core/modbus.py check_panel, /api/modbus/panel): a small floating window opened from the
   HW Utils Modbus tab. Two tabs by data type — Registers (meter: LCD value over an auto-scaled chart of the last
   100 points; slider: slider + number field, written on release / Enter) and Coils (led: read-only indicator;
   switch: toggle). Every widget has the same size and a gear for its settings (unit id, address, format, period …).
   The connection is one of the Modbus profiles. Polling runs only while the window is open; the window stays open
   across page changes (localStorage `mbpanel.win`). One request in flight at a time, writes are queued behind it.
   Logged-in only.
   ========================================================================== */

const MbPanel = {
    KEY: 'mbpanel.win',
    HIST: 100,
    DEFAULT_GAP: 100,        // ms between the requests of one batch when the profile has no pause
    KINDS: { reg: [['meter', 'Meter (read)'], ['slider', 'Slider (write)']], coil: [['led', 'Indicator (read)'], ['switch', 'Switch (write)']] },
    FORMATS: [['u16', 'u16'], ['s16', 's16'], ['u32', 'u32'], ['s32', 's32'], ['f32', 'float32'],
              ['u32sw', 'u32 swap'], ['s32sw', 's32 swap'], ['f32sw', 'float32 swap']],

    running: false, ageT: null, info: null, data: { profile: '', widgets: [] }, tab: 'reg', openFlag: false,
    cells: {}, timer: null, polling: false, chain: Promise.resolve(), cfgId: null, _saveT: null, _built: false,

    $(id) { return document.getElementById(id); },
    state() { try { return JSON.parse(localStorage.getItem(this.KEY)) || {}; } catch (e) { return {}; } },
    store(patch) { try { localStorage.setItem(this.KEY, JSON.stringify({ ...this.state(), ...patch })); } catch (e) { /* storage unavailable */ } },
    isOpen() { return this.openFlag; },

    // ── Window ─────────────────────────────────────────────

    _build() {
        if (this._built) return;
        this._built = true;
        const ov = document.createElement('div');
        ov.id = 'mbp-overlay';
        ov.className = 'modal-overlay dev-float mbp-float';
        ov.innerHTML = `<div class="modal-box mbp-box">
            <div class="modal-head">
                <span class="modal-title" title="Drag to move"><i class="fa-solid fa-sliders text-ok"></i> Modbus widgets</span>
                <span class="spacer"></span>
                <label class="mbp-gap" title="Pause between the requests of one batch (ms). Slow devices ignore a request that follows at once; 100 ms is typical, the MUST inverter needs more with several widgets"><i class="fa-solid fa-hourglass-half"></i> pause <input class="input input-sm" id="mbp-gap" type="number" min="0" max="5000" step="10"> ms</label>
                <button type="button" class="btn btn-ghost btn-sm" id="mbp-run" title="Start / stop polling of every widget (off by default)"><i class="fa-solid fa-play"></i> Run</button>
                <select class="input input-sm mbp-prof" id="mbp-prof" title="Device session (Modbus profile): its connection and its widgets"></select>
                <button type="button" class="btn btn-primary btn-sm" id="mbp-add" title="Add a widget to this tab"><i class="fa-solid fa-plus"></i> Add</button>
                <button type="button" class="btn-icon" id="mbp-close" title="Close (polling stops)"><i class="fa-solid fa-xmark"></i></button>
            </div>
            <div class="mbp-tabbar"><div class="mbp-tabs">
                    <button type="button" class="mbp-tab" data-t="reg"><i class="fa-solid fa-microchip"></i> Registers <span class="mbp-n"></span></button>
                    <button type="button" class="mbp-tab" data-t="coil"><i class="fa-solid fa-toggle-on"></i> Coils <span class="mbp-n"></span></button>
                </div></div>
            <div class="mbp-alert" id="mbp-alert" hidden></div>
            <div class="mbp-body"><div class="mbp-grid" id="mbp-grid"></div></div>
            <div class="mbp-foot"><span id="mbp-status" class="muted"></span></div>
            <div class="mbp-cfg" id="mbp-cfg" hidden></div>
        </div>`;
        document.body.appendChild(ov);
        const box = ov.firstElementChild, head = box.querySelector('.modal-head');
        box.querySelectorAll('.mbp-tabs .mbp-tab').forEach(b => b.onclick = () => this.setTab(b.dataset.t));
        this.$('mbp-close').onclick = () => this.close();
        this.$('mbp-run').onclick = () => this.setRunning(!this.running);
        this.$('mbp-gap').oninput = e => {
            const n = parseInt(e.target.value, 10);
            if (!(n >= 0 && n <= 5000)) return;
            this.data.gap = n; this._gapSet = true; this.save();
        };
        this.$('mbp-add').onclick = () => this.addWidget();
        this.$('mbp-prof').onchange = e => { this.pickProfile(e.target.value); };
        box.addEventListener('keydown', e => { if (e.key !== 'Escape') e.stopPropagation(); });
        head.addEventListener('pointerdown', e => {
            if (e.button !== 0 || e.target.closest('button, input, select, label, a')) return;
            const r = box.getBoundingClientRect(), dx = e.clientX - r.left, dy = e.clientY - r.top;
            head.setPointerCapture(e.pointerId);
            ov.classList.add('dragging');
            const move = ev => {
                box.style.left = Math.min(Math.max(0, ev.clientX - dx), window.innerWidth - 120) + 'px';
                box.style.top = Math.min(Math.max(0, ev.clientY - dy), window.innerHeight - 40) + 'px';
            };
            const up = () => { head.removeEventListener('pointermove', move); ov.classList.remove('dragging');
                               this.store({ x: parseInt(box.style.left), y: parseInt(box.style.top) }); };
            head.addEventListener('pointermove', move);
            head.addEventListener('pointerup', up, { once: true });
            head.addEventListener('pointercancel', up, { once: true });
        });
        new ResizeObserver(() => { if (this.openFlag) this.store({ w: box.offsetWidth, h: box.offsetHeight }); }).observe(box);
        window.addEventListener('resize', () => { if (this.openFlag) this._place(); });
    },

    _place() {
        const box = this.$('mbp-overlay').firstElementChild, st = this.state();
        const w = Math.min(st.w || 700, window.innerWidth - 16), h = Math.min(st.h || 440, window.innerHeight - 16);
        box.style.width = w + 'px'; box.style.height = h + 'px';
        box.style.left = Math.min(Math.max(0, st.x != null ? st.x : window.innerWidth - w - 24), Math.max(0, window.innerWidth - 120)) + 'px';
        box.style.top = Math.min(Math.max(0, st.y != null ? st.y : 70), Math.max(0, window.innerHeight - 40)) + 'px';
    },

    open() {
        this._build();
        if (this.openFlag) return;
        this.openFlag = true;
        this.tab = this.state().tab || 'reg';
        this.$('mbp-overlay').classList.add('open');
        this._place();
        this.store({ open: true });
        App.api('/api/modbus/info').then(info => {
            if (!this.openFlag) return;
            this.info = info;
            const want = this.state().profile;
            const name = info.profiles.some(p => p.name === want) ? want : info.current || (info.profiles[0] || {}).name || '';
            return this._loadProfile(name);
        }).catch(e => { toast(e.message, true); this.close(); });
    },

    close() {
        if (!this.openFlag) return;
        this.save(true);
        this.openFlag = false;
        this.running = false;
        this.stop();
        this.closeCfg();
        this.$('mbp-overlay').classList.remove('open');
        this.store({ open: false });
    },

    /** Run / Stop for all widgets: nothing is polled until the user starts it (every open starts stopped). */
    setRunning(on) {
        this.running = on;
        if (on) this.start(); else { this.stop(); Object.values(this.cells).forEach(c => { c.err = ''; this._show(c); }); }
        this._runUi();
        this._status();
    },

    _runUi() {
        const b = this.$('mbp-run');
        b.classList.toggle('btn-warning', this.running);
        b.classList.toggle('btn-ghost', !this.running);
        b.innerHTML = this.running ? '<i class="fa-solid fa-stop"></i> Stop' : '<i class="fa-solid fa-play"></i> Run';
    },

    toggle() { this.openFlag ? this.close() : this.open(); },

    /** Widgets live in the Modbus profile (the device session) — load those of ``name``. */
    _loadProfile(name) {
        return App.api('/api/modbus/panel?profile=' + encodeURIComponent(name)).then(d => {
            if (!this.openFlag) return;
            this.data = { profile: name, widgets: d.widgets, gap: d.gap || 0 };
            this._gapSet = false;
            this.$('mbp-gap').value = d.gap > 0 ? d.gap : this.DEFAULT_GAP;
            this._profiles();
            this.renderAll();
            this._runUi();
        });
    },

    pickProfile(name) {
        this.setRunning(false);                // another device: nothing is polled until Run is pressed again
        this.closeCfg();
        this.save(true);                       // pending edits of the profile we leave
        this.store({ profile: name });
        this._loadProfile(name).catch(e => toast(e.message, true));
    },

    _profiles() {
        const ps = this.info.profiles;
        this.$('mbp-prof').innerHTML = ps.length ? ps.map(p => `<option${p.name === this.data.profile ? ' selected' : ''}>${esc(p.name)}</option>`).join('')
            : '<option value="">no profile</option>';
    },

    setTab(t) { this.tab = t; this.store({ tab: t }); this.renderAll(); },

    // ── Data ───────────────────────────────────────────────

    /** Widgets go to the profile on the server (debounced); ``now`` flushes at once. */
    save(now) {
        clearTimeout(this._saveT);
        const d = { profile: this.data.profile, widgets: this.data.widgets };
        if (this._gapSet) d.gap = this.data.gap;
        const go = () => App.api('/api/modbus/panel', { json: d }).catch(e => toast(e.message, true));
        if (now) { if (this._dirty) go(); this._dirty = false; return; }
        this._dirty = true;
        this._saveT = setTimeout(() => { this._dirty = false; go(); }, 400);
    },

    _conn() {
        const p = this.info && this.info.profiles.find(x => x.name === this.data.profile);
        if (!p) return null;
        const c = p.conn;
        return { transport: c.transport, port: c.port, baud: c.baud, parity: c.parity, bytesize: c.bytesize, stopbits: c.stopbits,
                 host: c.host, netport: c.netport, timeout: c.timeout, gap: this.data.gap || c.gap };
    },

    widget(id) { return this.data.widgets.find(w => w.id === id); },

    addWidget() {
        if (!this.data.profile) return toast('Create a profile in the Modbus tab first', true);
        const w = { id: 'w' + Date.now().toString(36) + Math.floor(Math.random() * 1296).toString(36), tab: this.tab,
                    kind: this.KINDS[this.tab][0][0], name: '', unit: 1, fn: this.tab === 'reg' ? 3 : 1, addr: 0, fmt: 'u16', scale: 1, dec: -1,
                    utext: '', offset: 0, alo: null, ahi: null, size: 1, min: 0, max: 100, period: 1000, readback: true };
        this.data.widgets.push(w);
        this.save();
        this.renderAll();
        this.openCfg(w.id);
    },

    // ── Codec (raw u16 registers <-> number) ───────────────

    words(fmt) { return /^(u32|s32|f32)/.test(fmt) ? 2 : 1; },

    decode(fmt, v) {
        if (fmt === 'u16') return v[0];
        if (fmt === 's16') return v[0] > 32767 ? v[0] - 65536 : v[0];
        const sw = fmt.endsWith('sw'), dv = new DataView(new ArrayBuffer(4));
        dv.setUint16(0, sw ? v[1] : v[0]); dv.setUint16(2, sw ? v[0] : v[1]);
        return fmt.startsWith('f32') ? dv.getFloat32(0) : fmt.startsWith('s32') ? dv.getInt32(0) : dv.getUint32(0);
    },

    encode(fmt, x) {
        if (fmt === 'u16' || fmt === 's16') {
            const n = Math.round(x), lo = fmt === 'u16' ? 0 : -32768, hi = fmt === 'u16' ? 65535 : 32767;
            if (!(n >= lo && n <= hi)) throw new Error(`${n} is outside ${lo} … ${hi}`);
            return [n & 0xFFFF];
        }
        const dv = new DataView(new ArrayBuffer(4));
        if (fmt.startsWith('f32')) dv.setFloat32(0, x);
        else {
            const n = Math.round(x), lo = fmt.startsWith('s32') ? -2147483648 : 0, hi = fmt.startsWith('s32') ? 2147483647 : 4294967295;
            if (!(n >= lo && n <= hi)) throw new Error(`${n} is outside ${lo} … ${hi}`);
            dv.setUint32(0, n >>> 0);
        }
        const hi = dv.getUint16(0), lo = dv.getUint16(2);
        return fmt.endsWith('sw') ? [lo, hi] : [hi, lo];
    },

    /** Digits after the point: the widget's own setting, or (auto, -1) as many as the scale has (0.5 → 1, 0.001 → 3). */
    decs(w) {
        if (w.dec >= 0) return w.dec;
        const t = String(+w.scale || 1), e = /e-(\d+)$/.exec(t), f = (t.split('.')[1] || '').replace(/e.*$/, '').length;
        const d = e ? +e[1] + (/\./.test(t) ? f : 0) : f;
        return Math.min(6, Math.max(d, /^f32/.test(w.fmt) ? 3 : 0));
    },

    fmtNum(w, x) { return x == null || !isFinite(x) ? '—' : x.toFixed(this.decs(w)); },

    // ── Rendering ──────────────────────────────────────────

    renderAll() {
        if (!this.$('mbp-grid')) return;
        this.$('mbp-overlay').querySelectorAll('.mbp-tabs .mbp-tab').forEach(b => {
            b.classList.toggle('active', b.dataset.t === this.tab);
            b.querySelector('.mbp-n').textContent = this.data.widgets.filter(w => w.tab === b.dataset.t).length || '';
        });
        const grid = this.$('mbp-grid'), list = this.data.widgets.filter(w => w.tab === this.tab);
        grid.textContent = '';
        this.cells = {};
        list.forEach(w => grid.appendChild(this._cell(w)));
        if (!list.length) grid.innerHTML = '<div class="tbl-empty">No widgets here yet — press <b>Add</b>.</div>';
        this._status();
    },

    _cell(w) {
        const el = document.createElement('div');
        el.className = 'mbp-w mbp-k-' + w.kind + (w.size === 2 ? ' mbp-s2' : '');
        el.innerHTML = `<div class="mbp-wh"><span class="mbp-name" title=""></span><button type="button" class="btn-icon mbp-gear" title="Settings"><i class="fa-solid fa-gear"></i></button></div><div class="mbp-wb"></div>`;
        const body = el.querySelector('.mbp-wb'), c = { el, w, hist: [], val: null, err: '', hold: false };
        el.querySelector('.mbp-name').textContent = w.name || `${w.unit}:${w.addr}`;
        el.querySelector('.mbp-name').title = `unit ${w.unit} · ${w.tab === 'reg' ? 'register' : 'coil'} ${w.addr}`;
        el.querySelector('.mbp-gear').onclick = () => this.openCfg(w.id);
        if (w.kind === 'meter') {
            body.innerHTML = '<div class="mbp-lcd"><canvas class="mbp-chart" width="174" height="74"></canvas><span class="mbp-mm"></span><span class="mbp-raw"></span><span class="mbp-num-big">—</span><span class="mbp-unit"></span></div>';
            c.cv = body.querySelector('canvas'); c.out = body.querySelector('.mbp-num-big'); c.rawEl = body.querySelector('.mbp-raw'); c.mmEl = body.querySelector('.mbp-mm');
            if (w.size === 2) c.cv.width = 358;
            body.querySelector('.mbp-lcd').title = 'Click: reset min / max';
            body.querySelector('.mbp-lcd').onclick = () => { c.min = c.max = null; this._show(c); };
            body.querySelector('.mbp-unit').textContent = w.utext;
        } else if (w.kind === 'slider') {
            body.innerHTML = '<div class="mbp-srow"><input class="input input-sm mbp-in mono" type="text" inputmode="decimal" spellcheck="false"><span class="mbp-unit"></span></div><input type="range" class="mbp-range">';
            c.num = body.querySelector('.mbp-in'); c.rng = body.querySelector('.mbp-range');
            body.querySelector('.mbp-unit').textContent = w.utext;
            c.rng.min = w.min; c.rng.max = w.max; c.rng.step = Math.pow(10, -this.decs(w));
            c.num.value = c.rng.value = '';
            c.rng.oninput = () => { c.hold = true; c.num.value = this.fmtNum(w, +c.rng.value); };
            c.rng.onchange = () => { c.hold = false; this.writeReg(c, +c.rng.value); };
            c.num.onkeydown = e => { if (e.key === 'Enter') { const v = parseFloat(c.num.value.replace(',', '.')); if (isNaN(v)) return this._show(c); c.num.blur(); this.writeReg(c, v); } };
            c.num.onblur = () => this._show(c);
        } else if (w.kind === 'led') {
            body.innerHTML = '<div class="mbp-lcd mbp-lcd-bin"><span class="mbp-led"></span><span class="mbp-onoff">—</span><span class="mbp-raw"></span></div>';
            c.led = body.querySelector('.mbp-led'); c.out = body.querySelector('.mbp-onoff');
        } else {
            body.innerHTML = '<div class="mbp-lcd mbp-lcd-bin"><button type="button" class="mbp-sw" role="switch" aria-checked="false"><span></span></button><span class="mbp-onoff">—</span><span class="mbp-raw"></span></div>';
            c.sw = body.querySelector('.mbp-sw'); c.out = body.querySelector('.mbp-onoff');
            c.sw.onclick = () => this.writeCoil(c, !c.val);
        }
        const hint = c.el.querySelector('.mbp-lcd-bin .mbp-raw');
        if (hint) hint.textContent = `coil ${w.addr} · unit ${w.unit}`;
        this.cells[w.id] = c;
        this._show(c);
        return el;
    },

    /** Redraw the value of one widget from c.val / c.err. */
    _show(c) {
        const w = c.w, bad = !!c.err;
        c.el.classList.toggle('err', bad);
        c.el.classList.toggle('alarm', !bad && this._alarm(c));
        c.el.title = bad ? c.err : '';
        if (w.kind === 'meter') {
            c.out.textContent = bad && c.val == null ? 'ERR' : this.fmtNum(w, c.val);
            c.rawEl.textContent = c.raw ? 'raw ' + c.raw : '';
            c.mmEl.textContent = c.min == null ? '' : `▼${this.fmtNum(w, c.min)}  ▲${this.fmtNum(w, c.max)}`;
            this._chart(c);
        } else if (w.kind === 'slider') {
            if (c.hold || document.activeElement === c.num) return;
            c.num.value = c.val == null ? '' : this.fmtNum(w, c.val);
            if (c.val != null) c.rng.value = c.val;
        } else {
            const on = c.val === 1 || c.val === true;
            (c.led || c.sw).classList.toggle('on', on);
            if (c.sw) c.sw.setAttribute('aria-checked', String(on));
            c.out.textContent = bad && c.val == null ? 'ERR' : c.val == null ? '—' : on ? 'ON' : 'OFF';
            c.out.classList.toggle('on', on && !bad);
        }
    },

    /** Value outside the optional alarm limits of the widget. */
    _alarm(c) {
        const w = c.w, v = c.val;
        return v != null && ((w.alo != null && v < w.alo) || (w.ahi != null && v > w.ahi));
    },

    /** Dim widgets whose data is older than 3 periods (at least 2 s) while polling runs. */
    _age() {
        const now = performance.now();
        Object.values(this.cells).forEach(c => {
            const w = c.w;
            c.el.classList.toggle('stale', this.running && this._polled(w) && c.at != null && !c.err && now - c.at > Math.max(2000, 3 * w.period));
        });
    },

    _chart(c) {
        const cv = c.cv, g = cv.getContext('2d'), W = cv.width, H = cv.height, h = c.hist;
        g.clearRect(0, 0, W, H);
        if (h.length < 2) return;
        let lo = Math.min(...h), hi = Math.max(...h);
        if (hi === lo) { hi += 1; lo -= 1; }
        const pad = (hi - lo) * .12; lo -= pad; hi += pad;
        const col = getComputedStyle(cv).getPropertyValue('--mbp-chart').trim() || '#b8601a';
        const y = v => H - (v - lo) / (hi - lo) * H;
        const x0 = W - (h.length - 1) * W / (this.HIST - 1);
        g.beginPath();
        h.forEach((v, i) => { const px = x0 + i * W / (this.HIST - 1); i ? g.lineTo(px, y(v)) : g.moveTo(px, y(v)); });
        g.strokeStyle = col; g.lineWidth = 1.5; g.lineJoin = 'round'; g.stroke();
        g.lineTo(W, H); g.lineTo(x0, H); g.closePath();
        g.globalAlpha = .22; g.fillStyle = col; g.fill(); g.globalAlpha = 1;
    },

    /** Footer text + the red stripe under the head while any widget has a read / write error. */
    _status(msg) {
        const n = Object.keys(this.cells).length, bad = Object.values(this.cells).find(c => c.err);
        const al = this.$('mbp-alert');
        al.hidden = !bad;
        al.title = bad ? bad.err : '';
        const st = this.$('mbp-status');
        st.classList.toggle('text-error', !!bad);
        st.textContent = bad ? bad.err : msg != null ? msg : !this.info ? '' : !this._conn() ? 'Pick a Modbus profile with a connection.'
            : !n ? '' : this.running ? `polling ${n} widget(s)` : 'stopped — press Run to poll';
    },

    // ── Polling ────────────────────────────────────────────

    start() {
        this.stop();
        this._due = {};
        this.ageT = setInterval(() => this._age(), 500);
        const tick = () => {
            if (!this.openFlag || !this.running) return;
            const now = performance.now(), conn = this._conn();
            const live = this.data.widgets.filter(w => w.tab === this.tab && this._polled(w));
            const due = conn && !this.polling ? live.filter(w => !(this._due[w.id] > now)) : [];
            if (!due.length) { this.timer = setTimeout(tick, 40); return; }
            due.forEach(w => { this._due[w.id] = now + w.period; });
            this.polling = true;
            this._poll(conn, due.slice(0, 60)).finally(() => { this.polling = false; this.timer = setTimeout(tick, 5); });
        };
        tick();
    },

    stop() {
        clearTimeout(this.timer); this.timer = null; this.polling = false;
        clearInterval(this.ageT); this.ageT = null;
        Object.values(this.cells).forEach(c => c.el.classList.remove('stale'));
    },
    _resetPoll() { this._due = {}; this._status(); },
    _polled(w) { return w.kind === 'meter' || w.kind === 'led' || w.readback; },

    _op(w) { return { unit: w.unit, fn: w.fn, addr: w.addr, count: w.tab === 'reg' ? this.words(w.fmt) : 1 }; },

    _send(conn, ops) {
        // widgets of one batch are read one after another with a pause (slow devices ignore a request that follows at once):
        // the profile's "pause" (Modbus tab), at least DEFAULT_GAP ms when it is not set
        const gap_ms = +conn.gap > 0 ? +conn.gap : this.DEFAULT_GAP;
        const p = this.chain.then(() => App.api('/api/modbus/request', { json: { conn, ops, gap_ms } }));
        this.chain = p.catch(() => {});
        return p;
    },

    _poll(conn, ws) {
        return this._send(conn, ws.map(w => this._op(w))).then(d => {
            this._status();
            d.results.forEach((r, k) => this._got(ws[k], r));
        }).catch(e => {
            this._status(e.message);
            ws.forEach(w => { this._due[w.id] = performance.now() + Math.max(w.period, 1500); this._got(w, { ok: false, error: e.message }); });
        });
    },

    _got(w, r) {
        const c = this.cells[w.id];
        if (!c) return;
        c.err = r.ok ? '' : r.error || 'error';
        if (r.ok && r.values) {
            if (w.tab === 'reg') {
                try {
                    c.val = this.decode(w.fmt, r.values) * w.scale + (w.offset || 0); c.at = performance.now();
                    c.raw = r.values.length > 1 ? '0x' + r.values.map(v => v.toString(16).toUpperCase().padStart(4, '0')).join('') : r.values[0] + ' · 0x' + r.values[0].toString(16).toUpperCase().padStart(4, '0');
                    if (w.kind === 'meter') { c.min = c.min == null ? c.val : Math.min(c.min, c.val); c.max = c.max == null ? c.val : Math.max(c.max, c.val); c.hist.push(c.val); if (c.hist.length > this.HIST) c.hist.shift(); }
                } catch (e) { c.err = e.message; }
            } else { c.val = r.values[0] ? 1 : 0; c.at = performance.now(); }
        }
        this._show(c);
        this._status();
    },

    // ── Writing (explicit user action) ─────────────────────

    _write(c, op, apply) {
        const conn = this._conn();
        if (!conn) return toast('Pick a Modbus profile first', true);
        this._send(conn, [op]).then(d => {
            const r = d.results[0];
            if (!r.ok) throw new Error(r.error);
            c.err = ''; apply(); this._show(c); this._status();
            this._due[c.w.id] = 0;                      // read it back at once
        }).catch(e => { c.err = e.message; this._show(c); this._status(); toast(e.message, true); });
    },

    writeReg(c, v) {
        const w = c.w;
        v = Math.min(w.max, Math.max(w.min, v));
        let regs;
        try { regs = this.encode(w.fmt, (v - (w.offset || 0)) / w.scale); } catch (e) { return toast(e.message, true); }
        this._write(c, { unit: w.unit, fn: regs.length === 1 ? 6 : 16, addr: w.addr, values: regs }, () => { c.val = v; });
    },

    writeCoil(c, on) {
        this._write(c, { unit: c.w.unit, fn: 5, addr: c.w.addr, values: [on ? 1 : 0] }, () => { c.val = on ? 1 : 0; });
    },

    // ── Widget settings ────────────────────────────────────

    openCfg(id) {
        const w = this.widget(id);
        if (!w) return;
        this.cfgId = id;
        const f = (label, input, hint) => `<label class="mbp-f"><span>${label}</span>${input}</label>`;
        const num = (k, extra = '') => `<input class="input input-sm" data-k="${k}" type="number" ${extra}>`;
        const sel = (k, opts) => `<select class="input input-sm" data-k="${k}">${opts.map(([v, l]) => `<option value="${v}">${esc(l)}</option>`).join('')}</select>`;
        const reg = w.tab === 'reg';
        const fns = reg ? [[3, '03 Holding'], [4, '04 Input']] : [[1, '01 Coil'], [2, '02 Discrete input']];
        const el = this.$('mbp-cfg');
        el.hidden = false;
        el.innerHTML = `<div class="mbp-cfg-box"><div class="mbp-cfg-head"><b>Widget settings</b></div><div class="mbp-cfg-grid">
            ${f('Name', '<input class="input input-sm" data-k="name" maxlength="40" spellcheck="false">')}
            ${f('Type', sel('kind', this.KINDS[w.tab]))}
            ${f('Unit id', num('unit', 'min="0" max="255"'))}
            ${f(reg ? 'Register address' : 'Coil address', num('addr', 'min="0" max="65535"'))}
            ${w.kind === 'meter' || w.kind === 'led' ? f('Read function', sel('fn', fns)) : ''}
            ${reg ? f('Data type', sel('fmt', this.FORMATS)) : ''}
            ${reg ? f('Scale (× raw)', num('scale', 'step="any"')) : ''}
            ${reg ? f('Offset (+ after scale)', num('offset', 'step="any"')) : ''}
            ${reg ? f('Decimals', sel('dec', [[-1, 'auto (from scale)'], [0, '0'], [1, '1'], [2, '2'], [3, '3'], [4, '4'], [5, '5'], [6, '6']])) : ''}
            ${reg ? f('Unit text', '<input class="input input-sm" data-k="utext" maxlength="8" spellcheck="false">') : ''}
            ${w.kind === 'meter' ? f('Alarm below', num('alo', 'step="any" placeholder="off"')) + f('Alarm above', num('ahi', 'step="any" placeholder="off"')) + f('Size', sel('size', [[1, 'Normal'], [2, 'Wide (2 cells)']])) : ''}
            ${w.kind === 'slider' ? f('Minimum', num('min', 'step="any"')) + f('Maximum', num('max', 'step="any"')) : ''}
            ${f('Poll every, ms', num('period', 'min="50" step="50"'))}
            ${w.kind === 'slider' || w.kind === 'switch' ? '<label class="mbp-f mbp-chk"><input type="checkbox" data-k="readback"> <span>Read the value back</span></label>' : ''}
        </div><div class="mbp-cfg-foot">
            <button type="button" class="btn btn-ghost btn-sm hp-del" data-a="del"><i class="fa-regular fa-trash-can"></i> Delete</button>
            <button type="button" class="btn btn-ghost btn-sm" data-a="dup"><i class="fa-regular fa-clone"></i> Duplicate</button>
            <span class="spacer"></span>
            <button type="button" class="btn btn-ghost btn-sm" data-a="cancel">Cancel</button>
            <button type="button" class="btn btn-primary btn-sm" data-a="ok"><i class="fa-solid fa-check"></i> Apply</button>
        </div></div>`;
        el.querySelectorAll('[data-k]').forEach(i => {
            const v = w[i.dataset.k];
            if (i.type === 'checkbox') i.checked = !!v; else i.value = v;
        });
        el.querySelector('[data-k="kind"]').onchange = e => { this._applyCfg(w); w.kind = e.target.value; this.openCfg(id); };
        el.querySelector('[data-a="cancel"]').onclick = () => this.closeCfg();
        el.querySelector('[data-a="ok"]').onclick = () => { this._applyCfg(w); this.closeCfg(); this.save(); this.renderAll(); this._resetPoll(); };
        el.querySelector('[data-a="dup"]').onclick = () => {
            this._applyCfg(w);
            const n = { ...w, id: w.id + Math.floor(Math.random() * 1296).toString(36), name: w.name ? w.name + ' copy' : '' };
            this.data.widgets.push(n); this.closeCfg(); this.save(); this.renderAll();
        };
        el.querySelector('[data-a="del"]').onclick = () => {
            this.data.widgets = this.data.widgets.filter(x => x.id !== id);
            this.closeCfg(); this.save(); this.renderAll();
        };
    },

    _applyCfg(w) {
        this.$('mbp-cfg').querySelectorAll('[data-k]').forEach(i => {
            const k = i.dataset.k;
            if (i.type === 'checkbox') w[k] = i.checked;
            else if ((k === 'alo' || k === 'ahi') && i.value.trim() === '') w[k] = null;
            else if (i.type === 'number' || i.tagName === 'SELECT' && typeof w[k] === 'number') {
                const n = parseFloat(i.value);
                if (!isNaN(n)) w[k] = n;
            } else w[k] = i.value;
        });
        if (w.max <= w.min) w.max = w.min + 1;
        if (!w.scale) w.scale = 1;
        w.period = Math.max(50, w.period || 1000);
    },

    closeCfg() { this.cfgId = null; const el = this.$('mbp-cfg'); if (el) { el.hidden = true; el.textContent = ''; } },
};

// reopen after a page change
document.addEventListener('DOMContentLoaded', () => { if (MbPanel.state().open) MbPanel.open(); });
