"""Read-only inspection of an existing installation: manifest, journal and drift. Never writes."""

import posixpath
from dataclasses import dataclass

from sb_installer.domain.drift import Observation, find_drift
from sb_installer.domain.errors import InstallerError
from sb_installer.domain.layout import Layout
from sb_installer.domain.manifest import MAX_MANIFEST_BYTES, manifest_from_bytes
from sb_installer.domain.tree import DIR, FILE, TreeEntry
from sb_installer.ports import FileTooLargeError


@dataclass(frozen=True)
class InstalledState:
    root_exists: bool
    manifest: object
    manifest_bytes: object


def read_state(fs, root):
    """Root, journal and manifest. A journal means an interrupted transaction (exit 5); a bad manifest is refused."""
    layout = Layout(root)
    root_entry = fs.lstat(root)
    if root_entry is None:
        return InstalledState(False, None, None)
    if root_entry.kind != DIR:
        raise InstallerError("root_invalid", f"the install root {root} exists but is not a plain directory")
    if fs.lstat(layout.journal) is not None:
        raise InstallerError("journal_present", "an interrupted transaction left journal.json; run `recover`")
    return read_manifest_state(fs, root)


def read_manifest_state(fs, root):
    """Manifest of an existing root without looking at the journal (recovery needs both)."""
    data = _read_manifest_bytes(fs, Layout(root).manifest)
    if data is None:
        return InstalledState(True, None, None)
    manifest = manifest_from_bytes(data)
    if manifest.root != root:
        raise InstallerError("manifest_invalid", "manifest.json was written for a different install root")
    return InstalledState(True, manifest, data)


def drift_of(fs, manifest):
    return find_drift(manifest, observe(fs, manifest))


def observe(fs, manifest):
    entries, listings = {}, {}
    for entry in manifest.entries:
        path = manifest.absolute(entry)
        entries[path] = _observe_entry(fs, path)
        if entry.kind == DIR:
            names = fs.list_names(path)
            if names is not None:
                listings[path] = frozenset(names)
    interpreters = {}
    for version_id in manifest.retained_ids():
        version_dir = Layout(manifest.root).version_dir(version_id)
        interpreters[version_dir] = fs.resolves(posixpath.join(version_dir, "venv", "bin", "python"))
    return Observation(entries, listings, interpreters)


def _observe_entry(fs, path):
    found = fs.lstat(path)
    if found is None or found.kind != FILE:
        return found
    try:
        digest = fs.hash_file(path)
    except OSError:
        digest = None
    return TreeEntry(path, FILE, found.mode, digest)


def _read_manifest_bytes(fs, path):
    entry = fs.lstat(path)
    if entry is None:
        return None
    if entry.kind != FILE:
        raise InstallerError("manifest_invalid", "manifest.json is not a regular file")
    try:
        return fs.read_limited(path, MAX_MANIFEST_BYTES, follow_symlinks=False)
    except FileTooLargeError:
        raise InstallerError("manifest_invalid", "manifest.json exceeds the size limit") from None
    except OSError:
        raise InstallerError("manifest_invalid", "manifest.json cannot be read") from None
