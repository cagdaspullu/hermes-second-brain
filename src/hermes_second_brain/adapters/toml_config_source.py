"""ConfigSource adapter: locates and parses the TOML config file (stdlib `tomllib`)."""

import errno
import os
import re
import stat
import tomllib

from hermes_second_brain.domain.errors import ErrorCode, SecondBrainError
from hermes_second_brain.usecases.ports import ConfigLocation

CONFIG_ENV_VAR = "SECOND_BRAIN_CONFIG"
APP_DIR = "second-brain"
_TOML_POSITION = re.compile(r"\(at line (\d+), column (\d+)\)")


def _invalid(message):
    return SecondBrainError(ErrorCode.CONFIG_INVALID, message)


def _open_regular_file(path):
    """Open for binary reading without ever blocking: a named pipe or device is refused, not waited on."""
    descriptor = os.open(path, os.O_RDONLY | os.O_NONBLOCK)
    try:
        if not stat.S_ISREG(os.fstat(descriptor).st_mode):
            raise OSError(errno.EINVAL, "not a regular file")
    except BaseException:
        os.close(descriptor)
        raise
    return os.fdopen(descriptor, "rb")


class TomlConfigSource:
    def __init__(self, environment, expanduser=os.path.expanduser):
        self._environment = environment
        self._expanduser = expanduser

    def locate(self, explicit_path):
        if explicit_path is not None:
            return ConfigLocation(os.path.abspath(explicit_path), environment_consulted=False)
        from_environment = self._environment.get(CONFIG_ENV_VAR, "")
        if from_environment:
            return ConfigLocation(os.path.abspath(from_environment), environment_consulted=True)
        return ConfigLocation(self._existing_default_file(), environment_consulted=True)

    def default_state_dir(self):
        base = self._xdg_base("XDG_STATE_HOME", "~/.local/state")
        return None if base is None else os.path.join(base, APP_DIR)

    def read(self, path):
        try:
            with _open_regular_file(path) as config_file:
                return tomllib.load(config_file)
        except FileNotFoundError:
            raise _invalid("config file not found") from None
        except tomllib.TOMLDecodeError as error:
            raise _invalid(f"config file is not valid TOML{self._position_of(error)}") from None
        except UnicodeDecodeError:
            raise _invalid("config file is not valid UTF-8") from None
        except OSError as error:
            raise _invalid(f"config file could not be read ({error.strerror})") from None

    def _existing_default_file(self):
        base = self._xdg_base("XDG_CONFIG_HOME", "~/.config")
        if base is None:
            return None
        path = os.path.join(base, APP_DIR, "config.toml")
        return path if os.path.lexists(path) else None

    def _xdg_base(self, variable, home_relative_default):
        """XDG rule: an absolute variable wins; otherwise the home default, None if home is unknown."""
        value = self._environment.get(variable, "")
        if os.path.isabs(value):
            return value
        expanded = self._expanduser(home_relative_default)
        return expanded if os.path.isabs(expanded) else None

    @staticmethod
    def _position_of(error):
        """Line and column only, never the offending text; newer interpreters expose them as attributes."""
        line, column = getattr(error, "lineno", None), getattr(error, "colno", None)
        if line is None or column is None:
            match = _TOML_POSITION.search(str(error))
            line, column = match.groups() if match else (None, None)
        return "" if line is None else f" (line {line}, column {column})"
