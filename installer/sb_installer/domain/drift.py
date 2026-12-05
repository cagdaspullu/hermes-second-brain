"""Drift: where the disk differs from the manifest. Pure comparison over an injected observation."""

import posixpath
from dataclasses import dataclass

from sb_installer.domain.tree import DIR, FILE, SYMLINK

DERIVED_DIR_NAME = "__pycache__"
VENV_PYTHON = "venv/bin/python"


@dataclass(frozen=True)
class Observation:
    """entries: absolute path -> TreeEntry or None (absent); listings: dir path -> child names;
    interpreter_ok: version dir path -> whether its venv/bin/python resolves."""

    entries: dict
    listings: dict
    interpreter_ok: dict


@dataclass(frozen=True)
class DriftFinding:
    kind: str
    path: str
    detail: str


def find_drift(manifest, observation):
    findings = []
    expected_children = {}
    for entry in manifest.entries:
        path = manifest.absolute(entry)
        expected_children.setdefault(posixpath.dirname(path), set()).add(posixpath.basename(path))
        finding = _compare(entry, path, observation.entries.get(path))
        if finding is not None:
            findings.append(finding)
    findings.extend(_unmanaged(manifest, observation, expected_children))
    findings.extend(_interpreters(manifest, observation))
    return sorted(findings, key=lambda f: (f.path, f.kind))


def entry_matches(entry, observed):
    """True when the observed path (a TreeEntry or None) is exactly what the manifest entry records."""
    return _compare(entry, entry.path, observed) is None


def _compare(entry, path, observed):
    if observed is None:
        return DriftFinding("missing", path, "the managed path no longer exists")
    if entry.kind == SYMLINK and observed.kind == SYMLINK:
        if observed.target != entry.target:
            return DriftFinding("retargeted", path, "the link target differs from the manifest")
        return None
    if observed.kind != entry.kind:
        return DriftFinding("modified", path, f"expected a {entry.kind}, found a {observed.kind}")
    if entry.kind == FILE and observed.sha256 != entry.sha256:
        return DriftFinding("modified", path, "the file content differs from the manifest")
    if entry.kind in (FILE, DIR) and observed.mode != entry.mode:
        return DriftFinding("modified", path, "the mode differs from the manifest")
    return None


def _unmanaged(manifest, observation, expected_children):
    for entry in manifest.entries:
        if entry.kind != DIR:
            continue
        path = manifest.absolute(entry)
        expected = expected_children.get(path, set())
        for name in sorted(observation.listings.get(path, frozenset())):
            if name != DERIVED_DIR_NAME and name not in expected:
                yield DriftFinding("unmanaged", posixpath.join(path, name), "not listed in the manifest")


def _interpreters(manifest, observation):
    for version_id in manifest.retained_ids():
        version_dir = posixpath.join(manifest.root, "versions", version_id)
        if observation.interpreter_ok.get(version_dir, True) is False:
            yield DriftFinding("base_interpreter_missing", posixpath.join(version_dir, VENV_PYTHON),
                               "the venv's python does not resolve (the base interpreter moved or was removed)")
