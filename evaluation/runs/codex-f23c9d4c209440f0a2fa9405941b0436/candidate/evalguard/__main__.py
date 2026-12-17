import sys

from .cli import main

# The schemas place no digit limit on integer attempt numbers or thresholds.
sys.set_int_max_str_digits(0)
raise SystemExit(main())
