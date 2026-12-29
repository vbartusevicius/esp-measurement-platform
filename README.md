<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="doc/images/readme-banner-dark.svg">
    <source media="(prefers-color-scheme: light)" srcset="doc/images/readme-banner-light.svg">
    <img alt="ESP Measurement Platform — 1-DIN and wall-mount multi-sensor node with OLED, Web UI and 230 V relay" src="doc/images/readme-banner-light.svg" width="840">
  </picture>
</p>

<p align="center">
  <strong>One DIN-rail or wall-mount node that reads tanks, pressure, Geiger radiation, and meter pulses — and drives a reinforced 230 VAC relay.</strong>
</p>

<p align="center">
  <a href="https://github.com/vbartusevicius/esp-measurement-platform/actions/workflows/ci.yml"><img src="https://github.com/vbartusevicius/esp-measurement-platform/actions/workflows/ci.yml/badge.svg" alt="CI status"></a>
  <img src="https://img.shields.io/badge/Stage-P2%20EVT%20Pre--Order-d97706" alt="Stage: P2 EVT Pre-Order">
  <img src="https://img.shields.io/badge/Tests-182%20FW%20%7C%20114%20EDA%20%7C%20190%20CAD-2ea043" alt="486 automated checks passing">
  <img src="https://img.shields.io/badge/Mains%20Relay-HF41F%208mm%20Reinforced-f0b429" alt="HF41F 8mm reinforced mains relay">
</p>

<p align="center">
  <a href="#try-it-in-60-seconds">Try It in 60s</a> ·
  <a href="#how-it-works">How It Works</a> ·
  <a href="#hardware-v1">Hardware</a> ·
  <a href="#screens">Screens</a> ·
  <a href="#connecting-the-sensors">Wire a Sensor</a> ·
  <a href="#home-assistant-and-mqtt">Home Assistant</a> ·
  <a href="#build-flash-test">Build &amp; Flash</a>
</p>

<p align="center">
  <img src="doc/images/hero.png" alt="v1 1-DIN enclosure render, OLED main page, and offline dark-first Web UI overview" width="900">
</p>
<p align="center"><sub>Rendered from sources: CadQuery enclosure, real U8g2 OLED code, and live Web UI (<a href="#regenerating-the-images">how</a>).</sub></p>

---

## Try It in 60 Seconds

Launch the real offline Web UI locally on simulated sensors — zero hardware needed:

```bash
python3 tools/webui_mock.py
# Open http://127.0.0.1:8790/?sensor=house
# Scenarios: house, house-alarm, tank, pressure, radiation, radiation-high, gas, water, water-leak, fault
```

Flash a board over USB-C using `firmware-full-usb.bin` from [Releases](https://github.com/vbartusevicius/esp-measurement-platform/releases):

```bash
esptool.py --chip esp32c6 write_flash 0x0 firmware-full-usb.bin
```

---

## How It Works

```mermaid
flowchart LR
  A["4–20 mA Tank Probe"] --> B["10-Pole Protected Bank<br/>120 Ω Shunt · 50 mA PTC · Clamps"]
  U["Ultrasonic (JSN-SR04T)"] --> B
  P["0–10 V / 0.5–4.5 V Pressure"] --> B
  G["Geiger Counter Pulses"] --> B
  M["Water / Gas / Oil Meter<br/>or Optical Dial Reader"] --> B
  B --> C["XIAO ESP32-C6<br/>Multi-SensorHub"]
  C --> D["0.96&quot; OLED Pages"]
  C --> E["Offline Web UI<br/>Dark / Light HUD"]
  C --> F["MQTT Auto-Discovery<br/>Home Assistant"]
  C --> R["HF41F Reinforced Relay<br/>230 VAC ≤ 2 A · 8 mm Slot"]
```

- **Run up to 5 sensors simultaneously:** Each plugin owns dedicated poles on the 10-pole bank; input clashes are refused automatically.
- **Standalone safety automation:** Every sensor has low/high alert thresholds with hysteresis, and one chosen sensor can drive the `230 VAC` relay automatically (e.g., dry-run cutoff, alarm siren, or burst-pipe shutoff valve).
- **100% local &amp; offline:** Web UI is gzipped into firmware with zero cloud or CDN dependencies; Home Assistant discovers all entities over MQTT.

---

## Hardware (`v1`)

<p align="center">
  <img src="doc/images/hardware-enclosure.png" alt="Inside view and exploded view of the 1-DIN enclosure with its boards" width="820">
</p>

| Subsystem | Design Specification (`v1` Rev B) |
| :--- | :--- |
| **Enclosure** | `1 DIN` (`18 mm`) UL94 V-0 (`PC-FR` / `PETG-V0`) clamshell with internal `J1–J4` barrier rib, or `26 × 81 × 70 mm` wall-mount box |
| **Controller** | `Seeed XIAO ESP32-C6` on sockets · 4-layer single-sided `main` (`55` top / `0` bottom) + `ui` board |
| **Power** | `9–30 V DC` (`24 V` nominal), reverse &amp; `SMAJ30A` surge protected, `SCT2601` `5 V / 600 mA` buck |
| **Sensor Bank** | `10-pole` screw-terminal bank: `4–20 mA` (`120 Ω` shunt, `50 mA` PTC), `0–10 V`, `4×` protected digital I/O, `+24 V` / `+5 V` sensor rails |
| **Mains Relay** | `Hongfa HF41F/5-Z8S` (`VDE` reinforced `4 kVAC / 6 kV`, `8.0 mm` PCB creepage + `1.6 mm` milled slot), `COM / NO / NC`, `230 VAC ≤ 2 A` |
| **Front UI** | `0.96"` `64×128` OLED, `●` (page/ack) &amp; `✕` (reboot/Wi-Fi) tactile buttons, `STATUS / NET / SENS` RGB LEDs |

Full BOM, fabrication ZIPs, mains safety notes, and open items: **[hardware/releases/v1](hardware/releases/v1/README.md)**.

<details>
<summary><strong>Wall-mount box (non-DIN)</strong></summary>

<p align="center">
  <img src="doc/images/hardware-box.png" alt="Wall-mount box: assembled and exploded views" width="820">
</p>

Drops the same `main` and `ui` boards into a `26 × 81 × 70 mm` screw-ear box (`4× M3` lid screws). Files: [`box_enclosure`](hardware/releases/v1/box_enclosure) and [release notes](hardware/releases/v1/README.md).
</details>

<details>
<summary><strong>PCBs, optical dial reader &amp; printable accessories</strong></summary>

<p align="center">
  <img src="hardware/releases/v1/accessories/dial_reader/renders/dial_reader_exploded.png" alt="Optical dial reader: carrier, board, lid and lock ring over dial hooks, exploded" width="420">
  <br><sub>Optical dial reader add-on (`31.5 × 18 mm` separate PCB + 3-part twist-lock housing).</sub>
</p>

<p align="center">
  <img src="doc/images/hardware-pcbs.png" alt="Main and UI boards, front and back, same scale" width="760">
  <br><sub>Main board and UI board, front and back, same scale.</sub>
</p>

<p align="center">
  <img src="doc/images/hardware-accessories.png" alt="Distance sensor pod and radiation duct mount, exploded" width="760">
  <br><sub>Printable accessories: lid-mount distance sensor pod (its sensors have no firmware driver yet) and radiation counter duct mount.</sub>
</p>
</details>

<details>
<summary><strong>Front buttons &amp; LED indicator codes</strong></summary>

- **● button** (round pad, left): steps to the next sensor (`DEV`, `LOG`, `WIFI`), or acknowledges an active alert.
- **✕ button** (X pad, right): tap to reboot; hold `5 s` to toggle the Wi-Fi setup portal (settings kept); hold `15 s` for factory reset.
- **LEDs:** `STATUS` heartbeat · `NET` green = MQTT, amber = Wi-Fi only, blinking blue = setup portal, blinking red = offline · `SENS` flashes on each sample.
</details>

---

## Screens

### Web UI (Offline Dark/Light Instrument Console)

| Tank Level | Pressure &amp; Pump Diagnostics | Radiation (Alert Active) |
| :---: | :---: | :---: |
| <img src="doc/images/webui-phone-tank.png" alt="Tank level HUD with cutaway gauge and 24h depletion forecast" width="250"> | <img src="doc/images/webui-phone-pressure.png" alt="Pressure HUD with operating zone bar and pump-cycle diagnostics" width="250"> | <img src="doc/images/webui-phone-radiation-high.png" alt="Radiation HUD with log-scale dose bands and active alert banner" width="250"> |
| Cutaway level &amp; 24 h depletion forecast | Operating zone bar &amp; live pump short-cycle check | Log-scale dose bands with 1-tap acknowledge |

<details>
<summary><strong>Desktop HUD, Settings, Events timeline &amp; OLED pages</strong></summary>

<br>

<p align="center">
  <img src="doc/images/oled-pages.png" alt="OLED pages of a node running four sensors: tank, pressure, radiation, water meter, DEV, LOG, WIFI and alert pop-ups" width="900">
</p>

- **OLED layout:** One page per active sensor (reading, 56-point trend with dotted alert limits, diagnostics, 24 h min/max or peak flow), plus shared `DEV`, `LOG`, and `WIFI` pages. *(If upside down on first bring-up, set `DISPLAY_ROTATION = 3` in `lib/Display/Display.cpp`.)*

<img src="doc/images/webui-desktop.png" alt="Desktop HUD with persistent safety strip and sensor cards" width="820">

<img src="doc/images/webui-settings.png" alt="Settings tab with per-sensor pole badges, parameters and alert switches" width="820">

<img src="doc/images/webui-events.png" alt="Events tab merging device events and WebSocket system logs" width="820">

- **Persistent safety strip:** Live WS status, relay interlock (`0.6 s` press-and-hold in manual mode), active alarms, **Bench** commissioning toggle (flips cards to live `J2` pinouts &amp; 1-tap calibration), and Dark/Light toggle (`doc/ui-ux-brand-system.md`).

</details>

<details>
<summary><strong>HTTP &amp; WebSocket API reference</strong></summary>

- `GET /api/v1/status` (also pushed as WebSocket `stats_update`): device diagnostics, relay state/source, `events`, and `sensors[]` (`id`, `name`, `screen`, `stats[]`, `limits`).
- `GET /api/v1/chart?sensor=<id>`: 24 h history (`points`, `span_seconds`, `unit`).
- `GET / POST /api/v1/config`: device settings + enabled `sensors` (`"analog_distance,pulse_meter"`) with prefixed keys (`ad.*`, `ud.*`, `av.*`, `rc.*`, `pm.*`); pole clashes return `400`.
- `POST /api/v1/relay?state=on|off` (`409` while alert-driven), `POST /api/v1/alert/ack[?sensor=<id>]`, `POST /api/v1/restart`, `POST /api/v1/reset`, `POST /api/v1/upload`.
</details>

---

## Connecting the Sensors

Any combination of the five sensors runs concurrently on its own poles (join the wires outside the case when several sensors share `+5V` or `GND`: each pole takes one wire of up to `0.75 mm²`). Enable wired sensors under **Settings → Sensors** and save.

| Terminal | Pole | Function |
| :--- | :--- | :--- |
| **J1** (bottom) | `1 GND · 2 VIN` | `9–30 V DC` input (**use `24 V`** for 4–20 mA probes) |
| **Sensor bank** (top, `3.5 mm` screw terminals) | `1 +5V` | `5 V` sensor supply (at most `150 mA` for all sensors together) |
| | `2 +24V` | Protected `J1` loop power (`≈ VIN − 0.5 V`) |
| | `3 4-20mA` | `4–20 mA` loop input (`120 Ω` shunt, `50 mA` PTC) |
| | `4 0-10V` | `0–10 V` / `0.5–4.5 V` analog voltage input |
| | `5 IO1 · 6 IO2` | Protected digital: Ultrasonic `ECHO` (`IO1`) / `TRIG` (`IO2`) |
| | `7 IO3 · 8 IO4` | Protected digital: Geiger pulses (`IO3`) / Meter pulses (`IO4`) |
| | `9, 10 GND` | Sensor ground |
| **J4** (bottom) | `1 COM · 2 NO · 3 NC` | Reinforced `230 VAC ≤ 2 A` relay output (needs an external `2 A` fuse; see [mains notes](hardware/releases/v1/README.md)) |

*Digital inputs `IO1–IO4` have `330 Ω` series resistors, `3.3 V` Schottky clamps, and `4.7 kΩ` pull-ups for direct `5 V` or open-collector connection. Never connect `24 V` to them.*

<details>
<summary><strong>1. Ultrasonic distance meter</strong> (JSN-SR04T / HC-SR04 — <code>ultrasonic_distance</code>)</summary>

| Sensor pin | Terminal |
| :--- | :--- |
| `VCC (5V)` / `GND` | `1 +5V` / `9 GND` |
| `TRIG` / `ECHO` | `6 IO2` / `5 IO1` |

Set **Empty Distance**, **Full Distance** (`>= 25 cm` for JSN-SR04T; `>= 2 cm` for HC-SR04), and optional **Total Volume (L)**. Point straight down away from walls/pipes; missing echoes trigger a wiring fault.
</details>

<details>
<summary><strong>2. Analog 4–20 mA level probe</strong> (e.g. SWK-LT100 — <code>analog_distance</code>)</summary>

| Probe wire | Terminal |
| :--- | :--- |
| Red (`+`) / Black (`−`) | `2 +24V` / `3 4-20mA` |
| Shield (box end only) | `10 GND` |

Feed `J1` with `24 V`. Configure **Sensor Range (m)**, **Empty/Full Reading (cm)**, and optional **Total Volume (L)**. Keep the cable's atmospheric vent tube dry and unkinked. `< 3.6 mA` reports a NAMUR NE43 wire-break fault; shorts trip the resettable `50 mA` PTC.
</details>

<details>
<summary><strong>3. Pressure / 0–10 V sensor</strong> (0.5–4.5 V or 0–5 V — <code>analog_voltage</code>)</summary>

| Sensor wire | Terminal |
| :--- | :--- |
| Supply `+` / `GND` | `1 +5V` (5 V sensors) or `2 +24V` (9–30 V sensors) / `9 or 10 GND` |
| Signal output | `4 0-10V` |

Configure min/max output voltage (`0.5–4.5 V` default detects broken wires near `0 V`; `0–5 V` also supported), range, unit (`bar`, `psi`, `kPa`), decimals, and 4-char title. Inputs `> 10%` over range report a fault.
</details>

<details>
<summary><strong>4. Radiation counter</strong> (CAJOE RadiationD-v1.1 — <code>radiation_counter</code>)</summary>

| CAJOE P3 pin | Terminal |
| :--- | :--- |
| `5V` / `GND` | `1 +5V` / `9 or 10 GND` |
| `VIN` (pulse output) | `7 IO3` |

Select your Geiger tube preset (`J305`, `M4011`, `SBM-20`, `STS-5`, `SI-29BG`, `SBM-19`, `LND 712`, `SI-3BG`, or custom) and **Alert Threshold (µSv/h 5 min avg)**. *Safety: tube runs at `~400 V` — never touch the HV side while powered.* First reading takes 1 min; 5 min with zero pulses flags a fault.
</details>

<details>
<summary><strong>5. Pulse meter &amp; optical dial reader</strong> (water, gas, oil — <code>pulse_meter</code>)</summary>

Counts one pulse per `K` litres on `8 IO4` from our optical dial reader, `B METERS IWM-PL3` (`white -> 8 IO4`, `brown -> 9/10 GND`), gas reed contacts, or any open-collector/`3.3–5 V` pulse source. Configure **Medium** (sets HA Energy Dashboard class), **Litres per Pulse (K)**, **Meter Reading (m³)**, **Min Pulse Gap (ms)** (`50 ms`), and **Leak Alert after (h)**.

**Optical dial reader add-on** ([`hardware/releases/v1/reader/`](hardware/releases/v1/reader), [`accessories/dial_reader/`](hardware/releases/v1/accessories/dial_reader)):

| Reader (`WAGO 2059`) | Sensor bank |
| :--- | :--- |
| `1 +5V` / `2 GND` / `3 PULSE` | `1 +5V` / `9 or 10 GND` / `8 IO4` |

1. Test-print `dial_reader_test_ring.stl` and verify twist-lock grip on your dial hooks.
2. Mount PCB in carrier, thread the wires through the lid hole, push them into `J1`, fasten the lid (`3× M2×6`), and twist-lock onto the glass.
3. Open a tap slightly, rotate carrier until the red LED toggles once per wheel turn, and center the `SET` trimmer between switching limits.
</details>

---

## Alerts, Relay &amp; Setup

- **Per-sensor alerts:** Set independent low/high limits and clear hysteresis per sensor in **Settings → Sensors** (applies live without restart).
- **Relay ownership:** Choose **Manual** (Web UI / MQTT / HA) or bind the relay to one sensor's alert (**On** or **Off during alert**). Rule-owned relays refuse manual overrides and hold state on sensor fault.
- **First-time Wi-Fi setup:** Flash firmware -> join AP `ESP_<ChipID>` (shown on OLED) -> enter Wi-Fi credentials -> open the device IP to enable sensors and MQTT.

## Home Assistant and MQTT

Home Assistant auto-discovers one device containing all active sensor entities (prefixed by plugin ID so sensors never collide), heap/RSSI/uptime diagnostics, and the relay switch.

<details>
<summary><strong>MQTT topics &amp; JSON payload examples</strong></summary>

```text
<device_name>/stat/<plugin_id>   per-sensor telemetry at its publish interval
<device_name>/diag               heap, RSSI, uptime, version (every 30 s)
<device_name>/availability       LWT: "online" / "offline"
<device_name>/relay              relay state ON / OFF
<device_name>/relay/set          relay command ON / OFF
```

```json
{ "relative": 0.73, "absolute": 1.12, "measured": 1.51, "raw": 1.55, "connected": true, "volume": 2340, "flow_rate": 0.42, "usage_24h": 187.3 }
{ "value": 3.4, "voltage": 1.86, "connected": true }
{ "cpm": 42, "dose": 0.34, "dose_avg_5m": 0.29, "counts_total": 183412, "alert": false }
{ "state": "active", "heap": 41520, "rssi": -62, "uptime_s": 3602, "version": "v2026.09.03.2214" }
```

</details>

---

## Build, Flash, Test

Target: `xiao_c6` (USB) / `xiao_c6_ota` (network) via Docker-pinned PlatformIO `6.1.19` (`pioarduino` / Arduino-ESP32 3.x):

```bash
# Build firmware & run the 188 native unit tests in Docker
docker compose --profile firmware run --rm -T firmware "pio run -e xiao_c6"
docker compose --profile firmware run --rm -T firmware "pio test -e native"

# Flash via USB or network OTA
pio run -e xiao_c6 -t upload
pio run -e xiao_c6_ota -t upload --upload-port <DEVICE_IP>
```

<details>
<summary><strong>Release bundles, hardware pipeline &amp; regenerating README images</strong></summary>

- **Release assets (`python3 tools/package_release.py`):** `firmware.bin` (Web UI OTA, keeps settings), `firmware-full-usb.bin` (full `0x0` flash via `esptool.py` or [esptool-js](https://espressif.github.io/esptool-js/)), `esp-measurement-platform-hardware.zip`, and `SHA256SUMS.txt`.
- **Hardware &amp; CAD pipeline:** `python3 hardware/scripts/build.py` (SKiDL -> placement -> [fastroute](https://github.com/parisxmas/fastroute) -> DRC/SPICE/CAD checks) in the shared [hardware-toolchains](https://github.com/vbartusevicius/hardware-toolchains) images.
- **IDE clangd:** `./setup-ide.sh`.

### Regenerating the images

`python3 tools/readme_images/render.py` rebuilds `doc/images/` from `lib/Display`, `data/` (mock + headless Chrome), and `hardware/releases/v1` renders (requires Pillow, Chrome, and one `pio run -e xiao_c6`).

</details>

| Folder | Contents |
| :--- | :--- |
| [`src/`](src/) &amp; [`lib/`](lib/) | ESP32-C6 firmware (`SensorHub`, 5 sensor plugins, `PortraitPages` OLED, `WebApi`, MQTT HA discovery) |
| [`data/`](data/) | Offline Web UI (embedded gzip into firmware on build) |
| [`hardware/`](hardware/) | SKiDL circuits, KiCad layouts, FastRoute scripts, SPICE/pinout gates, release `v1` |
| [`mechanical/`](mechanical/) | Parametric CadQuery 1-DIN clamshell, wall-mount box, optical dial reader &amp; accessories |
| [`tools/`](tools/) | Web UI mock server, release packager, image renderer |

Contributor &amp; agent guide: [AGENTS.md](AGENTS.md).

## Licensing

Hardware designs are licensed under CERN-OHL-S-2.0
(CERN-OHL-P-2.0 for separately identified permissive documentation).
Firmware and software are dual-licensed under MIT or GPL-3.0-or-later.
Third-party GPL components remain GPL-licensed. See [LICENSE.md](LICENSE.md).
