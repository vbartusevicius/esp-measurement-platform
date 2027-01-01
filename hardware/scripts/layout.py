"""Persistent board layout (KiCad 10 pcbnew, `eda` container).

    python3 hardware/scripts/layout.py <board> sync
    python3 hardware/scripts/layout.py <board> autoplace
    python3 hardware/scripts/layout.py <board> place <ref-or-block> ...
    python3 hardware/scripts/layout.py <board> route [time-limit-seconds]
    python3 hardware/scripts/layout.py <board> tidy-silk
    python3 hardware/scripts/layout.py <board> components

The stored layout is hardware/layout/<variant>/<board>/<board>.kicad_pcb.
`sync` rebuilds the footprints from the current netlist and carries over
every stored footprint position, track and via by reference/net name, so
circuit changes never discard layout work (a fresh layout runs the two-stage
OR-Tools CP-SAT placer). The board frame (outline,
isolation slot, keep-outs, pours, rules) is always rebuilt from
layout_<board>.yaml. `autoplace` re-runs the deterministic two-stage CP-SAT
placer on all unlocked parts around the YAML's locked mechanical anchors.
`place` re-applies YAML coordinates for locked anchors or re-solves named
unlocked parts/blocks. `route` runs DRC on the unrouted board as a baseline,
exports a DSN (+3 um clearance margin), routes it with fastroute
(`--router.fanout.enabled=false`, deterministic; on a time limit it
keeps the best result so far) and imports the session; KiCad's DRC on the
imported board, against the baseline, is the pass/fail. hardware/tests/test_consistency.py proves a stored board still
matches the netlist.

YAML coordinates: footprint origin, mm, x right, y up, origin bottom-left.
"""

import itertools
import json
import math
import os
import re
import subprocess
import sys
from pathlib import Path

import kinet2pcb
import pcbnew
import yaml
from shapely.geometry import Point, Polygon
from shapely.ops import unary_union

REPO = Path("/work")
sys.path.insert(0, str(REPO / "hardware/scripts"))
sys.path.insert(0, str(REPO / "hardware/circuits"))
import placer
import smooth_tracks
from product_spec import load_spec

SPEC = load_spec()
VARIANT = SPEC["active_variant"]
LAYERS = {"F.Cu": pcbnew.F_Cu, "In1.Cu": pcbnew.In1_Cu,
          "In2.Cu": pcbnew.In2_Cu, "B.Cu": pcbnew.B_Cu}


MODELS_3D = {
    "Potentiometer_Bourns_TC33X_Vertical": ("Potentiometer_Bourns_TC33X.step", 0),
    "XIAO_ESP32C6_Header": ("XIAO_ESP32C6.step", 7.5),  # 5.0 mm socket + 2.5 mm header plastic
    "Converter_DCDC_RECOM_REM3_DIP24_CTRL": ("REM3_DIP24.step", 0),
    "TerminalBlock_MaiXu_MX126-5.0-02P_1x02_P5.00mm": ("TerminalBlock_MaiXu_MX126-5.0-02P.step", 0),
    "TerminalBlock_Kefa_KF142R-5.08-2P": ("TerminalBlock_Kefa_KF142R-5.08-2P.step", 0),
    "TerminalBlock_Kefa_KF142R-5.08-3P": ("TerminalBlock_Kefa_KF142R-5.08-3P.step", 0),
    "TerminalBlock_Kefa_KF142R-5.08-4P": ("TerminalBlock_Kefa_KF142R-5.08-4P.step", 0),
    "TerminalBlock_Kefa_KF142R-5.08-5P": ("TerminalBlock_Kefa_KF142R-5.08-5P.step", 0),
    "TerminalBlock_Kefa_KF142R-5.08-6P": ("TerminalBlock_Kefa_KF142R-5.08-6P.step", 0),
    "TerminalBlock_Kefa_KF142R-5.08-7P": ("TerminalBlock_Kefa_KF142R-5.08-7P.step", 0),
    "TerminalBlock_WAGO_2086-1204_SMD": ("TerminalBlock_WAGO_2086-1204_SMD.step", 0),
    "TerminalBlock_WAGO_2086-1203_SMD": ("TerminalBlock_WAGO_2086-1203_SMD.step", 0),
    "TerminalBlock_WAGO_2086-1202_SMD": ("TerminalBlock_WAGO_2086-1202_SMD.step", 0),
    "TerminalBlock_Degson_DG127-5.08-03P": ("TerminalBlock_Degson_DG127-5.08-03P.step", 0),
    "TerminalBlock_Kefa_KF350-3.5-2P": ("TerminalBlock_Kefa_KF350-3.5-2P.step", 0),
    "TerminalBlock_Kefa_KF350-3.5-3P": ("TerminalBlock_Kefa_KF350-3.5-3P.step", 0),
    "TerminalBlock_LXW_LXW128V-3.50-4P": ("TerminalBlock_LXW_LXW128V-3.50-4P.step", 0),
    "TerminalBlock_WAGO_2059-303_SMD": ("TerminalBlock_WAGO_2059-303_SMD.step", 0),
    "Vishay_TCRT5000_Clips": ("Vishay_TCRT5000_Clips.step", 0),
    "Relay_DPDT_Omron_G6K-2F-Y": ("Relay_DPDT_Omron_G6K-2F-Y.step", 0),
    "Relay_DPDT_Omron_G6S-2F": ("Relay_DPDT_Omron_G6S-2F.step", 0),
    "Relay_DPDT_Omron_G6S-2F_2A": ("Relay_DPDT_Omron_G6S-2F.step", 0),
    "Relay_1A1B_Omron_G6B-2114P": ("Relay_1A1B_Omron_G6B-2114P.step", 0),
    "Relay_SPDT_Hongfa_HF41F_Flat": ("Relay_SPDT_Hongfa_HF41F_Flat.step", 0),
    "Fuse_1812_4532Metric": ("Fuse_1812_4532Metric.step", 0),
    "Phoenix_PST_1,0-2-5,75_R32_1x02_P5.75mm": ("Phoenix_PST_1,0-2-5,75_R32.step", 0),
    "CP_Radial_D10.0mm_P5.00mm_Horizontal_Bent": ("CP_Radial_D10.0mm_P5.00mm_Horizontal_Bent.step", 0),
    "LED_SK6805-EC15_1.5x1.5mm": ("LED_SK6805-EC15_1.5x1.5mm.step", 0),
    "LED_WS2812B-MINI-V6": ("LED_WS2812B-MINI-V6.step", 0),
    "FPC_Kinghelm_KH-FPC0.5-H1.2SMT-8P": ("FPC_Kinghelm_KH-FPC0.5-H1.2SMT-8P.step", 0),
    "FPC_XUNPU_FPC-05F-14PH20": ("FPC_XUNPU_FPC-05F-14PH20.step", 0),
}


def pos(x, y):
    return pcbnew.VECTOR2I(pcbnew.FromMM(x), pcbnew.FromMM(-y))


def edge_seg(board, x0, y0, x1, y1):
    seg = pcbnew.PCB_SHAPE(board, pcbnew.SHAPE_T_SEGMENT)
    seg.SetLayer(pcbnew.Edge_Cuts)
    seg.SetWidth(pcbnew.FromMM(0.05))
    seg.SetStart(pos(x0, y0))
    seg.SetEnd(pos(x1, y1))
    board.Add(seg)


def keepout_zone(board, x0, y0, x1, y1, layers):
    zone = pcbnew.ZONE(board)
    zone.SetIsRuleArea(True)
    zone.SetDoNotAllowTracks(True)
    zone.SetDoNotAllowVias(True)
    zone.SetDoNotAllowPads(False)
    zone.SetDoNotAllowFootprints(False)
    zone.SetDoNotAllowZoneFills(True)
    layer_set = pcbnew.LSET()
    for layer in layers:
        layer_set.AddLayer(layer)
    zone.SetLayerSet(layer_set)
    outline = zone.Outline()
    outline.NewOutline()
    for x, y in rect_points({"x0": x0, "y0": y0, "x1": x1, "y1": y1}):
        p = pos(x, y)
        outline.Append(p.x, p.y)
    board.Add(zone)


def dru_rules(domains, isolators, isolation, base):
    """Creepage rules between every pair of domains (6 mm unless the spec's
    isolation list says otherwise); pad pairs on one isolator are exempt
    because its package body is the barrier. Across a milled slot the creepage
    path is long, so the gap through air needs its own clearance rule."""
    minimum = {frozenset(i["between"]): i["creepage_min"] for i in isolation or []}
    power = {"SELV": "SELV-Power", "RELAY": "RELAY-Power", "SELV-KNX": "KNX-Power", "DALI": "DALI-Power", "SELV-AUX": "AUX-Power"}
    exempt = "".join(f" && !(A.Reference == '{r}' && B.Reference == '{r}')" for r in isolators)
    rules = [base]
    for i, a in enumerate(domains):
        for b in domains[i + 1:]:
            cond_a = f"(A.hasNetclass('{a}') || A.hasNetclass('{power[a]}'))"
            cond_b = f"(B.hasNetclass('{b}') || B.hasNetclass('{power[b]}'))"
            rules.append(f"(rule creepage_{a.lower()}_{b.lower()}\n"
                         f"  (constraint creepage (min {minimum.get(frozenset((a, b)), 6.0)}mm))\n"
                         f"  (condition \"{cond_a} && {cond_b}{exempt}\"))\n")
            if {a, b} == {"SELV", "RELAY"}:
                rules.append(f"(rule clearance_{a.lower()}_{b.lower()}\n"
                             f"  (constraint clearance (min {MAINS_CLEARANCE_MM}mm))\n"
                             f"  (condition \"{cond_a} && {cond_b}{exempt}\"))\n")
    return "".join(rules)


def model_offset(fp):
    """Footprint-local offset that centres a body model on the courtyard."""
    fp.BuildCourtyardCaches()
    box = fp.GetCourtyard(pcbnew.B_CrtYd if fp.IsFlipped() else pcbnew.F_CrtYd).BBox()
    wx = pcbnew.ToMM(box.GetCenter().x - fp.GetPosition().x)
    wy = pcbnew.ToMM(box.GetCenter().y - fp.GetPosition().y)
    theta = math.radians(fp.GetOrientation().AsDegrees())
    lx = wx * math.cos(theta) - wy * math.sin(theta)
    ly = wx * math.sin(theta) + wy * math.cos(theta)
    return (lx, ly) if fp.IsFlipped() else (lx, -ly)


def _stock_model_exists(filename: str) -> bool:
    base = Path("/usr/share/kicad/3dmodels")
    rel = filename
    for var in ("${KICAD10_3DMODEL_DIR}/", "${KICAD9_3DMODEL_DIR}/", "${KICAD8_3DMODEL_DIR}/"):
        if rel.startswith(var):
            rel = rel[len(var):]
            break
    else:
        return Path(rel).exists()
    p = base / rel
    return p.exists() or p.with_suffix(".step").exists() or p.with_suffix(".wrl").exists()


def add_3d_models(board):
    """Restore/keep stock KiCad 3D models (`${KICAD*_3DMODEL_DIR}`) that exist on
    disk and attach project custom STEP models (`hardware/circuits/lib/gateway_3d/`)
    where KiCad ships none."""
    fp_root = Path(os.environ.get("KICAD10_FOOTPRINT_DIR", "/usr/share/kicad/footprints"))
    for fp in board.Footprints():
        lib_name = str(fp.GetFPID().GetLibNickname())
        fpid = str(fp.GetFPID().GetLibItemName())
        model = MODELS_3D.get(fpid)
        models = fp.Models()
        for i in reversed(range(len(models))):
            fname = str(models[i].m_Filename)
            if "gateway_3d/" in fname or (
                fname.startswith("${") and (model is not None or not _stock_model_exists(fname))
            ):
                del models[i]
        if model:
            ox, oy = model_offset(fp)
            m = pcbnew.FP_3DMODEL()
            m.m_Filename = f"hardware/circuits/lib/gateway_3d/{model[0]}"
            m.m_Offset = pcbnew.VECTOR3D(ox, oy, model[1])
            fp.Add3DModel(m)
        elif len(fp.Models()) == 0:
            lib_dir = fp_root / f"{lib_name}.pretty"
            if lib_dir.is_dir():
                stock = pcbnew.FootprintLoad(str(lib_dir), fpid)
                if stock is not None:
                    for sm in stock.Models():
                        if _stock_model_exists(str(sm.m_Filename)):
                            copy = pcbnew.FP_3DMODEL()
                            copy.m_Filename = sm.m_Filename
                            copy.m_Offset = sm.m_Offset
                            copy.m_Scale = sm.m_Scale
                            copy.m_Rotation = sm.m_Rotation
                            fp.Add3DModel(copy)


def layout_dir(board):
    return REPO / "hardware/layout" / VARIANT / board


def build_dir(board):
    path = REPO / "hardware/build" / VARIANT / board
    path.mkdir(parents=True, exist_ok=True)
    return path


def load_plan(board):
    path = REPO / "hardware/circuits/variants" / VARIANT / f"layout_{board}.yaml"
    return yaml.safe_load(path.read_text())


def stored_board_path(board):
    return layout_dir(board) / f"{board}.kicad_pcb"


def fresh_board(board):
    out = build_dir(board) / f"{board}.fresh.kicad_pcb"
    kinet2pcb.kinet2pcb(str(build_dir(board) / f"{board}.net"), str(out),
                        [str(REPO / "hardware/circuits/lib")])
    return pcbnew.LoadBoard(str(out))


def set_side(fp, back):
    if fp.IsFlipped() != back:
        fp.Flip(fp.GetPosition(), pcbnew.FLIP_DIRECTION_TOP_BOTTOM)


def carry_over(target, stored):
    moved = 0
    for fp in target.Footprints():
        old = stored.FindFootprintByReference(fp.GetReference())
        if old is None:
            continue
        set_side(fp, old.IsFlipped())
        fp.SetOrientation(old.GetOrientation())
        fp.SetPosition(old.GetPosition())
        fp.SetLocked(old.IsLocked())
        fp.Reference().SetVisible(old.Reference().IsVisible())
        moved += 1
    copied = 0
    for item in stored.GetTracks():
        net = target.FindNet(item.GetNetname())
        if net is None or item.GetNetCode() == 0:
            continue
        if item.GetClass() == "PCB_VIA":
            new = pcbnew.PCB_VIA(target)
            new.SetPosition(item.GetPosition())
            new.SetViaType(pcbnew.VIATYPE_THROUGH)
            new.SetLayerPair(pcbnew.F_Cu, pcbnew.B_Cu)
            new.SetDrill(item.GetDrillValue())
            new.SetWidth(item.GetWidth(pcbnew.F_Cu))
        elif item.GetClass() == "PCB_ARC":
            new = pcbnew.PCB_ARC(target)
            new.SetStart(item.GetStart())
            new.SetMid(item.GetMid())
            new.SetEnd(item.GetEnd())
            new.SetWidth(item.GetWidth())
            new.SetLayer(item.GetLayer())
        else:
            new = pcbnew.PCB_TRACK(target)
            new.SetStart(item.GetStart())
            new.SetEnd(item.GetEnd())
            new.SetWidth(item.GetWidth())
            new.SetLayer(item.GetLayer())
        new.SetLocked(item.IsLocked())
        target.Add(new)
        new.SetNet(net)
        copied += 1
    return moved, copied


def place_parts(board, plan, names):
    parts = plan["parts"]
    refs = [r for r, p in parts.items() if r in names or p.get("block") in names]
    unknown = set(names) - set(refs) - {p.get("block") for p in parts.values()}
    if unknown:
        sys.exit(f"unknown refs/blocks: {sorted(unknown)}")
    for ref in refs:
        p = parts[ref]
        fp = board.FindFootprintByReference(ref)
        if fp is None:
            sys.exit(f"{ref} is in the layout plan but not in the netlist")
        set_side(fp, p.get("side") == "back")
        fp.SetOrientationDegrees(p.get("rot", 0))
        fp.SetPosition(pos(p["x"], p["y"]))
        fp.SetLocked(bool(p.get("locked", False)))
    return refs


def rect_points(r):
    return [(r["x0"], r["y0"]), (r["x1"], r["y0"]), (r["x1"], r["y1"]), (r["x0"], r["y1"])]


def add_pour(board, net, layer, region, priority=0):
    zone = pcbnew.ZONE(board)
    zone.SetLayer(LAYERS[layer])
    outline = zone.Outline()
    outline.NewOutline()
    pts = [tuple(p) for p in region] if isinstance(region, list) else rect_points(region)
    for x, y in pts:
        p = pos(x, y)
        outline.Append(p.x, p.y)
    zone.SetNet(board.FindNet(net))
    zone.SetAssignedPriority(priority)
    zone.SetPadConnection(pcbnew.ZONE_CONNECTION_FULL)
    zone.SetLocalClearance(pcbnew.FromMM(0.2))
    zone.SetMinThickness(pcbnew.FromMM(0.2))
    zone.SetIslandRemovalMode(pcbnew.ISLAND_REMOVAL_MODE_ALWAYS)
    board.Add(zone)


def silk_rect(board, x0, y0, x1, y1):
    corners = rect_points({"x0": x0, "y0": y0, "x1": x1, "y1": y1})
    for a, b in zip(corners, corners[1:] + corners[:1]):
        seg = pcbnew.PCB_SHAPE(board, pcbnew.SHAPE_T_SEGMENT)
        seg.SetLayer(pcbnew.F_SilkS)
        seg.SetWidth(pcbnew.FromMM(0.12))
        seg.SetStart(pos(*a))
        seg.SetEnd(pos(*b))
        board.Add(seg)


def clear_frame(board):
    for item in list(board.GetDrawings()):
        if item.GetLayer() in (pcbnew.Edge_Cuts, pcbnew.F_SilkS):
            board.Remove(item)
    for zone in zones(board):
        board.RemoveNative(zone)


def zones(board):
    return [board.GetArea(i) for i in range(board.GetAreaCount())]


def apply_frame(board, plan):
    clear_frame(board)
    frame = plan["frame"]
    w, h = frame["size"]["x"], frame["size"]["y"]
    board.SetCopperLayerCount(frame["copper_layers"])
    settings = board.GetDesignSettings()
    settings.SetBoardThickness(pcbnew.FromMM(frame["thickness"]))
    settings.m_MinThroughDrill = pcbnew.FromMM(frame["min_drill"])
    settings.m_TrackMinWidth = pcbnew.FromMM(frame["min_track"])
    settings.m_CopperEdgeClearance = pcbnew.FromMM(frame["edge_clearance"])
    corners = [tuple(p) for p in frame["outline"]] if "outline" in frame else \
        rect_points({"x0": 0, "y0": 0, "x1": w, "y1": h})
    for a, b in zip(corners, corners[1:] + corners[:1]):
        edge_seg(board, *a, *b)
    for slot in frame.get("slots", []):
        corners = rect_points(slot)
        for a, b in zip(corners, corners[1:] + corners[:1]):
            edge_seg(board, *a, *b)
    for r in plan.get("oled_module", {}).values():
        silk_rect(board, r["x"], r["y"], r["x"] + r["w"], r["y"] + r["h"])
    for layer in frame.get("plane_layers", []):
        board.SetLayerType(LAYERS[layer], pcbnew.LT_POWER)
    all_copper = [LAYERS[n] for n in LAYERS if board.IsLayerEnabled(LAYERS[n])]
    for k in frame.get("copper_keepout", []):
        keepout_zone(board, k["x0"], k["y0"], k["x1"], k["y1"], all_copper)
    for z in frame.get("pours", []):
        for layer in z["layers"]:
            add_pour(board, z["net"], layer, z["region"], z.get("priority", 0))
    case = plan.get("case", {})
    for kind, layer, half in (("legs", pcbnew.B_Cu, 2.5), ("pegs", pcbnew.F_Cu, 1.5),
                              ("standoffs", pcbnew.F_Cu, 1.5)):
        for p in case.get(kind, []):
            case_contact_keepout(board, p["x"], p["y"], half, layer)


def case_contact_keepout(board, x, y, half, layer):
    """Rule area where a case leg, peg or standoff touches the board: no parts."""
    zone = pcbnew.ZONE(board)
    zone.SetIsRuleArea(True)
    zone.SetDoNotAllowFootprints(True)
    zone.SetDoNotAllowTracks(False)
    zone.SetDoNotAllowVias(False)
    zone.SetDoNotAllowPads(True)
    zone.SetDoNotAllowZoneFills(False)
    zone.SetLayer(layer)
    outline = zone.Outline()
    outline.NewOutline()
    for px, py in rect_points({"x0": x - half, "y0": y - half, "x1": x + half, "y1": y + half}):
        p = pos(px, py)
        outline.Append(p.x, p.y)
    board.Add(zone)


def fill_zones(board):
    board.BuildConnectivity()
    pcbnew.ZONE_FILLER(board).Fill(board.Zones())


# Power classes route at 0.3 mm; Freerouting necks them to 0.225 mm between
# pads, still about 0.8 A on 1 oz outer copper against a 350 mA worst case.
DRU_4LAYER = """\
(version 1)
(rule jlcpcb_minimum
  (constraint track_width (min 0.12mm))
  (constraint clearance (min 0.2mm))
  (constraint hole_size (min 0.2mm)))
(rule power_track_width
  (constraint track_width (min 0.22mm))
  (condition "A.hasNetclass('SELV-Power') || A.hasNetclass('KNX-Power') || A.hasNetclass('DALI-Power') || A.hasNetclass('AUX-Power')"))
(rule relay_230vac_track_width_and_spacing
  (constraint track_width (min 0.75mm))
  (constraint clearance (min 2.5mm))
  (condition "A.hasNetclass('RELAY-Power')"))
"""
MAINS_CLEARANCE_MM = 5.5  # reinforced, 230 V, overvoltage category III, IEC 60664-1
RELAY_CLEARANCE_MM = 2.5  # 250 VAC functional, IEC 60664-1 PD2 material group IIIb creepage


def neck_down_rule(refs):
    """Power tracks may neck to 0.15 mm, others to 0.1 mm (JLC 4-layer minimum
    0.09 mm) where they enter fine-pitch pads."""
    if not refs:
        return ""
    courtyards = " || ".join(f"A.intersectsCourtyard('{r}')" for r in refs)
    return ("(rule power_neck_down_at_fine_pitch_pins\n"
            "  (constraint track_width (min 0.15mm))\n"
            f"  (condition \"(A.hasNetclass('SELV-Power') || A.hasNetclass('KNX-Power') || A.hasNetclass('DALI-Power') || A.hasNetclass('AUX-Power')) && ({courtyards})\"))\n"
            "(rule neck_down_at_fine_pitch_pins\n"
            "  (constraint track_width (min 0.1mm))\n"
            f"  (condition \"{courtyards}\"))\n")

def raised_module_rule(refs):
    """Parts may sit under a module raised on sockets (the courtyard covers its
    pad field); pad clearances still apply."""
    if not refs:
        return ""
    either = " || ".join(f"A.Reference == '{r}' || B.Reference == '{r}'" for r in refs)
    return ("(rule parts_under_raised_modules\n"
            "  (constraint courtyard_clearance (min -100mm))\n"
            f"  (condition \"{either}\"))\n")


POWER_CLASS = {"SELV": "SELV-Power", "RELAY": "RELAY-Power", "SELV-KNX": "KNX-Power", "DALI": "DALI-Power", "SELV-AUX": "AUX-Power"}


def domain_at(regions, x, y):
    return next((d for d, areas in regions.items()
                 for r in (areas if isinstance(areas, list) else [areas])
                 if r["x0"] <= x <= r["x1"] and r["y0"] <= y <= r["y1"]), None)


def net_domains(board, regions):
    found = {}
    for fp in board.Footprints():
        for pad in fp.Pads():
            if not pad.GetNetname():
                continue
            p = pad.GetPosition()
            domain = domain_at(regions, pcbnew.ToMM(p.x), -pcbnew.ToMM(p.y))
            found.setdefault(pad.GetNetname(), set()).add(domain)
    return found


def net_classes(board, frame):
    classes = {}
    for net, domains in net_domains(board, frame["domain_regions"]).items():
        domains.discard(None)
        if len(domains) != 1:
            sys.exit(f"net {net} touches domains {sorted(domains) or 'none'}")
        domain = domains.pop()
        classes[net] = POWER_CLASS[domain] if net in frame["power_nets"] else domain
    return classes


def project_net_settings(classes):
    def netclass(name, priority, width, clearance=0.2, via_d=0.6, via_dr=0.3):
        return {"name": name, "priority": priority, "clearance": clearance, "track_width": width,
                "via_diameter": via_d, "via_drill": via_dr, "microvia_diameter": 0.3,
                "microvia_drill": 0.1, "diff_pair_gap": 0.25, "diff_pair_via_gap": 0.25,
                "diff_pair_width": 0.2, "wire_width": 6, "bus_width": 12, "line_style": 0,
                "pcb_color": "rgba(0,0,0,0)", "schematic_color": "rgba(0,0,0,0)"}
    defs = [netclass("Default", 2147483647, 0.2)]
    defs += [netclass(d, 2, 0.2) for d in POWER_CLASS]
    defs += [netclass(p, 1, 0.85, clearance=RELAY_CLEARANCE_MM, via_d=1.0, via_dr=0.5) if p == "RELAY-Power"
             else netclass(p, 1, 0.3) for p in POWER_CLASS.values()]
    patterns = [{"netclass": c, "pattern": n} for n, c in sorted(classes.items())]
    return defs, patterns


def write_rules(board, plan, board_name, pcb_path):
    frame = plan["frame"]
    dru = dru_rules(frame["domains"], sorted(frame.get("isolators", [])),
                    SPEC["boards"].get(board_name, {}).get("isolation"),
                    DRU_4LAYER + neck_down_rule(frame.get("fine_pitch_power_pads", []))
                    + raised_module_rule(frame.get("raised_modules", [])))
    pcb_path.with_suffix(".kicad_dru").write_text(dru)
    pro_path = pcb_path.with_suffix(".kicad_pro")
    project = json.loads(pro_path.read_text()) if pro_path.exists() else {}
    defs, patterns = project_net_settings(net_classes(board, frame))
    project.setdefault("net_settings", {}).update({"classes": defs, "netclass_patterns": patterns})
    pro_path.write_text(json.dumps(project, indent=2))


RAISED_BODIES = {"XIAO_ESP32C6_Header"}


def body_box(fp):
    """Courtyard box grown to the Fab outline (the datasheet body): the KF142R
    courtyards are symmetric and short, but the body runs 3.30 mm before pin 1
    and 4.32 mm after the last pin. For modules raised on sockets the
    courtyard is only the pad field, so the Fab outline is the body there."""
    fp.BuildCourtyardCaches()
    bb = fp.GetCourtyard(pcbnew.B_CrtYd if fp.IsFlipped() else pcbnew.F_CrtYd).BBox()
    fab = pcbnew.B_Fab if fp.IsFlipped() else pcbnew.F_Fab
    for item in fp.GraphicalItems():
        if item.GetLayer() == fab and item.Type() == pcbnew.PCB_SHAPE_T:
            bb.Merge(item.GetBoundingBox())
    return bb


def export_components(board, plan, out):
    heights = plan.get("heights", {})
    comps = []
    for fp in board.Footprints():
        bb = body_box(fp)
        p = fp.GetPosition()
        fpid = str(fp.GetFPID().GetLibItemName())
        comps.append({
            "ref": fp.GetReference(), "value": fp.GetValue(), "footprint": fpid,
            "x": round(pcbnew.ToMM(p.x), 3), "y": round(-pcbnew.ToMM(p.y), 3),
            "rot": fp.GetOrientation().AsDegrees(),
            "side": "back" if fp.IsFlipped() else "front",
            "height": heights.get(fp.GetReference(), heights.get("default", 2.0)),
            "pads": [[round(pcbnew.ToMM(pad.GetPosition().x), 3),
                      round(-pcbnew.ToMM(pad.GetPosition().y), 3), pad.GetNumber()]
                     for pad in fp.Pads()],
            "tht_pads": [[round(pcbnew.ToMM(pad.GetPosition().x), 3),
                          round(-pcbnew.ToMM(pad.GetPosition().y), 3)]
                         for pad in fp.Pads() if pad.GetDrillSizeX() > 0],
            "bbox": {"x0": round(pcbnew.ToMM(bb.GetLeft()), 3),
                     "x1": round(pcbnew.ToMM(bb.GetRight()), 3),
                     "y0": round(-pcbnew.ToMM(bb.GetBottom()), 3),
                     "y1": round(-pcbnew.ToMM(bb.GetTop()), 3)},
        })
    out.write_text(json.dumps(comps, indent=1))


def save(board, plan, board_name, hidden_refs=()):
    path = stored_board_path(board_name)
    path.parent.mkdir(parents=True, exist_ok=True)
    for fp in board.Footprints():
        ref = fp.Reference()
        ref.SetTextSize(pcbnew.VECTOR2I(pcbnew.FromMM(0.8), pcbnew.FromMM(0.8)))
        ref.SetTextThickness(pcbnew.FromMM(0.12))
        if fp.GetReference() in hidden_refs:
            ref.SetVisible(False)
    if plan["frame"].get("silk_inside"):
        place_references_inside(board, plan["frame"])
    seated = seat_track_ends(board)
    if seated:
        print(f"{board_name}: seated / removed {seated} track ends that only grazed their pad / via / track")
    add_3d_models(board)
    fill_zones(board)
    board.Save(str(path))
    write_rules(board, plan, board_name, path)
    export_components(board, plan, build_dir(board_name) / f"components_{board_name}.json")


def outline_polygon(frame):
    """Board outline in mm as pcbnew stores it (plan y up -> pcbnew y down)."""
    if "outline" in frame:
        return Polygon([(x, -y) for x, y in frame["outline"]])
    w, h = frame["size"]["x"], frame["size"]["y"]
    return Polygon([(0, 0), (w, 0), (w, -h), (0, -h)])


def mm_box(box, grow=0.0):
    return (pcbnew.ToMM(box.GetLeft()) - grow, pcbnew.ToMM(box.GetTop()) - grow,
            pcbnew.ToMM(box.GetRight()) + grow, pcbnew.ToMM(box.GetBottom()) + grow)


def boxes_overlap(a, b):
    return a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3]


def silk_edges(item, grow=0.1):
    """Outline artwork as thin boxes along its edges, so a reference can sit
    inside a large part's outline without counting as an overlap."""
    x0, y0, x1, y1 = mm_box(item.GetBoundingBox(), grow)
    if not isinstance(item, pcbnew.PCB_SHAPE) or item.GetShape() not in (pcbnew.SHAPE_T_RECT, pcbnew.SHAPE_T_POLY):
        return [(x0, y0, x1, y1)]
    w = 2 * grow + pcbnew.ToMM(item.GetWidth())
    return [(x0, y0, x1, y0 + w), (x0, y1 - w, x1, y1), (x0, y0, x0 + w, y1), (x1 - w, y0, x1, y1)]


def place_references_inside(board, frame):
    """Put every reference designator on the board, horizontal, next to (or for
    large parts on) its footprint, off all pads and other references on that
    side and off the footprints' outline artwork; hide it if no spot fits
    (frame "silk_inside": true)."""
    inside = outline_polygon(frame).buffer(-0.2)
    pads = {False: [], True: []}
    for item in board.GetDrawings():
        if item.GetLayer() in (pcbnew.F_SilkS, pcbnew.B_SilkS):
            pads[item.GetLayer() == pcbnew.B_SilkS].extend(silk_edges(item))
    for fp in board.Footprints():
        for pad in fp.Pads():
            for back in (False, True):
                if pad.IsOnLayer(pcbnew.B_Cu if back else pcbnew.F_Cu):
                    pads[back].append(mm_box(pad.GetBoundingBox(), 0.15))
        for item in fp.GraphicalItems():
            if item.GetLayer() in (pcbnew.F_SilkS, pcbnew.B_SilkS):
                pads[item.GetLayer() == pcbnew.B_SilkS].extend(silk_edges(item))
    taken = {False: [], True: []}

    def area(fp):
        x0, y0, x1, y1 = mm_box(fp.GetBoundingBox(False, False))
        return (x1 - x0) * (y1 - y0)

    for fp in sorted(board.Footprints(), key=area, reverse=True):
        ref = fp.Reference()
        ref.SetVisible(True)
        back = fp.IsFlipped()
        ref.SetTextAngle(pcbnew.EDA_ANGLE(0, pcbnew.DEGREES_T))
        x0, y0, x1, y1 = mm_box(fp.GetBoundingBox(False, False))
        cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
        tx0, ty0, tx1, ty1 = mm_box(ref.GetBoundingBox())
        dx, dy = (tx1 - tx0) / 2 + 0.2, (ty1 - ty0) / 2 + 0.2
        spots = [(cx, y0 - dy), (cx, y1 + dy), (x0 - dx, cy), (x1 + dx, cy), (cx, cy)]
        spots += [(x, y) for x in (x0 - dx, x1 + dx) for y in (y0 - dy, y1 + dy)]
        for x, y in spots:
            ref.SetPosition(pcbnew.VECTOR2I(pcbnew.FromMM(x), pcbnew.FromMM(y)))
            box = mm_box(ref.GetBoundingBox(), 0.05)
            fits = inside.contains(Polygon([(box[0], box[1]), (box[2], box[1]), (box[2], box[3]), (box[0], box[3])]))
            if fits and not any(boxes_overlap(box, other) for other in pads[back] + taken[back]):
                taken[back].append(box)
                break
        else:
            ref.SetVisible(False)


def current_board(board_name, plan):
    board = fresh_board(board_name)
    stored = stored_board_path(board_name)
    parts_json = build_dir(board_name) / "parts.json"
    if stored.exists():
        old = pcbnew.LoadBoard(str(stored))
        moved, copied = carry_over(board, old)
        new_refs = [fp.GetReference() for fp in board.Footprints()
                    if old.FindFootprintByReference(fp.GetReference()) is None]
        if new_refs:
            planned_anchors = [r for r in new_refs if r in plan.get("parts", {}) and "x" in plan["parts"][r]]
            if planned_anchors:
                place_parts(board, plan, planned_anchors)
            unlocked_new = set(new_refs) - set(planned_anchors)
            if unlocked_new:
                apply_frame(board, plan)
                placer.solve_board(board, plan, board_name, parts_json, only_refs=unlocked_new)
        print(f"{board_name}: kept {moved} footprint positions, {copied} tracks/vias, "
              f"placed new {new_refs or 'none'}")
    else:
        apply_frame(board, plan)
        placer.solve_board(board, plan, board_name, parts_json)
    apply_frame(board, plan)
    add_pad_ties(board, plan)
    add_pad_escapes(board, plan)
    add_gnd_vias(board, plan)
    return board


CLEARANCE = pcbnew.FromMM(0.2)


def tie_clears(fp, pad, anchor, start, end, width, clearance):
    """True if a straight tie keeps the clearance to every other-net pad of the
    footprint (corner pins of a QFN pass too close to the neighbouring row)."""
    layer = pcbnew.B_Cu if fp.IsFlipped() else pcbnew.F_Cu
    half = width // 2 + clearance
    x0, x1 = sorted((start.x, end.x))
    y0, y1 = sorted((start.y, end.y))
    for other in fp.Pads():
        if other.GetNetCode() == pad.GetNetCode() or not other.IsOnLayer(layer) or not other.GetNumber():
            continue
        box = other.GetBoundingBox()
        if box.GetLeft() < x1 + half and box.GetRight() > x0 - half and \
                box.GetTop() < y1 + half and box.GetBottom() > y0 - half:
            return False
    return True


def add_pad_ties(board, plan):
    """Join each pad that shares the net of an exposed pad straight into that pad,
    along the pin's own axis and at the pin's width (plan "pad_ties": {ref: pad}).
    Locked, so the router keeps them and never necks these joins down."""
    for ref, anchor_number in plan.get("pad_ties", {}).items():
        fp = board.FindFootprintByReference(ref)
        anchor = next(p for p in fp.Pads() if p.GetNumber() == str(anchor_number))
        box = anchor.GetBoundingBox()
        existing = {((t.GetStart().x, t.GetStart().y), (t.GetEnd().x, t.GetEnd().y)) for t in board.GetTracks()}
        for pad in fp.Pads():
            if pad is anchor or pad.GetNetCode() != anchor.GetNetCode():
                continue
            start = pad.GetPosition()
            end = pcbnew.VECTOR2I(min(max(start.x, box.GetLeft()), box.GetRight()),
                                  min(max(start.y, box.GetTop()), box.GetBottom()))
            width = min(pad.GetSize().x, pad.GetSize().y)
            if ((start.x, start.y), (end.x, end.y)) in existing or \
                    not tie_clears(fp, pad, anchor, start, end, width, CLEARANCE):
                continue
            tie = pcbnew.PCB_TRACK(board)
            tie.SetStart(start)
            tie.SetEnd(end)
            tie.SetWidth(width)
            tie.SetLayer(pcbnew.B_Cu if fp.IsFlipped() else pcbnew.F_Cu)
            board.Add(tie)
            tie.SetNet(anchor.GetNet())
            tie.SetLocked(True)


def stub_clears(board, pad, start, end, width, clearance, layer):
    """True if a straight stub keeps the clearance to every other-net copper pad."""
    half = width // 2 + clearance
    x0, x1 = sorted((start.x, end.x))
    y0, y1 = sorted((start.y, end.y))
    for fp in board.Footprints():
        for other in fp.Pads():
            if other.GetNetCode() == pad.GetNetCode() or not other.IsOnLayer(layer) or not other.GetNumber():
                continue
            box = other.GetBoundingBox()
            if box.GetLeft() < x1 + half and box.GetRight() > x0 - half and \
                    box.GetTop() < y1 + half and box.GetBottom() > y0 - half:
                return False
    return True


def add_pad_escapes(board, plan):
    """Fan each connected pin of a fine-pitch footprint out along its own axis, at
    pin width, a short way past the pin row (plan "pad_escapes": {ref: {length: mm,
    skip: [pins]}}),
    so the router joins a full-width stub instead of necking down between pins.
    Locked; pins already tied into an exposed pad and stubs that would come too
    close to other copper are skipped."""
    existing = {(t.GetStart().x, t.GetStart().y) for t in board.GetTracks()}
    for ref, escape in plan.get("pad_escapes", {}).items():
        length, skip = escape["length"], {str(n) for n in escape.get("skip", [])}
        fp = board.FindFootprintByReference(ref)
        centre = fp.GetPosition()
        for pad in fp.Pads():
            start = pad.GetPosition()
            if not pad.GetNetCode() or not pad.GetNumber() or pad.GetNumber() in skip or \
                    (start.x, start.y) in existing:
                continue
            box = pad.GetBoundingBox()
            if box.GetWidth() == box.GetHeight():
                continue
            reach = pcbnew.FromMM(length)
            if box.GetWidth() > box.GetHeight():
                edge = box.GetRight() if start.x > centre.x else box.GetLeft()
                end = pcbnew.VECTOR2I(edge + (reach if start.x > centre.x else -reach), start.y)
            else:
                edge = box.GetBottom() if start.y > centre.y else box.GetTop()
                end = pcbnew.VECTOR2I(start.x, edge + (reach if start.y > centre.y else -reach))
            width = min(box.GetWidth(), box.GetHeight())
            layer = pcbnew.B_Cu if fp.IsFlipped() else pcbnew.F_Cu
            if not stub_clears(board, pad, start, end, width, CLEARANCE, layer):
                continue
            stub = pcbnew.PCB_TRACK(board)
            stub.SetStart(start)
            stub.SetEnd(end)
            stub.SetWidth(width)
            stub.SetLayer(layer)
            board.Add(stub)
            stub.SetNet(pad.GetNet())
            stub.SetLocked(True)


def add_gnd_vias(board, plan):
    """Drop locked through-vias + short stubs beside SMD GND pads into the solid
    In1.Cu GND plane before DSN export, so high-dI/dt switching/decoupling/TVS
    grounds tie directly into In1.Cu instead of snaking across F.Cu."""
    frame = plan["frame"]
    if "In1.Cu" not in frame.get("plane_layers", []):
        return
    gnd_net = board.FindNet("GND")
    if gnd_net is None or gnd_net.GetNetCode() == 0:
        return
    gnd_code = gnd_net.GetNetCode()

    pour_polys = []
    for z in frame.get("pours", []):
        if z["net"] == "GND" and "In1.Cu" in z["layers"]:
            reg = z["region"]
            pts = [tuple(p) for p in reg] if isinstance(reg, list) else rect_points(reg)
            pour_polys.append(Polygon([(x, -y) for x, y in pts]))
    if not pour_polys:
        return
    safe = unary_union(pour_polys).buffer(-0.55).intersection(outline_polygon(frame).buffer(-0.6))
    for k in frame.get("slots", []) + frame.get("copper_keepout", []):
        safe = safe.difference(Polygon([(x, -y) for x, y in rect_points(k)]).buffer(0.65))
    # Keep vias outside fine-pitch FFC / OLED FPC connector courtyards so signal escapes stay open
    for ref in frame.get("fine_pitch_power_pads", []):
        if ref.startswith("J"):
            fp_j = board.FindFootprintByReference(ref)
            if fp_j is not None:
                x0, y0, x1, y1 = mm_box(body_box(fp_j), 0.7)
                safe = safe.difference(Polygon([(x0, y0), (x1, y0), (x1, y1), (x0, y1)]))
    if safe.is_empty:
        return

    all_pads = list(board.GetPads())
    ties = [
        (pcbnew.ToMM(p.GetPosition().x), pcbnew.ToMM(p.GetPosition().y))
        for p in all_pads if p.GetNetCode() == gnd_code and p.GetDrillSizeX() > 0
    ] + [
        (pcbnew.ToMM(v.GetPosition().x), pcbnew.ToMM(v.GetPosition().y))
        for v in board.GetTracks() if v.Type() == pcbnew.PCB_VIA_T and v.GetNetCode() == gnd_code
    ]

    via_dia = pcbnew.FromMM(0.60)
    via_drill = pcbnew.FromMM(0.30)
    via_r = via_dia // 2
    stub_w = pcbnew.FromMM(0.25)
    clr = pcbnew.FromMM(0.24)

    def ref_prio(fp):
        r = fp.GetReference()
        if r in ("U1", "U2", "D9", "D1", "D8", "J1"):
            return (0, r)
        if r.startswith("C"):
            return (1, r)
        return (2, r)

    candidates = []
    for fp in sorted(board.Footprints(), key=ref_prio):
        ref = fp.GetReference()
        for pad in fp.Pads():
            if pad.GetNetCode() == gnd_code and pad.GetDrillSizeX() == 0 and pad.GetNumber():
                candidates.append((fp, ref, pad))

    for fp, ref, pad in candidates:
        ppos = pad.GetPosition()
        px, py = pcbnew.ToMM(ppos.x), pcbnew.ToMM(ppos.y)
        is_hot = ref in ("U1", "U2", "D9", "D1", "D8", "J1") or ref.startswith("C")
        share_r = 1.9 if is_hot else 3.6
        if any(math.hypot(px - tx, py - ty) <= share_r for tx, ty in ties):
            continue

        fpos = fp.GetPosition()
        dx_f, dy_f = px - pcbnew.ToMM(fpos.x), py - pcbnew.ToMM(fpos.y)
        if abs(dx_f) >= abs(dy_f):
            ux, uy = (1.0 if dx_f >= 0 else -1.0), 0.0
        else:
            ux, uy = 0.0, (1.0 if dy_f >= 0 else -1.0)

        dirs = [(ux, uy), (-uy, ux), (uy, -ux), (-ux, -uy)]
        layer = pcbnew.B_Cu if fp.IsFlipped() else pcbnew.F_Cu
        existing_trks = list(board.GetTracks())

        placed = False
        for d_mm in (0.95, 1.20, 1.45):
            if placed:
                break
            for ox, oy in dirs:
                vx, vy = round(px + d_mm * ox, 3), round(py + d_mm * oy, 3)
                if not safe.contains(Point(vx, vy)):
                    continue
                v_pt = pcbnew.VECTOR2I(pcbnew.FromMM(vx), pcbnew.FromMM(vy))

                # Check via against all pads on every layer (through-via spans F.Cu..B.Cu)
                pad_clash = False
                for op in all_pads:
                    if not op.GetNumber() and op.GetDrillSizeX() == 0:
                        continue
                    if op.GetDrillSizeX() > 0:
                        min_cc = op.GetDrillSizeX() // 2 + via_drill // 2 + pcbnew.FromMM(0.28)
                        if math.hypot(v_pt.x - op.GetPosition().x, v_pt.y - op.GetPosition().y) < min_cc:
                            pad_clash = True
                            break
                    if op.GetNetCode() != gnd_code:
                        if op.HitTest(v_pt, via_r + clr):
                            pad_clash = True
                            break
                    else:
                        # Avoid via-in-pad on SMD GND pads (solder wicking)
                        if op.GetDrillSizeX() == 0 and op.HitTest(v_pt, via_drill // 2 + pcbnew.FromMM(0.08)):
                            pad_clash = True
                            break
                if pad_clash:
                    continue

                # Check via & stub against existing tracks and vias
                trk_clash = False
                sx0, sx1 = sorted((ppos.x, v_pt.x))
                sy0, sy1 = sorted((ppos.y, v_pt.y))
                for item in existing_trks:
                    if item.Type() == pcbnew.PCB_VIA_T:
                        vp = item.GetPosition()
                        min_d = via_r + item.GetWidth(pcbnew.F_Cu) // 2 + (clr if item.GetNetCode() != gnd_code else pcbnew.FromMM(0.1))
                        if math.hypot(v_pt.x - vp.x, v_pt.y - vp.y) < min_d:
                            trk_clash = True
                            break
                    else:
                        tbb = item.GetBoundingBox()
                        rad = via_r + item.GetWidth() // 2 + clr
                        if item.GetNetCode() != gnd_code:
                            if (tbb.GetLeft() - rad <= v_pt.x <= tbb.GetRight() + rad and
                                    tbb.GetTop() - rad <= v_pt.y <= tbb.GetBottom() + rad):
                                trk_clash = True
                                break
                            if item.GetLayer() == layer:
                                srad = stub_w // 2 + item.GetWidth() // 2 + clr
                                if (tbb.GetLeft() - srad <= sx1 and tbb.GetRight() + srad >= sx0 and
                                        tbb.GetTop() - srad <= sy1 and tbb.GetBottom() + srad >= sy0):
                                    trk_clash = True
                                    break
                if trk_clash:
                    continue

                if not stub_clears(board, pad, ppos, v_pt, stub_w, clr, layer):
                    continue

                via = pcbnew.PCB_VIA(board)
                via.SetPosition(v_pt)
                via.SetViaType(pcbnew.VIATYPE_THROUGH)
                via.SetLayerPair(pcbnew.F_Cu, pcbnew.B_Cu)
                via.SetWidth(via_dia)
                via.SetDrill(via_drill)
                via.SetLocked(True)
                board.Add(via)
                via.SetNet(gnd_net)

                stub = pcbnew.PCB_TRACK(board)
                stub.SetStart(ppos)
                stub.SetEnd(v_pt)
                stub.SetWidth(stub_w)
                stub.SetLayer(layer)
                stub.SetLocked(True)
                board.Add(stub)
                stub.SetNet(gnd_net)

                ties.append((vx, vy))
                placed = True
                break


def sync(board_name):
    plan = load_plan(board_name)
    save(current_board(board_name, plan), plan, board_name)
    print(f"{board_name}: saved {stored_board_path(board_name).relative_to(REPO)}")


def tidy_silk(board_name):
    plan = load_plan(board_name)
    path = stored_board_path(board_name)
    report = build_dir(board_name) / "silk_drc.json"
    subprocess.run(["kicad-cli", "pcb", "drc", "--format", "json", "--severity-all",
                    "--output", str(report), str(path)], capture_output=True, check=False)
    clashing = {item["description"].split("Reference field of ")[1].split()[0]
                for v in json.loads(report.read_text())["violations"]
                if v["type"] in ("silk_overlap", "silk_over_copper", "silk_edge_clearance")
                for item in v["items"] if item["description"].startswith("Reference field of ")}
    save(current_board(board_name, plan), plan, board_name, clashing)
    print(f"{board_name}: hid {len(clashing)} clashing references: {', '.join(sorted(clashing))}")


def export_dsn(board_name):
    """Pours are left out: Freerouting 2.5.0 treats any via or THT pin inside a
    plane polygon as connected through it, whatever its net, and then reports
    unfinished signal nets as routed."""
    plan = load_plan(board_name)
    board = current_board(board_name, plan)
    for zone in zones(board):
        if not zone.GetIsRuleArea():
            board.RemoveNative(zone)
    for track in list(board.GetTracks()):
        if not track.IsLocked():
            board.RemoveNative(track)
    routable = build_dir(board_name) / f"{board_name}.routable.kicad_pcb"
    board.Save(str(routable))
    write_rules(board, plan, board_name, routable)
    dsn = build_dir(board_name) / f"{board_name}.dsn"
    if not pcbnew.ExportSpecctraDSN(board, str(dsn)):
        sys.exit("DSN export failed")
    nets = sorted(str(n) for n in board.GetNetsByName() if str(n))
    project = json.loads(routable.with_suffix(".kicad_pro").read_text())
    text = with_net_classes(dsn.read_text(), nets, project["net_settings"])
    text = with_inset_boundary(without_plane_layers(text, plan["frame"]), plan["frame"])
    dsn.write_text(text)
    print(f"{board_name}: exported {dsn.relative_to(REPO)}")


def with_inset_boundary(dsn_text, frame):
    """Freerouting keeps only the track clearance to the outline; shrink the
    outline so routed copper also meets the edge clearance."""
    inset = (frame["edge_clearance"] - 0.2) * 1000

    def rewrite(match):
        nums = [float(n) for n in match.group(2).split()]
        shrunk = Polygon(list(zip(nums[::2], nums[1::2]))).buffer(-inset, join_style="mitre")
        points = list(shrunk.exterior.coords)
        return match.group(1) + "  ".join(f"{x:.0f} {y:.0f}" for x, y in points) + ")"

    return re.sub(r"(\(boundary\s+\(path pcb 0\s+)([-\d.\s]+)\)", rewrite, dsn_text, count=1)


def without_plane_layers(dsn_text, frame):
    """Hide plane layers from Freerouting: it otherwise routes tracks on them,
    and a keep-out there also blocks every through via."""
    for layer in map(re.escape, frame.get("plane_layers", [])):
        dsn_text = re.sub(rf"    \(layer {layer}\n.*?\n    \)\n", "", dsn_text,
                          count=1, flags=re.DOTALL)
        dsn_text = re.sub(rf"[ \t]*\(shape \(\w+ {layer} [^()]*\)\)\n", "", dsn_text)
        dsn_text = re.sub(rf'[ \t]*\(keepout "" \((?:polygon|circle) {layer} [^()]*\)\)\n', "", dsn_text)
    if any(layer in dsn_text for layer in frame.get("plane_layers", [])):
        sys.exit("plane layer still referenced in DSN")
    index = iter(range(100))
    return re.sub(r"\(index \d+\)", lambda _: f"(index {next(index)})", dsn_text)


DSN_CLEARANCE_MARGIN_UM = 3


def with_net_classes(dsn_text, nets, net_settings):
    """KiCad 10's DSN exporter puts every net into the default class; rebuild
    the class section from the project's net classes and assignments with a
    +3 um rounding margin above KiCad DRC minimums, keeping wire_smd at
    base_clearance + 3 um and smd_smd at 50 um on SELV classes so traces escape
    fine-pitch IC/FFC pads cleanly."""
    dsn_text = re.sub(
        r"(\(rule\s+\(width \d+\)\s+\(clearance )(\d+)(\))",
        lambda m: f"{m.group(1)}{int(m.group(2)) + DSN_CLEARANCE_MARGIN_UM}{m.group(3)}",
        dsn_text,
        count=1,
    )
    start = dsn_text.index("    (class ")
    end = dsn_text.index("  (wiring")
    via = dsn_text[start:end].split("(use_via ")[1].split(")")[0]
    assigned = {p["pattern"]: p["netclass"] for p in net_settings["netclass_patterns"]}
    classes = {c["name"]: c for c in net_settings["classes"]}
    base_um = round(classes["Default"]["clearance"] * 1000) + DSN_CLEARANCE_MARGIN_UM
    groups = {}
    for net in nets:
        groups.setdefault(assigned.get(net, "Default"), []).append(net)
    blocks = []
    for cls, members in sorted(groups.items()):
        width_um = round(classes[cls]["track_width"] * 1000)
        clr_um = round(classes[cls]["clearance"] * 1000) + DSN_CLEARANCE_MARGIN_UM
        if cls == "RELAY-Power":
            rule_body = f"        (width {width_um})\n        (clearance {clr_um})\n"
        else:
            rule_body = (
                f"        (width {width_um})\n"
                f"        (clearance {clr_um})\n"
                f"        (clearance {base_um} (type wire_smd))\n"
                f"        (clearance 50 (type smd_smd))\n"
            )
        blocks.append(f'    (class {cls} {" ".join(members)}\n      (circuit\n        (use_via {via})\n      )\n'
                      f'      (rule\n{rule_body}      )\n    )\n')
    return dsn_text[:start] + "".join(blocks) + "  )\n" + dsn_text[end:]


def unconnected(board):
    fill_zones(board)
    board.BuildConnectivity()
    return board.GetConnectivity().GetUnconnectedCount(False)


# Tracks taken off a board must outlive the process: once Python frees a
# removed PCB_TRACK, KiCad 10's SWIG layer is corrupted for the rest of the run.
_DETACHED = []


def through_vias(board):
    """The DSN hides the plane layers, so the router's session declares its via
    padstack on the signal layers only and KiCad imports a via spanning F.Cu to
    B.Cu as buried; make every such via a through via again. Giving fastroute
    0.1.14 the plane instead fails on main: as a power layer it leaves the
    relay's THT connections unrouted ("layers are disabled"), and as a signal
    layer under a wire_keepout it places no vias at all."""
    fixed = 0
    for via in board.GetTracks():
        if via.Type() == pcbnew.PCB_VIA_T and via.GetViaType() != pcbnew.VIATYPE_THROUGH \
                and via.TopLayer() == pcbnew.F_Cu and via.BottomLayer() == pcbnew.B_Cu:
            via.SetViaType(pcbnew.VIATYPE_THROUGH)
            fixed += 1
    return fixed


def widen_tracks(board_name, wanted):
    """Set the wanted widths (track uuid -> nm), put back each one that causes a new DRC error and return how many stay."""
    path = stored_board_path(board_name)

    def errors():
        return [v for v in drc(path, build_dir(board_name) / "widen_drc.json") if v["severity"] == "error"]

    known = {violation_key(v) for v in errors()}
    board = pcbnew.LoadBoard(str(path))
    old = {}
    for track in board.GetTracks():
        uuid = track.m_Uuid.AsString()
        if track.GetClass() == "PCB_TRACK" and track.GetWidth() < wanted.get(uuid, 0):
            old[uuid] = track.GetWidth()
            track.SetWidth(wanted[uuid])
    fill_zones(board)
    board.Save(str(path))
    while clashing := {i["uuid"] for v in errors() if violation_key(v) not in known for i in v["items"]} & old.keys():
        board = pcbnew.LoadBoard(str(path))
        for track in board.GetTracks():
            if track.m_Uuid.AsString() in clashing:
                track.SetWidth(old.pop(track.m_Uuid.AsString()))
        fill_zones(board)
        board.Save(str(path))
    return len(old)


def split_tracks(board, net, piece_mm=2.0):
    """Cut the net's tracks into short pieces, so that one tight spot does not keep a whole track narrow."""
    for track in [t for t in board.GetTracks() if t.GetClass() == "PCB_TRACK" and t.GetNetname() == net]:
        start, end = pcbnew.VECTOR2I(track.GetStart()), pcbnew.VECTOR2I(track.GetEnd())
        pieces = int(pcbnew.ToMM(track.GetLength()) // piece_mm) + 1
        points = [pcbnew.VECTOR2I(start.x + (end.x - start.x) * i // pieces, start.y + (end.y - start.y) * i // pieces)
                  for i in range(pieces)] + [end]
        track.SetEnd(points[1])
        for a, b in itertools.pairwise(points[1:]):
            piece = pcbnew.PCB_TRACK(board)
            piece.SetStart(a)
            piece.SetEnd(b)
            piece.SetWidth(track.GetWidth())
            piece.SetLayer(track.GetLayer())
            piece.SetNet(track.GetNet())
            board.Add(piece)


def widen_wide_nets(board_name):
    """Widen the tracks of the plan's `wide_nets` (net -> mm), which feed terminals, as far as the copper around them allows."""
    plan = load_plan(board_name)
    for net, width in plan["frame"].get("wide_nets", {}).items():
        board = pcbnew.LoadBoard(str(stored_board_path(board_name)))
        split_tracks(board, net)
        board.Save(str(stored_board_path(board_name)))
        for share in (1, 0.75, 0.5):
            tracks = [t for t in pcbnew.LoadBoard(str(stored_board_path(board_name))).GetTracks() if t.GetNetname() == net]
            kept = widen_tracks(board_name, {t.m_Uuid.AsString(): pcbnew.FromMM(width * share) for t in tracks})
            print(f"{board_name}: widened {kept} {net} tracks to {width * share:.2f} mm")
        if left := unconnected(pcbnew.LoadBoard(str(stored_board_path(board_name)))):
            print(f"{board_name}: {left} connections are not routed")
    board = pcbnew.LoadBoard(str(stored_board_path(board_name)))
    smooth_tracks.smooth_board(board, plan)  # joins the cut pieces again
    save(board, plan, board_name)


def import_ses(board_name):
    plan = load_plan(board_name)
    board = current_board(board_name, plan)
    ses = build_dir(board_name) / f"{board_name}.ses"
    if not pcbnew.ImportSpecctraSES(board, str(ses)):
        sys.exit("SES import failed")
    print(f"{board_name}: made {through_vias(board)} buried F.Cu-B.Cu vias through vias")
    stats = smooth_tracks.smooth_board(board, plan)
    print(f"{board_name}: smoothed {stats['chains_smoothed']} chains "
          f"({stats['segs_before']} -> {stats['segs_after']} segs, -{stats['len_saved_mm']:.2f} mm)")
    save(board, plan, board_name)
    widen_wide_nets(board_name)
    print(f"{board_name}: imported {ses.relative_to(REPO)}")


def smooth(board_name):
    """Run the DRC-safe octilinear track smoother on the stored board and verify
    0 DRC errors and 0 unrouted connections."""
    plan = load_plan(board_name)
    path = stored_board_path(board_name)
    board = pcbnew.LoadBoard(str(path))
    stats = smooth_tracks.smooth_board(board, plan)
    print(f"{board_name}: smoothed {stats['chains_smoothed']} chains "
          f"({stats['segs_before']} -> {stats['segs_after']} segs, -{stats['len_saved_mm']:.2f} mm)")
    save(board, plan, board_name)
    left = unconnected(pcbnew.LoadBoard(str(path)))
    after = drc(path, build_dir(board_name) / "drc_smoothed.json")
    errors = [v for v in after if v["severity"] == "error"]
    if left or errors:
        sys.exit(f"{board_name}: smooth DRC failed ({left} unrouted, {len(errors)} errors: {by_type(errors)})")


def seat_track_ends(board, passes=5):
    """A track end whose round cap only grazes its pad, via or another track (tracks carried over
    onto moved footprints by sync / place, or a router) is a hairline joint on the real board: extend it into the pad / via
    centre or onto the other track's centreline. An orphan tail (nothing of its net within two track
    widths of the free end) is removed unless that leaves a connection unrouted. Repeats until stable, since a removed tail can free another
    end. hardware/tests/test_track_joints.py checks the result. Returns the number of changes."""
    import math
    tol = pcbnew.FromMM(0.005)

    def nearest(p, t):
        a, b = t.GetStart(), t.GetEnd()
        dx, dy = b.x - a.x, b.y - a.y
        length2 = dx * dx + dy * dy
        u = 0.0 if length2 == 0 else max(0.0, min(1.0, ((p.x - a.x) * dx + (p.y - a.y) * dy) / length2))
        q = pcbnew.VECTOR2I(int(a.x + u * dx), int(a.y + u * dy))
        return q, math.hypot(p.x - q.x, p.y - q.y)

    def dist(p, q):
        return math.hypot(p.x - q.x, p.y - q.y)

    baseline = unconnected(board)
    needed = set()
    changes = 0
    for _ in range(passes):
        tracks = [t for t in board.GetTracks() if t.Type() == pcbnew.PCB_TRACE_T]
        vias = [v for v in board.GetTracks() if v.Type() == pcbnew.PCB_VIA_T]
        pads = list(board.GetPads())
        added, orphans = [], []
        for t in tracks:
            if t.GetLength() <= tol and t.m_Uuid.AsString() not in needed:
                orphans.append(t)
                continue
            for end in (t.GetStart(), t.GetEnd()):
                net, layer, w = t.GetNetCode(), t.GetLayer(), t.GetWidth()
                same = [o for o in tracks if o is not t and o.GetNetCode() == net and o.GetLayer() == layer]
                net_vias = [v for v in vias if v.GetNetCode() == net]
                mine = [p for p in pads if p.GetNetCode() == net and p.IsOnLayer(layer)]
                if (any(nearest(end, o)[1] <= tol for o in same)
                        or any(dist(end, v.GetPosition()) <= v.GetWidth(layer) / 2 for v in net_vias)
                        or any(p.HitTest(end) for p in mine)
                        or any(z.GetNetCode() == net and z.IsOnLayer(layer) and z.HitTestFilledArea(layer, end)
                               for z in board.Zones())):
                    continue
                target = next((p.GetPosition() for p in mine if p.HitTest(end, w // 2 + tol)), None)
                if target is None:
                    hits = [(nearest(end, o), o) for o in same]
                    hits = [(q, d) for (q, d), o in hits if d <= (w + o.GetWidth()) / 2 + tol]
                    target = min(hits, key=lambda h: h[1])[0] if hits else None
                if target is None:
                    target = next((v.GetPosition() for v in net_vias
                                   if dist(end, v.GetPosition()) <= v.GetWidth(layer) / 2 + w / 2 + tol), None)
                if target is None:
                    reach = 2 * w
                    near = (any(p.HitTest(end, reach) for p in mine)
                            or any(dist(end, v.GetPosition()) <= reach + v.GetWidth(layer) / 2 for v in net_vias)
                            or any(nearest(end, o)[1] <= reach for o in same))
                    if not near:
                        if t.m_Uuid.AsString() not in needed:
                            orphans.append(t)
                        continue
                    target = next((p.GetPosition() for p in mine if p.HitTest(end, reach)), None)
                    if target is None:
                        continue
                added.append((end, target, w, layer, net))
        for end, target, w, layer, net in added:
            seg = pcbnew.PCB_TRACK(board)
            seg.SetStart(end)
            seg.SetEnd(target)
            seg.SetWidth(w)
            seg.SetLayer(layer)
            board.Add(seg)
            seg.SetNetCode(net)
        removed = 0
        for t in {t.m_Uuid.AsString(): t for t in orphans}.values():
            _DETACHED.append(t)
            board.Remove(t)
            if unconnected(board) > baseline:
                board.Add(t)
                needed.add(t.m_Uuid.AsString())
            else:
                removed += 1
        if not added and not removed:
            break
        changes += len(added) + removed
        fill_zones(board)
    return changes


def seat_joints(board_name):
    """Seat grazing track ends of the stored board without re-routing; only the tracks change
    (save() would also regenerate the rules and silkscreen)."""
    path = stored_board_path(board_name)
    board = pcbnew.LoadBoard(str(path))
    seated = seat_track_ends(board)
    if not seated:
        print(f"{board_name}: every track end lands on a pad, via, track or pour")
        return
    fill_zones(board)
    board.Save(str(path))
    print(f"{board_name}: seated / removed {seated} track ends that only grazed their pad / via / track")


FASTROUTE = os.environ.get("FASTROUTE", "fastroute")
LIBRARY_ONLY = {"lib_footprint_issues", "lib_footprint_mismatch"}


def drc(pcb_path, out):
    subprocess.run(["kicad-cli", "pcb", "drc", "--format", "json", "--severity-all",
                    "--output", str(out), str(pcb_path)], capture_output=True, check=False)
    report = json.loads(out.read_text())
    return [v for v in report["violations"] if v["type"] not in LIBRARY_ONLY]


def violation_key(v):
    return v["type"], tuple(sorted(i["description"] for i in v["items"]))


def by_type(violations):
    counts = {}
    for v in violations:
        counts[v["type"]] = counts.get(v["type"], 0) + 1
    return ", ".join(f"{n} {k}" for k, n in sorted(counts.items())) or "none"


def unrouted_baseline(board_name):
    """The stored board without the tracks the router replaces, pours filled: DRC
    violations here come from footprints or placement, and its unconnected count
    is the number of connections to route."""
    board = pcbnew.LoadBoard(str(stored_board_path(board_name)))
    for track in list(board.GetTracks()):
        if not track.IsLocked():
            _DETACHED.append(track)
            board.Remove(track)
    connections = unconnected(board)
    path = build_dir(board_name) / f"{board_name}.unrouted.kicad_pcb"
    board.Save(str(path))
    write_rules(board, load_plan(board_name), board_name, path)
    return connections, drc(path, build_dir(board_name) / "drc_unrouted.json")


def route(board_name, time_limit=600):
    connections, baseline = unrouted_baseline(board_name)
    print(f"{board_name}: unrouted baseline: {connections} connections, DRC {by_type(baseline)}")
    export_dsn(board_name)
    bdir = build_dir(board_name)
    dsn, ses = bdir / f"{board_name}.dsn", bdir / f"{board_name}.ses"
    ses.unlink(missing_ok=True)
    report = bdir / f"{board_name}.route.json"
    # fastroute exits 0 with unrouted connections too (it writes the best board
    # so far); only a failed run exits non-zero. KiCad's DRC below decides.
    run = subprocess.run([FASTROUTE, "-de", str(dsn), "-do", str(ses), f"--max-time={time_limit}",
                          "--router.fanout.enabled=false", "--router.autorouter.max_threads=1",
                          "--no-neckdown-classes=RELAY-Power",
                          f"--report={report}"], capture_output=True, text=True)
    if run.returncode or not ses.exists():
        sys.exit(f"{board_name}: fastroute failed (exit {run.returncode}):\n{(run.stdout + run.stderr)[-3000:]}")
    finished = [line for line in (run.stdout + run.stderr).splitlines() if "best board so far" in line
                or "routing finished" in line]
    print(f"{board_name}: fastroute:\n  " + "\n  ".join(line.split("INFO", 1)[-1].strip() for line in finished[-2:]))
    import_ses(board_name)

    board = pcbnew.LoadBoard(str(stored_board_path(board_name)))
    left = unconnected(board)
    vias = sum(1 for t in board.GetTracks() if t.Type() == pcbnew.PCB_VIA_T)
    after = drc(stored_board_path(board_name), bdir / "drc_routed.json")
    known = {violation_key(v) for v in baseline}
    new = [v for v in after if violation_key(v) not in known]
    print(f"{board_name}: routed {connections - left}/{connections} connections, "
          f"{len(board.GetTracks()) - vias} tracks, {vias} vias")
    print(f"{board_name}: DRC {len(after)} violations ({by_type(after)}); "
          f"{len(new)} not in the unrouted baseline ({by_type(new)})")
    if left or new:
        sys.exit(f"{board_name}: DRC failed")


def components(board_name):
    """Export part outlines and heights of the stored board, changing nothing."""
    out = build_dir(board_name) / f"components_{board_name}.json"
    export_components(pcbnew.LoadBoard(str(stored_board_path(board_name))), load_plan(board_name), out)
    print(f"{board_name}: wrote {out.relative_to(REPO)}")


def unroute(board_name):
    plan = load_plan(board_name)
    board = current_board(board_name, plan)
    tracks = list(board.GetTracks())
    for track in tracks:
        board.Remove(track)
    save(board, plan, board_name)
    print(f"{board_name}: removed {len(tracks)} tracks/vias")


def autoplace(board_name):
    plan = load_plan(board_name)
    board = fresh_board(board_name)
    apply_frame(board, plan)
    placer.solve_board(board, plan, board_name, build_dir(board_name) / "parts.json")
    add_pad_ties(board, plan)
    add_pad_escapes(board, plan)
    add_gnd_vias(board, plan)
    save(board, plan, board_name)
    print(f"{board_name}: saved CP-SAT placement to {stored_board_path(board_name).relative_to(REPO)}")


def place(board_name, names):
    plan = load_plan(board_name)
    board = current_board(board_name, plan)
    parts_json = build_dir(board_name) / "parts.json"
    meta = json.loads(parts_json.read_text())
    planned = plan.get("parts", {})
    anchor_hits = [r for r, p in planned.items() if "x" in p and (r in names or p.get("block") in names)]
    solver_hits = {p["ref"] for p in meta if p["ref"] not in anchor_hits
                   and (p["ref"] in names or p.get("place") in names)}
    known_blocks = {p.get("block") for p in planned.values()} | {p.get("place") for p in meta}
    unknown = set(names) - set(anchor_hits) - solver_hits - known_blocks
    if unknown:
        sys.exit(f"unknown refs/blocks: {sorted(unknown)}")
    if anchor_hits:
        place_parts(board, plan, anchor_hits)
    if solver_hits:
        for track in list(board.GetTracks()):
            _DETACHED.append(track)
            board.Remove(track)
        placer.solve_board(board, plan, board_name, parts_json, only_refs=solver_hits)
        add_pad_ties(board, plan)
        add_pad_escapes(board, plan)
        add_gnd_vias(board, plan)
    save(board, plan, board_name)
    print(f"{board_name}: placed {', '.join(sorted(set(anchor_hits) | solver_hits))}")


if __name__ == "__main__":
    name, command, *args = sys.argv[1:]
    if command == "sync":
        sync(name)
    elif command == "autoplace":
        autoplace(name)
    elif command == "place":
        place(name, args)
    elif command == "tidy-silk":
        tidy_silk(name)
    elif command == "components":
        components(name)
    elif command == "unroute":
        unroute(name)
    elif command == "route":
        route(name, *(int(a) for a in args))
    elif command == "seat-joints":
        seat_joints(name)
    elif command == "smooth":
        smooth(name)
    elif command == "widen":
        widen_wide_nets(name)
    elif command == "export-dsn":
        export_dsn(name)
    elif command == "import-ses":
        import_ses(name)
    else:
        sys.exit(f"unknown command {command}")
