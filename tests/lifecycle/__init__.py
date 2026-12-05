"""Lifecycle (P2) tests.

The documented test command sets only PYTHONPATH=src, so this package puts <repo>/installer on sys.path
itself when that directory exists. Standard library only.
"""

import os
import sys

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
INSTALLER_DIR = os.path.join(REPO_ROOT, "installer")

if os.path.isdir(INSTALLER_DIR) and INSTALLER_DIR not in sys.path:
    sys.path.insert(0, INSTALLER_DIR)
