"""The `manifest` command (contract 4): the tree anchor. Read-only."""

import hashlib
import os

from . import kinds, output, walk

RESULT_KEYS = (
    "tree_digest", "file_count", "byte_count", "files", "by_area", "kinds", "assets", "excluded", "symlinks",
    "odd_names", "unreadable", "license_named_files",
)


def compute_tree_digest(files):
    """sha256 of one line '<sha256>  ./<path>' per file in order; the same bytes as the GNU recipe TD."""
    text = "".join("%s  ./%s\n" % (entry["sha256"], entry["path"]) for entry in files)
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _area(path):
    return path.split("/", 1)[0] if "/" in path else walk.ROOT_LABEL


def _by_area(records):
    areas = {}
    for record in records:
        area = areas.setdefault(
            _area(record.path), {"files": 0, "bytes": 0, "python_files": 0, "python_lines": 0, "text_lines": 0}
        )
        area["files"] += 1
        area["bytes"] += record.size
        if kinds.is_python_path(record.path):
            area["python_files"] += 1
            if record.kind == kinds.KIND_TEXT:
                area["python_lines"] += record.lines
        if record.kind == kinds.KIND_TEXT:
            area["text_lines"] += record.lines
    return {name: areas[name] for name in sorted(areas, key=lambda item: item.encode("utf-8"))}


def build_result(root):
    walked = walk.walk_tree(root)
    files = []
    for record in walked.files:
        entry = {"path": record.path, "sha256": record.sha256, "size": record.size, "kind": record.kind}
        if record.kind == kinds.KIND_TEXT:
            entry["lines"] = record.lines
        files.append(entry)
    counts = {kinds.KIND_TEXT: 0, kinds.KIND_EMPTY: 0, kinds.KIND_BINARY: 0}
    for record in walked.files:
        counts[record.kind] += 1
    counts[kinds.KIND_SYMLINK] = len(walked.symlinks)
    assets = {name: [] for name in kinds.ASSET_CLASSES}
    for record in walked.files:
        found = kinds.asset_class(record.path, record.kind)
        if found is not None:
            assets[found].append(record.path)
    named = [record.path for record in walked.files if kinds.is_license_named(record.path)]
    named += [entry.path for entry in walked.symlinks if kinds.is_license_named(entry.path)]
    return {
        "tree_digest": compute_tree_digest(files),
        "file_count": len(files),
        "byte_count": sum(record.size for record in walked.files),
        "files": files,
        "by_area": _by_area(walked.files),
        "kinds": counts,
        "assets": assets,
        "excluded": dict(walked.excluded),
        "symlinks": [{"path": entry.path, "target": entry.target} for entry in walked.symlinks],
        "odd_names": list(walked.odd_names),
        "unreadable": [{"path": entry.path, "errno": entry.errno} for entry in walked.unreadable],
        "license_named_files": sorted(named, key=lambda item: item.encode("utf-8")),
    }


def root_label(root):
    """The inputs label of a root: its real base name, never a path."""
    return os.path.basename(os.path.realpath(root)) or "(filesystem root)"


def build_envelope(root):
    return output.build_envelope("manifest", {"root": root_label(root)}, build_result(root))


def run(args):
    """Entry point registered in cli.HANDLERS: check the paths, build, write, print one line per file."""
    root = walk.check_root(args.root)
    out = walk.check_out(args.out, [root])
    envelope = build_envelope(root)
    output.print_lines(output.write_outputs(out, "manifest", envelope))
    return 0
