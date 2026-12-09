const ICONS = {
    ok: 'M20 6 9 17l-5-5',
    alarm: 'M12 9v4m0 4h.01M10.3 3.9 1.8 18a2 2 0 0 0 1.7 3h17a2 2 0 0 0 1.7-3L13.7 3.9a2 2 0 0 0-3.4 0z',
    warn: 'M12 8v5m0 3h.01M12 2a10 10 0 1 0 0 20 10 10 0 0 0 0-20z',
    info: 'M12 16v-4m0-4h.01M12 2a10 10 0 1 0 0 20 10 10 0 0 0 0-20z',
    down: 'M12 5v14m-6-6 6 6 6-6',
    up: 'M12 19V5m-6 6 6-6 6 6',
    steady: 'M5 12h14',
    plug: 'M9 2v6m6-6v6M6 8h12v4a6 6 0 0 1-12 0zm6 10v4',
    clock: 'M12 6v6l4 2M12 2a10 10 0 1 0 0 20 10 10 0 0 0 0-20z',
};

function icon(name) {
    const svg = svgEl('svg', { viewBox: '0 0 24 24', class: 'icon', fill: 'none', stroke: 'currentColor',
        'stroke-width': 2, 'stroke-linecap': 'round', 'stroke-linejoin': 'round', 'aria-hidden': 'true' });
    svg.appendChild(svgEl('path', { d: ICONS[name] || ICONS.info }));
    return svg;
}

function el(tag, className, text) {
    const node = document.createElement(tag);
    if (className) node.className = className;
    if (text !== undefined) node.textContent = text;
    return node;
}

function num(v) { return isNum(v); }

function unitLabel(u) {
    return u === 'uSv/h' ? 'µSv/h' : (u || '');
}

function fmt(v, decimals = 0) {
    if (!num(v)) return '—';
    return Number(v).toLocaleString(undefined, { minimumFractionDigits: decimals, maximumFractionDigits: decimals });
}

function stat(data, key) {
    const entry = (data.stats || []).find(s => s.key === key);
    return entry ? entry.numeric : undefined;
}

function statText(data, key) {
    const entry = (data.stats || []).find(s => s.key === key);
    return entry ? entry.value : undefined;
}

function hasStat(data, key) {
    return (data.stats || []).some(s => s.key === key);
}

function formatEta(hours) {
    if (hours < 1) return `${Math.max(1, Math.round(hours * 60))} min`;
    if (hours < 48) return `${Math.floor(hours)} h ${Math.round((hours % 1) * 60)} min`;
    return `${Math.floor(hours / 24)} d ${Math.round(hours % 24)} h`;
}

function formatClock(date) {
    const sameDay = date.toDateString() === new Date().toDateString();
    const time = date.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' });
    return sameDay ? time : `${date.toLocaleDateString([], { weekday: 'short' })} ${time}`;
}

function stateLine(cls, iconName, text) {
    const line = el('div', `state-line ${cls}`);
    line.append(icon(iconName), el('span', '', text));
    return line;
}

const PARAM_HINTS = {
    meter_reading_m3: 'The dial, red pointers included. Saving a new value restarts the count from it.',
    meter_leak_hours: 'Hours in a row with something flowing before the leak alert.',
    meter_medium: 'Picks the Home Assistant device class (water and gas go to the Energy dashboard) and the names.',
};

const FAULT_HINTS = {
    analog_distance: 'No 4–20 mA loop current. Check the probe wiring and +24 V supply; if shorted, the PTC fuse needs a minute to cool.',
    ultrasonic_distance: 'No echo received. Check TRIG/ECHO wiring and ensure nothing blocks the sensor face.',
    analog_voltage: 'Input outside sensor range. Check the 0–10 V sensor wiring and supply.',
    radiation_counter: 'No pulses for 5 minutes. Check the HV supply and detector pulse wire.',
    pulse_meter: 'Check the pulse wire and ground; on the optical dial reader, the red LED must toggle once per wheel turn.',
};

function limitState(data) {
    const limits = data.limits || {};
    if (limits.state === 'low') return { cls: 'alarm', text: `Below MIN (${fmt(limits.low, data.screen.decimals)} ${data.screen.unit})` };
    if (limits.state === 'high') return { cls: 'alarm', text: `Above MAX (${fmt(limits.high, data.screen.decimals)} ${data.screen.unit})` };
    if (num(limits.low) || num(limits.high)) {
        const range = num(limits.low) && num(limits.high)
            ? `${fmt(limits.low, data.screen.decimals)}–${fmt(limits.high, data.screen.decimals)} ${data.screen.unit}`
            : num(limits.low) ? `≥ ${fmt(limits.low, data.screen.decimals)} ${data.screen.unit}` : `≤ ${fmt(limits.high, data.screen.decimals)} ${data.screen.unit}`;
        return { cls: 'ok', text: `Within limits (${range})` };
    }
    return { cls: 'ok', text: 'Normal' };
}

function sensorStateLine(data) {
    const screen = data.screen;
    if (!screen.sensor_ok) return stateLine('alarm', 'plug', 'Sensor fault — reading unavailable');
    if (!screen.valid) return stateLine('warn', 'clock', 'Warming up — first valid reading soon');
    const s = limitState(data);
    return stateLine(s.cls, s.cls === 'ok' ? 'ok' : 'alarm', s.text);
}

// ---------------------------------------------------------------- C v2 high-visibility zone bar

function sensorBounds(data, limOverride) {
    const screen = data.screen || {};
    const lim = limOverride || data.limits || {};
    const pts = [screen.value, screen.low_24h, screen.high_24h, lim.low, lim.high].filter(num);
    let lo = num(screen.scale_min) ? screen.scale_min : (pts.length ? Math.min(0, ...pts) : 0);
    let hi = num(screen.scale_max) ? screen.scale_max : (pts.length ? Math.max(...pts) * 1.25 : 100);
    if (screen.kind === 'radiation') {
        lo = 0;
        hi = Math.max(0.5, ...(pts.length ? pts : [0.5])) * 1.15;
    } else if (screen.kind === 'meter') {
        lo = 0;
        hi = Math.max(10, ...(pts.length ? pts : [10])) * 1.15;
    }
    if (!(hi > lo)) hi = lo + 1;
    return { lo, hi };
}

function zoneBar(data, limOverride) {
    const screen = data.screen || {};
    const lim = limOverride || data.limits || {};
    const { lo, hi } = sensorBounds(data, lim);
    const pct = v => Math.max(0, Math.min(100, ((v - lo) / (hi - lo)) * 100));

    const wrap = el('div', 'zone-wrap');
    const track = el('div', 'zone-track');
    track.title = 'Green: normal band · Red/Orange: alert zones · Lime bar: 24 h range · Needle: live';

    if (screen.kind === 'radiation') {
        const bgEnd = pct(0.2);
        const hiLim = num(lim.high) ? pct(lim.high) : pct(10);
        const warnEnd = Math.max(bgEnd, hiLim);
        if (bgEnd > 0) {
            const s = el('div', 'zone-seg ok');
            s.style.width = `${bgEnd.toFixed(1)}%`;
            track.appendChild(s);
        }
        if (warnEnd > bgEnd) {
            const s = el('div', 'zone-seg warn');
            s.style.width = `${(warnEnd - bgEnd).toFixed(1)}%`;
            track.appendChild(s);
        }
        if (warnEnd < 100) {
            const s = el('div', 'zone-seg alarm');
            s.style.width = `${(100 - warnEnd).toFixed(1)}%`;
            track.appendChild(s);
        }
        if (num(lim.high)) {
            const t = el('div', 'zone-tick');
            t.style.left = `calc(${pct(lim.high).toFixed(1)}% - 1px)`;
            track.appendChild(t);
        }
    } else {
        const loP = num(lim.low) ? pct(lim.low) : 0;
        const hiP = num(lim.high) ? pct(lim.high) : 100;
        if (loP > 0) {
            const s = el('div', 'zone-seg alarm');
            s.style.width = `${loP.toFixed(1)}%`;
            track.appendChild(s);
        }
        if (hiP > loP) {
            const s = el('div', 'zone-seg ok');
            s.style.width = `${(hiP - loP).toFixed(1)}%`;
            track.appendChild(s);
        }
        if (hiP < 100) {
            const s = el('div', 'zone-seg alarm');
            s.style.width = `${(100 - hiP).toFixed(1)}%`;
            track.appendChild(s);
        }
        if (num(lim.low)) {
            const t = el('div', 'zone-tick');
            t.style.left = `calc(${loP.toFixed(1)}% - 1px)`;
            track.appendChild(t);
        }
        if (num(lim.high)) {
            const t = el('div', 'zone-tick');
            t.style.left = `calc(${hiP.toFixed(1)}% - 1px)`;
            track.appendChild(t);
        }
    }

    if (num(screen.low_24h) && num(screen.high_24h)) {
        const w = el('div', 'zone-whisker');
        const a = pct(screen.low_24h);
        const b = pct(screen.high_24h);
        w.style.left = `${Math.min(a, b).toFixed(1)}%`;
        w.style.width = `${Math.max(2, Math.abs(b - a)).toFixed(1)}%`;
        track.appendChild(w);
    }

    if (screen.sensor_ok && num(screen.value)) {
        const needle = el('div', 'zone-needle');
        needle.style.left = `calc(${pct(screen.value).toFixed(1)}% - 2px)`;
        track.appendChild(needle);
    }

    const d = screen.decimals || 0;
    const u = unitLabel(screen.unit);
    const mid = num(screen.low_24h) && num(screen.high_24h)
        ? `24h ${fmt(screen.low_24h, d)}–${fmt(screen.high_24h, d)} ${u}`
        : limitState(data).text;
    const scale = el('div', 'zone-scale');
    scale.append(
        el('span', '', `${fmt(lo, d)}`),
        el('span', '', mid.trim()),
        el('span', '', `${fmt(hi, d)} ${u}`.trim())
    );
    wrap.append(track, scale);
    return wrap;
}

// ---------------------------------------------------------------- tank

function tankRate(data, history) {
    const capacity = stat(data, 'capacity');
    const usage = stat(data, 'usage_24h');
    const flow = stat(data, 'flow_rate');
    if (num(flow) && flow > 0.05 && num(capacity) && capacity > 0) {
        return { rate: (flow * 60 / capacity) * 100, basis: 'current inflow' };
    }
    if (num(usage) && usage > 0 && num(capacity) && capacity > 0) {
        return { rate: -(usage / capacity) * 100 / 24, basis: 'last 24 h usage' };
    }
    if (history && history.values.length >= 4) {
        const pts = history.values.slice(-Math.min(history.values.length, Math.round(6 * 3600 / history.stepSec)));
        const n = pts.length;
        const mx = (n - 1) / 2;
        const my = pts.reduce((a, b) => a + b, 0) / n;
        let sxy = 0, sxx = 0;
        pts.forEach((v, i) => { sxy += (i - mx) * (v - my); sxx += (i - mx) * (i - mx); });
        const perStep = sxx ? sxy / sxx : 0;
        return { rate: perStep * 3600 / history.stepSec, basis: `${formatDuration((n - 1) * history.stepSec)} trend` };
    }
    return null;
}

function tankForecast(data, history) {
    const screen = data.screen;
    const limits = data.limits || {};
    const level = screen.value;
    const est = tankRate(data, history);
    const box = el('div', 'forecast');
    if (!screen.valid || !est || Math.abs(est.rate) < 0.05) {
        box.append(el('span', 'muted small', 'Forecast'),
            el('b', '', est ? 'Level steady' : 'Collecting history…'),
            el('span', 'muted small', est ? `Based on ${est.basis}.` : 'Needs a few hours of readings.'));
        return box;
    }
    if (est.rate > 0) {
        const target = num(limits.high) ? limits.high : 100;
        const label = num(limits.high) ? `MAX ${fmt(target)}%` : 'full';
        if (level >= target) {
            box.append(el('span', 'muted small', 'Forecast'), el('b', '', `Filling, already at ${label}`));
        } else {
            const hours = (target - level) / est.rate;
            box.append(el('span', 'muted small', `Reaches ${label} in`),
                el('b', '', `~${formatEta(hours)}`),
                el('span', 'muted small', `Around ${formatClock(new Date(Date.now() + hours * 3600e3))} (${est.basis}).`));
        }
        return box;
    }
    const target = num(limits.low) ? limits.low : 0;
    const label = num(limits.low) ? `MIN ${fmt(target)}%` : 'empty';
    if (level <= target) {
        box.classList.add('alarm');
        box.append(el('span', 'muted small', 'Forecast'), el('b', '', `Already below ${label}`));
        return box;
    }
    const hours = (level - target) / -est.rate;
    if (hours < 24) box.classList.add('warn');
    box.append(el('span', 'muted small', `Reaches ${label} in`),
        el('b', '', `~${formatEta(hours)}`),
        el('span', 'muted small', `Around ${formatClock(new Date(Date.now() + hours * 3600e3))} (${est.basis}).`));
    return box;
}

function tankGraphic(data) {
    const screen = data.screen;
    const limits = data.limits || {};
    const W = 112, H = 176, top = 8, bottom = 168, inner = bottom - top;
    const clipId = `tank-clip-${data.active_plugin || 'x'}`;
    const svg = svgEl('svg', { viewBox: `0 0 ${W} ${H}`, role: 'img', 'aria-label': `Tank ${fmt(screen.value)} percent full` });
    const level = num(screen.value) && screen.sensor_ok ? Math.max(0, Math.min(100, screen.value)) : 0;
    const fillTop = bottom - inner * level / 100;
    const alarm = (data.limits || {}).state && data.limits.state !== 'normal';
    svg.appendChild(svgEl('rect', { x: 8, y: top, width: 72, height: inner, rx: 3, fill: 'var(--well)', stroke: 'var(--line-strong)', 'stroke-width': 1.5 }));
    svg.appendChild(svgEl('clipPath', { id: clipId })).appendChild(svgEl('rect', { x: 8, y: top, width: 72, height: inner, rx: 3 }));
    svg.appendChild(svgEl('rect', { x: 8, y: fillTop, width: 72, height: bottom - fillTop, fill: alarm ? 'var(--alarm)' : 'var(--fill)', opacity: alarm ? 0.65 : 0.9, 'clip-path': `url(#${clipId})` }));
    [25, 50, 75].forEach(p => svg.appendChild(svgEl('line', { x1: 8, x2: 16, y1: bottom - inner * p / 100, y2: bottom - inner * p / 100, stroke: 'var(--muted)' })));
    [['low', 'MIN'], ['high', 'MAX']].forEach(([key, label]) => {
        if (!num(limits[key])) return;
        const ly = bottom - inner * Math.max(0, Math.min(100, limits[key])) / 100;
        svg.appendChild(svgEl('line', { x1: 4, x2: 84, y1: ly, y2: ly, stroke: 'var(--alarm)', 'stroke-width': 1.5, 'stroke-dasharray': '5 3' }));
        svg.appendChild(svgEl('text', { x: 87, y: ly + 4, 'font-size': 10, fill: 'var(--alarm)', 'font-weight': 700, 'font-family': 'var(--mono)' }, label));
    });
    const wrap = el('div', 'tank');
    wrap.appendChild(svg);
    return wrap;
}

function levelDetail(data, history) {
    const screen = data.screen;
    const box = el('div', 'hero-detail');
    const text = el('div', 'hero-detail-text');
    text.appendChild(sensorStateLine(data));
    if (screen.sensor_ok) {
        const flow = stat(data, 'flow_rate');
        if (num(flow) && Math.abs(flow) >= 0.05) {
            text.appendChild(stateLine('ok', flow > 0 ? 'up' : 'down', `${flow > 0 ? 'Filling' : 'Draining'} at ${fmt(Math.abs(flow), 1)} L/min`));
        }
        text.appendChild(tankForecast(data, history));
    } else {
        text.appendChild(el('p', 'small muted', FAULT_HINTS[data.active_plugin] || 'Check sensor wiring.'));
    }
    box.append(tankGraphic(data), text);
    return box;
}

function levelTiles(data) {
    const screen = data.screen;
    const tiles = [];
    if (hasStat(data, 'capacity')) {
        const flow = stat(data, 'flow_rate');
        tiles.push({ label: 'Volume', value: fmt(stat(data, 'volume')), unit: 'L', note: `of ${fmt(stat(data, 'capacity'))} L` });
        tiles.push({ label: 'Flow now', value: (flow > 0 ? '+' : '') + fmt(flow, 1), unit: 'L/min', note: flow > 0.05 ? 'filling' : flow < -0.05 ? 'draining' : 'steady' });
        tiles.push({ label: 'Used, 24 h', value: fmt(stat(data, 'usage_24h')), unit: 'L' });
    } else {
        tiles.push({ label: 'Depth', value: fmt(stat(data, 'depth'), 2), unit: 'm' });
        tiles.push({ label: 'Sensor distance', value: fmt(stat(data, 'distance'), 2), unit: 'm' });
    }
    tiles.push({ label: '24 h range', value: `${fmt(screen.low_24h)}–${fmt(screen.high_24h)}`, unit: '%' });
    return tiles;
}

// ---------------------------------------------------------------- pressure / generic voltage

function diagItem(label, value, sub, cls) {
    const d = el('div', 'diag-item');
    d.append(el('span', 'diag-k', label), el('span', `diag-v${cls ? ' ' + cls : ''}`, value));
    if (sub) d.appendChild(el('span', 'diag-sub', sub));
    return d;
}

function pressureDetail(data) {
    const screen = data.screen || {};
    const d = screen.decimals || 1;
    const box = el('div', 'hero-detail');
    const text = el('div', 'hero-detail-text');
    if (!screen.sensor_ok) {
        text.append(sensorStateLine(data), el('p', 'small muted', FAULT_HINTS[data.active_plugin] || 'Check sensor wiring.'));
        box.appendChild(text);
        return box;
    }

    const rate = stat(data, 'rate_per_min');
    const sigma = stat(data, 'sigma');
    const cutIn = stat(data, 'cycle_cut_in');
    const cutOut = stat(data, 'cycle_cut_out');
    const periodSec = stat(data, 'cycle_period_s');
    const fillSec = stat(data, 'cycle_fill_s');
    const isPres = screen.kind === 'pressure';
    const cycling = num(cutIn) && num(cutOut);
    const shortCycle = num(periodSec) && periodSec < 60;

    if (shortCycle) text.appendChild(stateLine('warn', 'warn', `Short-cycling (${formatDuration(periodSec)}) — check pressure tank air charge`));
    else if (cycling && isPres) text.appendChild(stateLine('ok', 'ok', 'Pump cycling normally'));
    else text.appendChild(sensorStateLine(data));

    const list = el('div', 'diag-list');
    if (num(rate)) {
        const phase = rate > 0.3 ? (isPres ? 'Pump recovering' : 'Rising')
            : rate < -0.15 ? (isPres ? 'Drawdown' : 'Falling') : 'Holding steady';
        const rateCls = rate > 0.3 || Math.abs(rate) <= 0.15 ? 'ok' : '';
        list.appendChild(diagItem('Live Phase', phase, `${rate >= 0 ? '+' : ''}${fmt(rate, 2)} ${screen.unit}/min`, rateCls));
    } else {
        list.appendChild(diagItem('Live Phase', 'Collecting…', 'Needs 2+ samples'));
    }

    if (isPres && cycling) {
        const u = unitLabel(screen.unit);
        list.appendChild(diagItem('Switch Cut-In / Out', `${fmt(cutIn, d)} → ${fmt(cutOut, d)} ${u}`, `Δ ${fmt(cutOut - cutIn, d)} ${u} differential`));
        const cycText = num(periodSec) ? formatDuration(periodSec) : (num(fillSec) ? `Fill ${formatDuration(fillSec)}` : 'Tracking…');
        const cycSub = shortCycle ? 'Bladder likely waterlogged (<60 s)' : (num(fillSec) && num(periodSec) ? `Fill ${formatDuration(fillSec)} · Healthy (>60 s)` : 'Healthy (>60 s protects motor)');
        list.appendChild(diagItem('Cycle Timing', cycText, cycSub, shortCycle ? 'warn' : 'ok'));
        const offset = u === 'bar' ? 0.15 : u === 'psi' ? 2.0 : u === 'kPa' ? 15.0 : null;
        if (offset !== null) {
            list.appendChild(diagItem('Target Tank Air', `~${fmt(Math.max(0, cutIn - offset), d)} ${u}`, `Check empty (${fmt(offset, u === 'bar' ? 2 : 0)} ${u} < cut-in)`));
        } else {
            list.appendChild(diagItem('Stability (σ)', num(sigma) ? `±${fmt(sigma, 2)} ${u}` : '—', 'Recent sample spread'));
        }
    } else if (isPres) {
        const u = unitLabel(screen.unit);
        const swing24 = num(screen.high_24h) && num(screen.low_24h) ? screen.high_24h - screen.low_24h : null;
        list.appendChild(diagItem('24 h Swing', num(swing24) ? `${fmt(swing24, d)} ${u}` : '—', '24 h min–max span'));
        list.appendChild(diagItem('Stability (σ)', num(sigma) ? `±${fmt(sigma, 2)} ${u}` : '—', 'Recent sample spread'));
        if (u === 'bar' || u === 'psi') {
            const loRef = u === 'bar' ? 1.5 : 22;
            const hiRef = u === 'bar' ? 5.5 : 80;
            const v = screen.value;
            const cls = v < loRef ? ['Low supply', 'warn'] : v > hiRef ? ['High (check PRV)', 'warn'] : ['Optimal domestic', 'ok'];
            list.appendChild(diagItem('Pressure Class', cls[0], u === 'bar' ? 'Typical home: 2.0–4.5 bar' : 'Typical home: 30–65 psi', cls[1]));
        } else {
            const { lo, hi } = sensorBounds(data);
            list.appendChild(diagItem('Scale Position', `${fmt(((screen.value - lo) / (hi - lo)) * 100, 0)}%`, `${fmt(lo, d)}–${fmt(hi, d)} ${u}`));
        }
    } else {
        const u = unitLabel(screen.unit);
        const { lo, hi } = sensorBounds(data);
        const spanPct = ((screen.value - lo) / (hi - lo)) * 100;
        list.appendChild(diagItem('Scale Position', `${fmt(spanPct, 0)}%`, `${fmt(lo, d)}–${fmt(hi, d)} ${u}`));
        list.appendChild(diagItem('Stability (σ)', num(sigma) ? `±${fmt(sigma, 2)} ${u}` : '—', 'Recent sample spread'));
        const swing24 = num(screen.high_24h) && num(screen.low_24h) ? screen.high_24h - screen.low_24h : null;
        list.appendChild(diagItem('24 h Swing', num(swing24) ? `${fmt(swing24, d)} ${u}` : '—', '24 h min–max span'));
    }
    text.appendChild(list);
    box.appendChild(text);
    return box;
}

function pressureTiles(data) {
    const screen = data.screen;
    const limits = data.limits || {};
    const d = screen.decimals || 0;
    const u = unitLabel(screen.unit);
    return [
        { label: '24 h low', value: fmt(screen.low_24h, d), unit: u },
        { label: '24 h high', value: fmt(screen.high_24h, d), unit: u },
        { label: 'Input signal', value: screen.signal || '—', note: 'Terminal voltage' },
        { label: 'Alert limits', value: num(limits.low) || num(limits.high)
            ? `${num(limits.low) ? fmt(limits.low, d) : '—'} / ${num(limits.high) ? fmt(limits.high, d) : '—'}` : 'off',
            unit: num(limits.low) || num(limits.high) ? u : '', note: 'min / max' },
    ];
}

// ---------------------------------------------------------------- radiation

const DOSE_BANDS = [
    { max: 0.2, label: 'Normal background', cls: 'ok' },
    { max: 10, label: 'Above typical background', cls: 'warn' },
    { max: Infinity, label: 'High: prolonged exposure risk', cls: 'alarm' },
];

function doseBand(v) {
    return DOSE_BANDS.find(b => v < b.max);
}

function legendSvg(kind) {
    const svg = svgEl('svg', { viewBox: '0 0 12 12', class: 'legend-sym', 'aria-hidden': 'true' });
    if (kind === 'tri') svg.appendChild(svgEl('path', { d: 'M1 2 L11 2 L6 10 Z', fill: 'var(--text)' }));
    else svg.appendChild(svgEl('circle', { cx: 6, cy: 6, r: 4, fill: 'none', stroke: 'var(--text)', 'stroke-width': 2 }));
    return svg;
}

function doseScale(data) {
    const screen = data.screen;
    const avg = stat(data, 'dose_avg_5m');
    const threshold = num((data.limits || {}).high) ? data.limits.high : stat(data, 'alert_threshold');
    const W = 320, L = 8, R = 312, barY = 24, barH = 14;
    const x = v => L + (Math.log10(Math.max(0.01, Math.min(100, v))) + 2) / 4 * (R - L);
    const svg = svgEl('svg', { viewBox: `0 0 ${W} 78`, role: 'img' });
    [[0.01, 0.2, 'var(--ok-zone)'], [0.2, 10, 'var(--warn-zone)'], [10, 100, 'var(--alarm-zone)']]
        .forEach(([a, b, fill]) => svg.appendChild(svgEl('rect', { x: x(a), y: barY, width: x(b) - x(a), height: barH, fill })));
    [0.01, 0.1, 1, 10, 100].forEach((v, i) => svg.appendChild(svgEl('text',
        { x: x(v), y: 70, 'text-anchor': i === 0 ? 'start' : i === 4 ? 'end' : 'middle' }, String(v))));
    svg.appendChild(svgEl('text', { x: x(0.045), y: 16, 'text-anchor': 'middle' }, 'background'));
    svg.appendChild(svgEl('text', { x: x(1.4), y: 16, 'text-anchor': 'middle' }, 'elevated'));
    svg.appendChild(svgEl('text', { x: x(32), y: 16, 'text-anchor': 'middle' }, 'high'));
    if (num(threshold)) {
        svg.appendChild(svgEl('line', { x1: x(threshold), x2: x(threshold), y1: barY - 4, y2: barY + barH + 4, stroke: 'var(--alarm)', 'stroke-width': 2 }));
        svg.appendChild(svgEl('text', { x: x(threshold), y: barY + barH + 15, 'text-anchor': 'middle', fill: 'var(--alarm)' }, `alert ${threshold}`));
    }
    if (num(avg)) svg.appendChild(svgEl('circle', { cx: x(avg), cy: barY + barH / 2, r: 5, fill: 'none', stroke: 'var(--text)', 'stroke-width': 2 }));
    if (screen.sensor_ok && num(screen.value)) {
        const px = x(screen.value);
        svg.appendChild(svgEl('path', { d: `M${px - 6} ${barY - 2} L${px + 6} ${barY - 2} L${px} ${barY + 8} Z`, fill: 'var(--text)' }));
    }
    const wrap = el('div', 'scale');
    const note = el('div', 'ref-note');
    note.append('µSv/h log scale · ', legendSvg('tri'), '1m · ', legendSvg('cir'), '5m avg · bg 0.05–0.20');
    wrap.append(svg, note);
    return wrap;
}

function radiationDetail(data) {
    const screen = data.screen;
    const avg = stat(data, 'dose_avg_5m');
    const box = el('div', 'hero-detail');
    const text = el('div', 'hero-detail-text');
    if (!screen.sensor_ok) {
        text.append(sensorStateLine(data), el('p', 'small muted', FAULT_HINTS.radiation_counter));
    } else if (!screen.valid) {
        text.append(stateLine('warn', 'clock', 'Warming up: counting first minute'));
    } else {
        const basis = num(avg) ? avg : screen.value;
        const band = doseBand(basis);
        const limits = data.limits || {};
        if (limits.state === 'high') text.appendChild(stateLine('alarm', 'alarm', `Above alert limit (${fmt(limits.high, 2)} µSv/h)`));
        else text.appendChild(stateLine(band.cls, band.cls === 'ok' ? 'ok' : 'warn', band.label));
        text.appendChild(el('div', 'small muted mono', `5m avg ${fmt(avg, 2)} µSv/h${num(avg) ? ` · ≈ ${fmt(avg * 8.76, 1)} mSv/yr (gamma trend)` : ''}`));
        text.appendChild(doseScale(data));
    }
    box.appendChild(text);
    return box;
}

function radiationTiles(data) {
    const cpm = stat(data, 'cpm');
    const precision = num(cpm) && cpm > 0 ? 196 / Math.sqrt(cpm) : null;
    return [
        { label: 'Counts / min', value: fmt(cpm), unit: 'CPM' },
        { label: '5-min average', value: fmt(stat(data, 'dose_avg_5m'), 2), unit: 'µSv/h' },
        { label: 'Precision (1m)', value: precision ? `±${fmt(precision)}` : '—', unit: precision ? '%' : '', note: '95% Poisson', cls: precision > 50 ? 'warn' : '' },
        { label: 'Total counts', value: fmt(stat(data, 'counts_total')) },
    ];
}

// ---------------------------------------------------------------- pulse meter (water, gas, oil)

const MEDIA = {
    water: { noun: 'Water', meter: 'Water meter', what: 'water' },
    gas: { noun: 'Gas', meter: 'Gas meter', what: 'gas' },
    oil: { noun: 'Oil', meter: 'Oil meter', what: 'oil' },
    other: { noun: 'Flow', meter: 'Meter', what: 'flow' },
};

function medium(data) {
    return MEDIA[statText(data, 'medium')] || MEDIA.water;
}

const meterSpin = { angle: 0, at: 0, period: 0 };

function spinFor(flow) {
    const now = performance.now();
    if (meterSpin.period) meterSpin.angle = (meterSpin.angle + 360 * (now - meterSpin.at) / (meterSpin.period * 1000)) % 360;
    meterSpin.at = now;
    meterSpin.period = num(flow) && flow > 0.05 ? Math.max(0.6, 60 / flow) : 0;
    return meterSpin;
}

function meterRegister(totalM3) {
    if (!num(totalM3)) return ['-----', '---'];
    let whole = Math.floor(totalM3);
    let litres = Math.round((totalM3 - whole) * 1000);
    if (litres === 1000) { whole += 1; litres = 0; }
    return [String(whole).padStart(5, '0').slice(-5), String(litres).padStart(3, '0')];
}

function meterGraphic(data) {
    const flow = data.screen.value;
    const leak = hasStat(data, 'leak');
    const alarm = leak || ((data.limits || {}).state && data.limits.state !== 'normal');
    const [black, red] = meterRegister(stat(data, 'total_m3'));
    const gradId = `meter-metal-${data.active_plugin || 'm'}`;
    const svg = svgEl('svg', { viewBox: '0 0 140 140', role: 'img',
        'aria-label': `Meter reading ${black}.${red} cubic metres` });
    const defs = svg.appendChild(svgEl('defs'));
    const metal = defs.appendChild(svgEl('linearGradient', { id: gradId, x1: 0, y1: 0, x2: 1, y2: 1 }));
    [['0', 'var(--meter-metal-a)'], ['0.5', 'var(--meter-metal-b)'], ['1', 'var(--meter-metal-a)']]
        .forEach(([o, c]) => metal.appendChild(svgEl('stop', { offset: o, 'stop-color': c })));
    svg.appendChild(svgEl('circle', { cx: 70, cy: 70, r: 66, fill: 'var(--meter-bezel)', stroke: alarm ? 'var(--alarm)' : 'var(--line-strong)', 'stroke-width': alarm ? 2.5 : 1.5 }));
    svg.appendChild(svgEl('circle', { cx: 70, cy: 70, r: 58, fill: 'var(--meter-face)', stroke: 'var(--line)' }));

    const cell = 11, x0 = 70 - (cell * 8) / 2, y0 = 26;
    [...black, ...red].forEach((digit, i) => {
        const isRed = i >= 5;
        svg.appendChild(svgEl('rect', { x: x0 + i * cell, y: y0, width: cell - 1, height: 17, rx: 1.5, fill: isRed ? 'var(--meter-red)' : 'var(--meter-cell)' }));
        svg.appendChild(svgEl('text', { x: x0 + i * cell + (cell - 1) / 2, y: y0 + 13, 'text-anchor': 'middle', 'font-size': 11.5,
            'font-family': 'var(--mono)', 'font-weight': 700, fill: '#fff' }, digit));
    });
    svg.appendChild(svgEl('text', { x: 70, y: y0 + 28, 'text-anchor': 'middle', 'font-size': 9, fill: 'var(--muted)', 'font-family': 'var(--mono)' }, 'm³'));

    const cx = 70, cy = 94, r = 22;
    svg.appendChild(svgEl('circle', { cx, cy, r: r + 3, fill: 'none', stroke: 'var(--line-strong)' }));
    const wheel = svg.appendChild(svgEl('g', { class: 'meter-wheel', style: `transform-origin: ${cx}px ${cy}px` }));
    wheel.appendChild(svgEl('path', { d: `M${cx - r} ${cy} A${r} ${r} 0 0 1 ${cx + r} ${cy} Z`, fill: `url(#${gradId})`, stroke: 'var(--muted)', 'stroke-width': 0.8 }));
    wheel.appendChild(svgEl('path', { d: `M${cx - 1.6} ${cy} L${cx} ${cy + r - 2} L${cx + 1.6} ${cy} Z`, fill: 'var(--alarm)' }));
    svg.appendChild(svgEl('circle', { cx, cy, r: 2.6, fill: 'var(--alarm)' }));

    const spin = spinFor(flow);
    if (spin.period) {
        wheel.style.animation = `meter-spin ${spin.period.toFixed(2)}s linear infinite`;
        wheel.style.animationDelay = `-${(spin.angle / 360 * spin.period).toFixed(2)}s`;
    } else {
        wheel.style.transform = `rotate(${spin.angle.toFixed(1)}deg)`;
    }
    if (leak) {
        svg.appendChild(svgEl('path', { d: 'M112 100 C112 100 104 110 104 115 a8 8 0 0 0 16 0 C120 110 112 100 112 100 Z', fill: 'var(--alarm)' }));
    }
    const wrap = el('div', 'meter');
    wrap.appendChild(svg);
    return wrap;
}

function meterDetail(data) {
    const med = medium(data);
    const kind = statText(data, 'medium') || 'water';
    const isGas = kind === 'gas';
    const flow = data.screen.value;
    const usage24 = stat(data, 'usage_24h') || 0;
    const leak = hasStat(data, 'leak');

    const box = el('div', 'hero-detail');
    const text = el('div', 'hero-detail-text');
    if (leak) {
        text.appendChild(stateLine('alarm', 'alarm', `${med.noun} continuous for ${fmt(stat(data, 'continuous_h'))} h — leak suspected`));
    } else {
        const s = limitState(data);
        if (s.cls !== 'ok') text.appendChild(stateLine(s.cls, 'alarm', s.text));
        else text.appendChild(stateLine('ok', num(flow) && flow > 0.05 ? 'down' : 'ok',
            num(flow) && flow > 0.05 ? `Active draw (${fmt(flow, 1)} L/min)` : `Idle — zero ${med.what} flow`));
    }

    const list = el('div', 'diag-list');
    const quiet = stat(data, 'quiet_slots');
    const quietH = stat(data, 'quiet_h');
    const totalSlots = stat(data, 'total_slots');
    const floorLph = stat(data, 'min_floor_lph');
    const peakBar = stat(data, 'peak_bar_l');
    const peakAge = stat(data, 'peak_bar_age_s');
    const pace30 = stat(data, 'pace_30d_m3');
    const activePct = stat(data, 'active_pct');
    const kwh24 = stat(data, 'energy_24h_kwh');
    const kwNow = stat(data, 'power_kw');

    if (num(totalSlots) && totalSlots > 0 && num(quiet)) {
        if (quiet === 0 && num(floorLph)) {
            list.appendChild(diagItem('Zero-Flow Check', `~${fmt(floorLph, 1)} L/h floor`, `0/${fmt(totalSlots)} quiet slots (~${fmt(floorLph * 24, 0)} L/day)`, 'alarm'));
        } else {
            const hrs = num(quietH) ? quietH : quiet * 0.25;
            list.appendChild(diagItem('Zero-Flow Check', `${fmt(hrs, 1)} h quiet`, `${fmt(quiet)}/${fmt(totalSlots)} slots at zero · tight`, 'ok'));
        }
    } else {
        list.appendChild(diagItem('Zero-Flow Check', 'Collecting…', 'Needs 15m history buckets'));
    }

    if (num(peakBar)) {
        list.appendChild(diagItem('Peak Draw', `${fmt(peakBar, 0)} L / 15m`, num(peakAge) && peakAge > 0 ? `${formatDuration(peakAge)} ago` : 'Current window'));
    } else {
        list.appendChild(diagItem('Peak Flow (24 h)', `${fmt(data.screen.high_24h, 1)} L/min`, 'Highest recorded rate'));
    }

    list.appendChild(diagItem('30-Day Pace', num(pace30) ? `~${fmt(pace30, 1)} m³` : '—', `At ${fmt(usage24 / 1000, 2)} m³/day`));

    if (isGas && num(kwh24)) {
        list.appendChild(diagItem('Thermal Energy', `~${fmt(kwh24, 1)} kWh / 24h`, `Live ~${fmt(kwNow || 0, 1)} kW (10.55 kWh/m³)`));
    } else {
        list.appendChild(diagItem('24 h Duty / Avg', `${fmt(usage24 / 24, 1)} L/h`, num(activePct) ? `Active ${fmt(activePct, 0)}% of 24 h` : 'Rolling 24 h mean'));
    }

    text.appendChild(list);
    const dial = meterGraphic(data);
    dial.classList.add('compact');
    box.append(dial, text);
    return box;
}

function meterTiles(data) {
    const med = medium(data);
    const screen = data.screen;
    const cont = stat(data, 'continuous_h');
    return [
        { label: 'Flow now', value: fmt(screen.value, 1), unit: 'L/min', note: `24h peak ${fmt(screen.high_24h, 1)}` },
        { label: 'Used, 24 h', value: fmt(stat(data, 'usage_24h')), unit: 'L' },
        { label: 'Continuous', value: fmt(cont), unit: 'h', note: `consecutive ${med.what} flow`, cls: hasStat(data, 'leak') ? 'warn' : '' },
        { label: 'Pulses', value: fmt(stat(data, 'pulses')), note: `${fmt(stat(data, 'liters_per_pulse'), 1)} L / pulse` },
    ];
}

// ---------------------------------------------------------------- HUD headline & subtitle helpers

function hudHeadline(data) {
    const screen = data.screen || {};
    if (screen.kind === 'meter') {
        const total = stat(data, 'total_m3');
        return { text: num(total) ? fmt(total, 3) : '—', unit: 'm³' };
    }
    const u = unitLabel(screen.unit);
    if (screen.sensor_ok === false || !screen.valid) return { text: '—', unit: u };
    return { text: fmt(screen.value, screen.decimals), unit: u };
}

function hudSubtitle(data, history) {
    const screen = data.screen || {};
    if (screen.sensor_ok === false) return 'Sensor fault — check J2 wiring';
    if (!screen.valid) return 'Warming up — awaiting first valid reading';
    if (screen.kind === 'level') {
        const cap = stat(data, 'capacity');
        const vol = stat(data, 'volume');
        const head = num(cap) ? `${fmt(vol)} / ${fmt(cap)} L` : `Depth ${fmt(stat(data, 'depth'), 2)} m`;
        const est = tankRate(data, history);
        if (est && est.rate < -0.05) {
            const target = num((data.limits || {}).low) ? data.limits.low : 0;
            const hrs = (screen.value - target) / -est.rate;
            return hrs > 0 ? `${head} · ~${formatEta(hrs)} to ${target ? `MIN ${target}%` : 'empty'}` : `${head} · Below limit`;
        }
        return head;
    }
    if (screen.kind === 'radiation') {
        const cpm = stat(data, 'cpm');
        const avg = stat(data, 'dose_avg_5m');
        return `${fmt(cpm)} CPM · 5m avg ${fmt(avg, 2)} µSv/h`;
    }
    if (screen.kind === 'meter') {
        const flow = screen.value;
        const usage = stat(data, 'usage_24h');
        return `${fmt(usage)} L / 24h · ${num(flow) && flow > 0.05 ? `${fmt(flow, 1)} L/min` : `No ${medium(data).what} flowing`}`;
    }
    return `Input ${screen.signal || '—'} · 24h ${fmt(screen.low_24h, screen.decimals)}–${fmt(screen.high_24h, screen.decimals)} ${screen.unit || ''}`;
}

// ---------------------------------------------------------------- registry

const VIEWS = {
    level: { detail: levelDetail, tiles: levelTiles, noun: 'Tank level',
        advice: { low: 'Refill the tank or check supply.', high: 'Check inlet valve and overflow.' } },
    pressure: { detail: pressureDetail, tiles: pressureTiles, noun: 'Pressure',
        advice: { low: 'Check for leaks, empty supply or stopped pump.', high: 'Check pump control and pressure relief.' } },
    voltage: { detail: pressureDetail, tiles: pressureTiles, noun: 'Reading', advice: { low: '', high: '' } },
    meter: { detail: meterDetail, tiles: meterTiles, noun: 'Flow',
        advice: { low: '', high: 'Check for a burst pipe or open tap.' } },
    radiation: { detail: radiationDetail, tiles: radiationTiles, noun: 'Dose rate',
        advice: { low: '', high: 'Confirm on 5-minute average; ventilate and compare with local background.' } },
};

function viewFor(screen) {
    return VIEWS[screen && screen.kind] || VIEWS.voltage;
}

const EVENT_TEXT = {
    'MIN LIMIT!': ['Below alert limit', 'alarm', 'alarm'],
    'MAX LIMIT!': ['Above alert limit', 'alarm', 'alarm'],
    'LIMIT CLEAR': ['Back within limits', '', 'ok'],
    'SENSOR FAULT': ['Sensor fault', 'alarm', 'plug'],
    'SENSOR OK': ['Sensor recovered', '', 'ok'],
    'WIFI LOST': ['WiFi lost', 'warn', 'warn'],
    'WIFI ONLINE': ['WiFi connected', '', 'info'],
    'MQTT OFFLINE': ['MQTT disconnected', 'warn', 'warn'],
    'MQTT ONLINE': ['MQTT connected', '', 'info'],
    'RELAY ON': ['Relay J4 energized', '', 'info'],
    'RELAY OFF': ['Relay J4 opened', '', 'info'],
    'SYSTEM BOOT': ['Device started', '', 'info'],
};
