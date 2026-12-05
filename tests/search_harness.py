"""A CLI workspace with helpers to index a note tree and run `search` through the real entry point."""

import json
import os
import shutil

from cli_harness import CliWorkspace, run_cli


class SearchWorkspace(CliWorkspace):
    """`self.source` holds the notes, `self.config` is a valid config for it, `self.state` the state dir."""

    def setUp(self):
        super().setUp()
        self.config = self.write_config()

    def replace_notes(self, notes):
        """Make the source tree exactly `notes` ({relative path: text})."""
        shutil.rmtree(self.source)
        for relative, text in notes.items():
            self.write(os.path.join("notes", relative), text)

    def build_index(self, config=None):
        exit_code, _, stderr = run_cli(["index", "--json", "--config", config or self.config], self.environment)
        self.assertEqual((exit_code, stderr), (0, ""))

    def search(self, *args, config=None, json_mode=True):
        argv = ["search", *(["--json"] if json_mode else []), "--config", config or self.config, *args]
        return run_cli(argv, self.environment)

    def search_json(self, *args, config=None):
        exit_code, stdout, stderr = self.search(*args, config=config)
        return exit_code, json.loads(stdout), stderr
