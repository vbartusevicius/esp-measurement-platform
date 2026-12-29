"""Raytraced 3D views of every board of the active variant for the README images.

    python3 hardware/scripts/readme_board_renders.py      (eda container)

Writes hardware/build/<variant>/<board>/render/readme/{top,bottom}.png, all at one scale, for
tools/readme_images/render.py.
"""

from concurrent.futures import ThreadPoolExecutor

import pcbnew
from boardkit import project

PX_PER_MM = 20
MARGIN_MM = 8  # connectors overhang the board edge
ZOOM = 0.9


def render(board: str, side: str) -> None:
    source = project.layout_path(board)
    box = pcbnew.LoadBoard(str(source)).GetBoardEdgesBoundingBox()
    width, height = (round((pcbnew.ToMM(size) + MARGIN_MM) * PX_PER_MM) for size in (box.GetWidth(), box.GetHeight()))
    out = project.BUILD / project.VARIANT / board / "render/readme" / f"{side}.png"
    out.parent.mkdir(parents=True, exist_ok=True)
    project.run("kicad-cli", "pcb", "render", "--output", str(out), "--side", side, "--background", "transparent",
                "--quality", "high", "--zoom", str(ZOOM), "--width", str(width), "--height", str(height), str(source))
    print(f"wrote {out.relative_to(project.REPO)}")


def main() -> None:
    variant = project.SPEC["variants"][project.VARIANT]
    boards = variant["boards"] + variant.get("accessory_boards", [])
    with ThreadPoolExecutor(max_workers=2) as pool:
        list(pool.map(lambda job: render(*job), [(b, s) for b in boards for s in ("top", "bottom")]))


if __name__ == "__main__":
    main()
