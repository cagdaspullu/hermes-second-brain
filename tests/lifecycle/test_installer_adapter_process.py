"""Subprocess adapter: exact argv, allow-listed child environment, timeouts. Nothing here runs pip."""

import json
import os
import sys
import unittest

from sb_installer.adapters.process import ProcessTimeout, SubprocessExecutor, Timeouts, VenvPipRunner, build_child_env
from sb_installer.domain.errors import InstallerError
from sb_installer.ports import ChildDirs, ProcessResult

CHILD = ChildDirs(home="/r/tmp/T/home", tmpdir="/r/tmp/T/tmp")
PARENT = {"PATH": "/usr/bin:/bin", "LANG": "C.UTF-8", "LC_ALL": "C", "HOME": "/real/home", "XDG_CONFIG_HOME": "/real/config",
          "XDG_STATE_HOME": "/real/state", "SB_TEST_SECRET": "canary", "PIP_INDEX_URL": "http://evil", "PIP_FIND_LINKS": "/x",
          "PIP_CONFIG_FILE": "/real/pip.conf", "PYTHONPATH": "/evil", "PYTHONHOME": "/evil", "TMPDIR": "/real/tmp"}


class RecordingExecutor:
    def __init__(self, result=None, error=None):
        self.calls = []
        self.result = result or ProcessResult(0, "")
        self.error = error

    def __call__(self, argv, env, timeout, cwd):
        self.calls.append({"argv": list(argv), "env": dict(env), "timeout": timeout, "cwd": cwd})
        if self.error:
            raise self.error
        return self.result


class ChildEnvironmentTest(unittest.TestCase):
    def test_child_gets_only_the_allow_listed_variables(self):
        env = build_child_env(PARENT, CHILD)

        self.assertEqual(env, {"PATH": "/usr/bin:/bin", "LANG": "C.UTF-8", "LC_ALL": "C", "HOME": CHILD.home,
                               "TMPDIR": CHILD.tmpdir, "PYTHONDONTWRITEBYTECODE": "1"})

    def test_lang_and_lc_all_are_passed_only_when_set(self):
        env = build_child_env({"PATH": "/p"}, CHILD)

        self.assertEqual(sorted(env), ["HOME", "PATH", "PYTHONDONTWRITEBYTECODE", "TMPDIR"])

    def test_missing_path_falls_back_to_a_fixed_value(self):
        self.assertEqual(build_child_env({}, CHILD)["PATH"], "/usr/bin:/bin")

    def test_pip_child_adds_only_the_constant_pip_config_file(self):
        env = build_child_env(PARENT, CHILD, pip=True)

        self.assertEqual(env["PIP_CONFIG_FILE"], os.devnull)
        self.assertEqual({k for k in env if k.startswith("PIP_")}, {"PIP_CONFIG_FILE"})
        for name, value in PARENT.items():
            if name in ("SB_TEST_SECRET", "PIP_INDEX_URL", "PIP_FIND_LINKS", "XDG_CONFIG_HOME", "PYTHONPATH"):
                self.assertNotIn(name, env)
                self.assertNotIn(value, env.values())


class RunnerArgvTest(unittest.TestCase):
    def runner(self, executor, **kwargs):
        return VenvPipRunner("/usr/bin/python3.12", PARENT, executor=executor, **kwargs)

    def test_venv_argv_is_exact(self):
        executor = RecordingExecutor()

        self.runner(executor).create_venv("/r/versions/I/venv", CHILD)

        call = executor.calls[0]
        self.assertEqual(call["argv"], ["/usr/bin/python3.12", "-I", "-m", "venv", "--without-pip", "/r/versions/I/venv"])
        self.assertEqual((call["timeout"], call["cwd"]), (120, CHILD.home))
        self.assertNotIn("PIP_CONFIG_FILE", call["env"])

    def test_pip_argv_is_exact(self):
        executor = RecordingExecutor()

        self.runner(executor).install_wheel("/r/versions/I/venv", "/r/tmp/T/requirements.txt", CHILD)

        call = executor.calls[0]
        self.assertEqual(call["argv"], [
            "/usr/bin/python3.12", "-I", "-m", "pip", "--python", "/r/versions/I/venv/bin/python", "install", "--no-index",
            "--no-deps", "--isolated", "--no-cache-dir", "--no-compile", "--disable-pip-version-check", "--require-hashes",
            "-r", "/r/tmp/T/requirements.txt"])
        self.assertEqual(call["timeout"], 300)
        self.assertEqual(call["env"]["PIP_CONFIG_FILE"], os.devnull)

    def test_test_only_ignore_requires_python_is_a_constructor_argument(self):
        executor = RecordingExecutor()

        self.runner(executor, ignore_requires_python=True).install_wheel("/v", "/q", CHILD)

        argv = executor.calls[0]["argv"]
        self.assertEqual(argv[argv.index("install") + 1], "--ignore-requires-python")

    def test_installed_cli_runs_with_the_verify_timeout_and_no_pip_variable(self):
        executor = RecordingExecutor(ProcessResult(0, "second-brain 0.1.0\n"))

        result = self.runner(executor).run_installed("/r/versions/I/venv", ["--version"], CHILD)

        call = executor.calls[0]
        self.assertEqual(call["argv"], ["/r/versions/I/venv/bin/second-brain", "--version"])
        self.assertEqual(call["timeout"], 60)
        self.assertEqual(result, ProcessResult(0, "second-brain 0.1.0\n"))
        self.assertFalse([k for k in call["env"] if k.startswith("PIP_")])

    def test_timeouts_are_injectable(self):
        executor = RecordingExecutor()

        self.runner(executor, timeouts=Timeouts(venv=1, pip=2, verify=3)).create_venv("/v", CHILD)

        self.assertEqual(executor.calls[0]["timeout"], 1)

    def test_failures_become_build_failed_without_echoing_child_output(self):
        for method, args in (("create_venv", ("/v", CHILD)), ("install_wheel", ("/v", "/q", CHILD))):
            with self.subTest(method=method):
                executor = RecordingExecutor(ProcessResult(2, "secret-output SB_TEST_SECRET=canary"))
                with self.assertRaises(InstallerError) as caught:
                    getattr(self.runner(executor), method)(*args)
                self.assertEqual(caught.exception.code, "build_failed")
                self.assertIn("exit status 2", caught.exception.message)
                self.assertNotIn("canary", caught.exception.message)

    def test_timeout_becomes_build_failed_or_verify_failed(self):
        executor = RecordingExecutor(error=ProcessTimeout())

        with self.assertRaises(InstallerError) as build:
            self.runner(executor).install_wheel("/v", "/q", CHILD)
        with self.assertRaises(InstallerError) as verify:
            self.runner(executor).run_installed("/v", ["--version"], CHILD)

        self.assertEqual((build.exception.code, verify.exception.code), ("build_failed", "verify_failed"))
        self.assertIn("timed out", build.exception.message)


class RealExecutorTest(unittest.TestCase):
    def test_child_sees_exactly_the_allow_listed_environment(self):
        import tempfile
        with tempfile.TemporaryDirectory() as home:
            child = ChildDirs(home=home, tmpdir=home)
            env = build_child_env(PARENT, child, pip=True)
            script = "import json,os,sys;sys.stdout.write(json.dumps(sorted(os.environ)))"

            result = SubprocessExecutor()([sys.executable, "-I", "-c", script], env, 30, home)

        names = json.loads(result.stdout)
        self.assertEqual(result.returncode, 0)
        for forbidden in ("SB_TEST_SECRET", "PIP_INDEX_URL", "PIP_FIND_LINKS", "XDG_CONFIG_HOME", "PYTHONPATH"):
            self.assertNotIn(forbidden, names)
        self.assertLessEqual(set(names), {"PATH", "LANG", "LC_ALL", "HOME", "TMPDIR", "PYTHONDONTWRITEBYTECODE", "PIP_CONFIG_FILE",
                                          "LC_CTYPE", "__CF_USER_TEXT_ENCODING"})

    def test_timeout_kills_the_child_and_raises(self):
        import tempfile
        with tempfile.TemporaryDirectory() as home:
            with self.assertRaises(ProcessTimeout):
                SubprocessExecutor()([sys.executable, "-I", "-c", "import time; time.sleep(60)"], {"PATH": "/usr/bin:/bin"}, 1, home)


if __name__ == "__main__":
    unittest.main()
