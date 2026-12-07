# BOM Cost-Down Roadmap & Applied Swaps — `esp-measurement-platform` (2026-12-07)

Executed via `/hardware-product-os:bom-cost-down --apply` with live JLCPCB API verification (`2026-12-07`) and full Docker `eda` release + `114/114` test verification.

## 1. Quick Wins Applied (Zero Respin — Live-Verified JLCPCB Basic Swaps)

| Designator(s) / Key | Before (Extended) | After (JLCPCB Basic) | Live Stock | Feeder Saved |
| --- | --- | --- | ---: | ---: |
| `100k 0805` (`common.py`) | `C96346` (`RC0805FR-07100KL`, YAGEO) | **`C149504`** (`0805W8F1003T5E`, UNI-ROYAL) | `2,999,384` | `−$3.00/order` |
| `1u 50V 0805` (`common.py`) | `C91185` (`CC0805KKX7R9BB105`, YAGEO) | **`C28323`** (`CL21B105KBFNNNE`, Samsung X7R) | `3,799,031` | `−$3.00/order` |
| `reader:D1` (`B5819W`) | `C64885` (`B5819W`, MDD) | **`C8598`** (`B5819W SL`, CJ SOD-123) | `1,823,316` | `−$3.00/order` |

- **Totals Applied:** `Basic` parts **`15 -> 18`**, `Extended` parts **`26 -> 23`** (`−$9.00/order` JLCPCB feeder fees; `−EUR 1.65/unit @ qty_5`, `−EUR 0.17/unit @ qty_50`).
- **Verification:** `jlc_parts.py snapshot` + `release.py v1` (`main`, `ui`, `reader`, `panel` all pin-for-pin OK) + `hardware/tests` **`114 passed`**.

## 2. Rev-B Volume Cost-Down Roadmap (Deferred — Requires Respin)
1. **Single-sided `ui` + `main` consolidation:** Eliminates double-sided Standard PCBA (`~EUR 34/order`) and `2×` 8-pin FPC connectors + cable (`~EUR 1.20/u`).
2. **Socketed XIAO ESP32-C6 -> bare `ESP32-C6-MINI-1` SMT:** Cuts `~EUR 3.50–4.50/u` + hand-fit headers/sockets (`−8 min` labor/u).
3. **WAGO `2086-1204` (`C3309718`, stock `81`, `$1.90`) -> 3.5 mm rising-cage/push-in terminal:** Saves `~EUR 3.50/u` across `J1/J2/J5/J6` and removes the lowest-stock part (`81`).

## 3. Before vs. After Economics (Target `EUR 89.00` ex-VAT)
- `qty_5`: Extended feeder fees drop `~$78 -> ~$69` (`−EUR 1.65/u`); `qty_50` / `qty_100` / `qty_500` GM stays on track (`> 55%` at `qty_50+`).
