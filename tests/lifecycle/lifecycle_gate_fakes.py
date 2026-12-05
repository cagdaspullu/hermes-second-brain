"""A scripted stand-in for the installer and the installed CLI, for the scenario tests of scripts/lifecycle_gate.py.

It keeps its state only in files of the harness's temp world (manifest.json, versions/, journal.json, the bin file, the
skill file), so a Stash restore rewinds it exactly like the real installer. It answers just what the checks verify; no
venv, pip or installer is started. Each test starts from a baseline that the real check bodies accept and then breaks
one answer, so a failure is caused by that one answer and by nothing else.
"""

import hashlib
import json
import re
import shutil
from pathlib import Path

from lifecycle.lifecycle_gate_support import GOOD_ENVIRONMENT, FakeRun, lg, new_dir
from lifecycle.test_lifecycle_gate_checks import FIXTURE, make_bundle, make_context

COMMANDS = ("install", "status", "rollback", "uninstall", "recover")
OLD_VERSION, NEW_VERSION = "0.1.0", "0.1.1"
FORGED_WHEEL = f"hermes_second_brain-{NEW_VERSION}-py3-none-any.whl"


def reply(code=0, result=None, error_code=None, **extra):
    document = {"schema_version": 1, "result": result, "error": None if error_code is None else {"code": error_code, "message": "m"},
                "actions": [], "preserved": [], "warnings": [], "entry_path": None, **extra}
    return code, json.dumps(document), ""


def option(argv, name):
    return argv[argv.index(name) + 1] if name in argv else None


def result_of(answer):
    return json.loads(answer[1])["result"]


class Layout:
    """Where the harness puts things inside one world (the same names as lg.World)."""

    def __init__(self, top):
        self.top = Path(top)
        self.config_dir = self.top / "xdg" / "config" / "second-brain"
        self.state_dir = self.top / "xdg" / "state" / "second-brain"
        self.notes = self.top / "notes"
        self.lookalike = self.top / "hermes-lookalike"
        self.skill_dir = self.lookalike / "skills"
        self.bin_file = self.top / "bin" / "second-brain"


class _Run(FakeRun):
    """Remembers which world a command runs in (every harness command runs with the world's cwd directory)."""

    def __init__(self, owner):
        super().__init__(owner.answer)
        self.owner = owner

    def __call__(self, argv, *, cwd, env, timeout):
        self.owner.layout = Layout(Path(cwd).parent)
        return super().__call__(argv, cwd=cwd, env=env, timeout=timeout)


class FakeInstaller:
    """The installer and the installed CLI as one scripted answer function; `hooks` replace single answers, `flags` mark phases."""

    def __init__(self, testcase, environment=GOOD_ENVIRONMENT):
        self.hooks, self.flags = {}, {}
        self.run = _Run(self)
        base = new_dir(testcase)
        context = make_context(testcase, environment=environment, run=self.run, bundle=make_bundle(base / "bundle"))
        forged = base / "forged" / FORGED_WHEEL
        forged.parent.mkdir()
        forged.write_bytes(b"forged-wheel-bytes")
        context.cache["forged"] = (forged, NEW_VERSION)
        self.context = context
        self.session = lg.Session(context, lg.World(context.work_dir / "w", FIXTURE))
        self.world = self.session.world
        self.layout = Layout(self.world.top)
        self.prefix = self.world.prefix
        self.queries = {tuple(query["query"]): query for query in lg.load_golden_queries(FIXTURE)}

    # --- dispatch ---------------------------------------------------------------------------------------------

    def answer(self, argv):
        if Path(argv[0]).name == "second-brain":
            key, handler = f"installed:{argv[1]}", self.installed
        else:
            key, handler = f"installer:{self.command(argv)}", self.installer
        hook = self.hooks.get(key)
        replaced = hook(argv) if hook else None
        answer = replaced if replaced is not None else handler(argv)
        if key.startswith("installer:"):
            self.mark(key, answer)
        return answer

    def mark(self, key, answer):
        """flags["install:upgraded"], flags["recover:recovered"], ...: which installer results have been answered so far."""
        try:
            self.flags[f"{key.split(':')[1]}:{json.loads(answer[1])['result']}"] = True
        except (ValueError, KeyError, TypeError):
            pass

    @staticmethod
    def command(argv):
        return next(word for word in argv[2:] if word in COMMANDS)

    # --- the installed CLI ------------------------------------------------------------------------------------

    def installed(self, argv):
        sub = argv[1]
        if sub == "--version":
            return 0, f"second-brain {self.manifest()['version_id'].split('-')[0]}\n", ""
        if sub == "doctor":
            return 0, json.dumps({"ok": True}), ""
        if sub == "index":
            (self.layout.state_dir / "index").mkdir(exist_ok=True)
            return 0, json.dumps({"ok": True, "notes": 12}), ""
        return 0, json.dumps({"results": self.hits(argv[argv.index("--") + 1:])}), ""

    def hits(self, words):
        query = self.queries[tuple(words)]
        if not query["expected_paths"]:
            return []
        top = query["expected_top"]
        raw = (self.layout.notes / top["source_path"]).read_bytes()
        return [{"source_path": top["source_path"], "line_start": top["line_start"], "line_end": top["line_end"],
                 "source_sha256": hashlib.sha256(raw).hexdigest(), "excerpt": query["excerpt_contains"]}]

    # --- the installer ----------------------------------------------------------------------------------------

    def manifest(self, prefix=None):
        return json.loads(((prefix or self.prefix) / "manifest.json").read_text(encoding="utf-8"))

    def write_manifest(self, version_id, previous_id, prefix=None, **extra):
        prefix = prefix or self.prefix
        current = self.manifest(prefix) if (prefix / "manifest.json").is_file() else {}
        document = {"version_id": version_id, "previous_id": previous_id, "skill_sha256": current.get("skill_sha256"), **extra}
        (prefix / "manifest.json").write_text(json.dumps(document), encoding="utf-8")

    def has_manifest(self, prefix=None):
        return ((prefix or self.prefix) / "manifest.json").is_file()

    def installer(self, argv):
        return getattr(self, f"do_{self.command(argv)}")(argv)

    def prefix_of(self, argv):
        self.prefix = Path(option(argv, "--prefix"))
        return self.prefix

    def refusal(self, prefix):
        owned = self.has_manifest(prefix)
        if prefix == self.layout.config_dir:
            return "root_overlaps_user_data"
        if prefix.exists() and any(prefix.iterdir()) and not owned:
            return "root_not_dedicated"
        if self.layout.bin_file.exists() and not owned:
            return "bin_target_foreign"
        if (self.layout.skill_dir / "second-brain" / "SKILL.md").exists() and not owned:
            return "skill_target_foreign"
        return None

    def do_install(self, argv):
        prefix = self.prefix_of(argv)
        point = option(argv, "--crash-at")
        if point in lg.DEBRIS_POINTS or point in ("after_journal", "after_current"):
            return self.crash(point)
        refused = self.refusal(prefix)
        if refused:
            return reply(3, "refused", error_code=refused)
        if "--dry-run" in argv:
            return reply(0, "dry_run", dry_run=True)
        version = re.match(r"hermes_second_brain-([^-]+)-", Path(option(argv, "--wheel")).name).group(1)
        current = self.manifest(prefix) if self.has_manifest(prefix) else None
        entry = str(self.layout.bin_file)
        if current and current["version_id"].split("-")[0] == version:
            return reply(0, "unchanged", entry_path=entry)
        self.clear_debris(prefix)
        new_id = f"{version}-{'a' if version == OLD_VERSION else 'b'}" + "0" * 11
        (prefix / "versions" / new_id).mkdir(parents=True)
        (prefix / "versions" / new_id / "marker").write_text(version, encoding="utf-8")
        skill_bytes = Path(option(argv, "--skill-source")).read_bytes()
        self.write_manifest(new_id, current["version_id"] if current else None, prefix, skill_sha256=hashlib.sha256(skill_bytes).hexdigest())
        skill = self.layout.skill_dir / "second-brain" / "SKILL.md"
        skill.parent.mkdir(exist_ok=True)
        skill.write_bytes(skill_bytes)
        self.layout.bin_file.write_text("link", encoding="utf-8")
        warnings = [{"code": "skill_installed_not_proof_of_host_loading"}]
        if point:
            return self.crash(point)
        return reply(0, "upgraded" if current else "installed", entry_path=entry, warnings=warnings)

    def crash(self, point):
        """A kill: debris points leave a staging directory and no journal, the others leave a journal.json."""
        self.prefix.mkdir(parents=True, exist_ok=True)
        if point in lg.DEBRIS_POINTS:
            (self.prefix / "tmp" / "20261126T000000Z-aaaaaaaa").mkdir(parents=True)
        else:
            (self.prefix / "journal.json").write_text("{}", encoding="utf-8")
        return lg.KILL_EXIT, "", ""

    def clear_debris(self, prefix):
        for entry in (prefix / "tmp").glob("*"):
            entry.rmdir()

    def do_status(self, argv):
        if (self.prefix_of(argv) / "journal.json").exists():
            return reply(5, "failed", error_code="journal_present")
        return reply(0, "unchanged")

    def do_recover(self, argv):
        journal = self.prefix_of(argv) / "journal.json"
        if not journal.exists():
            return reply(0, "unchanged")
        journal.unlink()
        return reply(0, "recovered")

    def do_rollback(self, argv):
        prefix = self.prefix_of(argv)
        if not self.has_manifest(prefix) or self.manifest(prefix)["previous_id"] is None:
            return reply(3, "refused", error_code="no_rollback_target")
        if "--dry-run" in argv:
            return reply(0, "dry_run", dry_run=True)
        manifest = self.manifest(prefix)
        shutil.rmtree(prefix / "versions" / manifest["version_id"])
        self.write_manifest(manifest["previous_id"], None, prefix)
        return reply(0, "rolled_back")

    def do_uninstall(self, argv):
        prefix = self.prefix_of(argv)
        if "--dry-run" in argv:
            return reply(0, "dry_run", dry_run=True)
        if not self.has_manifest(prefix):
            return reply(0, "unchanged")
        sha = self.manifest(prefix)["skill_sha256"]
        shutil.rmtree(prefix / "versions")
        (prefix / "manifest.json").unlink()
        self.layout.bin_file.unlink()
        skill = self.layout.skill_dir / "second-brain" / "SKILL.md"
        if hashlib.sha256(skill.read_bytes()).hexdigest() == sha:
            skill.unlink()
            skill.parent.rmdir()
        preserved = [{"path": str(entry)} for entry in sorted(prefix.iterdir())]
        if skill.exists():
            preserved.append({"path": str(skill)})
        if not preserved:
            prefix.rmdir()
        return reply(0, "uninstalled", preserved=preserved)
