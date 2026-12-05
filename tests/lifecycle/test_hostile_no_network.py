"""S8: no network during a full install / upgrade / rollback / uninstall cycle with a real venv and real pip.

Evidence: the interpreter and platform that run this module (the sandbox evidence is CPython 3.11.18 on Linux; another platform counts only once it has run
these tests itself). Audit hooks watch for socket.* events in (a) the installer process, (b) the first pip stage (a wrapper script runs pip under a hook) and
(c) every interpreter of the new venv - pip's second stage, which --python re-executes inside the venv, and the second-brain --version / doctor --json verify
runs. The venv hook is a private module that a one-line .pth file imports: a sitecustomize would lose to the one a distribution ships in its stdlib directory
(Debian/Ubuntu), which precedes the venv's site-packages on sys.path. The stage-1 wrapper and the venv hooks share ONE hook body and each write a marker file
of their own (<log>.stage1-alive with "stage1 alive <target>", <log>.alive with "venv alive <prefix>"), so the test asserts that every hook really loaded
instead of assuming it. Positive controls prove that each hook sees a real socket.

The tolerated probe, the only socket line that is not a violation: a stream socket object of the platform's own AF_INET6 is created and bound to the IPv6
loopback address with port 0 (pip's urllib3 does it to learn whether IPv6 works). The family number is not portable (Linux 10, Darwin 30), so the policy takes
it from the socket module of the interpreter that runs the suite, which is also the interpreter of the hooked processes. Nothing is connected, resolved or sent.
Whether a pip does it is up to that pip: it is tolerated, never required. Everything else under socket.* is a violation by default: any connect, any resolver
call (getaddrinfo, gethostbyname, gethostbyaddr, getnameinfo, getservbyname, getservbyport), any send (sendto, sendmsg), any bind other than ('::1', 0), any
socket of another family, type or protocol, and any event name this module does not know.

Evidence on failure: besides the socket log, each hook appends one line per socket event to <log>.trace: the same text as the socket log line, then " | " and the
innermost 10 frames that led to the event as module:function:lineno (no file path, no source text, so no machine path can leak into a report). The policy never
reads the trace; a failing full-cycle assertion appends its last 20 lines, so one failed run names the code that created an unexpected socket.
"""

import collections
import dataclasses
import io
import json
import os
import re
import socket
import subprocess
import sys
import unittest

from sb_installer.adapters.process import SubprocessExecutor, VenvPipRunner
from sb_installer.cli import main

from lifecycle.hostile_support import AuditRecorder, read, write
from lifecycle.installer_fakes import Workspace
from lifecycle.installer_integration import build_wheel
from lifecycle.installer_test_runner import relaxed_composition

INLINE_FLAG = "-" + "c"  # spelled in two parts only to keep this file easy to pass through shell tooling

HOOK_MODULE = "sb_nonet_audit_hook"  # unique on purpose: it must not compete for the name `sitecustomize`
HOOK_PTH_LINE = "import " + HOOK_MODULE + "\n"  # a .pth import line runs under -I once the site directory is on sys.path

# ONE hook body for the venv hook and the stage-1 wrapper; it is formatted with log=<socket log path> and who=<"stage1 " or "venv ">, so it holds no other braces.
# Each socket.* event is written to the socket log as "<who><event> <args[1:] repr, 160 characters>" (the only file the policy reads) and, as evidence for a
# failure, to the separate file <log>.trace as the same text, " | ", and the innermost frames that made the event (module:function:lineno: no path, no source).
HOOK_BODY = '''
_LOG = {log!r}
WHO = {who!r}
_TRACE_FRAMES = 10


def _creator(frame):
    names = []
    while frame is not None and len(names) < _TRACE_FRAMES:
        names.append("%s:%s:%d" % (frame.f_globals.get("__name__"), frame.f_code.co_name, frame.f_lineno))
        frame = frame.f_back
    return " < ".join(names)


def _hook(event, args):
    if event.startswith("socket."):
        shown = WHO + event + " " + repr(args[1:])[:160]
        with open(_LOG, "a", encoding="utf-8") as stream:
            stream.write(shown + "\\n")
        try:
            with open(_LOG + ".trace", "a", encoding="utf-8") as stream:
                stream.write(shown + " | " + _creator(sys._getframe(1)) + "\\n")
        except Exception:
            pass
'''

HOOK_SOURCE = "import sys\n" + HOOK_BODY + '''

sys.addaudithook(_hook)
with open(_LOG + ".alive", "a", encoding="utf-8") as stream:
    stream.write(WHO + "alive " + sys.prefix + "\\n")
'''

_WRAPPER_TEMPLATE = "import os\nimport runpy\nimport sys\n" + HOOK_BODY + '''

@@INSTALL_HOOK@@
target = sys.argv[1]
with open(_LOG + ".stage1-alive", "a", encoding="utf-8") as stream:
    stream.write(WHO + "alive " + target + "\\n")
sys.argv = [target] + sys.argv[2:]
if os.path.isfile(target):
    runpy.run_path(target, run_name="__main__")
else:
    runpy.run_module(target, run_name="__main__", alter_sys=True)
'''

STAGE_ONE_WRAPPER = _WRAPPER_TEMPLATE.replace("@@INSTALL_HOOK@@", "sys.addaudithook(_hook)")
# What pip looks like when it logs no loopback probe in stage 1: the same wrapper and marker, but no socket hook at all.
QUIET_STAGE_ONE_WRAPPER = _WRAPPER_TEMPLATE.replace("@@INSTALL_HOOK@@", "# no audit hook: nothing is logged in stage 1")

OPEN_A_SOCKET = "import socket\ntry:\n    socket.create_connection(('127.0.0.1', 9), timeout=2)\nexcept OSError:\n    pass\n"

PLATFORM_AF_INET6 = int(socket.AF_INET6)
PLATFORM_SOCK_STREAM = int(socket.SOCK_STREAM)


def allowed_probe(af_inet6, sock_stream):
    """The two line patterns of the tolerated probe on a platform whose AF_INET6 and SOCK_STREAM are these numbers (Linux 10 and 1, Darwin 30 and 1).

    Both match the WHOLE line, so no extra text can ride along: a stream socket of that family made by the stage-1 wrapper or a venv hook, and a bind to ('::1', 0).
    """
    return (re.compile(r"^(?:stage1|venv) socket\.__new__ \(%d, %d, 0\)$" % (af_inet6, sock_stream)),
            re.compile(r"^(?:stage1|venv) socket\.bind \(\('::1', 0\),\)$"))


# urllib3, which pip imports, probes IPv6 support this way; the hooked interpreters are sys.executable and the venvs it creates, so they share these constants.
ALLOWED_PROBE = allowed_probe(PLATFORM_AF_INET6, PLATFORM_SOCK_STREAM)


def network_events(lines, probe=ALLOWED_PROBE):
    """The logged lines that are not the tolerated probe: any connect, resolver call, send, other bind or other socket, and any event nobody has named yet.

    The tolerated probe is exactly this: a stream socket object of the platform's AF_INET6 is created and bound to the IPv6 loopback address with port 0.
    Nothing is connected, resolved or sent. Whether a pip does it is up to that pip: it is tolerated, never required. Everything else is a violation (default-deny).
    """
    return [line for line in lines if not any(pattern.search(line) for pattern in probe)]


TRACE_LINES, TRACE_LINE_CHARS = 20, 600


def trace_excerpt(log):
    """A heading and the last 20 lines of the trace file beside the socket log, each cut at 600 characters; "" when there is no trace to show."""
    path = log + ".trace"
    if not os.path.exists(path):
        return ""
    with open(path, "rb") as stream:
        last = collections.deque(stream, maxlen=TRACE_LINES)  # streams the file: only the last lines are ever held in memory
    lines = [line.decode("utf-8", "replace").rstrip("\r\n")[:TRACE_LINE_CHARS] for line in last]
    return ("\ntrace, the last %d line(s): each socket event, then the frames that made it, innermost first:\n%s" % (len(lines), "\n".join(lines))) if lines else ""


# Fixed platform numbers (name, AF_INET6, SOCK_STREAM), so the policy is judged for both whatever machine runs the suite.
LINUX = ("Linux", 10, 1)
DARWIN = ("Darwin", 30, 1)
WRITERS = ("stage1", "venv")  # who logged a line: the stage-1 wrapper or a venv hook


def probe_lines(af_inet6, sock_stream):
    """The tolerated probe as both writers log it: a stream socket of this family, then a bind to the IPv6 loopback address, port 0."""
    return ["%s socket.__new__ (%d, %d, 0)" % (who, af_inet6, sock_stream) for who in WRITERS] + ["%s socket.bind (('::1', 0),)" % who for who in WRITERS]


def offences_next_to_the_probe(af_inet6, sock_stream):
    """(label, logged line) for every class of event that must stay a violation, however the probe is spelled on a platform."""
    af_inet, sock_dgram, ipproto_tcp = int(socket.AF_INET), int(socket.SOCK_DGRAM), int(socket.IPPROTO_TCP)
    return [("connect to a public IPv4 address", "venv socket.connect (('93.184.216.34', 443),)"),
            ("connect to the IPv6 loopback address, port 9", "venv socket.connect (('::1', 9, 0, 0),)"),
            ("getaddrinfo", "venv socket.getaddrinfo ('pypi.org', 443, 0, 1, 0, 0)"),
            ("gethostbyname", "venv socket.gethostbyname ('pypi.org',)"),
            ("gethostbyaddr", "venv socket.gethostbyaddr ('8.8.8.8',)"),
            ("getnameinfo", "venv socket.getnameinfo (('8.8.8.8', 53), 0)"),
            ("getservbyname", "venv socket.getservbyname ('https', 'tcp')"),
            ("getservbyport", "venv socket.getservbyport (443, 'tcp')"),
            ("sendto", "venv socket.sendto (('8.8.8.8', 53),)"),
            ("sendmsg", "venv socket.sendmsg (('8.8.8.8', 53),)"),
            ("bind to the IPv6 loopback address on another port", "venv socket.bind (('::1', 8080),)"),
            ("bind to the IPv6 wildcard address", "venv socket.bind (('::', 0),)"),
            ("bind to the IPv4 wildcard address", "venv socket.bind (('0.0.0.0', 8080),)"),
            ("a stream socket of the IPv4 family", "venv socket.__new__ (%d, %d, 0)" % (af_inet, sock_stream)),
            ("a datagram socket of the IPv6 family", "venv socket.__new__ (%d, %d, 0)" % (af_inet6, sock_dgram)),
            ("a stream socket of the IPv6 family with protocol 6", "venv socket.__new__ (%d, %d, %d)" % (af_inet6, sock_stream, ipproto_tcp)),
            ("an event nobody has named yet (default-deny)", "venv socket.somethingnew ()")]


# Snippets run with -I in a new venv: the audit event fires before the system call, so each is logged even where IPv6 is absent.
CREATE_AND_BIND_AN_IPV6_STREAM_SOCKET = (
    "import socket\nprobe = None\ntry:\n    probe = socket.socket(socket.AF_INET6, socket.SOCK_STREAM)\nexcept OSError:\n    pass\n"
    "if probe is not None:\n    try:\n        probe.bind(('::1', 0))\n    except OSError:\n        pass\n    probe.close()\n")
CREATE_AN_IPV4_STREAM_SOCKET = "import socket\ntry:\n    socket.socket(socket.AF_INET, socket.SOCK_STREAM).close()\nexcept OSError:\n    pass\n"
CREATE_A_SOCKET_IN_A_NAMED_FUNCTION = ("import socket\n\n\ndef open_the_traced_socket():\n    try:\n        socket.socket(socket.AF_INET, socket.SOCK_STREAM).close()\n"
                                       "    except OSError:\n        pass\n\n\nopen_the_traced_socket()\n")
CREATE_AN_IPV4_STREAM_SOCKET_WITHOUT_A_GUARD = "import socket\nsocket.socket(socket.AF_INET, socket.SOCK_STREAM).close()\n"  # any error of the hook would end this run
IPV4_STREAM_LINE = "venv socket.__new__ (%d, %d, 0)" % (int(socket.AF_INET), int(socket.SOCK_STREAM))


class AuditedExecutor(SubprocessExecutor):
    """The real executor, plus: pip's first stage runs under a socket hook, and each new venv gets a socket-logging hook module."""

    wrapper_source = STAGE_ONE_WRAPPER

    def __init__(self, log, wrapper):
        self.log, self.wrapper, self.calls, self.venvs = log, wrapper, [], []

    def __call__(self, argv, env, timeout, cwd):
        self.calls.append(list(argv))
        argv = self.stage_one_argv(argv)
        result = super().__call__(argv, env, timeout, cwd)
        if argv[1:4] == ["-I", "-m", "venv"] and result.returncode == 0:
            self.venvs.append(argv[-1])
            self.drop_hook(argv[-1])
        return result

    def stage_one_argv(self, argv):
        """pip's first stage goes through the wrapper; every other command is left alone."""
        if argv[1:4] == ["-I", "-m", "pip"]:
            return [argv[0], "-I", self.wrapper, "pip"] + argv[4:]
        return argv

    def drop_hook(self, venv_dir):
        site = os.path.join(venv_dir, "lib", "python%d.%d" % sys.version_info[:2], "site-packages")
        write(os.path.join(site, HOOK_MODULE + ".py"), HOOK_SOURCE.format(log=self.log, who="venv ").encode())
        write(os.path.join(site, HOOK_MODULE + ".pth"), HOOK_PTH_LINE.encode())


class HooklessExecutor(AuditedExecutor):
    """Negative control: a new venv gets no hook at all, as when a distro sitecustomize shadows it."""

    def drop_hook(self, venv_dir):
        pass


class QuietStageOneExecutor(AuditedExecutor):
    """Simulates a pip that logs nothing in stage 1 (the venv hooks are real): the stage-1 socket log stays empty."""

    wrapper_source = QUIET_STAGE_ONE_WRAPPER


class QuietHooklessExecutor(HooklessExecutor):
    """Negative control on a quiet stage 1: no venv hook, and no pip probe in the stage-1 log to hide behind."""

    wrapper_source = QUIET_STAGE_ONE_WRAPPER


class DeadStageOneExecutor(AuditedExecutor):
    """Negative control: pip's first stage is not wrapped at all, so no stage-1 marker is ever written."""

    def stage_one_argv(self, argv):
        return argv


class ForgetfulExecutor(AuditedExecutor):
    """Negative control: the executor does not remember the venvs it made, so a liveness check over them would be vacuous."""

    def __call__(self, argv, env, timeout, cwd):
        result = super().__call__(argv, env, timeout, cwd)
        self.venvs.clear()
        return result


class NoNetworkTest(unittest.TestCase):
    executor_class = AuditedExecutor

    def setUp(self):
        self.ws = Workspace(self)
        self.log = self.ws.path("socket-events.log")
        self.wrapper = self.ws.path("stage-one-wrapper.py")
        self.write_wrapper(STAGE_ONE_WRAPPER)
        write(self.log, b"")

    def write_wrapper(self, source):
        write(self.wrapper, source.format(log=self.log, who="stage1 ").encode())

    def environ(self):
        return {"PATH": os.environ.get("PATH", "/usr/bin:/bin"), "HOME": self.ws.home, "XDG_DATA_HOME": self.ws.path("xdg", "data"),
                "XDG_CONFIG_HOME": os.path.dirname(self.ws.config_dir), "XDG_STATE_HOME": os.path.dirname(self.ws.state_dir),
                "PIP_INDEX_URL": "http://pip-index.invalid/simple", "HTTP_PROXY": "http://proxy.invalid:3128", "HTTPS_PROXY": "http://proxy.invalid:3128"}

    def composition(self):
        environ = self.environ()
        self.write_wrapper(self.executor_class.wrapper_source)
        self.executor = self.executor_class(self.log, self.wrapper)
        runner = VenvPipRunner(sys.executable, environ, executor=self.executor, ignore_requires_python=True)
        return dataclasses.replace(relaxed_composition(environ), runner=runner)

    def run_main(self, *argv):
        out, err = io.StringIO(), io.StringIO()
        code = main(list(argv), composition=self.composition(), stdout=out, stderr=err)
        self.assertEqual(err.getvalue(), "", err.getvalue())
        return code, json.loads(out.getvalue())

    def test_a_full_cycle_opens_no_socket_in_the_installer_pip_or_the_new_venv_and_pip_runs_offline_and_isolated(self):
        self.exercise_a_full_cycle()

    def test_the_full_cycle_fails_when_the_hook_never_loads_in_a_new_venv(self):
        self.executor_class = HooklessExecutor

        with self.assertRaises(AssertionError) as caught:
            self.exercise_a_full_cycle()

        self.assertIn("Debian/Ubuntu", str(caught.exception))
        self.assertNotIn("stage-1", str(caught.exception))

    def test_the_full_cycle_passes_when_pip_logs_nothing_in_stage_one_and_the_venv_hooks_are_alive(self):
        self.executor_class = QuietStageOneExecutor

        self.exercise_a_full_cycle()

        self.assertEqual(self.stage_one_socket_lines(), [])

    def test_the_hookless_negative_control_still_fails_on_the_venv_hooks_when_pip_logs_nothing_in_stage_one(self):
        self.executor_class = QuietHooklessExecutor

        with self.assertRaises(AssertionError) as caught:
            self.exercise_a_full_cycle()

        self.assertIn("Debian/Ubuntu", str(caught.exception))
        self.assertNotIn("stage-1", str(caught.exception))
        self.assertEqual(read(self.log).decode().splitlines(), [], "nothing at all was logged: no stage-1 line and no venv hook")

    def test_the_full_cycle_fails_when_pip_never_goes_through_the_stage_one_wrapper(self):
        self.executor_class = DeadStageOneExecutor

        with self.assertRaises(AssertionError) as caught:
            self.exercise_a_full_cycle()

        self.assertIn("stage-1", str(caught.exception))
        self.assertNotIn("Debian/Ubuntu", str(caught.exception))

    def test_the_full_cycle_fails_when_the_executor_recorded_no_new_venv(self):
        self.executor_class = ForgetfulExecutor

        with self.assertRaises(AssertionError) as caught:
            self.exercise_a_full_cycle()

        self.assertIn("one new venv per install", str(caught.exception))

    def exercise_a_full_cycle(self):
        v1, v2 = build_wheel("0.1.0"), build_wheel("0.1.1")
        base = ["--prefix", self.ws.root, "--bin-dir", self.ws.bin_dir, "--json"]
        statuses, all_calls, all_venvs = [], [], []

        with AuditRecorder() as recorder:
            for argv in (["install", "--wheel", v1.path, "--sha256", v1.sha256, *base], ["install", "--wheel", v2.path, "--sha256", v2.sha256, *base],
                         ["rollback", "--prefix", self.ws.root, "--json"], ["uninstall", "--prefix", self.ws.root, "--json"]):
                code, document = self.run_main(*argv)
                statuses.append((argv[0], code, document["result"]))
                all_calls.extend(self.executor.calls)
                all_venvs.extend(self.executor.venvs)

        self.assertEqual(statuses, [("install", 0, "installed"), ("install", 0, "upgraded"), ("rollback", 0, "rolled_back"), ("uninstall", 0, "uninstalled")])
        self.assertEqual(recorder.socket_events(), [], "the installer process itself opened no socket at all")
        logged = read(self.log).decode().splitlines()
        self.assert_no_network_events(logged)
        pip_calls = [call for call in all_calls if call[1:4] == ["-I", "-m", "pip"]]
        self.assertEqual(len(pip_calls), 2)
        self.assertEqual(self.stage_one_alive_lines(), ["stage1 alive pip"] * len(pip_calls),
                         "the stage-1 wrapper never ran for these pip calls: checked by its own marker file, not by pip's loopback probe (which a pip may never open)")
        self.assertEqual(len(all_venvs), 2, "one new venv per install; rollback and uninstall make none")
        self.assertEqual(self.venvs_without_hook(all_venvs), [],
                         "the audit hook never loaded in these new venvs: a distro sitecustomize (Debian/Ubuntu ship one) could be shadowing it")
        for call in all_calls:
            self.assertEqual([word for word in call if "://" in word and not word.startswith("file://")], [], call)
        for call in pip_calls:
            for option in ("--no-index", "--no-deps", "--isolated", "--require-hashes", "--no-cache-dir", "--disable-pip-version-check"):
                self.assertIn(option, call)
            for forbidden in ("--index-url", "-i", "--extra-index-url", "--find-links", "-f", "--proxy", "--trusted-host"):
                self.assertNotIn(forbidden, call)

    def assert_no_network_events(self, logged):
        self.assertEqual(network_events(logged), [], "no connect, no resolver call, no send in pip's two stages or in the verify runs" + trace_excerpt(self.log))

    def new_venv(self, name):
        """A `--without-pip` venv made through the audited executor, which is what puts the hook into it."""
        venv = self.ws.path(name)
        executor = self.executor_class(self.log, self.wrapper)
        executor([sys.executable, "-I", "-m", "venv", "--without-pip", venv], {"PATH": os.environ.get("PATH", "/usr/bin:/bin"), "HOME": self.ws.home}, 120, self.ws.home)
        return venv

    @staticmethod
    def site_packages(venv):
        return os.path.join(venv, "lib", "python%d.%d" % sys.version_info[:2], "site-packages")

    def alive_lines(self):
        """One `venv alive <prefix>` line per interpreter start in a venv that loaded the hook (a separate file, so the socket log stays clean)."""
        marker = self.log + ".alive"
        return read(marker).decode().splitlines() if os.path.exists(marker) else []

    def stage_one_alive_lines(self):
        """One `stage1 alive <target>` line per run of the stage-1 wrapper (its own marker file: neither the socket log nor the venv markers)."""
        marker = self.log + ".stage1-alive"
        return read(marker).decode().splitlines() if os.path.exists(marker) else []

    def stage_one_socket_lines(self):
        return [line for line in read(self.log).decode().splitlines() if line.startswith("stage1 ")]

    def venvs_without_hook(self, venvs):
        """The venvs no interpreter start has reported from (the installer builds them at their final path, so sys.prefix is the path)."""
        reported = {os.path.realpath(line.split(" ", 2)[2]) for line in self.alive_lines()}
        return [venv for venv in venvs if os.path.realpath(venv) not in reported]

    def test_positive_control_the_hook_in_a_new_venv_sees_a_real_socket(self):
        venv = self.new_venv("control-venv")

        subprocess.run([os.path.join(venv, "bin", "python"), "-I", INLINE_FLAG, OPEN_A_SOCKET], check=True, timeout=60)

        flagged = network_events(read(self.log).decode().splitlines())
        self.assertTrue([line for line in flagged if "socket.connect" in line], flagged)

    def test_the_hook_survives_a_sitecustomize_in_the_venv(self):
        venv = self.new_venv("shadowed-venv")
        write(os.path.join(self.site_packages(venv), "sitecustomize.py"), b"# a harmless sitecustomize, as a distribution may ship\n")

        subprocess.run([os.path.join(venv, "bin", "python"), "-I", INLINE_FLAG, OPEN_A_SOCKET], check=True, timeout=60)

        flagged = network_events(read(self.log).decode().splitlines())
        self.assertTrue([line for line in flagged if line.startswith("venv socket.connect")], flagged)
        self.assertEqual(len(self.alive_lines()), 1, self.alive_lines())

    def test_the_executor_writes_a_pth_and_a_private_module_and_no_sitecustomize(self):
        venv = self.new_venv("pth-venv")

        files = sorted(os.listdir(self.site_packages(venv)))

        self.assertIn("sb_nonet_audit_hook.pth", files)
        self.assertIn("sb_nonet_audit_hook.py", files)
        self.assertNotIn("sitecustomize.py", files)
        self.assertEqual(read(os.path.join(self.site_packages(venv), HOOK_MODULE + ".pth")), b"import sb_nonet_audit_hook\n")

    def test_positive_control_the_stage_one_wrapper_sees_a_real_socket(self):
        control = self.ws.path("control.py")
        write(control, OPEN_A_SOCKET.encode())

        subprocess.run([sys.executable, "-I", self.wrapper, control], check=True, timeout=60)

        flagged = network_events(read(self.log).decode().splitlines())
        self.assertTrue([line for line in flagged if line.startswith("stage1 socket.connect")], flagged)

    def test_the_stage_one_wrapper_writes_one_marker_line_before_its_target_and_no_socket_event(self):
        trivial = self.ws.path("trivial.py")
        write(trivial, ("import os, sys\nsys.exit(0 if os.path.exists(%r) else 3)  # fails unless the marker was written first\n" % (self.log + ".stage1-alive")).encode())

        subprocess.run([sys.executable, "-I", self.wrapper, trivial], check=True, timeout=60)

        self.assertEqual(self.stage_one_alive_lines(), ["stage1 alive " + trivial])
        self.assertEqual(read(self.log).decode().splitlines(), [])
        self.assertEqual(self.alive_lines(), [])

    def test_the_quiet_stage_one_wrapper_marks_itself_but_logs_even_a_real_socket_nowhere(self):
        self.write_wrapper(QUIET_STAGE_ONE_WRAPPER)
        control = self.ws.path("control.py")
        write(control, OPEN_A_SOCKET.encode())

        subprocess.run([sys.executable, "-I", self.wrapper, control], check=True, timeout=60)

        self.assertEqual(self.stage_one_alive_lines(), ["stage1 alive " + control])
        self.assertEqual(read(self.log).decode().splitlines(), [])

    def test_the_policy_allows_only_the_ipv6_loopback_probe(self):
        probe = ["stage1 socket.__new__ (%d, %d, 0)" % (PLATFORM_AF_INET6, PLATFORM_SOCK_STREAM), "venv socket.bind (('::1', 0),)"]
        self.assertEqual(network_events(probe), [])
        for offence in ("stage1 socket.connect (('93.184.216.34', 443),)", "venv socket.getaddrinfo ('pypi.org', 443, 0, 1, 0, 0)",
                        "venv socket.bind (('0.0.0.0', 8080),)", "venv socket.sendto (b'x', ('8.8.8.8', 53))", "venv socket.__new__ (2, 1, 0)"):
            self.assertEqual(network_events(probe + [offence]), [offence])

    def run_in_venv(self, venv, source):
        subprocess.run([os.path.join(venv, "bin", "python"), "-I", INLINE_FLAG, source], check=True, timeout=60)

    def logged_lines(self):
        return read(self.log).decode().splitlines()

    def trace_lines(self):
        marker = self.log + ".trace"
        return read(marker).decode().splitlines() if os.path.exists(marker) else []

    def test_the_ipv6_probe_is_tolerated_on_this_platform_by_a_live_venv_hook(self):
        venv = self.new_venv("probe-venv")

        self.run_in_venv(venv, CREATE_AND_BIND_AN_IPV6_STREAM_SOCKET)

        lines = self.logged_lines()
        self.assertTrue([line for line in lines if line.startswith("venv socket.__new__")], "not vacuous: the hook saw the socket: %r" % lines)
        self.assertEqual(network_events(lines), [], lines)

    def test_a_live_ipv4_stream_socket_is_the_one_offence_left_in_a_venv(self):
        venv = self.new_venv("ipv4-venv")

        self.run_in_venv(venv, CREATE_AN_IPV4_STREAM_SOCKET)

        self.assertEqual(network_events(self.logged_lines()), [IPV4_STREAM_LINE])

    def test_a_socket_made_in_a_venv_leaves_a_trace_line_naming_the_event_and_the_creating_function(self):
        venv = self.new_venv("traced-venv")

        self.run_in_venv(venv, CREATE_A_SOCKET_IN_A_NAMED_FUNCTION)

        traced = [line for line in self.trace_lines() if line.startswith("venv socket.__new__ ")]
        self.assertEqual(len(traced), 1, self.trace_lines())
        self.assertTrue(traced[0].startswith(IPV4_STREAM_LINE + " | "), traced[0])
        self.assertIn("__main__:open_the_traced_socket:", traced[0])

    def test_no_trace_line_holds_a_path_from_the_venv_hook_or_the_stage_one_wrapper(self):
        venv = self.new_venv("traced-venv")
        self.run_in_venv(venv, CREATE_A_SOCKET_IN_A_NAMED_FUNCTION)
        control = self.ws.path("control.py")
        write(control, OPEN_A_SOCKET.encode())
        subprocess.run([sys.executable, "-I", self.wrapper, control], check=True, timeout=60)

        traced = self.trace_lines()

        self.assertTrue([line for line in traced if line.startswith("stage1 ")] and [line for line in traced if line.startswith("venv ")], traced)
        for line in traced:
            self.assertNotIn("/", line)
            self.assertNotIn(self.ws.root, line)

    def test_the_main_log_and_the_markers_keep_their_format_beside_the_trace(self):
        venv = self.new_venv("format-venv")
        self.run_in_venv(venv, CREATE_AN_IPV4_STREAM_SOCKET)
        quiet = self.ws.path("quiet.py")
        write(quiet, CREATE_AN_IPV4_STREAM_SOCKET.encode())
        subprocess.run([sys.executable, "-I", self.wrapper, quiet], check=True, timeout=60)

        self.assertEqual(self.logged_lines(), [IPV4_STREAM_LINE, "stage1 " + IPV4_STREAM_LINE.split(" ", 1)[1]])
        self.assertEqual([line.split(" ")[:2] for line in self.alive_lines()], [["venv", "alive"]])
        self.assertEqual(self.stage_one_alive_lines(), ["stage1 alive " + quiet])

    def test_a_trace_that_cannot_be_written_changes_neither_the_log_nor_the_exit_status(self):
        venv = self.new_venv("untraceable-venv")
        os.mkdir(self.log + ".trace")

        self.run_in_venv(venv, CREATE_AN_IPV4_STREAM_SOCKET_WITHOUT_A_GUARD)

        self.assertEqual(self.logged_lines(), [IPV4_STREAM_LINE])

    def test_the_trace_excerpt_is_empty_without_a_trace_file(self):
        self.assertEqual(trace_excerpt(self.log), "")

    def test_the_trace_excerpt_is_bounded_however_large_the_trace_file_is(self):
        write(self.log + ".trace", ("venv socket.connect () | " + "x" * 5000 + "\n").encode() * 3000 + b"venv socket.connect () | the last frame\n")

        excerpt = trace_excerpt(self.log)

        self.assertTrue(excerpt.endswith("the last frame"), excerpt[-80:])
        self.assertEqual(len(excerpt.strip().splitlines()), 1 + 20, "one heading and the last 20 trace lines")
        self.assertLessEqual(max(len(line) for line in excerpt.splitlines()), 600)
        self.assertLess(len(excerpt), 20 * 601 + 200)

    def test_a_failing_network_assertion_carries_the_trace_line_of_the_creator(self):
        write(self.log + ".trace", (IPV4_STREAM_LINE + " | __main__:the_creating_function:7\n").encode())

        with self.assertRaises(AssertionError) as caught:
            self.assert_no_network_events([IPV4_STREAM_LINE])

        self.assertIn("the_creating_function", str(caught.exception))

    def test_a_passing_network_assertion_needs_no_trace_file(self):
        self.assert_no_network_events(probe_lines(PLATFORM_AF_INET6, PLATFORM_SOCK_STREAM))


class ProbePolicyTest(unittest.TestCase):
    """The policy that judges the socket log, tested with fixed platform numbers, so it holds whatever machine runs it."""

    def test_each_platforms_probe_is_accepted_under_that_platforms_own_numbers(self):
        for name, af_inet6, sock_stream in (LINUX, DARWIN):
            with self.subTest(name):
                self.assertEqual(network_events(probe_lines(af_inet6, sock_stream), allowed_probe(af_inet6, sock_stream)), [])

    def test_the_other_platforms_family_number_is_an_offence(self):
        for name, af_inet6, sock_stream in (LINUX, DARWIN):
            for other_name, other_af_inet6, _ in (LINUX, DARWIN):
                if other_af_inet6 == af_inet6:
                    continue
                with self.subTest("%s numbers judge a %s probe" % (name, other_name)):
                    lines = probe_lines(other_af_inet6, sock_stream)
                    self.assertEqual(network_events(lines, allowed_probe(af_inet6, sock_stream)), [line for line in lines if "__new__" in line])

    def test_a_linux_allowance_leaves_exactly_the_residue_the_mac_reported_of_two_darwin_probes(self):
        _, af_inet6, sock_stream = DARWIN
        one_install = ["venv socket.__new__ (%d, %d, 0)" % (af_inet6, sock_stream), "venv socket.bind (('::1', 0),)"]

        residue = network_events(one_install * 2, allowed_probe(LINUX[1], LINUX[2]))

        self.assertEqual(residue, [one_install[0]] * 2)
        self.assertEqual(residue, ["venv socket.__new__ (30, 1, 0)"] * 2, "the very text the Mac run printed")

    def test_the_default_allowance_is_built_from_the_numbers_of_the_platform_this_runs_on(self):
        self.assertEqual(network_events(probe_lines(int(socket.AF_INET6), int(socket.SOCK_STREAM))), [])

    def test_every_other_class_of_event_stays_a_violation_next_to_the_probe(self):
        for name, af_inet6, sock_stream in (LINUX, DARWIN):
            for label, offence in offences_next_to_the_probe(af_inet6, sock_stream):
                with self.subTest("%s numbers: %s" % (name, label)):
                    lines = probe_lines(af_inet6, sock_stream) + [offence]
                    self.assertEqual(network_events(lines, allowed_probe(af_inet6, sock_stream)), [offence])

    def test_every_other_class_of_event_stays_a_violation_under_the_default_allowance(self):
        for label, offence in offences_next_to_the_probe(int(socket.AF_INET6), int(socket.SOCK_STREAM)):
            with self.subTest(label):
                self.assertEqual(network_events(probe_lines(int(socket.AF_INET6), int(socket.SOCK_STREAM)) + [offence]), [offence])

    def test_extra_text_cannot_ride_along_with_a_probe_line(self):
        _, af_inet6, sock_stream = DARWIN
        extra = "venv socket.__new__ (%d, %d, 0) extra" % (af_inet6, sock_stream)
        self.assertEqual(network_events([extra], allowed_probe(af_inet6, sock_stream)), [extra])
        for line in probe_lines(PLATFORM_AF_INET6, PLATFORM_SOCK_STREAM):
            for label, changed in (("trailing text", line + " extra"), ("leading text", "x" + line), ("another writer", "other" + line[line.index(" "):])):
                with self.subTest("%s on %s" % (label, line)):
                    self.assertEqual(network_events([changed]), [changed])

    def test_no_platform_number_of_the_probe_is_a_literal_of_this_module(self):
        with open(__file__, encoding="utf-8") as stream:
            source = stream.read()

        self.assertNotIn("10, " + "1, 0", source)


class HookSourceTest(unittest.TestCase):
    def test_the_venv_hook_and_the_stage_one_wrapper_share_one_hook_body(self):
        self.assertIn(HOOK_BODY, HOOK_SOURCE)
        self.assertIn(HOOK_BODY, _WRAPPER_TEMPLATE)
        self.assertEqual(HOOK_SOURCE.count("def _hook"), 1)
        self.assertEqual(_WRAPPER_TEMPLATE.count("def _hook"), 1)


if __name__ == "__main__":
    unittest.main()
