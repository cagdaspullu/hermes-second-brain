"""Taking the installer lock with its diagnostic content (pid, host, transaction id; never read for a decision)."""

LOCK_SCHEMA_VERSION = 1


def acquire_lock(lock, host, layout, txn_id):
    pid, hostname = host.identity()
    return lock.acquire(layout.lock, {"schema_version": LOCK_SCHEMA_VERSION, "pid": pid, "host": hostname, "txn": txn_id})
