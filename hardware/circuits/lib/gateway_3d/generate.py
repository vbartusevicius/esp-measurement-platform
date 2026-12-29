"""STEP models for the project parts KiCad ships no 3D model for.

The STEP files next to this script are library assets referenced by
hardware/scripts/layout.py; rerun after changing a body size (`cad` container):

    python3 hardware/circuits/lib/gateway_3d/generate.py
"""

from pathlib import Path

import cadquery as cq

OUT_DIR = Path(__file__).resolve().parent

C_CHARCOAL = cq.Color(0.11, 0.11, 0.13)
C_LABEL = cq.Color(0.22, 0.22, 0.25)
C_BLACK = cq.Color(0.06, 0.06, 0.08)
C_SILVER = cq.Color(0.46, 0.48, 0.52)
C_ALU = cq.Color(0.56, 0.58, 0.62)
C_SHIELD = cq.Color(0.50, 0.51, 0.54)
C_GOLD = cq.Color(0.75, 0.60, 0.18)
C_BLACK_PCB = cq.Color(0.025, 0.025, 0.03)
C_GREEN_TERM = cq.Color(0.08, 0.46, 0.20)
C_IVORY = cq.Color(0.76, 0.74, 0.68)
C_WHITE = cq.Color(0.82, 0.82, 0.84)
C_LED_LENS = cq.Color(0.68, 0.72, 0.65)
C_GREEN_FUSE = cq.Color(0.08, 0.30, 0.15)
C_BLUE = cq.Color(0.05, 0.12, 0.42)

# Part dimensions (body size + height) from datasheets / height table.
# Format: (name, width_mm, depth_mm, height_mm)
# Bodies are centered at origin in X/Y, sitting on the PCB (bottom at z=0).
PARTS = {
    "REM3_DIP24": (31.8, 20.3, 10.7),
    "TerminalBlock_MaiXu_MX126-5.0-02P": (11.6, 9.1, 8.0),
    "TerminalBlock_Kefa_KF142R-5.08-2P": (11.7, 14.2, 11.1),
    "TerminalBlock_Kefa_KF142R-5.08-3P": (16.8, 14.2, 11.1),
    "TerminalBlock_Kefa_KF142R-5.08-4P": (21.9, 14.2, 11.1),
    "TerminalBlock_Kefa_KF142R-5.08-5P": (27.0, 14.2, 11.1),
    "TerminalBlock_Kefa_KF142R-5.08-6P": (32.0, 14.2, 11.1),
    "TerminalBlock_Kefa_KF142R-5.08-7P": (37.1, 14.2, 11.1),
    "TerminalBlock_WAGO_2086-1204_SMD": (14.7, 13.6, 8.3),
    "TerminalBlock_WAGO_2086-1203_SMD": (11.2, 13.6, 8.3),
    "TerminalBlock_WAGO_2086-1202_SMD": (7.7, 13.6, 8.3),
    "Relay_DPDT_Omron_G6K-2F-Y": (6.5, 10.0, 5.2),
    "Relay_DPDT_Omron_G6S-2F": (7.3, 14.8, 9.2),
    "Relay_1A1B_Omron_G6B-2114P": (20.0, 10.9, 11.0),
    "Phoenix_PST_1,0-2-5,75_R32": (8.55, 2.8, 9.9),
    "LED_SK6805-EC15_1.5x1.5mm": (1.5, 1.5, 0.65),
    "FPC_XUNPU_FPC-05F-14PH20": (11.6, 4.5, 2.0),
}


def _export_asm(name: str, parts: list[tuple[cq.Workplane, cq.Color]]) -> Path:
    asm = cq.Assembly()
    for idx, (solid, color) in enumerate(parts):
        asm.add(solid, name=f"p{idx}", color=color)
    step_path = OUT_DIR / f"{name}.step"
    asm.save(str(step_path), exportType="STEP")
    print(f"  {name} -> {step_path.name}")
    return step_path


def _merged(shapes: list[cq.Workplane]) -> cq.Workplane:
    return cq.Workplane("XY").newObject([cq.Compound.makeCompound([s.val() for s in shapes])])


def make_box_model(name, width, depth, height):
    """Create a simple box model centered at origin, sitting on the PCB
    (bottom face at z=0, top face at z=height)."""
    result = cq.Workplane("XY").box(width, depth, height, centered=(True, True, False))
    step_path = OUT_DIR / f"{name}.step"
    cq.exporters.export(result, str(step_path))
    print(f"  {name}: {width}x{depth}x{height} mm -> {step_path.name}")
    return step_path


def make_bent_capacitor(name="CP_Radial_D10.0mm_P5.00mm_Horizontal_Bent", diameter=10.0, length=16.0,
                        pitch=5.0, bend=3.0, axis_height=7.0, lead=0.6, courtyard=(-1.25, 19.25)):
    """Capacitor lying on its side: leads rise from the pads, bend 90 deg and
    enter the body end. Centred on the footprint courtyard like the boxes
    (KiCad model y is the footprint's -y)."""
    centre = sum(courtyard) / 2
    pad_y, body_end = centre, centre - bend
    body = (cq.Workplane("XZ").center(0, axis_height).circle(diameter / 2).extrude(length)
            .translate((0, body_end, 0)))
    for x in (-pitch / 2, pitch / 2):
        rise = cq.Workplane("XY").center(x, pad_y).circle(lead / 2).extrude(axis_height)
        run = (cq.Workplane("XZ").center(x, axis_height).circle(lead / 2).extrude(bend)
               .translate((0, pad_y, 0)))
        body = body.union(rise).union(run)
    step_path = OUT_DIR / f"{name}.step"
    cq.exporters.export(body, str(step_path))
    print(f"  {name}: D{diameter} x {length} mm lying down -> {step_path.name}")


def make_flat_relay(name="Relay_SPDT_Hongfa_HF41F_Flat", width=28.0, depth=15.0, height=5.0,
                    courtyard_y=(-1.4, 15.0), body_y=(-0.25, 14.75)):
    """Flat-pack slim relay lying on its side: body sits on one side of the
    inline pin row. Centred on the footprint courtyard like the boxes (KiCad
    model y is the footprint's -y, i.e. board y_up)."""
    cy_courtyard = sum(courtyard_y) / 2
    cy_body = sum(body_y) / 2
    dy = cy_body - cy_courtyard
    body = (cq.Workplane("XY")
            .box(width, depth, height, centered=(True, True, False))
            .translate((0, dy, 0)))
    print_area = (cq.Workplane("XY").box(width * 0.7, depth * 0.6, 0.03, centered=(True, True, False))
                  .translate((0, dy, height)))
    _export_asm(name, [(body, C_CHARCOAL), (print_area, C_LABEL)])


def make_ws2812b_v6():
    # WS2812B-Mini-V6: 3.5 x 3.5 x 1.9 mm body, 0.8 mm chamfer at pin 3 corner.
    # KiCad y-down pin 3 = (+1.75, +1.75); CadQuery y-up = (+1.75, -1.75).
    body = cq.Workplane("XY").box(3.5, 3.5, 1.9, centered=(True, True, False))
    # Chamfer cut at the pin 3 corner (+X, -Y in CadQuery): 0.8 mm triangular cut.
    chamfer = (cq.Workplane("XY")
               .workplane(offset=0)
               .moveTo(1.75 - 0.8, -1.75).lineTo(1.75, -1.75).lineTo(1.75, -1.75 + 0.8).close()
               .extrude(1.9))
    body = body.cut(chamfer)
    lens = cq.Workplane("XY").circle(1.25).extrude(0.02).translate((0, 0, 1.9))
    _export_asm("LED_WS2812B-MINI-V6", [(body, C_WHITE), (lens, C_LED_LENS)])


def make_fuse_1812():
    w, d, h = 4.5, 3.2, 1.2
    body = cq.Workplane("XY").box(w, d, h, centered=(True, True, False))
    c1 = cq.Workplane("XY").box(0.8, d + 0.04, h + 0.04, centered=(True, True, False)).translate((-w / 2 + 0.4, 0, 0))
    c2 = cq.Workplane("XY").box(0.8, d + 0.04, h + 0.04, centered=(True, True, False)).translate((w / 2 - 0.4, 0, 0))
    _export_asm("Fuse_1812_4532Metric", [(body, C_GREEN_FUSE), (c1, C_SILVER), (c2, C_SILVER)])


def make_fpc(name: str, w: float, d: float, h: float):
    body = cq.Workplane("XY").box(w, d, h - 0.35, centered=(True, True, False))
    latch = cq.Workplane("XY").box(w * 0.84, d * 0.45, 0.35, centered=(True, True, False)).translate((0, -d * 0.15, h - 0.35))
    _export_asm(name, [(body, C_IVORY), (latch, C_CHARCOAL)])


def make_screw_terminal(name: str, poles: int, pitch: float, size: tuple[float, float, float], screw_d: float,
                        x0: float = 0.0):
    """Terminal block with wire entries in the front (-y) and slotted screws in the top; `x0` is the middle pole's x."""
    w, d, h = size
    axes = [x0 + pitch * (k - (poles - 1) / 2) for k in range(poles)]
    body = cq.Workplane("XY").box(w, d, h, centered=(True, True, False)).edges(">Z and <Y").chamfer(1.2)
    entry_w, entry_h = pitch * 0.68, h * 0.42
    for x in axes:
        body = body.cut(cq.Workplane("XY").box(entry_w, 3.0, entry_h, centered=(True, True, False))
                        .translate((x, -d / 2 + 1.5, 0.8)))
        body = body.cut(cq.Workplane("XY").circle(screw_d / 2 + 0.2).extrude(1.2).translate((x, 0, h - 1.2)))
    metal = []
    for x in axes:
        slot = cq.Workplane("XY").box(screw_d, 0.45, 0.4, centered=(True, True, False)).translate((x, 0, h - 0.7))
        metal.append(cq.Workplane("XY").circle(screw_d / 2).extrude(0.8).translate((x, 0, h - 1.2)).cut(slot))
        metal.append(cq.Workplane("XY").box(entry_w, 0.4, entry_h, centered=(True, True, False))
                     .translate((x, -d / 2 + 2.6, 0.8)))
    _export_asm(name, [(body, C_GREEN_TERM), (_merged(metal), C_SILVER)])


def make_wago_2059():
    """WAGO 2059-303: white push-wire housing, wire entries at -x."""
    w, d, h = 7.9, 8.9, 2.7
    axes = [3.0 * k for k in (-1, 0, 1)]
    body = cq.Workplane("XY").box(w, d, h, centered=(True, True, False))
    for y in axes:
        body = body.cut(cq.Workplane("XY").box(3.0, 1.5, 1.5, centered=(True, True, False))
                        .translate((-w / 2 + 1.5, y, 0.6)))
    contacts = [cq.Workplane("XY").box(1.0, 1.5, 0.3, centered=(True, True, False)).translate((x, y, z))
                for y in axes for x, z in ((w / 2 - 0.3, 0.0), (-w / 2 + 2.4, 1.0))]
    _export_asm("TerminalBlock_WAGO_2059-303_SMD", [(body, C_WHITE), (_merged(contacts), C_SILVER)])


def make_tc33x():
    """Bourns TC33X-2 trimmer with its cross-slot rotor."""
    w, d, h = 5.19, 3.8, 1.5
    rotor = cq.Workplane("XY").circle(1.35).extrude(0.2).translate((0, 0, h - 0.2))
    for size in ((1.8, 0.4), (0.4, 1.8)):
        rotor = rotor.cut(cq.Workplane("XY").box(*size, 0.2, centered=(True, True, False)).translate((0, 0, h - 0.15)))
    body = cq.Workplane("XY").box(w, d, h - 0.2, centered=(True, True, False))
    _export_asm("Potentiometer_Bourns_TC33X", [(body, C_IVORY), (rotor, C_SILVER)])


def make_tcrt5000():
    """TCRT5000, lenses up: clear blue emitter right, black detector left."""
    w, d, h = 10.2, 5.8, 7.0
    lens = 4.0
    body = cq.Workplane("XY").box(w, d, h - 0.8, centered=(True, True, False))
    domes = [cq.Workplane("XY").circle(lens / 2).extrude(0.8).faces(">Z").edges().fillet(0.7)
             .translate((x, 0, h - 0.8)) for x in (-2.6, 2.6)]
    _export_asm("Vishay_TCRT5000_Clips", [(body, C_CHARCOAL), (domes[0], C_BLACK), (domes[1], C_BLUE)])


def make_xiao(socket_height: float = 5.0):
    """XIAO ESP32C6 on its pin header and sockets; z = 0 is the underside of its board.

    Board 1.2 thick, shield 2.1 and 4.5 overall are caliper measurements
    (github.com/saudadez21/seeed-xiao-esp32c6-cad); the USB-C receptacle is the
    8.9 x 7.3 x 3.2 MTCONN UBF31-0171 of Seeed's own KiCad project."""
    header = 2.5
    pcb, overall, overhang = 1.2, 4.5, 1.37
    w, d = 17.8, 21.0
    shield_w, shield_d, shield_h, shield_y = 10.5, 12.65, 2.1, -3.0
    pin_y = [2.54 * k for k in range(-3, 4)]

    def block(x, y, z, cx, cy, z0):
        return cq.Workplane("XY").box(x, y, z, centered=(True, True, False)).translate((cx, cy, z0))

    def merged(solids):
        return cq.Workplane("XY").newObject([cq.Compound.makeCompound([s.val() for s in solids])])

    board = block(w, d, pcb, 0, 0, 0).edges("|Z").fillet(1.8)
    pads = [block(2.0, 1.7, 0.04, side * (w / 2 - 1.0), y, z)
            for side in (-1, 1) for y in pin_y for z in (-0.04, pcb)]
    edges = [block(0.04, 1.7, pcb, side * (w / 2 + 0.02), y, 0) for side in (-1, 1) for y in pin_y]
    shield = block(shield_w, shield_d, shield_h, 0, shield_y, pcb).faces(">Z").edges().fillet(0.3)

    shell_w, shell_d, shell_h = 8.9, 7.3, overall - pcb
    front = d / 2 + overhang
    usb = (block(shell_w, shell_d, shell_h, 0, front - shell_d / 2, pcb).edges("|Y").fillet(1.2)
           .cut(block(shell_w - 0.6, 6.2, shell_h - 0.6, 0, front - 3.1, pcb + 0.3).edges("|Y").fillet(0.9)))
    tongue = block(6.7, 4.5, 0.7, 0, front - 0.8 - 2.25 - 0.6, pcb + shell_h / 2 - 0.35)
    buttons = [block(2.0, 2.6, 0.6, x, 7.6, pcb) for x in (-6.0, 6.0)]
    plungers = [block(0.9, 1.2, 0.25, x, 7.6, pcb + 0.6) for x in (-6.0, 6.0)]
    antenna = block(7.0, 1.6, 0.03, 0, -d / 2 + 0.7 + 0.1, pcb)

    strip = header + socket_height
    plastic = [block(2.5, 17.8, z, x, 0, z0) for x in (-7.62, 7.62)
               for z, z0 in ((header - 0.05, -header + 0.05), (socket_height, -strip))]
    pins = [block(0.64, 0.64, pcb + 0.8, x, y, 0) for x in (-7.62, 7.62) for y in pin_y]
    parts = [(board, C_BLACK_PCB), (merged([*pads, *edges, *pins, antenna]), C_GOLD),
             (merged([shield, *plungers]), C_SHIELD), (usb, C_ALU),
             (merged([tongue, *plastic, *buttons]), C_BLACK)]
    _export_asm("XIAO_ESP32C6", parts)


def main():
    print("Generating 3D models:")
    for name, (w, d, h) in PARTS.items():
        make_box_model(name, w, d, h)
    make_bent_capacitor()
    make_flat_relay()
    make_ws2812b_v6()
    make_fuse_1812()
    make_fpc("FPC_Kinghelm_KH-FPC0.5-H1.2SMT-8P", 7.68, 4.7, 1.2)
    make_screw_terminal("TerminalBlock_Degson_DG127-5.08-03P", 3, 5.08, (15.24, 8.1, 10.0), 3.4)
    make_screw_terminal("TerminalBlock_Kefa_KF350-3.5-2P", 2, 3.5, (7.0, 6.9, 8.8), 2.4)
    make_screw_terminal("TerminalBlock_Kefa_KF350-3.5-3P", 3, 3.5, (10.5, 6.9, 8.8), 2.4)
    make_screw_terminal("TerminalBlock_LXW_LXW128V-3.50-4P", 4, 3.5, (14.0, 7.35, 8.5), 2.4)
    make_wago_2059()
    make_tcrt5000()
    make_tc33x()
    make_xiao()
    print(f"\nAll models saved to {OUT_DIR}")


if __name__ == "__main__":
    main()
