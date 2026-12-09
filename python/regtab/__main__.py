"""``python -m regtab <pattern.rtl>`` — alias of ``python -m regtab.runner``."""

import sys

from regtab.runner import main

sys.exit(main())
