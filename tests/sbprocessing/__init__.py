"""Processing (P3.1) tests.

The documented test command sets only PYTHONPATH=src, so this package puts <repo>/processing on sys.path
itself when that directory exists. Standard library only.
"""

import os
import sys

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
PROCESSING_DIR = os.path.join(REPO_ROOT, "processing")

if os.path.isdir(PROCESSING_DIR) and PROCESSING_DIR not in sys.path:
    sys.path.insert(0, PROCESSING_DIR)
