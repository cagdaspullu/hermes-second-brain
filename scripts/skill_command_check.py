#!/usr/bin/env python3
"""Evidence harness for `second-brain install-skill` (WV2-8, contract section 8). Standard library only.

An outer-layer tool: it is not part of the wheel, the sdist or the bundle, and it does not import any other tool or the package.
It runs `install-skill` scenarios against an installed `second-brain` executable in a temporary world:

    python3 -B scripts/skill_command_check.py (--cli PATH | --pyz PATH --python PY) --bundle DIR [--json-out FILE] [--label TEXT]

`--cli` is for pip, uv and pipx style installs. `--pyz --python` is Path A: it runs the installer into the temporary default install
root with `--skill-source` and `--skill-dir`, then runs the scenarios against the CLI that the installer installed. Every child
runs without a shell, with an allow-listed environment (HOME and the XDG variables inside the temporary tree, SECOND_BRAIN_CONFIG
set only for the one scenario that needs it) and with a timeout. The bundle is read for SKILL.md, SHA256SUMS and the wheel
name and is never written, and neither are `--cli` or the repository. The report holds no absolute path, user name or host name.

Exit: 0 PASS, 1 FAIL, 3 INCOMPLETE (a scenario was not run, or Path A had no usable interpreter), 2 refused.
Not a release, not a support claim: `support_claim` is the constant `none`.
"""

import argparse
import collections
import hashlib
import json
import os
import platform
import re
import shutil
import signal
import stat
import subprocess
import sys
import tempfile

SCHEMA = "sb-skill-command-check/1"
EXIT_PASS, EXIT_FAIL, EXIT_REFUSED, EXIT_INCOMPLETE = 0, 1, 2, 3
CLI_TIMEOUT_SECONDS = 60
INSTALLER_TIMEOUT_SECONDS = 900
PROBE_TIMEOUT_SECONDS = 60
INLINE_FLAG = "-" + "c"
PROBE_PROGRAM = "import platform, sys; print(platform.python_implementation(), *sys.version_info[:3])"
MINIMUM_PATH_A_VERSION = (3, 12)
WARNING_CODE = "skill_installed_not_proof_of_host_loading"
SKILL_FOLDER = "second-brain"
SKILL_FILE = "SKILL.md"
OLD_TIME_NS = 1_000_000_000 * 1_000_000_000
STATUSES = ("pass", "fail", "not_run")
CLI_SCENARIOS = tuple("S%02d" % number for number in range(1, 11))
PATH_A_SCENARIOS = tuple("A%02d" % number for number in range(1, 6))
REPORT_KEYS = ("schema", "mode", "label", "bundle_version", "bundle_files", "cli_version", "interpreter", "platform", "scenarios",
               "verdict", "verdict_reasons", "limits", "support_claim")
LIMITS = (
    "a read of the skill directory that leaves no trace is not observable here; the audit-hook unit tests cover reads",
    "installing the skill file does not prove that a host loaded it: host skill loading is not tested",
    "one run is evidence for one interpreter, system and machine only; it is not a support claim",
    "in --cli mode the interpreter behind the CLI is not probed; the receipt records it from the installation",
)
DETAIL_LIMIT = 400
MAX_SKILL_BYTES = 1024 * 1024
MAX_CHECKSUMS_BYTES = 64 * 1024
NAME_PATTERN = re.compile(r"[A-Za-z0-9._+-]{1,100}")
LABEL_PATTERN = re.compile(r"[A-Za-z0-9 ._:+=,-]{1,80}")
WHEEL_PATTERN = re.compile(r"hermes_second_brain-([0-9A-Za-z.+!]{1,40})-py3-none-any\.whl")
SUMS_PATTERN = re.compile(r"([0-9a-f]{64}) [ *](.+)")
VERSION_LINE_PATTERN = re.compile(r"[A-Za-z0-9 ._+-]{1,60}")
PATH_LEAK_PATTERN = re.compile(r"""(^|[\s"'(=:,])/[A-Za-z0-9_.~-]""")

Completed = collections.namedtuple("Completed", "returncode stdout stderr timed_out start_error", defaults=(False, False))
Settings = collections.namedtuple("Settings", "mode cli pyz python bundle json_out label show_help")


class Refused(Exception):
    """The invocation or the environment is unusable: nothing was run, exit 2."""


def run_child(argv, env, cwd, timeout):
    """Run one child without a shell, with exactly `env`, in its own process group, and never wait longer than `timeout`."""
    try:
        process = subprocess.Popen(list(argv), env=dict(env), cwd=cwd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                   stderr=subprocess.PIPE, start_new_session=True)
    except (OSError, ValueError):
        return Completed(None, "", "", False, True)
    try:
        out, err = process.communicate(timeout=timeout)
    except subprocess.TimeoutExpired:
        _kill_group(process)
        process.communicate(timeout=PROBE_TIMEOUT_SECONDS)
        return Completed(None, "", "", True, False)
    return Completed(process.returncode, out.decode("utf-8", errors="replace"), err.decode("utf-8", errors="replace"), False, False)


def _kill_group(process):
    try:
        os.killpg(process.pid, signal.SIGKILL)
    except OSError:
        process.kill()


def sha256_of(path):
    digest = hashlib.sha256()
    with open(path, "rb") as stream:
        for block in iter(lambda: stream.read(65536), b""):
            digest.update(block)
    return digest.hexdigest()


# ---------------------------------------------------------------- arguments and bundle

class _Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Refused("usage: " + message)


def build_parser():
    parser = _Parser(prog="skill_command_check.py", add_help=False, description=(
        "Run the install-skill scenarios against an installed second-brain executable in a temporary world and print a verdict. "
        "Writes nothing outside its own temporary tree and the optional --json-out file."))
    parser.add_argument("-h", "--help", dest="show_help", action="store_true", help="show this help")
    parser.add_argument("--cli", metavar="PATH", help="an installed second-brain executable (pip, uv, pipx style installs)")
    parser.add_argument("--pyz", metavar="PATH", help="second-brain-installer.pyz (Path A); needs --python")
    parser.add_argument("--python", metavar="PY", help="CPython 3.12 or newer that runs the installer (an absolute path)")
    parser.add_argument("--bundle", metavar="DIR", help="the release bundle directory (read only: SKILL.md, SHA256SUMS, the wheel name)")
    parser.add_argument("--json-out", metavar="FILE", help="write the JSON report here (a new file outside the bundle and the repository)")
    parser.add_argument("--label", metavar="TEXT", default="unlabelled", help="names the run in the report (letters, digits and . _ : + = , - and space)")
    return parser


def parse_arguments(argv):
    args = build_parser().parse_args(list(argv))
    if args.show_help:
        return Settings(None, None, None, None, None, None, "unlabelled", True)
    if bool(args.cli) == bool(args.pyz):
        raise Refused("give exactly one of --cli and --pyz")
    if bool(args.pyz) != bool(args.python):
        raise Refused("--pyz and --python go together")
    if not args.bundle:
        raise Refused("--bundle is required")
    if not LABEL_PATTERN.fullmatch(args.label):
        raise Refused("the label must be 1 to 80 characters from letters, digits, space and . _ : + = , -")
    cli = _executable(args.cli, "--cli") if args.cli else None
    pyz = _regular(args.pyz, "--pyz") if args.pyz else None
    python = _executable(args.python, "--python") if args.python else None
    bundle = os.path.abspath(args.bundle)
    json_out = _report_target(args.json_out, bundle, cli) if args.json_out else None
    return Settings("cli" if cli else "pyz", cli, pyz, python, bundle, json_out, args.label, False)


def _regular(path, option):
    full = os.path.abspath(path)
    if not os.path.isfile(full):
        raise Refused("%s is not a file" % option)
    return full


def _executable(path, option):
    full = _regular(path, option)
    if not os.access(full, os.X_OK):
        raise Refused("%s is not an executable file" % option)
    return full


def _inside(path, directory):
    path, directory = os.path.realpath(path), os.path.realpath(directory)
    return path == directory or path.startswith(directory + os.sep)


def repository_root():
    return os.path.dirname(os.path.dirname(os.path.realpath(__file__)))


def _report_target(path, bundle, cli):
    full = os.path.abspath(path)
    parent = os.path.dirname(full)
    if not os.path.isdir(parent):
        raise Refused("--json-out: the directory of the report does not exist")
    if os.path.lexists(full):
        raise Refused("--json-out: the file exists already; a report is never overwritten")
    if _inside(full, bundle) or _inside(full, repository_root()):
        raise Refused("--json-out must be outside the bundle and the repository")
    if cli and os.path.realpath(full) == os.path.realpath(cli):
        raise Refused("--json-out must not be the CLI")
    return full


Bundle = collections.namedtuple("Bundle", "path files skill_bytes skill_sha256 wheel_name version")


def load_bundle(directory):
    """Read the bundle for comparison only. Refuses a bundle that is not what the harness can compare against."""
    if not os.path.isdir(directory):
        raise Refused("--bundle is not a directory")
    files = {}
    for name in sorted(os.listdir(directory)):
        full = os.path.join(directory, name)
        if not NAME_PATTERN.fullmatch(name):
            raise Refused("a bundle entry has a name the report cannot carry")
        if not stat.S_ISREG(os.lstat(full).st_mode):
            raise Refused("every bundle entry must be a regular file: %s" % name)
        files[name] = sha256_of(full)
    for required in (SKILL_FILE, "SHA256SUMS"):
        if required not in files:
            raise Refused("the bundle has no %s" % required)
    wheels = [name for name in files if WHEEL_PATTERN.fullmatch(name)]
    if len(wheels) != 1:
        raise Refused("the bundle must hold exactly one hermes_second_brain wheel")
    skill_bytes = _read_limited(os.path.join(directory, SKILL_FILE), MAX_SKILL_BYTES, SKILL_FILE)
    sums = _read_limited(os.path.join(directory, "SHA256SUMS"), MAX_CHECKSUMS_BYTES, "SHA256SUMS").decode("utf-8", errors="replace")
    _compare_with_checksums(files, sums)
    return Bundle(directory, files, skill_bytes, files[SKILL_FILE], wheels[0], WHEEL_PATTERN.fullmatch(wheels[0]).group(1))


def _read_limited(path, limit, name):
    if os.path.getsize(path) > limit:
        raise Refused("%s is larger than %d bytes" % (name, limit))
    with open(path, "rb") as stream:
        return stream.read()


def _compare_with_checksums(files, text):
    listed = {}
    for line in text.splitlines():
        if not line.strip():
            continue
        match = SUMS_PATTERN.fullmatch(line)
        if not match:
            raise Refused("SHA256SUMS has a line that is not '<sha256>  <name>'")
        listed[match.group(2)] = match.group(1)
    if SKILL_FILE not in listed:
        raise Refused("SHA256SUMS has no line for %s" % SKILL_FILE)
    for name, digest in listed.items():
        if name not in files:
            raise Refused("SHA256SUMS lists a file the bundle does not hold: %s" % name)
        if files[name] != digest:
            raise Refused("a bundle file differs from its SHA256SUMS line: %s" % name)


# ---------------------------------------------------------------- the temporary world

class World:
    """A private temporary tree: HOME, the XDG directories and TMPDIR live inside it, and so does every scenario directory."""

    SUBDIRECTORIES = ("home", "config", "data", "state", "tmp")

    def __init__(self, root):
        self.root = root
        self.home, self.config, self.data, self.state, self.tmp = (os.path.join(root, name) for name in self.SUBDIRECTORIES)

    @classmethod
    def create(cls):
        root = os.path.realpath(tempfile.mkdtemp(prefix="skill-command-check-"))
        os.chmod(root, 0o700)
        world = cls(root)
        for name in cls.SUBDIRECTORIES:
            os.mkdir(os.path.join(root, name), 0o755)
        os.makedirs(os.path.join(world.home, ".local", "bin"), mode=0o755)
        return world

    def path(self, *parts):
        return os.path.join(self.root, *parts)

    def label(self, path):
        if path == self.root:
            return "<world>"
        if path.startswith(self.root + os.sep):
            return "<world>/" + os.path.relpath(path, self.root).replace(os.sep, "/")
        return "<outside>"

    def env(self, python_dir, extra=None):
        directories = [python_dir] + [item for item in ("/usr/bin", "/bin") if item != python_dir]
        env = {"PATH": ":".join(directories), "HOME": self.home, "XDG_CONFIG_HOME": self.config, "XDG_DATA_HOME": self.data,
               "XDG_STATE_HOME": self.state, "TMPDIR": self.tmp, "PYTHONDONTWRITEBYTECODE": "1", "LC_ALL": "C.UTF-8"}
        env.update(extra or {})
        return env

    def cleanup(self):
        if not os.path.isdir(self.root):
            return
        for directory, names, _ in os.walk(self.root):
            for name in names:
                full = os.path.join(directory, name)
                if not os.path.islink(full):
                    os.chmod(full, 0o755)
        os.chmod(self.root, 0o755)
        shutil.rmtree(self.root, ignore_errors=True)


def snapshot(root):
    """{relative path: (kind, mode, size, mtime_ns, sha256 or link target)} for the whole tree under `root`, links not followed."""
    entries = {}

    def record(path, relative):
        info = os.lstat(path)
        kind, detail = "other", ""
        if stat.S_ISDIR(info.st_mode):
            kind = "dir"
        elif stat.S_ISLNK(info.st_mode):
            kind, detail = "link", os.readlink(path)
        elif stat.S_ISREG(info.st_mode):
            kind = "file"
            try:
                detail = sha256_of(path)
            except OSError:
                detail = "unreadable"
        entries[relative] = (kind, stat.S_IMODE(info.st_mode), info.st_size if kind == "file" else 0, info.st_mtime_ns, detail)

    record(root, ".")
    for directory, names, files in os.walk(root, followlinks=False):
        for name in sorted(names + files):
            full = os.path.join(directory, name)
            record(full, os.path.relpath(full, root).replace(os.sep, "/"))
    return entries


def diff_snapshots(before, after):
    """Human-readable differences between two snapshots (relative paths only); an empty list means equal."""
    found = ["added: " + name for name in sorted(set(after) - set(before))]
    found += ["removed: " + name for name in sorted(set(before) - set(after))]
    for name in sorted(set(before) & set(after)):
        if before[name] != after[name]:
            kinds = ("type", "mode", "size", "mtime", "content")
            what = [kinds[index] for index in range(5) if before[name][index] != after[name][index]]
            found.append("changed: %s (%s)" % (name, "/".join(what)))
    return found


# ---------------------------------------------------------------- observations and verdict

def scenario(ident, title, status, detail):
    return {"id": ident, "title": title, "status": status, "detail": _bounded(detail)}


def not_run(ident, title, reason):
    return scenario(ident, title, "not_run", reason)


def _bounded(text):
    text = " ".join(str(text).split())
    return text if len(text) <= DETAIL_LIMIT else text[:DETAIL_LIMIT - 3] + "..."


class Observations:
    """What one scenario saw. A scenario passes only when it made at least one observation and every one held."""

    def __init__(self):
        self.held, self.broken = [], []

    def expect(self, condition, description):
        (self.held if condition else self.broken).append(description)
        return bool(condition)


    def result(self, ident, title):
        if self.broken:
            more = " (+%d more)" % (len(self.broken) - 3) if len(self.broken) > 3 else ""
            return scenario(ident, title, "fail", "FAILED: " + "; ".join(self.broken[:3]) + more)
        if not self.held:
            return scenario(ident, title, "fail", "no observation was made")
        return scenario(ident, title, "pass", "; ".join(self.held))


def compute_verdict(mode, scenarios):
    """(verdict, reasons). PASS only when exactly the expected scenarios exist and every one passed."""
    expected = list(CLI_SCENARIOS) + (list(PATH_A_SCENARIOS) if mode == "pyz" else [])
    identifiers = [item["id"] for item in scenarios]
    problems = []
    if sorted(identifiers) != sorted(expected):
        problems.append("harness: the scenario list is not the expected one for mode %s" % mode)
    for item in scenarios:
        if item["status"] not in STATUSES:
            problems.append("harness: %s has an unknown status" % item["id"])
    reasons = ["%s: %s - %s" % (item["id"], item["status"], item["detail"]) for item in scenarios if item["status"] != "pass"]
    if problems or any(item["status"] == "fail" for item in scenarios):
        return "FAIL", problems + reasons
    if reasons:
        return "INCOMPLETE", reasons
    return "PASS", []


def permission_bits_enforced(read_only_directory):
    """True when this process cannot create a file in the (read-only) directory; False for root or a DAC override."""
    probe = os.path.join(read_only_directory, ".sb-probe")
    try:
        descriptor = os.open(probe, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    except OSError:
        return True
    os.close(descriptor)
    os.unlink(probe)
    return False


# ---------------------------------------------------------------- scenarios

def parse_json(text):
    try:
        return json.loads(text)
    except ValueError:
        return None


def document(done):
    value = parse_json(done.stdout)
    return value if isinstance(value, dict) else {}


def error_code(done):
    error = document(done).get("error")
    return error.get("code") if isinstance(error, dict) else None


def has_warning(doc):
    warnings = doc.get("warnings")
    return isinstance(warnings, list) and any(isinstance(item, dict) and item.get("code") == WARNING_CODE for item in warnings)


def read_file(path):
    with open(path, "rb") as stream:
        return stream.read()


def listing(directory):
    return sorted(os.listdir(directory))


def age(path):
    """Give a file an old mtime, so that a rewrite is visible even within one clock tick."""
    os.utime(path, ns=(OLD_TIME_NS, OLD_TIME_NS), follow_symlinks=False)


def safe_token(value):
    """A value from child output that is safe to put in the report (a short identifier), else a placeholder."""
    return value if isinstance(value, str) and re.fullmatch(r"[A-Za-z0-9_.-]{1,40}", value) else "<other>"


class Checker:
    """Runs the scenarios against one `second-brain` executable inside one temporary world."""

    def __init__(self, bundle, world, runner, python_dir, cli):
        self.bundle, self.world, self.runner, self.python_dir, self.cli = bundle, world, runner, python_dir, cli
        self.skill = bundle.skill_bytes
        self.cli_version = None
        self.d1 = world.path("D1")
        self.d1_text = world.path("D1t")

    # -- plumbing
    def call(self, arguments, extra_env=None, cwd=None):
        return self.runner([self.cli] + list(arguments), self.world.env(self.python_dir, extra_env), cwd or self.world.root, CLI_TIMEOUT_SECONDS)

    def install_skill(self, directory, *flags, extra_env=None, cwd=None):
        return self.call(["install-skill", "--skill-dir", directory] + list(flags), extra_env, cwd)

    def target(self, directory):
        return os.path.join(directory, SKILL_FOLDER, SKILL_FILE)

    @staticmethod
    def unfinished(done):
        if done.timed_out:
            return ["timed out"]
        return ["could not be started"] if done.start_error else []

    def success_problems(self, done, action, directory=None):
        """What is wrong with a JSON success answer of install-skill (empty when it is right)."""
        problems = self.unfinished(done)
        if problems:
            return problems
        doc = document(done)
        if done.returncode != 0:
            problems.append("exit %s, not 0" % done.returncode)
        if doc.get("ok") is not True:
            problems.append("ok is not true")
        if doc.get("action") != action:
            problems.append("action is %s, not %s" % (safe_token(doc.get("action")), action))
        if doc.get("sha256") != self.bundle.skill_sha256:
            problems.append("sha256 is not the one of SKILL.md")
        if not has_warning(doc):
            problems.append("warning %s is missing" % WARNING_CODE)
        if directory is not None and doc.get("skill_file") != self.target(directory):
            problems.append("skill_file is not DIR/second-brain/SKILL.md")
        return problems

    @staticmethod
    def refusal_problems(done, code, exit_code):
        problems = Checker.unfinished(done)
        if problems:
            return problems
        if done.returncode != exit_code:
            problems.append("exit %s, not %d" % (done.returncode, exit_code))
        if error_code(done) != code:
            problems.append("error code is %s, not %s" % (safe_token(error_code(done)), code))
        return problems

    @staticmethod
    def text_problems(done, action, target, sha256):
        """What is wrong with a text-mode success answer: three lines, the third being the warning."""
        problems = Checker.unfinished(done)
        if problems:
            return problems
        lines = done.stdout.splitlines()
        if done.returncode != 0:
            problems.append("exit %s, not 0" % done.returncode)
        if len(lines) < 3 or lines[0] != "install-skill: %s %s" % (action, target):
            problems.append("line 1 is not 'install-skill: %s <file>'" % action)
        if len(lines) < 3 or lines[1] != "sha256: " + sha256:
            problems.append("line 2 is not the sha256")
        if len(lines) < 3 or not lines[2].startswith("warning: %s:" % WARNING_CODE):
            problems.append("the warning line is missing")
        return problems

    @staticmethod
    def conclude(observed, name, problems, held):
        return observed.expect(not problems, held if not problems else "%s: %s" % (name, ", ".join(problems)))

    # -- S01
    def s01_version(self):
        observed = Observations()
        done = self.call(["--version"])
        problems = self.unfinished(done)
        if not problems:
            expected = "second-brain " + self.bundle.version
            line = done.stdout.strip()
            if done.returncode != 0:
                problems.append("exit %s, not 0" % done.returncode)
            if line != expected:
                problems.append("prints something else than '%s'" % expected)
            self.cli_version = line if VERSION_LINE_PATTERN.fullmatch(line) else "<unexpected output>"
        self.conclude(observed, "--version", problems, "exit 0 and prints 'second-brain %s'" % self.bundle.version)
        return observed.result("S01", TITLES["S01"])

    # -- S02
    def s02_dry_run(self):
        observed = Observations()
        os.mkdir(self.d1, 0o755)
        before = snapshot(self.world.root)
        done = self.install_skill(self.d1, "--dry-run", "--json")
        problems = self.success_problems(done, "would_install", self.d1)
        if not self.unfinished(done):
            if document(done).get("dry_run") is not True:
                problems.append("dry_run is not true")
            if listing(self.d1):
                problems.append("<world>/D1 is not empty")
            problems += ["the dry run changed the world (%s)" % change for change in diff_snapshots(before, snapshot(self.world.root))[:2]]
        self.conclude(observed, "dry run", problems, "exit 0, would_install, warning present, <world>/D1 still empty, whole world unchanged")
        return observed.result("S02", TITLES["S02"])

    # -- S03
    def s03_install(self):
        observed = Observations()
        done = self.install_skill(self.d1, "--json")
        problems = self.success_problems(done, "installed", self.d1)
        if not self.unfinished(done):
            if document(done).get("created_dir") is not True:
                problems.append("created_dir is not true")
            problems += self.exact_install_problems(self.d1, "<world>/D1")
        self.conclude(observed, "JSON install", problems, "exit 0, installed, created_dir, warning present, <world>/D1 holds exactly second-brain/SKILL.md "
                      "with the bundle bytes, modes 0644 and 0755")
        os.mkdir(self.d1_text, 0o755)
        text = self.install_skill(self.d1_text)
        problems = self.text_problems(text, "installed", self.target(self.d1_text), self.bundle.skill_sha256)
        if not self.unfinished(text) and not (os.path.isfile(self.target(self.d1_text)) and read_file(self.target(self.d1_text)) == self.skill):
            problems.append("the file is not the bundle bytes")
        self.conclude(observed, "text-mode install", problems, "text mode: three lines with the warning on line 3, bundle bytes written")
        return observed.result("S03", TITLES["S03"])

    def exact_install_problems(self, directory, label):
        folder = os.path.join(directory, SKILL_FOLDER)
        if listing(directory) != [SKILL_FOLDER]:
            return ["%s does not hold exactly second-brain" % label]
        if not os.path.isdir(folder) or os.path.islink(folder):
            return ["second-brain is not a real directory"]
        problems = [] if listing(folder) == [SKILL_FILE] else ["second-brain does not hold exactly SKILL.md"]
        target = os.path.join(folder, SKILL_FILE)
        if not os.path.isfile(target) or os.path.islink(target):
            return problems + ["SKILL.md is not a regular file"]
        if read_file(target) != self.skill:
            problems.append("SKILL.md differs from the bundle bytes")
        if stat.S_IMODE(os.lstat(target).st_mode) != 0o644:
            problems.append("SKILL.md mode is not 0644")
        if stat.S_IMODE(os.lstat(folder).st_mode) != 0o755:
            problems.append("second-brain mode is not 0755")
        return problems

    # -- S04
    def s04_repeat(self):
        observed = Observations()
        target = self.target(self.d1)
        age(target)
        before = (read_file(target), os.lstat(target).st_mtime_ns)
        done = self.install_skill(self.d1, "--json")
        problems = self.success_problems(done, "unchanged", self.d1)
        if (read_file(target), os.lstat(target).st_mtime_ns) != before:
            problems.append("the file changed (bytes or mtime)")
        self.conclude(observed, "JSON repeat", problems, "exit 0, unchanged, warning present, file bytes and mtime unchanged")
        text_target = self.target(self.d1_text)
        age(text_target)
        text_before = (read_file(text_target), os.lstat(text_target).st_mtime_ns)
        text = self.install_skill(self.d1_text)
        problems = self.text_problems(text, "unchanged", text_target, self.bundle.skill_sha256)
        if (read_file(text_target), os.lstat(text_target).st_mtime_ns) != text_before:
            problems.append("the file changed (bytes or mtime)")
        self.conclude(observed, "text-mode repeat", problems, "text mode: unchanged with the warning on line 3, file unchanged")
        return observed.result("S04", TITLES["S04"])

    # -- S05
    def s05_modified(self):
        observed = Observations()
        target = self.target(self.d1)
        with open(target, "ab") as stream:
            stream.write(b"\n# modified by the harness\n")
        age(target)
        modified = (read_file(target), os.lstat(target).st_mtime_ns)
        done = self.install_skill(self.d1, "--json")
        problems = self.refusal_problems(done, "SKILL_TARGET_FOREIGN", 12)
        if not (os.path.isfile(target) and (read_file(target), os.lstat(target).st_mtime_ns) == modified):
            problems.append("the modified file changed")
        if listing(os.path.dirname(target)) != [SKILL_FILE]:
            problems.append("second-brain holds more than SKILL.md (a temp file?)")
        self.conclude(observed, "modified file", problems, "exit 12, SKILL_TARGET_FOREIGN, the modified file byte-equal with its mtime, no temp file left")
        return observed.result("S05", TITLES["S05"])

    # -- S06
    def s06_refusals(self):
        observed = Observations()
        base = self.world.path("S06")
        os.mkdir(base, 0o755)
        os.mkdir(os.path.join(base, "relative"), 0o755)
        os.mkdir(os.path.join(base, "real"), 0o755)
        os.symlink(os.path.join(base, "real"), os.path.join(base, "link"))
        with open(os.path.join(base, "afile"), "wb") as stream:
            stream.write(b"not a directory\n")
        protected = {"config dir": os.path.join(self.world.config, SKILL_FOLDER), "state dir": os.path.join(self.world.state, SKILL_FOLDER),
                     "default install root": os.path.join(self.world.data, SKILL_FOLDER)}
        for path in protected.values():
            os.makedirs(path, exist_ok=True)
        cases = [("relative path", "relative", base), ("missing dir", os.path.join(base, "missing"), None),
                 ("symlink to a real dir", os.path.join(base, "link"), None), ("regular file", os.path.join(base, "afile"), None)]
        cases += [(name, path, None) for name, path in protected.items()]
        for name, argument, cwd in cases:
            before = snapshot(self.world.root)
            done = self.install_skill(argument, "--json", cwd=cwd)
            problems = self.refusal_problems(done, "SKILL_DIR_INVALID", 11)
            problems += ["created or changed %s" % change for change in diff_snapshots(before, snapshot(self.world.root))[:2]]
            self.conclude(observed, name, problems, "%s: exit 11, SKILL_DIR_INVALID, nothing created" % name)
        return observed.result("S06", TITLES["S06"])

    # -- S07
    def s07_hermes_shaped(self):
        observed = Observations()
        shaped = self.world.path("D7")
        canaries = {"config.yaml": (b"model: canary\n", 0o644), ".env": (b"CANARY_KEY=not-a-secret\n", 0o600),
                    "auth.json": (b'{"canary": true}\n', 0o600), "skills/other/SKILL.md": (b"# another skill\n", 0o644),
                    ".hub/index.json": (b'{"canary": 1}\n', 0o644)}
        os.mkdir(shaped, 0o755)
        for relative, (data, mode) in canaries.items():
            path = os.path.join(shaped, *relative.split("/"))
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "wb") as stream:
                stream.write(data)
            os.chmod(path, mode)
        for directory, names, files in os.walk(shaped):
            for name in names + files:
                age(os.path.join(directory, name))
        before = snapshot(shaped)
        done = self.install_skill(shaped, "--json")
        problems = self.success_problems(done, "installed", shaped)
        after = snapshot(shaped)
        if sorted(set(after) - set(before)) != [SKILL_FOLDER, "%s/%s" % (SKILL_FOLDER, SKILL_FILE)]:
            problems.append("the added entries are not exactly second-brain/ and its SKILL.md")
        moved = [name for name in before if name != "." and before[name] != after.get(name)]
        if moved:
            problems.append("canaries changed (%s)" % ", ".join(moved[:3]))
        self.conclude(observed, "Hermes-shaped dir", problems, "exit 0, installed, only second-brain/ added, every canary byte, mode and mtime identical")
        return observed.result("S07", TITLES["S07"])

    # -- S08
    def s08_usage(self):
        observed = Observations()
        before = snapshot(self.world.root)
        for flags in ([], ["--json"]):
            done = self.call(["install-skill"] + flags)
            problems = self.unfinished(done)
            if not problems and done.returncode != 2:
                problems.append("exit %s, not 2" % done.returncode)
            if not problems and parse_json(done.stdout) is not None:
                problems.append("stdout holds JSON")
            self.conclude(observed, "without --skill-dir%s" % (" " + " ".join(flags) if flags else ""), problems,
                          "without --skill-dir%s: exit 2, no JSON on stdout" % (" " + " ".join(flags) if flags else ""))
        problems = ["the world changed (%s)" % change for change in diff_snapshots(before, snapshot(self.world.root))[:2]]
        self.conclude(observed, "usage error", problems, "the world is unchanged")
        return observed.result("S08", TITLES["S08"])

    # -- S09
    def s09_read_only(self):
        locked = self.world.path("D9")
        os.mkdir(locked, 0o755)
        os.chmod(locked, 0o555)
        try:
            if not permission_bits_enforced(locked):
                return not_run("S09", TITLES["S09"], "permission bits are not enforced for this process (running as root or holding a DAC override): "
                               "the read-only case cannot be observed")
            observed = Observations()
            before = snapshot(locked)
            done = self.install_skill(locked, "--json")
            problems = self.refusal_problems(done, "IO_ERROR", 8)
            problems += ["left behind: %s" % change for change in diff_snapshots(before, snapshot(locked))[:2]]
            self.conclude(observed, "read-only directory", problems, "exit 8, IO_ERROR, nothing left behind")
            return observed.result("S09", TITLES["S09"])
        finally:
            os.chmod(locked, 0o755)

    # -- S10
    def s10_no_config(self):
        observed = Observations()
        directory = self.world.path("D10")
        missing = self.world.path("no-such-config.toml")
        os.mkdir(directory, 0o755)
        observed.expect(not os.path.lexists(missing), "SECOND_BRAIN_CONFIG names a file that does not exist")
        done = self.install_skill(directory, "--json", extra_env={"SECOND_BRAIN_CONFIG": missing})
        problems = self.success_problems(done, "installed", directory)
        if not (os.path.isfile(self.target(directory)) and read_file(self.target(directory)) == self.skill):
            problems.append("SKILL.md is not the bundle bytes")
        self.conclude(observed, "install without a configuration file", problems, "install-skill still succeeds (exit 0, installed, bundle bytes)")
        return observed.result("S10", TITLES["S10"])

    def scenarios(self):
        steps = [("S01", self.s01_version), ("S02", self.s02_dry_run), ("S03", self.s03_install), ("S04", self.s04_repeat),
                 ("S05", self.s05_modified), ("S06", self.s06_refusals), ("S07", self.s07_hermes_shaped), ("S08", self.s08_usage),
                 ("S09", self.s09_read_only), ("S10", self.s10_no_config)]
        return [guarded(ident, TITLES[ident], step) for ident, step in steps]


def guarded(ident, title, step):
    """Run one scenario; an exception inside the harness is a FAIL of that scenario, never a pass and never a crash."""
    try:
        return step()
    except Exception as error:  # noqa: BLE001 - reported, not hidden
        return scenario(ident, title, "fail", "harness error: %s" % type(error).__name__)


# ---------------------------------------------------------------- Path A (the installer, then the installed CLI)

class PathAChecker(Checker):
    """Adds A01 to A05: the installer pyz installs into the temporary default root, the installed CLI is then the CLI under test."""

    def __init__(self, bundle, world, runner, python_dir, python, pyz):
        self.root = os.path.join(world.data, SKILL_FOLDER)
        super().__init__(bundle, world, runner, python_dir, os.path.join(self.root, "current", "venv", "bin", SKILL_FOLDER))
        self.python, self.pyz = python, pyz
        self.d2, self.d3 = world.path("D2"), world.path("D3")
        self.d3_state = None

    def installer(self, arguments):
        return self.runner([self.python, self.pyz] + list(arguments), self.world.env(self.python_dir), self.world.root, INSTALLER_TIMEOUT_SECONDS)

    def install_arguments(self, directory):
        return ["install", "--wheel", os.path.join(self.bundle.path, self.bundle.wheel_name), "--checksums", os.path.join(self.bundle.path, "SHA256SUMS"),
                "--skill-source", os.path.join(self.bundle.path, SKILL_FILE), "--skill-dir", directory, "--json"]

    def cli_usable(self):
        return os.path.isfile(self.cli) and os.access(self.cli, os.X_OK)

    def installer_problems(self, done, result):
        problems = self.unfinished(done)
        if problems:
            return problems
        if done.returncode != 0:
            problems.append("exit %s, not 0" % done.returncode)
        if document(done).get("result") != result:
            problems.append("result is %s, not %s" % (safe_token(document(done).get("result")), result))
        return problems

    def a01_installer_installs(self):
        observed = Observations()
        os.mkdir(self.d2, 0o755)
        done = self.installer(self.install_arguments(self.d2))
        problems = self.installer_problems(done, "installed")
        target = self.target(self.d2)
        if not (os.path.isfile(target) and read_file(target) == self.skill):
            problems.append("the file in <world>/D2 is not the bundle SKILL.md bytes")
        if not self.cli_usable():
            problems.append("the installed second-brain command does not exist")
        self.conclude(observed, "installer install", problems, "exit 0, installed, <world>/D2 holds the bundle bytes, the installed command exists")
        return observed.result("A01", TITLES["A01"])

    def a02_installed_cli_sees_the_installer_file(self):
        observed = Observations()
        target = self.target(self.d2)
        before = (read_file(target), os.lstat(target).st_mtime_ns) if os.path.isfile(target) else None
        done = self.install_skill(self.d2, "--json")
        problems = self.success_problems(done, "unchanged", self.d2)
        if before is None or (read_file(target), os.lstat(target).st_mtime_ns) != before:
            problems.append("the installer's file is missing or changed (bytes or mtime)")
        self.conclude(observed, "install-skill after the installer", problems, "exit 0, unchanged, warning present, the installer's file unchanged")
        return observed.result("A02", TITLES["A02"])

    def a03_installed_cli_refuses_its_own_home(self):
        observed = Observations()
        for name, path in (("install root", self.root), ("installed venv dir", os.path.join(self.root, "current", "venv"))):
            before = snapshot(self.world.root)
            done = self.install_skill(path, "--json")
            problems = self.refusal_problems(done, "SKILL_DIR_INVALID", 11)
            problems += ["created or changed %s" % change for change in diff_snapshots(before, snapshot(self.world.root))[:2]]
            self.conclude(observed, name, problems, "%s: exit 11, SKILL_DIR_INVALID, nothing created" % name)
        return observed.result("A03", TITLES["A03"])

    def a04_installer_refuses_a_foreign_file(self):
        observed = Observations()
        os.mkdir(self.d3, 0o755)
        mine = self.install_skill(self.d3, "--json")
        problems = self.success_problems(mine, "installed", self.d3)
        self.conclude(observed, "install-skill into <world>/D3", problems, "install-skill installs into <world>/D3")
        target = self.target(self.d3)
        if problems or not os.path.isfile(target):
            return observed.result("A04", TITLES["A04"])
        self.d3_state = (read_file(target), os.lstat(target).st_mtime_ns)
        theirs = self.installer(self.install_arguments(self.d3))
        problems = self.refusal_problems(theirs, "skill_target_foreign", 3)
        if not (os.path.isfile(target) and (read_file(target), os.lstat(target).st_mtime_ns) == self.d3_state):
            problems.append("the file in <world>/D3 changed")
        self.conclude(observed, "installer into <world>/D3", problems, "the installer refuses <world>/D3 with exit 3 skill_target_foreign, file untouched")
        return observed.result("A04", TITLES["A04"])

    def a05_uninstall_leaves_the_foreign_file(self):
        observed = Observations()
        done = self.installer(["uninstall", "--json"])
        problems = self.installer_problems(done, "uninstalled")
        if os.path.lexists(self.target(self.d2)):
            problems.append("the installer-owned file in <world>/D2 is still there")
        target = self.target(self.d3)
        if not (self.d3_state is not None and os.path.isfile(target) and (read_file(target), os.lstat(target).st_mtime_ns) == self.d3_state):
            problems.append("the file in <world>/D3 is gone or changed")
        self.conclude(observed, "installer uninstall", problems, "exit 0, uninstalled, <world>/D2 file removed, <world>/D3 file kept unchanged")
        return observed.result("A05", TITLES["A05"])

    def path_a_scenarios(self):
        first = guarded("A01", TITLES["A01"], self.a01_installer_installs)
        if not self.cli_usable():
            reason = "the installed command is not available (A01 did not leave one)"
            rest = [not_run(ident, TITLES[ident], reason) for ident in CLI_SCENARIOS + PATH_A_SCENARIOS[1:]]
            return [first] + rest, None
        cli_results = self.scenarios()
        steps = [("A02", self.a02_installed_cli_sees_the_installer_file), ("A03", self.a03_installed_cli_refuses_its_own_home),
                 ("A04", self.a04_installer_refuses_a_foreign_file), ("A05", self.a05_uninstall_leaves_the_foreign_file)]
        return [first] + cli_results + [guarded(ident, TITLES[ident], step) for ident, step in steps], self.cli_version


TITLES = {
    "S01": "version", "S02": "dry run writes nothing", "S03": "install creates exactly DIR/second-brain/SKILL.md",
    "S04": "repeat is unchanged", "S05": "a modified file is refused and kept", "S06": "unsafe directories are refused",
    "S07": "a Hermes-shaped directory keeps every canary", "S08": "a missing --skill-dir is a usage error",
    "S09": "a read-only directory gives IO_ERROR", "S10": "no configuration file is needed",
    "A01": "the installer installs the skill file and the CLI", "A02": "the installed CLI sees the installer's file as unchanged",
    "A03": "the installed CLI refuses the install root and the venv dir", "A04": "the installer refuses a file install-skill wrote",
    "A05": "uninstall removes the installer's file and keeps the foreign one",
}


def probe_interpreter(runner, world, python):
    """(facts, problem): the implementation and version of the Path A interpreter, or why that could not be read."""
    done = runner([python, INLINE_FLAG, PROBE_PROGRAM], world.env(os.path.dirname(python)), world.root, PROBE_TIMEOUT_SECONDS)
    parts = done.stdout.split() if done.returncode == 0 else []
    if len(parts) != 4 or not all(part.isdigit() for part in parts[1:]):
        return None, "the interpreter for Path A gave no readable answer to the version probe"
    facts = {"implementation": parts[0], "version": ".".join(parts[1:])}
    numbers = tuple(int(part) for part in parts[1:3])
    if parts[0] != "CPython":
        return facts, "Path A needs CPython 3.12 or newer; this interpreter is %s %s" % (parts[0], facts["version"])
    if numbers < MINIMUM_PATH_A_VERSION:
        return facts, "Path A needs CPython 3.12 or newer; this interpreter is CPython %s" % facts["version"]
    return facts, None


def run_checks(settings, bundle, world, runner):
    """(scenarios in the stable order, CLI version string or None, Path A interpreter facts or None)."""
    if settings.mode == "cli":
        checker = Checker(bundle, world, runner, os.path.dirname(os.path.abspath(sys.executable)), settings.cli)
        return checker.scenarios(), checker.cli_version, None
    facts, problem = probe_interpreter(runner, world, settings.python)
    if problem is not None:
        return [not_run(ident, TITLES[ident], problem) for ident in CLI_SCENARIOS + PATH_A_SCENARIOS], None, facts
    checker = PathAChecker(bundle, world, runner, os.path.dirname(settings.python), settings.python, settings.pyz)
    results, cli_version = checker.path_a_scenarios()
    order = {ident: index for index, ident in enumerate(CLI_SCENARIOS + PATH_A_SCENARIOS)}
    return sorted(results, key=lambda item: order[item["id"]]), cli_version, facts


# ---------------------------------------------------------------- report and summary

def build_report(settings, bundle, scenarios, cli_version, path_a):
    verdict, reasons = compute_verdict(settings.mode, scenarios)
    values = {
        "schema": SCHEMA, "mode": settings.mode, "label": settings.label, "bundle_version": bundle.version,
        "bundle_files": [{"name": name, "sha256": digest} for name, digest in sorted(bundle.files.items())],
        "cli_version": cli_version,
        "interpreter": {"harness": {"implementation": platform.python_implementation(), "version": platform.python_version()}, "path_a": path_a},
        "platform": {"system": platform.system(), "machine": platform.machine()},
        "scenarios": scenarios, "verdict": verdict, "verdict_reasons": reasons, "limits": list(LIMITS), "support_claim": "none",
    }
    return {key: values[key] for key in REPORT_KEYS}


def render(report, replacements):
    """The report as JSON text with every known real path replaced by a label; refuses when a path is still visible."""
    text = json.dumps(report, indent=2) + "\n"
    for real, label in sorted(replacements, key=lambda item: -len(item[0])):
        if real:
            text = text.replace(real, label)
    if PATH_LEAK_PATTERN.search(text):
        raise Refused("internal error: the report would contain an absolute path; nothing was written")
    return text


def summary(report, digest):
    lines = ["skill_command_check: mode %s, label '%s'" % (report["mode"], report["label"]),
             "bundle version: %s (%d files)" % (report["bundle_version"], len(report["bundle_files"])),
             "cli version: %s" % report["cli_version"]]
    for item in report["scenarios"]:
        lines.append("%s %-7s %s: %s" % (item["id"], item["status"], item["title"], item["detail"]))
    lines += ["verdict: %s" % report["verdict"], "support_claim: %s" % report["support_claim"], "report sha256: %s" % digest]
    return "\n".join(lines) + "\n"


def write_new(path, text):
    try:
        descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o644)
        with os.fdopen(descriptor, "w", encoding="utf-8") as stream:
            stream.write(text)
    except OSError as error:
        raise Refused("cannot write the report: %s" % (error.strerror or "I/O error"))


EXIT_FOR_VERDICT = {"PASS": EXIT_PASS, "FAIL": EXIT_FAIL, "INCOMPLETE": EXIT_INCOMPLETE}


def execute(settings, bundle, runner, stdout):
    previous_umask = os.umask(0o022)
    world = None
    try:
        world = World.create()
        guarded_places = [bundle.path, repository_root()] + ([os.path.dirname(settings.cli)] if settings.cli else [])
        if any(_inside(world.root, place) for place in guarded_places):
            raise Refused("the temporary directory is inside the bundle, the repository or the CLI directory; set TMPDIR elsewhere")
        scenarios, cli_version, path_a = run_checks(settings, bundle, world, runner)
        report = build_report(settings, bundle, scenarios, cli_version, path_a)
        replacements = [(world.root, "<world>"), (bundle.path, "<bundle>"), (settings.cli or "", "<cli>"), (settings.pyz or "", "<pyz>"),
                        (settings.python or "", "<python>"), (repository_root(), "<repo>"), (os.path.realpath(tempfile.gettempdir()), "<tmp>")]
        text = render(report, replacements)
        digest = hashlib.sha256(text.encode("utf-8")).hexdigest()
        if settings.json_out:
            write_new(settings.json_out, text)
        stdout.write(summary(report, digest))
        if not settings.json_out:
            stdout.write("\nreport (JSON):\n" + text)
        return EXIT_FOR_VERDICT[report["verdict"]]
    finally:
        os.umask(previous_umask)
        if world is not None:
            world.cleanup()


def main(argv=None, runner=None, stdout=None, stderr=None):
    stdout = sys.stdout if stdout is None else stdout
    stderr = sys.stderr if stderr is None else stderr
    try:
        settings = parse_arguments(sys.argv[1:] if argv is None else argv)
        if settings.show_help:
            stdout.write(build_parser().format_help())
            return EXIT_PASS
        return execute(settings, load_bundle(settings.bundle), run_child if runner is None else runner, stdout)
    except Refused as error:
        stderr.write("skill_command_check: refused: %s\n" % error)
        return EXIT_REFUSED


if __name__ == "__main__":
    sys.exit(main())
