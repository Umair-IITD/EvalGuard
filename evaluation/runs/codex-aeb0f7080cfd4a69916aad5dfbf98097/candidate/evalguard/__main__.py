import sys

from .cli import main

# The input schemas do not bound the number of digits in integers.
sys.set_int_max_str_digits(0)
raise SystemExit(main())
