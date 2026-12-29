"""Renders and assembly STEP of the 1-DIN Universal Sensor Node (VTK, offscreen).

Boards are the KiCad STEP exports with their real part models and colours
(board_model.py); the OLED panel is drawn here because no board file holds it.

Writes mechanical/build/<variant>/assembly.step and renders/*.png.
"""

import sys
from pathlib import Path

import cadquery as cq
import vtk

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "mechanical/scripts"))
import build_enclosure as be
import enclosure_features as ef
import legend_engraving as lcm
import oled_page1_bitmap as oled_bmp
from board_model import BoardModel
from build_enclosure import box, cylinder

OUT = REPO / "mechanical/build" / ef.VARIANT
RENDERS = OUT / "renders"

BOARDS = ef.SPEC["variants"][ef.VARIANT]["boards"]

CASE = (0.80, 0.81, 0.83)
CASE_DARK = (0.30, 0.32, 0.36)
SILK = (0.10, 0.10, 0.12)
SUPPORT = (0.45, 0.48, 0.53)
OLED_GLASS = (0.04, 0.06, 0.10)
LED_GREEN = (0.10, 0.88, 0.32)

# How far each layer moves towards the front in the exploded view, mm
LIFT = {"base": -55.0, "main": 0.0, "ui": 40.0, "cover": 100.0}


def board_plates():
    plates = []
    for board in BOARDS:
        slabs = ef.board_slabs(board)
        plate = box(slabs[0]["x0"], slabs[0]["x1"], slabs[0]["y0"], slabs[0]["y1"], slabs[0]["z0"], slabs[0]["z1"])
        for s in slabs[1:]:
            plate = plate.union(box(s["x0"], s["x1"], s["y0"], s["y1"], s["z0"], s["z1"]))
        plates.append(plate)
    return plates


def oled_panel_item():
    panel = next(b for b in ef.part_boxes() if b["ref"] == "OLED panel")
    return box(panel["x0"], panel["x1"], panel["y0"], panel["y1"], panel["z0"], panel["z1"]), OLED_GLASS, 1.0


def support_solids():
    bodies = (be.leg_bodies() + be.hinge_tab_bodies() + be.side_guide_bodies() + be.cover_screw_pads() + be.peg_bodies() + be.standoff_bodies()
              + be.snap_bodies() + be.baffle_bodies() + be.capacitor_cradles())
    return [(b, SUPPORT, 1.0) for b in bodies]


def actor(shape, rgb, opacity):
    vertices, faces = shape.val().tessellate(0.1, 0.2)
    points = vtk.vtkPoints()
    for v in vertices:
        points.InsertNextPoint(v.x, v.y, v.z)
    polys = vtk.vtkCellArray()
    for face in faces:
        polys.InsertNextCell(3, face)
    data = vtk.vtkPolyData()
    data.SetPoints(points)
    data.SetPolys(polys)
    normals = vtk.vtkPolyDataNormals()
    normals.SetInputData(data)
    normals.SetFeatureAngle(35)
    mapper = vtk.vtkPolyDataMapper()
    mapper.SetInputConnection(normals.GetOutputPort())
    a = vtk.vtkActor()
    a.SetMapper(mapper)
    a.GetProperty().SetColor(*rgb)
    a.GetProperty().SetOpacity(opacity)
    a.GetProperty().SetSpecular(0.15)
    return a


def label(text, position):
    a = vtk.vtkBillboardTextActor3D()
    a.SetInput(text)
    a.SetPosition(*position)
    a.GetTextProperty().SetFontSize(15)
    a.GetTextProperty().SetColor(0.85, 0.1, 0.1)
    a.GetTextProperty().SetBold(True)
    return a


def oled_pixels_actor(z_offset=0.0):
    win = ef.oled_window()
    glass = next(b for b in ef.part_boxes() if b["ref"] == "OLED panel")
    rows = oled_bmp.PAGE1_64X128
    h = len(rows)
    w = len(rows[0])
    x0 = win["cx"] - win["w"] / 2
    y1 = win["cy"] + win["h"] / 2
    pw = win["w"] / w
    ph = win["h"] / h
    z = glass["z1"] + 0.08 + z_offset

    points = vtk.vtkPoints()
    polys = vtk.vtkCellArray()
    idx = 0
    eps = 0.003
    for py, row in enumerate(rows):
        py1 = y1 - py * ph + eps
        py0 = y1 - (py + 1) * ph - eps
        px = 0
        while px < w:
            if row[px] != "#":
                px += 1
                continue
            end_px = px + 1
            while end_px < w and row[end_px] == "#":
                end_px += 1
            px0 = x0 + px * pw - eps
            px1 = x0 + end_px * pw + eps
            points.InsertNextPoint(px0, py0, z)
            points.InsertNextPoint(px1, py0, z)
            points.InsertNextPoint(px1, py1, z)
            points.InsertNextPoint(px0, py1, z)
            polys.InsertNextCell(3, (idx, idx + 1, idx + 2))
            polys.InsertNextCell(3, (idx, idx + 2, idx + 3))
            idx += 4
            px = end_px

    data = vtk.vtkPolyData()
    data.SetPoints(points)
    data.SetPolys(polys)
    mapper = vtk.vtkPolyDataMapper()
    mapper.SetInputData(data)
    a = vtk.vtkActor()
    a.SetMapper(mapper)
    a.GetProperty().SetColor(0.92, 0.96, 1.0)
    a.GetProperty().SetAmbient(1.0)
    a.GetProperty().SetDiffuse(0.0)
    return a


def render(name, items, position, focal=(0, 40.5, 25), up=(0, 1, 0), zoom=1.0, labels=(), extra_actors=(),
           size=(1400, 1400)):
    renderer = vtk.vtkRenderer()
    renderer.SetBackground(1, 1, 1)
    renderer.SetUseDepthPeeling(1)
    renderer.SetMaximumNumberOfPeels(30)
    for shape, rgb, opacity in items:
        renderer.AddActor(actor(shape, rgb, opacity))
    for a in extra_actors:
        renderer.AddActor(a)
    for text, pos in labels:
        renderer.AddActor(label(text, pos))
    window = vtk.vtkRenderWindow()
    window.SetOffScreenRendering(1)
    window.SetAlphaBitPlanes(1)
    window.SetMultiSamples(0)
    window.SetSize(*size)
    window.AddRenderer(renderer)
    camera = renderer.GetActiveCamera()
    camera.SetPosition(*position)
    camera.SetFocalPoint(*focal)
    camera.SetViewUp(*up)
    renderer.ResetCamera()
    camera.Zoom(zoom)
    window.Render()
    grab = vtk.vtkWindowToImageFilter()
    grab.SetInput(window)
    grab.Update()
    writer = vtk.vtkPNGWriter()
    writer.SetFileName(str(RENDERS / f"{name}.png"))
    writer.SetInputConnection(grab.GetOutputPort())
    writer.Write()
    print(f"{name}.png saved")


def shifted(items, dz):
    return [(s.translate((0, 0, dz)), rgb, op) for s, rgb, op in items]


def render_exploded(shell, cover_items, models):
    items = shifted(shell, LIFT["base"]) + shifted([oled_panel_item()], LIFT["ui"]) + shifted(cover_items, LIFT["cover"])
    actors = [oled_pixels_actor(LIFT["ui"])] + [a for board in BOARDS for a in models[board].actors(LIFT[board])]
    render("exploded", items, (230, 120, 100), focal=(0, 40.5, 25), zoom=1.5, extra_actors=actors, size=(2200, 1200))


def main():
    RENDERS.mkdir(parents=True, exist_ok=True)
    base, cover = be.build_base(), be.build_cover()
    assembly = base.union(cover)
    for plate in board_plates():
        assembly = assembly.union(plate)
    cq.exporters.export(assembly, str(OUT / "assembly.step"), cq.exporters.ExportTypes.STEP)
    print("assembly.step saved")

    models = {board: BoardModel(board) for board in BOARDS}
    board_actors = [a for board in BOARDS for a in models[board].actors()] + [oled_pixels_actor(0.0)]
    led_lenses = [
        (cylinder(w["x"], w["y"], ef.TOTAL_D - 0.6, ef.TOTAL_D + 0.02, be.LED_WINDOW), LED_GREEN, 1.0)
        for w in ef.led_windows()
    ]
    legend = lcm.legend_bodies()
    side_legend = (be.side_wall_legend_bodies(), SILK, 1.0)
    cover_silk = cover if legend is None else cover.cut(legend)
    cover_items = [(cover_silk, CASE, 1.0)] + ([] if legend is None else [(legend, SILK, 1.0)])
    closed = [(base, CASE, 1.0), side_legend, *cover_items, oled_panel_item(), *led_lenses]
    iso = (150, 150, 190)
    render("front", closed, (0, 40.5, 300), zoom=1.1, extra_actors=board_actors)
    render("iso", closed, iso, extra_actors=board_actors)
    render("side", closed, (240, 40.5, 25), focal=(0, 40.5, 25), zoom=1.15, extra_actors=board_actors)
    render("inside", [(base, CASE, 0.12), (cover, CASE, 0.12), oled_panel_item(), *support_solids()], iso,
           extra_actors=board_actors)
    render("back", [(base, CASE, 1.0), side_legend], (60, -60, -200), focal=(0, 40.5, 0))
    render_exploded([(base, CASE_DARK, 1.0), (side_legend[0], CASE, 1.0)], cover_items, models)


if __name__ == "__main__":
    main()
