"""Each step of putting the 1-DIN case together, checked along the way and not only in the final
position: the UI board with its OLED goes into the cover, and the cover with the UI board swings shut
over the populated main board and is then held on."""

import sys
from pathlib import Path

import cadquery as cq
import pytest

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "mechanical/scripts"))
import build_box_enclosure as bx
import build_enclosure as be
import enclosure_features as ef

HINGE_AXIS = (-ef.WIDTH / 2, be.WALL)   # (x, z): the outer left edge of the base's floor
TOUCH = 0.05                           # mm3, rounding of touching faces


def compound(boxes):
    return cq.Compound.makeCompound([be.box(b["x0"], b["x1"], b["y0"], b["y1"], b["z0"], b["z1"]).val() for b in boxes])


def overlap(a, b):
    return a.intersect(b).Volume()


def solder_tails():
    back = ef.board_slab("main")["x0"]
    tails = []
    for ref, comp in ef.components("main").items():
        tail = be.MAINS_TAIL if ref in be.MAINS_REFS else be.THT_TAIL
        for x, y in comp.get("tht_pads", []):
            _, ey, ez = ef.board_point("main", x, y)
            tails.append({"x0": back - tail, "x1": back, "y0": ey - 0.6, "y1": ey + 0.6, "z0": ez - 0.6, "z1": ez + 0.6})
    return tails


@pytest.fixture(scope="module")
def base():
    return be.build_base().val()


@pytest.fixture(scope="module")
def cover():
    return be.build_cover().val()


@pytest.fixture(scope="module")
def main_assembly():
    return compound([ef.board_slab("main"), *solder_tails(), *(p for p in ef.part_boxes() if p["board"] == "main")])


@pytest.fixture(scope="module")
def ui_assembly():
    return compound([*ef.board_slabs("ui"), *(p for p in ef.part_boxes() if p["board"] == "ui")])


def swung(shape, degrees):
    x, z = HINGE_AXIS
    return shape.rotate(cq.Vector(x, 0, z), cq.Vector(x, 1, z), -degrees)


@pytest.mark.parametrize(("aside", "drop"), [(20, 19), (12, 19), (6, 19), (2, 19), *(
    (0, drop) for drop in (19, 16, 14, 12, 10, 8, 6, 5, 4, 3, 2, 1.5, 1, 0.5, 0.2, 0))])
def test_ui_board_with_oled_goes_into_the_cover(cover, ui_assembly, aside, drop):
    """In from the open right side below the front, then straight up into it. Only the four snap
    hooks may touch it, by the amount they are made to flex."""
    clash = cover.intersect(ui_assembly.translate(cq.Vector(aside, 0, -drop)))
    for solid in clash.Solids():
        if solid.Volume() < 1e-4:
            continue
        bb = solid.BoundingBox()
        at_hook = any(abs(bb.center.y - y) <= be.SNAP["width"] / 2 + 0.1 for y in be.SNAP["y"])
        assert at_hook and bb.xlen <= be.SNAP["overlap"] + 0.15, (aside, drop, bb.center, bb.xlen)


@pytest.mark.parametrize("degrees", [0, 0.25, 0.5, 1, 2, 3, 4, 6, 8, 11, 15, 20, 25, 30])
def test_cover_with_ui_board_swings_shut_over_the_main_board(base, cover, main_assembly, ui_assembly, degrees):
    turned = swung(cover, degrees)
    ui = swung(ui_assembly, degrees)
    assert overlap(turned, base) < TOUCH
    assert overlap(turned, main_assembly) < TOUCH
    assert overlap(ui, base) < TOUCH
    assert overlap(ui, main_assembly) < TOUCH


def test_open_cover_lifts_off_the_hinge(base, cover):
    assert overlap(swung(cover, 30).translate(cq.Vector(0, 0, 5)), base) < TOUCH


def test_closed_cover_wall_cannot_be_pushed_off_to_the_left(base, cover):
    """A screwdriver in a terminal pushes the board and the cover's wall towards -x."""
    pushed = cover.translate(cq.Vector(-0.6, 0, 0))
    held = [s.BoundingBox() for s in base.intersect(pushed).Solids() if s.Volume() > 0.05]
    for y0, y1 in be.HINGE["ys"]:
        assert any(b.zmax < be.WALL + 0.1 and b.ymin >= y0 - 0.1 and b.ymax <= y1 + 0.1 for b in held), (y0, y1)


def test_cover_screws_line_up_and_can_be_driven_from_the_front(base, cover):
    c = be.COVER_SCREW
    top = ef.BASE_TOP_Z - c["pad"]
    for y in c["ys"]:
        shank = be.cylinder(c["x"], y, top - (c["length"] - c["pad"]), ef.BASE_TOP_Z, 1.6).val()
        assert overlap(shank, base) < TOUCH and overlap(shank, cover) < TOUCH
        thread = be.cylinder(c["x"], y, top - (c["length"] - c["pad"]), top, 2.0).val()
        assert overlap(thread, base) > 3.0
        wall = be.cylinder(c["x"], y, top - 4.0, top - 0.1, c["pilot"] + 2 * 1.0).val()
        ring = wall.cut(be.cylinder(c["x"], y, top - 5, top + 1, c["pilot"]).val())
        assert overlap(ring, base) == pytest.approx(ring.Volume(), rel=0.01), "less than 1 mm of wall round the pilot"
        driver = be.cylinder(c["x"], y, ef.BASE_TOP_Z + 0.01, ef.TOTAL_D + 20, 4.0).val()
        assert overlap(driver, cover) < TOUCH


def test_mains_solder_joints_have_the_full_wall_behind_them(cover):
    for ref in be.MAINS_REFS:
        for x, y in ef.components("main")[ref]["tht_pads"]:
            _, ey, ez = ef.board_point("main", x, y)
            for dx in (0.05, be.WALL / 2, be.WALL - 0.05):
                assert cover.isInside(cq.Vector(-ef.WIDTH / 2 + dx, ey, ez)), (ref, dx)
    assert ef.board_slab("main")["x0"] - be.MAINS_TAIL - (-be.INNER_W / 2) >= 0.3


def test_the_four_pole_terminal_rib_fits_its_slot(base):
    """LXW128V has a 0.45 mm rib on its pin 1 side within the thickness of the top wall."""
    body = next(b for b in ef.part_boxes() if b["ref"] == "J2")
    rib = be.box(body["x0"], body["x0"] + 5.0, ef.HIDDEN_H - be.WALL, ef.HIDDEN_H, body["z0"] - 0.45, body["z0"]).val()
    assert overlap(rib, base) < TOUCH


@pytest.mark.parametrize("build", [be.build_base, bx.build_base], ids=["din", "box"])
def test_the_relay_terminal_front_rib_fits_its_slot(build):
    """DG127 has a 0.5 mm rib on its pin 1 side, 0.42-1.30 mm behind the wire-entry face: partly inside the wall."""
    body = next(b for b in ef.part_boxes() if b["ref"] == "J4")
    rib = be.box(body["x0"], body["x0"] + 5.1, body["y0"] + 0.42, body["y0"] + 1.30, body["z1"], body["z1"] + 0.5).val()
    assert overlap(rib, build().val()) < TOUCH
