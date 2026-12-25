"""Strip only type-field quotes in the KiCad 10 fp-lib-table.

kinet2pcb 1.1.4 compares the raw type token with "kicad" without calling its
own rmv_quotes(), so (type "KiCad") is skipped. Names, URIs, options and
descriptions must remain quoted: unquoted multi-token values make the table
invalid for KiCad itself.
"""
import re

PATHS = [
    "/root/.config/kicad/fp-lib-table",
    "/root/.config/kicad/10.0/fp-lib-table",
]

for path in PATHS:
    try:
        with open(path) as f:
            tbl = f.read()
    except OSError:
        continue
    tbl = re.sub(r'\(type\s+"([^"]+)"\)', r'(type \1)', tbl)
    with open(path, "w") as f:
        f.write(tbl)
    print(f"Fixed {path}")
