"""Renders and assembly STEP of the wall-mount box (VTK, offscreen).

Writes mechanical/build/<variant>-box/box_assembly.step and renders/box_*.png.
"""

import sys
from pathlib import Path

import cadquery as cq
import vtk

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "mechanical/scripts"))
import build_box_enclosure as bx
import enclosure_features as ef
import render_assembly3d as ra
from board_model import BoardModel


def ui_transform(lift=0.0):
    t = vtk.vtkTransform()
    t.Translate(bx.XF - ef.TOTAL_D + lift, bx.DY, bx.ZC)
    t.RotateY(90)
    return t


def box_actors(models, main_lift=0.0, ui_lift=0.0):
    """Main keeps its DIN pose; the UI board and its display face the lid."""
    ui = [*models["ui"].actors(), ra.oled_pixels_actor(0.0)]
    for actor in ui:
        actor.SetUserMatrix(placed(ui_transform(ui_lift), actor.GetUserMatrix()))
    main = models["main"].actors()
    for actor in main:
        actor.AddPosition(main_lift, 0, 0)
    return main + ui


def placed(transform, matrix):
    combined = vtk.vtkMatrix4x4()
    vtk.vtkMatrix4x4.Multiply4x4(transform.GetMatrix(), matrix or vtk.vtkMatrix4x4(), combined)
    return combined


def shifted(items, dx):
    return [(s.translate((dx, 0, 0)), c, o) for s, c, o in items]


def main():
    renders = bx.OUT / "renders"
    renders.mkdir(parents=True, exist_ok=True)
    ra.RENDERS = renders
    base, lid = bx.build_base(), bx.build_lid()
    lid_items = [(lid, ra.CASE, 1.0), (bx.legend(), ra.SILK, 1.0)]

    assembly = base.union(lid)
    for board, plate in zip(ra.BOARDS, ra.board_plates()):
        assembly = assembly.union(plate if board == "main" else bx.to_box(plate))
    cq.exporters.export(assembly, str(bx.OUT / "box_assembly.step"), cq.exporters.ExportTypes.STEP)
    print("box_assembly.step saved")

    models = {board: BoardModel(board) for board in ra.BOARDS}
    glass, rgb, _ = ra.oled_panel_item()
    glass = [(bx.to_box(glass), rgb, 1.0)]
    closed = [(base, ra.CASE, 1.0), *lid_items, *glass]
    centre = (bx.XF / 2, bx.H / 2, bx.ZC)
    ra.render("box_front", closed, (300, bx.H / 2, bx.ZC), focal=centre, zoom=1.15, extra_actors=box_actors(models))
    ra.render("box_iso", closed, (190, 150, 170), focal=centre, extra_actors=box_actors(models))
    ra.render("box_back", [(base, ra.CASE, 1.0)], (-200, 120, -60), focal=centre)
    ra.render("box_inside", [(base, ra.CASE, 0.12), (lid, ra.CASE, 0.12), *glass], (190, 150, 170), focal=centre,
              extra_actors=box_actors(models))
    lift = 55.0
    ra.render("box_exploded", [(base, ra.CASE_DARK, 1.0)] + shifted(glass, 2 * lift) + shifted(lid_items, 3 * lift),
              (210, 100, 170), focal=(1.5 * lift, bx.H / 2, bx.ZC), zoom=1.4, size=(2000, 1300),
              extra_actors=box_actors(models, lift, 2 * lift))


if __name__ == "__main__":
    main()
