"""Builders for normal and hostile synthetic source trees (invented content only)."""

import os
import socket
from dataclasses import dataclass, field

from fs_helpers import create_raw_named_file

LONG_NAME = "l" * 251 + ".md"
NON_UTF8_KIND = "non-utf8-name"
NON_UTF8_NAME = b"bad-name-\xff.md"
NORMAL_NOTE_TEXT = "# alpha\n\nalpha note body, safe to index\n"


@dataclass
class CreatedTree:
    """kinds maps a hostile entry kind to the root-relative name that was created for it.

    skipped maps a kind the filesystem could not hold to the precise reason; tests derive what they expect from
    the created tree, never from the platform name.
    """

    kinds: dict = field(default_factory=dict)
    skipped: dict = field(default_factory=dict)

    def record(self, kind, relative):
        self.kinds[kind] = relative

    def has(self, kind):
        return kind in self.kinds

    @property
    def expects_bad_name(self):
        """The scanner reports a bad_name error exactly when a non-UTF-8 name exists in the tree."""
        return self.has(NON_UTF8_KIND)


def build_normal_tree(world):
    world.write_note("a.md", NORMAL_NOTE_TEXT)
    world.write_note("sub/b.md", "# beta\n\nbeta note\n")
    world.write_note("sub/deep/c.markdown", "# gamma\n\nalpha again in a nested note\n")


def _make_symlinks(world, created):
    outside_target = os.path.relpath(world.canary_path, world.source)
    links = (
        ("file-symlink", "link-file.md", "normal.md"),
        ("dir-symlink", "link-dir", "sub"),
        ("dangling-symlink", "dangling.md", "missing-target.md"),
        ("symlink-cycle", "cycle-a.md", "cycle-b.md"),
        ("symlink-cycle-peer", "cycle-b.md", "cycle-a.md"),
        ("self-dir-symlink", "loop-dir", "."),
        ("outside-file-symlink", "escape.md", outside_target),
        ("outside-dir-symlink", "escape-dir", os.path.relpath(world.outside, world.source)),
        ("absolute-outside-symlink", "absolute-escape.md", world.canary_path),
    )
    for kind, name, target in links:
        os.symlink(target, os.path.join(world.source, name))
        created.record(kind, name)


def _make_special_files(world, created):
    os.mkfifo(os.path.join(world.source, "pipe.md"))
    created.record("fifo", "pipe.md")
    listener = socket.socket(socket.AF_UNIX)
    try:
        listener.bind(os.path.join(world.source, "unix-socket.md"))
    except OSError:
        return  # a path too long for AF_UNIX: the FIFO already covers the non-regular case
    finally:
        listener.close()
    created.record("unix-socket", "unix-socket.md")


def _make_odd_names(world, created):
    for kind, name in (
        ("odd-name", "..foo.md"),  # hidden by the default excludes: it starts with a dot
        ("dotted-name", "dots..inside..name.md"),
        ("leading-dash-name", "-leading.md"),
        ("long-name", LONG_NAME),
        ("unicode-name", "unicode-çay-İstanbul-日本.md"),
    ):
        world.write_note(name, f"# {kind}\n\nalpha in {kind}\n")
        created.record(kind, name)
    refusal = create_raw_named_file(world.source, NON_UTF8_NAME, b"# bytes name\n")
    if refusal is None:
        created.record(NON_UTF8_KIND, os.fsdecode(NON_UTF8_NAME))
    else:
        created.skipped[NON_UTF8_KIND] = refusal


def _make_excluded_directories(world, created):
    world.write_note(".hidden/hidden-note.md", "# hidden\n")
    world.write_note(".git/tracked.md", "# git\n")
    created.record("hidden-dir", ".hidden")
    for kind, name in (("archive-dir", "archive"), ("underscore-archive-dir", "_archive")):
        world.write_note(os.path.join(name, "old.md"), "# old\n")
        created.record(kind, name)


def build_hostile_tree(world):
    """Every entry kind the scanner must treat carefully; the normal notes are in it too."""
    created = CreatedTree()
    build_normal_tree(world)
    world.write_note("normal.md", NORMAL_NOTE_TEXT)
    _make_symlinks(world, created)
    _make_special_files(world, created)
    _make_odd_names(world, created)
    _make_excluded_directories(world, created)
    os.link(os.path.join(world.source, "normal.md"), os.path.join(world.source, "hard.md"))
    created.record("hardlink", "hard.md")
    return created
