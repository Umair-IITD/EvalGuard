import sys

from .cli import main

# The input schema does not bound JSON integers or attempt numbers.
sys.set_int_max_str_digits(0)

raise SystemExit(main())
