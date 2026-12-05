"""Release-bundle builder and verifier (P2.4a, WV2-7; stdlib only; an outer-layer tool, not part of the wheel).

    release_bundle.py build --out DIR --source-date-epoch N
    release_bundle.py verify BUNDLE_DIR [--source-root DIR]
    release_bundle.py check-sdist-rebuild BUNDLE_DIR

`build` writes exactly six files into a new or empty DIR outside the repository: the pure wheel, the sdist, the
installer zipapp `second-brain-installer.pyz`, `SKILL.md`, `SHA256SUMS` and `PROVENANCE.json`. It never publishes,
signs, uploads or installs anything, never touches the network and never runs the installer. `verify` re-checks a
bundle with the standard library only. `check-sdist-rebuild` is informational and not part of `verify`: it rebuilds
the wheel offline from the sdist and lists every difference from the bundle wheel; it runs the setuptools build on the
sdist content (so run it only on a bundle you built or trust), whereas `verify` runs nothing. The bundle is private:
`release_status` is always "private-blocked".

Exit status: 0 ok, 1 build failed, verification failed or (check-sdist-rebuild) a difference or no run, 2 refused
(bad arguments or unsafe paths).
"""

import argparse
import base64
import collections
import csv
import hashlib
import importlib.metadata
import io
import json
import os
import platform
import re
import shutil
import stat
import struct
import subprocess
import sys
import tarfile
import tempfile
import time
import tomllib
import zipfile
import zlib
from email.parser import Parser

SCHEMA_VERSION = 2  # WV2-7: the sdist is a fourth artifact and reproducibility gained sdist_sha256_identical
ARTIFACT_ROLES = ("wheel", "sdist", "zipapp", "skill")
BUNDLE_FILE_COUNT = 6  # wheel, sdist, zipapp, SKILL.md, SHA256SUMS, PROVENANCE.json
SUMS_COVERED_COUNT = 5  # every bundle file but SHA256SUMS itself
MIN_EPOCH = 315532800  # 1980-01-01T00:00:00Z, the first moment a zip timestamp can hold
MAX_EPOCH = 4354819198  # 2107-12-31T23:59:58Z, the last (2-second-resolution) moment a zip timestamp can hold
BUILD_UMASK = 0o022
RELEASE_STATUS = "private-blocked"
RELEASE_STATUS_REASON = ("signing, builder policy, independent rebuild, publication channel and release approval "
                         "are not done; no public release is authorized")
NON_CLAIMS = (
    "not signed",
    "no SLSA level",
    "licensed under the MIT licence by the owner's choice; no legal opinion; contributions are welcome; no contribution policy (DCO or CLA) is defined yet",
    "provenance and dependency review is an owner-accepted evidence review with named limits; "
    "no claim that the project is clean, safe or approved",
    "no independent rebuild",
    "no support claim",
)
PYZ_NAME = "second-brain-installer.pyz"
SKILL_NAME = "SKILL.md"
SUMS_NAME = "SHA256SUMS"
PROVENANCE_NAME = "PROVENANCE.json"
SKILL_SOURCE = "adapters/hermes/skills/second-brain/SKILL.md"
INSTALLER_SOURCE = "installer/sb_installer"
# hotspot: the WV2-6 (licence, metadata) edits of this script are the small named functions marked "WV2-6" below.
LICENSE_NAME = "LICENSE"
LICENSE_SHA256 = "5732b02766863ea7514753783ca8d60f2a6df51d4a53cd30d598c983dbde836e"  # sha256 of the owner's MIT LICENSE text
SKILL_MIRROR_SOURCE = "src/hermes_second_brain/skill_data/SKILL.md"  # byte mirror of SKILL_SOURCE (contract section 2)
WHEEL_SOURCE_FILES = ("pyproject.toml", "README.md", LICENSE_NAME)
WHEEL_SOURCE_TREE = "src"
EXCLUDED_NAMES = frozenset({"__pycache__", ".git", "build", "dist", ".venv"})
PIP_TIMEOUT_SECONDS = 300
# The one build configuration check-sdist-rebuild will run (the [build-system] table of pyproject.toml, nothing else).
SDIST_BUILD_SYSTEM = {"requires": ["setuptools>=77"], "build-backend": "setuptools.build_meta"}
REBUILD_WARNING = ("It runs the setuptools build on the content of the sdist, which can execute code from the package sources, "
                   "so run it only on a bundle you built or trust; verify runs nothing.")
EXIT_OK, EXIT_FAIL, EXIT_REFUSED = 0, 1, 2
HASHLIB_CHUNK = 1 << 16


class Refused(Exception):
    """Bad arguments or unsafe paths: exit status 2."""


class BuildFailure(Exception):
    """The build could not produce a bundle: exit status 1."""


class Malformed(Exception):
    """A checksum text that is not in the one accepted shape."""


def sha256_bytes(data):
    return hashlib.sha256(data).hexdigest()


def sha256_file(path):
    digest = hashlib.sha256()
    with open(path, "rb") as stream:
        for block in iter(lambda: stream.read(HASHLIB_CHUNK), b""):
            digest.update(block)
    return digest.hexdigest()


def parse_epoch(text):
    if not re.fullmatch(r"[0-9]+", text):
        raise Refused("--source-date-epoch must be a non-negative integer, got %r" % text)
    value = int(text)
    if value < MIN_EPOCH:
        raise Refused("--source-date-epoch must be at least %d (1980-01-01, the first zip timestamp)" % MIN_EPOCH)
    if value > MAX_EPOCH:
        raise Refused("--source-date-epoch must be at most %d (2107-12-31, the last zip timestamp)" % MAX_EPOCH)
    return value


def parse_requires_python(spec):
    match = re.fullmatch(r">=([0-9]+)\.([0-9]+)", spec)
    if not match:
        raise Refused("unsupported requires-python specifier %r (only '>=X.Y' is understood)" % spec)
    return int(match.group(1)), int(match.group(2))


def python_meets(version_info, minimum):
    return tuple(version_info[:2]) >= tuple(minimum)


_WHEEL_COMMAND_HEAD = ["-m", "pip", "wheel", "--no-deps", "--no-build-isolation", "--no-index"]


def wheel_command(python, out_dir, source_dir, ignore_requires_python):
    flags = ["--ignore-requires-python"] if ignore_requires_python else []
    return [python] + _WHEEL_COMMAND_HEAD + flags + ["-w", out_dir, source_dir]


def recorded_wheel_command(ignore_requires_python):
    return wheel_command("{python}", "{wheel_out}", "{source_copy}", ignore_requires_python)


def sums_text(digests):
    return "".join("%s  %s\n" % (digests[name], name) for name in sorted(digests, key=lambda n: n.encode("utf-8")))


_SUMS_LINE = re.compile(r"([0-9a-f]{64})  ([^\s/*][^\s/]*)")


def parse_sums(text):
    if not text.endswith("\n") or "\r" in text:
        raise Malformed("SHA256SUMS must use LF line ends and end with a newline")
    digests = {}
    names = []
    for number, line in enumerate(text[:-1].split("\n"), start=1):
        match = _SUMS_LINE.fullmatch(line)
        if not match:
            raise Malformed("SHA256SUMS line %d is not '<64 lowercase hex><two spaces><bare name>'" % number)
        digest, name = match.groups()
        if name in digests:
            raise Malformed("SHA256SUMS lists %s more than once" % name)
        digests[name] = digest
        names.append(name)
    if names != sorted(names, key=lambda n: n.encode("utf-8")):
        raise Malformed("SHA256SUMS lines are not sorted bytewise by name")
    return digests


def tree_digest(entries):
    lines = "".join("%s\0%s\n" % (path, entries[path]) for path in sorted(entries, key=lambda p: p.encode("utf-8")))
    return sha256_bytes(lines.encode("utf-8"))


# --------------------------------------------------------------------------------------------------------------
# Staging: clean copies of exactly the allowlisted sources
# --------------------------------------------------------------------------------------------------------------

class Staged:
    """Two clean trees: `wheel_dir` (pyproject.toml, README.md, LICENSE, src/**/*.py, the skill data file) and `payload_dir` (installer + skill file).

    `digests` maps every staged file to its sha256, keyed by its path relative to the repository root.
    """

    def __init__(self, wheel_dir, payload_dir, digests):
        self.wheel_dir = wheel_dir
        self.payload_dir = payload_dir
        self.digests = digests


def _is_excluded(name):
    return name in EXCLUDED_NAMES or name.endswith(".pyc") or name.endswith(".egg-info")


def _copy_file(source, destination, relative, digests):
    if os.path.islink(source):
        raise BuildFailure("source %s is a symbolic link; refusing to follow it" % relative)
    if not os.path.isfile(source):
        raise BuildFailure("source %s is missing or not a regular file" % relative)
    os.makedirs(os.path.dirname(destination), exist_ok=True)
    shutil.copyfile(source, destination)
    os.chmod(destination, 0o644)
    digests[relative] = sha256_file(destination)


def _copy_tree(repo_root, relative_root, stage_root, digests, only_python=False):
    source_root = os.path.join(repo_root, *relative_root.split("/"))
    if not os.path.isdir(source_root) or os.path.islink(source_root):
        raise BuildFailure("source directory %s is missing or a symbolic link" % relative_root)
    for directory, subdirectories, files in os.walk(source_root):
        subdirectories[:] = sorted(name for name in subdirectories if not _is_excluded(name))
        for name in sorted(files):
            source = os.path.join(directory, name)
            relative = os.path.relpath(source, repo_root).replace(os.sep, "/")
            if _is_excluded(name) or (only_python and not name.endswith(".py")):
                continue
            _copy_file(source, os.path.join(stage_root, *relative.split("/")), relative, digests)
        for name in subdirectories:
            if os.path.islink(os.path.join(directory, name)):
                raise BuildFailure("source %s is a symbolic link; refusing to follow it"
                                   % os.path.relpath(os.path.join(directory, name), repo_root).replace(os.sep, "/"))


def _normalise_directory_modes(root):
    for directory, _, _ in os.walk(root):
        os.chmod(directory, 0o755)


def stage_sources(repo_root, stage_root):
    wheel_dir = os.path.join(stage_root, "wheel-input")
    payload_dir = os.path.join(stage_root, "payload")
    os.makedirs(wheel_dir, mode=0o755, exist_ok=True)
    os.makedirs(payload_dir, mode=0o755, exist_ok=True)
    digests = {}
    for relative in WHEEL_SOURCE_FILES:
        _copy_file(os.path.join(repo_root, relative), os.path.join(wheel_dir, relative), relative, digests)
    _copy_tree(repo_root, WHEEL_SOURCE_TREE, wheel_dir, digests, only_python=True)
    _copy_file(os.path.join(repo_root, *SKILL_MIRROR_SOURCE.split("/")), os.path.join(wheel_dir, *SKILL_MIRROR_SOURCE.split("/")),
               SKILL_MIRROR_SOURCE, digests)  # WV2-7: the one non-Python file of src/ is named, not found by walking
    _copy_tree(repo_root, INSTALLER_SOURCE, payload_dir, digests, only_python=True)
    _copy_file(os.path.join(repo_root, *SKILL_SOURCE.split("/")), os.path.join(payload_dir, *SKILL_SOURCE.split("/")),
               SKILL_SOURCE, digests)
    for root in (wheel_dir, payload_dir):
        _normalise_directory_modes(root)
    return Staged(wheel_dir, payload_dir, digests)


# --------------------------------------------------------------------------------------------------------------
# The installer zipapp: an own deterministic writer (zipapp -m/-c stamp the time and follow filesystem order)
# --------------------------------------------------------------------------------------------------------------

PYZ_SHEBANG = b"#!/usr/bin/env python3\n"
PYZ_PACKAGE = "sb_installer"
PYZ_MAIN = "__main__.py"
PYZ_MAIN_SOURCE = '''import sys

if sys.version_info < (3, 12):
    sys.stderr.write("second-brain-installer requires CPython 3.12 or newer; this interpreter is %d.%d.%d\\n"
                     % tuple(sys.version_info[:3]))
    sys.exit(3)

from sb_installer.cli import main

if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
'''


def pyz_main_source():
    return PYZ_MAIN_SOURCE


def zip_date_time(epoch):
    stamp = time.gmtime(epoch)
    return (stamp.tm_year, stamp.tm_mon, stamp.tm_mday, stamp.tm_hour, stamp.tm_min, stamp.tm_sec - stamp.tm_sec % 2)


def _pyz_members(payload_dir):
    members = {PYZ_MAIN: pyz_main_source().encode("utf-8")}
    package_root = os.path.join(payload_dir, *INSTALLER_SOURCE.split("/"))
    for directory, subdirectories, files in os.walk(package_root):
        subdirectories[:] = sorted(name for name in subdirectories if not _is_excluded(name))
        for name in files:
            if not name.endswith(".py") or _is_excluded(name):
                continue
            path = os.path.join(directory, name)
            relative = os.path.relpath(path, os.path.dirname(package_root)).replace(os.sep, "/")
            with open(path, "rb") as stream:
                members[relative] = stream.read()
    return members


def build_pyz(payload_dir, epoch):
    members = _pyz_members(payload_dir)
    buffer = io.BytesIO()
    buffer.write(PYZ_SHEBANG)
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_STORED) as archive:
        for name in sorted(members, key=lambda n: n.encode("utf-8")):
            info = zipfile.ZipInfo(name, date_time=zip_date_time(epoch))
            info.compress_type = zipfile.ZIP_STORED
            info.create_system = 3
            info.external_attr = 0o100644 << 16
            archive.writestr(info, members[name])
    return buffer.getvalue()


# --------------------------------------------------------------------------------------------------------------
# Building
# --------------------------------------------------------------------------------------------------------------

WHEEL_FILE_PATTERN = re.compile(r"(?P<dist>[A-Za-z0-9_]+)-(?P<version>[0-9][0-9A-Za-z.+!_]*)-py3-none-any\.whl")
DIFFERENCE_DIGEST_CHARS = 12
REPRODUCIBILITY_SCOPE = ("two clean copies built one after the other by this process, same toolchain, same builder; "
                         "cross-toolchain and cross-host equality is not tested and not claimed")
SOURCE_TREE_ALGORITHM = "sha256 of sorted 'relpath NUL sha256 LF' lines"


def run_command(argv, env, timeout):
    try:
        return subprocess.run(argv, env=env, capture_output=True, text=True, timeout=timeout, check=False,
                              stdin=subprocess.DEVNULL)
    except subprocess.TimeoutExpired:
        raise BuildFailure("pip wheel timed out after %d seconds" % timeout) from None
    except OSError as error:
        raise BuildFailure("pip wheel could not be started: %s" % error.strerror) from None


def child_environment(work_dir, epoch):
    home = os.path.join(work_dir, "home")
    scratch = os.path.join(work_dir, "tmp")
    for path in (home, scratch):
        os.makedirs(path, mode=0o700, exist_ok=True)
    return {
        "PATH": os.environ.get("PATH", os.defpath),
        "HOME": home,
        "TMPDIR": scratch,
        "SOURCE_DATE_EPOCH": str(epoch),
        "PIP_CONFIG_FILE": os.devnull,
        "PIP_DISABLE_PIP_VERSION_CHECK": "1",
        "PYTHONDONTWRITEBYTECODE": "1",
    }


def check_out_dir(repo_root, out_dir):
    if not out_dir:
        raise Refused("--out must not be empty")
    real_out = os.path.realpath(out_dir)
    real_repo = os.path.realpath(repo_root)
    if real_out == real_repo or real_out.startswith(real_repo + os.sep):
        raise Refused("--out must not be inside the repository")
    if os.path.islink(out_dir):
        raise Refused("--out must not be a symbolic link")
    if os.path.lexists(out_dir) and not os.path.isdir(out_dir):
        raise Refused("--out exists and is not a directory")
    if os.path.isdir(out_dir) and os.listdir(out_dir):
        raise Refused("--out is not empty")


def read_project(repo_root):
    try:
        with open(os.path.join(repo_root, "pyproject.toml"), "rb") as stream:
            project = tomllib.load(stream)["project"]
        return parse_requires_python(project["requires-python"])
    except (OSError, KeyError, tomllib.TOMLDecodeError) as error:
        raise Refused("pyproject.toml is unreadable or lacks project.requires-python (%s)" % type(error).__name__)


class BuiltOnce:
    def __init__(self, wheel_name, wheel_bytes, pyz_bytes, skill_bytes, digests, licence_bytes=b"", sdist_name="", sdist_bytes=b""):
        self.wheel_name = wheel_name
        self.wheel_bytes = wheel_bytes
        self.sdist_name = sdist_name
        self.sdist_bytes = sdist_bytes
        self.pyz_bytes = pyz_bytes
        self.skill_bytes = skill_bytes
        self.digests = digests
        self.licence_bytes = licence_bytes


def _read(path):
    with open(path, "rb") as stream:
        return stream.read()


def build_once(repo_root, work_dir, epoch, runner, python, ignore_requires_python):
    staged = stage_sources(repo_root, os.path.join(work_dir, "stage"))
    wheel_out = os.path.join(work_dir, "wheel-out")
    os.makedirs(wheel_out)
    argv = wheel_command(python, wheel_out, staged.wheel_dir, ignore_requires_python)
    finished = runner(argv, child_environment(work_dir, epoch), PIP_TIMEOUT_SECONDS)
    if finished.returncode != 0:
        tail = (finished.stderr or "").strip()[-1500:]
        raise BuildFailure("pip wheel failed (exit status %s): %s" % (finished.returncode, tail))
    wheels = sorted(name for name in os.listdir(wheel_out) if name.endswith(".whl"))
    if len(wheels) != 1:
        raise BuildFailure("pip wheel did not write exactly one wheel (found %d)" % len(wheels))
    skill_path = os.path.join(staged.payload_dir, *SKILL_SOURCE.split("/"))
    wheel_bytes = _read(os.path.join(wheel_out, wheels[0]))
    sdist_name, sdist = sdist_for_wheel(staged.wheel_dir, wheel_bytes, epoch)
    return BuiltOnce(wheels[0], wheel_bytes, build_pyz(staged.payload_dir, epoch), _read(skill_path), staged.digests,
                     _read(os.path.join(staged.wheel_dir, LICENSE_NAME)), sdist_name, sdist)


def sdist_for_wheel(wheel_dir, wheel_bytes, epoch):
    """WV2-7: (file name, bytes) of the sdist of the staged sources; its PKG-INFO is the wheel's METADATA byte for byte."""
    version = wheel_identity(wheel_bytes)[1]
    if not version or not SDIST_FILE_PATTERN.fullmatch(sdist_file_name(version)):
        raise BuildFailure("the wheel version %r cannot be the version of an sdist file name" % (version,))
    files = collect_sdist_sources(wheel_dir)
    files[SDIST_PKG_INFO] = wheel_metadata(wheel_bytes)
    return sdist_file_name(version), build_sdist(version, files, epoch)


def check_skill_mirror(repo_root):
    """WV2-6: the packaged skill (SKILL_MIRROR_SOURCE) must be a byte copy of the adapter file, else BuildFailure."""
    try:
        mirror = _read(os.path.join(repo_root, *SKILL_MIRROR_SOURCE.split("/")))
    except OSError:
        raise BuildFailure("%s is missing or unreadable; it must be a byte copy of %s" % (SKILL_MIRROR_SOURCE, SKILL_SOURCE)) from None
    try:
        adapter = _read(os.path.join(repo_root, *SKILL_SOURCE.split("/")))
    except OSError:
        raise BuildFailure("%s is missing or unreadable" % SKILL_SOURCE) from None
    if mirror != adapter:
        raise BuildFailure("%s differs from %s: edit the adapter file, copy it to the mirror and update SKILL_SHA256"
                           % (SKILL_MIRROR_SOURCE, SKILL_SOURCE))


def check_license_source(repo_root):
    """WV2-6: LICENSE must exist and be the pinned MIT text (LICENSE_SHA256), else BuildFailure."""
    try:
        data = _read(os.path.join(repo_root, LICENSE_NAME))
    except OSError:
        raise BuildFailure("source %s is missing or unreadable" % LICENSE_NAME) from None
    if sha256_bytes(data) != LICENSE_SHA256:
        raise BuildFailure("%s is not the pinned MIT licence text (sha256 %s, pinned %s); change LICENSE and "
                           "LICENSE_SHA256 together" % (LICENSE_NAME, sha256_bytes(data)[:DIFFERENCE_DIGEST_CHARS],
                                                        LICENSE_SHA256[:DIFFERENCE_DIGEST_CHARS]))


def check_wheel_licence_member(wheel_bytes, licence_bytes):
    """WV2-6: the built wheel holds exactly one <dist-info>/licenses/LICENSE and it equals the staged LICENSE.

    setuptools only warns when a license-files pattern matches nothing, so the build must check it itself.
    """
    try:
        with zipfile.ZipFile(io.BytesIO(wheel_bytes)) as archive:
            found = [n for n in archive.namelist() if re.fullmatch(r"[^/]+\.dist-info/" + re.escape(DIST_INFO_LICENSE), n)]
            data = archive.read(found[0]) if len(found) == 1 else None
    except zipfile.BadZipFile:
        raise BuildFailure("the built wheel is not a readable zip archive") from None
    if data is None:
        raise BuildFailure("the built wheel has no single dist-info/%s member (found %d)" % (DIST_INFO_LICENSE, len(found)))
    if data != licence_bytes:
        raise BuildFailure("the wheel's dist-info/%s differs from the staged %s" % (DIST_INFO_LICENSE, LICENSE_NAME))


def _zip_members(data):
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            return {info.filename: (archive.read(info), info.date_time, info.external_attr) for info in archive.infolist()}
    except zipfile.BadZipFile:
        return None


def describe_difference(label, first, second):
    text = "%s: sha256 %s vs %s" % (label, sha256_bytes(first)[:DIFFERENCE_DIGEST_CHARS],
                                    sha256_bytes(second)[:DIFFERENCE_DIGEST_CHARS])
    members = [_zip_members(first), _zip_members(second)]
    if None in members:
        return text
    names = sorted(set(members[0]) | set(members[1]))
    differing = [name for name in names if members[0].get(name) != members[1].get(name)]
    if differing:
        return "%s; differing members: %s" % (text, ", ".join(differing))
    return text + "; every member is equal, only the container differs"


def compare_builds(first, second):
    wheel_same = first.wheel_bytes == second.wheel_bytes
    sdist_same = first.sdist_bytes == second.sdist_bytes
    pyz_same = first.pyz_bytes == second.pyz_bytes
    differences = []
    if not wheel_same:
        differences.append(describe_difference("wheel", first.wheel_bytes, second.wheel_bytes))
    if not sdist_same:
        differences.append(describe_difference("sdist", first.sdist_bytes, second.sdist_bytes))
    if not pyz_same:
        differences.append(describe_difference("zipapp", first.pyz_bytes, second.pyz_bytes))
    return {
        "builds_compared": 2,
        "wheel_sha256_identical": wheel_same,
        "sdist_sha256_identical": sdist_same,
        "pyz_sha256_identical": pyz_same,
        "scope": REPRODUCIBILITY_SCOPE,
        "difference": "; ".join(differences) if differences else None,
    }


def wheel_metadata(wheel_bytes):
    """The bytes of the METADATA member of a wheel; BuildFailure when it cannot be read."""
    try:
        with zipfile.ZipFile(io.BytesIO(wheel_bytes)) as archive:
            names = [n for n in archive.namelist() if n.endswith(".dist-info/METADATA")]
            return archive.read(names[0])
    except (zipfile.BadZipFile, IndexError, KeyError):
        raise BuildFailure("the built wheel has no readable METADATA") from None


def wheel_identity(wheel_bytes):
    """(name, version) from the METADATA member of a wheel; BuildFailure when it cannot be read."""
    try:
        headers = Parser().parsestr(wheel_metadata(wheel_bytes).decode("utf-8"))
        return headers["Name"], headers["Version"]
    except (KeyError, UnicodeDecodeError):
        raise BuildFailure("the built wheel has no readable METADATA") from None


def _distribution_version(name):
    try:
        return importlib.metadata.version(name)
    except importlib.metadata.PackageNotFoundError:
        return None


def toolchain_facts():
    return {
        "implementation": platform.python_implementation(),
        "python": platform.python_version(),
        "setuptools": _distribution_version("setuptools"),
        "wheel": _distribution_version("wheel"),
        "pip": _distribution_version("pip"),
    }


def make_provenance(built, reproducibility, epoch, meets_requires):
    name, version = wheel_identity(built.wheel_bytes)
    files = {"wheel": (built.wheel_name, built.wheel_bytes), "sdist": (built.sdist_name, built.sdist_bytes),
             "zipapp": (PYZ_NAME, built.pyz_bytes), "skill": (SKILL_NAME, built.skill_bytes)}
    checked = (reproducibility["wheel_sha256_identical"] and reproducibility["sdist_sha256_identical"]
               and reproducibility["pyz_sha256_identical"])
    return {
        "schema_version": SCHEMA_VERSION,
        "release_status": RELEASE_STATUS,
        "release_status_reason": RELEASE_STATUS_REASON,
        "package": {"name": name, "version": version},
        "artifacts": [{"role": role, "name": file_name, "sha256": sha256_bytes(data), "size_bytes": len(data)}
                      for role, (file_name, data) in files.items()],
        "source": {"tree_digest_algorithm": SOURCE_TREE_ALGORITHM, "tree_sha256": tree_digest(built.digests),
                   "file_count": len(built.digests), "vcs_revision": None},
        "build": {
            "source_date_epoch": epoch,
            "umask": "%03o" % BUILD_UMASK,
            "command": recorded_wheel_command(not meets_requires),
            "build_python_meets_requires": meets_requires,
            "toolchain": toolchain_facts(),
            "builder_platform": {"system": platform.system(), "machine": platform.machine()},
        },
        "reproducibility": reproducibility,
        "reproducible_build_checked": checked,
        "non_claims": list(NON_CLAIMS),
    }


def provenance_bytes(record):
    return (json.dumps(record, indent=2, sort_keys=True) + "\n").encode("utf-8")


def _write_outputs(out_dir, files):
    created_dir = not os.path.isdir(out_dir)
    os.makedirs(out_dir, exist_ok=True)
    written = []
    try:
        for name, (data, mode) in files.items():
            path = os.path.join(out_dir, name)
            with open(path, "wb") as stream:
                written.append(path)
                stream.write(data)
            os.chmod(path, mode)
    except OSError as error:
        for path in written:
            os.unlink(path)
        if created_dir:
            os.rmdir(out_dir)
        raise BuildFailure("could not write the bundle (%s)" % error.strerror) from None


def build_bundle(repo_root, out_dir, epoch, runner=run_command, python=None, version_info=None):
    python = python or sys.executable
    if not python:
        raise Refused("this interpreter has no executable path")
    if epoch > MAX_GZIP_MTIME:
        raise Refused("--source-date-epoch must be at most %d: the sdist gzip header holds a 32-bit time" % MAX_GZIP_MTIME)
    version_info = version_info or sys.version_info
    check_out_dir(repo_root, out_dir)
    minimum = read_project(repo_root)
    check_license_source(repo_root)
    check_skill_mirror(repo_root)
    meets_requires = python_meets(version_info, minimum)
    previous_umask = os.umask(BUILD_UMASK)
    work = tempfile.mkdtemp(prefix="release-bundle-")
    try:
        first = build_once(repo_root, os.path.join(work, "one"), epoch, runner, python, not meets_requires)
        second = build_once(repo_root, os.path.join(work, "second", "nested"), epoch, runner, python, not meets_requires)
    finally:
        os.umask(previous_umask)
        shutil.rmtree(work, ignore_errors=True)
    if first.skill_bytes != _read(os.path.join(repo_root, *SKILL_SOURCE.split("/"))):
        raise BuildFailure("the staged SKILL.md differs from %s" % SKILL_SOURCE)
    if first.digests != second.digests:
        raise BuildFailure("sources changed during the build (the two clean copies differ); nothing was written")
    check_wheel_licence_member(first.wheel_bytes, first.licence_bytes)
    record = make_provenance(first, compare_builds(first, second), epoch, meets_requires)
    payload = provenance_bytes(record)
    covered = {first.wheel_name: first.wheel_bytes, first.sdist_name: first.sdist_bytes, PYZ_NAME: first.pyz_bytes,
               SKILL_NAME: first.skill_bytes, PROVENANCE_NAME: payload}
    sums = sums_text({name: sha256_bytes(data) for name, data in covered.items()}).encode("utf-8")
    files = {name: (data, 0o755 if name == PYZ_NAME else 0o644) for name, data in covered.items()}
    files[SUMS_NAME] = (sums, 0o644)
    if len(covered) != SUMS_COVERED_COUNT or len(files) != BUNDLE_FILE_COUNT:
        raise BuildFailure("internal error: the bundle would hold %d files, expected %d" % (len(files), BUNDLE_FILE_COUNT))
    _write_outputs(out_dir, files)
    return record


# --------------------------------------------------------------------------------------------------------------
# Verification (stdlib only; reads the bundle, never changes it, never runs anything from it)
# --------------------------------------------------------------------------------------------------------------

REQUIRED_PYTHON = ">=3.12"
CONSOLE_SCRIPT = "second-brain"
DIST_INFO_FILES = ("METADATA", "RECORD", "WHEEL", "entry_points.txt", "top_level.txt")
WHEEL_MEMBER = re.compile(r"hermes_second_brain/([a-z0-9_]+/)*[a-z0-9_]+\.py")
PYZ_MEMBER = re.compile(r"sb_installer/([A-Za-z0-9_]+/)*[A-Za-z0-9_]+\.py")
PYZ_REQUIRED_MEMBERS = (PYZ_MAIN, "sb_installer/__init__.py", "sb_installer/cli.py")
TOP_LEVEL_FORBIDDEN = frozenset({"tests", "installer", "adapters"})
ALLOWED_MEMBER_MODES = (0o644, 0o664)
MAX_MEMBER_BYTES = 16 * 1024 * 1024
HEX64 = re.compile(r"[0-9a-f]{64}")
DIST_INFO_LICENSE = "licenses/LICENSE"  # the member setuptools 79.0.1 writes for license-files = ["LICENSE"] (observed)
DIST_INFO_REQUIRED = DIST_INFO_FILES + (DIST_INFO_LICENSE,)
SKILL_DATA_MEMBER = "hermes_second_brain/skill_data/SKILL.md"
SKILL_CONSTANT_MEMBER = "hermes_second_brain/domain/skill_install.py"
SKILL_CONSTANT = re.compile(r'^SKILL_SHA256 = "([0-9a-f]{64})"$', re.MULTILINE)
WHEEL_COMPRESSION = (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED)
CHECK_ERRORS = (TypeError, ValueError, OverflowError, KeyError, AttributeError, IndexError)
ZIP_DATA_ERRORS = (zipfile.BadZipFile, zlib.error, EOFError, NotImplementedError, RuntimeError, OSError)


class Report:
    def __init__(self):
        self.findings = []

    def add(self, artifact, message):
        self.findings.append((artifact, message))


def forbidden_reason(name):
    """Why a member name is on the denylist (a second net behind the allowlist), or None.

    `installer` and `adapters` are only forbidden as TOP-LEVEL directories: the product package itself has a legitimate
    hermes_second_brain/adapters/ sub-package and the zipapp has sb_installer/adapters/.
    """
    parts = name.split("/")
    if parts[0] in TOP_LEVEL_FORBIDDEN:
        return "top-level directory %s" % parts[0]
    if "tests" in parts or "__pycache__" in parts:
        return "directory %s" % ("tests" if "tests" in parts else "__pycache__")
    base = parts[-1]
    if base.endswith(".pyc"):
        return "compiled file"
    if base == ".env" or base.endswith(".pem") or base.startswith("id_"):
        return "secret-like name"
    return None


def _regular_files(bundle, report):
    present = {}
    for name in sorted(os.listdir(bundle)):
        path = os.path.join(bundle, name)
        mode = os.lstat(path).st_mode
        if not stat.S_ISREG(mode):
            report.add(name, "unexpected or not a regular file (directories, links and devices are not allowed)")
        else:
            present[name] = path
    return present


def _single_artifact(names, role, pattern, report):
    """The one file of a role, or None after reporting that it is missing or not alone."""
    if not names:
        report.add(role, "missing: the bundle holds no %s" % pattern)
    if len(names) > 1:
        for name in names:
            report.add(name, "unexpected: the bundle must hold exactly one %s" % role)
    return names[0] if len(names) == 1 else None


def check_layout(present, report):
    """(wheel name or None, sdist name or None) after checking the six-file set; reports extra and missing files."""
    wheels = sorted(name for name in present if WHEEL_FILE_PATTERN.fullmatch(name))
    sdists = sorted(name for name in present if SDIST_FILE_PATTERN.fullmatch(name))
    fixed = (PYZ_NAME, SKILL_NAME, SUMS_NAME, PROVENANCE_NAME)
    for name in sorted(present):
        if name not in fixed and name not in wheels and name not in sdists:
            report.add(name, "unexpected file (the bundle holds exactly the wheel, the sdist, %s, %s, %s and %s)" % fixed)
    for name in fixed:
        if name not in present:
            report.add(name, "missing")
    return (_single_artifact(wheels, "wheel", "hermes_second_brain-<version>-py3-none-any.whl", report),
            _single_artifact(sdists, "sdist", "hermes_second_brain-<version>.tar.gz", report))


def check_sums(present, wheel_name, sdist_name, report):
    if SUMS_NAME not in present:
        return
    try:
        listed = parse_sums(_read(present[SUMS_NAME]).decode("utf-8"))
    except (Malformed, UnicodeDecodeError) as problem:
        report.add(SUMS_NAME, str(problem) if isinstance(problem, Malformed) else "is not UTF-8 text")
        return
    covered = [name for name in (wheel_name, sdist_name, PYZ_NAME, SKILL_NAME, PROVENANCE_NAME) if name]
    for name in sorted(listed):
        if name == SUMS_NAME:
            report.add(SUMS_NAME, "must not list itself")
        elif name not in covered:
            report.add(name, "listed in SHA256SUMS but is not a bundle file that SHA256SUMS covers")
    for name in covered:
        if name not in present:
            continue
        if name not in listed:
            report.add(name, "not covered by SHA256SUMS")
        elif sha256_file(present[name]) != listed[name]:
            report.add(name, "sha256 does not match the SHA256SUMS line (SHA256SUMS %s, file %s)"
                       % (listed[name][:DIFFERENCE_DIGEST_CHARS], sha256_file(present[name])[:DIFFERENCE_DIGEST_CHARS]))


def _open_zip(path, name, report):
    try:
        archive = zipfile.ZipFile(path)
    except (zipfile.BadZipFile, OSError):
        report.add(name, "is not a readable zip archive")
        return None
    oversize = [i.filename for i in archive.infolist() if i.file_size > MAX_MEMBER_BYTES]
    if oversize:
        report.add(name, "member %s is larger than %d bytes" % (oversize[0], MAX_MEMBER_BYTES))
        archive.close()
        return None
    try:
        broken = archive.testzip()
    except ZIP_DATA_ERRORS:
        broken = "(compressed data)"
    if broken is not None:
        report.add(name, "member %s fails its CRC check" % broken)
    names = archive.namelist()
    for duplicate in sorted({n for n in names if names.count(n) > 1}):
        report.add(name, "member %s appears more than once" % duplicate)
    return archive


def _unsafe_name(name):
    return name.startswith("/") or "\\" in name or ".." in name.split("/") or name.endswith("/") or name == ""


def _check_dates_and_attrs(name, infos, epoch, report, modes):
    for info in infos:
        mode = (info.external_attr >> 16) & 0o7777
        if mode not in modes:
            report.add(name, "member %s has mode %04o (allowed: %s)" % (
                info.filename, mode, ", ".join("%04o" % m for m in modes)))
        if epoch is not None and info.date_time != zip_date_time(epoch):
            report.add(name, "member %s has date %s, expected the SOURCE_DATE_EPOCH date %s" % (
                info.filename, "%04d-%02d-%02dT%02d:%02d:%02d" % info.date_time,
                "%04d-%02d-%02dT%02d:%02d:%02d" % zip_date_time(epoch)))


def _record_digest(data):
    return "sha256=" + base64.urlsafe_b64encode(hashlib.sha256(data).digest()).rstrip(b"=").decode("ascii")


def check_record(name, archive, record_name, report):
    try:
        rows = list(csv.reader(io.StringIO(archive.read(record_name).decode("utf-8"))))
    except (KeyError, UnicodeDecodeError, csv.Error):
        report.add(name, "RECORD is missing or unreadable")
        return
    listed = {}
    for row in rows:
        if len(row) != 3:
            report.add(name, "RECORD has a malformed row")
            continue
        if row[0] in listed:
            report.add(name, "RECORD lists %s more than once" % row[0])
        listed[row[0]] = row
    for member in archive.namelist():
        if member == record_name:
            continue
        row = listed.get(member)
        data = archive.read(member)
        if row is None:
            report.add(name, "RECORD does not list member %s" % member)
        elif row[1] != _record_digest(data) or row[2] != str(len(data)):
            report.add(name, "RECORD hash or size of %s does not match the member" % member)
    for path in sorted(set(listed) - set(archive.namelist())):
        report.add(name, "RECORD lists %s but the wheel has no such member" % path)


def _headers(archive, member):
    return Parser().parsestr(archive.read(member).decode("utf-8"))


# ---- WV2-6: metadata validator (a stdlib stand-in for the offline part of `twine check`, not `twine check`) ------

OWNER_REPOSITORY_URL = "https://github.com/cagdaspullu/hermes-second-brain"
PACKAGE_NAME_NORMALISED = "hermes-second-brain"
METADATA_VERSION = re.compile(r"2\.[1-4]")
MARKDOWN_TYPE = re.compile(r"text/markdown(; ?(charset=UTF-8|variant=(GFM|CommonMark)))*", re.IGNORECASE)
ALLOWED_CLASSIFIERS = (
    "Development Status :: 3 - Alpha",
    "Environment :: Console",
    "Natural Language :: English",
    "Programming Language :: Python :: 3",
    "Topic :: Text Processing :: Indexing",
)
# A prefix list behind the exact allow-list: each family would imply a platform, OS, licence or Python-version claim.
FORBIDDEN_CLASSIFIER_PREFIXES = (
    "Operating System",
    "License",
    "Private",
    "Programming Language :: Python :: 2",
    "Programming Language :: Python :: 3.",
    "Programming Language :: Python :: 3 :: Only",
    "Programming Language :: Python :: Implementation",
    "Programming Language :: Python :: Free Threading",
)
MAX_DEVELOPMENT_STATUS = 3  # "3 - Alpha"
SINGLE_VALUE_FIELDS = ("Metadata-Version", "Name", "Version", "Summary", "Description-Content-Type", "Requires-Python",
                       "License-Expression")
PROJECT_URL_LABELS = ("Homepage", "Source")
FORBIDDEN_METADATA_FIELDS = (
    ("Requires-Dist", "the wheel must have zero runtime dependencies"),
    ("Author-email", "no e-mail address is published"),
    ("Maintainer-email", "no e-mail address is published"),
    ("Download-URL", "only the owner repository URL may be given"),
    ("Platform", "no platform is claimed"),
    ("Supported-Platform", "no platform is claimed"),
)


def _single_value(headers, name, add):
    """The one value of a field that must occur exactly once, or None (the problem is added)."""
    values = headers.get_all(name) or []
    if not values:
        add("missing required field %s" % name)
    elif len(values) > 1:
        add("field %s appears more than once" % name)
    return values[0] if len(values) == 1 else None


def _identity_problems(headers, file_version, add):
    values = {name: _single_value(headers, name, add) for name in SINGLE_VALUE_FIELDS}
    if values["Metadata-Version"] is not None and not METADATA_VERSION.fullmatch(values["Metadata-Version"]):
        add("Metadata-Version %r is not one of 2.1, 2.2, 2.3, 2.4" % values["Metadata-Version"])
    name = values["Name"]
    if name is not None and re.sub(r"[-_.]+", "-", name).lower() != PACKAGE_NAME_NORMALISED:
        add("Name %r does not normalise to %s" % (name, PACKAGE_NAME_NORMALISED))
    if values["Version"] is not None and values["Version"] != file_version:
        add("Version %r differs from the file name version %r" % (values["Version"], file_version))
    summary = values["Summary"]
    if summary is not None and (not summary.strip() or "\n" in summary or "\r" in summary):
        add("Summary must be one non-empty line")
    if values["Requires-Python"] is not None and values["Requires-Python"] != REQUIRED_PYTHON:
        add("Requires-Python is %r, expected %r" % (values["Requires-Python"], REQUIRED_PYTHON))
    return values


def _description_problems(headers, content_type, add):
    if content_type is not None and not MARKDOWN_TYPE.fullmatch(content_type):
        add("Description-Content-Type is %r, expected text/markdown" % content_type)
    body = headers.get_payload()
    if not isinstance(body, str) or not body.strip() or body.strip() == "UNKNOWN":
        add("the long description (message body) is empty")


def _licence_problems(headers, expression, add):
    if expression is not None and expression != "MIT":
        add("License-Expression is %r, expected 'MIT'" % expression)
    if headers.get_all("License"):
        add("a License header is present next to License-Expression (PEP 639 forbids both)")
    files = headers.get_all("License-File") or []
    if files and files != [LICENSE_NAME]:
        add("License-File must name exactly %s, found %r" % (LICENSE_NAME, files))


def _forbidden_field_problems(headers, add):
    for name, reason in FORBIDDEN_METADATA_FIELDS:
        if headers.get_all(name):
            add("field %s is present (%s)" % (name, reason))
    for value in headers.get_all("Home-page") or []:
        if value != OWNER_REPOSITORY_URL:
            add("field Home-page is %r, expected the owner repository URL" % value)
    for name, value in headers.items():
        if "@" in str(value):
            add("header %s contains '@' (no e-mail address is allowed in any header value)" % name)


def _classifier_problems(headers, add):
    for value in headers.get_all("Classifier") or []:
        prefix = next((p for p in FORBIDDEN_CLASSIFIER_PREFIXES if value.startswith(p)), None)
        if prefix is not None:
            add("classifier %r has the forbidden prefix %r (it would claim a platform, OS, licence or Python version)"
                % (value, prefix))
        elif value not in ALLOWED_CLASSIFIERS:
            add("classifier %r is not in the allowed set" % value)
        if value.startswith("Development Status ::"):
            digits = re.match(r"Development Status :: ([0-9]+) - ", value)
            if digits is None or int(digits.group(1)) > MAX_DEVELOPMENT_STATUS:
                add("classifier %r is a Development Status above Alpha (or unreadable); at most '3 - Alpha' is allowed"
                    % value)


def _project_url_problems(headers, add):
    for value in headers.get_all("Project-URL") or []:
        label, separator, url = (part.strip() for part in value.partition(","))
        if not separator:
            add("Project-URL %r is not 'label, url'" % value)
        elif label not in PROJECT_URL_LABELS:
            add("Project-URL label %r is not one of %s" % (label, ", ".join(PROJECT_URL_LABELS)))
        elif url != OWNER_REPOSITORY_URL:
            add("Project-URL %r is not the owner repository URL" % value)


def metadata_problems(headers, label, file_version):
    """Problems (a list of text) in a parsed METADATA or PKG-INFO header object; an empty list means none found.

    WV2-6. Checks the required fields, Metadata-Version 2.1 to 2.4, the name, the version against the file name, a
    one-line Summary, the Markdown content type, a non-empty description, Requires-Python, License-Expression MIT, the
    License-File, no Requires-Dist, no e-mail field and no '@' in any header value, the classifiers (exact allow-list,
    forbidden prefixes, status at most Alpha) and Project-URL (the owner repository only). It reads nothing else.

    It does NOT cover: README rendering (readme_renderer, cmarkgfm), the PyPI classifier registry (an invented
    classifier outside the allowed set is rejected here only because it is not in the allowed set), PyPI server-side
    rules (name availability, size limits, the SPDX list) and upload. It is a stand-in for the offline part of
    `twine check`, not `twine check`, and runs nothing from the wheel.
    """
    found = []
    add = lambda text: found.append("%s: %s" % (label, text))
    if headers.defects:
        add("the header block is malformed (%s)" % ", ".join(type(defect).__name__ for defect in headers.defects))
    values = _identity_problems(headers, file_version, add)
    _description_problems(headers, values["Description-Content-Type"], add)
    _licence_problems(headers, values["License-Expression"], add)
    if not headers.get_all("License-File"):
        add("missing required field License-File")
    _forbidden_field_problems(headers, add)
    _classifier_problems(headers, add)
    _project_url_problems(headers, add)
    return found


def _console_scripts(text):
    sections, current = {}, None
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("[") and line.endswith("]"):
            current = sections.setdefault(line[1:-1], {})
        elif current is not None and "=" in line:
            key, _, value = line.partition("=")
            current[key.strip()] = value.strip()
        else:
            return None
    return sections


def check_wheel_metadata(name, archive, info_dir, version, source_root, report):
    try:
        wheel = _headers(archive, info_dir + "/WHEEL")
        metadata = _headers(archive, info_dir + "/METADATA")
        entry_text = archive.read(info_dir + "/entry_points.txt").decode("utf-8")
    except (KeyError, UnicodeDecodeError):
        return
    if wheel.get_all("Tag") != ["py3-none-any"]:
        report.add(name, "WHEEL Tag is %r, expected exactly py3-none-any" % wheel.get_all("Tag"))
    if (wheel.get("Root-Is-Purelib") or "").lower() != "true":
        report.add(name, "WHEEL is not Root-Is-Purelib: true")
    for problem in metadata_problems(metadata, "METADATA", version):
        report.add(name, problem)
    sections = _console_scripts(entry_text)
    scripts = (sections or {}).get("console_scripts")
    if sections is None or set(sections) != {"console_scripts"} or not scripts or set(scripts) != {CONSOLE_SCRIPT}:
        report.add(name, "entry_points.txt must hold exactly the console script %s" % CONSOLE_SCRIPT)
    elif source_root is not None:
        expected = _project_scripts(source_root)
        if expected is not None and scripts != expected:
            report.add(name, "console script differs from [project.scripts] of the source pyproject.toml")


def _project_scripts(source_root):
    try:
        with open(os.path.join(source_root, "pyproject.toml"), "rb") as stream:
            return tomllib.load(stream)["project"]["scripts"]
    except (OSError, KeyError, tomllib.TOMLDecodeError):
        return None


def _source_python_files(source_root):
    root = os.path.join(source_root, WHEEL_SOURCE_TREE)
    found = set()
    for directory, subdirectories, files in os.walk(root):
        subdirectories[:] = [n for n in subdirectories if not _is_excluded(n)]
        for file_name in files:
            if file_name.endswith(".py") and not _is_excluded(file_name):
                found.add(os.path.relpath(os.path.join(directory, file_name), root).replace(os.sep, "/"))
    return found


def _is_wheel_source_member(member):
    """WV2-6: a package source (.py) or the one packaged skill data file; nothing else is a wheel source."""
    return bool(WHEEL_MEMBER.fullmatch(member)) or member == SKILL_DATA_MEMBER


def _expected_wheel_members(source_root):
    """WV2-6: the .py files of src/ plus the skill data mirror when the source root has it."""
    expected = _source_python_files(source_root)
    if os.path.isfile(os.path.join(source_root, *SKILL_MIRROR_SOURCE.split("/"))):
        expected.add(SKILL_DATA_MEMBER)
    return expected


def check_licence_member(name, archive, info_dir, source_root, report):
    """WV2-6: the dist-info licence member is the pinned MIT text and, with a source root, equals its LICENSE file."""
    member = info_dir + "/" + DIST_INFO_LICENSE
    if member not in archive.namelist():
        return  # reported as a missing dist-info member
    data = archive.read(member)
    if sha256_bytes(data) != LICENSE_SHA256:
        report.add(name, "%s is not the pinned MIT licence text (sha256 %s, pinned %s)" % (
            member, sha256_bytes(data)[:DIFFERENCE_DIGEST_CHARS], LICENSE_SHA256[:DIFFERENCE_DIGEST_CHARS]))
    if source_root is not None:
        try:
            source = _read(os.path.join(source_root, LICENSE_NAME))
        except OSError:
            report.add(name, "LICENSE of the source root cannot be read")
            return
        if data != source:
            report.add(name, "licence member %s differs from LICENSE of the source root" % member)


def check_skill_data(name, archive, skill_bytes, source_root, report):
    """WV2-6: the skill_data member equals the bundle SKILL.md and the literal SKILL_SHA256 equals its sha256."""
    names = archive.namelist()
    data = archive.read(SKILL_DATA_MEMBER) if SKILL_DATA_MEMBER in names else None
    if data is None:
        report.add(name, "missing skill data member %s" % SKILL_DATA_MEMBER)
    elif skill_bytes is not None and data != skill_bytes:
        report.add(name, "member %s differs from SKILL.md of the bundle" % SKILL_DATA_MEMBER)
    if data is not None and source_root is not None:
        try:
            if data != _read(os.path.join(source_root, *SKILL_SOURCE.split("/"))):
                report.add(name, "member %s differs from %s of the source root" % (SKILL_DATA_MEMBER, SKILL_SOURCE))
        except OSError:
            report.add(name, "%s of the source root cannot be read" % SKILL_SOURCE)
    if SKILL_CONSTANT_MEMBER not in names:
        report.add(name, "missing member %s (it holds the SKILL_SHA256 constant)" % SKILL_CONSTANT_MEMBER)
        return
    try:
        literals = SKILL_CONSTANT.findall(archive.read(SKILL_CONSTANT_MEMBER).decode("utf-8"))
    except UnicodeDecodeError:
        report.add(name, "%s is not UTF-8 text" % SKILL_CONSTANT_MEMBER)
        return
    if len(literals) != 1:
        report.add(name, "%s must hold exactly one literal SKILL_SHA256 = \"<64 hex>\" (found %d)" % (
            SKILL_CONSTANT_MEMBER, len(literals)))
    elif data is not None and literals[0] != sha256_bytes(data):
        report.add(name, "SKILL_SHA256 in %s (%s) is not the sha256 of %s (%s)" % (
            SKILL_CONSTANT_MEMBER, literals[0][:DIFFERENCE_DIGEST_CHARS], SKILL_DATA_MEMBER,
            sha256_bytes(data)[:DIFFERENCE_DIGEST_CHARS]))


def check_wheel(path, name, epoch, source_root, report, skill_bytes=None):
    archive = _open_zip(path, name, report)
    if archive is None:
        return
    with archive:
        match = WHEEL_FILE_PATTERN.fullmatch(name)
        info_dir = "%s-%s.dist-info" % (match.group("dist"), match.group("version"))
        infos = archive.infolist()
        sources = set()
        for info in infos:
            member = info.filename
            reason = forbidden_reason(member)
            if info.compress_type not in WHEEL_COMPRESSION:
                report.add(name, "member %s has an unexpected compression method (%d)" % (member, info.compress_type))
            if _unsafe_name(member):
                report.add(name, "member %r has an unsafe name" % member)
            elif reason:
                report.add(name, "forbidden member %s (%s)" % (member, reason))
            elif member.startswith(info_dir + "/"):
                if member[len(info_dir) + 1:] not in DIST_INFO_REQUIRED:
                    report.add(name, "unexpected dist-info member %s" % member)
            elif not _is_wheel_source_member(member):
                report.add(name, "member %s is not a package source (.py under hermes_second_brain/ or the one skill data file)"
                           % member)
            else:
                sources.add(member)
        for leaf in DIST_INFO_REQUIRED:
            if info_dir + "/" + leaf not in archive.namelist():
                report.add(name, "missing dist-info member %s/%s" % (info_dir, leaf))
        _check_dates_and_attrs(name, infos, epoch, report, ALLOWED_MEMBER_MODES)
        if source_root is not None:
            expected = _expected_wheel_members(source_root)
            for relative in sorted(sources - expected):
                report.add(name, "member %s does not exist under src/ of the source root" % relative)
            for relative in sorted(expected - sources):
                report.add(name, "source file src/%s is missing from the wheel" % relative)
        check_record(name, archive, info_dir + "/RECORD", report)
        check_wheel_metadata(name, archive, info_dir, match.group("version"), source_root, report)
        check_licence_member(name, archive, info_dir, source_root, report)
        check_skill_data(name, archive, skill_bytes, source_root, report)


def check_pyz(path, epoch, source_root, report):
    name = PYZ_NAME
    data = _read(path)
    if not data.startswith(PYZ_SHEBANG):
        report.add(name, "does not start with the shebang line %r" % PYZ_SHEBANG.decode("ascii").strip())
    archive = _open_zip(path, name, report)
    if archive is None:
        return
    with archive:
        infos = archive.infolist()
        names = [info.filename for info in infos]
        for member in names:
            if _unsafe_name(member) or not (member == PYZ_MAIN or PYZ_MEMBER.fullmatch(member)):
                report.add(name, "member %s is not an allowed zipapp member (only %s and sb_installer/**/*.py)"
                           % (member, PYZ_MAIN))
            reason = forbidden_reason(member)
            if reason:
                report.add(name, "forbidden member %s (%s)" % (member, reason))
        for required in PYZ_REQUIRED_MEMBERS:
            if required not in names:
                report.add(name, "missing required member %s" % required)
        if names != sorted(names, key=lambda n: n.encode("utf-8")):
            report.add(name, "members are not sorted bytewise")
        for info in infos:
            if info.compress_type != zipfile.ZIP_STORED:
                report.add(name, "member %s is not stored (compress_type %d)" % (info.filename, info.compress_type))
            if info.create_system != 3 or info.extra != b"":
                report.add(name, "member %s has unexpected create_system or extra data" % info.filename)
        _check_dates_and_attrs(name, infos, epoch, report, (0o644,))
        if PYZ_MAIN in names and archive.read(PYZ_MAIN) != pyz_main_source().encode("utf-8"):
            report.add(name, "%s differs from the generated entry script" % PYZ_MAIN)
        if source_root is not None:
            _check_pyz_source(name, archive, source_root, report)


def _check_pyz_source(name, archive, source_root, report):
    expected = _pyz_members(source_root)
    present = set(archive.namelist())
    for member in sorted(present - set(expected)):
        report.add(name, "member %s is not in the source tree" % member)
    for member in sorted(set(expected) - present):
        report.add(name, "source module %s is missing from the zipapp" % member)
    for member in sorted(present & set(expected)):
        if archive.read(member) != expected[member]:
            report.add(name, "member %s differs from the source" % member)


# ---- PROVENANCE.json -------------------------------------------------------------------------------------------

def _no_duplicate_keys(pairs):
    keys = [key for key, _ in pairs]
    if len(keys) != len(set(keys)):
        raise ValueError("duplicate key")
    return dict(pairs)


UNREADABLE = object()  # load_provenance result when no record could be parsed (a parsed JSON null is a record)


def load_provenance(path, report):
    try:
        return json.loads(_read(path).decode("utf-8"), object_pairs_hook=_no_duplicate_keys)
    except (ValueError, UnicodeDecodeError):
        report.add(PROVENANCE_NAME, "is not valid JSON (or repeats a key)")
        return UNREADABLE


def _is_int(value):
    return isinstance(value, int) and not isinstance(value, bool)


def _keys_ok(report, where, value, expected):
    if not isinstance(value, dict):
        report.add(PROVENANCE_NAME, "%s must be an object" % where)
        return False
    if set(value) != set(expected):
        missing, extra = sorted(set(expected) - set(value)), sorted(set(value) - set(expected))
        report.add(PROVENANCE_NAME, "%s has the wrong keys (missing: %s; unexpected: %s)" % (
            where, ", ".join(missing) or "none", ", ".join(extra) or "none"))
        return False
    return True


def _strings(value):
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for item in value.values():
            yield from _strings(item)
    elif isinstance(value, list):
        for item in value:
            yield from _strings(item)


def recorded_epoch(record):
    build = record.get("build") if isinstance(record, dict) else None
    value = build.get("source_date_epoch") if isinstance(build, dict) else None
    return value if _is_int(value) and MIN_EPOCH <= value <= MAX_EPOCH else None


def check_provenance(record, present, wheel_name, sdist_name, source_root, report):
    top = ("schema_version", "release_status", "release_status_reason", "package", "artifacts", "source", "build",
           "reproducibility", "reproducible_build_checked", "non_claims")
    if not _keys_ok(report, "the record", record, top):
        return
    fail = lambda message: report.add(PROVENANCE_NAME, message)
    if not _is_int(record["schema_version"]) or record["schema_version"] != SCHEMA_VERSION:
        fail("schema_version must be the integer %d" % SCHEMA_VERSION)
    if record["release_status"] != RELEASE_STATUS:
        fail("release_status must be %r" % RELEASE_STATUS)
    if record["release_status_reason"] != RELEASE_STATUS_REASON:
        fail("release_status_reason must be the constant reason text")
    claims = record["non_claims"]
    if not isinstance(claims, list) or not all(isinstance(c, str) for c in claims) or not set(NON_CLAIMS) <= set(claims):
        fail("non_claims must contain every required non-claim")
    for text in _strings(record):
        if text.startswith("/") or re.match(r"[A-Za-z]:\\", text):
            fail("a value is an absolute path (the record must not contain host paths)")
            break
    _check_package(record["package"], present, wheel_name, fail, report)
    _check_artifacts(record["artifacts"], present, {"wheel": wheel_name, "sdist": sdist_name, "zipapp": PYZ_NAME, "skill": SKILL_NAME},
                     report)
    _check_source(record["source"], source_root, report)
    _check_build(record["build"], fail, report)
    _check_reproducibility(record, fail, report)


def _check_package(package, present, wheel_name, fail, report):
    if not _keys_ok(report, "package", package, ("name", "version")) or wheel_name not in present:
        return
    match = WHEEL_FILE_PATTERN.fullmatch(wheel_name)
    name_ok = isinstance(package["name"], str) and package["name"].replace("-", "_") == match.group("dist")
    if not name_ok or package["version"] != match.group("version"):
        fail("package name/version do not match the wheel file name")


def _check_artifacts(artifacts, present, expected, report):
    fail = lambda message: report.add(PROVENANCE_NAME, message)
    if not isinstance(artifacts, list) or len(artifacts) != len(ARTIFACT_ROLES):
        fail("artifacts must be a list of the four artifacts (%s)" % ", ".join(ARTIFACT_ROLES))
        return
    roles = []
    for artifact in artifacts:
        if not _keys_ok(report, "an artifact", artifact, ("role", "name", "sha256", "size_bytes")):
            return
        if not isinstance(artifact["role"], str) or not isinstance(artifact["name"], str):
            fail("an artifact role and name must be strings")
            return
        roles.append(artifact["role"])
        if expected.get(artifact["role"]) != artifact["name"]:
            fail("artifact role %r has the name %r, expected %r" % (artifact["role"], artifact["name"], expected.get(artifact["role"])))
            continue
        path = present.get(artifact["name"])
        if path is None:
            continue
        if artifact["sha256"] != sha256_file(path):
            fail("artifact %s (%s): sha256 differs from the file" % (artifact["role"], artifact["name"]))
        if not _is_int(artifact["size_bytes"]) or artifact["size_bytes"] != os.path.getsize(path):
            fail("artifact %s (%s): size_bytes differs from the file" % (artifact["role"], artifact["name"]))
    if roles != list(ARTIFACT_ROLES):
        fail("artifact roles must be exactly %s, in that order" % ", ".join(ARTIFACT_ROLES))


def _check_source(source, source_root, report):
    fail = lambda message: report.add(PROVENANCE_NAME, message)
    if not _keys_ok(report, "source", source, ("tree_digest_algorithm", "tree_sha256", "file_count", "vcs_revision")):
        return
    if source["tree_digest_algorithm"] != SOURCE_TREE_ALGORITHM:
        fail("source.tree_digest_algorithm is not %r" % SOURCE_TREE_ALGORITHM)
    if not isinstance(source["tree_sha256"], str) or not HEX64.fullmatch(source["tree_sha256"]):
        fail("source.tree_sha256 must be 64 lowercase hex characters")
    if not _is_int(source["file_count"]) or source["file_count"] < 1:
        fail("source.file_count must be a positive integer")
    if source["vcs_revision"] is not None:
        fail("source.vcs_revision must be null (no version-control data is recorded)")
    if source_root is not None:
        _check_source_against_root(source, source_root, fail)


def _check_source_against_root(source, source_root, fail):
    scratch = tempfile.mkdtemp(prefix="release-verify-")
    try:
        digests = stage_sources(source_root, scratch).digests
    except BuildFailure as failure:
        fail("the source cross-check could not read the source root: %s" % failure)
        return
    finally:
        shutil.rmtree(scratch, ignore_errors=True)
    if source.get("tree_sha256") != tree_digest(digests):
        fail("source.tree_sha256 differs from the tree digest of the source root")
    if source.get("file_count") != len(digests):
        fail("source.file_count differs from the file count of the source root")


def _check_build(build, fail, report):
    keys = ("source_date_epoch", "umask", "command", "build_python_meets_requires", "toolchain", "builder_platform")
    if not _keys_ok(report, "build", build, keys):
        return
    if recorded_epoch({"build": build}) is None:
        fail("build.source_date_epoch must be an integer from %d to %d" % (MIN_EPOCH, MAX_EPOCH))
    if build["umask"] != "%03o" % BUILD_UMASK:
        fail("build.umask must be %r" % ("%03o" % BUILD_UMASK))
    meets = build["build_python_meets_requires"]
    if not isinstance(meets, bool):
        fail("build.build_python_meets_requires must be a boolean")
    elif build["command"] != recorded_wheel_command(not meets):
        fail("build.command does not match the recipe for build_python_meets_requires=%s" % str(meets).lower())
    if _keys_ok(report, "build.toolchain", build["toolchain"], ("implementation", "python", "setuptools", "wheel", "pip")):
        toolchain = build["toolchain"]
        if not all(isinstance(toolchain[k], str) for k in ("implementation", "python", "pip")):
            fail("build.toolchain implementation, python and pip must be strings")
        if not all(toolchain[k] is None or isinstance(toolchain[k], str) for k in ("setuptools", "wheel")):
            fail("build.toolchain setuptools and wheel must be strings or null")
    if _keys_ok(report, "build.builder_platform", build["builder_platform"], ("system", "machine")):
        if not all(isinstance(v, str) for v in build["builder_platform"].values()):
            fail("build.builder_platform values must be strings")


def _check_reproducibility(record, fail, report):
    keys = ("builds_compared", "wheel_sha256_identical", "sdist_sha256_identical", "pyz_sha256_identical", "scope", "difference")
    reproducibility = record["reproducibility"]
    if not _keys_ok(report, "reproducibility", reproducibility, keys):
        return
    flags = (reproducibility["wheel_sha256_identical"], reproducibility["sdist_sha256_identical"],
             reproducibility["pyz_sha256_identical"], record["reproducible_build_checked"])
    if not all(isinstance(flag, bool) for flag in flags):
        fail("reproducibility flags and reproducible_build_checked must be booleans")
        return
    if not _is_int(reproducibility["builds_compared"]) or reproducibility["builds_compared"] < 1:
        fail("reproducibility.builds_compared must be a positive integer")
        return
    identical = flags[0] and flags[1] and flags[2]
    if record["reproducible_build_checked"] != identical:
        fail("reproducible_build_checked is %s but wheel_sha256_identical=%s, sdist_sha256_identical=%s and pyz_sha256_identical=%s"
             % (str(flags[3]).lower(), str(flags[0]).lower(), str(flags[1]).lower(), str(flags[2]).lower()))
    if record["reproducible_build_checked"] and reproducibility["builds_compared"] < 2:
        fail("reproducible_build_checked is true but builds_compared is below 2 (builds_compared must be at least 2)")
    difference = reproducibility["difference"]
    if identical and difference is not None:
        fail("reproducibility.difference must be null when both builds are identical")
    if not identical and not (isinstance(difference, str) and difference):
        fail("reproducibility.difference must describe the observed difference when the builds differ")
    if not isinstance(reproducibility["scope"], str) or not reproducibility["scope"]:
        fail("reproducibility.scope must be a non-empty string")


# ---- entry ------------------------------------------------------------------------------------------------------

def _guarded(artifact, report, check, *arguments):
    """Run one archive check; corrupt compressed data becomes a finding instead of a crash."""
    try:
        check(*arguments)
    except ZIP_DATA_ERRORS as error:
        report.add(artifact, "archive data is corrupt or unreadable (%s)" % type(error).__name__)
    except CHECK_ERRORS as error:
        report.add(artifact, "could not be checked (%s)" % type(error).__name__)


def verify_bundle(bundle_dir, source_root=None):
    report = Report()
    present = _regular_files(bundle_dir, report)
    wheel_name, sdist_name = check_layout(present, report)
    check_sums(present, wheel_name, sdist_name, report)
    record = load_provenance(present[PROVENANCE_NAME], report) if PROVENANCE_NAME in present else UNREADABLE
    if record is not UNREADABLE:
        _guarded(PROVENANCE_NAME, report, check_provenance, record, present, wheel_name, sdist_name, source_root, report)
    epoch = recorded_epoch(record)
    if wheel_name:
        skill_bytes = _read(present[SKILL_NAME]) if SKILL_NAME in present else None
        _guarded(wheel_name, report, check_wheel, present[wheel_name], wheel_name, epoch, source_root, report, skill_bytes)
    if sdist_name:
        facts = read_wheel_facts(present[wheel_name], wheel_name) if wheel_name else None
        _guarded(sdist_name, report, check_sdist, present[sdist_name], sdist_name, epoch, facts, source_root, report)
    if PYZ_NAME in present:
        _guarded(PYZ_NAME, report, check_pyz, present[PYZ_NAME], epoch, source_root, report)
    if source_root is not None and SKILL_NAME in present:
        if _read(present[SKILL_NAME]) != _read(os.path.join(source_root, *SKILL_SOURCE.split("/"))):
            report.add(SKILL_NAME, "differs from %s of the source root" % SKILL_SOURCE)
    return report.findings


# --------------------------------------------------------------------------------------------------------------
# WV2-7: the sdist (own deterministic writer, verifier and the informational rebuild check)
# --------------------------------------------------------------------------------------------------------------
# hotspot: this script and scripts/lifecycle_gate.py keep growing; every WV2-7 piece below is a small named function.
# Format ruling of card t_ff0f07d1 (overrides contract section 6, which said GNU): PyPI requires the tar header magic
# ustar\x0000 and GNU (`ustar  \0`) is slated for a warning and then rejection. PAX would give the same bytes for our
# content but permits extended headers, which would make the output depend on a name; USTAR cannot carry one.

SDIST_TAR_FORMAT = tarfile.USTAR_FORMAT
SDIST_TAR_MAGIC = b"ustar\x0000"
SDIST_MODE = 0o644
SDIST_NAME_BYTES = 100  # the USTAR name field; the prefix field is never used
SDIST_PKG_INFO = "PKG-INFO"
SDIST_STORED_BLOCK_BYTES = 65535  # the most a deflate stored block can hold
SDIST_REQUIRED_MEMBERS = (LICENSE_NAME, SDIST_PKG_INFO, "README.md", "pyproject.toml", SKILL_MIRROR_SOURCE,
                          "src/hermes_second_brain/__init__.py")
SDIST_FIXED_MEMBERS = frozenset({SDIST_PKG_INFO, LICENSE_NAME, "README.md", "pyproject.toml", SKILL_MIRROR_SOURCE})
SDIST_SOURCE_FILES = (LICENSE_NAME, "README.md", "pyproject.toml")  # staged beside src/, copied into the sdist as they are
SDIST_SRC_MEMBER = re.compile(r"src/hermes_second_brain/([a-z0-9_]+/)*[a-z0-9_]+\.py")
SDIST_FILE_PATTERN = re.compile(r"hermes_second_brain-(?P<version>[0-9][0-9A-Za-z.+!_]*)\.tar\.gz")
SDIST_DENIED_TOP = frozenset({"tests", "docs", "scripts", "installer", "adapters", "processing", "provenance"})
SDIST_DENIED_ANYWHERE = frozenset({"tests", "__pycache__", ".git", ".worktrees", "agent-output"})
AGENT_LOG_NAME = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}-.+")
HOST_PATH_IN_MEMBER = re.compile(rb"/home/|/Users/|/srv/|/root/|/workspace|\.worktrees|/agent-output")
EMAIL_IN_MEMBER = re.compile(rb"[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+")
MAX_SDIST_TAR_BYTES = 64 * 1024 * 1024
MAX_GZIP_MTIME = 0xFFFFFFFF  # the gzip header holds a 32-bit time
TAR_BLOCK = 512
FORBIDDEN_TYPEFLAGS = {
    b"x": "a pax extended header member (typeflag x)", b"g": "a pax extended header member (typeflag g)",
    b"L": "a GNU long-name member (typeflag L)", b"K": "a GNU long-link member (typeflag K)",
}


def sdist_file_name(version):
    return "hermes_second_brain-%s.tar.gz" % version


def sdist_top(version):
    return "hermes_second_brain-%s" % version


def sdist_member_allowed(relative):
    """True for exactly the allow-list: PKG-INFO, LICENSE, README.md, pyproject.toml, src/hermes_second_brain/**/*.py, the skill data file."""
    return relative in SDIST_FIXED_MEMBERS or bool(SDIST_SRC_MEMBER.fullmatch(relative))


def sdist_forbidden_reason(relative):
    """Why a member name is on the denylist (a second net behind the allow-list), or None."""
    parts = relative.split("/")
    if parts[0] in SDIST_DENIED_TOP:
        return "top-level directory %s" % parts[0]
    for part in parts:
        if part in SDIST_DENIED_ANYWHERE or part.endswith(".egg-info"):
            return "directory %s" % part
    base = parts[-1]
    if base == "setup.cfg" or base.endswith(".pyc") or AGENT_LOG_NAME.fullmatch(base):
        return "build or log file name"
    if base == ".env" or base.endswith(".pem") or base.startswith("id_"):
        return "secret-like name"
    return None


def collect_sdist_sources(root):
    """{name relative to `root`: bytes} of every file of a tree that the allow-list lets into the sdist (PKG-INFO is not one)."""
    found = {}
    for relative in SDIST_SOURCE_FILES:
        path = os.path.join(root, relative)
        if os.path.isfile(path) and not os.path.islink(path):
            found[relative] = _read(path)
    for directory, subdirectories, files in os.walk(os.path.join(root, WHEEL_SOURCE_TREE)):
        subdirectories[:] = sorted(name for name in subdirectories if not _is_excluded(name))
        for name in sorted(files):
            path = os.path.join(directory, name)
            relative = os.path.relpath(path, root).replace(os.sep, "/")
            if not _is_excluded(name) and sdist_member_allowed(relative) and not os.path.islink(path):
                found[relative] = _read(path)
    return found


def check_sdist_member_name(name, top):
    """The writer's own refusals: a name is ASCII, fits the USTAR name field and is on the allow-list, or the build stops."""
    if not name.isascii():
        raise BuildFailure("sdist member name %r is not ASCII; the writer never falls back to an extended header" % name)
    if len((top + "/" + name).encode("ascii")) > SDIST_NAME_BYTES:
        raise BuildFailure("sdist member name %s/%s is too long for the USTAR name field (at most %d bytes)"
                           % (top, name, SDIST_NAME_BYTES))
    if not sdist_member_allowed(name):
        raise BuildFailure("sdist member %r is not an allowed sdist member" % name)


def sdist_tar_bytes(version, files, epoch):
    """The USTAR archive of `files` (name relative to the top directory -> bytes): sorted bytewise, regular files only, fixed metadata."""
    top = sdist_top(version)
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w", format=SDIST_TAR_FORMAT) as archive:
        for name in sorted(files, key=lambda n: n.encode("utf-8")):
            check_sdist_member_name(name, top)
            info = tarfile.TarInfo(top + "/" + name)
            info.size, info.mtime, info.mode = len(files[name]), epoch, SDIST_MODE
            info.uid = info.gid = 0
            info.uname = info.gname = ""
            archive.addfile(info, io.BytesIO(files[name]))
    return buffer.getvalue()


def gzip_stored(raw, epoch):
    """A gzip member holding `raw` in deflate stored blocks (level 0), header mtime `epoch`, no file name, no flags.

    The blocks are laid out here, not by zlib: gzip.GzipFile(compresslevel=0) splits the stored blocks by the size of
    its write() calls, so its bytes are not a function of the content alone (WV2-7 probe).
    """
    if epoch > MAX_GZIP_MTIME:
        raise BuildFailure("the gzip header holds a 32-bit time; epoch %d does not fit" % epoch)
    parts = [b"\x1f\x8b\x08\x00" + struct.pack("<I", epoch) + b"\x00\xff"]
    for start in range(0, max(len(raw), 1), SDIST_STORED_BLOCK_BYTES):
        chunk = raw[start:start + SDIST_STORED_BLOCK_BYTES]
        final = start + SDIST_STORED_BLOCK_BYTES >= len(raw)
        parts.append(struct.pack("<BHH", 1 if final else 0, len(chunk), len(chunk) ^ 0xFFFF) + chunk)
    parts.append(struct.pack("<II", zlib.crc32(raw), len(raw) & 0xFFFFFFFF))
    return b"".join(parts)


def build_sdist(version, files, epoch):
    """The sdist bytes: name relative to the top directory -> bytes in, a USTAR tar in stored-block gzip out."""
    return gzip_stored(sdist_tar_bytes(version, files, epoch), epoch)


# ---- reading an sdist (never extracts anything) ---------------------------------------------------------------

class WheelFacts:
    """What the sdist cross-checks need from the bundle wheel; None for a part that could not be read."""

    def __init__(self, version, metadata, licence):
        self.version, self.metadata, self.licence = version, metadata, licence


def read_wheel_facts(path, name):
    match = WHEEL_FILE_PATTERN.fullmatch(name)
    info_dir = "%s-%s.dist-info" % (match.group("dist"), match.group("version"))
    found = {}
    try:
        with zipfile.ZipFile(path) as archive:
            sizes = {info.filename: info.file_size for info in archive.infolist()}
            for key, leaf in (("metadata", "METADATA"), ("licence", DIST_INFO_LICENSE)):
                member = info_dir + "/" + leaf
                found[key] = archive.read(member) if 0 <= sizes.get(member, -1) <= MAX_MEMBER_BYTES else None
    except ZIP_DATA_ERRORS:
        found = {}
    return WheelFacts(match.group("version"), found.get("metadata"), found.get("licence"))


def sdist_gzip_problems(data, epoch):
    """Findings about the 10-byte gzip header (method, flags byte, file name, mtime)."""
    if len(data) < 18 or data[:2] != b"\x1f\x8b":
        return ["is not a gzip file"]
    problems = []
    if data[2] != 8:
        problems.append("gzip compression method is %d, expected 8" % data[2])
    if data[3] & 0x08:
        problems.append("gzip header holds a file name (FNAME); the sdist must not name a file")
    if data[3] != 0:
        problems.append("gzip header flags byte is %d, expected 0" % data[3])
    mtime = struct.unpack("<I", data[4:8])[0]
    if epoch is not None and mtime != epoch:
        problems.append("gzip header mtime is %d, expected the recorded SOURCE_DATE_EPOCH %d" % (mtime, epoch))
    return problems


def inflate_sdist(data):
    """(the tar bytes or None, findings): inflates at most MAX_SDIST_TAR_BYTES and wants exactly one complete gzip member."""
    inflater = zlib.decompressobj(wbits=31)
    try:
        raw = inflater.decompress(data, MAX_SDIST_TAR_BYTES + 1)
    except zlib.error as error:
        return None, ["gzip stream is corrupt (%s)" % error]
    if len(raw) > MAX_SDIST_TAR_BYTES:
        return None, ["inflates to more than %d bytes" % MAX_SDIST_TAR_BYTES]
    if not inflater.eof:
        return None, ["gzip stream is truncated"]
    return raw, (["holds data after the gzip stream"] if inflater.unused_data else [])


def _header_problems(block, number):
    problems = []
    if block[257:265] != SDIST_TAR_MAGIC:
        problems.append("tar header %d has the magic %r, expected %r (USTAR)" % (number, block[257:265], SDIST_TAR_MAGIC))
    if block[156:157] in FORBIDDEN_TYPEFLAGS:
        problems.append("tar header %d is %s, which is not allowed" % (number, FORBIDDEN_TYPEFLAGS[block[156:157]]))
    if block[345:500].strip(b"\0"):
        problems.append("tar header %d uses the USTAR prefix field (a name longer than %d bytes)" % (number, SDIST_NAME_BYTES))
    return problems


def sdist_header_problems(raw):
    """Findings from the raw 512-byte headers of the tar stream: magic, extended or GNU long-name members, the prefix field."""
    problems, position = [], 0
    while position + TAR_BLOCK <= len(raw) and raw[position:position + TAR_BLOCK] != bytes(TAR_BLOCK):
        block = raw[position:position + TAR_BLOCK]
        problems += _header_problems(block, position // TAR_BLOCK)
        try:
            size = int(block[124:135].rstrip(b"\0 ") or b"0", 8)
        except ValueError:
            return problems + ["tar header %d has an unreadable size field" % (position // TAR_BLOCK)]
        position += TAR_BLOCK + (size + TAR_BLOCK - 1) // TAR_BLOCK * TAR_BLOCK
    return problems


def _name_problems(name, top):
    if _unsafe_name(name) or name.startswith("./") or "//" in name or "/./" in name:
        return ["member %r has an unsafe name" % name]
    if not name.isascii():
        return ["member %r is not ASCII" % name]
    if not name.startswith(top + "/"):
        return ["member %s is outside the top directory %s/" % (name, top)]
    return []


def _attribute_problems(info, epoch):
    wanted = [("mode", "%04o", info.mode, SDIST_MODE), ("uid", "%d", info.uid, 0), ("gid", "%d", info.gid, 0),
              ("uname", "%r", info.uname, ""), ("gname", "%r", info.gname, "")]
    wanted += [("mtime", "%d", info.mtime, epoch)] if epoch is not None else []
    return ["member %s has %s %s, expected %s" % (info.name, label, shape % found, shape % expected)
            for label, shape, found, expected in wanted if found != expected]


def _member_problems(info, relative, epoch):
    reason = sdist_forbidden_reason(relative)
    if reason:
        return ["forbidden member %s (%s)" % (relative, reason)]
    if not sdist_member_allowed(relative):
        return ["member %s is not an allowed sdist member (the allow-list is PKG-INFO, LICENSE, README.md, pyproject.toml, "
                "src/hermes_second_brain/**/*.py and the one skill data file)" % relative]
    if info.size > MAX_MEMBER_BYTES:
        return ["member %s is larger than %d bytes" % (relative, MAX_MEMBER_BYTES)]
    return _attribute_problems(info, epoch)


def read_sdist_members(raw, top, epoch):
    """({relative name: bytes}, findings) of the regular files of a tar stream read with tarfile; nothing is extracted."""
    try:
        archive = tarfile.open(fileobj=io.BytesIO(raw), mode="r:")
        infos = archive.getmembers()
    except (tarfile.TarError, EOFError, ValueError, OverflowError) as error:
        return {}, ["is not a readable tar archive (%s)" % type(error).__name__]
    files, problems = {}, []
    names = [info.name for info in infos]
    for duplicate in sorted(name for name, count in collections.Counter(names).items() if count > 1):
        problems.append("member %s appears more than once" % duplicate)
    if names != sorted(names, key=lambda n: n.encode("utf-8")):
        problems.append("members are not sorted bytewise")
    for info in infos:
        found = _name_problems(info.name, top)
        if not found and not info.isreg():
            found = ["member %s is not a regular file (tar type %r)" % (info.name, info.type)]
        if not found:
            relative = info.name[len(top) + 1:]
            found = _member_problems(info, relative, epoch)
            if info.size <= MAX_MEMBER_BYTES and not found:
                try:
                    files[relative] = archive.extractfile(info).read()
                except (tarfile.TarError, EOFError):
                    found = ["member %s cannot be read from the tar" % relative]
        problems += found
    return files, problems


def _content_problems(files):
    problems = []
    for relative in sorted(files):
        if HOST_PATH_IN_MEMBER.search(files[relative]) or EMAIL_IN_MEMBER.search(files[relative]):
            problems.append("member %s holds a host path or e-mail address" % relative)
    return problems


def _required_problems(files):
    return ["missing member %s" % relative for relative in SDIST_REQUIRED_MEMBERS if relative not in files]


def _metadata_text_problems(files, version):
    if SDIST_PKG_INFO not in files:
        return []
    try:
        headers = Parser().parsestr(files[SDIST_PKG_INFO].decode("utf-8"))
    except UnicodeDecodeError:
        return ["PKG-INFO is not UTF-8 text"]
    return metadata_problems(headers, "PKG-INFO", version)


def _wheel_problems(files, facts, version):
    """The cross-checks against the bundle wheel (skipped when the wheel could not be read at all)."""
    if facts is None:
        return []
    problems = []
    if facts.version != version:
        problems.append("the version in the file name (%s) differs from the wheel version (%s)" % (version, facts.version))
    pkg_info = files.get(SDIST_PKG_INFO)
    if pkg_info is not None and facts.metadata is not None and pkg_info != facts.metadata:
        problems.append("PKG-INFO differs from the wheel METADATA (sha256 %s vs %s)" % (
            sha256_bytes(pkg_info)[:DIFFERENCE_DIGEST_CHARS], sha256_bytes(facts.metadata)[:DIFFERENCE_DIGEST_CHARS]))
    licence = files.get(LICENSE_NAME)
    if licence is not None and sha256_bytes(licence) != LICENSE_SHA256:
        problems.append("LICENSE is not the pinned MIT licence text (sha256 %s, pinned %s)" % (
            sha256_bytes(licence)[:DIFFERENCE_DIGEST_CHARS], LICENSE_SHA256[:DIFFERENCE_DIGEST_CHARS]))
    if licence is not None and facts.licence is not None and licence != facts.licence:
        problems.append("LICENSE differs from the wheel's licence member")
    return problems


def _source_problems(files, source_root):
    """With a source root: every member equals the source bytes and the member set equals the source allow-list."""
    if not os.path.isdir(source_root):
        return ["the source root cannot be read"]
    expected = collect_sdist_sources(source_root)
    problems = []
    for relative in sorted(files):
        if relative == SDIST_PKG_INFO:
            continue
        if relative not in expected:
            problems.append("member %s is not in the source root" % relative)
        elif files[relative] != expected[relative]:
            problems.append("member %s differs from the source root" % relative)
    problems += ["source file %s is missing from the sdist" % relative for relative in sorted(set(expected) - set(files))]
    return problems


def _canonical_problems(files, version, epoch, data):
    try:
        rebuilt = build_sdist(version, files, epoch)
    except BuildFailure as failure:
        return ["cannot be rebuilt with the writer (%s)" % failure]
    if rebuilt != data:
        return ["is not the canonical sdist: rebuilding the same members with the writer gives different bytes "
                "(tar format, member order, gzip layout or tar padding differ)"]
    return []


def sdist_structure_problems(data, version, epoch):
    """(members {relative: bytes}, findings) for the container, the tar headers and every member, in that order."""
    problems = sdist_gzip_problems(data, epoch)
    if problems and problems[0] == "is not a gzip file":
        return {}, problems
    raw, found = inflate_sdist(data)
    problems += found
    if raw is None:
        return {}, problems
    files, more = read_sdist_members(raw, sdist_top(version), epoch)
    return files, problems + sdist_header_problems(raw) + more


def check_sdist(path, name, epoch, facts, source_root, report):
    """Every sdist rule of `verify` (nothing is extracted); `facts` is a WheelFacts or None, `epoch` the recorded epoch or None."""
    data = _read(path)
    version = SDIST_FILE_PATTERN.fullmatch(name).group("version")
    files, problems = sdist_structure_problems(data, version, epoch)
    structural = list(problems)
    problems += _required_problems(files) if not structural else []
    problems += _content_problems(files) + _metadata_text_problems(files, version) + _wheel_problems(files, facts, version)
    problems += _source_problems(files, source_root) if source_root is not None and not structural else []
    if not structural and epoch is not None:
        problems += _canonical_problems(files, version, epoch, data)
    for problem in problems:
        report.add(name, problem)


# ---- check-sdist-rebuild (informational; not part of verify) ------------------------------------------------------

class RebuildUnavailable(Exception):
    """The rebuild could not be run (missing file, unusable record, failing build): reported, exit status 1."""


def wheel_member_facts(data):
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        return [(i.filename, archive.read(i), i.date_time, i.external_attr, i.compress_type, i.create_system, i.extra, i.comment)
                for i in archive.infolist()]


def _member_difference(first, second):
    labels = ("bytes", "date", "mode attributes", "compression method", "creator system", "extra field", "comment")
    differing = []
    for label, one, two in zip(labels, first[1:], second[1:]):
        if one != two and label == "bytes":
            differing.append("bytes (sha256 %s vs %s)" % (sha256_bytes(one)[:DIFFERENCE_DIGEST_CHARS],
                                                         sha256_bytes(two)[:DIFFERENCE_DIGEST_CHARS]))
        elif one != two:
            differing.append(label)
    return "member %s differs: %s" % (first[0], ", ".join(differing))


def wheel_differences(original, rebuilt):
    """Every difference between two wheels, member by member (names, order, bytes, date, attributes, method); [] when identical."""
    try:
        first, second = wheel_member_facts(original), wheel_member_facts(rebuilt)
    except ZIP_DATA_ERRORS:
        return ["a wheel is not a readable zip archive"]
    one, two = {m[0]: m for m in first}, {m[0]: m for m in second}
    found = ["member %s is only in the bundle wheel" % name for name in sorted(set(one) - set(two))]
    found += ["member %s is only in the rebuilt wheel" % name for name in sorted(set(two) - set(one))]
    found += [_member_difference(one[name], two[name]) for name in sorted(set(one) & set(two)) if one[name] != two[name]]
    if not found and [m[0] for m in first] != [m[0] for m in second]:
        found.append("the member order differs")
    if not found and original != rebuilt:
        found.append("every member is equal, only the zip container differs")
    return found


def _rebuild_inputs(bundle_dir):
    """(wheel path, wheel name, sdist path, sdist name, epoch) of a bundle whose sdist passes its own checks, else RebuildUnavailable."""
    report = Report()
    present = _regular_files(bundle_dir, report)
    wheel_name, sdist_name = check_layout(present, Report())
    for label, found in (("wheel", wheel_name), ("sdist", sdist_name)):
        if not found:
            raise RebuildUnavailable("the bundle has no single %s" % label)
    record = load_provenance(present[PROVENANCE_NAME], Report()) if PROVENANCE_NAME in present else UNREADABLE
    epoch = recorded_epoch(record)
    if epoch is None:
        raise RebuildUnavailable("%s is missing, unreadable or records no valid source_date_epoch" % PROVENANCE_NAME)
    if record["build"].get("command") not in (recorded_wheel_command(True), recorded_wheel_command(False)):
        raise RebuildUnavailable("the recorded wheel command is not the known offline pip wheel recipe; nothing is run")
    findings = Report()
    _guarded(sdist_name, findings, check_sdist, present[sdist_name], sdist_name, epoch,
             read_wheel_facts(present[wheel_name], wheel_name), None, findings)
    if findings.findings:
        raise RebuildUnavailable("the sdist fails its own checks (%s: %s)" % findings.findings[0])
    return present[wheel_name], wheel_name, present[sdist_name], sdist_name, epoch


def _sdist_files(path, name):
    """(version, {member path below the top directory: bytes}) of the checked sdist."""
    version = SDIST_FILE_PATTERN.fullmatch(name).group("version")
    files, _ = sdist_structure_problems(_read(path), version, None)
    return version, files


def _require_trusted_build_system(files):
    """Refuse (RebuildUnavailable) unless pyproject.toml names exactly SDIST_BUILD_SYSTEM: the rebuild runs that build, so a
    bundle must not be able to pick another backend, a backend-path or another requirement (verify never builds anything)."""
    try:
        found = tomllib.loads(files["pyproject.toml"].decode("utf-8"))["build-system"]
    except (KeyError, UnicodeDecodeError, tomllib.TOMLDecodeError):
        found = None
    if found != SDIST_BUILD_SYSTEM:
        raise RebuildUnavailable("the sdist pyproject.toml [build-system] table is not exactly %s; nothing is built from an "
                                 "sdist that names another build backend" % json.dumps(SDIST_BUILD_SYSTEM, sort_keys=True))


def _unpack_sdist(version, files, scratch):
    """Write the members of the checked sdist below scratch/unpacked/<top> and return that directory."""
    top_dir = os.path.join(scratch, "unpacked", sdist_top(version))
    for relative, data in files.items():
        target = os.path.join(top_dir, *relative.split("/"))
        os.makedirs(os.path.dirname(target), exist_ok=True)
        with open(target, "wb") as stream:
            stream.write(data)
        os.chmod(target, 0o644)
    _normalise_directory_modes(os.path.join(scratch, "unpacked"))
    return top_dir


def _requires_python_of(files):
    try:
        return parse_requires_python(tomllib.loads(files["pyproject.toml"].decode("utf-8"))["project"]["requires-python"])
    except (KeyError, UnicodeDecodeError, tomllib.TOMLDecodeError, Refused) as error:
        raise RebuildUnavailable("the sdist pyproject.toml has no readable project.requires-python (%s)" % type(error).__name__)


def _run_rebuild(scratch, top_dir, files, epoch, runner, python):
    wheel_out = os.path.join(scratch, "wheel-out")
    os.makedirs(wheel_out)
    meets = python_meets(sys.version_info, _requires_python_of(files))
    finished = runner(wheel_command(python, wheel_out, top_dir, not meets), child_environment(scratch, epoch), PIP_TIMEOUT_SECONDS)
    if finished.returncode != 0:
        raise RebuildUnavailable("pip wheel failed (exit status %s): %s" % (finished.returncode, (finished.stderr or "").strip()[-1500:]))
    wheels = sorted(name for name in os.listdir(wheel_out) if name.endswith(".whl"))
    if len(wheels) != 1:
        raise RebuildUnavailable("pip wheel did not write exactly one wheel (found %d)" % len(wheels))
    return _read(os.path.join(wheel_out, wheels[0]))


def _rebuild_and_compare(bundle_dir, stdout, runner, python):
    wheel_path, _, sdist_path, sdist_name, epoch = _rebuild_inputs(bundle_dir)
    version, files = _sdist_files(sdist_path, sdist_name)
    _require_trusted_build_system(files)
    scratch = tempfile.mkdtemp(prefix="sdist-rebuild-")
    previous_umask = os.umask(BUILD_UMASK)
    try:
        top_dir = _unpack_sdist(version, files, scratch)
        rebuilt = _run_rebuild(scratch, top_dir, files, epoch, runner, python)
    finally:
        os.umask(previous_umask)
        shutil.rmtree(scratch, ignore_errors=True)
    differences = wheel_differences(_read(wheel_path), rebuilt)
    note = "informational only, not part of verify: one toolchain on this interpreter; it says nothing about another toolchain"
    if not differences:
        stdout.write("check-sdist-rebuild: IDENTICAL: the wheel rebuilt offline from the sdist is byte-for-byte the bundle wheel "
                     "(sha256 %s)\n  %s\n" % (sha256_bytes(rebuilt)[:DIFFERENCE_DIGEST_CHARS], note))
        return EXIT_OK
    stdout.write("check-sdist-rebuild: DIFFERENT: the wheel rebuilt from the sdist is not the bundle wheel\n")
    stdout.write("".join("  - %s\n" % line for line in differences) + "  %s\n" % note)
    return EXIT_FAIL


def check_sdist_rebuild(bundle_dir, stdout, runner=run_command, python=None):
    """Unpack the sdist in a scratch directory, rebuild the wheel offline, compare it with the bundle wheel; exit status 0 or 1."""
    try:
        return _rebuild_and_compare(bundle_dir, stdout, runner, python or sys.executable)
    except (RebuildUnavailable, BuildFailure) as problem:
        stdout.write("check-sdist-rebuild: could not run: %s\n" % problem)
        return EXIT_FAIL


# --------------------------------------------------------------------------------------------------------------
# Command line
# --------------------------------------------------------------------------------------------------------------

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
VERIFY_LIMITS = "not signed, so this does not prove who built it; private, not a release"


class _Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Refused(message)


def build_parser():
    parser = _Parser(prog="release_bundle.py", description="Build and verify the private release bundle.")
    commands = parser.add_subparsers(dest="command", required=True, parser_class=_Parser)
    build = commands.add_parser("build", help="build the six-file bundle into an empty directory outside the repository",
                                description="Build the six-file bundle into a new or empty directory outside the repository.")
    build.add_argument("--out", required=True, help="new or empty directory outside the repository")
    build.add_argument("--source-date-epoch", required=True, help="integer seconds since 1970, at least 315532800")
    verify = commands.add_parser("verify", help="re-check a bundle directory (read-only)",
                                 description="Re-check the six bundle files of a bundle directory (read-only).")
    verify.add_argument("bundle", help="directory holding the six bundle files")
    verify.add_argument("--source-root", help="optional repository root for the source cross-checks")
    rebuild = commands.add_parser("check-sdist-rebuild", help="rebuild the wheel offline from the sdist and compare it "
                                  "with the bundle wheel (informational, not part of verify; runs the setuptools build)",
                                  description="Informational and not part of verify: rebuild the wheel offline from the sdist "
                                  "and list every difference from the bundle wheel (the bundle is not changed). " + REBUILD_WARNING)
    rebuild.add_argument("bundle", help="directory holding the six bundle files")
    return parser


def _run_build(arguments, stdout):
    epoch = parse_epoch(arguments.source_date_epoch)
    record = build_bundle(REPO_ROOT, arguments.out, epoch)
    stdout.write("build: wrote %d files to the output directory (release_status=%s)\n"
                 % (len(record["artifacts"]) + 2, record["release_status"]))
    for artifact in record["artifacts"]:
        stdout.write("  %s sha256=%s size=%d\n" % (artifact["name"], artifact["sha256"], artifact["size_bytes"]))
    stdout.write("  reproducible_build_checked=%s\n" % str(record["reproducible_build_checked"]).lower())
    if record["reproducibility"]["difference"]:
        stdout.write("  difference: %s\n" % record["reproducibility"]["difference"])
    return EXIT_OK


def _run_verify(arguments, stdout):
    if not os.path.isdir(arguments.bundle):
        raise Refused("BUNDLE_DIR is not a directory")
    if arguments.source_root is not None and not os.path.isdir(arguments.source_root):
        raise Refused("--source-root is not a directory")
    findings = verify_bundle(arguments.bundle, arguments.source_root)
    for artifact, message in findings:
        stdout.write("FAIL %s: %s\n" % (artifact, message))
    if findings:
        stdout.write("verify: FAIL (%d findings)\n" % len(findings))
        return EXIT_FAIL
    if arguments.source_root is None:
        stdout.write("source cross-check: not performed (no --source-root)\n")
    else:
        stdout.write("source cross-check: performed against the given --source-root\n")
    stdout.write("verify: PASS (self-consistency of the six bundle files only; %s)\n" % VERIFY_LIMITS)
    return EXIT_OK


def _run_check_sdist_rebuild(arguments, stdout):
    if not os.path.isdir(arguments.bundle):
        raise Refused("BUNDLE_DIR is not a directory")
    return check_sdist_rebuild(arguments.bundle, stdout)


def main(argv, stdout=None, stderr=None):
    stdout = stdout or sys.stdout
    stderr = stderr or sys.stderr
    try:
        arguments = build_parser().parse_args(argv)
        if arguments.command == "build":
            return _run_build(arguments, stdout)
        if arguments.command == "check-sdist-rebuild":
            return _run_check_sdist_rebuild(arguments, stdout)
        return _run_verify(arguments, stdout)
    except Refused as refusal:
        stderr.write("release_bundle: refused: %s\n" % refusal)
        return EXIT_REFUSED
    except BuildFailure as failure:
        stderr.write("release_bundle: build failed: %s\n" % failure)
        return EXIT_FAIL
    except SystemExit as leaving:
        return leaving.code if isinstance(leaving.code, int) else EXIT_REFUSED


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
