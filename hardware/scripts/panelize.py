"""Build a single breakaway mouse-bite PCB panel combining all boards of a variant.

Generates `hardware/releases/<variant>/panel/`:
  - `panel.kicad_pcb`, `panel.kicad_pro`, `panel.kicad_dru`
  - `panel_gerbers.zip` (single Gerber + drill upload for JLCPCB)
  - `panel_bom_jlc.csv` (consolidated BOM merging shared LCSC parts across boards)
  - `panel_cpl_jlc.csv` (consolidated Pick-and-Place CPL for the panel)
  - `panel_assembly_check.csv` & `panel_hand_fit.csv`
  - `drc.json` (verified 0 DRC errors, 0 unrouted)
"""

from __future__ import annotations

import csv
import json
import re
import shutil
import subprocess
from pathlib import Path

import pcbnew

REPO = Path("/work")
SLOT_W = 2.0       # mm routing slot between adjacent sub-boards
RAIL_W = 5.0       # mm breakaway rail width
TAB_H = 5.0        # mm width of each mouse-bite breakaway tab along the board edge
HOLE_DIA = 0.6     # mm NPTH mouse-bite drill diameter
HOLE_PITCH = 0.95  # mm, leaving 0.35 mm edge-to-edge between holes
HOLE_Y_OFFS = tuple(i * HOLE_PITCH for i in (-2, -1, 0, 1, 2))  # 5 holes per tab edge
MIN_PANEL = 70.0   # mm minimum assembled-panel width and height

# Offset sub-board reference numbers (+100 for ui, +200 for interface) so designators stay
# standard IPC prefixes (R101, C101, D101, U101) — required by Aisler Smart Match (which
# requires resistors to start with 'R', capacitors with 'C', diodes with 'D').
BOARD_REF_OFFSET = {
    "main": 0,
    "ui": 100,
    "interface": 200,
}


def offset_ref(board_name: str, ref: str) -> str:
    off = BOARD_REF_OFFSET.get(board_name, 0)
    if off == 0:
        return ref
    m = re.match(r"^([A-Za-z]+)(\d+)$", ref)
    if not m:
        return f"{board_name.upper()}_{ref}"
    return f"{m.group(1)}{int(m.group(2)) + off}"


def run(*cmd: str) -> None:
    subprocess.run(cmd, check=True, capture_output=True, text=True)


def add_edge_line(pcb: pcbnew.BOARD, x0: float, y0: float, x1: float, y1: float) -> None:
    if abs(x0 - x1) < 1e-4 and abs(y0 - y1) < 1e-4:
        return
    seg = pcbnew.PCB_SHAPE(pcb)
    seg.SetShape(pcbnew.SHAPE_T_SEGMENT)
    seg.SetLayer(pcbnew.Edge_Cuts)
    seg.SetWidth(pcbnew.FromMM(0.1))
    seg.SetStart(pcbnew.VECTOR2I_MM(x0, y0))
    seg.SetEnd(pcbnew.VECTOR2I_MM(x1, y1))
    pcb.Add(seg)


def add_mouse_bite_holes(pcb: pcbnew.BOARD, coords: list[tuple[float, float]]) -> None:
    """Place all mouse-bite NPTH holes inside a single DNP/Excluded footprint so BOM tools ignore them."""
    if not coords:
        return
    fp = pcbnew.FOOTPRINT(pcb)
    fp.SetReference("MOUSE_BITES")
    fp.SetValue("DNP")
    fp.Reference().SetVisible(False)
    fp.Value().SetVisible(False)
    fp.SetDNP(True)
    fp.SetExcludedFromBOM(True)
    fp.SetExcludedFromPosFiles(True)
    fp.SetPosition(pcbnew.VECTOR2I_MM(0, 0))
    for idx, (x_mm, y_mm) in enumerate(coords, start=1):
        pad = pcbnew.PAD(fp)
        pad.SetNumber(str(idx))
        pad.SetShape(pcbnew.PAD_SHAPE_CIRCLE)
        pad.SetAttribute(pcbnew.PAD_ATTRIB_NPTH)
        pad.SetSize(pcbnew.VECTOR2I_MM(HOLE_DIA, HOLE_DIA))
        pad.SetDrillSize(pcbnew.VECTOR2I_MM(HOLE_DIA, HOLE_DIA))
        pad.SetLayerSet(pad.UnplatedHoleMask())
        pad.SetPosition(pcbnew.VECTOR2I_MM(x_mm, y_mm))
        fp.Add(pad)
    pcb.Add(fp)


def is_vertical_edge_at_x(drw: pcbnew.BOARD_ITEM, x_target: float) -> bool:
    if drw.GetLayer() != pcbnew.Edge_Cuts or not isinstance(drw, pcbnew.PCB_SHAPE):
        return False
    if drw.GetShape() != pcbnew.SHAPE_T_SEGMENT:
        return False
    sx = pcbnew.ToMM(drw.GetStart().x)
    ex = pcbnew.ToMM(drw.GetEnd().x)
    return abs(sx - x_target) < 0.08 and abs(ex - x_target) < 0.08



def rotate_board_deg(brd: pcbnew.BOARD, deg: float) -> None:
    center = pcbnew.VECTOR2I_MM(0, 0)
    angle = pcbnew.EDA_ANGLE(deg, pcbnew.DEGREES_T)
    for fp in brd.GetFootprints():
        fp.Rotate(center, angle)
    for trk in brd.GetTracks():
        trk.Rotate(center, angle)
    for zone in brd.Zones():
        zone.Rotate(center, angle)
    for drw in brd.GetDrawings():
        drw.Rotate(center, angle)


def board_edge_bounds(brd: pcbnew.BOARD) -> tuple[float, float, float, float]:
    xs, ys = [], []
    for d in brd.GetDrawings():
        if d.GetLayer() == pcbnew.Edge_Cuts and isinstance(d, pcbnew.PCB_SHAPE):
            xs.extend((round(pcbnew.ToMM(d.GetStart().x), 4), round(pcbnew.ToMM(d.GetEnd().x), 4)))
            ys.extend((round(pcbnew.ToMM(d.GetStart().y), 4), round(pcbnew.ToMM(d.GetEnd().y), 4)))
    x0, x1 = min(xs), max(xs)
    y0, y1 = min(ys), max(ys)
    return x0, y0, x1 - x0, y1 - y0


def box_distance(box: tuple[float, float, float, float], x: float, y: float) -> float:
    x0, y0, x1, y1 = box
    dx = max(x0 - x, x - x1, 0.0)
    dy = max(y0 - y, y - y1, 0.0)
    return (dx * dx + dy * dy) ** 0.5


def part_boxes(pcb: pcbnew.BOARD, ignore_refs: set[str] | None = None) -> list[tuple[float, float, float, float]]:
    """SMT footprint courtyard extents, falling back to pads plus 0.3 mm body overhang."""
    out = []
    ignore_refs = ignore_refs or set()
    for fp in pcb.GetFootprints():
        if fp.GetReference() in ignore_refs or fp.GetReference().startswith(("MB", "TOOLING", "FID_")) or fp.GetReference() == "MOUSE_BITES":
            continue
        fp.BuildCourtyardCaches()
        bbs = []
        for side in (0, 1):
            courtyard = fp.GetCachedCourtyard(side)
            if courtyard.OutlineCount():
                bbs.append(courtyard.BBox())
        if not bbs:
            pads = list(fp.Pads())
            if not pads:
                continue
            bbs = [p.GetBoundingBox() for p in pads]
            out.append((min(pcbnew.ToMM(b.GetLeft()) for b in bbs) - 0.3,
                        min(pcbnew.ToMM(b.GetTop()) for b in bbs) - 0.3,
                        max(pcbnew.ToMM(b.GetRight()) for b in bbs) + 0.3,
                        max(pcbnew.ToMM(b.GetBottom()) for b in bbs) + 0.3))
        else:
            out.append((min(pcbnew.ToMM(b.GetLeft()) for b in bbs),
                        min(pcbnew.ToMM(b.GetTop()) for b in bbs),
                        max(pcbnew.ToMM(b.GetRight()) for b in bbs),
                        max(pcbnew.ToMM(b.GetBottom()) for b in bbs)))
    return out


def copper_boxes(pcb: pcbnew.BOARD) -> list[tuple[float, float, float, float]]:
    """Axis-aligned bounds of non-zone copper. Zone copper is cleared by rule areas and refilling."""
    boxes = []
    for fp in pcb.GetFootprints():
        for pad in fp.Pads():
            if pad.GetAttribute() == pcbnew.PAD_ATTRIB_NPTH:
                continue
            b = pad.GetBoundingBox()
            boxes.append((pcbnew.ToMM(b.GetLeft()), pcbnew.ToMM(b.GetTop()),
                          pcbnew.ToMM(b.GetRight()), pcbnew.ToMM(b.GetBottom())))
    for item in pcb.GetTracks():
        b = item.GetBoundingBox()
        boxes.append((pcbnew.ToMM(b.GetLeft()), pcbnew.ToMM(b.GetTop()),
                      pcbnew.ToMM(b.GetRight()), pcbnew.ToMM(b.GetBottom())))
    return boxes


def clear_of_parts(boxes, x: float, c: float, hw: float, margin: float = 1.3) -> bool:
    """True when no part box comes within margin of the tab mouth on vertical edge x."""
    best = 1e9
    for bx0, by0, bx1, by1 in boxes:
        mx0 = mx1 = x
        my0, my1 = c - hw, c + hw
        dx = max(bx0 - mx1, mx0 - bx1, 0.0)
        dy = max(by0 - my1, my0 - by1, 0.0)
        best = min(best, (dx * dx + dy * dy) ** 0.5)
    return best >= margin


def clear_of_copper(boxes, holes: list[tuple[float, float]]) -> bool:
    """Hole edge to non-zone copper at least 0.3 mm (centre distance >= radius + 0.3)."""
    need = HOLE_DIA / 2 + 0.3
    return all(box_distance(b, x, y) >= need for x, y in holes for b in boxes)


def clear_of_part_courtyards(boxes, holes: list[tuple[float, float]]) -> bool:
    """Hole edge to footprint courtyard at least 1.0 mm."""
    need = HOLE_DIA / 2 + 1.0
    return all(box_distance(b, x, y) >= need for x, y in holes for b in boxes)


def pick_tab_centres(parts, copper, edges_x: tuple[float, ...], lo: float, hi: float) -> list[float]:
    """Roughly symmetric part-free vertical tab centres, two below 60 mm of edge and three above."""
    length = hi - lo
    count = 2 if length < 60.0 else 3
    hw = TAB_H / 2
    a, b = lo + hw + 0.5, hi - hw - 0.5
    if b < a:
        return []
    step = 0.25
    cands = [round(a + i * step, 4) for i in range(int((b - a) / step) + 1)]
    ok = []
    for c in cands:
        holes = [(x, c + d) for x in edges_x for d in HOLE_Y_OFFS]
        if clear_of_part_courtyards(parts, holes) and clear_of_copper(copper, holes):
            ok.append(c)
    if not ok:
        return []
    fractions = {1: (0.5,), 2: (0.25, 0.75), 3: (0.2, 0.5, 0.8)}[count]
    picks = []
    for frac in fractions:
        target = lo + frac * length
        choices = [c for c in ok if all(abs(c - q) >= TAB_H + 0.5 for q in picks)]
        if not choices:
            break
        picks.append(min(choices, key=lambda c: (abs(c - target), c)))
    if len(picks) < count and count > 1:
        fallback = [c for c in ok if all(abs(c - q) >= TAB_H + 0.5 for q in picks)]
        if len(picks) == 0 and fallback:
            picks = [round(min(fallback, key=lambda c: abs(c - (lo + length / 2))), 4)]
    return sorted(picks)


def edge_segments_vertical(pcb: pcbnew.BOARD, x: float, lo: float, hi: float) -> list:
    out = []
    for d in pcb.GetDrawings():
        if d.GetLayer() != pcbnew.Edge_Cuts or not isinstance(d, pcbnew.PCB_SHAPE) or d.GetShape() != pcbnew.SHAPE_T_SEGMENT:
            continue
        sx, sy = pcbnew.ToMM(d.GetStart().x), pcbnew.ToMM(d.GetStart().y)
        ex, ey = pcbnew.ToMM(d.GetEnd().x), pcbnew.ToMM(d.GetEnd().y)
        if abs(sx - x) < 0.08 and abs(ex - x) < 0.08:
            a, b = sorted((sy, ey))
            if b > lo - 0.2 and a < hi + 0.2:
                out.append((d, round(a, 4), round(b, 4)))
    return out


def vertical_edge_ranges(pcb: pcbnew.BOARD, x: float) -> list[tuple[float, float]]:
    return sorted((a, b) for _d, a, b in edge_segments_vertical(pcb, x, -1e6, 1e6))


def cut_vertical_edge(pcb: pcbnew.BOARD, x: float, centre: float, hw: float) -> bool:
    for d, a, b in edge_segments_vertical(pcb, x, centre - hw, centre + hw):
        if a <= centre - hw - 0.3 and b >= centre + hw + 0.3:
            pcb.Delete(d)
            add_edge_line(pcb, x, a, x, centre - hw)
            add_edge_line(pcb, x, centre + hw, x, b)
            return True
    return False


def add_tab_keepout_vertical(pcb: pcbnew.BOARD, x: float, c: float) -> None:
    zone = pcbnew.ZONE(pcb)
    zone.SetIsRuleArea(True)
    zone.SetDoNotAllowTracks(False)
    zone.SetDoNotAllowVias(False)
    zone.SetDoNotAllowPads(False)
    zone.SetDoNotAllowFootprints(False)
    zone.SetDoNotAllowZoneFills(True)
    layer_set = pcbnew.LSET()
    for layer in pcb.GetEnabledLayers().CuStack():
        layer_set.AddLayer(layer)
    zone.SetLayerSet(layer_set)
    outline = zone.Outline()
    outline.NewOutline()
    half_y = TAB_H / 2 + 0.25
    half_x = 0.85
    for px, py in ((x - half_x, c - half_y), (x + half_x, c - half_y),
                   (x + half_x, c + half_y), (x - half_x, c + half_y)):
        outline.Append(pcbnew.FromMM(px), pcbnew.FromMM(py))
    pcb.Add(zone)


def bridge_vertical(pcb: pcbnew.BOARD, c: float, xa: float, xb: float,
                    mb: list[tuple[float, float]], hole_edges: tuple[float, ...]) -> None:
    hw = TAB_H / 2
    if not (cut_vertical_edge(pcb, xa, c, hw) and cut_vertical_edge(pcb, xb, c, hw)):
        raise RuntimeError(f"vertical tab at y={c:.2f} does not land on both edges ({xa:.2f}, {xb:.2f})")
    add_edge_line(pcb, xa, c - hw, xb, c - hw)
    add_edge_line(pcb, xa, c + hw, xb, c + hw)
    for x in hole_edges:
        for d in HOLE_Y_OFFS:
            mb.append((x, c + d))
        add_tab_keepout_vertical(pcb, x, c)


def clear_of_parts_h(boxes, y: float, c: float, hw: float, margin: float = 1.3) -> bool:
    best = 1e9
    for bx0, by0, bx1, by1 in boxes:
        mx0, mx1 = c - hw, c + hw
        my0 = my1 = y
        dx = max(bx0 - mx1, mx0 - bx1, 0.0)
        dy = max(by0 - my1, my0 - by1, 0.0)
        best = min(best, (dx * dx + dy * dy) ** 0.5)
    return best >= margin


def pick_tab_centres_h(parts, copper, edges_y: tuple[float, ...], lo: float, hi: float) -> list[float]:
    length = hi - lo
    count = 2 if length < 60.0 else 3
    hw = TAB_H / 2
    a, b = lo + hw + 0.5, hi - hw - 0.5
    if b < a:
        return []
    step = 0.25
    cands = [round(a + i * step, 4) for i in range(int((b - a) / step) + 1)]
    ok = []
    for c in cands:
        holes = [(c + d, y) for y in edges_y for d in HOLE_Y_OFFS]
        if clear_of_part_courtyards(parts, holes) and clear_of_copper(copper, holes):
            ok.append(c)
    if not ok:
        return []
    fractions = {1: (0.5,), 2: (0.25, 0.75), 3: (0.2, 0.5, 0.8)}[count]
    picks = []
    for frac in fractions:
        target = lo + frac * length
        choices = [c for c in ok if all(abs(c - q) >= TAB_H + 0.5 for q in picks)]
        if not choices:
            break
        picks.append(min(choices, key=lambda c: (abs(c - target), c)))
    return sorted(picks)


def edge_segments_horizontal(pcb: pcbnew.BOARD, y: float, lo: float, hi: float) -> list:
    out = []
    for d in pcb.GetDrawings():
        if d.GetLayer() != pcbnew.Edge_Cuts or not isinstance(d, pcbnew.PCB_SHAPE) or d.GetShape() != pcbnew.SHAPE_T_SEGMENT:
            continue
        sx, sy = pcbnew.ToMM(d.GetStart().x), pcbnew.ToMM(d.GetStart().y)
        ex, ey = pcbnew.ToMM(d.GetEnd().x), pcbnew.ToMM(d.GetEnd().y)
        if abs(sy - y) < 0.08 and abs(ey - y) < 0.08:
            a, b = sorted((sx, ex))
            if b > lo - 0.2 and a < hi + 0.2:
                out.append((d, round(a, 4), round(b, 4)))
    return out


def horizontal_edge_ranges(pcb: pcbnew.BOARD, y: float) -> list[tuple[float, float]]:
    return sorted((a, b) for _d, a, b in edge_segments_horizontal(pcb, y, -1e6, 1e6))


def cut_horizontal_edge(pcb: pcbnew.BOARD, y: float, centre: float, hw: float) -> bool:
    for d, a, b in edge_segments_horizontal(pcb, y, centre - hw, centre + hw):
        if a <= centre - hw - 0.3 and b >= centre + hw + 0.3:
            pcb.Delete(d)
            add_edge_line(pcb, a, y, centre - hw, y)
            add_edge_line(pcb, centre + hw, y, b, y)
            return True
    return False


def add_tab_keepout_horizontal(pcb: pcbnew.BOARD, y: float, c: float) -> None:
    zone = pcbnew.ZONE(pcb)
    zone.SetIsRuleArea(True)
    zone.SetDoNotAllowTracks(False)
    zone.SetDoNotAllowVias(False)
    zone.SetDoNotAllowPads(False)
    zone.SetDoNotAllowFootprints(False)
    zone.SetDoNotAllowZoneFills(True)
    layer_set = pcbnew.LSET()
    for layer in pcb.GetEnabledLayers().CuStack():
        layer_set.AddLayer(layer)
    zone.SetLayerSet(layer_set)
    outline = zone.Outline()
    outline.NewOutline()
    half_x = TAB_H / 2 + 0.25
    half_y = 0.85
    for px, py in ((c - half_x, y - half_y), (c + half_x, y - half_y),
                   (c + half_x, y + half_y), (c - half_x, y + half_y)):
        outline.Append(pcbnew.FromMM(px), pcbnew.FromMM(py))
    pcb.Add(zone)


def bridge_horizontal(pcb: pcbnew.BOARD, c: float, ya: float, yb: float,
                      mb: list[tuple[float, float]], hole_edges: tuple[float, ...]) -> None:
    hw = TAB_H / 2
    if not (cut_horizontal_edge(pcb, ya, c, hw) and cut_horizontal_edge(pcb, yb, c, hw)):
        raise RuntimeError(f"horizontal tab at x={c:.2f} does not land on both edges ({ya:.2f}, {yb:.2f})")
    add_edge_line(pcb, c - hw, ya, c - hw, yb)
    add_edge_line(pcb, c + hw, ya, c + hw, yb)
    for y in hole_edges:
        for d in HOLE_Y_OFFS:
            mb.append((c + d, y))
        add_tab_keepout_horizontal(pcb, y, c)


def add_rail_rect(pcb: pcbnew.BOARD, x0: float, y0: float, x1: float, y1: float) -> None:
    add_edge_line(pcb, x0, y0, x1, y0)
    add_edge_line(pcb, x1, y0, x1, y1)
    add_edge_line(pcb, x1, y1, x0, y1)
    add_edge_line(pcb, x0, y1, x0, y0)


def add_npth(pcb: pcbnew.BOARD, ref: str, x: float, y: float, dia: float) -> None:
    fp = pcbnew.FOOTPRINT(pcb)
    fp.SetReference(ref)
    fp.SetValue("DNP")
    fp.Reference().SetVisible(False)
    fp.Value().SetVisible(False)
    fp.SetDNP(True)
    fp.SetExcludedFromBOM(True)
    fp.SetExcludedFromPosFiles(True)
    pad = pcbnew.PAD(fp)
    pad.SetNumber("1")
    pad.SetShape(pcbnew.PAD_SHAPE_CIRCLE)
    pad.SetAttribute(pcbnew.PAD_ATTRIB_NPTH)
    pad.SetSize(pcbnew.VECTOR2I_MM(dia, dia))
    pad.SetDrillSize(pcbnew.VECTOR2I_MM(dia, dia))
    pad.SetLayerSet(pad.UnplatedHoleMask())
    fp.Add(pad)
    fp.SetPosition(pcbnew.VECTOR2I_MM(x, y))
    pcb.Add(fp)


def add_fiducial(pcb: pcbnew.BOARD, ref: str, x: float, y: float, bottom: bool) -> None:
    fp = pcbnew.FOOTPRINT(pcb)
    fp.SetReference(ref)
    fp.SetValue("FIDUCIAL")
    fp.Reference().SetVisible(False)
    fp.Value().SetVisible(False)
    fp.SetDNP(True)
    fp.SetExcludedFromBOM(True)
    fp.SetExcludedFromPosFiles(True)
    pad = pcbnew.PAD(fp)
    pad.SetNumber("1")
    pad.SetShape(pcbnew.PAD_SHAPE_CIRCLE)
    pad.SetAttribute(pcbnew.PAD_ATTRIB_SMD)
    pad.SetSize(pcbnew.VECTOR2I_MM(1.0, 1.0))
    pad.SetLocalSolderMaskMargin(pcbnew.FromMM(0.5))
    layers = pcbnew.LSET()
    layers.AddLayer(pcbnew.B_Cu if bottom else pcbnew.F_Cu)
    layers.AddLayer(pcbnew.B_Mask if bottom else pcbnew.F_Mask)
    pad.SetLayerSet(layers)
    fp.Add(pad)
    fp.SetPosition(pcbnew.VECTOR2I_MM(x, y))
    pcb.Add(fp)


def assembled_sides(pcb: pcbnew.BOARD, board_checks: dict[str, list]) -> set[bool]:
    sides = set()
    for bname, checks in board_checks.items():
        for c in checks:
            if c.assembly != "jlc":
                continue
            fp = pcb.FindFootprintByReference(offset_ref(bname, c.ref))
            if fp is not None:
                sides.add(fp.IsFlipped())
    return sides or {False}


def strip_hand_fit_courtyards(pcb: pcbnew.BOARD, refs: set[str]) -> None:
    """Remove courtyard-only graphics from post-separation hand-fit parts in the panel copy."""
    for fp in pcb.GetFootprints():
        if fp.GetReference() not in refs:
            continue
        for item in list(fp.GraphicalItems()):
            if item.GetLayer() in (pcbnew.F_CrtYd, pcbnew.B_CrtYd):
                fp.Remove(item)
        fp.BuildCourtyardCaches()


def add_closed_frame_contour(pcb: pcbnew.BOARD, left_outer: float, left_inner: float,
                             right_inner: float, right_outer: float, top_outer: float,
                             top_inner: float, bottom_inner: float, bottom_outer: float,
                             endcap: float = 0.0) -> None:
    """Closed rectangular 5 mm frame, optionally with small end extensions on the crossbars."""
    if endcap:
        pts = [
            (left_outer - endcap, top_outer), (right_outer + endcap, top_outer),
            (right_outer + endcap, top_inner), (right_outer, top_inner),
            (right_outer, bottom_inner), (right_outer + endcap, bottom_inner),
            (right_outer + endcap, bottom_outer), (left_outer - endcap, bottom_outer),
            (left_outer - endcap, bottom_inner), (left_outer, bottom_inner),
            (left_outer, top_inner), (left_outer - endcap, top_inner),
        ]
        for i, (x0, y0) in enumerate(pts):
            x1, y1 = pts[(i + 1) % len(pts)]
            add_edge_line(pcb, x0, y0, x1, y1)
    else:
        add_edge_line(pcb, left_outer, top_outer, right_outer, top_outer)
        add_edge_line(pcb, right_outer, top_outer, right_outer, bottom_outer)
        add_edge_line(pcb, right_outer, bottom_outer, left_outer, bottom_outer)
        add_edge_line(pcb, left_outer, bottom_outer, left_outer, top_outer)
    add_edge_line(pcb, left_inner, top_inner, right_inner, top_inner)
    add_edge_line(pcb, right_inner, top_inner, right_inner, bottom_inner)
    add_edge_line(pcb, right_inner, bottom_inner, left_inner, bottom_inner)
    add_edge_line(pcb, left_inner, bottom_inner, left_inner, top_inner)


def add_panel_features(pcb: pcbnew.BOARD, x0: float, y0: float, x1: float, y1: float,
                       bottom_smt: bool) -> None:
    """Three non-symmetric fiducials per assembled side and four 2 mm tooling holes."""
    h = y1 - y0
    positions = [
        (x0 + 3.85, y0 + 0.22 * h),
        (x0 + 3.85, y0 + 0.78 * h),
        (x1 - 3.85, y0 + 0.50 * h),
    ]
    for side in sorted({False, bottom_smt}):
        suffix = "B" if side else "F"
        for i, (x, y) in enumerate(positions, 1):
            add_fiducial(pcb, f"FID_{suffix}{i}", x, y, side)
    for i, (x, y) in enumerate((
        (x0 + RAIL_W / 2, y0 + 5.0), (x1 - RAIL_W / 2, y0 + 5.0),
        (x0 + RAIL_W / 2, y1 - 5.0), (x1 - RAIL_W / 2, y1 - 5.0),
    ), 1):
        add_npth(pcb, f"TOOLING{i}", x, y, 2.0)


def build_panel(
    variant: str,
    boards: tuple[str, ...],
    root: Path,
    board_checks: dict[str, list],
) -> list[str]:
    panel_dir = root / "panel"
    shutil.rmtree(panel_dir, ignore_errors=True)
    panel_dir.mkdir(parents=True)

    # Pre-load all boards first so SWIG type descriptors stay clean
    loaded: dict[str, tuple[pcbnew.BOARD, float, float, float, float]] = {}
    panel_rotations = {}
    for bname in boards:
        bpath = REPO / "hardware/layout" / variant / bname / f"{bname}.kicad_pcb"
        brd = pcbnew.LoadBoard(str(bpath))
        if bname in panel_rotations:
            rotate_board_deg(brd, panel_rotations[bname])
        x0, y0, w, h = board_edge_bounds(brd)
        loaded[bname] = (brd, x0, y0, w, h)

    base_name = boards[0]
    base_path = REPO / "hardware/layout" / variant / base_name / f"{base_name}.kicad_pcb"
    for suffix in (".kicad_pro", ".kicad_dru"):
        shutil.copy(base_path.with_suffix(suffix), panel_dir / f"panel{suffix}")

    panel, x0_0, y0_0, w0, h0 = loaded[base_name]
    placements: list[tuple[str, float, float, float, float, float, float]] = [
        (base_name, 0.0, 0.0, x0_0, y0_0, w0, h0)
    ]
    cur_right = x0_0 + w0

    combined_parts: list[dict] = []
    for p in json.loads((REPO / "hardware/build" / variant / base_name / "parts.json").read_text()):
        cp = dict(p)
        cp["ref"] = offset_ref(base_name, p["ref"])
        combined_parts.append(cp)

    for bname in boards[1:]:
        net_prefix = f"{bname.upper()}_"
        src, bx0, by0, bw, bh = loaded[bname]

        target_x0 = round(cur_right + SLOT_W, 4)
        # Align bottom edges; the UI board has no compliant second edge, so avoid
        # adding unusable empty panel area.
        dx = round(target_x0 - bx0, 4)
        dy = round((y0_0 + h0) - (by0 + bh), 4)
        target_y0 = round(by0 + dy, 4)
        vec = pcbnew.VECTOR2I_MM(dx, dy)

        # Register prefixed nets on panel
        net_map = {"": panel.FindNet("")}
        for net_name in src.GetNetInfo().NetsByName():
            sname = str(net_name)
            if not sname:
                continue
            pname = f"{net_prefix}{sname}"
            existing = panel.FindNet(pname)
            if not existing:
                ni = pcbnew.NETINFO_ITEM(panel, pname)
                panel.Add(ni)
                existing = panel.FindNet(pname)
            net_map[sname] = existing

        # Transfer footprints
        for fp in list(src.GetFootprints()):
            src.Remove(fp)
            fp.SetReference(offset_ref(bname, fp.GetReference()))
            for pad in fp.Pads():
                orig_net = pad.GetNetname()
                if net_map.get(orig_net):
                    pad.SetNet(net_map[orig_net])
            fp.Move(vec)
            panel.Add(fp)

        # Transfer tracks and vias
        for trk in list(src.GetTracks()):
            src.Remove(trk)
            orig_net = trk.GetNetname()
            if net_map.get(orig_net):
                trk.SetNet(net_map[orig_net])
            trk.Move(vec)
            panel.Add(trk)

        # Transfer copper zones
        for zone in list(src.Zones()):
            src.Remove(zone)
            orig_net = zone.GetNetname()
            if net_map.get(orig_net):
                zone.SetNet(net_map[orig_net])
            zone.Move(vec)
            panel.Add(zone)

        # Transfer all drawings (Edge.Cuts + silkscreen) shifted by vec
        for drw in list(src.GetDrawings()):
            src.Remove(drw)
            drw.Move(vec)
            panel.Add(drw)

        placements.append((bname, dx, dy, target_x0, target_y0, bw, bh))
        cur_right = target_x0 + bw

        for p in json.loads((REPO / "hardware/build" / variant / bname / "parts.json").read_text()):
            cp = dict(p)
            cp["ref"] = offset_ref(bname, p["ref"])
            combined_parts.append(cp)

    # A closed rectangular 5 mm breakaway frame. Every board-to-frame slot is exactly
    # 2.0 mm. If the row is narrower than the 70 mm panel minimum, only the top and
    # bottom crossbars receive small end extensions; the vertical rails remain 5 mm wide.
    mb_coords: list[tuple[float, float]] = []
    min_x = min(p[3] for p in placements)
    max_x = max(p[3] + p[5] for p in placements)
    min_y = min(p[4] for p in placements)
    max_y = max(p[4] + p[6] for p in placements)

    content_w = max_x - min_x
    left_inner = min_x - SLOT_W
    left_outer = left_inner - RAIL_W
    right_inner = max_x + SLOT_W
    right_outer = right_inner + RAIL_W
    top_inner = min_y - SLOT_W
    top_outer = top_inner - RAIL_W
    bottom_inner = max_y + SLOT_W
    bottom_outer = bottom_inner + RAIL_W
    endcap = max(0.0, MIN_PANEL - (content_w + 2 * (SLOT_W + RAIL_W))) / 2
    if endcap:
        endcap = max(1.0, endcap)
    add_closed_frame_contour(panel, left_outer, left_inner, right_inner, right_outer,
                             top_outer, top_inner, bottom_inner, bottom_outer, endcap)

    hand_refs = {
        offset_ref(bname, part["ref"])
        for bname in boards
        for part in json.loads((REPO / "hardware/build" / variant / bname / "parts.json").read_text())
        if part.get("assembly") == "hand"
    }
    parts = part_boxes(panel, hand_refs)
    copper = copper_boxes(panel)
    tab_counts = {p[0]: 0 for p in placements}
    tab_sides = {p[0]: set() for p in placements}
    tab_points = {p[0]: [] for p in placements}

    # Side-rail tabs on the outer vertical board edges. A rail edge segment is already part
    # of the closed U contour; bridge_vertical opens only the tab mouths.
    first = placements[0]
    last = placements[-1]
    outer_tabs = [
        (first[0], left_inner, first[3], first[4], first[4] + first[6], (first[3],)),
        (last[0], right_inner, last[3] + last[5], last[4], last[4] + last[6], (last[3] + last[5],)),
    ]
    for bname, rail_x, board_x, lo, hi, hole_edges in outer_tabs:
        ranges = [(a, b) for a, b in vertical_edge_ranges(panel, board_x)
                  if b > lo + TAB_H + 1.0 and a < hi - TAB_H - 1.0]
        if ranges:
            lo2, hi2 = max(ranges, key=lambda r: r[1] - r[0])
            centres = pick_tab_centres(parts, copper, hole_edges, lo2, hi2)
            for tc in centres:
                bridge_vertical(panel, tc, rail_x, board_x, mb_coords, hole_edges)
                tab_counts[bname] += 1
                tab_sides[bname].add("left" if rail_x < board_x else "right")
                tab_points[bname].append((board_x, tc))

    # Top and bottom crossbar tabs on every board edge forming those extremes.
    for side, extreme_y, frame_y in (("top", min_y, top_inner), ("bottom", max_y, bottom_inner)):
        for bname, _dx, _dy, bx0, by0, bw, bh in placements:
            edge_y = by0 if side == "top" else by0 + bh
            if abs(edge_y - extreme_y) > 0.08:
                continue
            ranges = [(max(a, bx0), min(b, bx0 + bw)) for a, b in horizontal_edge_ranges(panel, edge_y)]
            ranges = [(a, b) for a, b in ranges if b - a > TAB_H + 1.0]
            for lo, hi in ranges:
                centres = pick_tab_centres_h(parts, copper, (edge_y,), lo, hi)
                for tc in centres:
                    bridge_horizontal(panel, tc, frame_y, edge_y, mb_coords, (edge_y,))
                    tab_counts[bname] += 1
                    tab_sides[bname].add(side)
                    tab_points[bname].append((tc, edge_y))

    # Keep any compliant board-to-board tab as additional support, but do not require one:
    # every board should already have a rigid load path into the closed frame where geometry allows it.
    for i in range(len(placements) - 1):
        _, _, _, lx0, ly0, lw, lh = placements[i]
        _, _, _, rx0, ry0, _rw, rh = placements[i + 1]
        lx1 = round(lx0 + lw, 4)
        ov_y0 = max(ly0, ry0)
        ov_y1 = min(round(ly0 + lh, 4), round(ry0 + rh, 4))
        centres = pick_tab_centres(parts, copper, (lx1, rx0), ov_y0, ov_y1)
        for tc in centres[:2]:
            bridge_vertical(panel, tc, lx1, rx0, mb_coords, (lx1, rx0))
            tab_counts[placements[i][0]] += 1
            tab_counts[placements[i + 1][0]] += 1
            tab_sides[placements[i][0]].add("right")
            tab_sides[placements[i + 1][0]].add("left")
            tab_points[placements[i][0]].append((lx1, tc))
            tab_points[placements[i + 1][0]].append((rx0, tc))

    under_supported = sorted(n for n, count in tab_counts.items() if count < 2)
    if under_supported:
        raise RuntimeError(f"boards with fewer than two frame mouse-bite tabs: {under_supported} ({tab_counts})")
    one_sided = sorted(n for n, sides in tab_sides.items() if len(sides) < 2)
    if one_sided:
        print(f"WARNING: boards supported on only one side: {one_sided} ({tab_sides})")

    strip_hand_fit_courtyards(panel, hand_refs)
    add_mouse_bite_holes(panel, mb_coords)
    add_panel_features(panel, left_outer, top_outer, right_outer, bottom_outer,
                       True in assembled_sides(panel, board_checks))
    pcbnew.ZONE_FILLER(panel).Fill(panel.Zones())

    panel_pcb_path = panel_dir / "panel.kicad_pcb"
    pcbnew.SaveBoard(str(panel_pcb_path), panel)

    support = {}
    for bname, _dx, _dy, bx0, by0, bw, bh in placements:
        samples = []
        for x in (bx0, bx0 + bw / 2, bx0 + bw):
            for y in (by0, by0 + bh / 2, by0 + bh):
                samples.append((x, y))
        pts = tab_points[bname]
        def nearest(x, y):
            return min(((x - tx) ** 2 + (y - ty) ** 2) ** 0.5 for tx, ty in pts)
        farthest = max((nearest(x, y), x, y) for x, y in samples)
        cx = sum(x for x, _y in pts) / len(pts)
        cy = sum(y for _x, y in pts) / len(pts)
        bcx, bcy = bx0 + bw / 2, by0 + bh / 2
        support[bname] = {
            "tabs": tab_counts[bname],
            "sides": sorted(tab_sides[bname]),
            "max_point_to_tab_mm": round(farthest[0], 3),
            "farthest_point": [round(farthest[1], 3), round(farthest[2], 3)],
            "tab_centroid": [round(cx, 3), round(cy, 3)],
            "centroid_offset_mm": round(((cx - bcx) ** 2 + (cy - bcy) ** 2) ** 0.5, 3),
        }
    (panel_dir / "panel_support.json").write_text(json.dumps(support, indent=2))

    build_panel_dir = REPO / "hardware/build" / variant / "panel"
    build_panel_dir.mkdir(parents=True, exist_ok=True)
    (build_panel_dir / "parts.json").write_text(json.dumps(combined_parts, indent=2))

    # Run DRC on the combined panel (including mouse-bite NPTHs and breakaway tabs)
    drc_report = panel_dir / "drc.json"
    run("kicad-cli", "pcb", "drc", "--format", "json", "--output", str(drc_report), str(panel_pcb_path))
    drc = json.loads(drc_report.read_text())
    errors = [v for v in drc["violations"] if v["severity"] == "error"]
    unrouted = drc["unconnected_items"]
    problems = (
        [f"panel: {len(errors)} DRC errors: {[e['description'] for e in errors[:5]]}"] * bool(errors)
        + [f"panel: {len(unrouted)} unrouted"] * bool(unrouted)
    )
    if problems:
        return problems

    # Export panel_gerbers.zip
    copper = [pcbnew.LayerName(layer) for layer in panel.GetEnabledLayers().CuStack()]
    layers = copper + ["F.Mask", "B.Mask", "F.Paste", "B.Paste", "F.SilkS", "B.SilkS", "Edge.Cuts"]
    gtarget = panel_dir / "gerbers"
    gtarget.mkdir()
    run("kicad-cli", "pcb", "export", "gerbers", "--output", f"{gtarget}/",
        "--layers", ",".join(layers), "--no-protel-ext", str(panel_pcb_path))
    run("kicad-cli", "pcb", "export", "drill", "--output", f"{gtarget}/",
        "--format", "excellon", "--excellon-separate-th", str(panel_pcb_path))
    shutil.make_archive(str(panel_dir / "panel_gerbers"), "zip", gtarget)
    shutil.rmtree(gtarget)

    # Export top and bottom SVG renders of the breakaway panel
    renders_dir = panel_dir / "renders"
    renders_dir.mkdir(exist_ok=True)
    run("kicad-cli", "pcb", "export", "svg", "--output", str(renders_dir / "top.svg"),
        "--layers", "F.Cu,F.Mask,F.SilkS,Edge.Cuts", "--page-size-mode", "2", str(panel_pcb_path))
    run("kicad-cli", "pcb", "export", "svg", "--output", str(renders_dir / "bottom.svg"),
        "--layers", "B.Cu,B.Mask,B.SilkS,Edge.Cuts", "--mirror", "--page-size-mode", "2", str(panel_pcb_path))

    # Write consolidated panel_bom_jlc.csv, panel_cpl_jlc.csv, panel_assembly_check.csv, panel_hand_fit.csv
    by_ref = {p["ref"]: p for p in combined_parts}
    groups: dict[tuple[str, str, str], list[str]] = {}
    for p in by_ref.values():
        if p["assembly"] == "jlc":
            key = (p["value"], p["footprint"].split(":")[1], p["lcsc"])
            groups.setdefault(key, []).append(p["ref"])
    with open(panel_dir / "panel_bom_jlc.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["Comment", "Designator", "Footprint", "LCSC Part #"])
        for (value, footprint, lcsc), refs in sorted(groups.items()):
            w.writerow([value, ",".join(sorted(refs)), footprint, lcsc])

    cpl_rows = []
    check_rows = []
    for bname, dx, dy, _, _, _, _ in placements:
        for c in board_checks.get(bname, []):
            if c.assembly != "jlc":
                continue
            pref = offset_ref(bname, c.ref)
            fp = panel.FindFootprintByReference(pref)
            layer = "Bottom" if fp.IsFlipped() else "Top"
            kicad_rot = round(fp.GetOrientationDegrees()) % 360
            px = c.placement.x + dx
            py = c.placement.y - dy
            cpl_rows.append([pref, f"{px:.3f}mm", f"{py:.3f}mm", layer, c.placement.rotation])
            check_rows.append([
                pref, c.lcsc, by_ref[pref]["mpn"], c.jlc_footprint, layer,
                kicad_rot, c.placement.rotation, c.stock, c.library, "lands pin for pin",
            ])

    with open(panel_dir / "panel_cpl_jlc.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["Designator", "Mid X", "Mid Y", "Layer", "Rotation"])
        w.writerows(cpl_rows)

    with open(panel_dir / "panel_assembly_check.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["Designator", "LCSC", "Manufacturer part", "JLCPCB footprint", "Layer",
                    "KiCad rotation", "JLCPCB rotation", "Stock", "Library", "Result"])
        w.writerows(check_rows)

    with open(panel_dir / "panel_hand_fit.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["Designator", "Value", "Manufacturer part", "Notes"])
        for p in sorted(by_ref.values(), key=lambda item: item["ref"]):
            if p["assembly"] == "hand":
                w.writerow([p["ref"], p["value"], p["mpn"], p["source"]])

    pbb = panel.GetBoardEdgesBoundingBox()
    pw_mm = pcbnew.ToMM(pbb.GetWidth())
    ph_mm = pcbnew.ToMM(pbb.GetHeight())
    print(f"panel ({'+'.join(boards)}): released {pw_mm:.1f}x{ph_mm:.1f}mm breakaway mouse-bite panel "
          f"(0 DRC errors, {len(groups)} consolidated BOM lines, {len(cpl_rows)} SMT placements)")
    return []
