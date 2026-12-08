# UI/UX & Brand Design System — ESP Measurement Platform (`v1.1 rev B`)

- **Chosen Architecture:** **Variant C v2 — Zero-Chrome Cabinet HUD** (giant 2 m-readable tabular-nums readings, high-visibility operating zone bars, inline `Expand` with live limit tuner & 24 h/Live chart, 1-tap `Bench` electrical commissioning mode, persistent top safety strip, and hold-to-switch 230 VAC relay interlock).
- **Chosen Visual Direction:** **D3 — Signal Bay** *(MoTeC i2 / Foxglove / Aerospace Annunciator lineage)*, dark-first with manual Dark/Light toggle (`localStorage('esp-theme')` + `?theme=light|dark` override) and boosted high-visibility emerald/red zone fills.
- **Offline & Flash Budget:** 100% offline-safe (zero CDN fonts or icons; system sans + monospace `tabular-nums`, inline SVGs). Packed via `tools/embed_web.py` into git-ignored `lib/WebApi/WebAssets.h` (`~41.5 KB` gzipped; ESP32-C6 flash `74.6%`).

---

## 1. Color Token Specification (`data/css/styles.css`)

Strict semantic separation: **Action (`--accent`) ≠ Live Telemetry (`--data`) ≠ OK (`--ok`) ≠ Warn (`--warn`) ≠ Alarm (`--alarm`)**. Selected pills and primary buttons always pair `--accent` with `--accent-ink` (WCAG AA compliant in both Dark and Light modes).

| Token | Role | Dark (`data-theme="dark"`, default) | Light (`data-theme="light"`) |
| --- | --- | --- | --- |
| `--bg` | Canvas well | `#0b0d10` | `#e6e8eb` |
| `--surface` | Primary instrument card | `#13171c` | `#ffffff` |
| `--surface-2` | Elevated sub-panel / relay bar | `#1a2027` | `#eef1f4` |
| `--surface-3` | Interactive hover / toast / save bar | `#232b34` | `#dde3e9` |
| `--well` | Recessed safety strip / inputs / tracks | `#070a0d` | `#d0d6dd` |
| `--line` / `--line-strong` | Hairlines & control frames | `rgba(255,255,255,0.10)` / `0.20` | `rgba(12,18,26,0.14)` / `0.26` |
| `--bevel` | Top specular edge highlight | `rgba(255,255,255,0.07)` | `rgba(255,255,255,0.90)` |
| `--text` / `--text-2` / `--muted` | 3-tier ink hierarchy | `#f1f5f9` / `#c2ccd6` / `#7f8d9d` | `#11151b` / `#2f3844` / `#586370` |
| `--accent` / `--accent-ink` | Brand & interactive action | `#f0b429` / `#140e00` | `#a86b00` / `#ffffff` |
| `--data` / `--data-soft` | Live telemetry traces & 24 h whiskers | `#8fd400` / `rgba(143,212,0,0.16)` | `#4d7c00` / `rgba(77,124,0,0.16)` |
| `--ok` / `--ok-zone` | Nominal status & green operating band | `#22d37a` / `rgba(34,211,122,0.56)` | `#128048` / `rgba(18,168,92,0.58)` |
| `--warn` / `--warn-zone` | Caution (hue-shifted orange, away from amber) | `#f59432` / `rgba(245,148,50,0.68)` | `#c45a00` / `rgba(235,125,20,0.65)` |
| `--alarm` / `--alarm-zone` | Active alarm, fault & red danger zone | `#ff4747` / `rgba(255,71,71,0.72)` | `#d92020` / `rgba(225,40,40,0.68)` |

### Meter & SVG Tokens
All bespoke SVGs (`tankGraphic`, `doseScale`, `meterGraphic`) consume CSS custom properties (`--meter-bezel`, `--meter-face`, `--meter-cell`, `--meter-red`, `--meter-metal-a`, `--meter-metal-b`, `--ok-zone`, `--warn-zone`, `--alarm-zone`) — zero hardcoded light-mode hexes.

---

## 2. Geometry, Typography & Tactility Rules

- **Radii:** Sharp `2 px` instrument corners (`--r-card: 2px`, `--r-ctrl: 2px`) with `2 px` square LED annunciator lamps (`.led`).
- **Typography:** System sans for body copy + `ui-monospace` (`--mono`) with `font-variant-numeric: tabular-nums` for panel headers, lamps, timestamps, `J2` pole tags, and telemetry readouts.
- **Scrollbars:** `color-scheme: dark` / `light` + thin theme-matched scrollbars (`scrollbar-width: thin`, `::-webkit-scrollbar-*`).
- **Safety Interlocks:**
  - **Persistent Safety Strip** stays sticky across `HUD`, `Events`, `Settings`, and `Device` (`Live/Offline` · `J4: ON/OFF/TRIPPED` · `N Alarms / OK` · `MQTT` + `Bench` and `Dark/Light` icon toggles; collapses tool labels to icons on `<= 560 px` phones so critical lamps never clip).
  - **230 VAC Relay J4:** Press-and-hold `0.6 s` progress-fill interlock button (`#relay-hold-btn`, optional haptic feedback) replaces native browser `confirm()`.
  - **Maintenance Sheets:** Inline modal dialog (`#confirm-sheet`, including type-`RESET` guard for factory reset) replaces native `confirm()` / `prompt()`.

---

## 3. Interaction Patterns (C v2 Cabinet HUD)

1. **Operating Zone Bar (`zoneBar`):** Every HUD tile embeds a `14 px` horizontal zone bar showing vivid green safe band (`--ok-zone`), vivid red/orange alert zones (`--alarm-zone` / `--warn-zone`), `2 px` limit ticks, a scope-lime `24 h` range whisker (`--data`), and a high-contrast live value needle.
2. **Inline Expand + Live Limit Tuner:** Clicking `Expand` (or the hero row; auto-expanded on single-sensor nodes) reveals the sensor's bespoke graphic, supporting tiles, interactive clamped-tooltip SVG chart, and live `MIN/MAX` sliders that preview trip counts on the chart and apply without reboot via `/api/v1/config`.
3. **Global `Bench` Mode (`#bench-toggle`):** Flips every HUD tile to live `J2` terminal pole assignments, electrical signal (`mA`, `V`, `µs`, pulses), raw reading, and 1-tap `Capture Empty/Full` or `Capture Min/Max V` calibration.
4. **Quiet Provenance Footer (`#prov-footer`):** Single bottom strip displaying model, Chip ID, firmware version, uptime, and IP address (Shelly Pro / Victron pattern).

---

## 4. Physical 1-DIN UL94 V-0 Enclosure CMF Pairing

- **Body:** Matte jet-black **UL94 V-0** `Polymaker PolyMax PC-FR` (preferred for DIN cabinet temperatures) or `Prusament PETG-V0`.
- **Front Fascia & Markings:** Crisp white silkscreen / laser-etched terminal legends (`J1`, `J2.1–J2.8`), paired with a **signal-amber (`#f0b429`) caution chevron / ring** marking the isolated **`J4` 230 VAC** relay bay behind the `1.4 mm` V-0 internal barrier rib.
- **Display Pairing:** White-on-black `0.96"` `64×128` portrait OLED matches D3's high-contrast carbon-dark instrument look.
