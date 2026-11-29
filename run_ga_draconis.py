"""
Backward-Compatible Shortcut for Liael=Draconis GA
==================================================
Delegates directly to the unified `run_ga.py --target liael_draconis` CLI.
Prefer invoking `python run_ga.py --target liael_draconis ...` directly.
"""

import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from run_ga import main


if __name__ == "__main__":
    forwarded = list(sys.argv[1:])
    if "--target" not in forwarded:
        forwarded = ["--target", "liael_draconis"] + forwarded
    main(forwarded)
