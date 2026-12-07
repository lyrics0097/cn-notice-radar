"""Allow `python -m cn_notice_radar` invocation."""

import sys

from .cli import main

if __name__ == "__main__":
    sys.exit(main())
