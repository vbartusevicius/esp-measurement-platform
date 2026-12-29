# EVT Bench Bring-Up Plan — ESP Measurement Platform (`v1`, XIAO ESP32-C6)

Generated: 2026-12-03. Covers `main` + `ui` (1-DIN controller) and `reader` (optical dial reader accessory).
Commit all raw logs/CSVs/photos under `bench/results/<YYYY-MM-DD>-evt-v1/` before closing `P2_EVT_PROTO` in `product/state.yaml`.

## Safety Warning
- **Do NOT apply 230 VAC to `J4` during EVT bring-up.** Test `J4` strictly with a SELV (`12–24 V DC` / ohmmeter) load. Even in lab tests, mains requires an isolation transformer, `2 A` fuse, and closed UL94 V-0 enclosure.

---

## Stage 0 — Unpowered Inspection & Mechanical Dry-Fit
1. Inspect `main`, `ui`, and `reader` PCBAs: `D1` (`SMAJ30A`), `D2`/`D9` (`SS36`), `D3–D6`/`D10–D11` (`BAT54S`), `K1` (`HF41F/5-Z8S`), and `reader:U1` (`TCRT5000` pinout A/K/C/E).
2. Hand-solder the screw terminals `J1`, `J2`, `J5`, `J6` (wire entries towards the board edge) and `2x` 1x7 `5.0 mm` XIAO sockets on `main`. Fit and lock the FFC in `ui:J1`, then solder the 14-pin OLED FPC onto `ui:J2` (the OLED covers `J1`).
3. Dry-fit `main` + `ui` + 8-pin FFC (`DEALON FC-0.5A-8P-50mm`) inside the 1-DIN printed enclosure: check the FFC with a DMM **before** powering, from the `J1` GND terminal to `ui:J2`: pad 7 connects, pads 5 and 8 do not, verify OLED FPC tail fold clears cover rails, and verify the spring button levers actuate `SW1`/`SW2` (`B3U-1000P`) cleanly.
4. Check rail-to-GND resistance (`VIN+`, `+5V`, `+3V3` > `1 kΩ`, XIAO unplugged).

---

## Stage 1 — Current-Limited Power-Up (`main` + `ui`)
1. Power `J1` at `24.0 V`, **`I_lim = 120 mA`** (XIAO unplugged):
   - Verify `+5V` (`SCT2601`) = `4.95–5.15 V` (`5.0 V` nominal), sweep `9.0 V -> 30.0 V`.
   - Verify reverse polarity (`-24 V`, `I_lim = 50 mA`) draws `0 mA` (`D2` `SS36` blocks).
2. Flash XIAO ESP32-C6 standalone over USB-C (`HOST_OK=1 esptool.py --chip esp32c6 write_flash 0x0 firmware-full-usb.bin`).
3. Seat XIAO, connect `ui` via verified FFC, power `J1` at `24.0 V` (`I_lim = 350 mA`):
   - Confirm clean boot, `+3V3` = `3.23–3.37 V`, OLED illuminates (record whether `U8G2_R1` or `U8G2_R3` is upright!).
   - Verify `WS2812B` (`ui:D1–D3`) RGB color mapping and `SW1`/`SW2` ADC ladder values: left ● (`SW1`) `1.65 V` steps the page, right ✕ (`SW2`) `2.20 V` reboots on a tap.
   - Fit the closed case on a steel DIN rail in the closed cabinet and record Wi-Fi RSSI: better than `-75 dBm`. The antenna sits about 4 mm from the rail.

---

## Stage 2 — Sensor Inputs, Relay & IRAM Stress Tests

| Test ID | Channel / Pins | Procedure | Pass Criterion |
| --- | --- | --- | --- |
| `EVT-420` | `J2.3` (`4–20 mA`, `D1/GPIO1`) | Inject `4.0 mA`, `12.0 mA`, `20.0 mA`, `23.0 mA` (NAMUR over-range) via current source | Reads `0.48 V`, `1.44 V`, `2.40 V`, `2.76 V` (`±2%`); verify `50 mA` PTC (`F2`) protects against accidental `+24 V` mis-wire |
| `EVT-010` | `J2.4` (`0–10 V`, `D0/GPIO0`) | Inject `0.0 V`, `5.0 V`, `10.0 V` | `0.0 V`, `1.56 V`, `3.125 V` at ADC (`±2%`) |
| `EVT-IO12` | `IO1`/`IO2` (`D7/GPIO17`, `D6/GPIO16`) | Connect a TRIG/ECHO ultrasonic sensor (`JSN-SR04T`) with `1 m` cable | Stable distance; `ECHO` at the MCU pin stays below `3.6 V` |
| `EVT-IRAM` | `IO3`/`IO4` (`D9/GPIO20`, `D10/GPIO18`) | Feed `1 kHz` pulse train into `IO3`/`IO4` while saving Web UI settings to NVS (flash cache disabled) | **Zero** Guru Meditation / cache-disabled ISR crashes across 20 saves |
| `EVT-RLY` | `J4` (`COM/NO/NC`, SELV test only) | Toggle relay via Home Assistant MQTT auto-discovery & local limit trigger | HA discovers all entities (`MQTT_BUFFER_SIZE=1024`), relay clicks cleanly, `R_on < 0.2 Ω` |
| `EVT-RDR` | `reader` (`TCRT5000` + `LMV331`) | Fit printed bayonet ring onto real water meter; tune `RV1` pot; monitor comparator pulses across 1 full dial revolution | Clean digital pulse per dial pass through glass; the sensor signal swings `>= 200 mV` around the threshold (the comparator hysteresis is `67 mV`) |
