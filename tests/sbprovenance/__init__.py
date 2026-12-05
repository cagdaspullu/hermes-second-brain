"""Provenance review tool (PV-2) tests.

The documented test command sets only PYTHONPATH=src, so this package puts <repo>/provenance on sys.path
itself when that directory exists. Standard library only.
"""

import os
import sys

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
PROVENANCE_DIR = os.path.join(REPO_ROOT, "provenance")

if os.path.isdir(PROVENANCE_DIR) and PROVENANCE_DIR not in sys.path:
    sys.path.insert(0, PROVENANCE_DIR)
