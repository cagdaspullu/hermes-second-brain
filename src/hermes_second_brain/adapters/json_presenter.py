"""JSON presenter: builds the CLI v1 documents (schema_version 1) from use-case responses."""

from hermes_second_brain.adapters.json_document import render_json
from hermes_second_brain.adapters.presentation import Presentation

SCHEMA_VERSION = 1


def _source_view(facts):
    if facts is None:
        return None
    return {
        "exists": facts.exists,
        "is_directory": facts.is_directory,
        "readable": facts.readable,
        "source_writable_by_process": facts.writable_by_process,
        "source_mount_read_only": facts.mount_read_only,
    }


def _config_view(report):
    config = report.config
    return {
        "configured": report.configured,
        "file": report.config_file,
        "config_env_var_consulted": report.environment_consulted,
        "source_root": config.source_root if config else None,
        "state_dir": config.state_dir if config else None,
        "scan": (
            {"exclude": list(config.scan.exclude), "use_default_excludes": config.scan.use_default_excludes}
            if config
            else None
        ),
        "mode": config.mode if config else None,
        "provenance": dict(config.provenance) if config else None,
        "source": _source_view(report.source),
    }


def _status_config_view(response):
    """The shared config block; for `status` its `source` section also carries the scan counts."""
    view = _config_view(response.config)
    view["source"] = {**view["source"], "scan": {"notes": response.scan.notes, "errors": response.scan.errors}}
    return view


def _index_status_view(index):
    view = {"present": index.present, "state": index.state}
    if not index.present:
        return view
    view.update(
        schema_version=index.schema_version,
        built_by_version=index.built_by_version,
        notes=index.notes,
        chunks=index.chunks,
        complete=index.complete,
        added=index.added,
        updated=index.updated,
        deleted=index.deleted,
    )
    return view


def _error_view(error):
    return {"code": error.code.value, "message": error.message}


def _search_result_view(hit):
    return {
        "source_path": hit.source_path,
        "source_sha256": hit.source_sha256,
        "chunk_id": hit.chunk_id,
        "excerpt": hit.excerpt,
        "line_start": hit.line_start,
        "line_end": hit.line_end,
        "rank": hit.rank,
        "score": hit.score,
    }


class JsonPresenter:
    def doctor(self, outcome):
        checks = [{"name": r.name, "ok": r.ok, "detail": r.detail} for r in outcome.report.results]
        document = {
            "schema_version": SCHEMA_VERSION,
            "ok": outcome.ok,
            "checks": checks,
            "config": _config_view(outcome.configuration),
        }
        return Presentation(stdout=render_json(document))

    def status(self, response):
        document = {
            "schema_version": SCHEMA_VERSION,
            "ok": True,
            "config": _status_config_view(response),
            "index": _index_status_view(response.index),
        }
        return Presentation(stdout=render_json(document))

    def index(self, report):
        document = {
            "schema_version": SCHEMA_VERSION,
            "ok": report.complete,
            "notes": report.notes,
            "chunks": report.chunks,
            "complete": report.complete,
            "errors": [{"source_path": e.source_path, "reason": e.reason.value} for e in report.errors],
        }
        if report.error:
            document["error"] = _error_view(report.error)
        return Presentation(stdout=render_json(document))

    def error(self, error):
        document = {
            "schema_version": SCHEMA_VERSION,
            "error": _error_view(error),
        }
        return Presentation(stdout=render_json(document))

    def search(self, response):
        document = {
            "schema_version": SCHEMA_VERSION,
            "query": response.query,
            "backend": response.backend,
            "results": [_search_result_view(hit) for hit in response.hits],
        }
        return Presentation(stdout=render_json(document))

    def install_skill(self, response):
        document = {
            "schema_version": SCHEMA_VERSION,
            "ok": True,
            "action": response.action,
            "dry_run": response.dry_run,
            "skill_file": response.skill_file,
            "sha256": response.sha256,
            "created_dir": response.created_dir,
            "warnings": [{"code": warning.code, "message": warning.message} for warning in response.warnings],
        }
        return Presentation(stdout=render_json(document))
