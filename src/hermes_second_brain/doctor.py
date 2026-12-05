from dataclasses import dataclass

from hermes_second_brain.usecases.check_config import STAGE_CONFIG, CheckConfigRequest


@dataclass(frozen=True)
class CheckResult:
    name: str
    ok: bool
    detail: str


@dataclass(frozen=True)
class DoctorReport:
    results: tuple

    @property
    def ok(self):
        return all(result.ok for result in self.results)


@dataclass(frozen=True)
class DoctorOutcome:
    report: DoctorReport
    configuration: object  # usecases.check_config.ConfigReport

    @property
    def ok(self):
        return self.report.ok


def run_doctor(checks):
    return DoctorReport(tuple(check() for check in checks))


def fts5_check(probe):
    def check():
        availability = probe.probe()
        return CheckResult("fts5", availability.available, availability.detail)

    return check


def _mount_signal(mount_read_only):
    return {True: "yes", False: "no", None: "unknown"}[mount_read_only]


def _config_check_results(configuration):
    if not configuration.configured:
        return ()
    failure = configuration.failure
    if failure and failure.stage == STAGE_CONFIG:
        return (CheckResult("config", False, failure.error.message),)
    config_result = CheckResult("config", True, f"loaded {configuration.config_file}")
    if failure:
        return (config_result, CheckResult("source_root", False, failure.error.message))
    detail = f"{configuration.config.source_root}; read-only mount: {_mount_signal(configuration.source.mount_read_only)}"
    return (config_result, CheckResult("source_root", True, detail))


def run_doctor_with_config(checks, check_config, config_path):
    """Run the given checks and, when a config is discoverable, the config and source_root checks."""
    report = run_doctor(checks)
    configuration = check_config.execute(CheckConfigRequest(config_path))
    return DoctorOutcome(DoctorReport(report.results + _config_check_results(configuration)), configuration)
