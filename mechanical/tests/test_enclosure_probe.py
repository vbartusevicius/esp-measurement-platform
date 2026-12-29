"""Probe the generated 1-DIN Universal Sensor Node case solids (base and cover)."""

import math
import sys
from pathlib import Path

import cadquery as cq
import pytest

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "mechanical/scripts"))
import build_enclosure as be
import enclosure_features as ef


@pytest.fixture(scope="module")
def solids():
    return be.build_base().val(), be.build_cover().val()


def solid_at(solids, x, y, z):
    return any(s.isInside(cq.Vector(x, y, z)) for s in solids)


def clear_line(solids, x, y, z0, z1, steps=12):
    return not any(solid_at(solids, x, y, z0 + (z1 - z0) * i / steps) for i in range(steps + 1))


def test_oled_window_clear(solids):
    win = ef.oled_window()
    assert clear_line(solids, win["cx"], win["cy"], be.FRONT_INNER_Z - 0.2, be.TOTAL_D + 1)


# Omron B3U-1000P: height 1.6 +0.15/-0.1 mm, pretravel 0.15 +0.2/-0.1 mm, button 1.5 mm wide
SWITCH_TOP_MAX, SWITCH_TOP_MIN, SWITCH_TRAVEL_MAX, SWITCH_BUTTON_D = 1.75, 1.5, 0.35, 1.5
STRAIN_MAX = 0.025  # PA12 flexure, repeated use


def lever(cover, hole, strain=0.0):
    """One button's lever cut out of the finished cover, bent by a finger on its pad until its root reaches strain.
    A cantilever loaded at its end a sinks by k x^2 (3a - x) / 3 and tilts by k x (2a - x) at x, k = strain / (a t);
    near the switch that equals turning about a line sink / tilt back from it. A plate model with the slots and the
    recess gave slightly more travel, so this errs on the safe side."""
    t = be.BUTTON_TAB
    root, pad_x = be.button_lever_root(hole), be.button_pad_x(hole)
    a, x = abs(root - pad_x), abs(root - hole["x"])
    k = strain / (a * t["thickness"])
    tilt, back = k * x * (2 * a - x), x * (3 * a - x) / (3 * (2 * a - x))
    inside = cq.Vector(hole["x"], hole["y"], be.TOTAL_D - t["thickness"] / 2)
    around = cover.intersect(be.button_lever(hole, t["slot"] / 2, be.UI_BOARD_TOP_Z, be.TOTAL_D + 2))
    part = cq.Workplane(obj=next(s for s in around.solids().vals() if s.isInside(inside)))
    side = math.copysign(1, hole["x"])
    pivot = (hole["x"] + side * back, hole["y"], inside.z)
    return part.rotate(pivot, (pivot[0], pivot[1] - side, pivot[2]), math.degrees(tilt))


def switch_button(hole, top):
    return be.cylinder(hole["x"], hole["y"], be.UI_BOARD_TOP_Z, be.UI_BOARD_TOP_Z + top, SWITCH_BUTTON_D)


def shared_volume(a, b):
    return sum(s.Volume() for s in a.intersect(b).solids().vals())


@pytest.mark.parametrize("name", ["PROG", "RESET"])
def test_a_finger_can_press_each_button(solids, name):
    hole = ef.button_holes()[name]
    cover = cq.Workplane(obj=solids[1])
    pressed = switch_button(hole, SWITCH_TOP_MIN - SWITCH_TRAVEL_MAX)
    assert shared_volume(pressed, lever(cover, hole, STRAIN_MAX)) > 0.001, "the lever strains too far before the switch closes"
    assert shared_volume(switch_button(hole, SWITCH_TOP_MAX), cover) == 0, "the cover holds the button down"


@pytest.mark.parametrize("name", ["PROG", "RESET"])
def test_each_lever_is_free_except_at_its_root(solids, name):
    hole, t = ef.button_holes()[name], be.BUTTON_TAB
    cover = cq.Workplane(obj=solids[1])
    z0, z1 = be.UI_BOARD_TOP_Z + SWITCH_TOP_MAX, be.TOTAL_D - t["thickness"]
    air = be.button_nub(hole, t["slot"] - 0.01, z0, z1).cut(be.button_nub(hole, 0.01, z0 - 1, z1 + 1))
    assert shared_volume(air, cover) < 0.001, "the plunger is close enough to fuse to its surroundings"
    collar = be.button_lever(hole, t["slot"] * 0.9, be.FRONT_INNER_Z, be.TOTAL_D).cut(
        be.button_lever(hole, t["slot"] * 0.1, be.FRONT_INNER_Z - 1, be.TOTAL_D + 1)).intersect(
        be.box(-be.INNER_W / 2, be.INNER_W / 2, 0, ef.HIDDEN_H, be.FRONT_INNER_Z, be.TOTAL_D))
    assert shared_volume(collar, cover) < 0.001, "the slot is not open all round"
    root = be.button_lever_root(hole)
    behind = be.TOTAL_D - t["thickness"] - be.MIN_PRINT_GAP / 2
    side = math.copysign(1, hole["x"])
    assert not cover.val().isInside(cq.Vector(root - side * 0.1, hole["y"], behind)), "the lever is fused to the side wall"
    assert cover.val().isInside(cq.Vector(root + side * 0.1, hole["y"], be.TOTAL_D - 0.3)), "no root"
    side_wall = be.box(*sorted((side * (be.INNER_W / 2 + 0.01), side * be.WIDTH / 2)), hole["y"] - 3, hole["y"] + 3,
                       be.TOTAL_D - t["thickness"], be.TOTAL_D)
    assert shared_volume(side_wall, cover) > 0.999 * side_wall.val().Volume(), "a slot shows in the side wall"
    assert be.WIDTH / 2 - abs(root) >= 0.6, "the side wall is too thin beside the root"


def test_the_two_levers_leave_a_web_between_them():
    t = be.BUTTON_TAB
    left, right = sorted(be.button_pad_x(h) for h in ef.button_holes().values())
    assert right - left - t["pad"] - 2 * t["slot"] >= 2.0


def test_oled_panel_seats_in_its_pocket(solids):
    p = ef.oled_panel_real()
    for fx in (0.02, 0.5, 0.98):
        for fy in (0.02, 0.5, 0.98):
            x = p["cx"] - p["w"] / 2 + p["w"] * fx
            y = p["cy"] - p["h"] / 2 + p["h"] * fy
            assert clear_line(solids, x, y, p["z0"] + 0.02, p["z1"] - 0.02, steps=4), (x, y)
    # pocket floor in front of the panel edge holds it (outside the window)
    assert solid_at(solids, p["cx"] - p["w"] / 2 + 0.5, p["cy"], p["z1"] + 0.2)


def test_terminal_slots_open_to_the_left_for_board_insertion(solids):
    base = solids[0]
    for s in ef.wire_entries():
        y = be.WALL / 2 if s.get("side") == "bottom" else ef.HIDDEN_H - be.WALL / 2
        z = (s["z0"] + s["z1"]) / 2
        for x in (-ef.WIDTH / 2 + 0.3, s["x0"] - 1.0, s["x0"] + 0.5):
            assert not base.isInside(cq.Vector(x, y, z)), (s["ref"], x)


def test_led_windows_are_thin_skins_over_open_pockets(solids):
    skin = be.STACK.led_skin_mm
    for w in ef.led_windows():
        assert solid_at(solids, w["x"], w["y"], be.TOTAL_D - skin / 2)
        assert not solid_at(solids, w["x"], w["y"], be.TOTAL_D - skin - 0.1)
        assert clear_line(solids, w["x"], w["y"], be.STACK.led_top_z + 0.05, be.TOTAL_D - skin - 0.1)


def test_each_led_sits_in_a_closed_baffle(solids):
    radius = be.LED_WINDOW / 2 + be.BAFFLE_WALL / 2
    z = (be.STACK.baffle_bottom_z + be.FRONT_INNER_Z) / 2
    for w in ef.led_windows():
        for k in range(12):
            a = 2 * math.pi * k / 12
            assert solid_at(solids, w["x"] + radius * math.cos(a), w["y"] + radius * math.sin(a), z)


def test_terminal_faces_open_in_top_and_bottom_walls(solids):
    solids = solids[:1]  # the cover's slot fillers sit left of the terminal bodies only
    for s in ef.wire_entries():
        y_probe = be.WALL / 2 if s.get("side") == "bottom" else ef.HIDDEN_H - be.WALL / 2
        for fx in (0.2, 0.5, 0.8):
            for fz in (0.2, 0.5, 0.8):
                x = s["x0"] + (s["x1"] - s["x0"]) * fx
                z = s["z0"] + (s["z1"] - s["z0"]) * fz
                assert not solid_at(solids, x, y_probe, z), s["ref"]


def test_no_material_inside_the_boards(solids):
    for board in ef.SPEC["variants"][ef.VARIANT]["boards"]:
        for s in ef.board_slabs(board):
            cx = (s["x0"] + s["x1"]) / 2
            cy = (s["y0"] + s["y1"]) / 2
            cz = (s["z0"] + s["z1"]) / 2
            assert not solid_at(solids, cx, cy, cz), board
            # board ends and edges too, not only the centre
            for y in (s["y0"] + 0.05, s["y1"] - 0.05):
                for z in (s["z0"] + 0.05, s["z1"] - 0.05):
                    assert not solid_at(solids, cx, y, z), (board, y, z)


def test_main_board_has_fdm_clearance_to_the_end_walls():
    s = ef.board_slab("main")
    assert s["y0"] - be.WALL >= be.FDM_CLEAR - 1e-6
    assert (ef.HIDDEN_H - be.WALL) - s["y1"] >= be.FDM_CLEAR - 1e-6


def test_ui_board_is_located_on_all_sides(solids):
    s = ef.board_slab("ui")
    cz = (s["z0"] + s["z1"]) / 2
    gap = be.UI_RIB["gap"]
    for y in be.UI_RIB["side_ys"]:
        assert solid_at(solids, s["x1"] + gap + 0.1, y, cz) and solid_at(solids, s["x0"] - gap - 0.1, y, cz)
    for x in be.UI_RIB["end_xs"]:
        assert solid_at(solids, x, s["y0"] - gap - 0.1, cz) and solid_at(solids, x, s["y1"] + gap + 0.1, cz)


def test_cover_side_wall_clears_the_base_walls(solids):
    """Where the base wall is intact (outside the terminal slots and their
    filler ties) the cover's side wall keeps FDM_CLEAR to it."""
    cover = solids[1]
    x = -ef.WIDTH / 2 + 0.3  # outer skin left behind the THT-tail recesses
    slots = be.terminal_slots()

    def free_z(side):
        covered = [(s["z0"], s["z1"]) for s in slots if s["side"] == side]
        return next(z for z in (z / 10 for z in range(30, 420, 5))
                    if z > be.WALL + 1 and all(not (a - 0.3 <= z <= b + 0.3) for a, b in covered))

    zb, zt = free_z("bottom"), free_z("top") if any(s["side"] == "top" for s in slots) else 20.0
    assert not cover.isInside(cq.Vector(x, be.WALL + be.FDM_CLEAR / 2, zb)), zb
    assert not cover.isInside(cq.Vector(x, ef.HIDDEN_H - be.WALL - be.FDM_CLEAR / 2, zt)), zt
    assert cover.isInside(cq.Vector(x, ef.HIDDEN_H / 2, 20.0))


def test_the_usb_socket_has_a_pocket_that_leaves_enough_wall():
    shell = ef.xiao_usb_shell()
    pocket = be.usb_socket_pocket().val().BoundingBox()
    assert pocket.xmax >= shell["x1"] + be.PART_AIR - 1e-6
    assert pocket.ymin <= shell["y0"] - be.PART_AIR + 1e-6
    assert pocket.ymax >= shell["y1"] + be.PART_AIR - 1e-6
    assert ef.WIDTH / 2 - pocket.xmax >= be.MIN_SKIN
    for label in be.side_legend_cuts():
        bb = label.val().BoundingBox()
        assert (bb.ymin > pocket.ymax or bb.ymax < pocket.ymin or
                bb.zmin > pocket.zmax or bb.zmax < pocket.zmin), "engraving over the thin wall"
