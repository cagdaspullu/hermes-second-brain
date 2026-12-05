"""The `similarity` command (contract 7). Read-only on the subject tree and on every reference tree.

Decisions where the contract text leaves room (each one is pinned by a test):
- A token never spans a line (a string stops at a newline), so a token start offset gives the line of the token.
- A fingerprint (hash, token_index) covers the lines of its k-gram: the line of token index .. the line of token
  index+k-1. Spans of one side are merged when they overlap or touch (next first <= last + 1); the 5 largest by
  (-length, first line) are reported as [first, last].
- The common filter is applied per comparison: subject-side hashes (in 4 or more distinct subject files) are dropped
  everywhere; reference-side hashes (in more than 20 files of one reference) are dropped when comparing with that
  reference. `containment` divides by the size of the subject file's set after both filters.
  `common_dropped` = {"subject": n, "references": {name: n}}, n counting distinct hashes.
- Only pairs with `shared >= 1` exist; `top_pairs` and `per_subject_max` are built from them.
- `per_subject_max` ties: higher containment, then reference name, then reference path.
"""

import bisect
import hashlib
import os
import re
from collections import Counter, deque, namedtuple

from . import kinds, limits, manifest, output, walk

# Contract 7, character by character (a test compares this text with the contract file).
TOKEN_PATTERN = (
    r'''"(?:\\.|[^"\\\n])*"|'(?:\\.|[^'\\\n])*'|[A-Za-z_][A-Za-z0-9_]*|[0-9][0-9A-Za-z_.]*|\S'''
)
TOKEN_RE = re.compile(TOKEN_PATTERN)
DOC_WORD_RE = re.compile(r"[a-z0-9]+")

# Fingerprint parameters (contract 7): k tokens per k-gram, one fingerprint per window of w k-gram hashes.
K_CODE = 12
W_CODE = 8
K_DOCS = 8
W_DOCS = 6
HASH_BYTES = 8
TOKEN_SEPARATOR = "\x1f"

TOKEN_STRING = "S"
TOKEN_NAME = "N"
TOKEN_NUMBER = "0"
_QUOTES = "\"'"

Tokenized = namedtuple("Tokenized", ["tokens", "offsets", "newlines"])


def _newline_offsets(text):
    found, position = [], text.find("\n")
    while position != -1:
        found.append(position)
        position = text.find("\n", position + 1)
    return found


def tokenize_code(text):
    """Tokens of a code file over the whole text: (tokens, start offsets, offsets of the newlines)."""
    tokens, offsets = [], []
    for match in TOKEN_RE.finditer(text):
        tokens.append(match.group())
        offsets.append(match.start())
    return Tokenized(tokens, offsets, _newline_offsets(text))


def tokenize_docs(text):
    """Lower-cased words [a-z0-9]+ of a docs file; offsets and newlines refer to the lower-cased text."""
    lowered = text.lower()
    tokens, offsets = [], []
    for match in DOC_WORD_RE.finditer(lowered):
        tokens.append(match.group())
        offsets.append(match.start())
    return Tokenized(tokens, offsets, _newline_offsets(lowered))


def normalize_token(token):
    """string -> S, identifier -> N, number -> 0, anything else unchanged (a lone quote is not a string)."""
    first = token[0]
    if first in _QUOTES:
        return TOKEN_STRING if len(token) > 1 else token
    if first == "_" or ("a" <= first <= "z") or ("A" <= first <= "Z"):
        return TOKEN_NAME
    if "0" <= first <= "9":
        return TOKEN_NUMBER
    return token


def normalized_tokens(tokens):
    return [normalize_token(token) for token in tokens]


def line_of(tokenized, index):
    """1-based line of token number `index` (the number of newlines before its start, plus one)."""
    return 1 + bisect.bisect_left(tokenized.newlines, tokenized.offsets[index])


# ---- fingerprints (contract 7: winnowing) ----

def min_tokens(k, w):
    """A file with fewer tokens than this has no complete window of w k-grams and is `skipped_small`."""
    return k + w - 1


def is_small(token_count, k, w):
    return token_count < min_tokens(k, w)


def kgram_hash(tokens):
    """First 8 bytes (big-endian integer) of sha256 of the tokens joined by chr(31)."""
    digest = hashlib.sha256(TOKEN_SEPARATOR.join(tokens).encode("utf-8")).digest()
    return int.from_bytes(digest[:HASH_BYTES], "big")


def kgram_hashes(tokens, k):
    return [kgram_hash(tokens[start:start + k]) for start in range(len(tokens) - k + 1)]


def winnow(hashes, w):
    """[(hash, index)]: in each window of w hashes the minimum, the rightmost one on ties, every position once."""
    if w < 1 or len(hashes) < w:
        return []
    picked, window, previous = [], deque(), None
    for index, value in enumerate(hashes):
        while window and hashes[window[-1]] >= value:  # an equal hash further left loses to this one (rightmost)
            window.pop()
        window.append(index)
        if window[0] <= index - w:
            window.popleft()
        if index >= w - 1 and window[0] != previous:
            previous = window[0]
            picked.append((hashes[previous], previous))
    return picked


def fingerprint_tokens(tokens, k, w):
    """The fingerprints [(hash, token_index)] of a token list; nothing when it has fewer than k+w-1 tokens."""
    if is_small(len(tokens), k, w):
        return []
    return winnow(kgram_hashes(tokens, k), w)


def span_of(tokenized, index, k):
    """Lines [first, last] of the k-gram that starts at token `index`."""
    return line_of(tokenized, index), line_of(tokenized, index + k - 1)


def fingerprint_spans(tokenized, tokens, k, w):
    """[(hash, first_line, last_line)] for every fingerprint of `tokens` (a view of `tokenized`)."""
    spans = []
    for value, index in fingerprint_tokens(tokens, k, w):
        first, last = span_of(tokenized, index, k)
        spans.append((value, first, last))
    return spans


# ---- files considered (contract 7) ----

CODE_EXTENSIONS = frozenset(
    "py js ts tsx jsx mjs cjs go rs java kt rb sh bash zsh ps1 c h cpp hpp cs php lua sql toml yaml yml json".split()
)
DOCS_EXTENSIONS = frozenset("md rst txt".split())
EXCLUDED_DIRS = frozenset(
    ".git node_modules dist build __pycache__ .venv venv vendor .next coverage target".split()
)
_EXCLUDED_DIRS_BYTES = frozenset(name.encode("ascii") for name in EXCLUDED_DIRS)
MAX_FILE_BYTES = limits.MAX_SIMILARITY_BYTES
SKIP_REASONS = (
    "binary", "empty", "excluded_dirs", "extension", "large", "odd_name", "small", "special", "symlink", "unreadable",
)

VIEWS = ("exact", "normalized")
Thresholds = namedtuple("Thresholds", ["shared_with_containment", "containment", "shared_alone"])
THRESHOLDS = {
    "exact": Thresholds(20, 0.30, 60),
    "normalized": Thresholds(40, 0.50, 120),
}
COMMON_SUBJECT_FILES = 4      # a hash in this many DISTINCT subject files or more is common
COMMON_REFERENCE_FILES = 20   # a hash in MORE than this many files of one reference is common
TOP_PAIRS = 25
PER_SUBJECT_MIN_CONTAINMENT = 0.05
MAX_SPANS = 5
ROUND_DIGITS = 4

Prints = namedtuple("Prints", ["hashes", "spans"])  # frozenset of hashes; [(hash, first_line, last_line)]
SimFile = namedtuple("SimFile", ["path", "size", "tokens", "prints"])  # prints: {view: Prints}
Tree = namedtuple("Tree", ["files", "tokens", "bytes", "skipped"])


def empty_skips():
    return {reason: 0 for reason in SKIP_REASONS}


def _list_candidates(root, skipped):
    """[(relative path bytes, entry type)] of every non-directory entry; excluded directories are not entered."""
    root_b = os.fsencode(root)
    found, stack = [], [b""]
    while stack:
        rel_dir = stack.pop()
        try:
            entries = walk._list_directory(os.path.join(root_b, rel_dir) if rel_dir else root_b)
        except OSError:
            skipped["unreadable"] += 1
            continue
        for name, entry_type in entries:
            rel = rel_dir + b"/" + name if rel_dir else name
            if entry_type != "dir":
                found.append((rel, entry_type))
            elif name in _EXCLUDED_DIRS_BYTES:
                skipped["excluded_dirs"] += 1
            else:
                stack.append(rel)
    found.sort()
    return found


def _make_prints(tokenized, tokens, k, w):
    spans = fingerprint_spans(tokenized, tokens, k, w)
    return Prints(frozenset(value for value, _, _ in spans), spans)


def prints_of_text(text, docs):
    """({view: Prints} or None when the file is too small, token count)."""
    if docs:
        tokenized, k, w = tokenize_docs(text), K_DOCS, W_DOCS
    else:
        tokenized, k, w = tokenize_code(text), K_CODE, W_CODE
    tokens = tokenized.tokens
    if is_small(len(tokens), k, w):
        return None, len(tokens)
    exact = _make_prints(tokenized, tokens, k, w)
    normalized = exact if docs else _make_prints(tokenized, normalized_tokens(tokens), k, w)
    return {"exact": exact, "normalized": normalized}, len(tokens)


def _read_text(path):
    """(text, reason): the decoded text of a file of at most MAX_FILE_BYTES, or the reason it is skipped."""
    try:
        size = os.lstat(path).st_size
        if size == 0:
            return None, "empty"
        if size > MAX_FILE_BYTES:
            return None, "large"
        with walk.open_file(path) as handle:
            data = handle.read(MAX_FILE_BYTES + 1)
    except OSError:
        return None, "unreadable"
    if len(data) > MAX_FILE_BYTES:
        return None, "large"
    if not data:
        return None, "empty"
    if b"\x00" in data:
        return None, "binary"
    try:
        return data.decode("utf-8"), None
    except UnicodeDecodeError:
        return None, "binary"


def scan_tree(root):
    """Read one tree (never writes, never follows a symlink) and return its Tree of fingerprinted files."""
    skipped = empty_skips()
    files, token_total, byte_total = [], 0, 0
    root_b = os.fsencode(root)
    for rel, entry_type in _list_candidates(root, skipped):
        if walk._is_odd(rel):
            skipped["odd_name"] += 1
            continue
        if entry_type != "file":
            skipped["symlink" if entry_type == "symlink" else "special"] += 1
            continue
        path = rel.decode("utf-8")
        extension = kinds.extension(path)
        if extension not in CODE_EXTENSIONS and extension not in DOCS_EXTENSIONS:
            skipped["extension"] += 1
            continue
        text, reason = _read_text(os.path.join(root_b, rel))
        if reason is not None:
            skipped[reason] += 1
            continue
        prints, count = prints_of_text(text, extension in DOCS_EXTENSIONS)
        if prints is None:
            skipped["small"] += 1
            continue
        size = len(text.encode("utf-8"))
        files.append(SimFile(path, size, count, prints))
        token_total += count
        byte_total += size
    return Tree(files, token_total, byte_total, skipped)


# ---- pair statistics ----

def containment(shared, size):
    return shared / size if size else 0.0


def is_flagged(view, shared, value):
    """The flag rule of contract 7 for a view: shared >= alone, or shared >= minimum with containment >= limit."""
    limit = THRESHOLDS[view]
    if shared >= limit.shared_alone:
        return True
    return shared >= limit.shared_with_containment and value >= limit.containment


def merge_spans(spans):
    """Merge line spans that overlap or touch (next first <= last + 1); returns [(first, last)]."""
    merged = []
    for first, last in sorted(spans):
        if merged and first <= merged[-1][1] + 1:
            if last > merged[-1][1]:
                merged[-1] = (merged[-1][0], last)
        else:
            merged.append((first, last))
    return merged


def largest_spans(spans, limit=MAX_SPANS):
    """The `limit` largest spans as [first, last] lists: by length descending, then first line."""
    ordered = sorted(spans, key=lambda span: (-(span[1] - span[0] + 1), span[0]))
    return [[first, last] for first, last in ordered[:limit]]


def _common_hashes(files, view, is_common):
    counts = Counter()
    for item in files:
        counts.update(item.prints[view].hashes)
    return {value for value, number in counts.items() if is_common(number)}


Pair = namedtuple("Pair", ["key", "subject", "name", "reference", "shared", "value", "reference_common"])


def _pair_key(shared, subject_path, name, reference_path):
    return (-shared, subject_path, name, reference_path)


def _side_spans(prints, shared_hashes):
    return largest_spans(merge_spans([(first, last) for value, first, last in prints.spans if value in shared_hashes]))


def _entry(view, pair, subject_common):
    prints_s, prints_r = pair.subject.prints[view], pair.reference.prints[view]
    shared_hashes = (prints_s.hashes & prints_r.hashes) - subject_common - pair.reference_common
    return {
        "subject": pair.subject.path,
        "reference": pair.name,
        "reference_path": pair.reference.path,
        "shared": pair.shared,
        "containment": round(pair.value, ROUND_DIGITS),
        "flagged": is_flagged(view, pair.shared, pair.value),
        "subject_spans": _side_spans(prints_s, shared_hashes),
        "reference_spans": _side_spans(prints_r, shared_hashes),
    }


def _compare_with_reference(view, subject, name, tree, subject_common, collect):
    """Count the shared filtered hashes of every subject file against every file of one reference."""
    reference_common = _common_hashes(tree.files, view, lambda number: number > COMMON_REFERENCE_FILES)
    index = {}
    for position, item in enumerate(tree.files):
        for value in item.prints[view].hashes:
            index.setdefault(value, []).append(position)
    for item in subject.files:
        filtered = [v for v in item.prints[view].hashes if v not in subject_common and v not in reference_common]
        counts = Counter()
        for value in filtered:
            for position in index.get(value, ()):
                counts[position] += 1
        for position, shared in counts.items():
            other = tree.files[position]
            key = _pair_key(shared, item.path, name, other.path)
            collect(Pair(key, item, name, other, shared, containment(shared, len(filtered)), reference_common))
    return len(reference_common)


class TopPairs:
    """The `limit` pairs with the best key. Pruned while collecting so that memory stays bounded."""

    SLACK = 8

    def __init__(self, limit):
        self.limit = limit
        self.items = []

    def add(self, pair):
        self.items.append(pair)
        if len(self.items) > self.SLACK * self.limit:
            self.items.sort(key=lambda item: item.key)
            del self.items[self.limit:]

    def best(self):
        return sorted(self.items, key=lambda item: item.key)[:self.limit]


def compare_view(view, subject, references):
    """The result of one view. `references` is [(name, Tree)] sorted by name; `subject` is a Tree."""
    subject_common = _common_hashes(subject.files, view, lambda number: number >= COMMON_SUBJECT_FILES)
    flagged, top, best = [], TopPairs(TOP_PAIRS), {}

    def collect(pair):
        if is_flagged(view, pair.shared, pair.value):
            flagged.append(pair)
        top.add(pair)
        if pair.value >= PER_SUBJECT_MIN_CONTAINMENT:
            rank = (-pair.value, pair.name, pair.reference.path)
            if pair.subject.path not in best or rank < best[pair.subject.path][0]:
                best[pair.subject.path] = (rank, pair)

    dropped = {}
    for name, tree in references:
        dropped[name] = _compare_with_reference(view, subject, name, tree, subject_common, collect)
    flagged.sort(key=lambda item: item.key)
    return {
        "parameters": parameters(view),
        "references": {name: _tree_stats(tree, True) for name, tree in references},
        "subject": _tree_stats(subject, False),
        "common_dropped": {"subject": len(subject_common), "references": dropped},
        "pairs_flagged": [_entry(view, pair, subject_common) for pair in flagged],
        "top_pairs": [_entry(view, pair, subject_common) for pair in top.best()],
        "per_subject_max": {
            path: {"containment": round(best[path][1].value, ROUND_DIGITS), "reference": best[path][1].name}
            for path in sorted(best)
        },
    }


def _tree_stats(tree, with_bytes):
    stats = {"files": len(tree.files), "tokens": tree.tokens, "skipped": dict(tree.skipped)}
    if with_bytes:
        stats["bytes"] = tree.bytes
    return stats


def parameters(view):
    limit = THRESHOLDS[view]
    return {
        "code": {"k": K_CODE, "w": W_CODE},
        "docs": {"k": K_DOCS, "w": W_DOCS},
        "thresholds": {
            "shared_with_containment": limit.shared_with_containment,
            "containment": limit.containment,
            "shared_alone": limit.shared_alone,
        },
        "common_limits": {
            "subject_files_at_least": COMMON_SUBJECT_FILES,
            "reference_files_more_than": COMMON_REFERENCE_FILES,
        },
        "top_pairs": TOP_PAIRS,
        "per_subject_min_containment": PER_SUBJECT_MIN_CONTAINMENT,
        "max_spans": MAX_SPANS,
        "max_file_bytes": MAX_FILE_BYTES,
    }


def build_result(subject_root, references):
    """`references` is [(name, root)]; the result holds one section per view."""
    subject = scan_tree(subject_root)
    trees = [(name, scan_tree(path)) for name, path in sorted(references)]
    return {view: compare_view(view, subject, trees) for view in VIEWS}


def build_envelope(subject_root, references):
    inputs = {"subject": manifest.root_label(subject_root), "references": sorted(name for name, _ in references)}
    return output.build_envelope("similarity", inputs, build_result(subject_root, references))


def run(args):
    """Entry point registered in cli.HANDLERS: check the paths, compare, write, print one line per file."""
    subject = walk.check_root(args.subject)
    references = walk.check_references(subject, args.reference)
    out = walk.check_out(args.out, [subject] + [path for _, path in references])
    envelope = build_envelope(subject, references)
    output.print_lines(output.write_outputs(out, "similarity", envelope))
    return 0
