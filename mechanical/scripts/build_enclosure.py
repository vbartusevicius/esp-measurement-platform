"""CadQuery 1-DIN (18 mm) side-opening enclosure for the Universal Sensor Node.

base   rail side, z -5..shoulder: a TS35 channel in the 5 mm deep back
       (EN 60715: 35 +-0.3 between lips, 1 mm lips) with a fixed hook under
       the top lip and a sprung sliding latch under the bottom lip. Open on
       the left side (-x) so the populated main board slides straight in (+x).
       Top wall has slots for J2 + J5 + J6 (10-pole sensor bank), bottom wall for
       J1 (power) and J4 (relay); every slot runs out of the open left side so
       the terminal bodies, which overhang the board edge into the walls, can
       slide in, and has FDM_CLEAR all round the terminal body.
cover  front side + left side wall. Its tabs hook under the left edge of the base's
       floor and it swings shut about that edge; two M2 screws through the
       shoulders hold it to the base. Filler bars that close the terminal slots,
       recesses over the main board's THT solder tails, shoulder plates, front protrusion (0.96" 64x128 OLED
       panel pocket behind the active-area window, spring button levers
       with a front bump and a plunger, LED baffle windows), UI board snap hooks, side
       locating ribs and standoffs.
"""

import math
import sys
from pathlib import Path

import cadquery as cq

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "mechanical/scripts"))
from enclosure_features import (
    BASE_TOP_Z,
    FRONT_Y_END,
    FRONT_Y_START,
    HIDDEN_H,
    OLED_POCKET_DEPTH,
    OLED_POCKET_MARGIN,
    board_slabs,
    layout_plan,
    oled_panel_real,
    part_boxes,
    SHOULDER_Z,
    SPEC,
    TOTAL_D,
    VARIANT,
    WIDTH,
    board_point,
    board_slab,
    button_holes,
    components,
    horizontal_capacitor,
    led_windows,
    legs,
    oled_window,
    pegs,
    shoulder_of,
    standoffs,
    ui_to_enc,
    wire_entries,
    xiao_usb_shell,
)
from ui_stackup import compute_ui_stackup

WALL = SPEC["enclosure"]["wall"]
MAIN_Z = SPEC["boards"]["main"].get("z", 21.2)
MAIN_THICK = SPEC["boards"]["main"]["thickness"]
MAIN_BOTTOM_Z = MAIN_Z - MAIN_THICK
STACK = compute_ui_stackup()
UI_BOARD_Z = STACK.board_z
UI_BOARD_TOP_Z = STACK.board_top_z
UI_W = SPEC["boards"]["ui"]["max_outline"]["width"]

INNER_W = WIDTH - 2 * WALL
INNER_H = HIDDEN_H - 2 * WALL
FRONT_INNER_Z = TOTAL_D - WALL

LEG_SIZE = 5.0
PEG_DIAMETER = 3.0
STANDOFF_DIAMETER = 2.4
LED_WINDOW = 2.2
BAFFLE_WALL = 0.4
BUTTON_HOLE = 2.6  # legend ring diameter drawn around each button tongue
# Printed in PA12 on MJF / SLS (powder bed). Gaps inside one printed part narrower than
# MIN_PRINT_GAP fuse; FDM_CLEAR is only used between separately printed parts or a part and a
# PCB / terminal body, which cannot fuse (see the release README, "Printing").
MIN_PRINT_GAP = 0.6
PART_AIR = 0.3     # air around every part body (supports stop closer: BOARD_SUPPORT_GAP)
MIN_SKIN = 0.8     # thinnest outer wall left under a pocket
FDM_CLEAR = 0.2    # per side, between printed parts and around PCB/terminal bodies
# Spring lever per button (same geometry as knx-dali-gateway v3): a round pad
# on an arm that runs over the switch to its root in the side wall, both
# thinned to `thickness`; rounded bump on the front, plunger behind the pad.
BUTTON_TAB = {"pad": 2.6, "arm": 2.6, "recess": 0.9, "pad_inward": 1.1, "slot": MIN_PRINT_GAP, "thickness": 0.55, "nub": 1.6,
              "nub_inward": 1.6,  # pressing swings the nub 0.8 mm outwards; it must still cover the switch
              "nub_gap": 0.2,  # the switch may be 0.15 mm higher; a held button is a factory reset
              "boss": 2.0, "boss_height": 0.6, "boss_round": 0.2}
THT_TAIL = 2.5     # max solder-tail protrusion behind the main board (clip longer leads)
THT_RECESS = 1.0   # recess depth in the cover's left wall over THT tails
# 230 V tails are clipped shorter so the cover keeps its full wall behind them: at 0.6 mm neither the
# insulation nor the filament's V-0 rating holds.
MAINS_REFS = ("J4", "K1")
MAINS_TAIL = 1.5
UI_RIB = {"gap": 0.25, "len": 3.0, "side_ys": (23.0, 40.5, 58.0), "end_xs": (-6.0, 6.0), "end_w": 1.5}
COVER_SCREW = {"ys": (11.0, 70.0), "x": 4.9, "pilot": 1.7, "clearance": 2.3, "head": 4.2, "pad": 1.2, "length": 6.0,
               "boss_x0": 2.9, "boss_half": 2.2}   # M2 x 6 pan head, self-tapping, head flush with the shoulder
HINGE = {"ys": ((20.0, 27.0), (46.0, 53.0), (65.0, 72.0)), "x": (-7.2, -6.0), "foot": 1.6, "depth": 0.8, "pocket": 1.0}
SNAP = {"overlap": 0.5, "width": 6.0, "slot": MIN_PRINT_GAP, "hook_height": 1.8, "free_end_below_board": 1.8, "thickness": 1.0,
        "y": (FRONT_Y_START + 18, FRONT_Y_END - 12)}

RAIL = {"centre": HIDDEN_H / 2, "slot": 35.4, "lip": 1.0, "clearance": 0.1}
BACK_DEPTH = 5.0
HOOK_REACH = 1.5
LATCH_MAX_STRAIN = 0.025  # PA12 flexure, repeated use
LATCH = {"half_width": 1.8 if WIDTH < 30 else 5.0, "tab_half_width": 3.0 if WIDTH < 30 else 5.0,
         "gap": 0.7, "tab_bottom": -6.0, "beam": 0.6, "y0": 3.0, "skin": 1.0, "hole": (3.0, 1.6),
         "hole_y": -4.0, "travel": HOOK_REACH + 0.3}
LATCH["reach"] = min(16.0, WIDTH / 2 - LATCH["skin"] - LATCH["gap"])


def latch_leg_length(latch=LATCH):
    """Free length of one spring leg between its two turns."""
    return latch["reach"] - (latch["half_width"] + latch["gap"]) - 2 * latch["beam"]


def latch_strain(legs, latch=LATCH):
    """Peak bending strain of a fixed-guided leg when the bar travels its full
    release travel, shared equally by `legs` legs in series: 3 t d / L^2."""
    return 3 * latch["beam"] * (latch["travel"] / legs) / latch_leg_length(latch) ** 2


LATCH["legs"] = next(n for n in range(1, 40, 2) if latch_strain(n) <= LATCH_MAX_STRAIN)


def box(x0, x1, y0, y1, z0, z1):
    return cq.Workplane("XY").box(x1 - x0, y1 - y0, z1 - z0, centered=False).translate((x0, y0, z0))


def cylinder(x, y, z0, z1, diameter):
    return cq.Workplane("XY").circle(diameter / 2).extrude(z1 - z0).translate((x, y, z0))


def capacitor_cradles():
    return []


def rail_edges():
    return RAIL["centre"] - RAIL["slot"] / 2, RAIL["centre"] + RAIL["slot"] / 2


def lip_z():
    top = -(RAIL["lip"] + RAIL["clearance"])
    return top - 1.5, top


def rail_blocks():
    low, high = rail_edges()
    back = -BACK_DEPTH
    blocks = box(-WIDTH / 2, WIDTH / 2, 0, low, back, 0).union(box(-WIDTH / 2, WIDTH / 2, high, HIDDEN_H, back, 0))
    reach = min(15.0, WIDTH / 2 - 1.0)
    hook = box(-reach, reach, high - HOOK_REACH, high, *lip_z())
    return blocks.union(hook)


def latch_parts():
    """Sliding latch under the rail's bottom lip. A bar carries the lip at its
    top; its lower end is a wider tab below the case with a hole for a flat
    screwdriver. On each side of the bar a serpentine spring of LATCH["legs"]
    legs in series (enough that no leg bends past LATCH_MAX_STRAIN over the
    release travel) springs it back. Every gap is at least MIN_PRINT_GAP so a
    powder print does not fuse the latch to the case."""
    low, _ = rail_edges()
    back = -BACK_DEPTH
    w, g, b, n = LATCH["half_width"], LATCH["gap"], LATCH["beam"], LATCH["legs"]
    reach, pitch, y0 = LATCH["reach"], b + g, LATCH["y0"]
    y_last = y0 + (n - 1) * pitch
    pocket = box(-w - g, w + g, LATCH["tab_bottom"] - 1, low + 1, back - 1, 0).union(
        box(-reach - g, reach + g, y0 - LATCH["travel"] - g, y_last + b + g, back - 1, 0))
    bar_z = (back, -g)
    tw = LATCH["tab_half_width"]
    latch = box(-w, w, LATCH["tab_bottom"], low - g, *bar_z).union(
        box(-tw, tw, LATCH["tab_bottom"], -g, *bar_z))
    lip = box(-w, w, low - g, low + HOOK_REACH, *lip_z())
    latch = latch.union(lip.edges("|X and <Z and >Y").chamfer(1.0))
    x_in = w + g
    for s in (-1, 1):
        for i in range(n):
            y = y0 + i * pitch
            start = w if i == 0 else x_in
            end = reach + g + 0.5 if i == n - 1 else reach
            latch = latch.union(box(*sorted((s * start, s * end)), y, y + b, *bar_z))
            if i < n - 1:
                x_turn = (reach - b, reach) if i % 2 == 0 else (x_in, x_in + b)
                latch = latch.union(box(*sorted((s * x_turn[0], s * x_turn[1])), y, y + pitch + b, *bar_z))
    hole_w, hole_h = LATCH["hole"]
    hole = box(-hole_w / 2, hole_w / 2, LATCH["hole_y"] - hole_h / 2, LATCH["hole_y"] + hole_h / 2, back - 1, 1)
    return pocket, latch.cut(hole)


BOARD_SUPPORT_GAP = 0.1   # posts stop this short of the main board's front face (< PART_AIR)
POST_HALF = 1.0
POST_Z_MAX = 36.0         # below the lip, the right-wall snap keepers and the cover shoulder


def _yz_clear(boxes, y, z, half, air=PART_AIR):
    return all(y + half + air <= b["y0"] or y - half - air >= b["y1"] or
               z + half + air <= b["z0"] or z - half - air >= b["z1"] for b in boxes)


def front_posts():
    """(y, z) of the posts from the base's right wall to BOARD_SUPPORT_GAP short
    of the main board's front face: one per quadrant of the board, in columns
    free of parts over the whole depth (part bodies + PART_AIR), as far out
    as the free grid allows. The knx print had no support there and its
    tallest capacitor carried the board."""
    slab = board_slab("main")
    parts = [b for b in part_boxes() if b["board"] == "main"]
    y_mid, z_mid = (slab["y0"] + slab["y1"]) / 2, (slab["z0"] + slab["z1"]) / 2
    h, step = POST_HALF, 0.25
    cells = [(slab["y0"] + h + 0.5 + i * step, slab["z0"] + h + 0.5 + j * step)
             for i in range(int((slab["y1"] - slab["y0"] - 2 * h - 1) / step) + 1)
             for j in range(int((min(slab["z1"], POST_Z_MAX) - slab["z0"] - 2 * h - 1) / step) + 1)]
    free = [(y, z) for y, z in cells if _yz_clear(parts, y, z, h)]
    posts = []
    for qy in (False, True):
        for qz in (False, True):
            quad = [(y, z) for y, z in free if (y > y_mid) == qy and (z > z_mid) == qz]
            if not quad:
                raise ValueError(f"no part-free column for a main board support in quadrant {(qy, qz)}")
            posts.append(max(quad, key=lambda c: (c[0] - y_mid) ** 2 + (c[1] - z_mid) ** 2))
    return posts


def post_bodies():
    x0 = board_slab("main")["x1"] + BOARD_SUPPORT_GAP
    return [box(x0, INNER_W / 2 + 0.01, y - POST_HALF, y + POST_HALF, z - POST_HALF, z + POST_HALF)
            for y, z in front_posts()]


ISOLATION_BARRIER = {"thickness": 1.4, "pcb_gap": 0.35, "part_gap": 0.4}


def isolation_barrier_bodies():
    """Insulating barrier rib in the base partitioning the bottom J1 (SELV) and
    J4 (230 VAC) terminal bay, aligned with the main PCB's milled isolation slot.
    Rooted in both the bottom wall (y=WALL) and right wall (x=INNER_W/2), stopping
    >= 0.35 mm clear of the PCB front face and >= 0.4 mm below K1 so the populated
    main board slides straight in along +x with zero clash."""
    slots = layout_plan("main")["frame"].get("slots", [])
    if not slots:
        return []
    slot = slots[0]
    slot_x_mid = (slot["x0"] + slot["x1"]) / 2
    _, _, z_mid = board_point("main", slot_x_mid, 0.0)
    k1 = next((b for b in part_boxes() if (b["board"], b["ref"]) == ("main", "K1")), None)
    y1 = (k1["y0"] - ISOLATION_BARRIER["part_gap"]) if k1 else 15.0
    x0 = board_slab("main")["x1"] + ISOLATION_BARRIER["pcb_gap"]
    half_t = ISOLATION_BARRIER["thickness"] / 2
    return [box(x0, INNER_W / 2 + 0.01, WALL - 0.01, y1, z_mid - half_t, z_mid + half_t)]


RIB = {"half_y": 0.4, "half_z": 1.5, "gap": 0.1, "max_spacing": 40.0, "rows": 3}


def main_ribs():
    """(y, z) of the ribs on the cover's left wall that back the main board:
    RIB["rows"] rows (the walls count as supports, so the spacing stays under
    RIB["max_spacing"]) of two ribs, each clear of every THT solder-tail
    recess (tht_tail_recesses) by PART_AIR. The cover slides on along +x, so a rib only sweeps the tail
    columns, which it avoids."""
    keep = []
    for pocket in tht_tail_recesses():
        bb = pocket.val().BoundingBox()
        keep.append({"y0": bb.ymin - PART_AIR, "y1": bb.ymax + PART_AIR, "z0": bb.zmin - PART_AIR, "z1": bb.zmax + PART_AIR})
    slab = board_slab("main")
    ribs = []
    for k in range(1, RIB["rows"] + 1):
        target = WALL + k * INNER_H / (RIB["rows"] + 1)
        for z_target in (slab["z0"] + (slab["z1"] - slab["z0"]) / 3, slab["z0"] + 2 * (slab["z1"] - slab["z0"]) / 3):
            spots = [(target + dy * 0.25, z_target + dz * 0.25) for dy in range(-40, 41) for dz in range(-30, 31)]
            spots = [(y, z) for y, z in spots if slab["y0"] + 1 < y < slab["y1"] - 1 and
                     _yz_clear(keep, y, z, max(RIB["half_y"], RIB["half_z"]), air=0.0)]
            if not spots:
                raise ValueError(f"no tail-free spot for a cover rib near y {target:.1f}")
            ribs.append(min(spots, key=lambda c: abs(c[0] - target) + abs(c[1] - z_target) / 4))
    return ribs


def rib_bodies():
    back = SPEC["boards"]["main"]["x"] - MAIN_THICK
    return [box(-INNER_W / 2 - 0.01, back - RIB["gap"], y - RIB["half_y"], y + RIB["half_y"],
                z - RIB["half_z"], z + RIB["half_z"]) for y, z in main_ribs()]


# Right-angle THT screw terminals on the vertical main board whose M2 / M3 screws sit in
# the body's top face (facing +X toward the right wall):
#   - J4 (Degson DG127-5.08-03P, 5.08 mm pitch, 230 VAC): 3 individual Ø3.0 mm holes
#   - J1 (KF350-3.5-2P), J2 (LXW128V-3.50-4P), J5/J6 (KF350-3.5-3P, 3.5 mm pitch, SELV):
#     Ø3.0 mm stadium slot per block (eliminates thin 0.5 mm PA12 webs between 3.5 mm-pitch
#     holes while remaining IP20 finger-safe; screw heads sit 2.8-3.1 mm inside the wall, and
#     1.35 mm solid PA12 bridges separate J2, J5 and J6).
SCREW_REFS = ("J1", "J4", "J2", "J5", "J6")
SCREW_ACCESS = {
    "J1": {"axis_from_face": 3.40, "hole": 3.0, "slot": True, "side": "bottom"},
    "J4": {"axis_from_face": 4.15, "hole": 3.0, "slot": False, "side": "bottom"},
    "J2": {"axis_from_face": 3.75, "hole": 3.0, "slot": True, "side": "top"},
    "J5": {"axis_from_face": 3.40, "hole": 3.0, "slot": True, "side": "top"},
    "J6": {"axis_from_face": 3.40, "hole": 3.0, "slot": True, "side": "top"},
}


def screw_holes():
    """Screwdriver access holes through the base's right wall, one entry per screw of SCREW_REFS."""
    holes = []
    for ref in SCREW_REFS:
        cfg = SCREW_ACCESS[ref]
        body = next(b for b in part_boxes() if (b["board"], b["ref"]) == ("main", ref))
        y = (body["y0"] + cfg["axis_from_face"]) if cfg["side"] == "bottom" else (body["y1"] - cfg["axis_from_face"])
        for z in _pin_z_positions(ref).values():
            holes.append({"ref": ref, "y": y, "z": z, "d": cfg["hole"], "body_x1": body["x1"], "slot": cfg["slot"]})
    return holes


def screw_hole_solid(hole, x0=None, x1=None):
    x0 = (INNER_W / 2 - 0.01) if x0 is None else x0
    x1 = (WIDTH / 2 + 1.01) if x1 is None else x1
    return (cq.Workplane("YZ").center(hole["y"], hole["z"]).circle(hole["d"] / 2)
            .extrude(x1 - x0).translate((x0, 0, 0)))


def screw_cut_solids(x0=None, x1=None):
    """Right-wall / lid cut solids: individual cylinders for 5.08 mm J4 and stadium slots per
    3.5 mm-pitch SELV block (J1, J2, J5, J6)."""
    x0 = (INNER_W / 2 - 0.01) if x0 is None else x0
    x1 = (WIDTH / 2 + 1.01) if x1 is None else x1
    cuts = []
    by_ref = {}
    for h in screw_holes():
        by_ref.setdefault(h["ref"], []).append(h)
    for ref, group in by_ref.items():
        if group[0]["slot"] and len(group) > 1:
            zs = [h["z"] for h in group]
            y, d = group[0]["y"], group[0]["d"]
            solid = box(x0, x1, y - d / 2, y + d / 2, min(zs), max(zs))
            for z in (min(zs), max(zs)):
                solid = solid.union(screw_hole_solid({"y": y, "z": z, "d": d}, x0, x1))
            cuts.append(solid)
        else:
            for h in group:
                cuts.append(screw_hole_solid(h, x0, x1))
    return cuts


FLOOR_RELIEF = 0.6   # deepest recess into the 1.6 mm floor (1.0 mm stays)


def floor_reliefs():
    """Recesses in the base floor under part bodies that reach closer than
    PART_AIR to it: J4's datasheet body (Fab outline) overhangs the main
    board's rail-side edge and would sit 0.05 mm above the floor."""
    cuts = []
    for b in part_boxes():
        if b["board"] == "main" and b["z0"] < WALL + PART_AIR:
            z0 = b["z0"] - PART_AIR
            if z0 < WALL - FLOOR_RELIEF:
                raise ValueError(f"main {b['ref']} would leave less than {WALL - FLOOR_RELIEF} mm of floor")
            cuts.append(box(b["x0"] - PART_AIR, b["x1"] + PART_AIR, b["y0"] - PART_AIR, b["y1"] + PART_AIR,
                            z0, WALL + 0.01))
    return cuts


def usb_socket_pocket():
    """Pocket in the base's right wall over the XIAO's USB-C socket, which reaches past the inner wall face."""
    shell = xiao_usb_shell()
    x1 = shell["x1"] + PART_AIR
    if x1 > WIDTH / 2 - MIN_SKIN:
        raise ValueError(f"the XIAO's USB-C would leave less than {MIN_SKIN} mm of the right wall")
    return box(INNER_W / 2 - 0.01, x1, shell["y0"] - PART_AIR, shell["y1"] + PART_AIR,
               shell["z0"] - PART_AIR, shell["z1"] + PART_AIR)


def leg_bodies():
    h = LEG_SIZE / 2
    return [box(p["x"] - h, p["x"] + h, p["y"] - h, p["y"] + h, WALL, MAIN_BOTTOM_Z) for p in legs()]


def hinge_tab_bodies():
    """Tabs on the rail-side edge of the cover's left wall that drop into pockets in the
    base's floor behind its left edge, so nothing pushed into a terminal can force the
    wall off. The cover swings about that edge, which lifts the tabs out."""
    x0, x1 = HINGE["x"]
    z_wall = WALL + FDM_CLEAR
    return [box(-INNER_W / 2 - 0.01, x1, y0, y1, z_wall, z_wall + HINGE["foot"])
            .union(box(x0, x1, y0, y1, WALL - HINGE["depth"], z_wall + 0.01)) for y0, y1 in HINGE["ys"]]


def hinge_pockets():
    x0, x1 = HINGE["x"]
    return [box(x0 - FDM_CLEAR, x1 + 0.3, y0 - PART_AIR, y1 + PART_AIR, WALL - HINGE["pocket"], WALL + 1)
            for y0, y1 in HINGE["ys"]]


def cover_screw_bosses():
    """Bosses on the base's right wall under the cover's shoulders, sloped below to print without supports."""
    c = COVER_SCREW
    top, x0, x1 = BASE_TOP_Z - c["pad"], c["boss_x0"], INNER_W / 2 + 0.01
    low = top - c["length"]
    profile = cq.Workplane("XZ").polyline([(x0, top), (x1, top), (x1, low - (x1 - x0)), (x0, low)]).close()
    boss = profile.extrude(2 * c["boss_half"]).translate((0, c["boss_half"], 0))
    return [boss.translate((0, y, 0)).cut(cylinder(c["x"], y, top - c["length"] + c["pad"] - 0.5, top + 1, c["pilot"]))
            for y in c["ys"]]


def cover_screw_pads():
    c = COVER_SCREW
    return [box(c["boss_x0"], INNER_W / 2 - 0.15, y - c["boss_half"], y + c["boss_half"],
                BASE_TOP_Z - c["pad"], BASE_TOP_Z + 0.01) for y in c["ys"]]


def cover_screw_holes():
    c = COVER_SCREW
    return [cylinder(c["x"], y, BASE_TOP_Z - c["pad"] - 1, BASE_TOP_Z + 2, c["clearance"])
            .union(cylinder(c["x"], y, BASE_TOP_Z, BASE_TOP_Z + 2, c["head"])) for y in c["ys"]]


SIDE_GUIDES = {"ys": (16.0, 63.8), "half": 1.2}


def side_guide_bodies():
    """Tongues inside the base's right wall that keep it from bowing in, clear of the OLED,
    which is wider than any lip along the front opening would leave."""
    half = SIDE_GUIDES["half"]
    return [box(INNER_W / 2 - 1.1, INNER_W / 2 - 0.15, y - half, y + half, 39.2, BASE_TOP_Z + 0.4)
            for y in SIDE_GUIDES["ys"]]


def terminal_slots():
    """Wall slots for the terminal blocks: FDM_CLEAR around the body and open
    to the left side so the populated board slides in along +x."""
    slots = []
    for s in wire_entries():
        y0, y1 = (-1, WALL + 1) if s.get("side") == "bottom" else (HIDDEN_H - WALL - 1, HIDDEN_H + 1)
        slots.append({"ref": s["ref"], "side": s.get("side"), "x0": -WIDTH / 2 - 1, "x1": s["x1"] + FDM_CLEAR,
                      "y0": y0, "y1": y1, "z0": s["z0"] - FDM_CLEAR, "z1": s["z1"] + FDM_CLEAR,
                      "body_x0": s["x0"]})
    return slots


FILLER_BEVEL = (3.0, 0.6)   # x, z: the bar's inner front edge rises by this much while the cover swings shut


def slot_filler_bodies():
    """Cover bars that close each terminal slot left of the terminal body,
    tied into the cover's left wall."""
    bodies = []
    for s in terminal_slots():
        wy0, wy1 = (0.0, WALL) if s["side"] == "bottom" else (HIDDEN_H - WALL, HIDDEN_H)
        ty0, ty1 = (WALL - 0.01, WALL + FDM_CLEAR + 0.5) if s["side"] == "bottom" else \
            (HIDDEN_H - WALL - FDM_CLEAR - 0.5, HIDDEN_H - WALL + 0.01)
        z0, z1 = s["z0"] + FDM_CLEAR, s["z1"] - FDM_CLEAR
        x1 = s["body_x0"] - FDM_CLEAR
        bar = box(-WIDTH / 2, x1, wy0, wy1, z0, z1)
        run, drop = FILLER_BEVEL
        bevel = cq.Workplane("XZ").polyline([(x1 - run, z1), (x1 + 1, z1 - drop * (run + 1) / run), (x1 + 1, z1)]).close()
        bodies.append(bar.cut(bevel.extrude(wy1 - wy0 + 2).translate((0, wy1 + 1, 0)))
                      .union(box(-WIDTH / 2, -INNER_W / 2, ty0, ty1, z0, z1)))
    return bodies


def tht_tail_recesses():
    """Pockets in the cover's left wall over the main board's through-hole
    solder tails (terminal blocks, XIAO sockets)."""
    back = SPEC["boards"]["main"]["x"] - MAIN_THICK
    depth_x = back - THT_TAIL - 0.3
    pockets = []
    for ref, comp in components("main").items():
        if ref in MAINS_REFS:
            continue
        pts = [board_point("main", x, y) for x, y in comp.get("tht_pads", [])]
        if not pts:
            continue
        ys, zs = [p[1] for p in pts], [p[2] for p in pts]
        pockets.append(box(min(depth_x, -INNER_W / 2 - THT_RECESS), -INNER_W / 2 + 0.01,
                           max(WALL + FDM_CLEAR, min(ys) - 1.4), min(HIDDEN_H - WALL - FDM_CLEAR, max(ys) + 1.4),
                           max(WALL + FDM_CLEAR, min(zs) - 1.4), min(BASE_TOP_Z, max(zs) + 1.4)))
    return pockets


def walls_clip(solid):
    return solid.intersect(box(-WIDTH / 2, WIDTH / 2, 0, HIDDEN_H, -BACK_DEPTH, BASE_TOP_Z))


def _pin_z_positions(ref):
    """Map pin_number -> enclosure z coordinate for a terminal block on main."""
    comp = components("main")[ref]
    by_pin = {}
    for px, py, num in comp["pads"]:
        _, _, ez = board_point("main", px, py)
        by_pin.setdefault(str(num), []).append(ez)
    return {k: sum(v) / len(v) for k, v in by_pin.items()}


def sensor_pole_z():
    """Enclosure z of the 10 sensor poles in order: J2 1..4, J5 1..3, J6 1..3 (spec terminals.sensor_io.refs)."""
    zs = []
    for ref in SPEC["terminals"]["sensor_io"]["refs"]:
        by_pin = _pin_z_positions(ref)
        zs += [by_pin[k] for k in sorted(by_pin, key=int)]
    return zs


def side_wall_legend_bodies():
    """The right-side engraving (side_legend_cuts) as one solid, for the wall-mount box."""
    cuts = side_legend_cuts()
    combined = cuts[0]
    for cut in cuts[1:]:
        combined = combined.union(cut)
    return combined


def build_base():
    shell = box(-WIDTH / 2, WIDTH / 2, 0, HIDDEN_H, 0, BASE_TOP_Z).cut(
        box(-INNER_W / 2, INNER_W / 2, WALL, HIDDEN_H - WALL, WALL, BASE_TOP_Z + 1))
    base = shell.union(rail_blocks())
    pocket, latch = latch_parts()
    base = base.cut(pocket).union(latch)
    for slot in terminal_slots():
        base = base.cut(box(slot["x0"], slot["x1"], slot["y0"], slot["y1"], slot["z0"], slot["z1"]))
    # Open the left side wall so the vertical main board slides in from the left (-x -> +x)
    base = base.cut(box(-WIDTH / 2 - 1, -INNER_W / 2 + 0.01, WALL, HIDDEN_H - WALL, WALL, BASE_TOP_Z + 1))
    for body in (leg_bodies() + capacitor_cradles() + post_bodies() + isolation_barrier_bodies()
                 + cover_screw_bosses()):
        base = base.union(walls_clip(body))
    for pocket in hinge_pockets():
        base = base.cut(pocket)
    for cut in screw_cut_solids():
        base = base.cut(cut)
    for cut in floor_reliefs():
        base = base.cut(cut)
    base = base.cut(usb_socket_pocket())
    for cut in side_legend_cuts():
        base = base.cut(cut)
    return base


def side_legend_cuts():
    """Connector and pole names (front_legend.side_labels) engraved INLAY_DEPTH
    into the base's right side face, beside the terminals."""
    import front_legend
    import legend_engraving
    return [legend_engraving.inlay(label.path(), 0.0).rotate((0, 0, 0), (0, 1, 0), 90).translate((WIDTH / 2, 0, 0))
            for label in front_legend.side_labels()]


def peg_bodies():
    return [cylinder(p["x"], p["y"], MAIN_Z, SHOULDER_Z[shoulder_of(p["y"])] - WALL, PEG_DIAMETER)
            for p in pegs()]


UI_EDGE_STOP = {"overlap": 0.4, "board_y": (0.6, 7.0)}


def ui_edge_stops():
    """Columns from the front wall onto the UI board's side edges beside the LED
    row, UI_EDGE_STOP["overlap"] onto the board (inside its 0.3 mm copper-free edge
    plus the LED courtyards' clearance): with the buttons lying above the LEDs there
    is no room for standoffs, and something must hold the board's lower end off the
    button tabs and LED baffles."""
    half = UI_W / 2
    y0, y1 = (ui_to_enc(0, y)[1] for y in UI_EDGE_STOP["board_y"])
    return [box(*sorted((s * (half - UI_EDGE_STOP["overlap"]), s * (INNER_W / 2 + 0.01))), y0, y1,
                UI_BOARD_TOP_Z, FRONT_INNER_Z + 0.01) for s in (-1, 1)]


def standoff_bodies():
    """Columns from the front wall onto the UI board front (the snap hooks hold
    the board from behind): layout standoffs plus the edge stops."""
    return [cylinder(p["x"], p["y"], UI_BOARD_TOP_Z, FRONT_INNER_Z + 0.01, STANDOFF_DIAMETER)
            for p in standoffs()] + ui_edge_stops()


def ui_rib_bodies():
    """Locating ribs on the protrusion's inner walls around the UI board edges
    (UI_RIB['gap'] per side), so buttons/LEDs stay within 0.3 mm of their windows."""
    half_w = UI_W / 2
    ui = board_slabs("ui")
    y_lo, y_hi = min(s["y0"] for s in ui), max(s["y1"] for s in ui)
    z0, z1 = UI_BOARD_Z - 0.6, UI_BOARD_TOP_Z + 0.6
    ribs = []
    for y in UI_RIB["side_ys"]:
        for s in (-1, 1):
            ribs.append(box(*sorted((s * (half_w + UI_RIB["gap"]), s * (INNER_W / 2 + 0.01))),
                            y - UI_RIB["len"] / 2, y + UI_RIB["len"] / 2, z0, z1))
    for x in UI_RIB["end_xs"]:
        w = UI_RIB["end_w"] / 2
        ribs.append(box(x - w, x + w, FRONT_Y_START + WALL - 0.01, y_lo - UI_RIB["gap"], z0, z1))
        ribs.append(box(x - w, x + w, y_hi + UI_RIB["gap"], FRONT_Y_END - WALL + 0.01, z0, z1))
    return ribs


def button_top_z(ref):
    return UI_BOARD_TOP_Z + components("ui")[ref]["height"]


def button_lever_root(hole):
    """x where the lever stops bending: the end of the recess behind the front skin, inside the side wall."""
    return math.copysign(INNER_W / 2 + BUTTON_TAB["recess"], hole["x"])


def button_pad_x(hole):
    """The finger pad sits nearer the middle than its switch, for a longer lever."""
    return hole["x"] - math.copysign(BUTTON_TAB["pad_inward"], hole["x"])


def button_tab_outline(hole, grow=0.0):
    """Front outline of a button's spring lever (or of its slot with grow = slot): a round pad (x, y, d) and an arm
    (x0, x1, y0, y1) that runs over the switch to the inner face of the side wall."""
    t = BUTTON_TAB
    x, y = button_pad_x(hole), hole["y"]
    return ((x, y, t["pad"] + 2 * grow),
            (*sorted((x, math.copysign(INNER_W / 2, hole["x"]))), y - t["arm"] / 2 - grow, y + t["arm"] / 2 + grow))


def button_lever(hole, grow, z0, z1):
    (cx, cy, d), (x0, x1, y0, y1) = button_tab_outline(hole, grow)
    return cylinder(cx, cy, z0, z1, d).union(box(x0, x1, y0, y1, z0, z1))


def button_nub(hole, grow, z0, z1):
    half = BUTTON_TAB["nub"] / 2 + grow
    inner = hole["x"] - math.copysign(BUTTON_TAB["nub_inward"] + grow, hole["x"])
    return box(*sorted((inner, hole["x"] + math.copysign(half, hole["x"]))), hole["y"] - half, hole["y"] + half, z0, z1)


def button_lever_cuts(hole):
    """Slot around the lever, the space behind it, and a recess that lets the skin beside the lever bend with it. The
    recess makes the lever longer without a slot showing in the side wall."""
    t = BUTTON_TAB
    tab_back = TOTAL_D - t["thickness"]
    z0, z1 = FRONT_INNER_Z - 1, TOTAL_D + 1
    slot = button_lever(hole, t["slot"], z0, z1).cut(button_lever(hole, 0.0, z0, z1))
    half = t["arm"] / 2 + t["slot"]
    recess = box(*sorted((math.copysign(INNER_W / 2 - 0.01, hole["x"]), button_lever_root(hole))),
                 hole["y"] - half, hole["y"] + half, tab_back - MIN_PRINT_GAP, tab_back)
    return [slot, button_lever(hole, 0.0, z0, tab_back), recess]


# The two button pads are told apart by touch and sight instead of text: the page /
# acknowledge pad (SW1) keeps its plain round bump (the dot), the reset / WiFi pad (SW2)
# gets an X recessed across its bump, the bars running out through its rim (no border).
# Bars stay wider than front_legend.MIN_STROKE.
BUTTON_MARK = {"dot": "SW1", "cross": "SW2", "length": BUTTON_TAB["boss"] + 0.6, "width": 0.5, "depth": 0.35}


def button_cross(hole):
    m = BUTTON_MARK
    top = TOTAL_D + BUTTON_TAB["boss_height"]
    bar = cq.Workplane("XY").box(m["length"], m["width"], m["depth"] + 1, centered=(True, True, False))
    return (bar.rotate((0, 0, 0), (0, 0, 1), 45).union(bar.rotate((0, 0, 0), (0, 0, 1), -45))
            .translate((button_pad_x(hole), hole["y"], top - m["depth"])))


def button_tab(ref, hole):
    """Slot + thinning (cuts) and plunger + front bump (bodies) for one button."""
    t = BUTTON_TAB
    tab_back = TOTAL_D - t["thickness"]
    pad_x = button_pad_x(hole)
    bump = cylinder(pad_x, hole["y"], TOTAL_D - 0.01, TOTAL_D + t["boss_height"], t["boss"]) \
        .faces(">Z").edges().fillet(t["boss_round"])
    if ref == BUTTON_MARK["cross"]:
        bump = bump.cut(button_cross(hole))
    plunger = button_nub(hole, 0.0, button_top_z(ref) + t["nub_gap"], tab_back + 0.01)
    return button_lever_cuts(hole), [plunger, bump]


def button_flexures():
    cuts, bodies = [], []
    for name, hole in button_holes().items():
        c, b = button_tab("SW1" if name == "PROG" else "SW2", hole)
        cuts += c
        bodies += b
    return cuts, bodies


def baffle_bodies():
    outer = LED_WINDOW + 2 * BAFFLE_WALL
    return [cylinder(w["x"], w["y"], STACK.baffle_bottom_z, FRONT_INNER_Z + 0.01, outer)
            .cut(cylinder(w["x"], w["y"], STACK.baffle_bottom_z - 1, FRONT_INNER_Z + 1, LED_WINDOW))
            for w in led_windows()]


def snap_geometry():
    z_free = UI_BOARD_Z - SNAP["free_end_below_board"]
    z_root = FRONT_INNER_Z - 0.4
    half, s = SNAP["width"] / 2, SNAP["slot"]
    x_hook = UI_W / 2 - SNAP["overlap"]
    parts = []
    for y in SNAP["y"]:
        for side in (1, -1):
            wall = sorted((side * INNER_W / 2, side * WIDTH / 2))
            slot = box(wall[0] - 0.01, wall[1] + 0.01, y - half - s, y + half + s, z_free - s, z_root)
            x_in = WIDTH / 2 - SNAP["thickness"]
            tongue = box(*sorted((side * x_in, side * WIDTH / 2)), y - half, y + half, z_free, z_root + 0.01)
            hook = box(*sorted((side * x_hook, side * (x_in + 0.01))), y - half, y + half,
                       UI_BOARD_Z - SNAP["hook_height"], UI_BOARD_Z)
            ramp_edge = "|Y and <Z and " + ("<X" if side > 0 else ">X")
            parts.append((slot, tongue.union(hook.edges(ramp_edge).chamfer(SNAP["overlap"] + 0.3))))
    return parts


def snap_bodies():
    return [tongue for _, tongue in snap_geometry()]


def shoulder_plate(side):
    face = SHOULDER_Z[side]
    y0, y1 = (0, FRONT_Y_START) if side == "bottom" else (FRONT_Y_END, HIDDEN_H)
    inner_y = (WALL, FRONT_Y_START + 1) if side == "bottom" else (FRONT_Y_END - 1, HIDDEN_H - WALL)
    shell = box(-WIDTH / 2, WIDTH / 2, y0, y1, BASE_TOP_Z, face)
    return shell.cut(box(-INNER_W / 2, INNER_W / 2, *inner_y, BASE_TOP_Z - 1, face - WALL))


def build_cover():
    protrusion = box(-WIDTH / 2, WIDTH / 2, FRONT_Y_START, FRONT_Y_END, BASE_TOP_Z, TOTAL_D).cut(
        box(-INNER_W / 2, INNER_W / 2, FRONT_Y_START + WALL, FRONT_Y_END - WALL, BASE_TOP_Z - 1, FRONT_INNER_Z))
    cover = protrusion.union(shoulder_plate("bottom")).union(shoulder_plate("top"))
    # left side wall: FDM_CLEAR to the base's top/bottom walls and floor
    cover = cover.union(box(-WIDTH / 2, -INNER_W / 2, WALL + FDM_CLEAR, HIDDEN_H - WALL - FDM_CLEAR,
                            WALL + FDM_CLEAR, BASE_TOP_Z + 0.01))
    for body in (hinge_tab_bodies() + side_guide_bodies() + cover_screw_pads()
                 + peg_bodies() + standoff_bodies() + baffle_bodies()
                 + slot_filler_bodies() + ui_rib_bodies() + rib_bodies()):
        cover = cover.union(body)
    for cut in tht_tail_recesses() + cover_screw_holes():
        cover = cover.cut(cut)
    for slot, tongue in snap_geometry():
        cover = cover.cut(slot).union(tongue)
    front = (FRONT_INNER_Z - 1, TOTAL_D + 1)
    for w in led_windows():
        cover = cover.cut(cylinder(w["x"], w["y"], FRONT_INNER_Z - 1, TOTAL_D - STACK.led_skin_mm, LED_WINDOW))
    win, panel = oled_window(), oled_panel_real()
    cover = cover.cut(box(win["cx"] - win["w"] / 2, win["cx"] + win["w"] / 2,
                          win["cy"] - win["h"] / 2, win["cy"] + win["h"] / 2, *front))
    m = OLED_POCKET_MARGIN
    cover = cover.cut(box(panel["cx"] - panel["w"] / 2 - m, panel["cx"] + panel["w"] / 2 + m,
                          panel["cy"] - panel["h"] / 2 - m, panel["cy"] + panel["h"] / 2 + m,
                          FRONT_INNER_Z - 1, FRONT_INNER_Z + OLED_POCKET_DEPTH))
    cuts, nubs = button_flexures()
    for c in cuts:
        cover = cover.cut(c)
    for n in nubs:
        cover = cover.union(n)
    return cover


def export_parts(out_dir):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    for name, part in (("base", build_base()), ("cover", build_cover())):
        cq.exporters.export(part, str(out_dir / f"{name}.step"), cq.exporters.ExportTypes.STEP)
        cq.exporters.export(part, str(out_dir / f"{name}.stl"), cq.exporters.ExportTypes.STL)
        print(f"{name}: {name}.step + {name}.stl")


if __name__ == "__main__":
    export_parts(sys.argv[1] if len(sys.argv) > 1 else REPO / "mechanical/build" / SPEC["active_variant"])
