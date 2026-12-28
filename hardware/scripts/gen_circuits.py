import sys

from boardkit import gen_circuits as _m

if __name__ == "__main__":
    sys.exit(_m.main())
sys.modules[__name__] = _m
