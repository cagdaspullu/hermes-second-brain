"""The `sample` command (contract 8): a deterministic sample of distinctive text for an open-web spot check.

Read-only on the scanned tree. Decisions where the contract text leaves room (each one is pinned by a test):
- Scope: a text file of at most 2 MiB whose path ends in exactly `.py` under `src/ installer/ processing/ scripts/`,
  or ends in exactly `.md` under `docs/` but not under `docs/provenance/`. `tests/` and `provenance/` are outside the
  scope because they are not in the list. Symlinks are never followed.
- Words are the pieces of `str.split()`; a text is measured after `strip()`. The text of a string candidate is its
  stripped value (a docstring is a string); every Constant below an f-string (JoinedStr), at any depth, is no candidate.
- An identifier is the name of a function (also async, also a method or a nested function), a class, or a module-level
  constant (an upper-case name assigned directly in the module body). It must have at least 3 NON-EMPTY parts between
  underscores. It is a candidate when the name has exactly one definition site in all scanned code (a function and a
  constant with the same name are two sites).
- A Markdown paragraph is a run of lines that are not blank, not a fence, a heading (ATX or setext), a table row or
  a horizontal rule; every list item starts a text with its marker removed (the lines that follow a list item
  without a blank line continue it) and a block quote marker is removed. A fence is closed by a line of the same
  character, at least as long as the opening one.
  Indented code blocks are not recognised. A paragraph is joined with single spaces and split into sentences after
  `.`, `!` or `?` followed by white space; a sentence starts on the line where its first character stands.
- A table row is a line that starts or ends with `|`, or a delimiter row such as `--- | :---:` (the line above a
  delimiter row is its header row), or any line between such a row and the next blank line.
- A backslash path is a backslash between two path characters (letters, digits, `_ . ~ -`), a drive letter with a
  backslash (`C:\\`) or a UNC start (two backslashes and a name). A hex digest is a text of at least 32 characters in
  which, after removing white space, `:` and `-`, only hexadecimal digits remain.
- The first matching reason, in the order of the contract list and then backslash path and hex digest, is the only
  reason counted for a dropped candidate.
- Candidates with the same kind and text are one candidate (the one with the first path, then the first line, in
  the order of the UTF-8 bytes of the path); the number of removed copies is reported.
- `length` is the number of characters of the whole text, `query` the text cut at 100 characters at the last space
  that lies within the first 100 characters (the white space before the cut is removed; without such a space, a
  hard cut at 100). Only the space character is a cut point. An identifier is its own query.
- A lone surrogate in a string is hashed with `surrogatepass`; the JSON output escapes it.
"""

import ast
import bisect
import hashlib
import os
import re
import warnings

from . import kinds, limits, manifest, output, textscan, walk

KINDS = ("string", "identifier", "doc_sentence")
QUOTAS = {"string": 15, "identifier": 15, "doc_sentence": 10}

PYTHON_PREFIXES = ("src/", "installer/", "processing/", "scripts/")
MARKDOWN_PREFIX = "docs/"
MARKDOWN_EXCLUDED_PREFIX = "docs/provenance/"
SCOPE_PYTHON = "python"
SCOPE_MARKDOWN = "markdown"

STRING_MIN_CHARS = 60
STRING_MIN_WORDS = 6
IDENTIFIER_MIN_CHARS = 18
IDENTIFIER_MIN_PARTS = 3
SENTENCE_MIN_CHARS = 80
QUERY_LIMIT = 100
HEX_DIGEST_MIN = 32

DROP_RULE_IDS = (
    "N1_copyright", "N2_all_rights", "N3_spdx", "N4_licence_grant", "L1_licence_name", "L2_mit_word",
    "S1_private_key", "S2_aws_key_id", "S3_github_token", "S4_slack_token", "S5_jwt", "S6_assigned_secret",
    "S7_long_hex", "S8_sk_style_key", "E1_email", "P1_abs_path", "U1_url",
)
REASON_BACKSLASH = "backslash_path"
REASON_HEX = "hex_digest"
DROP_REASONS = DROP_RULE_IDS + (REASON_BACKSLASH, REASON_HEX)

MAX_CONTENT_BYTES = limits.MAX_CONTENT_BYTES
CHANGED_ERRNO = "CHANGED"
RESULT_KEYS = (
    "tree_digest", "scope", "scanned_files", "skipped_large", "unreadable", "parse_failures", "candidates_found",
    "duplicates_removed", "dropped", "dropped_by_kind", "candidates_kept", "quotas", "sample",
)

_RULES_BY_ID = {rule.id: rule for rule in textscan.REGEX_RULES}
_DROP_RULES = tuple(_RULES_BY_ID[rule_id] for rule_id in DROP_RULE_IDS)
_BACKSLASH_PATH = re.compile(r"[\w.~-]\\[\w.~-]|\b[A-Za-z]:\\|\\\\[\w.~-]")
_HEX_SEPARATORS = re.compile(r"[\s:\-]")
_HEX_DIGITS = re.compile(r"[0-9a-fA-F]+")
_CONSTANT_NAME = re.compile(r"[A-Z][A-Z0-9_]*")

_FENCE = re.compile(r"^\s*(`{3,}|~{3,})")
_ATX_HEADING = re.compile(r"^\s{0,3}#{1,6}(?:\s|$)")
_SETEXT_UNDERLINE = re.compile(r"^\s{0,3}(?:=+|-{2,})\s*$")
_RULE_LINE = re.compile(r"^\s{0,3}(?:(?:\*\s*){3,}|(?:_\s*){3,}|(?:-\s*){3,})$")
_TABLE_DELIMITER = re.compile(r"^\s*:?-+:?\s*(?:\|\s*:?-+:?\s*)+\|?\s*$")
_LIST_ITEM = re.compile(r"^\s*(?:[-*+]|\d{1,9}[.)])\s+")
_QUOTE = re.compile(r"^\s{0,3}>\s?")
_SENTENCE_END = re.compile(r"(?<=[.!?])\s+")


# ---- scope ----

def scope_of(path):
    """SCOPE_PYTHON or SCOPE_MARKDOWN when the path is sampled, else None."""
    if path.endswith(".py") and path.startswith(PYTHON_PREFIXES):
        return SCOPE_PYTHON
    if path.endswith(".md") and path.startswith(MARKDOWN_PREFIX) and not path.startswith(MARKDOWN_EXCLUDED_PREFIX):
        return SCOPE_MARKDOWN
    return None


# ---- python candidates ----

def iter_nodes(root):
    """Every node of a syntax tree, parents before children (an explicit stack, no recursion)."""
    stack = [root]
    while stack:
        node = stack.pop()
        yield node
        stack.extend(reversed(list(ast.iter_child_nodes(node))))


def parse(text):
    """The syntax tree of Python source text (a byte order mark is ignored); never compiles or runs anything."""
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        return ast.parse(text[1:] if text.startswith("\ufeff") else text)


def word_count(text):
    return len(text.split())


def string_candidates(tree):
    """[(line, text)] of every string Constant that is not part of an f-string and is long enough."""
    inside = set()
    for node in iter_nodes(tree):
        if isinstance(node, ast.JoinedStr):
            inside.update(id(part) for part in iter_nodes(node))
    found = []
    for node in iter_nodes(tree):
        if isinstance(node, ast.Constant) and isinstance(node.value, str) and id(node) not in inside:
            text = node.value.strip()
            if len(text) >= STRING_MIN_CHARS and word_count(text) >= STRING_MIN_WORDS:
                found.append((node.lineno, text))
    return found


def is_constant_name(name):
    return _CONSTANT_NAME.fullmatch(name) is not None


def identifier_qualifies(name):
    return len(name) >= IDENTIFIER_MIN_CHARS and len([part for part in name.split("_") if part]) >= IDENTIFIER_MIN_PARTS


def _target_names(target):
    if isinstance(target, ast.Name):
        yield target.id
    elif isinstance(target, (ast.Tuple, ast.List)):
        for element in target.elts:
            yield from _target_names(element)


def definitions(tree):
    """[(line, name)] of every definition site: functions, classes, and module-level upper-case constants."""
    found = []
    for node in iter_nodes(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            found.append((node.lineno, node.name))
    for statement in tree.body:
        if isinstance(statement, ast.Assign):
            targets = statement.targets
        elif isinstance(statement, ast.AnnAssign) and statement.value is not None:
            targets = [statement.target]
        else:
            continue
        for target in targets:
            for name in _target_names(target):
                if is_constant_name(name):
                    found.append((statement.lineno, name))
    return found


# ---- markdown candidates ----

def _paragraph_sentences(pieces):
    """[(line, sentence)] of one paragraph given as [(line number, text)]."""
    joined, starts = "", []
    for number, text in pieces:
        if joined:
            joined += " "
        starts.append((len(joined), number))
        joined += text
    offsets = [offset for offset, _ in starts]
    found, begin = [], 0
    boundaries = [(match.start(), match.end()) for match in _SENTENCE_END.finditer(joined)]
    for end, next_begin in boundaries + [(len(joined), len(joined))]:
        sentence = joined[begin:end]
        if len(sentence) >= SENTENCE_MIN_CHARS:
            found.append((starts[bisect.bisect_right(offsets, begin) - 1][1], sentence))
        begin = next_begin
    return found


def doc_sentences(text):
    """[(line, sentence)] of the sentences of at least 80 characters of the paragraphs of a Markdown text."""
    found, paragraph = [], []
    fence = None
    in_table = False

    def flush():
        if paragraph:
            found.extend(_paragraph_sentences(paragraph))
            del paragraph[:]

    for number, line in enumerate(text.split("\n"), 1):
        stripped = line.strip()
        if fence is not None:
            if stripped and set(stripped) == {fence[0]} and len(stripped) >= fence[1]:
                fence = None
            continue
        opening = _FENCE.match(line)
        if opening:
            flush()
            in_table = False
            fence = (opening.group(1)[0], len(opening.group(1)))
        elif not stripped:
            flush()
            in_table = False
        elif _ATX_HEADING.match(line):
            flush()
            in_table = False
        elif _SETEXT_UNDERLINE.match(line) and paragraph:
            del paragraph[:]  # the paragraph lines above an underline were a heading
        elif _RULE_LINE.match(line) or _SETEXT_UNDERLINE.match(line):
            flush()
        elif _TABLE_DELIMITER.match(stripped):
            if paragraph and "|" in paragraph[-1][1]:
                paragraph.pop()  # the header row of a table whose rows have no pipe at the edge
            in_table = True
        elif in_table or stripped.startswith("|") or stripped.endswith("|"):
            in_table = True  # nothing joins the paragraph above until the blank line that ends the table
        else:
            quoted = _QUOTE.match(line)
            if quoted:
                line = line[quoted.end():]
            item = _LIST_ITEM.match(line)
            if item:
                flush()
                line = line[item.end():]
            if line.strip():
                paragraph.append((number, line.strip()))
    flush()
    return found


# ---- filters, key and query ----

def is_hex_digest(text):
    digits = _HEX_SEPARATORS.sub("", text)
    return len(digits) >= HEX_DIGEST_MIN and _HEX_DIGITS.fullmatch(digits) is not None


def drop_reason(text):
    """The first reason to drop a candidate text (a rule id, REASON_BACKSLASH or REASON_HEX), or None."""
    for rule in _DROP_RULES:
        if rule.id == textscan.EMAIL_ID:
            found = bool(textscan.email_spans(text))
        else:
            found = rule.regex.search(text) is not None
        if found:
            return rule.id
    if _BACKSLASH_PATH.search(text):
        return REASON_BACKSLASH
    if is_hex_digest(text):
        return REASON_HEX
    return None


def order_key(tree_digest, kind, text):
    """sha256 hex of "<tree_digest>|<kind>|<text>" (UTF-8)."""
    return hashlib.sha256(("%s|%s|%s" % (tree_digest, kind, text)).encode("utf-8", "surrogatepass")).hexdigest()


def cut_query(text):
    """The text, or its first 100 characters cut at the last space within them."""
    if len(text) <= QUERY_LIMIT:
        return text
    window = text[:QUERY_LIMIT]
    cut = window.rfind(" ")
    return window[:cut].rstrip(" ") if cut > 0 else window


# ---- the tree ----

def _read_text(root, record):
    """(text, None) or (None, errno name) for a text file that the walk has already read once."""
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


def _path_key(path):
    return path.encode("utf-8")


def collect(root):
    """Walk the tree once: (tree digest, scan facts, candidates {kind: [(path, line, text)]})."""
    walked = walk.walk_tree(root)
    tree_digest = manifest.compute_tree_digest([{"path": r.path, "sha256": r.sha256} for r in walked.files])
    scanned = {SCOPE_PYTHON: 0, SCOPE_MARKDOWN: 0}
    skipped_large, unreadable, parse_failures = [], [], []
    strings, sentences, defined = [], [], []
    for record in walked.files:
        scope = scope_of(record.path)
        if scope is None or record.kind != kinds.KIND_TEXT:
            continue
        if record.size > MAX_CONTENT_BYTES:
            skipped_large.append({"path": record.path, "size": record.size})
            continue
        text, problem = _read_text(root, record)
        if problem is not None:
            unreadable.append({"path": record.path, "errno": problem})
            continue
        scanned[scope] += 1
        if scope == SCOPE_MARKDOWN:
            sentences.extend((record.path, line, sentence) for line, sentence in doc_sentences(text))
            continue
        try:
            tree = parse(text)
        except (SyntaxError, ValueError, RecursionError, MemoryError) as error:
            parse_failures.append({"path": record.path, "error": type(error).__name__})
            continue
        strings.extend((record.path, line, value) for line, value in string_candidates(tree))
        defined.extend((record.path, line, name) for line, name in definitions(tree))
    counts = {}
    for _, _, name in defined:
        counts[name] = counts.get(name, 0) + 1
    identifiers = [(path, line, name) for path, line, name in defined if counts[name] == 1 and identifier_qualifies(name)]
    facts = {
        "scanned_files": {SCOPE_PYTHON: scanned[SCOPE_PYTHON], SCOPE_MARKDOWN: scanned[SCOPE_MARKDOWN]},
        "skipped_large": skipped_large,
        "unreadable": sorted(unreadable, key=lambda item: _path_key(item["path"])),
        "parse_failures": parse_failures,
    }
    return tree_digest, facts, {"string": strings, "identifier": identifiers, "doc_sentence": sentences}


def select(tree_digest, found):
    """Remove copies, drop by reason, order by key, take the quotas. Returns the pieces of the result."""
    removed = {kind: 0 for kind in KINDS}
    dropped = {reason: 0 for reason in DROP_REASONS}
    dropped_by_kind = {kind: 0 for kind in KINDS}
    kept = {kind: 0 for kind in KINDS}
    picked = []
    for kind in KINDS:
        first = {}
        for path, line, text in found[kind]:
            rank = (_path_key(path), line)
            if text not in first or rank < first[text][0]:
                first[text] = (rank, path, line)
        removed[kind] = len(found[kind]) - len(first)
        survivors = []
        for text, (_, path, line) in first.items():
            reason = drop_reason(text)
            if reason is None:
                survivors.append((order_key(tree_digest, kind, text), path, line, text))
            else:
                dropped[reason] += 1
                dropped_by_kind[kind] += 1
        kept[kind] = len(survivors)
        survivors.sort(key=lambda item: item[0])
        for _, path, line, text in survivors[:QUOTAS[kind]]:
            query = text if kind == "identifier" else cut_query(text)
            picked.append({"kind": kind, "path": path, "line": line, "query": query, "length": len(text)})
    return removed, dropped, dropped_by_kind, kept, picked


def build_result(root):
    tree_digest, facts, found = collect(root)
    removed, dropped, dropped_by_kind, kept, picked = select(tree_digest, found)
    return {
        "tree_digest": tree_digest,
        "scope": {
            "python_prefixes": list(PYTHON_PREFIXES),
            "markdown_prefix": MARKDOWN_PREFIX,
            "markdown_excluded_prefix": MARKDOWN_EXCLUDED_PREFIX,
        },
        "scanned_files": facts["scanned_files"],
        "skipped_large": facts["skipped_large"],
        "unreadable": facts["unreadable"],
        "parse_failures": facts["parse_failures"],
        "candidates_found": {kind: len(found[kind]) for kind in KINDS},
        "duplicates_removed": removed,
        "dropped": dropped,
        "dropped_by_kind": dropped_by_kind,
        "candidates_kept": kept,
        "quotas": dict(QUOTAS),
        "sample": picked,
    }


def build_envelope(root):
    return output.build_envelope("sample", {"root": manifest.root_label(root)}, build_result(root))


def run(args):
    """Entry point registered in cli.HANDLERS: check the paths, sample, write, print one line per file."""
    root = walk.check_root(args.root)
    out = walk.check_out(args.out, [root])
    envelope = build_envelope(root)
    output.print_lines(output.write_outputs(out, "sample", envelope))
    return 0
