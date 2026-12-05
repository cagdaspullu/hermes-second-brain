"""Guards every command that writes under the install root runs first: the root is a dedicated directory of its own."""

import posixpath

from sb_installer.domain.errors import InstallerError
from sb_installer.domain.layout import BIN_NAME, SKILL_SUBDIR
from sb_installer.domain.tree import DIR, FILE


def within(path, base):
    return path == base or path.startswith(base.rstrip("/") + "/")


def require_plain_root_entries(fs, layout):
    """`tmp`, `versions` and `backups` must be plain directories and `lock` a plain file: links are never followed (root_invalid)."""
    for path, kind in ((layout.tmp, DIR), (layout.versions, DIR), (layout.backups, DIR), (layout.lock, FILE)):
        entry = fs.lstat(path)
        if entry is not None and entry.kind != kind:
            raise InstallerError("root_invalid", f"{path} exists but is not a plain {'directory' if kind == DIR else 'file'}")


def skill_overlap(fs, locations, skill_dir):
    """Label of the install root, config dir or state dir that the skill dir, or the `second-brain` directory below it, is or lies inside.

    The installer writes only into `<skill dir>/second-brain`, so that child is checked as well: `--skill-dir ~/.config` would
    otherwise put SKILL.md into the user's own config directory. None when there is no overlap.
    """
    inspected = (fs.realpath(skill_dir), fs.realpath(posixpath.join(skill_dir, SKILL_SUBDIR)))
    for label, other in (("install root", locations.root), ("config dir", locations.config_dir), ("state dir", locations.state_dir)):
        real_other = fs.realpath(other)
        if any(within(path, real_other) for path in inspected):
            return label
    return None


def bin_dir_overlap(fs, locations, bin_dir):
    """Label of the install root, config dir or state dir that the bin dir, or the link path `<bin dir>/second-brain`, is or lies inside.

    The bin dir is resolved through links; the link path is not (an installed link is a symlink into the root). The link path is
    checked as well: an absent config or state dir would otherwise be replaced by the link when `--bin-dir` is its parent.
    One predicate for install and for every later command, so a bin dir that install accepts is never refused afterwards.
    None when there is no overlap.
    """
    real_bin_dir = fs.realpath(bin_dir)
    inspected = (real_bin_dir, posixpath.join(real_bin_dir, BIN_NAME))
    for label, other in (("install root", locations.root), ("config dir", locations.config_dir), ("state dir", locations.state_dir)):
        real_other = fs.realpath(other)
        if any(within(path, real_other) for path in inspected):
            return label
    return None


def require_skill_dir_apart_from_user_data(fs, locations, skill_dir):
    """A skill directory named by a journal must exist as a plain directory and not be, or lie inside, the root, config or state dir."""
    entry = fs.lstat(skill_dir)
    if skill_dir == "/" or entry is None or entry.kind != DIR:
        raise InstallerError("journal_invalid", f"the skill dir {skill_dir} named by journal.json is not an existing plain directory; nothing was changed")
    if skill_overlap(fs, locations, skill_dir) is not None:
        raise InstallerError("journal_invalid", "the skill dir named by journal.json lies in the install root or in user data; nothing was changed")


def require_root_apart_from_user_data(fs, locations):
    """The root is never, never inside and never above the config or state dir; decided before anything is listed."""
    real_root = fs.realpath(locations.root)
    for label, user_dir in (("config dir", locations.config_dir), ("state dir", locations.state_dir)):
        real_user_dir = fs.realpath(user_dir)
        if within(real_root, real_user_dir) or within(real_user_dir, real_root):
            raise InstallerError("root_overlaps_user_data",
                                 f"the install root {locations.root} is, lies inside or contains the {label}; choose a dedicated directory")


def require_manifest_apart_from_user_data(fs, locations, manifest):
    """The skill dir and the bin dir a manifest names are never, and never lie inside, the install root, config dir or state dir.

    manifest.json is untrusted input: it must not be able to point a removal or an overwrite at user data.
    """
    if manifest.skill is not None and skill_overlap(fs, locations, manifest.skill.dir) is not None:
        raise InstallerError("manifest_invalid", f"manifest.json names a skill dir ({manifest.skill.dir}) that is, or lies inside, the install root or user data")
    if manifest.bin_link is not None and bin_dir_overlap(fs, locations, posixpath.dirname(manifest.bin_link)) is not None:
        raise InstallerError("manifest_invalid", f"manifest.json names a bin dir ({posixpath.dirname(manifest.bin_link)}) that is, or lies inside, the install root or user data")
