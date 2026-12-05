"""The `textscan` command (contract 6) and `classify-check` (contract 6.1). Read-only on the scanned tree.

Decisions where the contract text leaves room (each one is pinned by a test):
- A rule gives at most one hit per line (the hit_id has no match offset); `url_hosts` counts every URL match.
- Masking is applied to the whole line before the excerpt is cut at 120 characters, and the masked line is the
  excerpt of EVERY hit on that line: a secret, an e-mail address or a user term never leaks through the excerpt of
  another rule. Where masked parts overlap, the stronger mask wins: secret, then user term, then e-mail.
- The facts text of an F1 or M1 hit stands in for the stripped line in its hit_id.
- `non_ascii_chars` of an F1 hit counts the content that was scanned (text of at most 2 MiB); for other files it is 0.
- `skipped_large` lists text files above 2 MiB; a binary file is never content-scanned and only gets its M1 hit.
- The E1 pattern is run around each "@" only (see email_spans): the plain pattern needs time quadratic in the
  length of a long run of local-part characters, which a very long line would turn into minutes.
"""

import hashlib
import json
import os
import re
import sys
from collections import namedtuple

from . import kinds, limits, manifest, output, walk

Rule = namedtuple("Rule", ["id", "category", "pattern", "regex"])

# (id, category, pattern text). The pattern texts are the contract text; a test compares them character by character.
_REGEX_TABLE = (
    ("N1_copyright", "notice", r"(?i)\bcopyright\b|©|\(c\)\s*(?:19|20)\d\d"),
    ("N2_all_rights", "notice", r"(?i)\ball rights reserved\b"),
    ("N3_spdx", "notice", r"(?i)spdx-(?:license-identifier|filecopyrighttext|filecontributor)"),
    ("N4_licence_grant", "notice",
     r"(?i)\blicensed under\b|permission is hereby granted|without warranty of any kind"
     r"|this program is free software|redistribution and use in source"),
    ("L1_licence_name", "licence",
     r"\b(?:AGPL|LGPL|GPL|MPL|EUPL|CDDL|EPL)(?:-?[0-9](?:\.[0-9])?)?(?:-only|-or-later|\+)?\b"
     r"|(?i:\b(?:apache license|apache-2\.0|mit license|bsd[- ][23]-clause|mozilla public license"
     r"|creative commons|cc-by|unlicense|isc license|mit-0)\b)"),
    ("L2_mit_word", "licence", r"\bMIT\b"),
    ("L3_licence_word", "licence", r"(?i)\blicen[cs](?:e|es|ed|ing)\b"),
    ("U1_url", "url", r"""https?://[^\s<>"')\]]+"""),
    ("S1_private_key", "secret", r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
    ("S2_aws_key_id", "secret", r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b"),
    ("S3_github_token", "secret", r"\bgh[pousr]_[A-Za-z0-9]{30,}\b|\bgithub_pat_[A-Za-z0-9_]{30,}\b"),
    ("S4_slack_token", "secret", r"\bxox[abprs]-[A-Za-z0-9-]{10,}\b"),
    ("S5_jwt", "secret", r"\beyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\b"),
    ("S6_assigned_secret", "secret",
     r"""(?i)\b(?:api[_-]?key|secret|token|passw(?:or)?d|bearer|authorization)\b\s*[:=]\s*["'][^"'\s]{8,}["']"""),
    ("S7_long_hex", "secret", r"\b[0-9a-fA-F]{40,}\b"),
    ("S8_sk_style_key", "secret", r"\bsk-[A-Za-z0-9_-]{20,}\b"),
    ("E1_email", "personal_data", r"[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}"),
    ("P1_abs_path", "path",
     r"""(?<![A-Za-z0-9_.])/(?:Users|home|root|srv|mnt|opt|Volumes|var/lib)/[^\s"'`)\]]*|\b[A-Za-z]:\\+Users\\+"""),
)
_TERM_TEXT = "each non-empty, non-# line of --terms-file is a case-insensitive substring"
_FIXTURE_TEXT = ("any file with a directory component (case-insensitive) in "
                 "fixtures fixture testdata test_data samples golden")
_NON_TEXT_TEXT = "every binary file and every symlink"

RULES = tuple(
    [Rule(rule_id, category, pattern, re.compile(pattern)) for rule_id, category, pattern in _REGEX_TABLE]
    + [
        Rule("T1_user_term", "term", _TERM_TEXT, None),
        Rule("F1_fixture_file", "fixture", _FIXTURE_TEXT, None),
        Rule("M1_non_text_file", "non_text", _NON_TEXT_TEXT, None),
    ]
)
RULE_IDS = tuple(rule.id for rule in RULES)
REGEX_RULES = tuple(rule for rule in RULES if rule.regex is not None)
SECRET_IDS = frozenset(rule.id for rule in RULES if rule.category == "secret")
EMAIL_ID = "E1_email"
URL_ID = "U1_url"
TERM_ID = "T1_user_term"
HOST_MASK_IDS = SECRET_IDS | {TERM_ID}  # an e-mail mask keeps the domain, so it never hides a host
FIXTURE_ID = "F1_fixture_file"
NON_TEXT_ID = "M1_non_text_file"
_EMAIL_REGEX = next(rule.regex for rule in RULES if rule.id == EMAIL_ID)

MAX_CONTENT_BYTES = limits.MAX_CONTENT_BYTES
EXCERPT_LIMIT = 120
HIT_ID_LENGTH = 10
SECRET_KEEP = 4
MASK_ELLIPSIS = "\u2026"
TERM_EXCERPT = "[term hit]"
FIXTURE_DIRS = frozenset(("fixtures", "fixture", "testdata", "test_data", "samples", "golden"))
EMPTY_HOST = "(empty)"
MASKED_HOST = "(masked)"
CHANGED_ERRNO = "CHANGED"
# An address is at most 254 characters long (RFC 5321); the windows keep the E1 search linear.
EMAIL_LOCAL_WINDOW = 256
EMAIL_DOMAIN_WINDOW = 260

_PRIORITY_EMAIL, _PRIORITY_TERM, _PRIORITY_SECRET = 1, 2, 3
_HOST_END = re.compile(r"[/?#\\]")  # a backslash is not a host character: it ends the host in source text such as "...\n"
RESULT_KEYS = (
    "rules", "scanned_files", "skipped_large", "unreadable", "hits", "groups", "rule_counts", "url_hosts",
    "terms_count", "tree_digest",
)


def path_key(text):
    return text.encode("utf-8")


# ---- rule evaluation ----

def email_spans(line):
    """Spans of E1 matches. The same result as finditer for any address of at most 254 characters, in linear time."""
    spans = []
    at = line.find("@")
    position = 0
    while at >= 0:
        start = max(position, at - EMAIL_LOCAL_WINDOW)
        found = _EMAIL_REGEX.search(line, start, min(len(line), at + 1 + EMAIL_DOMAIN_WINDOW))
        if found is None:
            at = line.find("@", at + 1)
            continue
        spans.append(found.span())
        position = found.end()
        at = line.find("@", position)
    return spans


def url_host(url):
    """Lower-case host of a U1 match: no scheme, user info, port or trailing sentence punctuation."""
    rest = url.split("://", 1)[1]
    authority = _HOST_END.split(rest, 1)[0]
    if "@" in authority:
        authority = authority.rsplit("@", 1)[1]
    if authority.startswith("["):
        host = authority[1:].split("]", 1)[0]
    else:
        host = authority.split(":", 1)[0]
    host = host.rstrip(".,;!?").lower()
    return host or EMPTY_HOST


def _mask_text(text, priority):
    if priority == _PRIORITY_SECRET:
        return text[:SECRET_KEEP] + MASK_ELLIPSIS + "[len=%d]" % len(text)
    if priority == _PRIORITY_TERM:
        return TERM_EXCERPT
    return text[0] + "***@" + text.partition("@")[2]


def mask_line(line, matches):
    """The line with every secret, user term and e-mail address replaced by its mask (matches: rule id -> spans)."""
    marks = []
    for rule_id, spans in matches.items():
        if rule_id in SECRET_IDS:
            priority = _PRIORITY_SECRET
        elif rule_id == TERM_ID:
            priority = _PRIORITY_TERM
        elif rule_id == EMAIL_ID:
            priority = _PRIORITY_EMAIL
        else:
            continue
        marks.extend((start, end, priority) for start, end in spans)
    marks.sort()
    merged = []
    for start, end, priority in marks:
        if merged and start < merged[-1][1]:
            merged[-1][1] = max(merged[-1][1], end)
            merged[-1][2] = max(merged[-1][2], priority)
        else:
            merged.append([start, end, priority])
    pieces, cursor = [], 0
    for start, end, priority in merged:
        pieces.append(line[cursor:start])
        pieces.append(_mask_text(line[start:end], priority))
        cursor = end
    pieces.append(line[cursor:])
    return "".join(pieces)


def make_hit(rule_id, path, line, stripped, excerpt):
    text = "%s|%s|%d|%s" % (rule_id, path, line, stripped)
    digest = hashlib.sha256(text.encode("utf-8")).hexdigest()
    return {"hit_id": "H" + digest[:HIT_ID_LENGTH], "rule": rule_id, "path": path, "line": line, "excerpt": excerpt}


def scan_text(path, text, term_matcher=None):
    """(hits, url host counts) of one text: one hit per rule and line; hits are in line order."""
    hits, hosts = [], {}
    for number, raw in enumerate(text.split("\n"), 1):
        line = raw.strip()
        if not line:
            continue
        matches = {}
        for rule in REGEX_RULES:
            if rule.id == EMAIL_ID:
                spans = email_spans(line)
            else:
                spans = [found.span() for found in rule.regex.finditer(line)]
            if spans:
                matches[rule.id] = spans
        if term_matcher is not None:
            spans = [found.span() for found in term_matcher.finditer(line)]
            if spans:
                matches[TERM_ID] = spans
        if not matches:
            continue
        excerpt = mask_line(line, matches)[:EXCERPT_LIMIT]
        for rule_id in sorted(matches):
            hits.append(make_hit(rule_id, path, number, line, TERM_EXCERPT if rule_id == TERM_ID else excerpt))
        masked_spans = [span for rule_id, spans in matches.items() if rule_id in HOST_MASK_IDS for span in spans]
        for start, end in matches.get(URL_ID, ()):
            if any(low < end and start < high for low, high in masked_spans):
                host = MASKED_HOST  # never derived from text that the excerpts mask
            else:
                host = url_host(line[start:end])
            hosts[host] = hosts.get(host, 0) + 1
    return hits, hosts


# ---- terms ----

def parse_terms(text):
    """The terms of a terms file: stripped lines that are neither empty nor comments (# at the start)."""
    terms = []
    for raw in text.lstrip("\ufeff").split("\n"):
        term = raw.strip()
        if term and not term.startswith("#"):
            terms.append(term)
    return terms


def build_term_matcher(terms):
    """One case-insensitive substring matcher for all terms, or None when there are none."""
    if not terms:
        return None
    ordered = sorted(set(terms), key=lambda term: (-len(term), term))
    return re.compile("|".join(re.escape(term) for term in ordered), re.IGNORECASE)


def read_terms_file(path):
    """The terms of --terms-file. A file that cannot be used is a refusal; the message never names the path."""
    try:
        with open(path, "rb") as handle:
            data = handle.read(MAX_CONTENT_BYTES + 1)
    except OSError as error:
        raise walk.Refusal("--terms-file cannot be read: %s" % walk.errno_name(error))
    if len(data) > MAX_CONTENT_BYTES:
        raise walk.Refusal("--terms-file is larger than 2 MiB")
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError:
        raise walk.Refusal("--terms-file is not UTF-8 text")
    return parse_terms(text)


# ---- tree scan ----

def is_fixture_path(path):
    """True when a directory component of the path (not the file name) is a fixture directory name."""
    return any(part.lower() in FIXTURE_DIRS for part in path.split("/")[:-1])


def _read_text(root, record):
    """(text, None) or (None, errno name) for a text file the walk has already read once."""
    try:
        with walk.open_file(os.path.join(root, record.path)) as handle:
            data = handle.read(MAX_CONTENT_BYTES + 1)
    except OSError as error:
        return None, walk.errno_name(error)
    if len(data) != record.size:
        return None, CHANGED_ERRNO
    try:
        return data.decode("utf-8"), None
    except UnicodeDecodeError:
        return None, CHANGED_ERRNO


def _symlink_size(root, path):
    try:
        return os.lstat(os.path.join(root, path)).st_size, None
    except OSError as error:
        return 0, walk.errno_name(error)


def build_groups(hits):
    """One group per (rule, path) of the sorted hits, sorted by (path, rule)."""
    members = {}
    for hit in hits:
        members.setdefault((hit["path"], hit["rule"]), []).append(hit)
    groups = []
    for path, rule in sorted(members, key=lambda key: (path_key(key[0]), key[1])):
        items = members[(path, rule)]
        ids = ",".join(sorted(item["hit_id"] for item in items))
        groups.append({
            "group_id": "%s|%s" % (rule, path),
            "rule": rule,
            "path": path,
            "count": len(items),
            "first_line": min(item["line"] for item in items),
            "hit_ids_digest": hashlib.sha256(ids.encode("ascii")).hexdigest(),
        })
    return groups


def build_result(root, terms=()):
    walked = walk.walk_tree(root)
    matcher = build_term_matcher(terms)
    hits, hosts, skipped_large = [], {}, []
    unreadable = [{"path": entry.path, "errno": entry.errno} for entry in walked.unreadable]
    scanned = 0
    for record in walked.files:
        non_ascii = 0
        if record.kind == kinds.KIND_TEXT:
            if record.size > MAX_CONTENT_BYTES:
                skipped_large.append({"path": record.path, "size": record.size})
            else:
                text, problem = _read_text(root, record)
                if problem is not None:
                    unreadable.append({"path": record.path, "errno": problem})
                else:
                    scanned += 1
                    found, found_hosts = scan_text(record.path, text, matcher)
                    hits.extend(found)
                    for host, count in found_hosts.items():
                        hosts[host] = hosts.get(host, 0) + count
                    non_ascii = len(text) - len(text.encode("ascii", "ignore"))
        if is_fixture_path(record.path):
            facts = "size=%d lines=%d non_ascii_chars=%d" % (record.size, record.lines or 0, non_ascii)
            hits.append(make_hit(FIXTURE_ID, record.path, 1, facts, facts))
        if record.kind == kinds.KIND_BINARY:
            facts = "kind=%s size=%d" % (record.kind, record.size)
            hits.append(make_hit(NON_TEXT_ID, record.path, 0, facts, facts))
    for entry in walked.symlinks:
        size, problem = _symlink_size(root, entry.path)
        if problem is not None:
            unreadable.append({"path": entry.path, "errno": problem})
        facts = "kind=%s size=%d" % (kinds.KIND_SYMLINK, size)
        hits.append(make_hit(NON_TEXT_ID, entry.path, 0, facts, facts))
    hits.sort(key=lambda hit: (path_key(hit["path"]), hit["line"], hit["rule"]))
    unreadable.sort(key=lambda item: path_key(item["path"]))
    counts = {rule_id: 0 for rule_id in RULE_IDS}
    for hit in hits:
        counts[hit["rule"]] += 1
    entries = [{"path": record.path, "sha256": record.sha256} for record in walked.files]
    return {
        "rules": [{"id": rule.id, "category": rule.category, "pattern": rule.pattern} for rule in RULES],
        "scanned_files": scanned,
        "skipped_large": skipped_large,
        "unreadable": unreadable,
        "hits": hits,
        "groups": build_groups(hits),
        "rule_counts": counts,
        "url_hosts": {host: hosts[host] for host in sorted(hosts)},
        "terms_count": len(terms),
        "tree_digest": manifest.compute_tree_digest(entries),
    }


def build_envelope(root, terms=None):
    """The output envelope; terms is None without --terms-file, else the list of terms read from it."""
    inputs = {"root": manifest.root_label(root), "terms_file": terms is not None}
    return output.build_envelope("textscan", inputs, build_result(root, terms or ()))


def run(args):
    """Entry point registered in cli.HANDLERS: check the paths, scan, write, print one line per file."""
    root = walk.check_root(args.root)
    out = walk.check_out(args.out, [root])
    terms = read_terms_file(args.terms_file) if args.terms_file is not None else None
    envelope = build_envelope(root, terms)
    output.print_lines(output.write_outputs(out, "textscan", envelope))
    return 0


# ---- classification check (contract 6.1) ----

EXIT_UNREADABLE = 2
EXIT_INCOMPLETE = 4
CLASSIFICATION_SCHEMA = "sb-provenance/classification/1"
CLASSES = (
    "SCANNER_DEFINITION", "POLICY_TEXT", "DOC_REFERENCE_URL", "SYNTHETIC_FIXTURE", "TEST_VECTOR", "DIGEST",
    "ENVIRONMENT_PATH_IN_DOC", "THIRD_PARTY_TEXT", "PERSONAL_DATA", "SECRET", "UNSURE",
)
FINDING_CLASSES = CLASSES[-4:]
REASON_LIMIT = 300
MAX_INPUT_BYTES = 256 * 1024 * 1024
ENTRY_KEYS = frozenset(("class", "reason"))
TOKEN_NOT_OBJECT = "(not a json object)"
TOKEN_SCHEMA = "(schema)"
TOKEN_GROUPS = "(groups)"
TOKEN_DUPLICATE = "(duplicate key) "


class InputError(Exception):
    """An input file of classify-check cannot be used (exit 2)."""


def _read_input(label, path):
    try:
        with open(path, "rb") as handle:
            data = handle.read(MAX_INPUT_BYTES + 1)
    except OSError as error:
        raise InputError("%s cannot be read: %s" % (label, walk.errno_name(error)))
    if len(data) > MAX_INPUT_BYTES:
        raise InputError("%s is larger than %d bytes" % (label, MAX_INPUT_BYTES))
    return data


def load_scan(raw):
    """(content_digest, group ids) of a textscan JSON; anything else is an InputError."""
    try:
        scan = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, ValueError, RecursionError):
        raise InputError("--scan is not a JSON file")
    if not isinstance(scan, dict) or scan.get("command") != "textscan":
        raise InputError("--scan is not a textscan output")
    digest, result = scan.get("content_digest"), scan.get("result")
    if not isinstance(digest, str) or not isinstance(result, dict) or not isinstance(result.get("groups"), list):
        raise InputError("--scan is not a textscan output")
    ids = []
    for group in result["groups"]:
        if not isinstance(group, dict) or not isinstance(group.get("group_id"), str):
            raise InputError("--scan is not a textscan output")
        ids.append(group["group_id"])
    return digest, ids


def _parse_classification(raw):
    """(document or None, duplicated keys). A duplicated key is only visible through object_pairs_hook."""
    duplicates = []

    def hook(pairs):
        seen = {}
        for key, value in pairs:
            if key in seen:
                duplicates.append(key)
            seen[key] = value
        return seen

    try:
        document = json.loads(raw.decode("utf-8"), object_pairs_hook=hook)
    except (UnicodeDecodeError, ValueError, RecursionError):
        return None, duplicates
    return (document if isinstance(document, dict) else None), duplicates


def _entry_is_valid(entry):
    if not isinstance(entry, dict) or set(entry) != ENTRY_KEYS:
        return False
    group_class, reason = entry["class"], entry["reason"]
    if not isinstance(group_class, str) or group_class not in CLASSES:
        return False
    return isinstance(reason, str) and reason.strip() != "" and len(reason) <= REASON_LIMIT


def check_classification(scan_digest, group_ids, raw):
    """The verdict dict of contract 6.1 for the classification file bytes `raw` against a scan."""
    document, duplicates = _parse_classification(raw)
    invalid, entries, digest_ok = set(), {}, False
    if document is None:
        invalid.add(TOKEN_NOT_OBJECT)
    else:
        if document.get("schema") != CLASSIFICATION_SCHEMA:
            invalid.add(TOKEN_SCHEMA)
        found_digest = document.get("scan_content_digest")
        digest_ok = isinstance(found_digest, str) and found_digest == scan_digest
        if isinstance(document.get("groups"), dict):
            entries = document["groups"]
        else:
            invalid.add(TOKEN_GROUPS)
    repeated = {key for key in duplicates if "|" in key}
    for key in duplicates:
        invalid.add(key if key in repeated else TOKEN_DUPLICATE + key)
    known = set(group_ids)
    counts = {name: 0 for name in CLASSES}
    findings = []
    for group_id, entry in entries.items():
        if group_id in repeated:
            continue
        if not _entry_is_valid(entry):
            invalid.add(group_id)
        elif group_id in known:
            counts[entry["class"]] += 1
            if entry["class"] in FINDING_CLASSES:
                findings.append(group_id)
    missing = sorted(known - set(entries))
    unknown = sorted(set(entries) - known)
    verdict = {
        "complete": not missing and not unknown and not invalid and digest_ok,
        "missing": missing,
        "unknown": unknown,
        "invalid": sorted(invalid),
        "digest_ok": digest_ok,
        "class_counts": counts,
        "findings": sorted(findings),
    }
    return verdict


def canonical_line(verdict):
    return json.dumps(verdict, sort_keys=True, separators=(",", ":"), ensure_ascii=True) + "\n"


def run_classify_check(args):
    """Entry point registered in cli.HANDLERS: one JSON line on stdout; writes nothing."""
    try:
        scan_raw = _read_input("--scan", args.scan)
        classification_raw = _read_input("--classification", args.classification)
        digest, group_ids = load_scan(scan_raw)
    except InputError as problem:
        sys.stderr.write("sb_provenance: classify-check: %s\n" % problem)
        return EXIT_UNREADABLE
    verdict = check_classification(digest, group_ids, classification_raw)
    sys.stdout.write(canonical_line(verdict))
    sys.stdout.flush()
    return 0 if verdict["complete"] else EXIT_INCOMPLETE
