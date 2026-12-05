"""The `inventory` command (contract 5): pyproject facts, import classification, bundle members, build tools.

Read-only. Nothing scanned is executed, imported or compiled: source text goes to ast.parse only, archives are
opened with zipfile and never extracted. The deterministic payload is `result`; everything that depends on the
running interpreter or the installed toolchain lives under `environment`.
"""

import ast
import base64
import csv
import email.parser
import hashlib
import importlib.machinery
import io
import json
import os
import re
import sys
import tomllib
import warnings
import zipfile
from ast import walk as iter_nodes
from importlib import metadata

from . import kinds, limits, manifest, output, walk

PYPROJECT = "pyproject.toml"
FIRST_PARTY_ROOTS = ("src", "installer", "processing", "provenance", "scripts")
TESTS_AREA = "tests"
CLASS_NAMES = ("stdlib", "first_party", "third_party")
DOT = "."


def _utf8_key(text):
    """Sort key: the UTF-8 bytes of a name; bytes that are not UTF-8 (read back as surrogates) keep their value."""
    try:
        return text.encode("utf-8", "surrogateescape")
    except UnicodeEncodeError:
        return text.encode("utf-8", "surrogatepass")


def _read_limited(path):
    """Bytes of a file, or None when it is larger than the content limit (contract 3.3)."""
    with walk.open_file(path) as handle:
        data = handle.read(limits.MAX_CONTENT_BYTES + 1)
    return None if len(data) > limits.MAX_CONTENT_BYTES else data


def _typed(value, kind, key, problems):
    """value when it has the expected type, else None and the dotted key noted in problems."""
    if value is None:
        return None
    if kind == "str" and isinstance(value, str):
        return value
    if kind == "strlist" and isinstance(value, list) and all(isinstance(item, str) for item in value):
        return list(value)
    problems.append(key)
    return None


def _pyproject_facts(data):
    problems = []
    project = data.get("project") if isinstance(data.get("project"), dict) else {}
    system = data.get("build-system") if isinstance(data.get("build-system"), dict) else {}
    find = data.get("tool", {})
    for step in ("setuptools", "packages", "find"):
        find = find.get(step, {}) if isinstance(find, dict) else {}
    optional = project.get("optional-dependencies")
    classifiers = project.get("classifiers")
    dynamic = _typed(project.get("dynamic"), "strlist", "project.dynamic", problems)
    facts = {
        "project": {
            "name": _typed(project.get("name"), "str", "project.name", problems),
            "version": _typed(project.get("version"), "str", "project.version", problems),
            "requires-python": _typed(project.get("requires-python"), "str", "project.requires-python", problems),
            "dependencies": _typed(project.get("dependencies"), "strlist", "project.dependencies", problems),
            "optional-dependencies": sorted(optional) if isinstance(optional, dict) else None,
            "dynamic": sorted(dynamic) if dynamic is not None else None,
        },
        "build-system": {
            "requires": _typed(system.get("requires"), "strlist", "build-system.requires", problems),
            "build-backend": _typed(system.get("build-backend"), "str", "build-system.build-backend", problems),
        },
        "tool.setuptools.packages.find.where": _typed(
            find.get("where") if isinstance(find, dict) else None, "strlist", "tool.setuptools.packages.find.where", problems
        ),
        "license_fields": {
            "license": "license" in project,
            "license-files": "license-files" in project,
            "classifiers-mentioning-license": isinstance(classifiers, list)
            and any(isinstance(item, str) and "License" in item for item in classifiers),
        },
    }
    facts["type_problems"] = sorted(problems)
    return facts


def read_pyproject(root, walked):
    """(facts, problem): facts is None with a short reason when the file is missing or unusable."""
    if any(entry.path == PYPROJECT for entry in walked.symlinks):
        return None, "symlink"
    if not any(record.path == PYPROJECT for record in walked.files):
        unreadable = [entry for entry in walked.unreadable if entry.path == PYPROJECT]
        return None, ("unreadable: " + unreadable[0].errno) if unreadable else "missing"
    try:
        data = _read_limited(root + "/" + PYPROJECT)
    except OSError as error:
        return None, "unreadable: " + walk.errno_name(error)
    if data is None:
        return None, "too large"
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError:
        return None, "not UTF-8"
    try:
        parsed = tomllib.loads(text)
    except tomllib.TOMLDecodeError:
        return None, "TOMLDecodeError"
    return _pyproject_facts(parsed), None


# ---- imports ----

def area_of(path):
    """Area of a relative path: its first component, `(root)` for a root file, `tests/<pkg>` below tests."""
    parts = path.split("/")
    if len(parts) == 1:
        return walk.ROOT_LABEL
    if parts[0] == TESTS_AREA and len(parts) > 2:
        return TESTS_AREA + "/" + parts[1]
    return parts[0]


def first_party_names(paths):
    """Top-level module and package names defined by .py files under the first-party roots and under tests/."""
    found = set()
    for path in paths:
        parts = path.split("/")
        if len(parts) < 2 or not path.endswith(".py") or parts[0] not in FIRST_PARTY_ROOTS + (TESTS_AREA,):
            continue
        name = parts[1][:-3] if len(parts) == 2 else parts[1]
        if name.isidentifier():
            found.add(name)
    return found


def classify_names(names, first_party, stdlib_names):
    """Sorted stdlib / first_party / third_party lists. `.` (relative) is first party; stdlib wins over first party."""
    lists = {name: [] for name in CLASS_NAMES}
    for name in names:
        if name == DOT:
            lists["first_party"].append(name)
        elif name in stdlib_names:
            lists["stdlib"].append(name)
        elif name in first_party:
            lists["first_party"].append(name)
        else:
            lists["third_party"].append(name)
    return {key: sorted(value, key=_utf8_key) for key, value in lists.items()}


def _top_level(dotted):
    return DOT if dotted.startswith(DOT) else dotted.split(".", 1)[0]


def _alias_tables(tree):
    """Names bound to the importlib or builtins modules, and to importlib.import_module, in one file."""
    modules, functions = {}, set()
    for node in iter_nodes(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                head = alias.name.split(".", 1)[0]
                if alias.asname is None and head in ("importlib", "builtins"):
                    modules[head] = head
                elif alias.asname is not None and alias.name in ("importlib", "builtins"):
                    modules[alias.asname] = alias.name
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module == "importlib":
            for alias in node.names:
                if alias.name == "import_module":
                    functions.add(alias.asname or alias.name)
    return modules, functions


def _dynamic_kind(call, modules, functions):
    """'import_module' or '__import__' when the call is one of the dynamic import forms, else None."""
    func = call.func
    if isinstance(func, ast.Name):
        if func.id == "__import__":
            return "__import__"
        return "import_module" if func.id in functions else None
    if isinstance(func, ast.Attribute) and isinstance(func.value, ast.Name):
        module = modules.get(func.value.id)
        if func.attr == "import_module" and module == "importlib":
            return "import_module"
        if func.attr == "__import__" and module in ("importlib", "builtins"):
            return "__import__"
    return None


def _first_argument(call):
    if call.args:
        return call.args[0]
    for keyword in call.keywords:
        if keyword.arg == "name":
            return keyword.value
    return None


def _scan_source(text):
    """(names, literal, nonliteral) of one source text: top-level names, [(line, name)], [line]."""
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        tree = ast.parse(text[1:] if text.startswith("\ufeff") else text)
    modules, functions = _alias_tables(tree)
    names, literal, nonliteral = set(), [], []
    for node in iter_nodes(tree):
        if isinstance(node, ast.Import):
            names.update(_top_level(alias.name) for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            names.add(DOT if node.level else _top_level(node.module or DOT))
        elif isinstance(node, ast.Call) and _dynamic_kind(node, modules, functions):
            argument = _first_argument(node)
            if isinstance(argument, ast.Constant) and isinstance(argument.value, str) and argument.value:
                literal.append((node.lineno, argument.value))
                names.add(_top_level(argument.value))
            else:
                nonliteral.append(node.lineno)
    return names, literal, nonliteral


def analyze_imports(root, walked):
    """The `imports` block of the result: counts per area, dynamic imports, failures and skipped files."""
    by_area, literal, nonliteral = {}, [], []
    failures, large, unreadable = [], [], []
    parsed = 0
    for record in walked.files:
        if record.kind != kinds.KIND_TEXT or not kinds.is_python_path(record.path):
            continue
        if record.size > limits.MAX_CONTENT_BYTES:
            large.append({"path": record.path, "size": record.size})
            continue
        try:
            data = _read_limited(os.path.join(root, record.path))
            text = data.decode("utf-8")
            names, found_literal, found_nonliteral = _scan_source(text)
        except OSError as error:
            unreadable.append({"path": record.path, "errno": walk.errno_name(error)})
            continue
        except Exception as error:  # a source that does not parse is data, not a crash: only the class name is kept
            failures.append({"path": record.path, "exception": type(error).__name__})
            continue
        parsed += 1
        counts = by_area.setdefault(area_of(record.path), {})
        for name in names:
            counts[name] = counts.get(name, 0) + 1
        literal.extend({"path": record.path, "line": line, "name": name} for line, name in found_literal)
        nonliteral.extend((record.path, line) for line in found_nonliteral)
    unreadable.extend({"path": item.path, "errno": item.errno} for item in walked.unreadable if item.path.endswith(".py"))
    return {
        "files_parsed": parsed,
        "by_area": {area: {name: by_area[area][name] for name in sorted(by_area[area], key=_utf8_key)}
                    for area in sorted(by_area, key=_utf8_key)},
        "dynamic_literal": sorted(literal, key=lambda item: (_utf8_key(item["path"]), item["line"], _utf8_key(item["name"]))),
        "dynamic_nonliteral": ["%s:%d" % item for item in sorted(nonliteral, key=lambda item: (_utf8_key(item[0]), item[1]))],
        "parse_failures": sorted(failures, key=lambda item: _utf8_key(item["path"])),
        "skipped_large": sorted(large, key=lambda item: _utf8_key(item["path"])),
        "unreadable": sorted(unreadable, key=lambda item: _utf8_key(item["path"])),
    }


def import_classification(imports, walked):
    """Per area the stdlib / first_party / third_party lists; the stdlib set is that of the running interpreter."""
    first_party = first_party_names([record.path for record in walked.files])
    stdlib_names = sys.stdlib_module_names
    return {area: classify_names(list(names), first_party, stdlib_names) for area, names in imports["by_area"].items()}


# ---- header text (metadata values are quoted, cut when long, never interpreted) ----

HEADER_LIMIT = 200
_SPACES = re.compile(r"\s+")


def header_text(value):
    """None for an absent header; else the value with white space collapsed, cut at HEADER_LIMIT with its length."""
    if value is None:
        return None
    text = _SPACES.sub(" ", str(value)).strip()
    if len(text) > HEADER_LIMIT:
        return "%s...[len=%d]" % (text[:HEADER_LIMIT], len(text))
    return text


# ---- bundle ----

EXPECTED_FILES = ("PROVENANCE.json", "SHA256SUMS", "SKILL.md")
EXPECTED_PATTERNS = ("*.pyz", "*.whl") + EXPECTED_FILES
SUMS_LINE = re.compile(r"([0-9a-f]{64})  (.+)")
RECORD_SUFFIX = ".dist-info/RECORD"
MAIN_MODULE = "__main__"
STREAM_CHUNK = 64 * 1024


def _problem_of(error):
    if isinstance(error, zipfile.BadZipFile):
        return "BadZipFile"
    if isinstance(error, OSError):
        return "unreadable: " + walk.errno_name(error)
    return type(error).__name__


def _hash_stream(handle, limit=None):
    """(sha256 hex, size, bytes or None): streams a file object; keeps the bytes only when limit is given."""
    digest = hashlib.sha256()
    size = 0
    kept = [] if limit is not None else None
    while True:
        chunk = handle.read(STREAM_CHUNK)
        if not chunk:
            break
        size += len(chunk)
        digest.update(chunk)
        if kept is not None:
            if size > limit:
                raise OverflowError("too large")
            kept.append(chunk)
    return digest.hexdigest(), size, (b"".join(kept) if kept is not None else None)


def _list_bundle(bundle):
    try:
        with os.scandir(bundle) as scanned:
            entries = [(entry.name, entry.is_symlink(), entry.is_dir(follow_symlinks=False),
                        entry.is_file(follow_symlinks=False)) for entry in scanned]
    except OSError as error:
        raise walk.Refusal("bundle cannot be listed: %s" % walk.errno_name(error))
    files, others = [], []
    for name, symlink, directory, regular in sorted(entries, key=lambda item: _utf8_key(item[0])):
        if symlink:
            others.append({"name": walk.escape_name(name), "kind": "symlink"})
        elif directory:
            others.append({"name": walk.escape_name(name), "kind": "directory"})
        elif regular:
            files.append(name)
        else:
            others.append({"name": walk.escape_name(name), "kind": "other"})
    return files, others


def _file_entry(bundle, name):
    entry = {"name": walk.escape_name(name), "size": None, "sha256": None}
    try:
        with walk.open_file(os.path.join(bundle, name)) as handle:
            entry["sha256"], entry["size"], _ = _hash_stream(handle)
    except OSError as error:
        entry["problem"] = "unreadable: " + walk.errno_name(error)
    return entry


def _read_small(bundle, name):
    """(bytes, None) or (None, problem) for a bundle file of at most the content limit."""
    try:
        with walk.open_file(os.path.join(bundle, name)) as handle:
            data = handle.read(limits.MAX_CONTENT_BYTES + 1)
    except OSError as error:
        return None, "unreadable: " + walk.errno_name(error)
    if len(data) > limits.MAX_CONTENT_BYTES:
        return None, "too large"
    return data, None


def _check_sums(bundle, files, digests):
    if "SHA256SUMS" not in files:
        return {"present": False, "lines": [], "unlisted_files": []}
    data, problem = _read_small(bundle, "SHA256SUMS")
    if problem is None:
        try:
            text = data.decode("utf-8")
        except UnicodeDecodeError:
            problem = "not UTF-8"
    if problem is not None:
        return {"present": True, "lines": [], "unlisted_files": [], "problem": problem}
    lines, listed = [], set()
    for number, raw in enumerate(text.split("\n"), 1):
        if raw == "":
            continue
        match = SUMS_LINE.fullmatch(raw)
        if match is None:
            lines.append({"line": number, "status": "malformed"})
            continue
        expected, name = match.groups()
        listed.add(name)
        actual = digests.get(name)
        if actual is None:
            status = "missing"
        else:
            status = "ok" if actual == expected else "mismatch"
        lines.append({"line": number, "name": name, "status": status, "expected": expected, "actual": actual})
    unlisted = [name for name in files if name != "SHA256SUMS" and name not in listed]
    return {"present": True, "lines": lines, "unlisted_files": [walk.escape_name(name) for name in unlisted]}


def _check_provenance(bundle, files, digests):
    if "PROVENANCE.json" not in files:
        return {"present": False, "sha256": None, "top_level_keys": None}
    found = {"present": True, "sha256": digests.get("PROVENANCE.json"), "top_level_keys": None}
    data, problem = _read_small(bundle, "PROVENANCE.json")
    if problem is None:
        try:
            parsed = json.loads(data.decode("utf-8"))
        except (UnicodeDecodeError, ValueError) as error:
            problem = "not UTF-8" if isinstance(error, UnicodeDecodeError) else type(error).__name__
        else:
            if isinstance(parsed, dict):
                found["top_level_keys"] = sorted(parsed, key=_utf8_key)
            else:
                problem = "not an object"
    if problem is not None:
        found["problem"] = problem
    return found


def _zip_members(archive, keep=()):
    """([member entries sorted by name], {name: bytes for the names in keep}); archive members are only read."""
    members, kept = [], {}
    for info in archive.infolist():
        entry = {"name": info.filename, "size": info.file_size, "sha256": None}
        try:
            if info.file_size > limits.MAX_CONTENT_BYTES:
                raise OverflowError("too large")
            with archive.open(info) as handle:
                entry["sha256"], _, data = _hash_stream(handle, limits.MAX_CONTENT_BYTES)
            if info.filename in keep:
                kept[info.filename] = data
        except OverflowError:
            entry["problem"] = "too large"
        except Exception as error:  # a damaged member is data: only the class name is kept
            entry["problem"] = _problem_of(error)
        members.append(entry)
    members.sort(key=lambda item: _utf8_key(item["name"]))
    return members, kept


def _dist_info_members(names):
    return [name for name in names if name.split("/", 1)[0].endswith(".dist-info") and not name.endswith(".dist-info/")]


def _text_lines(data):
    return [line.strip() for line in data.decode("utf-8", "replace").splitlines() if line.strip()]


def _metadata_headers(data):
    message = email.parser.Parser().parsestr(data.decode("utf-8", "replace"), headersonly=True)

    def one(key):
        return header_text(message.get(key))

    return {
        "Name": one("Name"),
        "Version": one("Version"),
        "Requires-Python": one("Requires-Python"),
        "License": one("License"),
        "License-Expression": one("License-Expression"),
        "Requires-Dist": [header_text(item) for item in (message.get_all("Requires-Dist") or [])],
        "License-Classifiers": [header_text(item) for item in (message.get_all("Classifier") or []) if "License" in item],
    }


def _check_record(members, contents):
    """record_check: every member's hash and size equals its RECORD row; RECORD itself is excluded."""
    record_names = sorted((m["name"] for m in members if m["name"].count("/") == 1 and m["name"].endswith(RECORD_SUFFIX)),
                          key=_utf8_key)
    if not record_names or record_names[0] not in contents:
        return {"present": False, "ok": False, "checked": 0, "failures": []}
    by_name, failures, counts = {}, [], {}
    for entry in members:
        counts[entry["name"]] = counts.get(entry["name"], 0) + 1
        by_name.setdefault(entry["name"], entry)
    failures.extend({"name": name, "reason": "duplicate member"} for name, count in counts.items() if count > 1)
    judged = [name for name in by_name if not name.endswith("/") and not name.endswith(RECORD_SUFFIX)]
    seen = set()
    reader = csv.reader(io.StringIO(contents[record_names[0]].decode("utf-8", "replace")))
    for row in reader:
        if not row:
            continue
        if len(row) != 3:
            failures.append({"name": "RECORD line %d" % reader.line_num, "reason": "bad row"})
            continue
        name, hash_field, size_field = row
        if name.endswith(RECORD_SUFFIX):
            continue
        entry = by_name.get(name)
        if entry is None:
            failures.append({"name": name, "reason": "missing member"})
            continue
        seen.add(name)
        if entry["sha256"] is None:
            failures.append({"name": name, "reason": "unreadable"})
        elif not hash_field:
            failures.append({"name": name, "reason": "no hash"})
        elif not hash_field.startswith("sha256="):
            failures.append({"name": name, "reason": "unsupported hash algorithm" if "=" in hash_field else "bad row"})
        else:
            raw = bytes.fromhex(entry["sha256"])
            expected = base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")
            if hash_field[len("sha256="):].rstrip("=") != expected:
                failures.append({"name": name, "reason": "hash mismatch"})
            if not size_field.isdigit() or int(size_field) != entry["size"]:
                failures.append({"name": name, "reason": "size mismatch"})
    failures.extend({"name": name, "reason": "not in RECORD"} for name in judged if name not in seen)
    failures.sort(key=lambda item: (_utf8_key(item["name"]), item["reason"]))
    return {"present": True, "ok": not failures, "checked": len(judged), "failures": failures}


def _inspect_wheel(bundle, name):
    found = {"name": walk.escape_name(name)}
    try:
        with walk.open_file(os.path.join(bundle, name)) as handle, zipfile.ZipFile(handle) as archive:
            names = [info.filename for info in archive.infolist()]
            dist_info = sorted(_dist_info_members(names), key=_utf8_key)
            wanted = {}
            for member in dist_info:
                tail = member.rsplit("/", 1)[-1]
                if member.count("/") == 1 and (tail in ("METADATA", "entry_points.txt", "top_level.txt") or tail == "RECORD"):
                    wanted.setdefault(tail, member)
            members, contents = _zip_members(archive, keep=set(wanted.values()))
    except Exception as error:  # not a readable zip: reported, never a crash
        return {"name": found["name"], "problem": _problem_of(error)}
    metadata = contents.get(wanted.get("METADATA"))
    entry_points = contents.get(wanted.get("entry_points.txt"))
    top_level = contents.get(wanted.get("top_level.txt"))
    record_members = {wanted["RECORD"]: contents[wanted["RECORD"]]} if wanted.get("RECORD") in contents else {}
    found.update({
        "member_count": len(members),
        "members": members,
        "dist_info_members": dist_info,
        "metadata": _metadata_headers(metadata) if metadata is not None else None,
        "entry_points": _text_lines(entry_points) if entry_points is not None else None,
        "top_level": _text_lines(top_level) if top_level is not None else None,
        "record_check": _check_record(members, record_members),
    })
    return found


def _member_head(name):
    head = name.split("/", 1)[0]
    if "/" not in name and head.endswith(".py"):
        head = head[:-3]
    return head


def _inspect_pyz(bundle, name, first_party):
    try:
        with walk.open_file(os.path.join(bundle, name)) as handle, zipfile.ZipFile(handle) as archive:
            members, _ = _zip_members(archive)
    except Exception as error:  # not a readable zip: reported, never a crash
        return {"name": walk.escape_name(name), "problem": _problem_of(error)}
    names = [member["name"] for member in members]
    tops = sorted({item.split("/", 1)[0] for item in names}, key=_utf8_key)
    foreign = [item for item in names if _member_head(item) not in first_party]
    return {
        "name": walk.escape_name(name),
        "member_count": len(members),
        "members": members,
        "has_main": MAIN_MODULE + ".py" in names,
        "top_level_names": tops,
        "non_first_party_members": foreign,
    }


def inspect_bundle(bundle, first_party):
    """The `bundle` block: files, SHA256SUMS check, PROVENANCE.json keys, wheel and zipapp members. Read-only."""
    files, others = _list_bundle(bundle)
    entries = [_file_entry(bundle, name) for name in files]
    digests = {name: entry["sha256"] for name, entry in zip(files, entries) if entry["sha256"] is not None}
    wheels = [name for name in files if name.endswith(".whl")]
    zipapps = [name for name in files if name.endswith(".pyz")]
    chosen = set(wheels[:1] + zipapps[:1]) | set(EXPECTED_FILES)
    missing = [pattern for pattern, present in (
        ("*.pyz", bool(zipapps)), ("*.whl", bool(wheels)), ("PROVENANCE.json", "PROVENANCE.json" in files),
        ("SHA256SUMS", "SHA256SUMS" in files), ("SKILL.md", "SKILL.md" in files)) if not present]
    return {
        "files": entries,
        "other_entries": others,
        "expected_missing": missing,
        "extra_files": [walk.escape_name(name) for name in files if name not in chosen],
        "sha256sums_check": _check_sums(bundle, files, digests),
        "provenance_json": _check_provenance(bundle, files, digests),
        "wheel": _inspect_wheel(bundle, wheels[0]) if wheels else None,
        "pyz": _inspect_pyz(bundle, zipapps[0], set(first_party) | {MAIN_MODULE}) if zipapps else None,
    }


# ---- installed distributions and build tools (environment) ----

BUILD_TOOLS = ("pip", "setuptools", "wheel")
INTERPRETER_LICENCE = "not read by this tool"
METADATA_DIR_SUFFIXES = (".dist-info", ".egg-info")


def _normalized(name):
    return re.sub(r"[-_.]+", "-", name).lower() if name else ""


def _distribution_record(dist):
    try:
        meta = dist.metadata
        classifiers = meta.get_all("Classifier") or []
        return {
            "name": header_text(meta.get("Name")),
            "version": header_text(meta.get("Version")),
            "license": header_text(meta.get("License")),
            "license_expression": header_text(meta.get("License-Expression")),
            "license_classifiers": [header_text(item) for item in classifiers if "License" in item],
        }
    except Exception:  # unreadable metadata is listed as an empty record, never guessed
        return {"name": None, "version": None, "license": None, "license_expression": None, "license_classifiers": []}


def _record_order(record):
    return ((record["name"] or "").lower(), record["name"] or "", record["version"] or "")


def _dedupe(records):
    """The records without exact repeats, in their order (the same directory can be on a search path twice)."""
    seen, kept = set(), []
    for record in records:
        marker = json.dumps(record, sort_keys=True)
        if marker not in seen:
            seen.add(marker)
            kept.append(record)
    return kept


def read_distributions(search_path=None):
    """Every distribution visible to importlib.metadata on search_path (None = sys.path), read from its METADATA."""
    kwargs = {} if search_path is None else {"path": list(search_path)}
    return _dedupe(sorted([_distribution_record(dist) for dist in metadata.distributions(**kwargs)], key=_record_order))


def build_tools(distributions):
    """The distributions named pip, setuptools or wheel, and the names that are not installed."""
    found = [record for record in distributions if _normalized(record["name"]) in BUILD_TOOLS]
    present = {_normalized(record["name"]) for record in found}
    return {"found": found, "not_installed": [name for name in BUILD_TOOLS if name not in present]}


def _setuptools_directory(search_path):
    spec = importlib.machinery.PathFinder.find_spec("setuptools", None if search_path is None else list(search_path))
    locations = list(spec.submodule_search_locations or []) if spec is not None else []
    return locations[0] if locations else None


def vendored_distributions(search_path=None):
    """*.dist-info and *.egg-info directories under the installed setuptools package, read like any distribution."""
    top = _setuptools_directory(search_path)
    if top is None or not os.path.isdir(top):
        return []
    parents = set()
    for directory, names, _ in os.walk(top, followlinks=False):
        names.sort()
        for name in list(names):
            if os.path.islink(os.path.join(directory, name)):
                names.remove(name)
            elif name.endswith(METADATA_DIR_SUFFIXES):
                parents.add(directory)
                names.remove(name)
    found = []
    for parent in sorted(parents):
        location = "setuptools/" + os.path.relpath(parent, top).replace(os.sep, "/") if parent != top else "setuptools"
        for dist in metadata.distributions(path=[parent]):
            record = _distribution_record(dist)
            record["location"] = location
            found.append(record)
    return sorted(_dedupe(found), key=lambda item: _record_order(item) + (item["location"],))


def interpreter_record():
    triple = "%d.%d.%d" % tuple(sys.version_info[:3])
    return {"implementation": sys.implementation.name, "version": triple, "license": INTERPRETER_LICENCE}


# ---- tree summary (same rules as the manifest command) ----

def license_named_files(walked):
    named = [record.path for record in walked.files if kinds.is_license_named(record.path)]
    named += [entry.path for entry in walked.symlinks if kinds.is_license_named(entry.path)]
    return sorted(named, key=_utf8_key)


def manifest_summary(walked):
    counts = {kinds.KIND_TEXT: 0, kinds.KIND_EMPTY: 0, kinds.KIND_BINARY: 0}
    for record in walked.files:
        counts[record.kind] += 1
    counts[kinds.KIND_SYMLINK] = len(walked.symlinks)
    entries = [{"path": record.path, "sha256": record.sha256} for record in walked.files]
    return {"tree_digest": manifest.compute_tree_digest(entries), "file_count": len(walked.files), "kinds": counts}


def build_parts(root, bundle=None, search_path=None):
    """(result, environment) for the inventory of root; search_path overrides sys.path for metadata lookups."""
    walked = walk.walk_tree(root)
    result = {}
    facts, problem = read_pyproject(root, walked)
    result["pyproject"] = facts
    if facts is None:
        result["pyproject_problem"] = problem
    result["imports"] = analyze_imports(root, walked)
    result["license_named_files"] = license_named_files(walked)
    result["manifest_summary"] = manifest_summary(walked)
    distributions = read_distributions(search_path)
    environment = {
        "interpreter": interpreter_record(),
        "import_classification": import_classification(result["imports"], walked),
        "distributions": distributions,
        "build_tools": build_tools(distributions),
        "vendored_distributions": vendored_distributions(search_path),
    }
    if bundle is not None:
        result["bundle"] = inspect_bundle(bundle, first_party_names([record.path for record in walked.files]))
    return result, environment


def build_envelope(root, bundle=None, search_path=None):
    """The output envelope of the inventory; inputs hold the base names of the root and the bundle only."""
    result, environment = build_parts(root, bundle, search_path)
    inputs = {"root": manifest.root_label(root), "bundle": manifest.root_label(bundle) if bundle is not None else None}
    return output.build_envelope("inventory", inputs, result, environment)


def run(args):
    """Entry point registered in cli.HANDLERS: check the paths, build, write, print one line per file."""
    root = walk.check_root(args.root)
    bundle = walk.check_root(args.bundle) if args.bundle is not None else None
    out = walk.check_out(args.out, [root] + ([bundle] if bundle is not None else []))
    envelope = build_envelope(root, bundle)
    output.print_lines(output.write_outputs(out, "inventory", envelope))
    return 0
