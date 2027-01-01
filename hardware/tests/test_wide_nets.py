import sys
from pathlib import Path

import pcbnew
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import layout


@pytest.mark.parametrize("end", [(7.3, 0.0), (5.0, -5.0), (1.0, 0.0)])
def test_cutting_a_track_keeps_one_unbroken_line(end: tuple[float, float]) -> None:
    board = pcbnew.BOARD()
    net = pcbnew.NETINFO_ITEM(board, "V")
    board.Add(net)
    track = pcbnew.PCB_TRACK(board)
    track.SetStart(pcbnew.VECTOR2I_MM(0, 0))
    track.SetEnd(pcbnew.VECTOR2I_MM(*end))
    track.SetWidth(pcbnew.FromMM(0.3))
    track.SetNet(net)
    board.Add(track)

    layout.split_tracks(board, "V")

    pieces = {(t.GetStart().x, t.GetStart().y): t for t in board.GetTracks()}
    at, seen = (0, 0), 0
    while at in pieces:
        piece = pieces[at]
        assert pcbnew.ToMM(piece.GetLength()) <= 2.001
        assert (piece.GetWidth(), piece.GetNetname()) == (pcbnew.FromMM(0.3), "V")
        at, seen = (piece.GetEnd().x, piece.GetEnd().y), seen + 1
    assert at == tuple(pcbnew.FromMM(v) for v in end)
    assert seen == len(pieces) == len(board.GetTracks())


def test_wide_24v_track_reaches_the_j2_terminal() -> None:
    """Without it a short at J2 burns the thin routed tracks before fuse F1 opens."""
    board = pcbnew.LoadBoard(str(Path(__file__).resolve().parents[1] / "layout/v1/main/main.kicad_pcb"))
    wide = [
        t for t in board.GetTracks()
        if t.GetClass() == "PCB_TRACK" and t.GetNetname() == "+24V_LOOP"
        and t.GetLayer() == pcbnew.B_Cu and t.GetWidth() >= pcbnew.FromMM(0.8)
    ]
    terminal = board.FindFootprintByReference("J2").FindPadByNumber("2").GetPosition()
    assert sum(pcbnew.ToMM(t.GetLength()) for t in wide) > 70
    assert any(terminal in (t.GetStart(), t.GetEnd()) for t in wide)
