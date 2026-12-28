"""Hand-assembly drawings (boardkit.assembly_drawing): silkscreen references are hidden
wherever they would clash, so the release must show every part's place and, only where it
matters, its orientation the way the real part is marked."""

import json

import pytest

from boardkit import assembly_drawing as ad
from boardkit import project

BUILD = project.BUILD / project.VARIANT
RELEASE = project.REPO / "hardware/releases" / project.VARIANT
BOARDS = ("main", "ui", "reader")


def marks(board):
    return [(c, ad.mark_kind(c["footprint"], c["value"])) for c in ad.board_data(board)[0]]


@pytest.mark.parametrize("board", BOARDS)
def test_every_sourced_part_is_drawn(board):
    parts = {p["ref"] for p in json.loads((BUILD / board / "parts.json").read_text())}
    placed = ad.board_data(board)[0]
    assert {c["ref"] for c in placed} == parts
    assert all(c["side"] in ("front", "back") and c["value"] and c["bbox"]["x1"] > c["bbox"]["x0"] for c in placed)


@pytest.mark.parametrize("board", BOARDS)
def test_release_ships_the_assembly_drawing(board):
    pdf = RELEASE / board / f"{board}_assembly.pdf"
    assert pdf.exists() and pdf.read_bytes().startswith(b"%PDF")


@pytest.mark.parametrize("board", BOARDS)
def test_non_polar_parts_stay_unmarked(board):
    """A dot on every part hides the ones that matter."""
    for comp, mark in marks(board):
        if comp["ref"].startswith(("R", "C", "L", "F", "SW")) and not comp["ref"].startswith("RV"):
            assert mark is None, comp["ref"]


@pytest.mark.parametrize("board", BOARDS)
def test_every_polarised_part_has_a_pad_for_its_mark(board):
    for comp, mark in marks(board):
        if mark is not None:
            assert ad.mark_pad(comp) is not None, comp["ref"]


@pytest.mark.parametrize(("footprint", "value", "mark"), [
    ("D_SMA", "SMAJ30A", "cathode"),       # unidirectional TVS: band = cathode
    ("D_SMA", "SMAJ40CA", None),           # bidirectional TVS: no polarity
    ("D_SOD-123", "B5819W", "cathode"),
    ("CP_Radial_D5.0mm_P2.00mm", "100u", "plus"),
    ("C_0805_2012Metric", "100n 50V", None),
    ("R_0805_2012Metric", "10k", None),
    ("L_Sunlord_SWPA4020S", "22uH", None),
    ("Fuse_1812_4532Metric", "1.1A", None),
    ("SW_SPST_B3U-1000P", "B3U-1000P", None),
    ("SOT-23", "BAT54S", "pin1"),
    ("LED_WS2812B-MINI-V6", "WS2812B-MINI-V6", "pin1"),
    ("LED_0805_2012Metric", "red", "pin1"),
])
def test_polarity_follows_the_footprint_and_the_tvs_suffix(footprint, value, mark):
    assert ad.mark_kind(footprint, value) == mark
