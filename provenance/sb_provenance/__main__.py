"""python3 -B -W error -m sb_provenance COMMAND ..."""

import sys

from .cli import main

if __name__ == "__main__":
    sys.exit(main())
