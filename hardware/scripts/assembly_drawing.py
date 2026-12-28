import sys

from boardkit import assembly_drawing as _m

if __name__ == "__main__":
    sys.exit(_m.write(*sys.argv[1:3]))
sys.modules[__name__] = _m
