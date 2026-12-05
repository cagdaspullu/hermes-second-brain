"""Composition root: the only module that wires concrete adapters to the use cases."""

import os
from dataclasses import dataclass

from hermes_second_brain import __version__
from hermes_second_brain.adapters.filesystem_inspector import FilesystemPathInspector
from hermes_second_brain.adapters.filesystem_source_tree import FilesystemSourceTrees
from hermes_second_brain.adapters.json_presenter import JsonPresenter
from hermes_second_brain.adapters.skill_directory import FilesystemSkillDirectory, XdgProtectedLocations
from hermes_second_brain.adapters.skill_package import PackagedSkill
from hermes_second_brain.adapters.sqlite_index_builder import SqliteIndexBuilder
from hermes_second_brain.adapters.sqlite_index_reader import SqliteIndexReaders
from hermes_second_brain.adapters.text_presenter import TextPresenter
from hermes_second_brain.adapters.toml_config_source import TomlConfigSource
from hermes_second_brain.doctor import fts5_check, run_doctor_with_config
from hermes_second_brain.sqlite_fts5 import SqliteFts5Probe
from hermes_second_brain.usecases.build_index import BuildIndex
from hermes_second_brain.usecases.check_config import CheckConfig
from hermes_second_brain.usecases.install_skill import InstallSkill
from hermes_second_brain.usecases.report_status import ReportStatus
from hermes_second_brain.usecases.scan_source import ScanSource
from hermes_second_brain.usecases.search_notes import SearchNotes

VERSION = __version__


@dataclass(frozen=True)
class Application:
    default_checks: tuple
    check_config: CheckConfig
    report_status: ReportStatus
    build_index: BuildIndex
    search_notes: SearchNotes
    install_skill: InstallSkill

    def run_doctor(self, checks, config_path):
        return run_doctor_with_config(checks, self.check_config, config_path)


def build_application(environment=None):
    environment = os.environ if environment is None else environment
    check_config = CheckConfig(TomlConfigSource(environment), FilesystemPathInspector())
    fts5_probe = SqliteFts5Probe()
    index_readers = SqliteIndexReaders(fts5_probe)
    scan_source = ScanSource(FilesystemSourceTrees())
    return Application(
        default_checks=(fts5_check(fts5_probe),),
        check_config=check_config,
        report_status=ReportStatus(check_config, scan_source, index_readers),
        build_index=BuildIndex(check_config, scan_source, SqliteIndexBuilder(fts5_probe), fts5_probe, VERSION),
        search_notes=SearchNotes(check_config, fts5_probe, index_readers),
        # The only place that creates the write-capable skill directory adapter; it goes to InstallSkill and nowhere else.
        install_skill=InstallSkill(PackagedSkill(), XdgProtectedLocations(environment), FilesystemSkillDirectory()),
    )


def presenter_for(json_mode):
    return JsonPresenter() if json_mode else TextPresenter()
