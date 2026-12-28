import sys

from boardkit import release as _m

if __name__ == "__main__":
    sys.exit(_m.main(sys.argv[2:]))
sys.modules[__name__] = _m
