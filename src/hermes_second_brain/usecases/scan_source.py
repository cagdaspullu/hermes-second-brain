"""Scan the source tree for notes: deterministic, read-only, never following symlinks (AD-5)."""

import hashlib
from dataclasses import dataclass

from hermes_second_brain.domain.config import ScanSettings
from hermes_second_brain.domain.errors import ErrorCode, SecondBrainError
from hermes_second_brain.domain.exclusion import ExclusionPolicy
from hermes_second_brain.domain.scan import (
    MAX_NOTE_BYTES,
    ScanEntry,
    ScanError,
    ScanErrorReason,
    ScanResult,
    is_note_name,
    path_sort_key,
)
from hermes_second_brain.domain.source_path import (
    InvalidSourcePath,
    SourcePath,
    escaped_display_path,
    normalize_component,
)
from hermes_second_brain.usecases.ports import EntryKind, TreeUnreadable

_NOT_TRAVERSED_KINDS = (EntryKind.SYMLINK, EntryKind.OTHER)


@dataclass(frozen=True)
class ScanSourceRequest:
    source_root: str
    settings: ScanSettings
    keep_text: bool = False  # keep each note's decoded text on its entry (the index build needs it)


def _collision_error(directory):
    where = directory.text or "the source root"
    return SecondBrainError(
        ErrorCode.IO_ERROR, f"two entries in {where} have the same name after Unicode NFC normalisation"
    )


class _Traversal:
    """One scan: an explicit stack of directories, entries and errors collected, then sorted."""

    def __init__(self, tree, policy, keep_text):
        self._tree = tree
        self._policy = policy
        self._keep_text = keep_text
        self._entries = []
        self._errors = []

    def run(self):
        pending = [SourcePath.root()]
        while pending:
            pending.extend(self._visit(pending.pop()))
        entries = sorted(self._entries, key=lambda entry: path_sort_key(entry.source_path))
        errors = sorted(self._errors, key=lambda error: (path_sort_key(error.source_path), error.reason.value))
        return ScanResult(tuple(entries), tuple(errors))

    def _visit(self, directory):
        """Read the notes of `directory`; return its subdirectories still to be visited."""
        listing = self._list(directory)
        directories, files = self._candidates(directory, listing)
        self._reject_normalisation_collisions(directory, directories + files)
        for path in files:
            self._read_note(path)
        return directories

    def _list(self, directory):
        try:
            return self._tree.list_dir(directory)
        except TreeUnreadable:
            if not directory.components:
                raise SecondBrainError(ErrorCode.IO_ERROR, "the source root could not be listed") from None
            self._errors.append(ScanError(directory.text, ScanErrorReason.UNREADABLE))
            return ()

    def _candidates(self, directory, listing):
        """Split a listing into the directories to descend into and the notes to read."""
        directories, files = [], []
        for item in listing:
            if item.kind in _NOT_TRAVERSED_KINDS:
                continue
            is_directory = item.kind is EntryKind.DIR
            name = normalize_component(item.name)
            if self._policy.excludes(directory.components + (name,), is_directory):
                continue
            if not is_directory and not is_note_name(name):
                continue
            try:
                path = directory.child(item.name)
            except InvalidSourcePath:
                self._errors.append(ScanError(escaped_display_path(directory, item.name), ScanErrorReason.BAD_NAME))
                continue
            (directories if is_directory else files).append(path)
        return directories, files

    @staticmethod
    def _reject_normalisation_collisions(directory, paths):
        if len(set(paths)) != len(paths):
            raise _collision_error(directory)

    def _read_note(self, path):
        try:
            data = self._tree.read_bytes(path, MAX_NOTE_BYTES + 1)
        except TreeUnreadable:
            return self._reject(path, ScanErrorReason.UNREADABLE)
        reason = _content_problem(data)
        if reason:
            return self._reject(path, reason)
        text = data.decode("utf-8") if self._keep_text else None
        self._entries.append(ScanEntry(path.text, hashlib.sha256(data).hexdigest(), len(data), text))

    def _reject(self, path, reason):
        self._errors.append(ScanError(path.text, reason))


def _content_problem(data):
    """Why these bytes cannot be indexed as a note, or None."""
    if len(data) > MAX_NOTE_BYTES:
        return ScanErrorReason.TOO_LARGE
    try:
        data.decode("utf-8")
    except UnicodeDecodeError:
        return ScanErrorReason.NOT_UTF8
    return ScanErrorReason.HAS_NUL if b"\x00" in data else None


class ScanSource:
    def __init__(self, source_trees):
        self._source_trees = source_trees

    def execute(self, request):
        policy = ExclusionPolicy.from_settings(request.settings)
        with self._source_trees.open(request.source_root) as tree:
            return _Traversal(tree, policy, request.keep_text).run()
