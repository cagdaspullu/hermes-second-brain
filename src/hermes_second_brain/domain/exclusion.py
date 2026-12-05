"""Which paths the scanner skips: default excludes and the `scan.exclude` glob matcher (AD-5).

Default excludes (unless disabled with `scan.use_default_excludes = false`):
  * any path component that starts with `.` (`.git`, `.stversions`, `.DS_Store`, `._x.md`, ...);
  * directories named `archive`, `archives` or `_archive`, compared case-insensitively.
Disabling the defaults never affects the symlink/non-regular-file rules; those live in the scanner.

Glob matcher (not a regex): a pattern is split on `/`; empty parts are dropped (`drafts/` is
`drafts`). Only `*` (any characters inside ONE component) and a component that is exactly `**`
(zero or more whole components) are special. `?`, `[]` and every other character are literal.
Matching is case-sensitive on NFC-normalised components. A pattern without `/` matches a
component of that name at any depth. A path is excluded if the pattern matches the path or any of
its ancestor directories, so a matching directory removes everything below it. Excludes can only
remove paths from scanning, never widen access.
"""

from functools import lru_cache

from hermes_second_brain.domain.source_path import normalize_component

_ANY_COMPONENTS = "**"
_WILDCARD = "*"
_HIDDEN_PREFIX = "."
_ARCHIVE_DIRECTORY_NAMES = frozenset({"archive", "archives", "_archive"})


@lru_cache(maxsize=4096)
def _component_matches(pattern, name):
    """Match one component; `*` is the only wildcard. Greedy leftmost matching is exact here."""
    if _WILDCARD not in pattern:
        return pattern == name
    head, *middle, tail = pattern.split(_WILDCARD)
    end = len(name) - len(tail)
    if end < len(head) or not name.startswith(head) or not name.endswith(tail):
        return False
    position = len(head)
    for piece in middle:
        found = name.find(piece, position, end)
        if found < 0:
            return False
        position = found + len(piece)
    return True


def _compile(pattern):
    parts = tuple(normalize_component(part) for part in pattern.split("/") if part)
    if len(parts) == 1:  # a single name (with or without a trailing "/") matches at any depth
        parts = (_ANY_COMPONENTS,) + parts
    return parts


def _skip_any_components(states, pattern):
    """Add the states reachable by letting `**` match nothing."""
    closed = set(states)
    for index in sorted(states):
        while index < len(pattern) and pattern[index] == _ANY_COMPONENTS:
            index += 1
            closed.add(index)
    return closed


def _advance(states, pattern, name):
    following = set()
    for index in states:
        if index == len(pattern):
            continue
        if pattern[index] == _ANY_COMPONENTS:
            following.add(index)
        elif _component_matches(pattern[index], name):
            following.add(index + 1)
    return _skip_any_components(following, pattern)


def _matches_a_prefix(pattern, components):
    """True if the compiled pattern matches `components` or any non-empty leading part of them."""
    states = _skip_any_components({0}, pattern)
    for name in components:
        states = _advance(states, pattern, name)
        if len(pattern) in states:
            return True
        if not states:
            return False
    return False


def glob_matches(pattern, components):
    return _matches_a_prefix(_compile(pattern), tuple(normalize_component(name) for name in components))


def _is_hidden(name):
    return name.startswith(_HIDDEN_PREFIX)


def _is_archive_directory(name):
    return name.casefold() in _ARCHIVE_DIRECTORY_NAMES


class ExclusionPolicy:
    def __init__(self, globs=(), use_default_excludes=True):
        self._patterns = tuple(_compile(glob) for glob in globs)
        self._use_default_excludes = use_default_excludes

    @classmethod
    def from_settings(cls, settings):
        return cls(settings.exclude, settings.use_default_excludes)

    def excludes(self, components, is_directory):
        """True if the path (components of a file, or of a directory when `is_directory`) is skipped."""
        names = tuple(normalize_component(name) for name in components)
        if self._use_default_excludes and _excluded_by_default(names, is_directory):
            return True
        return any(_matches_a_prefix(pattern, names) for pattern in self._patterns if pattern)


def _excluded_by_default(names, is_directory):
    *ancestors, last = names
    if any(_is_hidden(name) or _is_archive_directory(name) for name in ancestors):
        return True
    return _is_hidden(last) or (is_directory and _is_archive_directory(last))
