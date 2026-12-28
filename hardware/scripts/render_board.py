import sys

from boardkit import render_board as _m

if __name__ == "__main__":
    sys.exit(_m.render(*sys.argv[1:3]))
sys.modules[__name__] = _m
