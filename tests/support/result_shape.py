"""Strict shape validation of the `search --json` documents (docs/CLI_CONTRACT_V1.md): exact keys, order and types.

Each function returns a list of human-readable problems; an empty list means the value is well formed.
"""

import re

from hermes_second_brain.domain.errors import ErrorCode

DOCUMENT_KEYS = ["schema_version", "query", "backend", "results"]
RESULT_KEYS = ["source_path", "source_sha256", "chunk_id", "excerpt", "line_start", "line_end", "rank", "score"]
ERROR_DOCUMENT_KEYS = ["schema_version", "error"]
ERROR_KEYS = ["code", "message"]
BACKEND = "sqlite-fts5"
MAX_EXCERPT_CODE_POINTS = 600

_SHA256 = re.compile(r"[0-9a-f]{64}")
_CHUNK_ID = re.compile(r"[0-9a-f]{32}")


def _is_int(value):
    return type(value) is int


def _is_text(value):
    return type(value) is str


def _key_problems(label, value, expected):
    if not isinstance(value, dict):
        return [f"{label} is not an object"]
    keys = list(value)
    problems = [f"{label} lacks key {key}" for key in expected if key not in keys]
    problems += [f"{label} has unexpected key {key}" for key in keys if key not in expected]
    if not problems and keys != expected:
        problems.append(f"{label} keys are in the order {keys}, expected {expected}")
    return problems


def _path_problems(path):
    if not _is_text(path) or not path:
        return ["source_path is not a non-empty string"]
    if path.startswith("/") or ".." in path.split("/"):
        return [f"source_path {path!r} is absolute or leaves the source root"]
    return []


def _pattern_problem(name, value, pattern):
    return [] if _is_text(value) and pattern.fullmatch(value) else [f"{name} is not {pattern.pattern}"]


def _line_problems(result):
    start, end = result["line_start"], result["line_end"]
    if not (_is_int(start) and _is_int(end)):
        return ["line_start and line_end must be integers"]
    return [] if 1 <= start <= end else [f"line range {start}-{end} is not 1 <= start <= end"]


def _excerpt_problems(excerpt):
    if not _is_text(excerpt) or not excerpt:
        return ["excerpt is not a non-empty string"]
    if len(excerpt) > MAX_EXCERPT_CODE_POINTS:
        return [f"excerpt is longer than {MAX_EXCERPT_CODE_POINTS} code points"]
    return []


def _rank_and_score_problems(result):
    problems = []
    if not _is_int(result["rank"]) or result["rank"] < 1:
        problems.append("rank is not an integer >= 1")
    if type(result["score"]) is not float:
        problems.append("score is not a float")
    return problems


def result_problems(result):
    problems = _key_problems("result", result, RESULT_KEYS)
    if problems:
        return problems
    return (
        _path_problems(result["source_path"])
        + _pattern_problem("source_sha256", result["source_sha256"], _SHA256)
        + _pattern_problem("chunk_id", result["chunk_id"], _CHUNK_ID)
        + _excerpt_problems(result["excerpt"])
        + _line_problems(result)
        + _rank_and_score_problems(result)
    )


def _results_problems(results):
    if not isinstance(results, list):
        return ["results is not an array"]
    problems = []
    for position, result in enumerate(results, start=1):
        problems += [f"results[{position}]: {problem}" for problem in result_problems(result)]
        if isinstance(result, dict) and result.get("rank") != position:
            problems.append(f"results[{position}] has rank {result.get('rank')!r}, expected {position}")
    return problems


def document_problems(document):
    problems = _key_problems("document", document, DOCUMENT_KEYS)
    if problems:
        return problems
    if document["schema_version"] != 1 or not _is_int(document["schema_version"]):
        problems.append("schema_version is not 1")
    if not _is_text(document["query"]):
        problems.append("query is not a string")
    if document["backend"] != BACKEND:
        problems.append(f"backend is not {BACKEND!r}")
    return problems + _results_problems(document["results"])


def error_document_problems(document):
    problems = _key_problems("error document", document, ERROR_DOCUMENT_KEYS)
    if problems:
        return problems
    if document["schema_version"] != 1 or not _is_int(document["schema_version"]):
        problems.append("schema_version is not 1")
    error_problems = _key_problems("error", document["error"], ERROR_KEYS)
    if error_problems:
        return problems + error_problems
    error = document["error"]
    if error["code"] not in {code.value for code in ErrorCode}:
        problems.append(f"error code {error['code']!r} is unknown")
    if not _is_text(error["message"]):
        problems.append("error message is not a string")
    return problems
