# esp-measurement-platform v1 — function-trace audit (2nd pass)

Sources: released `hardware/releases/v1/{main,ui,reader,panel}/*.kicad_pcb` pad→net dump (full table in /tmp/gate/work/esp_pads.txt),
datasheets in /tmp/gate/ds (LCSC API `wm/product/detail` for MPN/variant/param confirmation).

## BOARD-KILLER — FFC main J3 <-> ui J1 cable type
- BOM `order_lcsc.csv`: C5242660 = DEALON `FC-0.5B-8P-50mm`.
- LCSC paramVOList for C5242660: `Contact Location = Same Side` (同向). LCSC spec for FC-0.5A-8P-50mm (C5242661): `Contact Location = Reverse`. DEALON suffix is counterintuitive: **"B" = Same Side (Type A), "A" = Reverse (Type B)**.
- 3-D derivation (independent of repo test): enc axes x=width,y=height,z=depth(rail→front).
  - main = vertical left-wall board, F.Cu faces +x. J3 at enc(z≈36.4,y≈44–47.6): cable exits toward +z; signal row pin1→pin8 runs +y; bottom-contact (C2856797 = "BOTTOM CNT", XUNPU FPC-05F-8PH20) → contacts face −x.
  - ui = vertical board parallel to front, F.Cu faces +z (z≈54.2–55.4). J1 at enc(y≈32.9): cable travels +y into connector; pin1→pin8 runs −x; contacts face −z.
  - Required material rotation R: t:+z→+y, contacts:−x→−z, pin1-offset −y→+x. For Type A (same material face = contact face at both ends) det(frame)=+1 achievable BUT pin1 offset maps to −x = ui pin8 → **pin1↔pin8 reversal**. Type B (opposite faces) makes pin1→pin1. Repo test `test_ffc_3d_chirality_and_top_only_smt` independently asserts det_ui=+1 = Type-B required — same answer.
- Consequence of Type A: J3.1(+3V3)→J1.8(GND) and J3.8(GND)→J1.1(+3V3): **+3V3 shorted to GND**; J3.5(+5V)→J1.4(LED_DATA) and J3.4(LED_DATA)→J1.5(+5V): +5V onto XIAO GPIO21; SDA↔BTN_LADDER, SCL↔GND swaps. Dead on arrival.
- Minimal fix: order **DEALON FC-0.5A-8P-50mm (LCSC C5242661, Reverse)**; keep both connectors as-is.

## DEGRADED — F2 50 mA PTC inside the 4–20 mA shunt path
- MF-USMF005-2 (C118758), Bourns MF-USMF series p1: `Ihold 0.05A, Itrip 0.15A, RMin 2.800 Ω, R1Max 50.000 Ω`.
- Loop: MA_TERM → F2 → MA_SHUNT → R5||R6 = 120 Ω → GND. PTC is IN SERIES with the measured shunt: V(MA_MCU) = I·(120+Rptc) → gain error +2.3 % (cold, 2.8 Ω) up to +42 % (post-trip 50 Ω); at Rptc=50 Ω, 20 mA → 3.4 V saturates the ADC.
- Minimal fix: sense across the 120 Ω only (Kelvin: move F2 to MA_TERM→J2 side) or accept + calibrate per unit.
- 24 V miswire onto MA_TERM: 24/(120+2.8)≈195 mA > Itrip 150 mA → trips; MA_SHUNT transient clamped by R7 10 k + BAT54S D3 → ~2 mA into +3V3. OK.

## PASS / verified contested items
- SCT2601TVBR (C2931912, TSOT-23-6): datasheet p2 pin table `1 BST,2 GND,3 FB,4 EN,5 VIN,6 SW` = board nets exactly. FB ref `0.765 V ±2.5 %` → Vout = 0.765·(150+27)/27 = 5.02 V ✓. EN divider 100k/20k → UVLO≈6.8 V, EN pin sees ≤5 V ✓. VIN abs max 65 V; SMAJ30A clamps ~48.4 V ✓. L1 22 µH 1.1 A Isat ≥ 0.6 A + ripple ✓.
- HF41F/5-Z8S (C41432860): ordering code decoded = 5 V coil, Z=1 Form C, 8=flat-pack, S=sealed (Hongfa EN datasheet, LCSC productIntroEn "5V 6A One set of changeover"). Coil 147 Ω ±10 % → 34 mA. Pad order L→R (x=−12.6,−8.82,2.52,7.56,12.6; pitch 3.78/11.34/5.04/5.04) matches Finder 34.51 copper-side A2,A1,12,11,14 = coil,coil,NC,COM,NO = board nets RELAY_COIL_N,+5V,NC,COM,NO ✓. J4: COM/NO/NC consistent.
- Relay drive: Q1 MMBT3904 Ib=(3.3−0.7)/470=5.5 mA, Ic=34 mA, forced β≈6 → saturated; RELAY_MCU=GPIO19 (D8 on XIAO-C6, not a strap pin); R15 10 k keeps relay off while unprogrammed ✓. D7 SS34 flyback K→+5V,A→coil ✓.
- TCRT5000 (C2984661) on reader B.Cu: Vishay ds83760 top view C(topL),E(botL),A(topR),K(botR); footprint descr matches (1=A,2=K,3=C,4=E at JLC OPTO-TH positions); nets IR_A(→220R→+5V_S),GND,+5V_C,SENSE_E(4.7k→GND) electrically correct. Assembly orientation (flipped on B.Cu) = bench risk only.
- LMV331IDBVR (C34731): TI SLCS136V Table 4-1 DBV: `1=IN+,2=GND,3=IN−,4=OUT,5=VCC` = board (SENSE_IN,GND,THRESHOLD,CMP_OUT,+5V_S) ✓. Open-collector OUT; pull-up via R5 1 k+D2 LED to +5V_S + R4 470 k hysteresis → HIGH ≈3.3–4.7 V into main IO (clamped ~3.6 V by BAT54S, ~2 mA injection — acceptable).
- XIAO pin map (Seeed wiki): D8=SCK=GPIO19, D9=MISO=GPIO20, D10=MOSI=GPIO18 → Board.h RELAY=D8/GPIO19, IO3=D9/GPIO20, IO4=D10/GPIO18 matches pads 9/10/11 ✓; IO1=D7/GPIO17, IO2=D6/GPIO16 ✓; ADC pins GPIO0/1/2 on V0_10/MA/BTN ✓; SDA/SCL GPIO22/23 ✓.
- XIAO 5V pin = USB VBUS node (no diode to USB; Seeed requires external Schottky — D12 SS34 provides it, anode at +5V). Board-powered: +5V_XIAO≈4.66 V → SGM6029 OK; buck 5 V back-feeds VBUS at <5 V (tolerable, current-limited by buck). USB-only: D12 blocks VBUS→+5V → relay/WS2812/sensor-5V dead (flashing mode only) — by design, RISK.
- OLED J2 14-pin hotbar on B.Cu: JLX12864OLED-S096W manual Table 1: 1 C2P,2 C2N,3 C1P,4 C1N,5 VBAT→VDD,6 VBREF(NC),7 VSS,8 VDD,9 RES#,10 SCL,11 SDA,12 IREF(390k→VSS),13 VCOMH,14 VCC — board nets identical 1:1 (IREF uses 470 k → slightly dimmer, fine). Tail wraps over top edge to B.Cu: fold axis ∥ x preserves pin order ✓ (mechanical fit per ui_stackup).
- ESP32-C6 ADC (ds Table 5-6): ATTEN3/12 dB effective range 0–3300 mV, ±40 mV; inputs 3.125 V (0–10 V) and 2.88 V (24 mA loop) inside range; abs max 3.6 V not exceeded; BAT54S clamps ✓.
- IO1–IO4 terminals: 330 Ω series + BAT54S (series pair, mid pin = signal, ends GND/3V3 — correct topology) + 4.7 k pull-up ✓.
- Sensor supplies on J2: pin1 +5V, pin2 +24V_LOOP (post-F1/D2/D1-TVS), GND on J5/J6 ✓.
- Diode conventions: pad1=K consistent: D2 SS36 (VIN_FUSED→+24V_LOOP rev-pol), D9 SS36 catch (A=GND,K=SW), D12 SS34 (+5V→+5V_XIAO), D7 SS34 flyback, D8 5V6 zener clamp on +5V, D1 SMAJ30A K→+24V_LOOP ✓.
- DRC: all 4 boards 0 errors / 0 unconnected; DRU has scoped courtyard_clearance −100 mm only under raised U3 (INFO, not a defect).

## RISK (bench)
- +5V budget: SCT2601 0.6 A continuous. Worst case: XIAO C6 Wi-Fi TX burst (~0.25–0.3 A @5 V) + relay 34 mA + 3×WS2812 ≤45 mA + AHCT + external sensor on J2.1 (unbounded) → 0.43–0.5 A typical, margin thin if sensor draws >150 mA.
- LED_DATA (GPIO21) floats until firmware drives → AHCT input float → random LED state at boot (cosmetic).
- Reader powered via main: high level ~5 V into clamped IO (covered above).

## UNKNOWN
- DEALON drawing itself unreadable (vector-only PDF, no vision); "Same Side" taken from LCSC param table + 4 corroborating LCSC listings for FC-0.5B family ("Reverse" for every FC-0.5A part) — high confidence but the physical cable should be continuity-checked on receipt.
- OLED solder-tail contact side vs B.Cu pad face: drawing image unreadable; electrical order verified 1:1.
- Relay creepage distances claimed in README not re-measured in Gerbers (pad-to-pad 11.34 mm coil↔contact seen in footprint).
