"""Shared helpers for the P2.3b hostile-input tests (S1-S9). Standard library only.

Everything here builds synthetic workspaces in temp dirs on top of lifecycle.installer_fakes. A `Decoy` is a directory
outside the install root that holds canary files: an attack that makes the installer follow a link into it shows up as a
changed byte, mode, mtime or directory listing.
"""

import json
import os
import shutil

from lifecycle.installer_fakes import FakeRunner, Harness, Workspace, sha256_bytes

ALL_COMMANDS = ("install_same", "install_new", "rollback", "uninstall", "recover", "status", "rollback_dry_run", "uninstall_dry_run")
CANARY_TEXT = b"decoy canary: never read, written, listed or deleted\n"


class Decoy:
    """A tree next to the workspace that must stay byte, mode, mtime and listing identical."""

    def __init__(self, ws, name="decoy"):
        self._ws = ws
        self.path = ws.path(name)
        os.makedirs(os.path.join(self.path, "sub"))
        for relative in ("canary.txt", os.path.join("sub", "canary2.txt")):
            with open(os.path.join(self.path, relative), "wb") as stream:
                stream.write(CANARY_TEXT)
        self.file = os.path.join(self.path, "canary.txt")
        self.before = ws.snapshot(self.path)

    def refresh(self):
        self.before = self._ws.snapshot(self.path)

    def assert_untouched(self, testcase, message=""):
        testcase.assertEqual(self._ws.snapshot(self.path), self.before, f"the decoy tree changed {message}")


def read(path):
    with open(path, "rb") as stream:
        return stream.read()


def write(path, data):
    with open(path, "wb") as stream:
        stream.write(data)


def install_versions(testcase, ws, versions=("0.1.0", "0.1.1"), skill=True, harness=None):
    """Install `versions` one after the other (so rollback has a target); returns the harness used."""
    harness = harness or Harness(ws)
    for version in versions:
        wheel, sha = ws.wheel(version)
        report = harness.install(ws.install_request(wheel, sha, skill=skill))
        testcase.assertIn(report.result, ("installed", "upgraded"), report.error)
    return harness


def command_table(ws, harness):
    """name -> callable running that command against `ws`; install_new uses a version no scenario has installed."""
    same_wheel, same_sha = ws.wheel("0.1.1")
    new_wheel, new_sha = ws.wheel("0.2.0")
    return {
        "install_same": lambda: harness.install(ws.install_request(same_wheel, same_sha, skill=True)),
        "install_new": lambda: harness.install(ws.install_request(new_wheel, new_sha, skill=True)),
        "rollback": harness.rollback,
        "uninstall": harness.uninstall,
        "recover": harness.recover,
        "status": harness.status,
        "rollback_dry_run": lambda: harness.rollback(dry_run=True),
        "uninstall_dry_run": lambda: harness.uninstall(dry_run=True),
    }


def manifest_document(ws):
    return json.loads(read(os.path.join(ws.root, "manifest.json")))


def write_manifest_document(ws, document):
    write(os.path.join(ws.root, "manifest.json"), (json.dumps(document, indent=2, sort_keys=True) + "\n").encode("utf-8"))


def move_aside(ws, relative):
    """Move a path out of the install root (into ws/aside) so a hostile replacement can take its place."""
    aside = ws.path("aside")
    os.makedirs(aside, exist_ok=True)
    source = os.path.join(ws.root, relative)
    if os.path.lexists(source):
        shutil.move(source, os.path.join(aside, relative.replace("/", "_")))


def tree_names(path):
    return sorted(os.listdir(path)) if os.path.isdir(path) else None


# ---- tampered manifest catalogue (S2) ----------------------------------------------------------------------------------------

VICTIM_LINK_TARGET = "/nonexistent/victim-target"


def plant_victims(ws):
    """User-owned paths a tampered manifest might name: a foreign symlink and a user file inside the config dir."""
    victim_dir = ws.path("victim")
    os.makedirs(victim_dir, exist_ok=True)
    victim_link = os.path.join(victim_dir, "second-brain")
    os.symlink(VICTIM_LINK_TARGET, victim_link)
    config_skill = os.path.join(ws.config_dir, "SKILL.md")
    write(config_skill, b"a user file that happens to be named SKILL.md")
    return victim_link, config_skill


def _first_with(document, key):
    return next(entry for entry in document["entries"] if key in entry)


def manifest_mutations(ws, document):
    """(name, mutated document): each one is a tampered manifest the installer must refuse as manifest_invalid."""
    import copy

    version_id = document["version_id"]
    victim_link = os.path.join(ws.path("victim"), "second-brain")
    config_skill_dir = os.path.dirname(ws.config_dir)

    def edit(change):
        clone = copy.deepcopy(document)
        change(clone)
        return clone

    def add_entry(**entry):
        return edit(lambda d: d["entries"].append(entry))

    def set_current(target):
        def change(d):
            for entry in d["entries"]:
                if entry["path"] == "current":
                    entry["target"] = target
        return edit(change)

    def point_bin_link_at_victim(d):
        real = d["options"]["bin_link"]["path"]
        d["entries"] = [e for e in d["entries"] if e["path"] != real]
        d["options"]["bin_link"] = {"path": victim_link}
        d["entries"].append({"path": victim_link, "kind": "symlink", "target": VICTIM_LINK_TARGET})

    def rename_bin_link(d):
        real = d["options"]["bin_link"]["path"]
        renamed = os.path.join(os.path.dirname(real), "other-name")
        for entry in d["entries"]:
            if entry["path"] == real:
                entry["path"] = renamed
        d["options"]["bin_link"] = {"path": renamed}

    def point_skill_dir_at_config(d):
        skill = d["options"]["skill"]
        d["entries"] = [e for e in d["entries"] if not e["path"].startswith(skill["dir"])]
        digest = hashlib_sha256(read(os.path.join(ws.config_dir, "SKILL.md")))
        d["options"]["skill"] = {"dir": config_skill_dir, "sha256": digest, "created_dir": False}
        d["entries"].append({"path": os.path.join(config_skill_dir, "second-brain"), "kind": "dir", "mode": "0755"})
        d["entries"].append({"path": os.path.join(config_skill_dir, "second-brain", "SKILL.md"), "kind": "file", "mode": "0644", "sha256": digest})

    def set_mode(value):
        return edit(lambda d: _first_with(d, "mode").update(mode=value))

    return [
        ("relative_traversal_path", add_entry(path=f"versions/{version_id}/../../../victim/x", kind="file", mode="0644", sha256="a" * 64)),
        ("dotdot_after_versions", add_entry(path="versions/../tmp", kind="dir", mode="0755")),
        ("empty_path_part", add_entry(path=f"versions//{version_id}", kind="dir", mode="0755")),
        ("nul_in_path", add_entry(path=f"versions/{version_id}/a\x00b", kind="file", mode="0644", sha256="a" * 64)),
        ("absolute_path_outside_root", add_entry(path="/etc/passwd", kind="file", mode="0644", sha256="a" * 64)),
        ("absolute_path_in_config_dir", add_entry(path=os.path.join(ws.config_dir, "config.toml"), kind="file", mode="0644", sha256="a" * 64)),
        ("absolute_path_in_state_dir", add_entry(path=os.path.join(ws.state_dir, "index.sqlite3"), kind="file", mode="0644", sha256="a" * 64)),
        ("path_in_a_version_that_is_not_retained", add_entry(path="versions/0.0.9-" + "0" * 12 + "/x", kind="file", mode="0644", sha256="a" * 64)),
        ("current_target_outside_versions", set_current("/etc")),
        ("current_target_is_another_version", set_current("versions/0.0.9-" + "0" * 12)),
        ("current_target_traversal", set_current("versions/../../etc")),
        ("wrong_schema_version", edit(lambda d: d.update(schema_version=2))),
        ("schema_version_is_text", edit(lambda d: d.update(schema_version="1"))),
        ("duplicate_paths", add_entry(**_first_with(document, "mode"))),
        ("mode_out_of_range", set_mode("9999")),
        ("mode_with_five_digits", set_mode("07777")),
        ("mode_is_a_number", set_mode(493)),
        ("mode_is_negative_text", set_mode("-755")),
        ("huge_entry_list", edit(lambda d: d.update(entries=[{"path": f"versions/{version_id}/f{i}", "kind": "dir", "mode": "0755"} for i in range(20001)]))),
        ("entries_is_not_a_list", edit(lambda d: d.update(entries="versions"))),
        ("root_names_another_directory", edit(lambda d: d.update(root=ws.path("elsewhere")))),
        ("version_id_traversal", edit(lambda d: d.update(version_id="../x"))),
        ("version_id_with_slash", edit(lambda d: d.update(previous_id="a/b"))),
        ("unknown_top_level_key", edit(lambda d: d.update(evil=1))),
        ("unknown_entry_kind", add_entry(path=f"versions/{version_id}/x", kind="device", mode="0644")),
        ("entry_without_kind", add_entry(path=f"versions/{version_id}/x")),
        ("bin_link_names_a_foreign_symlink", edit(point_bin_link_at_victim)),
        ("bin_link_with_another_name", edit(rename_bin_link)),
        ("skill_dir_is_the_config_dir", edit(point_skill_dir_at_config)),
    ]


def raw_manifest_mutations():
    """(name, bytes): manifests that are not even a JSON object."""
    return [
        ("empty", b""),
        ("malformed_json", b"{\"schema_version\": 1,"),
        ("not_an_object", b"[1, 2, 3]"),
        ("not_utf8", b"\xff\xfe{\"schema_version\": 1}"),
        ("nul_bytes", b"\x00" * 64),
        ("larger_than_the_limit", b" " * (5 * 1024 * 1024 + 1)),
        ("deeply_nested", b"[" * 5000 + b"]" * 5000),
    ]


def hashlib_sha256(data):
    import hashlib
    return hashlib.sha256(data).hexdigest()


# ---- crashed upgrade with journal and backup (S2, records) ---------------------------------------------------------------

NEW_SKILL_BYTES = b"---\nname: second-brain\n---\na second, newer synthetic skill body\n"


def crashed_upgrade(testcase, point, new_skill=True):
    """An installed 0.1.0 whose upgrade to 0.2.0 was killed at `point`; returns (workspace, txn id, new wheel path, sha)."""
    from lifecycle.installer_fakes import CrashAt, SimulatedCrash

    ws = Workspace(testcase)
    install_versions(testcase, ws, versions=("0.1.0",))
    if new_skill:
        write(ws.skill_source, NEW_SKILL_BYTES)
        ws.skill_bytes = NEW_SKILL_BYTES
    wheel, sha = ws.wheel("0.2.0")
    with testcase.assertRaises(SimulatedCrash):
        Harness(ws, faults=CrashAt(point)).install(ws.install_request(wheel, sha, skill=True))
    txn = json.loads(read(os.path.join(ws.root, "journal.json")))["txn"]
    return ws, txn, wheel, sha


def journal_mutations(ws, document):
    """(name, bytes) tampered journals; `document` is the real journal as a dict."""
    import copy

    def edit(change):
        clone = copy.deepcopy(document)
        change(clone)
        return json.dumps(clone, indent=2, sort_keys=True).encode("utf-8")

    config = ws.config_dir
    return [
        ("txn_traversal", edit(lambda d: d.update(txn="../../victim"))),
        ("txn_outside_the_pattern", edit(lambda d: d.update(txn="20261125T120000Z-ZZZZZZZZ"))),
        ("txn_with_slash", edit(lambda d: d.update(txn="a/b"))),
        ("temp_path_absolute_outside", edit(lambda d: d.update(temp_paths=["/etc/passwd"]))),
        ("temp_path_traversal", edit(lambda d: d.update(temp_paths=[os.path.join(ws.root, "..", "victim")]))),
        ("temp_path_relative", edit(lambda d: d.update(temp_paths=["victim"]))),
        ("temp_path_in_config_dir", edit(lambda d: d.update(temp_paths=[os.path.join(config, "config.toml")]))),
        ("too_many_temp_paths", edit(lambda d: d.update(temp_paths=d["temp_paths"] * 8))),
        ("bin_link_relative", edit(lambda d: d.update(bin_link="bin/second-brain"))),
        ("bin_link_not_normalised", edit(lambda d: d.update(bin_link=os.path.join(ws.bin_dir, "..", "bin", "second-brain")))),
        ("skill_dir_relative", edit(lambda d: d.update(skill_dir="skills"))),
        ("skill_dir_is_root_dir", edit(lambda d: d.update(skill_dir="/"))),
        ("skill_dir_is_the_config_parent", edit(lambda d: d.update(skill_dir=os.path.dirname(config)))),
        ("skill_dir_is_inside_the_install_root", edit(lambda d: d.update(skill_dir=os.path.join(ws.root, "versions")))),
        ("wrong_schema_version", edit(lambda d: d.update(schema_version=2))),
        ("schema_version_is_text", edit(lambda d: d.update(schema_version="1"))),
        ("missing_key", edit(lambda d: d.pop("steps"))),
        ("unknown_key", edit(lambda d: d.update(evil=True))),
        ("unknown_operation", edit(lambda d: d.update(operation="format"))),
        ("steps_is_a_string", edit(lambda d: d.update(steps="write_skill"))),
        ("step_done_is_text", edit(lambda d: d["steps"][0].update(done="yes"))),
        ("steps_of_another_operation", edit(lambda d: d.update(steps=[{"name": "delete", "done": False}]))),
        ("deleting_is_text", edit(lambda d: d.update(deleting="yes"))),
        ("from_id_traversal", edit(lambda d: d.update(from_id="../x"))),
        ("to_id_is_a_number", edit(lambda d: d.update(to_id=5))),
        ("version_ids_too_long", edit(lambda d: d.update(version_ids=[d["to_id"]] * 9))),
        ("version_id_traversal", edit(lambda d: d.update(version_ids=["../../x"]))),
        ("skill_sha256_not_hex", edit(lambda d: d.update(skill_sha256="xyz"))),
        ("flag_is_a_number", edit(lambda d: d.update(skill_dir_created=1))),
        ("larger_than_one_mib", edit(lambda d: d.update(padding="x" * (1024 * 1024)))),
        ("empty", b""),
        ("not_json", b"{\"txn\": "),
        ("not_an_object", b"[]"),
        ("not_utf8", b"\xff\xfe\x00"),
        ("deeply_nested", b"[" * 5000 + b"]" * 5000),
    ]


def record_mutations(document):
    """(name, bytes) tampered backup.json files; `document` is the real record as a dict."""
    import copy

    def edit(change):
        clone = copy.deepcopy(document)
        change(clone)
        return json.dumps(clone, indent=2, sort_keys=True).encode("utf-8")

    return [
        ("wrong_schema_version", edit(lambda d: d.update(schema_version=2))),
        ("txn_traversal", edit(lambda d: d.update(txn="../../victim"))),
        ("txn_of_another_transaction", edit(lambda d: d.update(txn="20200101T000000Z-00000000"))),
        ("unknown_operation", edit(lambda d: d.update(operation="format"))),
        ("unknown_key", edit(lambda d: d.update(evil=True))),
        ("item_name_traversal", edit(lambda d: d["items"][0].update(name="../../victim"))),
        ("item_name_absolute", edit(lambda d: d["items"][0].update(name="/etc/passwd"))),
        ("item_kind_wrong", edit(lambda d: d["items"][0].update(kind="symlink"))),
        ("item_size_beyond_the_limit", edit(lambda d: d["items"][0].update(size=10 ** 12))),
        ("item_size_is_text", edit(lambda d: d["items"][0].update(size="12"))),
        ("item_mode_out_of_range", edit(lambda d: d["items"][0].update(mode="9999"))),
        ("item_sha256_not_hex", edit(lambda d: d["items"][0].update(sha256="nothex"))),
        ("duplicate_items", edit(lambda d: d["items"].append(dict(d["items"][0])))),
        ("items_is_a_string", edit(lambda d: d.update(items="manifest.json"))),
        ("flag_is_text", edit(lambda d: d.update(skill_owned_before="yes"))),
        ("larger_than_one_mib", edit(lambda d: d.update(padding="x" * (1024 * 1024)))),
        ("empty", b""),
        ("not_json", b"{\"txn\": "),
        ("deeply_nested", b"[" * 5000 + b"]" * 5000),
    ]


def snapshot_without_lock(ws, base=None):
    """ws.snapshot without the lock file: taking the lock rewrites its diagnostic content, which is not a change of the installation."""
    result = ws.snapshot(base or ws.top)
    result.pop(os.path.join(ws.root, "lock"), None)
    return result


# ---- audit events (S3, S8) -------------------------------------------------------------------------------------------------

import sys  # noqa: E402

PATH_EVENTS = {"open": (0,), "os.listdir": (0,), "os.scandir": (0,), "os.mkdir": (0,), "os.rmdir": (0,), "os.remove": (0,), "os.rename": (0, 1),
               "os.chmod": (0,), "os.chown": (0,), "os.truncate": (0,), "os.symlink": (1,), "os.link": (0, 1), "os.utime": (0,)}
LIST_EVENTS = ("os.listdir", "os.scandir")


class AuditRecorder:
    """sys.addaudithook cannot be removed: one hook is installed for the process and records only while a recorder is active."""

    _hook_installed = False
    _active = []

    def __init__(self):
        self.events = []

    @classmethod
    def _hook(cls, event, args):
        if cls._active and (event in PATH_EVENTS or event.startswith("socket.")):
            cls._active[-1].events.append((event, args))

    def __enter__(self):
        if not AuditRecorder._hook_installed:
            sys.addaudithook(AuditRecorder._hook)
            AuditRecorder._hook_installed = True
        AuditRecorder._active.append(self)
        return self

    def __exit__(self, *exc):
        AuditRecorder._active.remove(self)

    def paths(self):
        """(event, path) for every path argument of a recorded filesystem event."""
        found = []
        for event, args in self.events:
            for index in PATH_EVENTS.get(event, ()):
                if index < len(args) and isinstance(args[index], str):
                    found.append((event, args[index]))
        return found

    def socket_events(self):
        return [event for event, _ in self.events if event.startswith("socket.")]


def skill_dir_violations(paths, skill_dir):
    """Events that touch the skill dir beyond its `second-brain` child: any access to another path inside it, or a listing of it."""
    child = skill_dir.rstrip("/") + "/second-brain"
    found = []
    for event, path in paths:
        inside = path == skill_dir or path.startswith(skill_dir.rstrip("/") + "/")
        in_child = path == child or path.startswith(child + "/")
        if inside and (not in_child or (event in LIST_EVENTS and path == skill_dir)):
            found.append((event, path))
    return found


# ---- resource faults (S6) ----------------------------------------------------------------------------------------------------

import errno  # noqa: E402

from lifecycle.installer_fakes import RecordingFileSystem  # noqa: E402


class FaultingFileSystem(RecordingFileSystem):
    """The recording filesystem plus rules: raise `error` when `method` is called with a path that `predicate` accepts."""

    def __init__(self):
        super().__init__()
        self.rules = []
        self.hits = []

    def fail_when(self, method, predicate, error=None, times=1):
        self.rules.append({"method": method, "predicate": predicate, "error": error or OSError(errno.ENOSPC, "No space left on device"), "left": times})

    def __getattr__(self, name):
        inner = super().__getattr__(name)

        def call(*args, **kwargs):
            for rule in self.rules:
                if rule["method"] == name and rule["left"] > 0 and args and isinstance(args[0], str) and rule["predicate"](args[0]):
                    rule["left"] -= 1
                    self.hits.append((name, args[0]))
                    raise rule["error"]
            return inner(*args, **kwargs)
        return call


def path_has(*parts):
    """predicate: the path contains every fragment."""
    return lambda path: all(part in path for part in parts)
