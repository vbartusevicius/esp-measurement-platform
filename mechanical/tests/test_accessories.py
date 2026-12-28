"""Geometry, PCB-clearance, hold-down clamping, and wire-hole checks for the
plugin accessory enclosures:
  1. Radiation Counter CAJOE outer box + Curved In-Duct GM Tube Bracket
  2. Universal Distance Sensor Pod (VL53L1X ToF Laser + A02YYUW Sealed Ultrasonic)
"""

import sys
from pathlib import Path

import cadquery as cq
import pytest

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "mechanical/scripts"))
import build_distance_pod as bdp
import build_radiation_duct as brd


def test_radiation_duct_cajoe_pcb_fits_without_corner_collision():
    base = brd.build_cajoe_base()
    cover = brd.build_cajoe_cover()
    bracket = brd.build_duct_tube_bracket().val()

    # 1. Verify the full 108 x 63 x 1.6 mm CAJOE PCB slab has zero collision with
    #    the base walls or lid screw bosses (only the 4 M3 locating pins pass through
    #    the 4 corner mounting holes)
    pcb_slab = brd.cajoe_board_and_tube_solids()[0][0]
    clash_base = base.intersect(pcb_slab).val().Volume()
    clash_cover = cover.intersect(pcb_slab).val().Volume()
    assert clash_base < 1e-3, f"CAJOE PCB collides with base ({clash_base:.2f} mm3)"
    assert clash_cover < 1e-3, f"CAJOE PCB collides with cover ({clash_cover:.2f} mm3)"

    # 2. Verify the cover's 4 hold-down pegs reach down to clamp the 4 corners of the CAJOE PCB
    cover_val = cover.val()
    pcb_top = brd.PCB_Z + brd.PCB_T
    for dx in (-brd.HOLE_DX, brd.HOLE_DX):
        for dy in (-brd.HOLE_DY, brd.HOLE_DY):
            sx = brd.PCB_X_SHIFT + dx
            assert cover_val.isInside(cq.Vector(sx + 2.0, dy, pcb_top + 0.5))

    # 3. Verify right-wall cable exit port is open at (x = BOX_W/2 - WALL/2, y = -8.0, z = PCB_Z + 7.0)
    base_val = base.val()
    assert not base_val.isInside(cq.Vector(brd.BOX_W / 2 - brd.WALL / 2, -8.0, brd.PCB_Z + 7.0))

    # 4. Verify all 3 HV wire channels (x = -42.0, +26.0 short, +44.0 long) are open
    #    and the central glass window (x = -25..+10) is clear for Beta/Gamma
    for sx in brd.TUBE_CRADLE_XS:
        assert not bracket.isInside(cq.Vector(sx, brd.TUBE_Y, -10.0))
        assert not base_val.isInside(cq.Vector(sx, brd.TUBE_Y, 0.0))
    for x_probe in (-25.0, -8.0, 10.0):
        assert not bracket.isInside(cq.Vector(x_probe, brd.TUBE_Y, -23.0))
        assert not bracket.isInside(cq.Vector(x_probe, brd.TUBE_Y, -30.0))
        assert not bracket.isInside(cq.Vector(x_probe, brd.TUBE_Y, -15.0))


def test_distance_pod_clamps_both_sensors_and_has_open_wire_port():
    base_wp = bdp.build_pod_base()
    cover_wp = bdp.build_pod_cover()
    base = base_wp.val()
    cover = cover_wp.val()

    assert base.Volume() > 8000
    assert cover.Volume() > 3000

    # 1. Verify ZERO collision between the exact-datasheet sensor solids
    #    (TOF400C-VL53L1X PCB + oval cap, A02YYUW body + 84.6mm ears + stepped horns)
    #    and both distance_pod_base and distance_pod_cover
    for idx, (sensor_solid, _) in enumerate(bdp.sensor_reference_solids()[1:6], start=1):
        clash_b = base_wp.intersect(sensor_solid).val().Volume()
        clash_c = cover_wp.intersect(sensor_solid).val().Volume()
        assert clash_b < 1e-3, f"Sensor solid #{idx} collides with pod base ({clash_b:.2f} mm3)"
        assert clash_c < 1e-3, f"Sensor solid #{idx} collides with pod cover ({clash_c:.2f} mm3)"

    # 2. ToF Laser optical aperture at (0, TOF_Y, z=0..WALL) must be clear
    assert not base.isInside(cq.Vector(0.0, bdp.TOF_Y, bdp.WALL / 2))

    # 3. Both A02YYUW ultrasonic horn ports at (+-US_HORN_DX = +-17.0 mm, US_Y) must be clear
    for sx in (-bdp.US_HORN_DX, bdp.US_HORN_DX):
        assert not base.isInside(cq.Vector(sx, bdp.US_Y, 1.0))
        assert not base.isInside(cq.Vector(sx, bdp.US_Y, 4.0))

    # 4. Cover hold-down blocks reach down to clamp the TOF400C / GY-530 PCB
    tof_top = bdp.TOF_STANDOFF_Z + bdp.TOF_PCB_T
    assert cover.isInside(cq.Vector(9.0, bdp.TOF_Y, tof_top + 0.5))
    assert cover.isInside(cq.Vector(-9.0, bdp.TOF_Y, tof_top + 0.5))

    # 5. Cover hold-down ribs reach down to clamp the A02YYUW ultrasonic body (z = US_TOP_Z + 0.5)
    for sx in (-bdp.US_HORN_DX, bdp.US_HORN_DX):
        assert cover.isInside(cq.Vector(sx, bdp.US_Y, bdp.US_TOP_Z + 0.5))

    # 6. The rear wire exit behind the A02YYUW's boot is open
    assert not base.isInside(cq.Vector(bdp.CABLE_X, bdp.POD_H / 2 - bdp.WALL / 2, bdp.CABLE_Z))


def test_distance_pod_sits_flat_under_a_tank_lid():
    screw_head = 2.4   # M3 pan head
    assert bdp.build_pod_cover().val().BoundingBox().zmax + screw_head <= bdp.build_pod_base().val().BoundingBox().zmax


def test_distance_pod_cable_drops_in_from_above_with_its_plug_fitted():
    """The A02YYUW's plug is wider than the cable hole, so nothing may close the slot before the cover does."""
    wall_y = bdp.POD_H / 2 - bdp.WALL / 2
    cable = bdp.box(-2.4, 2.4, wall_y - 1, bdp.POD_H / 2 + 3, bdp.CABLE_Z, bdp.POD_Z + 1).union(
        bdp.cyl_y(bdp.CABLE_X, wall_y - 1, bdp.POD_H / 2 + 3, bdp.CABLE_Z, 4.8))
    assert bdp.build_pod_base().intersect(cable).val().Volume() < 1e-3
    held = bdp.cyl_y(bdp.CABLE_X, wall_y - 1, wall_y + 1, bdp.CABLE_Z, 4.8)
    cover = bdp.build_pod_cover()
    assert cover.intersect(held).val().Volume() < 1e-3
    assert cover.val().isInside(cq.Vector(bdp.CABLE_X, wall_y, bdp.CABLE_Z + bdp.CABLE_D / 2 + 0.5))


def test_distance_pod_parts_are_single_solids_that_do_not_overlap():
    base, cover = bdp.build_pod_base(), bdp.build_pod_cover()
    assert len(base.val().Solids()) == len(cover.val().Solids()) == 1
    assert base.intersect(cover).val().Volume() < 1e-3


def test_every_duct_bracket_pillar_is_joined_to_the_flange():
    """The side bows also join the pillars, so one solid is not proof: cut every pillar just below the flange."""
    bracket = brd.build_duct_tube_bracket()
    for sx in brd.TUBE_CRADLE_XS:
        for z in (-3.9, -4.5, -5.5):
            section = bracket.intersect(brd.box(sx - 7, sx + 7, brd.TUBE_Y - 7, brd.TUBE_Y + 7, z - 0.05, z + 0.05))
            assert section.val().Volume() / 0.1 >= 50.0, (sx, z)


def test_duct_clamp_bolt_heads_and_nuts_have_room():
    base, bracket = brd.build_cajoe_base(), brd.build_duct_tube_bracket()
    pcb = brd.cajoe_board_and_tube_solids()[0][0]
    for sx in (-brd.CLAMP_X, brd.CLAMP_X):
        head = brd.cyl_z(sx, brd.TUBE_Y, brd.CLAMP_BOSS_TOP + 0.01, brd.CLAMP_BOSS_TOP + 2.4, 6.0)
        assert head.val().BoundingBox().zmax < brd.PCB_Z - 1.0
        assert base.intersect(head).val().Volume() < 1e-3 and pcb.intersect(head).val().Volume() < 1e-3
        nut = brd.cyl_z(sx, brd.TUBE_Y, -7.0, -4.5, 6.2)
        assert bracket.intersect(nut).val().Volume() < 1e-3


@pytest.mark.parametrize(("released", "build"), [
    (bdp.OUT / "distance_pod_base.step", bdp.build_pod_base),
    (bdp.OUT / "distance_pod_cover.step", bdp.build_pod_cover),
    (brd.OUT / "cajoe_box_base.step", brd.build_cajoe_base),
    (brd.OUT / "cajoe_box_cover.step", brd.build_cajoe_cover),
    (brd.OUT / "duct_tube_bracket.step", brd.build_duct_tube_bracket),
], ids=lambda value: getattr(value, "stem", ""))
def test_released_accessories_match_the_code(released, build):
    volume = cq.importers.importStep(str(released)).val().Volume()
    assert volume == pytest.approx(build().val().Volume(), rel=1e-4), f"{released.name}: run the CAD build"
