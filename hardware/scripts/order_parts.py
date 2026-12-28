import sys

from boardkit import order_parts as _m

if __name__ == "__main__":
    sys.exit(_m.main(sys.argv[1:]))
sys.modules[__name__] = _m
