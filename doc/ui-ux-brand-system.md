# UI/UX & Brand Design System — ESP Measurement Platform

- **Architecture:** **Cabinet HUD (Variant C v2)** — zero-chrome top safety strip, giant `tabular-nums` sensor cards with high-visibility operating zone bars, inline `Expand` with backend-driven diagnostics, interactive clamped-tooltip SVG chart, `Live Limit Tuner`, and 1-tap `Bench` commissioning mode.
- **Visual Direction:** **D3 Signal Bay** *(MoTeC i2 / Foxglove / Aerospace Annunciator lineage)* — dark-first with manual Dark/Light toggle (`localStorage('esp-theme')` + `?theme=light|dark`), sharp `2 px` instrument geometry, and strict semantic hue separation.
- **Offline & Flash Budget:** 100% offline-safe (zero CDN fonts or icons; system sans + monospace `tabular-nums`, inline SVGs). Packed via `tools/embed_web.py` into git-ignored `lib/WebApi/WebAssets.h` (`~43 KB` gzipped; ESP32-C6 flash `75.0%`).
- **Back-End First Rule:** All telemetry, pump-cycle metrics, leak-baseline metrics, `J2` terminal pole maps, and chart units come strictly from the C++ firmware (`StatusJson`, `ConfigJson`, and plugin `getStats()`). The browser performs presentation only.

---

## 1. Color Token Specification (`data/css/styles.css`)

Strict separation: **Action (`--accent`) ≠ Live Telemetry (`--data`) ≠ OK (`--ok`) ≠ Warn (`--warn`) ≠ Alarm (`--alarm`)**. Primary buttons and active segments pair `--accent` with `--accent-ink` (WCAG AA compliant in both Dark and Light).

| Token | Role | Dark (`data-theme="dark"`, default) | Light (`data-theme="light"`) |
| --- | --- | --- | --- |
| `--bg` | Canvas well | `#0b0d10` | `#e6e8eb` |
| `--surface` | Primary instrument card | `#13171c` | `#ffffff` |
| `--surface-2` | Elevated sub-panel / alert / relay bar | `#1a2027` | `#eef1f4` |
| `--surface-3` | Hover / recessed disabled / toast | `#232b34` | `#dde3e9` |
| `--well` | Safety strip / inputs / zone tracks | `#070a0d` | `#d0d6dd` |
| `--line` / `--line-strong` | Hairlines & control frames | `rgba(255,255,255,0.10)` / `0.20` | `rgba(12,18,26,0.14)` / `0.26` |
| `--text` / `--text-2` / `--muted` | 3-tier ink hierarchy | `#f1f5f9` / `#c2ccd6` / `#7f8d9d` | `#11151b` / `#2f3844` / `#586370` |
| `--accent` / `--accent-ink` | Interactive action & selection | `#f0b429` / `#140e00` | `#a86b00` / `#ffffff` |
| `--data` / `--data-soft` | Live telemetry traces & 24 h whiskers | `#8fd400` / `rgba(143,212,0,0.16)` | `#4d7c00` / `rgba(77,124,0,0.16)` |
| `--ok` / `--ok-zone` | Nominal status & green operating band | `#22d37a` / `rgba(34,211,122,0.56)` | `#128048` / `rgba(18,168,92,0.58)` |
| `--warn` / `--warn-zone` | Caution (orange, distinct from amber) | `#f59432` / `rgba(245,148,50,0.68)` | `#c45a00` / `rgba(235,125,20,0.65)` |
| `--alarm` / `--alarm-zone` | Active alarm, fault & red alert band | `#ff4747` / `rgba(255,71,71,0.72)` | `#d92020` / `rgba(225,40,40,0.68)` |

All bespoke SVGs (`tankGraphic`, `doseScale`, `meterGraphic`) consume theme tokens (`--meter-*`, `--ok-zone`, `--warn-zone`, `--alarm-zone`, `--fill`) with zero hardcoded light hexes.

---

## 2. Geometry, Safety Interlocks & Patterns

- **Radii & Typography:** `2 px` corners (`--r-card`, `--r-ctrl`), `2 px` square LED lamps, system sans body + `ui-monospace` (`tabular-nums`) for headers, lamps, timestamps, `J2` pole badges, and readouts. Thin themed scrollbars (`scrollbar-width: thin`).
- **Persistent Safety Strip:** Sticky across `HUD`, `Events`, `Settings`, and `Device` (`WS Live` · `J4: ON/OFF/TRIPPED` · `Alarms / OK` · `MQTT` + `Bench` and `Light/Dark` buttons; labels collapse to icons on `≤ 560 px` phones so lamps never clip).
- **Deliberate Safety Controls:** `0.6 s` press-and-hold interlock button (`#relay-hold-btn`) for manual relay switching and inline confirmation sheet (`#confirm-sheet`, type-`RESET` guard for factory reset) — zero native browser `confirm()`/`prompt()`.
- **Noise Discipline:** Alert banners use neutral `--surface-2` with a `4 px` semantic left accent bar instead of full red background washes; `Live Limit Tuner` hides irrelevant `MIN` sliders for `radiation` and `meter` unless explicitly enabled; `Apply limits` uses a recessed neutral state until dirty.
- **Physical 1-DIN Enclosure CMF Pairing:** Matte jet-black UL94 V-0 `Polymaker PolyMax PC-FR` (or `Prusament PETG-V0`), crisp white terminal legends, and a signal-amber (`#f0b429`) marker identifying the isolated `J4` relay bay behind the `1.4 mm` barrier rib.
