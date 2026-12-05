"""In-memory SourceTree for use-case tests: no filesystem, records every call it receives."""

from hermes_second_brain.domain.source_path import normalize_component
from hermes_second_brain.usecases.ports import EntryKind, TreeEntry, TreeUnreadable


class Link:
    """A symlink node (file or directory, dangling or not: the scanner must treat them alike)."""


class Special:
    """A FIFO, socket or device node."""


class UnreadableFile:
    """A regular file whose content cannot be read."""


class UnlistableDir:
    """A directory that cannot be listed."""


def _kind_of(node):
    if isinstance(node, dict) or isinstance(node, UnlistableDir):
        return EntryKind.DIR
    if isinstance(node, Link):
        return EntryKind.SYMLINK
    if isinstance(node, Special):
        return EntryKind.OTHER
    return EntryKind.FILE


class FakeSourceTree:
    def __init__(self, nodes, listing_order=None):
        self.nodes = nodes
        self.listing_order = listing_order or (lambda names: names)
        self.listed = []
        self.reads = []

    def _lookup(self, path):
        node = self.nodes
        for component in path.components:
            node = next(child for name, child in node.items() if normalize_component(name) == component)
        return node

    def list_dir(self, directory):
        self.listed.append(directory.text)
        node = self._lookup(directory)
        if isinstance(node, UnlistableDir):
            raise TreeUnreadable("cannot list")
        names = self.listing_order(list(node))
        return [TreeEntry(name, _kind_of(node[name])) for name in names]

    def read_bytes(self, path, limit):
        self.reads.append((path.text, limit))
        node = self._lookup(path)
        if not isinstance(node, bytes):
            raise TreeUnreadable("cannot read")
        return node[:limit]


class FakeTreeOpener:
    """Hands out one tree and records the root and whether the session was closed."""

    def __init__(self, tree, open_error=None):
        self.tree = tree
        self.open_error = open_error
        self.roots = []
        self.closed = 0

    def open(self, root):
        self.roots.append(root)
        if self.open_error:
            raise self.open_error
        return _Session(self)


class _Session:
    def __init__(self, opener):
        self._opener = opener

    def __enter__(self):
        return self._opener.tree

    def __exit__(self, *exc_info):
        self._opener.closed += 1
        return False
