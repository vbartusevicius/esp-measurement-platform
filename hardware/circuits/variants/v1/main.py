"""V1 main board (vertical along the left wall of the 1-DIN case, 39.8 x 77.4 mm,
4 layers, 1.2 mm).

Connectors (wire entries parallel to the board, M2/M2.5 screw heads facing +X
towards the enclosure's right wall and reached through screwdriver-access
openings; THT screw terminals J1/J2/J5/J6 are hand-soldered and excluded from
JLCPCB SMT BOM/CPL, and JLCPCB assembles only the top side of v1/panel):
  - Bottom shoulder (wire entry facing -y, flush with y=0):
      J1 (Cixi Kefa KF350-3.5-2P, LCSC C474892, 2 poles, 3.5 mm THT screw, 300 V / 10 A, SELV, hand-fitted):
        1 = GND  (DC input ground — on the far side)
        2 = VIN+ (9-30 V DC input, nominal 24 V)
      --- 8.0 mm reinforced creepage keepout + 1.6 mm milled PCB slot ---
      J4 (Degson DG127-5.08-03P screw terminal, 3 poles, RELAY domain, 230 VAC up to 2 A
          resistive via Hongfa HF41F/5-Z8S 6 A reinforced SPDT relay):
        1 = COM  (Relay Common)
        2 = NO   (Relay Normally Open)
        3 = NC   (Relay Normally Closed)
  - Top shoulder (wire entry facing +y, flush with y=81): 10-pole sensor bank, SELV domain,
    vertical 3.5 mm THT screw terminals (300 V / 10 A, hand-fitted):
    LXW128V-3.50-4P (J2, C53447011, poles 1-4) + KF350-3.5-3P (J5, C474893, poles 5-7) + KF350-3.5-3P (J6, C474893, poles 8-10):
        1 = +5V    (Regulated 600 mA sensor supply out)
        2 = +24V   (Protected loop supply out)
        3 = 4-20mA (Dedicated 4-20 mA loop input, 50 mA PTC + 120R shunt built-in)
        4 = 0-10V  (Dedicated 0-5V / 0.4-4.5V / 0-10V / 2-10V input, 22k/10k divider)
        5 = IO1    (Protected ECHO / SDA / RX)
        6 = IO2    (Protected TRIG / SCL / TX)
        7 = IO3    (Protected Geiger PULSE)
        8 = IO4    (Protected meter pulse (dial reader / open collector))
        9 = GND    (Sensor ground)
       10 = GND    (Sensor ground)
  - Internal UI link:
      J3: 8-pin 0.5 mm FFC to the front UI board J1 (opposite-side-contact cable)
"""

from builtins import NC

from blocks import mcu_xiao, power_24v, sensor_io
from common import block, part, power, power_flag, src

FPC_8P = "gateway_fp:FPC_Kinghelm_KH-FPC0.5-H1.2SMT-8P"
KF350_2P = "gateway_fp:TerminalBlock_Kefa_KF350-3.5-2P"
SCREW_3P = "gateway_fp:TerminalBlock_Degson_DG127-5.08-03P"
LXW128_4P = "gateway_fp:TerminalBlock_LXW_LXW128V-3.50-4P"
KF350_3P = "gateway_fp:TerminalBlock_Kefa_KF350-3.5-3P"
UI_LINK = ("+3V3", "GND", "BTN_LADDER", "LED_DATA", "+5V", "I2C_SDA", "I2C_SCL", "GND")


def ffc(value, ref, source):
    return part("Connector", "Conn_01x08_Socket", "KH-FPC0.5-H1.2SMT-8P-QCHF", FPC_8P,
                src(mpn="KH-FPC0.5-H1.2SMT-8P-QCHF", mfr="Kinghelm", lcsc="C48532769", source=source), ref=ref)


def wire(conn, names, nets):
    for pin, name in enumerate(names, start=1):
        conn[pin] += NC if name is None else nets[name]


def build():
    gnd = power("GND")
    v3 = power("+3V3")
    power_flag(gnd)
    power_flag(v3)

    pwr = power_24v.build(gnd)
    vin_raw, v24_loop, v5 = pwr["vin_raw"], pwr["v24_loop"], pwr["v5"]

    s_io = sensor_io.build(gnd, v3, v5)
    ui = mcu_xiao.build(gnd, v3, v5, s_io)

    block("terminals_bottom")
    j1 = part("Connector", "Screw_Terminal_01x02", "KF350-3.5-2P", KF350_2P,
              src(mpn="KF350-3.5-2P", mfr="Cixi Kefa Elec", lcsc="C474892", hand=True,
                  source="Bottom-front 2-pole 3.5 mm THT screw terminal (300 V / 10 A, SELV, hand-fitted): "
                         "1=GND, 2=VIN+ (9-30 V); screws reached through the case's right side"),
              ref="J1")
    j1[1] += gnd
    j1[2] += vin_raw
    power_flag(vin_raw)

    j4 = part("Connector", "Screw_Terminal_01x03", "DG127-5.08-03P", SCREW_3P,
              src(mpn="DG127-5.08-03P-14-1002A(H)", mfr="DEGSON", lcsc="C669321",
                  source="Bottom-rear 3-pole 5.08 mm screw terminal (230 VAC relay output, IEC 250 V / 15 A): "
                         "1=COM, 2=NO, 3=NC; screws reached through the case's right side"),
              ref="J4")
    j4[1] += s_io["relay_com"]
    j4[2] += s_io["relay_no"]
    j4[3] += s_io["relay_nc"]
    for net in (s_io["relay_nc"], s_io["relay_com"], s_io["relay_no"]):
        power_flag(net)

    block("terminals_top")
    j2 = part("Connector", "Screw_Terminal_01x04", "LXW128V-3.50-4P", LXW128_4P,
              src(mpn="LXW128V-3.50-4P", mfr="LXWCONN", lcsc="C53447011", hand=True,
                  source="Top sensor bank poles 1..4 (3.5 mm THT screw, 300 V / 10 A, hand-fitted): "
                         "1=+5V, 2=+24V, 3=4-20mA, 4=0-10V; screws reached through the case's right side"),
              ref="J2")
    j2[1] += v5
    j2[2] += v24_loop
    j2[3] += s_io["ma_term"]
    j2[4] += s_io["v0_10_term"]

    j5 = part("Connector", "Screw_Terminal_01x03", "KF350-3.5-3P", KF350_3P,
              src(mpn="KF350-3.5-3P", mfr="Cixi Kefa Elec", lcsc="C474893", hand=True,
                  source="Top sensor bank poles 5..7 (3.5 mm THT screw, 300 V / 10 A, hand-fitted): "
                         "1=IO1 (ECHO/SDA/RX), 2=IO2 (TRIG/SCL/TX), 3=IO3 (Geiger PULSE)"),
              ref="J5")
    j5[1] += s_io["io1_term"]
    j5[2] += s_io["io2_term"]
    j5[3] += s_io["io3_term"]

    j6 = part("Connector", "Screw_Terminal_01x03", "KF350-3.5-3P", KF350_3P,
              src(mpn="KF350-3.5-3P", mfr="Cixi Kefa Elec", lcsc="C474893", hand=True,
                  source="Top sensor bank poles 8..10 (3.5 mm THT screw, 300 V / 10 A, hand-fitted): "
                         "1=IO4 (meter pulse), 2=GND, 3=GND"),
              ref="J6")
    j6[1] += s_io["io4_term"]
    j6[2] += gnd
    j6[3] += gnd

    block("int_ui")
    nets = {
        "BTN_LADDER": ui["btn_ladder"],
        "LED_DATA": ui["led_data"],
        "I2C_SDA": ui["sda"],
        "I2C_SCL": ui["scl"],
        "+5V": v5,
        "+3V3": v3,
        "GND": gnd,
    }
    wire(ffc("UI board", "J3", "8-pin 0.5 mm FFC to the UI board J1"), UI_LINK, nets)


NET_CLASSES = {
    "SELV": [
        "GND", "+3V3", "BTN_LADDER", "LED_DATA", "I2C_SDA", "I2C_SCL",
        "MA_TERM", "MA_SHUNT", "MA_MCU", "V0_10_TERM", "V0_10_MCU",
        "IO1_TERM", "IO1_MCU", "IO2_TERM", "IO2_MCU", "IO3_TERM", "IO3_MCU", "IO4_TERM", "IO4_MCU",
        "RELAY_MCU", "RELAY_BASE", "RELAY_COIL_N",
        "BUCK5_SW", "Net-*",
    ],
    "SELV-Power": [
        "VIN_RAW", "VIN_FUSED", "+24V_LOOP", "+5V", "+5V_XIAO",
    ],
    "RELAY-Power": [
        "RELAY_NC", "RELAY_COM", "RELAY_NO",
    ],
}
