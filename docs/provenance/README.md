# sb_provenance: usage

This document explains how to run the six commands of the provenance review tool and how to read what they write.
The binding rules are in `docs/provenance/TOOL_CONTRACT.md`; where this text and the contract differ, the contract wins.

## 1. Status, scope and non-claims

- The tool is a read-only analysis of an existing source tree. It produces evidence for a human reviewer (release blocker B1, dependency and provenance review).
- The code lives in `provenance/sb_provenance/`. It is not shipped: it is not in the wheel and not in the installer, and it needs no dependency beyond the Python standard library.
- This document makes no support claim and no release claim.
- Nothing in this tool or in its outputs says that code is safe, approved or cleared, and nothing says who owns it.
- No LICENSE or NOTICE file is created by these tools, and nothing in this tree is licensed by running them.
- MIT is only a recorded owner preference until the owner finalizes it after the review.
- This is not a legal opinion.

## 2. Invocation

Run every command from the root of the repository with exactly this prefix:

```
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=provenance python3 -B -W error -m sb_provenance COMMAND ...
```

The six commands and their arguments:

```
manifest ROOT --out DIR
inventory ROOT --out DIR [--bundle DIR]
textscan ROOT --out DIR [--terms-file FILE]
classify-check --scan FILE --classification FILE
similarity --subject ROOT --reference NAME=DIR [--reference NAME=DIR ...] --out DIR
sample ROOT --out DIR
```

Rules that hold for every command:

- `ROOT`, `--subject` and every reference are read only. The tool never writes inside them, never follows a symlink (it records it), and never executes, imports or compiles what it scans.
- `--out DIR` must be a missing directory or an empty directory. It must lie outside every input tree and must not contain one; otherwise the run is refused and nothing is written.
- A reference name must match `[A-Za-z0-9._-]+` and be unique. A reference tree must not lie inside the subject tree and must not contain it.
- A command writes `<command>.json` and `<command>.md` into `--out`, each under a temporary name that is renamed at the end, so a failure leaves no partial file. `classify-check` writes nothing.
- Standard output holds one line per written file: `<filename> <sha256 of the file> <bytes>`. Nothing else goes to standard output; diagnostics go to standard error.
- Exit codes: 0 done (findings are data, not failure); 1 unexpected internal error (traceback on standard error, no output left behind); 2 usage error; 3 refusal (unsafe path or input, nothing written); 4 `classify-check` found the classification incomplete or invalid.

Example for a copy of the tree in `ROOT` with the output in a directory outside it:

```
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=provenance python3 -B -W error -m sb_provenance manifest ROOT --out OUT
```

## 3. The commands and what each output contains

Every JSON output has exactly these top-level keys: `schema` (`sb-provenance/1`), `command`, `tool_version`, `limits`, `inputs`, `result`, `environment`, `content_digest`. The `.md` file is rendered from the JSON only and shows the `content_digest` and the `limits` sentences at the top.

- `limits` holds the fixed sentences listed in section 7.
- `inputs` holds labels only (the base name of a root, reference names, flags), never an absolute path, a host name, a user name or a time.
- `result` is the deterministic payload: the same tree and the same inputs give a byte-identical `result` on any interpreter, host or run.
- `environment` holds what depends on the interpreter or the installed toolchain, at least the interpreter implementation and its version.
- `content_digest` is the sha256 of the envelope without `environment` and `content_digest` (compact, sorted, ASCII JSON).

### manifest

`manifest ROOT --out DIR` is the anchor of the review. `result` holds `tree_digest`, `file_count`, `byte_count`, `files` (path, sha256, size, kind, lines), `by_area` (per first path component: files, bytes, Python files and lines, text lines), `kinds` (text, empty, binary, symlink), `assets` (paths by asset class; every list is expected to be empty), `excluded` (counts of `.git` directories, `__pycache__` directories and bytecode files), `symlinks`, `odd_names`, `unreadable` and `license_named_files`.

### inventory

`inventory ROOT --out DIR [--bundle DIR]` summarises dependencies. `result` holds `pyproject` (name, version, `requires-python`, `dependencies`, build system, the presence of licence-related entries), `imports` (per area, the top-level modules imported and the number of files importing each; dynamic imports are listed), `license_named_files`, `manifest_summary` and, only with `--bundle`, `bundle`. `environment` holds the interpreter, the classification of the imports into standard library, first party and third party for the running interpreter, the installed distributions, the build tools and the distributions vendored in the installed build tool.

`--bundle DIR` names a directory that already holds the release bundle files (wheel, zipapp, `SHA256SUMS`, provenance file). The tool reads them and opens the archives without extracting anything; a missing or extra file is reported, not an error. Build the bundle outside the repository.

### textscan

`textscan ROOT --out DIR [--terms-file FILE]` scans every text file of at most 2 MiB, line by line, with the rule table printed in `result.rules`. `result` holds `rules`, `scanned_files`, `skipped_large`, `unreadable`, `hits` (hit id, rule, path, line, masked excerpt), `groups` (one per rule and path), `rule_counts`, `url_hosts`, `terms_count` and `tree_digest`. Secret-shaped text, e-mail addresses and user terms are masked in the excerpts. A terms file holds one case-insensitive term per line (empty lines and lines that start with `#` are ignored); only the number of terms is recorded.

### classify-check

`classify-check --scan FILE --classification FILE` prints one short JSON line on standard output and writes nothing. See section 6.

### similarity

`similarity --subject ROOT --reference NAME=DIR [--reference NAME=DIR ...] --out DIR` compares the subject tree with each named reference tree. `result` has two views, `exact` and `normalized`; each holds `parameters`, `references`, `subject`, `common_dropped`, `pairs_flagged`, `top_pairs` and `per_subject_max`. The output holds reference-relative paths, line numbers and counts only, never reference text. Only the reference trees named on the command line are compared.

### sample

`sample ROOT --out DIR` picks a deterministic sample of distinctive text for an open-web search spot check. It looks only at product code (`.py` files under `src/`, `installer/`, `processing/` and `scripts/`) and at Markdown files under `docs/` except `docs/provenance/`. `result` holds `tree_digest`, `scope`, `scanned_files`, `skipped_large`, `unreadable`, `parse_failures`, `candidates_found`, `duplicates_removed`, `dropped` (counted per reason), `dropped_by_kind`, `candidates_kept`, `quotas` and `sample`. The sample has at most 15 strings, 15 identifiers and 10 document sentences; each item has `kind`, `path`, `line`, `query` (at most 100 characters) and `length`. Candidates that match a notice, licence, secret, e-mail, absolute-path or URL rule, a backslash path or a hex digest are dropped and counted, never printed.

## 4. Comparing a host run with a sandbox run

Run the same command on the same tree on both sides, then compare:

- `content_digest` must be equal if the base name of ROOT is the same on both sides (next bullet). It covers `inputs`, `result` and `limits`, so equal digests then mean equal findings.
- `inputs` holds the base name of ROOT, so the base name is part of `content_digest`. For an equal `content_digest`, run both sides on trees with the same base name (copy the tree to a directory that has the name the other side used). The place of the directory does not matter, only its base name. If the base names differ, `content_digest` differs although the findings are equal: compare `tree_digest`, the `result` block and the `limits` block instead, and record that the base names differ.
- `environment` may differ (interpreter version, installed packages); that is expected and is not part of the digest.
- The sha256 of the `.json` file may differ when `environment` differs. Compare `content_digest`, not the file hash, across interpreters.
- Two runs on the same interpreter and the same tree give byte-identical files; the sha256 lines on standard output are then equal too.
- Before comparing anything, compare `tree_digest` (section 5). A different tree makes every other comparison meaningless.

A difference is a fact to record with both values; it is not to be explained away.

## 5. Verifying tree_digest with the GNU recipe TD

`tree_digest` of `manifest`, `textscan` and `sample` is the sha256 of one line `<sha256 of file>  ./<relative path>` per file, sorted by the bytes of the path. It is byte-identical to this GNU recipe, called TD. Run it from the root of the tree, with `LIST` as a scratch file outside the tree (or in a place you remove afterwards):

```
find . -type f -not -path './.git/*' -not -name '*.pyc' -not -path '*/__pycache__/*' -print0 | LC_ALL=C sort -z | xargs -0 sha256sum > LIST
sha256sum LIST
wc -l LIST
```

The digest printed by `sha256sum LIST` must equal `tree_digest`, and `wc -l` must equal `file_count`. The recipe needs GNU `find`, `sort`, `xargs` and `sha256sum`. A path that is not UTF-8, or whose name holds a newline or a backslash, is listed under `odd_names` by the tool and is outside the digest.

## 6. Running classify-check

`textscan` groups its hits by rule and path (`group_id` is `<rule>|<path>`). A reviewer classifies every group in a classification file:

```
{"schema": "sb-provenance/classification/1",
 "scan_content_digest": "<content_digest of the textscan json>",
 "groups": {"<group_id>": {"class": "<CLASS>", "reason": "<one sentence>"}}}
```

Classes: `SCANNER_DEFINITION`, `POLICY_TEXT`, `DOC_REFERENCE_URL`, `SYNTHETIC_FIXTURE`, `TEST_VECTOR`, `DIGEST`, `ENVIRONMENT_PATH_IN_DOC`, `THIRD_PARTY_TEXT`, `PERSONAL_DATA`, `SECRET`, `UNSURE`. The last four are findings; the others are benign classes. A reason is one non-empty sentence and quotes no secret.

Check the file against the scan:

```
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=provenance python3 -B -W error -m sb_provenance classify-check --scan textscan.json --classification classification.json
```

The command exits 0 when every group has exactly one valid class and reason, no unknown group is present and `scan_content_digest` equals the `content_digest` of the scan. Otherwise it exits 4 (an input file that cannot be read exits 2). Standard output is one JSON line with `complete`, `missing`, `unknown`, `invalid`, `digest_ok`, `class_counts` and `findings` (the group ids classified as findings). A complete classification is a statement about completeness only; the findings still need a human decision.

## 7. Reading rules

Every JSON output carries these sentences in `limits`, in this order. `sample` adds its own sentence and `similarity` adds its own:

- A scan that reports no finding is not proof that no problem exists; it shows only that nothing was found where this scan looked.
- This output is evidence for a human reviewer; it is not a legal opinion and not a statement of who owns the code.
- Every hit is a textual or structural indicator and needs a human classification.
- Only the reference trees named on the command line were compared; text produced from model memory with an unknown source cannot be detected by this tool.
- Sample lines are chosen by a hash, not by importance.

In practice this means:

- An empty list of hits, flagged pairs or findings is a statement about what the scan looked at, not a conclusion.
- A hit is a place to look. It needs a human classification before it counts for or against anything.
- The `sample` command is a spot check list for a person to search the open web with; it is not a ranking.
- None of the outputs is a legal opinion.

## 8. Evidence labelling

Label every result with where it was produced and never mix the two in one table cell:

- A run in the sandbox is labelled `sandbox, CPython 3.11.18`.
- A run by the trusted `default` profile on the host is labelled `host, <interpreter version>`, with the real version.
- Never present a host fact from a sandbox run. A host cell without a host receipt is `NOT RUN`.
- A receipt names the `content_digest` and the sha256 lines that the tool printed. A receipt that cannot name them is `NOT RUN`.
- Verdict words for a table: `VERIFIED` (a named receipt, or reproduced), `PARTIAL`, `NOT RUN` (with the exact reason), `FAIL`.

## 9. Non-claims

- No support claim is made for any interpreter, operating system or host.
- No release claim is made; this tool does not build, sign, publish or deploy anything.
- Nothing is licensed by this tool or by this document, and no LICENSE or NOTICE file is created.
- Nothing is declared safe, approved, cleared or certified, and no statement is made about who owns the code.
- A review with these tools does not replace the decision of the owner or a legal opinion.
