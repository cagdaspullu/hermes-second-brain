"""Preflight: everything that is checked before the first write. Read-only; any refusal changes nothing."""

import hashlib
import posixpath
from dataclasses import dataclass

from sb_installer.domain.checksums import checksum_for, normalize_sha256, parse_sha256sums
from sb_installer.domain.environment import check_environment
from sb_installer.domain.errors import InstallerError
from sb_installer.domain.layout import BIN_NAME, SKELETON_NAMES, SKILL_FILE, SKILL_SUBDIR, Layout, is_txn_dir_name, is_version_dir_name
from sb_installer.domain.plan import PlanFacts, SkillTarget, build_install_plan
from sb_installer.domain.report import Notice
from sb_installer.domain.tree import DIR, FILE, SYMLINK
from sb_installer.domain.wheel import make_version_id, parse_wheel_file_name
from sb_installer.ports import FileTooLargeError
from sb_installer.usecases.guards import (bin_dir_overlap, require_manifest_apart_from_user_data, require_plain_root_entries, require_root_apart_from_user_data,
                                          skill_overlap)
from sb_installer.usecases.inspection import drift_of, read_state

MAX_CHECKSUMS_BYTES = 64 * 1024
MAX_SKILL_BYTES = 1024 * 1024
SKILL_CHECKSUM_NAME = "SKILL.md"
INSTALL, UPGRADE, UNCHANGED = "install", "upgrade", "unchanged"


@dataclass(frozen=True)
class VerifiedWheel:
    path: str
    name: object
    sha256: str


@dataclass(frozen=True)
class VerifiedSkill:
    dir: str
    subdir: str
    file_path: str
    data: bytes
    sha256: str
    create_dir: bool


@dataclass(frozen=True)
class Assessment:
    verdict: str
    wheel: object
    version_id: str
    manifest: object
    manifest_bytes: object
    skill: object
    bin_path: object
    create_bin: bool
    plan: tuple
    entry_path: str
    warnings: tuple

    @property
    def fingerprint(self):
        """What must not change between the preflight and the re-check under the lock."""
        skill_dir_new = None if self.skill is None else self.skill.create_dir
        return (self.verdict, self.version_id, self.manifest_bytes, self.create_bin, skill_dir_new)


class Preflight:
    def __init__(self, fs, host, policy):
        self._fs = fs
        self._host = host
        self._policy = policy

    def assess(self, request, txn_id):
        check_environment(self._policy, self._host.facts())
        locations = request.locations
        layout = Layout(locations.root)
        table = self._read_checksums(request.checksums_path)
        wheel = self._verified_wheel(request, table)
        skill_input = self._verified_skill_input(request, table)
        version_id = make_version_id(wheel.name.version, wheel.sha256)
        state = read_state(self._fs, locations.root)
        manifest = state.manifest
        if state.root_exists:
            require_plain_root_entries(self._fs, layout)
        require_root_apart_from_user_data(self._fs, locations)
        if manifest is not None:
            require_manifest_apart_from_user_data(self._fs, locations, manifest)
            self._refuse_drift(manifest)
        else:
            self._require_clean_root(layout)
            self._require_dedicated_root(layout, state.root_exists)
        self._check_version_dir(layout, version_id, manifest, wheel)
        bin_path = self._bin_path(request, locations)
        skill = self._skill_target(request, skill_input, manifest, locations)
        self._check_options(request, manifest, bin_path, skill)
        verdict = self._verdict(manifest, wheel)
        if verdict == UNCHANGED:
            self._check_same_wheel_options(request, manifest, bin_path, skill)
        create_bin = verdict != UNCHANGED and self._bin_needs_link(bin_path, manifest)
        entry_path = bin_path if bin_path else self._existing_bin(manifest) or layout.entry_script()
        plan = () if verdict == UNCHANGED else build_install_plan(PlanFacts(
            root=locations.root, txn_id=txn_id, version_id=version_id, wheel_file_name=wheel.name.file_name,
            root_exists=state.root_exists, tmp_exists=self._is_plain_dir(layout.tmp), versions_exists=self._is_plain_dir(layout.versions),
            bin_link_path=bin_path if create_bin else None,
            skill=None if skill is None else SkillTarget(skill.subdir, skill.file_path, skill.create_dir),
            prune_ids=self._prune_ids(manifest, verdict), missing_parents=self._missing_parents(locations.root)))
        return Assessment(verdict, wheel, version_id, manifest, state.manifest_bytes, skill, bin_path, create_bin, plan,
                          entry_path, self._warnings(request, locations, manifest, skill, verdict, bin_path))

    # ---- inputs --------------------------------------------------------------------------------------------
    def _read_checksums(self, path):
        if path is None:
            return None
        try:
            data = self._fs.read_limited(path, MAX_CHECKSUMS_BYTES)
        except FileTooLargeError:
            raise InstallerError("checksums_malformed", "the checksums file is larger than 64 KiB") from None
        except OSError:
            raise InstallerError("checksums_unreadable", f"cannot read the checksums file {path}") from None
        return parse_sha256sums(data)

    def _verified_wheel(self, request, table):
        _require_absolute(request.wheel_path, "the wheel path")
        name = parse_wheel_file_name(posixpath.basename(request.wheel_path))
        expected = _expected_wheel_sha256(request.sha256, table, name.file_name)
        try:
            actual = self._fs.hash_file(request.wheel_path, follow_symlinks=True)
        except OSError:
            raise InstallerError("wheel_not_found", f"cannot read the wheel {request.wheel_path}") from None
        if actual != expected:
            raise InstallerError("checksum_mismatch", f"the sha256 of {name.file_name} does not match the expected value")
        return VerifiedWheel(request.wheel_path, name, actual)

    def _verified_skill_input(self, request, table):
        skill = request.skill
        if skill is None:
            return None
        _require_absolute(skill.source, "the skill source path")
        expected = _expected_skill_sha256(skill.sha256, table)
        found = self._fs.lstat(skill.source)
        if found is None or found.kind != FILE:
            raise InstallerError("skill_source_invalid", f"the skill source {skill.source} must be a regular file, not a link or a directory")
        try:
            data = self._fs.read_limited(skill.source, MAX_SKILL_BYTES, follow_symlinks=False)
        except (OSError, FileTooLargeError):
            raise InstallerError("skill_source_invalid", f"cannot read the skill source {skill.source}") from None
        if not _is_text(data):
            raise InstallerError("skill_source_invalid", f"the skill source {skill.source} is not UTF-8 text without NUL bytes")
        if hashlib.sha256(data).hexdigest() != expected:
            raise InstallerError("skill_checksum_mismatch", "the sha256 of the skill source does not match the expected value")
        return data, expected

    # ---- existing state ----------------------------------------------------------------------------------------
    def _refuse_drift(self, manifest):
        findings = drift_of(self._fs, manifest)
        if findings:
            first = findings[0]
            raise InstallerError("drift_present", f"{len(findings)} managed path(s) differ from the manifest (first: {first.kind} {first.path}); "
                                                  "read `status`; uninstall preserves modified files")

    def _require_clean_root(self, layout):
        if self._fs.lstat(layout.current) is not None:
            raise InstallerError("root_invalid", f"{layout.current} exists but no manifest owns it")

    def _require_dedicated_root(self, layout, root_exists):
        """Without a manifest an existing root may hold only the installer's skeleton and debris named like the installer's own."""
        if not root_exists:
            return
        for name in self._fs.list_names(layout.root) or []:
            offending = name if name not in SKELETON_NAMES else self._first_foreign_entry(layout.root, name)
            if offending is not None:
                raise InstallerError("root_not_dedicated", f"{offending} is not installer-made; the install root must be new, empty or an existing installer root")

    def _first_foreign_entry(self, root, skeleton_name):
        """Relative path of the first entry inside tmp/, versions/ or backups/ that is not a directory with an installer-made name."""
        if skeleton_name == "lock":
            return None
        accepts = is_version_dir_name if skeleton_name == "versions" else is_txn_dir_name
        directory = posixpath.join(root, skeleton_name)
        for name in self._fs.list_names(directory) or []:
            entry = self._fs.lstat(posixpath.join(directory, name))
            if entry is None or entry.kind != DIR or not accepts(name):
                return posixpath.join(skeleton_name, name)
        return None

    def _check_version_dir(self, layout, version_id, manifest, wheel):
        retained = () if manifest is None else manifest.retained_ids()
        names = self._fs.list_names(layout.versions) or []
        for name in names:
            if name != version_id and name.lower() == version_id.lower():
                raise InstallerError("bad_version_id", f"the version id {version_id} collides case-insensitively with {name}")
        if version_id in names and version_id not in retained:
            raise InstallerError("orphan_version_dir", f"{layout.version_dir(version_id)} exists but the manifest does not list it")
        if manifest is not None and version_id == manifest.version_id and wheel.sha256 != manifest.wheel_sha256:
            raise InstallerError("bad_version_id", "the version id collides with the installed version but the wheel differs")
        if manifest is not None and version_id == manifest.previous_id:
            raise InstallerError("version_already_retained", f"{version_id} is the retained previous version; use rollback")

    def _verdict(self, manifest, wheel):
        if manifest is None:
            return INSTALL
        return UNCHANGED if manifest.wheel_sha256 == wheel.sha256 else UPGRADE

    def _prune_ids(self, manifest, verdict):
        if verdict == UPGRADE and manifest.previous_id is not None:
            return (manifest.previous_id,)
        return ()

    def _missing_parents(self, root):
        missing = []
        parent = posixpath.dirname(root)
        while parent != posixpath.dirname(parent):
            entry = self._fs.lstat(parent)
            if entry is not None:
                if not self._fs.is_dir(parent):
                    raise InstallerError("root_invalid", f"{parent}, a parent of the install root, is not a directory")
                break
            missing.append(parent)
            parent = posixpath.dirname(parent)
        return tuple(reversed(missing))

    def _is_plain_dir(self, path):
        entry = self._fs.lstat(path)
        return entry is not None and entry.kind == DIR

    # ---- targets outside the root -------------------------------------------------------------------------------
    def _bin_path(self, request, locations):
        if not request.bin_link:
            return None
        _require_normalised(locations.bin_dir, "the bin dir")
        if not self._fs.is_dir(locations.bin_dir):
            raise InstallerError("bin_dir_invalid", f"the bin dir {locations.bin_dir} does not exist; create it or use --bin-dir or --no-bin-link")
        label = bin_dir_overlap(self._fs, locations, locations.bin_dir)
        if label is not None:
            raise InstallerError("bin_dir_invalid", f"the bin dir {locations.bin_dir} is, or lies inside, the {label}; choose another --bin-dir or use --no-bin-link")
        return posixpath.join(locations.bin_dir, BIN_NAME)

    def _bin_needs_link(self, bin_path, manifest):
        if bin_path is None:
            return False
        existing = self._fs.lstat(bin_path)
        if existing is None:
            return True
        owned = manifest is not None and manifest.bin_link == bin_path and existing.kind == SYMLINK
        if not owned:
            raise InstallerError("bin_target_foreign", f"{bin_path} exists and is not owned by this installation; it is never replaced")
        return False

    def _existing_bin(self, manifest):
        return None if manifest is None else manifest.bin_link

    def _skill_target(self, request, skill_input, manifest, locations):
        if request.skill is None:
            return None
        data, digest = skill_input
        skill_dir = request.skill.dir
        self._check_skill_dir(skill_dir, locations)
        subdir = posixpath.join(skill_dir, SKILL_SUBDIR)
        file_path = posixpath.join(subdir, SKILL_FILE)
        sub = self._fs.lstat(subdir)
        if sub is not None and sub.kind != DIR:
            raise InstallerError("skill_dir_invalid", f"{subdir} exists and is not a plain directory")
        existing = self._fs.lstat(file_path) if sub is not None else None
        if existing is not None and not self._owns_skill_file(manifest, skill_dir, file_path, existing):
            raise InstallerError("skill_target_foreign", f"{file_path} exists and is not owned by this installation; it is never replaced")
        return VerifiedSkill(skill_dir, subdir, file_path, data, digest, create_dir=sub is None)

    def _owns_skill_file(self, manifest, skill_dir, file_path, existing):
        if manifest is None or manifest.skill is None or manifest.skill.dir != skill_dir or existing.kind != FILE:
            return False
        return any(e.path == file_path for e in manifest.entries)

    def _check_skill_dir(self, skill_dir, locations):
        _require_normalised(skill_dir, "the skill dir")
        entry = self._fs.lstat(skill_dir)
        if skill_dir == "/" or entry is None or entry.kind != DIR:
            raise InstallerError("skill_dir_invalid", f"the skill dir {skill_dir} must be an existing directory (not a symlink, not /)")
        label = skill_overlap(self._fs, locations, skill_dir)
        if label is not None:
            raise InstallerError("skill_dir_invalid", f"the skill dir, or the second-brain directory below it, resolves to or into the {label}; refusing")

    # ---- options -----------------------------------------------------------------------------------------------
    def _check_options(self, request, manifest, bin_path, skill):
        if manifest is None:
            return
        if bin_path is not None and manifest.bin_link is not None and manifest.bin_link != bin_path:
            raise InstallerError("options_changed", "the installation owns a bin link at a different path")
        if skill is not None and manifest.skill is not None and manifest.skill.dir != skill.dir:
            raise InstallerError("options_changed", "the installation owns a skill file in a different directory")

    def _check_same_wheel_options(self, request, manifest, bin_path, skill):
        if bin_path is not None and manifest.bin_link != bin_path:
            raise InstallerError("options_changed", "the wheel is installed already, but without the requested bin link")
        if skill is not None and (manifest.skill is None or manifest.skill.sha256 != skill.sha256):
            raise InstallerError("options_changed", "the wheel is installed already, but without the requested skill file")

    def _warnings(self, request, locations, manifest, skill, verdict, bin_path):
        warnings = []
        if (bin_path or self._existing_bin(manifest)) and not _on_path(locations.bin_dir, request.search_path):
            warnings.append(Notice("bin_dir_not_on_path", "the bin dir is not on PATH; call the entry path directly or add the dir to PATH"))
        if skill is not None:
            warnings.append(Notice("skill_installed_not_proof_of_host_loading", "the skill file is installed; that does not prove a host loaded it"))
        return tuple(warnings)


def _expected_wheel_sha256(explicit, table, file_name):
    if explicit is not None:
        return normalize_sha256(explicit)
    if table is not None:
        return checksum_for(table, file_name)
    raise InstallerError("checksum_missing", "wheel verification is mandatory: give --sha256 HEX or --checksums SHA256SUMS")


def _expected_skill_sha256(explicit, table):
    if explicit is not None:
        return normalize_sha256(explicit)
    if table is not None and SKILL_CHECKSUM_NAME in table:
        return table[SKILL_CHECKSUM_NAME]
    raise InstallerError("skill_checksum_missing", "give --skill-sha256 HEX or a SKILL.md line in the --checksums file")


def _is_text(data):
    try:
        data.decode("utf-8")
    except UnicodeDecodeError:
        return False
    return b"\x00" not in data


def _require_absolute(path, what):
    if not path or not posixpath.isabs(path):
        raise InstallerError("path_invalid", f"{what} must be an absolute path")


def _require_normalised(path, what):
    """Paths the manifest records must read back unchanged: no `..`, no `.`, no empty segments, no trailing slash."""
    _require_absolute(path, what)
    if posixpath.normpath(path) != path:
        raise InstallerError("path_invalid", f"{what} must be a normalised absolute path (no `..` or `.` segments, no doubled or trailing slash)")


def _on_path(directory, search_path):
    return posixpath.normpath(directory) in {posixpath.normpath(p) for p in search_path if p}
