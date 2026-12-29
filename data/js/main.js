const STALE_AFTER_MS = 10000;
const LIVE_SETTING = /(^|\.)(limit_low|limit_high|limit_low_on|limit_high_on|limit_hysteresis)$|^relay_(mode|source)$/;

const state = {
    status: null,
    config: null,
    histories: {},
    chartRange: {},
    expandedId: null,
    benchMode: false,
    limitDraft: {},
    lastUpdate: 0,
    formSnapshot: '',
    logs: [],
    filter: { cats: new Set(['alert', 'relay', 'sensor', 'network', 'system']), sensor: '', search: '', warnOnly: false },
    seenAlarmT: -1,
    holdTimer: null,
    tuningActive: false,
};

function $(id) { return document.getElementById(id); }
function sensors(s) { return (s && s.sensors) || []; }
function multiSensor(s) { return sensors(s).length > 1; }
function sensorView(s, sensor) { return Object.assign({}, s, sensor || {}, { active_plugin: sensor ? sensor.id : '' }); }
function sensorTitle(sensor) { return (sensor.screen && sensor.screen.title) || sensor.name; }
function configOf(id) { return state.config && (state.config.sensors || []).find(x => x.id === id); }

function showToast(message) {
    const toast = $('toast');
    toast.textContent = message;
    toast.hidden = false;
    clearTimeout(showToast.timer);
    showToast.timer = setTimeout(() => { toast.hidden = true; }, 3800);
}

function addLogLine(message) {
    if (!message || state.logs.includes(message)) return;
    state.logs.push(message);
    if (state.logs.length > 300) state.logs.shift();
    if (!$('tab-events').hidden) renderEventsTab();
}

// ---------------------------------------------------------------- theme (D3 Dark default + Light toggle)

function applyTheme(theme) {
    const t = theme === 'light' ? 'light' : 'dark';
    document.documentElement.dataset.theme = t;
    const lbl = $('theme-label');
    const ic = $('theme-icon');
    if (lbl) lbl.textContent = t === 'dark' ? 'Light' : 'Dark';
    if (ic) {
        ic.innerHTML = t === 'dark'
            ? '<circle cx="12" cy="12" r="4"/><path d="M12 2v2m0 16v2M4.93 4.93l1.41 1.41m11.32 11.32 1.41 1.41M2 12h2m16 0h2M4.93 19.07l1.41-1.41m11.32-11.32 1.41-1.41"/>'
            : '<path d="M21 12.79A9 9 0 1 1 11.21 3 7 7 0 0 0 21 12.79z"/>';
    }
    try { localStorage.setItem('esp-theme', t); } catch (e) {}
}

function initTheme() {
    const q = new URLSearchParams(location.search).get('theme');
    if (q === 'light' || q === 'dark') { applyTheme(q); return; }
    let saved = null;
    try { saved = localStorage.getItem('esp-theme'); } catch (e) {}
    applyTheme(saved || 'dark');
}

// ---------------------------------------------------------------- tabs & hash navigation

function selectTab(hash) {
    let [name, view] = (hash || '').split('/');
    if (!$(`tab-${name}`)) name = 'overview';
    if (name === 'overview' && view && view !== 'all') {
        state.expandedId = view;
        loadHistory(view);
    }
    document.querySelectorAll('.tabs button').forEach(b => b.setAttribute('aria-selected', String(b.dataset.tab === name)));
    document.querySelectorAll('.tab-panel').forEach(p => { p.hidden = p.id !== `tab-${name}`; });
    if (name === 'overview') renderAll();
    if (name === 'events') renderEventsTab();
    if (name === 'device' && state.status) renderDevice(state.status);
}

// ---------------------------------------------------------------- status & safety strip

function onStatus(data) {
    state.status = data;
    state.lastUpdate = Date.now();
    const list = sensors(data);
    if (list.length === 1 && state.expandedId !== list[0].id) {
        state.expandedId = list[0].id;
        loadHistory(list[0].id);
    }
    renderAll();
}

function isStale() {
    return !state.lastUpdate || Date.now() - state.lastUpdate > STALE_AFTER_MS;
}

const STATE_TEXT = { low: 'Below MIN', high: 'Above MAX' };

function sensorState(sensor) {
    const screen = sensor.screen || {};
    const lim = sensor.limits || {};
    if (screen.sensor_ok === false) return { cls: 'alarm', icon: 'plug', text: 'Fault' };
    if (lim.state && lim.state !== 'normal') return { cls: 'alarm', icon: 'alarm', text: STATE_TEXT[lim.state] || 'Alert' };
    if ((sensor.stats || []).some(x => x.key === 'leak')) return { cls: 'alarm', icon: 'alarm', text: 'Leak' };
    if (screen.kind === 'radiation' && screen.valid) {
        const avg = stat(sensor, 'dose_avg_5m');
        if (num(avg) && avg >= 0.2) return { cls: avg >= 10 ? 'alarm' : 'warn', icon: 'warn', text: avg >= 10 ? 'High' : 'Elevated' };
    }
    if (sensor.configured === false) return { cls: 'warn', icon: 'info', text: 'Setup' };
    return { cls: 'ok', icon: '', text: 'OK' };
}

function renderConnection() {
    const box = $('connection');
    const text = $('connection-text');
    if (!state.lastUpdate) {
        box.className = 'lamp';
        text.textContent = 'Connecting…';
        return;
    }
    const age = Math.round((Date.now() - state.lastUpdate) / 1000);
    if (isStale()) {
        box.className = 'lamp stale';
        text.textContent = `Offline · ${formatDuration(age)}`;
    } else {
        box.className = 'lamp live';
        text.textContent = age < 3 ? 'WS Live' : `Live · ${age}s`;
    }
}

function renderSafetyStrip(s) {
    const rLamp = $('safety-relay');
    const rSep = $('safety-relay-sep');
    const hasRelay = s && s.relay && s.relay.available;
    rLamp.hidden = !hasRelay;
    rSep.hidden = !hasRelay;
    if (hasRelay) {
        const tripped = s.relay.mode !== 'manual' && !s.relay.on && sensors(s).some(x => x.id === s.relay.source && x.limits && x.limits.state !== 'normal');
        rLamp.className = `lamp ${s.relay.on ? 'relay-on' : (tripped ? 'alarm' : '')}`;
        $('safety-relay-text').textContent = `J4: ${s.relay.on ? 'ON' : (tripped ? 'TRIPPED' : 'OFF')}`;
    }

    const list = sensors(s);
    const alarms = list.filter(x => sensorState(x).cls === 'alarm').length;
    const warns = list.filter(x => sensorState(x).cls === 'warn').length;
    const aLamp = $('safety-alerts');
    if (alarms) {
        aLamp.className = 'lamp alarm';
        $('safety-alerts-text').textContent = `${alarms} Alarm${alarms > 1 ? 's' : ''}`;
    } else if (warns) {
        aLamp.className = 'lamp warn';
        $('safety-alerts-text').textContent = `${warns} Warn`;
    } else {
        aLamp.className = 'lamp ok';
        $('safety-alerts-text').textContent = list.length ? `${list.length}/${list.length} OK` : 'No sensor';
    }

    const mqtt = $('safety-mqtt');
    const rssi = parseInt(s.wifi_signal, 10);
    mqtt.textContent = `MQTT ${s.mqtt_connected ? 'OK' : 'OFF'}${num(rssi) ? ` · ${rssi} dBm` : ''}`;
}

function renderHeader() {
    const s = state.status;
    const names = sensors(s).map(x => x.name);
    const name = (state.config && state.config.device_name) || names[0] || 'ESP Measurement Platform';
    $('device-title').textContent = name;
    document.title = name;
    if (s) {
        $('device-subtitle').textContent = [names.join(' · '), s.chip_id ? `ID ${s.chip_id}` : ''].filter(Boolean).join('  |  ');
        $('prov-left').textContent = `ESP Measurement Platform${s.chip_id ? ` · ID ${s.chip_id}` : ''}`;
        $('prov-right').textContent = [s.firmware_version ? `FW ${s.firmware_version}` : '', s.uptime ? `Up ${s.uptime}` : '', s.ip_address || ''].filter(Boolean).join(' · ');
    }
}

function renderAll() {
    renderConnection();
    renderHeader();
    const s = state.status;
    if (!s) return;
    renderSafetyStrip(s);
    document.body.classList.toggle('stale', isStale());
    if (!$('tab-overview').hidden && !state.tuningActive) renderOverview(s);
    if (!$('tab-device').hidden) renderDevice(s);
    if (!$('tab-events').hidden) renderEventsTab();
    else renderEventsBadge(s);
    sensors(s).forEach(x => document.querySelectorAll(`[data-unit-of="${x.id}"]`)
        .forEach(n => { n.textContent = (x.screen && x.screen.unit) || ''; }));
    if (!$('tab-settings').hidden && state.config) {
        document.querySelectorAll('.sensor-block').forEach(updateBlockSummary);
        updateRelaySourceView();
    }
}

// ---------------------------------------------------------------- alerts & relay bar

function alertCard(cls, iconName, title, detail, meta, action) {
    const card = el('div', `alert ${cls}`);
    const body = el('div', 'alert-body');
    body.appendChild(el('div', 'alert-title', title));
    if (detail) body.appendChild(el('div', 'alert-detail', detail));
    if (meta) body.appendChild(el('div', 'alert-meta', meta));
    const actions = el('div', 'alert-actions');
    if (action) actions.appendChild(action);
    card.append(icon(iconName), body, actions);
    return card;
}

function lastEventAge(s, titles) {
    const e = (s.events || []).find(ev => titles.includes(ev.title));
    return e && num(s.uptime_s) ? s.uptime_s - e.t : null;
}

function renderAlerts(s) {
    const slot = $('alert-slot');
    slot.innerHTML = '';
    if (isStale()) {
        slot.appendChild(alertCard('warn', 'warn', 'Connection to device lost',
            `Readings are ${formatDuration((Date.now() - state.lastUpdate) / 1000)} old. Reconnecting automatically.`));
    }
    if (s.configured === false) {
        const link = el('a', 'btn', 'Open Settings');
        link.href = '#settings';
        const any = sensors(s).length > 0;
        slot.appendChild(alertCard('warn', 'info', any ? 'Setup unfinished' : 'No sensor enabled',
            any ? 'Required sensor or MQTT settings are missing.' : 'Enable wired J2 sensors in Settings.', '', link));
    }
    const named = multiSensor(s);
    sensors(s).forEach(sensor => {
        const sv = sensorView(s, sensor);
        const screen = sv.screen;
        if (!screen) return;
        const who = named ? `${sensorTitle(sensor)}: ` : '';
        if (!screen.sensor_ok) {
            const age = lastEventAge(sv, ['SENSOR FAULT']);
            slot.appendChild(alertCard('alarm', 'plug', who + 'Sensor fault', FAULT_HINTS[sv.active_plugin] || 'Check sensor wiring.',
                age !== null ? `Since ${formatClock(new Date(Date.now() - age * 1000))}` : ''));
        }
        const limits = sv.limits || {};
        if (limits.state && limits.state !== 'normal') {
            const view = viewFor(screen);
            const below = limits.state === 'low';
            const limit = below ? limits.low : limits.high;
            let detail = `${fmt(screen.value, screen.decimals)} ${screen.unit} (${below ? '< MIN' : '> MAX'} ${fmt(limit, screen.decimals)} ${screen.unit}).`;
            if (sv.relay && sv.relay.available && sv.relay.mode !== 'manual' && sv.relay.source === sv.active_plugin) {
                detail += ` Relay J4 switched ${sv.relay.on ? 'ON' : 'OFF'} automatically.`;
            }
            const advice = view.advice[below ? 'low' : 'high'];
            if (advice) detail += ` ${advice}`;
            const age = lastEventAge(sv, ['MIN LIMIT!', 'MAX LIMIT!']);
            const since = age !== null ? `Since ${formatClock(new Date(Date.now() - age * 1000))}` : '';
            let action = null;
            if (limits.alert) {
                action = el('button', 'btn btn-quiet', 'Acknowledge');
                action.type = 'button';
                action.addEventListener('click', () => acknowledgeAlert(sv.active_plugin));
            }
            slot.appendChild(alertCard('alarm', 'alarm', `${who}${view.noun} ${below ? 'below' : 'above'} limit`, detail,
                [since, limits.alert ? '' : 'Acknowledged'].filter(Boolean).join(' · '), action));
        } else if (screen.kind === 'meter' && hasStat(sv, 'leak')) {
            slot.appendChild(alertCard('alarm', 'alarm', `${who}${medium(sv).noun} continuous flow (${fmt(stat(sv, 'continuous_h'))} h)`,
                'Flow detected every hour. Check taps, toilets and meter dial with valves shut.'));
        } else if (screen.kind === 'radiation' && screen.valid) {
            const avg = stat(sv, 'dose_avg_5m');
            if (num(avg) && avg >= 0.2) {
                slot.appendChild(alertCard(avg >= 10 ? 'alarm' : 'warn', 'warn', who + doseBand(avg).label,
                    `5-min avg ${fmt(avg, 2)} µSv/h (background 0.05–0.20). ${VIEWS.radiation.advice.high}`));
            }
        }
    });
}

function relayRule(s) {
    const relay = s.relay;
    if (relay.mode === 'manual') return 'Manual control — hold button to switch J4, or control via Home Assistant.';
    const sensor = sensors(s).find(x => x.id === relay.source);
    if (!sensor) return 'Follows alerts of an inactive sensor.';
    const name = multiSensor(s) ? sensorTitle(sensor) : 'reading';
    const unit = (sensor.screen && sensor.screen.unit) || '';
    const lim = sensor.limits || {};
    const d = sensor.screen ? sensor.screen.decimals : undefined;
    const v = x => `${fmt(x, d)}${unit ? ' ' + unit : ''}`;
    const low = num(lim.low), high = num(lim.high);
    const action = relay.mode === 'on_alarm' ? 'ON' : 'OFF';
    if (!low && !high) return `Follows ${name}, but no alert limit is enabled.`;
    const cond = low && high ? `outside ${fmt(lim.low, d)}–${v(lim.high)}` : low ? `< ${v(lim.low)}` : `> ${v(lim.high)}`;
    let text = `Turns ${action} while ${name} is ${cond}.`;
    if (sensor.screen && sensor.screen.sensor_ok === false) text += ' Holding state (sensor fault).';
    else if (lim.state && lim.state !== 'normal') text += ` Active trip (${lim.state.toUpperCase()}).`;
    return text;
}

function renderRelay(s) {
    const bar = $('relay-bar');
    const relay = s.relay;
    bar.hidden = !(relay && relay.available);
    if (bar.hidden) return;
    const auto = relay.mode !== 'manual';
    const tripped = auto && !relay.on && sensors(s).some(x => x.id === relay.source && x.limits && x.limits.state !== 'normal');
    const pill = $('relay-pill');
    pill.textContent = relay.on ? 'ON' : 'OFF';
    pill.className = `relay-pill${relay.on ? ' on' : (tripped ? ' tripped' : '')}`;
    bar.classList.toggle('is-on', !!relay.on);
    bar.classList.toggle('is-tripped', tripped);
    bar.classList.toggle('stale', isStale());

    const modeEl = $('relay-mode');
    modeEl.textContent = auto ? `AUTO · ${relay.source ? sensorTitle(sensors(s).find(x => x.id === relay.source) || { name: relay.source }) : ''}` : 'MANUAL';
    modeEl.className = `tag mode${auto ? ' auto' : ''}`;
    $('relay-rule').textContent = relayRule(s);

    const last = (s.events || []).find(e => e.title === 'RELAY ON' || e.title === 'RELAY OFF');
    const meta = [];
    if (last && num(s.uptime_s)) {
        meta.push(`Last ${last.title === 'RELAY ON' ? 'ON' : 'OFF'} ${formatClock(new Date(Date.now() - (s.uptime_s - last.t) * 1000))}`);
    }
    meta.push(`${relay.activations}× cycles`);
    $('relay-meta').textContent = meta.join(' · ');

    const holdBtn = $('relay-hold-btn');
    holdBtn.hidden = auto;
    holdBtn.disabled = isStale();
    holdBtn.classList.toggle('energized', !!relay.on);
    $('relay-hold-label').textContent = relay.on ? 'Hold to open (OFF)' : 'Hold to energize (ON)';
    $('relay-settings-link').hidden = !auto;
}

function setupRelayHold() {
    const btn = $('relay-hold-btn');
    const cancel = () => {
        btn.classList.remove('holding');
        clearTimeout(state.holdTimer);
        state.holdTimer = null;
    };
    const start = (e) => {
        if (btn.disabled || (e.button && e.button !== 0)) return;
        btn.classList.add('holding');
        clearTimeout(state.holdTimer);
        state.holdTimer = setTimeout(async () => {
            cancel();
            const curOn = !!(state.status && state.status.relay && state.status.relay.on);
            const target = curOn ? 'off' : 'on';
            if (navigator.vibrate) navigator.vibrate(25);
            try {
                await apiPost(`/relay?state=${target}`);
                showToast(`Relay J4 switched ${target.toUpperCase()}.`);
                setTimeout(requestStatus, 250);
            } catch (error) {
                showToast(`Relay not switched: ${error.message}`);
            }
        }, 600);
    };
    btn.addEventListener('pointerdown', start);
    btn.addEventListener('pointerup', cancel);
    btn.addEventListener('pointerleave', cancel);
    btn.addEventListener('pointercancel', cancel);
    btn.addEventListener('keydown', (e) => {
        if ((e.key === ' ' || e.key === 'Enter') && !e.repeat) { e.preventDefault(); start(e); }
    });
    btn.addEventListener('keyup', cancel);
}

// ---------------------------------------------------------------- C v2 Cabinet HUD

function microSpark(values, limits) {
    const pts = (values || []).filter(isNum);
    if (pts.length < 2) return null;
    const lim = [limits && limits.low, limits && limits.high].filter(isNum);
    let lo = Math.min(...pts, ...lim), hi = Math.max(...pts, ...lim);
    const pad = (hi - lo || 1) * 0.1;
    lo -= pad; hi += pad;
    const x = i => 2 + (i / (pts.length - 1)) * 93;
    const y = v => 37 - ((v - lo) / (hi - lo)) * 32;
    const d = pts.map((v, i) => `${x(i).toFixed(1)},${y(v).toFixed(1)}`).join(' ');
    const lastX = x(pts.length - 1).toFixed(1);
    const lastY = y(pts[pts.length - 1]).toFixed(1);
    const wrap = el('div', 'hud-spark');
    wrap.innerHTML = `<svg viewBox="0 0 100 40" preserveAspectRatio="none" aria-hidden="true"><polyline points="${d}"/><circle cx="${lastX}" cy="${lastY}" r="2.6" fill="var(--data)"/></svg>`;
    return wrap;
}

function benchPanel(sensor) {
    const screen = sensor.screen || {};
    const cfg = configOf(sensor.id);
    const poles = cfg && cfg.inputs ? cfg.inputs.map(i => `pole ${i.pole} (${i.name})`).join(' + ') : 'sensor terminals';
    const panel = el('div', 'bench-panel');
    const kv = el('div', 'bench-kv');
    const addKv = (k, v) => {
        const d = el('div');
        d.append(el('small', '', k), el('b', '', v || '—'));
        kv.appendChild(d);
    };
    addKv('Terminal', poles);
    addKv('Signal', screen.signal || '—');
    addKv('Raw', screen.raw || '—');
    const lastPulse = stat(sensor, 'last_pulse_s');
    if (sensor.id === 'pulse_meter' && num(lastPulse)) {
        addKv('Last Pulse', `${formatDuration(lastPulse)} ago`);
    } else {
        addKv('Status', screen.sensor_ok === false ? 'OPEN / FAULT' : 'OK');
    }
    panel.appendChild(kv);

    const actions = el('div', 'bench-actions');
    const rawMeters = stat(sensor, 'raw');
    const rawCm = num(rawMeters) ? rawMeters * 100 : parseFloat(screen.raw);
    const volts = stat(sensor, 'voltage');
    if ((sensor.id === 'analog_distance' || sensor.id === 'ultrasonic_distance') && num(rawCm) && screen.sensor_ok) {
        [['distance_empty', 'Capture Empty'], ['distance_full', 'Capture Full']].forEach(([key, label]) => {
            const b = el('button', 'micro-btn', `${label} (${rawCm.toFixed(1)} cm)`);
            b.type = 'button';
            b.addEventListener('click', (e) => { e.stopPropagation(); captureCal(sensor.id, key, rawCm.toFixed(1), label); });
            actions.appendChild(b);
        });
    } else if (sensor.id === 'analog_voltage' && num(volts) && screen.sensor_ok) {
        [['voltage_min', 'Capture Min V'], ['voltage_max', 'Capture Max V']].forEach(([key, label]) => {
            const b = el('button', 'micro-btn', `${label} (${volts.toFixed(2)} V)`);
            b.type = 'button';
            b.addEventListener('click', (e) => { e.stopPropagation(); captureCal(sensor.id, key, volts.toFixed(2), label); });
            actions.appendChild(b);
        });
    } else {
        const cfgLink = el('a', 'micro-btn', 'Sensor Settings →');
        cfgLink.href = '#settings';
        actions.appendChild(cfgLink);
    }
    panel.appendChild(actions);
    return panel;
}

async function captureCal(sensorId, paramKey, valStr, label) {
    const cfg = configOf(sensorId);
    if (!cfg) { showToast('Settings not loaded yet.'); return; }
    const ok = await askSheet({
        title: `${label}?`,
        body: `Save ${paramKey} = ${valStr} for ${cfg.name}. Takes effect after restart.`,
        okLabel: 'Save calibration',
    });
    if (!ok) return;
    try {
        await apiPost('/config', { [cfg.prefix + paramKey]: valStr });
        showToast(`Saved ${label} (${valStr}). Restart from Device tab to apply.`);
        await loadConfig();
    } catch (error) {
        showToast(`Calibration failed: ${error.message}`);
    }
}

function buildLiveTuner(sv, sensor, history, chartBox, zoneSlot) {
    const screen = sv.screen;
    const cfg = configOf(sensor.id);
    const { lo, hi } = sensorBounds(sv);
    const step = hi <= 1 ? 0.02 : hi <= 10 ? 0.1 : 1;
    const d = screen.decimals || (step < 1 ? 1 : 0);
    const curLim = sv.limits || {};
    const draft = state.limitDraft[sensor.id] || {
        lowOn: num(curLim.low),
        highOn: num(curLim.high),
        low: num(curLim.low) ? curLim.low : +(lo + (hi - lo) * 0.2).toFixed(d),
        high: num(curLim.high) ? curLim.high : +(lo + (hi - lo) * 0.85).toFixed(d),
        dirty: false,
    };
    state.limitDraft[sensor.id] = draft;

    const panel = el('div', 'tuner-panel');
    const head = el('div', 'tuner-head');
    head.appendChild(el('h2', '', 'Live Limit Tuner'));
    const tripsBadge = el('span', 'state-pill ok');
    head.appendChild(tripsBadge);
    panel.appendChild(head);

    const effLimits = () => ({
        low: draft.lowOn ? draft.low : null,
        high: draft.highOn ? draft.high : null,
        state: curLim.state,
    });

    const updatePreview = () => {
        const eff = effLimits();
        const vals = (history && history.values && history.values.length ? history.values : (screen.trend || [])).filter(isNum);
        const trips = vals.filter(v => (isNum(eff.low) && v < eff.low) || (isNum(eff.high) && v > eff.high)).length;
        tripsBadge.className = `state-pill ${trips ? 'alarm' : 'ok'}`;
        tripsBadge.textContent = trips ? `${trips}× in window` : '0 trips';
        if (zoneSlot) {
            zoneSlot.innerHTML = '';
            zoneSlot.appendChild(zoneBar(sv, eff));
        }
        renderSensorChart(sv, chartBox, eff);
    };

    const makeRow = (side, label) => {
        const onKey = `${side}On`;
        const row = el('div', 'slider-row');
        const top = el('div', 'slider-top');
        const toggle = el('label', 'check');
        const cb = document.createElement('input');
        cb.type = 'checkbox';
        cb.checked = !!draft[onKey];
        toggle.append(cb, document.createTextNode(label));
        const readout = el('code', '', draft[onKey] ? `${fmt(draft[side], d)} ${screen.unit}` : 'OFF');
        top.append(toggle, readout);

        const slider = document.createElement('input');
        slider.type = 'range';
        slider.min = lo;
        slider.max = hi;
        slider.step = step;
        slider.value = draft[side];
        slider.disabled = !draft[onKey];

        cb.addEventListener('change', () => {
            draft[onKey] = cb.checked;
            draft.dirty = true;
            slider.disabled = !cb.checked;
            readout.textContent = cb.checked ? `${fmt(draft[side], d)} ${screen.unit}` : 'OFF';
            applyBtn.disabled = false;
            updatePreview();
        });
        slider.addEventListener('pointerdown', () => { state.tuningActive = true; });
        slider.addEventListener('pointerup', () => { state.tuningActive = false; });
        slider.addEventListener('pointercancel', () => { state.tuningActive = false; });
        slider.addEventListener('change', () => { state.tuningActive = false; });
        slider.addEventListener('input', () => {
            draft[side] = parseFloat(slider.value);
            draft.dirty = true;
            readout.textContent = `${fmt(draft[side], d)} ${screen.unit}`;
            applyBtn.disabled = false;
            updatePreview();
        });
        row.append(top, slider);
        return row;
    };

    const showLow = (screen.kind !== 'radiation' && screen.kind !== 'meter') || draft.lowOn;
    if (showLow) panel.appendChild(makeRow('low', 'MIN Alert'));
    panel.appendChild(makeRow('high', 'MAX Alert'));

    const foot = el('div', 'tuner-actions');
    foot.appendChild(el('span', 'hint', 'Applies live (no reboot)'));
    const applyBtn = el('button', 'btn primary', 'Apply limits');
    applyBtn.type = 'button';
    applyBtn.disabled = !draft.dirty;
    applyBtn.addEventListener('click', async () => {
        if (!cfg) { showToast('Settings not loaded yet.'); return; }
        if (draft.lowOn && draft.highOn && draft.low >= draft.high) {
            showToast('MIN limit must be lower than MAX limit.');
            return;
        }
        const p = cfg.prefix;
        const payload = {
            [`${p}limit_low_on`]: draft.lowOn ? '1' : '0',
            [`${p}limit_high_on`]: draft.highOn ? '1' : '0',
            [`${p}limit_low`]: draft.lowOn ? String(draft.low) : '',
            [`${p}limit_high`]: draft.highOn ? String(draft.high) : '',
        };
        try {
            await apiPost('/config', payload);
            draft.dirty = false;
            applyBtn.disabled = true;
            showToast(`${sensorTitle(sensor)} limits applied live.`);
            await loadConfig();
            setTimeout(requestStatus, 250);
        } catch (error) {
            showToast(`Could not apply: ${error.message}`);
        }
    });
    foot.appendChild(applyBtn);
    panel.appendChild(foot);

    const vals = (history && history.values && history.values.length ? history.values : (screen.trend || [])).filter(isNum);
    const eff = effLimits();
    const trips = vals.filter(v => (isNum(eff.low) && v < eff.low) || (isNum(eff.high) && v > eff.high)).length;
    tripsBadge.className = `state-pill ${trips ? 'alarm' : 'ok'}`;
    tripsBadge.textContent = trips ? `${trips}× in window` : '0 trips';
    return panel;
}

function chartRangeFor(sensorId, screen) {
    return state.chartRange[sensorId] || (screen.kind === 'level' || screen.kind === 'meter' ? '24h' : 'live');
}

function renderSensorChart(sv, chartPanel, limOverride) {
    const screen = sv.screen;
    const sensorId = sv.active_plugin;
    const hist = state.histories[sensorId];
    const hasHistory = hist && hist.values && hist.values.length >= 2;
    let range = chartRangeFor(sensorId, screen);
    if (range === '24h' && !hasHistory && !state.chartRange[sensorId]) range = 'live';

    chartPanel.querySelectorAll('.segmented button').forEach(b => b.setAttribute('aria-pressed', String(b.dataset.range === range)));

    const is24h = range === '24h';
    const values = is24h ? (hasHistory ? hist.values : []) : (screen.trend || []);
    const step = is24h ? (hasHistory ? hist.stepSec : 900) : (screen.trend_bucket_s || 60);
    const span = Math.max(1, values.length - 1) * step;
    chartPanel.querySelector('.chart-title').textContent = is24h ? `Last ${formatDuration(span)}` : 'Live trend';
    chartPanel.querySelector('.chart-caption').textContent = values.length > 1 ? `${formatDuration(step)} / pt` : '';

    renderChart(chartPanel.querySelector('.chart'), {
        values,
        stepSec: step,
        unit: is24h && hist && hist.unit ? hist.unit : screen.unit,
        decimals: screen.decimals,
        limits: is24h && screen.kind === 'meter' ? {} : (limOverride || sv.limits || {}),
        bars: is24h && (screen.kind === 'radiation' || screen.kind === 'meter'),
        yMin: screen.scale_min,
        yMax: screen.kind === 'level' ? screen.scale_max : undefined,
        nonNegative: true,
        emptyText: !screen.sensor_ok ? 'No data during sensor fault'
            : is24h ? 'History builds up over the first hours after boot' : 'Collecting readings…',
    });

    const summary = chartPanel.querySelector('.summary-row');
    summary.innerHTML = '';
    const vals = values.filter(isNum);
    if (is24h && screen.kind === 'meter' && vals.length) {
        const sum = vals.reduce((a, b) => a + b, 0);
        [['Used', `${fmt(sum)} L`], ['Peak 15m', `${fmt(Math.max(...vals))} L`]].forEach(([label, text]) => {
            const item = el('div', 'muted', label);
            item.appendChild(el('b', '', text));
            summary.appendChild(item);
        });
    } else if (vals.length > 1) {
        const avg = vals.reduce((a, b) => a + b, 0) / vals.length;
        [['Min', Math.min(...vals)], ['Avg', avg], ['Max', Math.max(...vals)]].forEach(([label, v]) => {
            const item = el('div', 'muted', label);
            item.appendChild(el('b', '', `${fmt(v, screen.decimals)} ${screen.unit}`));
            summary.appendChild(item);
        });
    }
}

function buildHudCard(status, sensor, isSingle) {
    const sv = sensorView(status, sensor);
    const screen = sv.screen || {};
    const st = sensorState(sensor);
    const expanded = isSingle || state.expandedId === sensor.id;
    const hist = state.histories[sensor.id];
    const draft = state.limitDraft[sensor.id];
    const previewLim = draft && draft.dirty ? { low: draft.lowOn ? draft.low : null, high: draft.highOn ? draft.high : null, state: (sv.limits || {}).state } : sv.limits;

    const card = el('article', `hud-card ${st.cls}${expanded ? ' expanded' : (isSingle ? '' : ' clickable')}`);
    if (!expanded && !isSingle) {
        card.addEventListener('click', (e) => {
            if (e.target.closest('button, a, input')) return;
            state.expandedId = sensor.id;
            history.replaceState(null, '', `#overview/${sensor.id}`);
            loadHistory(sensor.id);
            renderAll();
        });
    }

    const head = el('div', 'hud-head');
    const titleWrap = el('div', 'hud-title-wrap');
    titleWrap.append(el('span', 'hud-code', sensorTitle(sensor)), el('span', 'hud-name', sensor.name));
    const headRight = el('div', 'hud-head-right');
    const pill = el('span', `state-pill ${st.cls}`);
    pill.append(el('span', 'led'), document.createTextNode(st.text));
    headRight.appendChild(pill);
    if (!isSingle) {
        const expBtn = el('button', `micro-btn${expanded ? ' on' : ''}`, expanded ? 'Collapse' : 'Expand');
        expBtn.type = 'button';
        expBtn.addEventListener('click', () => {
            state.expandedId = expanded ? null : sensor.id;
            const hash = state.expandedId ? `#overview/${state.expandedId}` : '#overview';
            if (location.hash !== hash) history.replaceState(null, '', hash);
            if (state.expandedId) loadHistory(state.expandedId);
            renderAll();
        });
        headRight.appendChild(expBtn);
    }
    head.append(titleWrap, headRight);
    card.appendChild(head);

    const hl = hudHeadline(sv);
    const heroRow = el('div', 'hud-hero-row');
    const valBlock = el('div');
    const valEl = el('div', 'hud-val', hl.text);
    if (hl.unit) valEl.appendChild(el('span', 'unit', hl.unit));
    valBlock.append(valEl, el('div', 'hud-sub', hudSubtitle(sv, hist)));
    heroRow.appendChild(valBlock);
    if (!expanded) {
        const spark = microSpark(screen.trend, sv.limits);
        if (spark) heroRow.appendChild(spark);
    }
    card.appendChild(heroRow);

    const zoneSlot = el('div');
    if (state.benchMode) zoneSlot.appendChild(benchPanel(sensor));
    else zoneSlot.appendChild(zoneBar(sv, previewLim));
    card.appendChild(zoneSlot);

    if (expanded) {
        const body = el('div', 'hud-expanded-body');
        const top = el('div', 'expand-top');
        const view = viewFor(screen);
        top.appendChild(view.detail(sv, hist));

        const tilesBox = el('div', 'tiles');
        view.tiles(sv).forEach(t => {
            const tile = el('div', `tile ${t.cls || ''}`);
            const value = el('div', 'tile-value', t.value);
            if (t.unit) value.appendChild(el('span', 'unit', t.unit));
            tile.append(el('div', 'tile-label', t.label), value);
            if (t.note) tile.appendChild(el('div', 'tile-note', t.note));
            tilesBox.appendChild(tile);
        });
        top.appendChild(tilesBox);
        body.appendChild(top);

        const bottom = el('div', 'expand-bottom');
        const chartPanel = el('div', 'chart-panel');
        const cHead = el('div', 'card-head');
        cHead.appendChild(el('h2', 'chart-title', 'Trend'));
        const seg = el('div', 'segmented');
        seg.setAttribute('role', 'group');
        seg.setAttribute('aria-label', 'Chart range');
        [['live', 'Live'], ['24h', '24 h']].forEach(([rKey, rLabel]) => {
            const b = el('button', '', rLabel);
            b.type = 'button';
            b.dataset.range = rKey;
            b.addEventListener('click', () => {
                state.chartRange[sensor.id] = rKey;
                if (rKey === '24h') loadHistory(sensor.id);
                renderSensorChart(sv, chartPanel, previewLim);
            });
            seg.appendChild(b);
        });
        cHead.appendChild(seg);
        const chartDiv = el('div', 'chart');
        const cFoot = el('div', 'chart-foot');
        cFoot.append(el('div', 'summary-row'), el('span', 'chart-caption muted small mono'));
        chartPanel.append(cHead, chartDiv, cFoot);

        bottom.append(chartPanel, buildLiveTuner(sv, sensor, hist, chartPanel, state.benchMode ? null : zoneSlot));
        body.appendChild(bottom);
        card.appendChild(body);
        requestAnimationFrame(() => renderSensorChart(sv, chartPanel, previewLim));
    }
    return card;
}

function renderOverview(status) {
    renderRelay(status);
    renderAlerts(status);
    const list = sensors(status);
    const grid = $('hud-grid');
    grid.innerHTML = '';
    const isSingle = list.length === 1;
    grid.classList.toggle('single', isSingle);
    if (!list.length) {
        grid.appendChild(el('article', 'card', '')).appendChild(el('div', 'skeleton', 'No sensor enabled yet — open Settings to enable wired J2 sensors.'));
    } else {
        list.forEach(sensor => grid.appendChild(buildHudCard(status, sensor, isSingle)));
    }
    renderLatestEvent(status);
}

function renderLatestEvent(s) {
    const link = $('latest-event');
    const latest = (s.events || [])[0];
    link.hidden = !latest;
    link.textContent = '';
    if (!latest) return;
    const [title] = EVENT_TEXT[latest.title] || [latest.title];
    const when = num(s.uptime_s) ? formatClock(new Date(Date.now() - (s.uptime_s - latest.t) * 1000)) : '';
    link.append(`Latest: ${title}${latest.detail ? ` (${latest.detail})` : ''} · ${when} `, el('b', '', 'Events ›'));
}

async function acknowledgeAlert(sensorId) {
    try {
        await apiPost('/alert/ack' + (sensorId ? `?sensor=${encodeURIComponent(sensorId)}` : ''));
        showToast('Alert acknowledged.');
        setTimeout(requestStatus, 250);
    } catch (error) {
        showToast(`Could not acknowledge: ${error.message}`);
    }
}

// ---------------------------------------------------------------- events tab

const EVENT_CAT = {
    'MIN LIMIT!': 'alert', 'MAX LIMIT!': 'alert', 'LIMIT CLEAR': 'alert',
    'RELAY ON': 'relay', 'RELAY OFF': 'relay',
    'SENSOR FAULT': 'sensor', 'SENSOR OK': 'sensor',
    'WIFI LOST': 'network', 'WIFI ONLINE': 'network', 'MQTT OFFLINE': 'network', 'MQTT ONLINE': 'network',
    'SYSTEM BOOT': 'system',
};
const LOG_LINE = /^(\d+)d (\d\d):(\d\d):(\d\d) \[(\w+)\] (.*)$/;

function deviceUptimeNow(s) {
    return num(s && s.uptime_s) ? s.uptime_s + (Date.now() - state.lastUpdate) / 1000 : null;
}

function timelineEntries(s) {
    const entries = (s.events || []).map(e => {
        const sensor = multiSensor(s) && sensors(s).find(x => e.detail.startsWith(`${sensorTitle(x)} `));
        return { t: e.t, kind: 'event', cat: EVENT_CAT[e.title] || 'system', raw: e,
            sensor: sensor ? sensor.id : '', detail: sensor ? e.detail.slice(sensorTitle(sensor).length + 1) : e.detail };
    });
    state.logs.forEach((line, i) => {
        const m = LOG_LINE.exec(line);
        const t = m ? +m[1] * 86400 + +m[2] * 3600 + +m[3] * 60 + +m[4] : null;
        const text = m ? m[6] : line;
        const sensor = sensors(s).find(x => text.includes(x.name) || text.includes(`${sensorTitle(x)} `));
        entries.push({ t, order: i, kind: 'log', cat: 'log', level: m ? m[5] : 'INFO', text, sensor: sensor ? sensor.id : '' });
    });
    return entries.sort((a, b) => (b.t ?? -1) - (a.t ?? -1) || (a.kind === 'event' ? -1 : 0) - (b.kind === 'event' ? -1 : 0)
        || (b.order ?? 0) - (a.order ?? 0));
}

function visibleEntries(s) {
    const f = state.filter;
    const q = f.search.trim().toLowerCase();
    return timelineEntries(s).filter(e => {
        if (!f.cats.has(e.cat)) return false;
        if (e.kind === 'log' && f.warnOnly && e.level === 'INFO') return false;
        if (f.sensor && e.sensor !== f.sensor) return false;
        if (q && !entryText(e).toLowerCase().includes(q)) return false;
        return true;
    });
}

function humanDetail(detail) {
    const who = { 'AUTO LIMIT': 'By alert rule', 'WEB UI': 'From web UI', MQTT: 'From Home Assistant / MQTT' };
    if (who[detail]) return who[detail];
    const m = /^([-\d.]+)([^<>\d]*)([<>])([-\d.]+)$/.exec(detail);
    return m ? `${m[1]}${m[2] ? ' ' + m[2] : ''} — limit ${m[4]}${m[2] ? ' ' + m[2] : ''}` : detail;
}

function entryTitle(e) { return e.kind === 'log' ? e.level : (EVENT_TEXT[e.raw.title] || [e.raw.title])[0]; }
function entryText(e) {
    const sensor = e.sensor && sensors(state.status).find(x => x.id === e.sensor);
    return [entryTitle(e), sensor ? sensorTitle(sensor) : '', e.kind === 'log' ? e.text : e.detail].filter(Boolean).join(' ');
}
function entryDate(e, now) { return e.t === null || now === null ? null : new Date(Date.now() - (now - e.t) * 1000); }

function renderEventsTab() {
    const s = state.status;
    if (!s) return;
    const select = $('events-sensor');
    select.hidden = !multiSensor(s);
    if (!select.hidden && select.options.length !== sensors(s).length + 1) {
        select.innerHTML = '';
        select.appendChild(new Option('All sensors', ''));
        sensors(s).forEach(x => select.appendChild(new Option(sensorTitle(x), x.id)));
        select.value = state.filter.sensor;
    }
    $('log-level-wrap').hidden = !state.filter.cats.has('log');
    document.querySelectorAll('.events-filters .chip').forEach(c => c.setAttribute('aria-pressed', String(state.filter.cats.has(c.dataset.cat))));

    const now = deviceUptimeNow(s);
    const entries = visibleEntries(s);
    const all = timelineEntries(s).length;
    $('events-count').textContent = entries.length === all ? `${all} entries` : `${entries.length} of ${all} entries`;
    const box = $('events-timeline');
    box.innerHTML = '';
    if (!entries.length) {
        box.appendChild(el('p', 'muted small', 'Nothing matches these filters.'));
        markEventsSeen(s);
        return;
    }
    let day = null, list = null;
    entries.forEach(e => {
        const date = entryDate(e, now);
        const label = date ? dayLabel(date) : 'Earlier';
        if (label !== day) {
            day = label;
            box.appendChild(el('h3', 'timeline-day', label));
            list = el('ul', 'timeline-list');
            box.appendChild(list);
        }
        list.appendChild(timelineRow(e, date));
    });
    markEventsSeen(s);
}

function dayLabel(date) {
    const today = new Date();
    const yesterday = new Date(Date.now() - 86400000);
    if (date.toDateString() === today.toDateString()) return 'Today';
    if (date.toDateString() === yesterday.toDateString()) return 'Yesterday';
    return date.toLocaleDateString([], { weekday: 'long', day: 'numeric', month: 'short' });
}

function timelineRow(e, date) {
    const sensor = !state.filter.sensor && e.sensor && sensors(state.status).find(x => x.id === e.sensor);
    const time = el('time', 'tl-time', date ? date.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit', second: '2-digit' }) : '');
    if (e.kind === 'log') {
        const li = el('li', `tl-row log ${e.level.toLowerCase()}`);
        const body = el('div', 'tl-body');
        body.append(el('span', `tl-level ${e.level.toLowerCase()}`, e.level), el('span', 'tl-log', e.text));
        li.append(el('span', 'tl-icon'), body, time);
        return li;
    }
    const [title, cls, iconName] = EVENT_TEXT[e.raw.title] || [e.raw.title, '', 'info'];
    const li = el('li', `tl-row ${cls}`);
    const body = el('div', 'tl-body');
    const head = el('div', 'tl-title');
    if (sensor) head.appendChild(el('span', 'tl-sensor', sensorTitle(sensor)));
    head.appendChild(document.createTextNode(title));
    body.append(head);
    if (e.detail) body.appendChild(el('div', 'tl-detail', humanDetail(e.detail)));
    const ic = el('span', 'tl-icon');
    ic.appendChild(icon(iconName));
    li.append(ic, body, time);
    return li;
}

function markEventsSeen(s) {
    const newest = (s.events || []).filter(e => ['alert', 'sensor'].includes(EVENT_CAT[e.title]) && e.title !== 'LIMIT CLEAR' && e.title !== 'SENSOR OK');
    if (newest.length) state.seenAlarmT = Math.max(state.seenAlarmT, ...newest.map(e => e.t));
    renderEventsBadge(s);
}

function renderEventsBadge(s) {
    const unseen = (s.events || []).filter(e => ['MIN LIMIT!', 'MAX LIMIT!', 'SENSOR FAULT'].includes(e.title) && e.t > state.seenAlarmT).length;
    const activeAlarm = sensors(s).some(x => sensorState(x).cls === 'alarm');
    const badge = $('events-badge');
    badge.hidden = !unseen || !$('tab-events').hidden;
    badge.classList.toggle('alarm', activeAlarm);
    badge.textContent = unseen;
    badge.setAttribute('aria-label', `${unseen} new alert events`);
}

function eventsAsText() {
    const s = state.status;
    const now = deviceUptimeNow(s);
    return visibleEntries(s).map(e => {
        const date = entryDate(e, now);
        return `${date ? `${date.toLocaleDateString()} ${date.toLocaleTimeString()}` : ''}\t${entryText(e)}`;
    }).join('\n');
}

function setupEventsTab() {
    document.querySelectorAll('.events-filters .chip').forEach(chip => chip.addEventListener('click', () => {
        const cats = state.filter.cats;
        if (cats.has(chip.dataset.cat)) cats.delete(chip.dataset.cat); else cats.add(chip.dataset.cat);
        renderEventsTab();
    }));
    $('events-sensor').addEventListener('change', (e) => { state.filter.sensor = e.target.value; renderEventsTab(); });
    $('events-search').addEventListener('input', (e) => { state.filter.search = e.target.value; renderEventsTab(); });
    $('log-warn-only').addEventListener('change', (e) => { state.filter.warnOnly = e.target.checked; renderEventsTab(); });
    $('events-copy').addEventListener('click', async () => {
        try { await navigator.clipboard.writeText(eventsAsText()); showToast('Copied.'); }
        catch (error) { showToast('Clipboard blocked; use Download.'); }
    });
    $('events-download').addEventListener('click', () => {
        const a = document.createElement('a');
        a.href = URL.createObjectURL(new Blob([eventsAsText()], { type: 'text/plain' }));
        a.download = `events-${(state.status && state.status.chip_id) || 'device'}.txt`;
        a.click();
        URL.revokeObjectURL(a.href);
    });
}

// ---------------------------------------------------------------- history

async function loadHistory(sensorId) {
    const target = sensorId || state.expandedId || (sensors(state.status)[0] && sensors(state.status)[0].id) || '';
    if (!target) return;
    try {
        const data = await apiGet(`/chart?sensor=${encodeURIComponent(target)}`);
        if (data.points && data.points.length) {
            state.histories[target] = { values: data.points, stepSec: data.span_seconds || 60, unit: data.unit || '' };
        }
    } catch (error) {}
    if (!$('tab-overview').hidden && !state.tuningActive) renderOverview(state.status);
}

// ---------------------------------------------------------------- device

function signalQuality(rssi) {
    if (!num(rssi) || rssi === 0) return 'no signal';
    if (rssi >= -60) return 'excellent';
    if (rssi >= -70) return 'good';
    if (rssi >= -80) return 'fair';
    return 'weak';
}

function renderDevice(s) {
    const rssi = parseInt(s.wifi_signal, 10);
    const rows = [
        ['Active sensors', sensors(s).map(x => x.name).join(', ') || '—'],
        ['WiFi network', s.wifi_network || '—'],
        ['WiFi signal', num(rssi) ? `${rssi} dBm (${signalQuality(rssi)})` : '—'],
        ['IP address', s.ip_address || '—'],
        ['MQTT broker', s.mqtt_connected ? 'Connected' : 'Disconnected'],
        ['Uptime', s.uptime || '—'],
        ['Free heap', num(s.free_heap) ? `${Math.round(s.free_heap / 1024)} KB` : '—'],
        ['Firmware', s.firmware_version || '—'],
        ['Device ID', s.chip_id || '—'],
        ['Errors / warnings', `${fmt(s.errors)} / ${fmt(s.warnings)}`],
    ];
    const dl = $('device-info');
    dl.innerHTML = '';
    rows.forEach(([k, v]) => {
        const item = el('div');
        item.append(el('dt', '', k), el('dd', '', v));
        dl.appendChild(item);
    });
}

// ---------------------------------------------------------------- settings

function renderSensorList(config) {
    const box = $('sensor-list');
    box.innerHTML = '';
    (config.sensors || []).forEach(sensor => box.appendChild(sensorBlock(sensor)));
    renderRelaySource();
}

function sensorBlock(sensor) {
    const block = el('section', 'sensor-block');
    block.dataset.sensor = sensor.id;
    block.dataset.inputs = (sensor.inputs || []).map(i => i.name).join(',');
    const head = el('div', 'sensor-block-head');
    const expand = el('button', 'sensor-expand');
    expand.type = 'button';
    expand.id = `sensor-head-${sensor.id}`;
    expand.setAttribute('aria-controls', `sensor-body-${sensor.id}`);
    const poles = (sensor.inputs || []).map(i => `pole ${i.pole} ${i.name}`).join(' + ');
    const text = el('span', 'sensor-expand-text');
    text.append(el('span', 'sensor-name', sensor.name), el('span', 'sensor-summary muted small'));
    const relayBadge = el('span', 'relay-badge', 'Drives J4');
    relayBadge.hidden = true;
    expand.append(el('span', 'chevron'), text, relayBadge, el('span', 'sensor-poles', poles || '—'));

    const sw = el('label', 'switch');
    const toggle = document.createElement('input');
    toggle.type = 'checkbox';
    toggle.className = 'sensor-toggle';
    toggle.checked = !!sensor.enabled;
    toggle.setAttribute('aria-label', `${sensor.name} enabled`);
    const slider = el('span', 'slider');
    slider.setAttribute('aria-hidden', 'true');
    sw.append(toggle, slider, el('b', 'switch-state'));
    head.append(expand, sw);
    block.appendChild(head);

    const body = el('div', 'sensor-block-body');
    body.id = `sensor-body-${sensor.id}`;
    body.setAttribute('role', 'region');
    body.setAttribute('aria-labelledby', expand.id);
    const params = el('div', 'field-grid');
    (sensor.params || []).forEach(p => params.appendChild(paramField(sensor.prefix, p)));
    if (!(sensor.params || []).length) params.appendChild(el('p', 'muted small', 'No extra settings.'));
    body.append(params, alertRows(sensor));
    const topic = el('small', 'hint');
    topic.append('MQTT topic: ', el('code', 'sensor-topic', sensor.topic));
    body.appendChild(topic);
    block.appendChild(body);

    toggle.addEventListener('change', () => {
        setExpanded(block, toggle.checked);
        syncSensorBlock(block);
        renderRelaySource();
        onFormInput();
    });
    expand.addEventListener('click', () => setExpanded(block, expand.getAttribute('aria-expanded') !== 'true'));
    const missing = sensor.enabled && (sensor.params || []).some(p => p.required && (p.value === undefined || p.value === ''));
    setExpanded(block, missing);
    syncSensorBlock(block);
    return block;
}

function setExpanded(block, open) {
    block.querySelector('.sensor-expand').setAttribute('aria-expanded', String(open));
    block.querySelector('.sensor-block-body').hidden = !open;
    block.classList.toggle('open', open);
}

function syncSensorBlock(block) {
    const on = block.querySelector('.sensor-toggle').checked;
    block.classList.toggle('off', !on);
    block.querySelector('.switch-state').textContent = on ? 'ON' : 'OFF';
    block.querySelectorAll('.sensor-block-body input, .sensor-block-body select').forEach(i => { i.disabled = !on; });
    updateBlockSummary(block);
}

function updateBlockSummary(block) {
    const out = block.querySelector('.sensor-summary');
    if (!block.querySelector('.sensor-toggle').checked) { out.textContent = 'Off'; return; }
    const wrap = block.querySelector('.alert-rows');
    const p = wrap.dataset.prefix;
    const unit = (wrap.querySelector('.limit-unit') || {}).textContent || '';
    const parts = ['low', 'high'].filter(n => wrap.querySelector(`[data-switch="${p}limit_${n}_on"]`).checked)
        .map(n => `${n} ${wrap.querySelector(`[name="${p}limit_${n}"]`).value || '?'}${unit ? ' ' + unit : ''}`);
    const error = block.querySelector('.limit-error:not([hidden])') || block.querySelector(':invalid');
    out.textContent = error ? 'Needs attention' : parts.length ? `Limits: ${parts.join(', ')}` : 'No limits';
    out.classList.toggle('needs', !!error);
}

function paramField(prefix, p) {
    const key = prefix + p.key;
    const field = el('div', 'field');
    const label = el('label', '', p.label + (p.required ? ' *' : ''));
    label.htmlFor = `param-${key}`;
    const current = p.value !== undefined && p.value !== '' ? p.value : (p.default || '');
    let input;
    if (p.type === 'select') {
        input = document.createElement('select');
        (p.options || []).forEach(o => input.appendChild(new Option(o.label, o.value, false, o.value === current)));
        if (p.presets) {
            input.dataset.presets = JSON.stringify(p.presets);
            input.dataset.prefix = prefix;
            input.addEventListener('change', () => applyPreset(input));
        }
    } else {
        input = document.createElement('input');
        input.type = p.type || 'text';
        input.value = current;
        if (input.type === 'number') input.step = 'any';
    }
    input.id = `param-${key}`;
    input.name = key;
    if (p.required) input.required = true;
    field.append(label, input);
    const hint = el('small', 'hint', [PARAM_HINTS[p.key], p.default && p.type !== 'select' ? `Default: ${p.default}` : ''].filter(Boolean).join(' '));
    hint.dataset.defaultText = hint.textContent;
    field.appendChild(hint);
    return field;
}

function alertRows(sensor) {
    const lim = sensor.limits || {};
    const k = (name) => sensor.prefix + name;
    const wrap = el('div', 'alert-rows');
    wrap.dataset.prefix = sensor.prefix;
    const unit = () => { const u = el('span', 'limit-unit'); u.dataset.unitOf = sensor.id; return u; };
    const row = (name, label, hint, value, on) => {
        const r = el('div', 'alert-row');
        const sw = el('label', 'switch');
        const cb = document.createElement('input');
        cb.type = 'checkbox';
        cb.dataset.switch = k(`${name}_on`);
        cb.checked = on === '1';
        const stateEl = el('b', 'switch-state');
        const text = el('span', 'switch-label', `${label} `);
        text.appendChild(stateEl);
        sw.append(cb, el('span', 'slider'), text);
        const iu = el('div', 'input-unit');
        const input = document.createElement('input');
        input.type = 'number';
        input.step = 'any';
        input.name = k(name);
        input.value = value || '';
        input.setAttribute('aria-label', `${sensor.name} ${label}`);
        iu.append(input, unit());
        r.append(sw, iu, el('small', 'hint', hint));
        return r;
    };
    wrap.appendChild(el('span', 'row-label', 'Alert limits (live, no restart)'));
    wrap.appendChild(row('limit_low', 'Low alert', 'Triggers below this value.', lim.low, lim.low_on));
    wrap.appendChild(row('limit_high', 'High alert', 'Triggers above this value.', lim.high, lim.high_on));
    const r = el('div', 'alert-row');
    r.appendChild(el('span', 'row-label', 'Clear margin'));
    const iu = el('div', 'input-unit');
    const h = document.createElement('input');
    h.type = 'number';
    h.step = 'any';
    h.min = '0';
    h.placeholder = '0';
    h.name = k('limit_hysteresis');
    h.value = lim.hysteresis || '';
    h.setAttribute('aria-label', `${sensor.name} clear margin`);
    iu.append(h, unit());
    r.append(iu, el('small', 'hint', 'Hysteresis band before an active alert clears.'));
    wrap.appendChild(r);
    const err = el('div', 'field-error limit-error');
    err.hidden = true;
    wrap.appendChild(err);
    return wrap;
}

function enabledBlocks() {
    return [...document.querySelectorAll('.sensor-block')].filter(b => b.querySelector('.sensor-toggle').checked);
}

function renderRelaySource() {
    const list = $('relay-source-list');
    const checked = list.querySelector('input:checked');
    const current = checked ? checked.value : (state.config && state.config.relay_source) || '';
    const blocks = enabledBlocks();
    const chosen = blocks.some(b => b.dataset.sensor === current) ? current : (blocks[0] && blocks[0].dataset.sensor);
    list.innerHTML = '';
    blocks.forEach(b => {
        const sensor = state.config.sensors.find(x => x.id === b.dataset.sensor);
        const label = el('label', 'choice');
        const radio = document.createElement('input');
        radio.type = 'radio';
        radio.name = 'relay_source';
        radio.value = sensor.id;
        radio.checked = sensor.id === chosen;
        const text = el('span');
        text.append(el('b', '', sensor.name), el('small', 'relay-source-alerts', b.querySelector('.sensor-summary').textContent));
        label.append(radio, text);
        list.appendChild(label);
    });
    if (!blocks.length) list.appendChild(el('p', 'muted small', 'Enable a sensor first.'));
    updateRelaySourceView();
}

function relaySourceId() {
    const r = document.querySelector('input[name="relay_source"]:checked');
    return r ? r.value : '';
}

function updateRelaySourceView() {
    const mode = document.querySelector('input[name="relay_mode"]:checked');
    const auto = !!mode && mode.value !== 'manual';
    $('relay-source-field').hidden = !auto;
    document.querySelectorAll('.sensor-block').forEach(b => {
        b.querySelector('.relay-badge').hidden = !auto || b.dataset.sensor !== relaySourceId();
    });
    document.querySelectorAll('#relay-source-list label').forEach(l => {
        const block = document.querySelector(`.sensor-block[data-sensor="${l.querySelector('input').value}"]`);
        if (block) l.querySelector('.relay-source-alerts').textContent = block.querySelector('.sensor-summary').textContent;
    });
}

function presetOf(select) {
    const presets = JSON.parse(select.dataset.presets || '{}');
    const option = select.options[select.selectedIndex];
    return { values: presets[select.value] || null, label: option ? option.text : '' };
}

function applyPreset(select) {
    const { values } = presetOf(select);
    if (!values) return;
    Object.entries(values).forEach(([key, value]) => {
        const input = $(`param-${select.dataset.prefix || ''}${key}`);
        if (input) input.value = value;
    });
    onFormInput();
}

function updatePresetHints() {
    document.querySelectorAll('#sensor-list select[data-presets]').forEach(select => {
        const { values, label } = presetOf(select);
        const all = JSON.parse(select.dataset.presets || '{}');
        const keys = new Set(Object.values(all).flatMap(v => Object.keys(v)));
        keys.forEach(key => {
            const input = $(`param-${select.dataset.prefix || ''}${key}`);
            if (!input) return;
            const hint = input.parentElement.querySelector('.hint');
            hint.innerHTML = '';
            if (!values || values[key] === undefined) { hint.textContent = hint.dataset.defaultText || ''; return; }
            const same = parseFloat(input.value) === parseFloat(values[key]) || input.value === values[key];
            if (same) { hint.textContent = values[key] === '0' ? `No published ${label} value: off` : `${label} preset`; return; }
            hint.append(`Modified from ${label} (${values[key]}). `);
            const reset = el('a', '', 'Reset');
            reset.href = '#';
            reset.addEventListener('click', (e) => { e.preventDefault(); input.value = values[key]; onFormInput(); });
            hint.appendChild(reset);
        });
    });
}

function formValues() {
    const values = {};
    for (const [k, v] of new FormData($('config-form')).entries()) values[k] = v;
    document.querySelectorAll('[data-switch]').forEach(sw => { if (!sw.disabled) values[sw.dataset.switch] = sw.checked ? '1' : '0'; });
    values.sensors = enabledBlocks().map(b => b.dataset.sensor).join(',');
    return values;
}

function renderAlertSwitches() {
    document.querySelectorAll('[data-switch]').forEach(sw => {
        const row = sw.closest('.alert-row');
        row.classList.toggle('off', !sw.checked);
        row.querySelector('.switch-state').textContent = sw.checked ? 'ON' : 'OFF';
        row.querySelector('input[type="number"]').required = sw.checked && !sw.disabled;
    });
    const mode = document.querySelector('input[name="relay_mode"]:checked');
    const source = document.querySelector(`.sensor-block[data-sensor="${relaySourceId()}"]`);
    const anyOn = source && [...source.querySelectorAll('[data-switch]')].some(sw => sw.checked);
    $('relay-mode-warning').hidden = !!anyOn || !source || !mode || mode.value === 'manual' || $('relay-settings').hidden;
}

function markClean() {
    state.formSnapshot = JSON.stringify(formValues());
    $('save-bar').hidden = true;
}

function onFormInput() {
    const cur = formValues();
    const before = JSON.parse(state.formSnapshot || '{}');
    const dirty = JSON.stringify(cur) !== state.formSnapshot;
    const needsRestart = Object.keys(cur).some(k => !LIVE_SETTING.test(k) && cur[k] !== before[k]);
    $('save-bar').hidden = !dirty;
    $('save-text').textContent = needsRestart ? 'Unsaved changes · Restart required' : 'Unsaved changes · Applies live';
    renderAlertSwitches();
    updatePresetHints();
    validateSensors();
    document.querySelectorAll('.sensor-block').forEach(updateBlockSummary);
    updateRelaySourceView();
}

function validateSensors() {
    let ok = true;
    const used = {};
    enabledBlocks().forEach(block => {
        const wrap = block.querySelector('.alert-rows');
        const p = wrap.dataset.prefix;
        const on = (n) => wrap.querySelector(`[data-switch="${p}${n}_on"]`).checked;
        const val = (n) => parseFloat(wrap.querySelector(`[name="${p}${n}"]`).value);
        let message = '';
        if (on('limit_low') && !num(val('limit_low'))) message = 'Enter a low alert value, or switch it off.';
        else if (on('limit_high') && !num(val('limit_high'))) message = 'Enter a high alert value, or switch it off.';
        else if (on('limit_low') && on('limit_high') && val('limit_low') >= val('limit_high')) message = 'Low alert must be below high alert.';
        (block.dataset.inputs || '').split(',').filter(Boolean).forEach(input => {
            if (used[input]) message = `Pole conflict on ${input} with ${used[input]}.`;
            else used[input] = block.querySelector('.sensor-name').textContent;
        });
        const error = wrap.querySelector('.limit-error');
        error.hidden = !message;
        error.textContent = message;
        ok = ok && !message;
    });
    return ok;
}

async function loadConfig() {
    const config = await apiGet('/config');
    state.config = config;
    const set = (id, v) => { $(id).value = v || ''; };
    set('device-name', config.device_name);
    set('mqtt-host', config.mqtt_host);
    set('mqtt-port', config.mqtt_port || '1883');
    set('mqtt-user', config.mqtt_user);
    $('mqtt-pass').value = '';
    $('mqtt-pass').placeholder = config.mqtt_pass_set ? 'Unchanged (leave empty to keep)' : 'No password';
    set('mqtt-device', config.mqtt_device);
    const mode = document.querySelector(`input[name="relay_mode"][value="${config.relay_mode || 'manual'}"]`);
    if (mode) mode.checked = true;
    $('relay-settings').hidden = !config.relay_available;
    $('relay-source-list').innerHTML = '';
    renderSensorList(config);
    renderTopics();
    markClean();
    renderAlertSwitches();
    validateSensors();
    renderHeader();
    if (state.status) renderAll();
}

function renderTopics() {
    const device = $('mqtt-device').value.trim() || (state.config && state.config.chip_id ? `esp_${state.config.chip_id}` : '<device>');
    const ids = enabledBlocks().map(b => b.dataset.sensor);
    $('mqtt-topics').textContent = ids.length ? ids.map(id => `${device}/stat/${id}`).join(', ') : 'Enable a sensor first.';
    document.querySelectorAll('.sensor-block').forEach(b => { b.querySelector('.sensor-topic').textContent = `${device}/stat/${b.dataset.sensor}`; });
}

async function saveConfig(event) {
    event.preventDefault();
    const form = $('config-form');
    const ok = validateSensors();
    enabledBlocks().forEach(b => {
        if (b.querySelector(':invalid') || b.querySelector('.limit-error:not([hidden])')) setExpanded(b, true);
    });
    if (!ok || !form.reportValidity()) return;
    const values = formValues();
    const before = JSON.parse(state.formSnapshot || '{}');
    const needsRestart = Object.keys(values).some(k => !LIVE_SETTING.test(k) && values[k] !== before[k]);
    try {
        await apiPost('/config', values);
        markClean();
        state.limitDraft = {};
        if (needsRestart) {
            const reboot = await askSheet({
                title: 'Saved — restart now?',
                body: 'Sensor and MQTT changes take effect after restarting the node.',
                okLabel: 'Restart now',
            });
            if (reboot) {
                await apiPost('/restart');
                showToast('Restarting… reconnecting automatically.');
            }
        } else {
            showToast('Saved and applied live.');
        }
        await loadConfig();
        setTimeout(requestStatus, 250);
    } catch (error) {
        showToast(`Not saved: ${error.message}`);
    }
}

// ---------------------------------------------------------------- start

document.addEventListener('DOMContentLoaded', () => {
    initTheme();
    $('theme-toggle').addEventListener('click', () => {
        applyTheme(document.documentElement.dataset.theme === 'dark' ? 'light' : 'dark');
    });
    $('bench-toggle').addEventListener('click', () => {
        state.benchMode = !state.benchMode;
        $('bench-toggle').setAttribute('aria-pressed', String(state.benchMode));
        if (state.status) renderOverview(state.status);
    });

    document.querySelectorAll('.tabs button').forEach(b => b.addEventListener('click', () => {
        history.replaceState(null, '', `#${b.dataset.tab}`);
        selectTab(b.dataset.tab);
    }));
    window.addEventListener('hashchange', () => selectTab(location.hash.slice(1)));
    document.addEventListener('change', (e) => { if (e.target.matches('[data-switch], input[name="relay_mode"], input[name="relay_source"]')) onFormInput(); });
    selectTab(location.hash.slice(1) || 'overview');

    setupRelayHold();
    setupEventsTab();
    $('config-form').addEventListener('submit', saveConfig);
    $('config-form').addEventListener('input', onFormInput);
    $('discard-btn').addEventListener('click', () => loadConfig().catch(() => {}));
    $('mqtt-device').addEventListener('input', renderTopics);
    $('sensor-list').addEventListener('change', renderTopics);
    $('upload-btn').addEventListener('click', uploadBinary);
    $('upload-file').addEventListener('change', (e) => {
        const file = e.target.files[0];
        $('upload-name').textContent = file ? `${file.name} (${Math.round(file.size / 1024)} KB)` : 'No file chosen';
        $('upload-btn').disabled = !file;
    });
    $('restart-btn').addEventListener('click', restartDevice);
    $('reset-btn').addEventListener('click', resetDevice);

    let resizeTimer;
    window.addEventListener('resize', () => { clearTimeout(resizeTimer); resizeTimer = setTimeout(renderAll, 150); });
    setInterval(renderConnection, 1000);
    setInterval(() => { if (isStale()) renderAll(); }, 5000);
    setInterval(() => { if (state.expandedId) loadHistory(state.expandedId); }, 60000);

    connect();
    pollStatus();
    loadConfig().catch(error => showToast(`Could not load settings: ${error.message}`));
});
