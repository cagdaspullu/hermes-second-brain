"""TEST-ONLY child process: tries to take the installer lock once and reports the outcome by exit status.

Exit 0 = acquired (and released), 3 = refused as lock_busy, 4 = any other failure. Run as a file, not shipped.
"""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), os.pardir, os.pardir, "installer"))

from sb_installer.adapters.lock import FlockLock  # noqa: E402
from sb_installer.domain.errors import InstallerError  # noqa: E402


def main(path):
    try:
        handle = FlockLock().acquire(path, {"schema_version": 1, "pid": os.getpid(), "host": "probe", "txn": "probe"})
    except InstallerError as error:
        print(error.code)
        return 3
    handle.release()
    print("acquired")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
