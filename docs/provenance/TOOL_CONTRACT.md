# PV TOOL CONTRACT v1 FULL TEXT (provenance review tools) — BINDING, decided by sbarchitect in t_e3dd4f60

This text is the single source of truth for every PV card. The CORE card copies it VERBATIM into `docs/provenance/TOOL_CONTRACT.md`
(read the `comments` array of the CORE card, not the truncated worker_context). Later cards read that repo file.

## 1. Purpose, scope, non-claims
- Purpose: produce evidence for release blocker B1 (dependency and provenance review) of the existing tree. Read-only analysis.
- Excluded: any LICENSE/NOTICE/COPYING file, pyproject/wheel/verify change, commit/merge/push/branch change/deploy/release/signing,
  third-party code or text inside the repo, legal opinion, support or release claim, P3.2-P3.5, any change to P1/P2/P3.1/PB behaviour or frozen contracts.
- MIT is only a recorded owner preference until the owner finalizes it after the review.
- Fixed sentences (constants in `sb_provenance/limits.py`, copied into the `limits` list of every JSON output, in this order):
  - LIM_NO_PROOF: `A scan that reports no finding is not proof that no problem exists; it shows only that nothing was found where this scan looked.`
  - LIM_NOT_LEGAL: `This output is evidence for a human reviewer; it is not a legal opinion and not a statement of who owns the code.`
  - LIM_INDICATOR: `Every hit is a textual or structural indicator and needs a human classification.`
  - LIM_SIMILARITY (only the `similarity` command, appended): `Only the reference trees named on the command line were compared; text produced from model memory with an unknown source cannot be detected by this tool.`
- Evidence labelling: anything run in the sandbox is "sandbox, CPython 3.11.18"; anything run by the trusted `default` profile on the host is "host, <interpreter version>". Never mix them in one cell; never present a host fact from a sandbox run.

## 2. Placement and invocation
- Code: `provenance/sb_provenance/` (sibling of `src/`, `installer/`, `processing/`; NOT shipped: never under `src/`, never in the wheel or the installer).
  Modules: `__init__.py`, `__main__.py`, `cli.py`, `limits.py`, `walk.py`, `kinds.py`, `output.py`, `manifest.py`, `inventory.py`, `textscan.py`, `similarity.py`, `sample.py`.
- Docs: `docs/provenance/TOOL_CONTRACT.md` (this text) and `docs/provenance/README.md` (usage; written by the last code card).
- Tests: `tests/sbprovenance/` with an `__init__.py` that puts `<repo>/provenance` on `sys.path` when it exists (same pattern as `tests/sbprocessing/__init__.py`).
- Allowed-new-locations guard: extended by the GUARD card with `PV_PROVENANCE_PREFIXES = ("./provenance/", "./docs/provenance/", "./tests/sbprovenance/")`.
- Invocation: `PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=provenance python3 -B -W error -m sb_provenance COMMAND ...`
- Commands:
  - `manifest ROOT --out DIR`
  - `inventory ROOT --out DIR [--bundle DIR]`
  - `textscan ROOT --out DIR [--terms-file FILE]`
  - `classify-check --scan FILE --classification FILE` (prints a short JSON result to stdout; writes nothing)
  - `similarity --subject ROOT --reference NAME=DIR [--reference NAME=DIR ...] --out DIR`
  - `sample ROOT --out DIR`
- Python subset AD-2 (CPython 3.11 and >=3.12 under `-W error`; no PurePath.as_uri, no pathlib glob/rglob/walk, no datetime.utcnow, no itertools.batched, no PEP 695). Standard library only, no new dependency.

## 3. Common rules
### 3.1 Output envelope (every command except classify-check)
Two files in `--out`: `<command>.json` and `<command>.md`. JSON text = `json.dumps(obj, sort_keys=True, indent=2, ensure_ascii=True) + "\n"`.
Top-level keys, exactly: `schema` (`"sb-provenance/1"`), `command`, `tool_version` (`"1"`), `limits` (list of the fixed sentences), `inputs`, `result`,
`environment`, `content_digest`.
- `inputs`: labels only (root basename, reference names, flags). NEVER an absolute path, host name, user name, clock time or environment variable.
- `result`: the deterministic payload. The same tree and the same inputs give byte-identical `result` on any interpreter, any host, any run.
- `environment`: interpreter implementation/version (`sys.version_info` triple as text) plus anything that depends on the interpreter or the installed toolchain.
- `content_digest` = sha256 hex of `json.dumps({all keys except "environment" and "content_digest"}, sort_keys=True, separators=(",", ":"), ensure_ascii=True)`.
- The `.md` file is rendered from the JSON only (no other input), deterministic, shows `content_digest` and the `limits` sentences at the top.
- stdout: one line per written file: `<filename> <sha256 of the file> <bytes>`. Nothing else on stdout. Diagnostics go to stderr.
### 3.2 Exit codes
0 done (findings are data, not failure); 1 unexpected internal error (traceback on stderr, no output left behind); 2 usage error; 3 refusal (unsafe path or input, nothing written); 4 `classify-check` found the classification incomplete or invalid.
### 3.3 Safety
- Subject and reference trees are read only. The tool never writes inside, never follows a symlink (records it), never executes, imports or compiles scanned code (it may call `ast.parse`; never `eval`, `exec`, `compile`, `__import__`, `importlib.import_module`, `runpy`, `pickle`, `marshal`).
- Refusals (exit 3, nothing written): a root that is missing, not a directory or a symlink; `--out` that exists and is not an empty directory; `--out` whose realpath is inside any input root or contains any input root; a reference tree that is inside the subject tree or contains it; a bad reference name (must match `[A-Za-z0-9._-]+`, unique).
- Output is written to a temporary name inside `--out` and renamed; a failure leaves no partial file.
- No network, no subprocess, no shell: static test over `provenance/` forbids imports of `socket ssl http urllib ftplib smtplib telnetlib xmlrpc subprocess multiprocessing ctypes pickle marshal shelve runpy` and the calls `os.system os.popen os.exec* os.spawn* eval exec compile` and `__import__`.
- Content scans read at most 2 MiB per file (`skipped_large` is reported with the path and size); unreadable files are reported (`unreadable`, errno name) and the run goes on.
- Secret-shaped, personal-data-shaped and reference-derived text is masked or omitted in outputs (see 6 and 7). Tool tests build secret-shaped and licence-text-shaped vectors at run time from fragments, so no such literal sits in the tree.
### 3.4 Walk rules
- Relative POSIX paths, sorted by their UTF-8 bytes. A path that cannot be encoded as strict UTF-8, or whose name holds a newline or a backslash, goes to `odd_names` and is excluded from digests (GNU `sha256sum` escapes such names).
- Excluded from the walk and from digests, but counted and reported: directories named `.git` (`excluded.git_dirs`), directories named `__pycache__` and files ending in `.pyc` (`excluded.pycache_dirs`, `excluded.bytecode_files`).
- A file is `empty` (size 0), `text` (strict UTF-8 decode and no NUL byte) or `binary`; a symlink is `symlink` (never read). `lines` (text only) = count of `\n` plus 1 if the last byte is not `\n`.

## 4. `manifest` (W3, tree anchor)
`result` keys: `tree_digest`, `file_count`, `byte_count`, `files`, `by_area`, `kinds`, `assets`, `excluded`, `symlinks`, `odd_names`, `unreadable`, `license_named_files`.
- `tree_digest` = sha256 hex of the text made of one line `"<sha256 of file>  ./<relative path>\n"` per file (sorted by UTF-8 bytes of the relative path). This is byte-identical to the GNU recipe
  `find . -type f -not -path './.git/*' -not -name '*.pyc' -not -path '*/__pycache__/*' -print0 | LC_ALL=C sort -z | xargs -0 sha256sum | sha256sum` (the recipe "TD"). A test must prove the equality with GNU `sha256sum` on a synthetic tree (skip with a stated reason only if the binary is missing).
- `files`: list of `{path, sha256, size, kind, lines}` (`lines` only for text).
- `by_area`: key = first path component (`(root)` for files at the root) → `{files, bytes, python_files, python_lines, text_lines}`.
- `kinds`: counts of `text`, `empty`, `binary`, `symlink`.
- `assets`: lists of paths per class, decided by lower-case extension: image `png jpg jpeg gif bmp ico webp tif tiff svg heic`; model `onnx gguf safetensors pt pth ckpt bin pkl pickle joblib npy npz h5 pb tflite mlmodel`; archive `zip whl pyz gz tgz tar bz2 xz 7z jar egg`; database `db sqlite sqlite3 sqlitedb mdb`; font `ttf otf woff woff2`; data `csv tsv jsonl parquet arrow feather`; document `pdf docx xlsx pptx odt`; `other_binary` = every `binary` file with none of these extensions. Expected for this tree: all lists empty.
- `license_named_files`: paths whose basename matches (case-insensitive) `^(licen[cs]e|copying|notice|copyright|authors|patents)(\..*)?$`.

## 5. `inventory` (W1 + W3 summary)
`result` (deterministic) keys: `pyproject`, `imports`, `license_named_files`, `bundle` (only with `--bundle`), `manifest_summary` (`tree_digest`, `file_count`, `kinds`).
`environment` keys: `interpreter`, `import_classification`, `distributions`, `build_tools`, `vendored_distributions`.
- `pyproject` (via `tomllib`): `project.name`, `project.version`, `requires-python`, `dependencies` (list, expected `[]`), `optional-dependencies` key names, `build-system.requires`, `build-backend`, `tool.setuptools.packages.find.where`, and the presence (true/false) of any `license`, `license-files`, `classifiers` entry mentioning "License".
- `imports`: for every `.py` file (the walk rules of 3.4, text only, `ast.parse`; a failure goes to `parse_failures` with the exception class name, not the message) group by area (first path component; `tests` split one level further, e.g. `tests/lifecycle`): per area a map `top-level module name -> number of files importing it`. Relative imports count as `"."`. `importlib.import_module("literal")` and `__import__("literal")` with a string literal count as that name and are listed in `dynamic_literal`; non-literal dynamic imports are listed in `dynamic_nonliteral` as `path:line`.
- `environment.import_classification`: per area three sorted lists `stdlib` (name in `sys.stdlib_module_names` of the RUNNING interpreter), `first_party` (a top-level package or module found under `src/`, `installer/`, `processing/`, `provenance/`, `scripts/`, or a top-level name directly under `tests/` or a `tests/<pkg>` package, plus `"."`), `third_party` (everything else). Expected: `third_party` empty in every area; the host run must show the same on its interpreters.
- `bundle` (the directory holds the release bundle files; the tool reads only): for each file `{name, size, sha256}`; `sha256sums_check` (every line of `SHA256SUMS` recomputed: ok/mismatch/missing); `provenance_json` (sha256 and the sorted top-level key names; no interpretation); for the `*.whl`: members `{name,size,sha256}`, dist-info member names, `METADATA` headers `Name, Version, Requires-Python, License, License-Expression, Requires-Dist (all), Classifier lines that contain "License"`, `entry_points.txt` text lines, `top_level.txt` lines, `record_check` (every member's hash and size equals its `RECORD` line; `RECORD` itself excluded); for the `*.pyz`: members `{name,size,sha256}`, presence of `__main__.py`, sorted top-level package names, and any member that is not under a first-party top-level name. A missing or extra file is reported, not an error. Wheel and pyz are opened with `zipfile` and never extracted to disk.
- `environment.distributions`: every installed distribution visible to `importlib.metadata` as `{name, version, license, license_expression, license_classifiers}` read from its own METADATA; `build_tools` = the subset named `setuptools`, `wheel`, `pip` (`not_installed` listed for any absent); `vendored_distributions` = `*.dist-info` and `*.egg-info` directories found under the installed `setuptools` package directory, same fields. The Python interpreter itself has no METADATA: it is recorded as `{"implementation","version","license":"not read by this tool"}`. A licence that is absent from METADATA is recorded as `null`, never guessed.

## 6. `textscan` (W2)
Scans every `text` file of at most 2 MiB, line by line (split on `\n`), with the rules below. A rule hit is `{hit_id, rule, path, line, excerpt}`; `hit_id` = `"H" + sha256(f"{rule}|{path}|{line}|{stripped line}").hexdigest()[:10]`. Hits are sorted by `(path, line, rule)`. The excerpt is the stripped line cut at 120 characters; masks: `S*` rules replace the matched text by its first 4 characters plus `…[len=N]`; `E1` keeps the first character of the local part, then `***@` and the domain; `T1` has the excerpt `[term hit]` (the term is never printed); `F1` and `M1` use the facts text below.
Rules (Python `re`, per line; `(?i)` = case-insensitive):
- `N1_copyright` `(?i)\bcopyright\b|©|\(c\)\s*(?:19|20)\d\d`
- `N2_all_rights` `(?i)\ball rights reserved\b`
- `N3_spdx` `(?i)spdx-(?:license-identifier|filecopyrighttext|filecontributor)`
- `N4_licence_grant` `(?i)\blicensed under\b|permission is hereby granted|without warranty of any kind|this program is free software|redistribution and use in source`
- `L1_licence_name` `\b(?:AGPL|LGPL|GPL|MPL|EUPL|CDDL|EPL)(?:-?[0-9](?:\.[0-9])?)?(?:-only|-or-later|\+)?\b|(?i:\b(?:apache license|apache-2\.0|mit license|bsd[- ][23]-clause|mozilla public license|creative commons|cc-by|unlicense|isc license|mit-0)\b)`
- `L2_mit_word` `\bMIT\b`
- `L3_licence_word` `(?i)\blicen[cs](?:e|es|ed|ing)\b`
- `U1_url` `https?://[^\s<>"')\]]+` (also summarised as `url_hosts`: lower-case host → count)
- `S1_private_key` `-----BEGIN [A-Z ]*PRIVATE KEY-----`
- `S2_aws_key_id` `\b(?:AKIA|ASIA)[0-9A-Z]{16}\b`
- `S3_github_token` `\bgh[pousr]_[A-Za-z0-9]{30,}\b|\bgithub_pat_[A-Za-z0-9_]{30,}\b`
- `S4_slack_token` `\bxox[abprs]-[A-Za-z0-9-]{10,}\b`
- `S5_jwt` `\beyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\b`
- `S6_assigned_secret` `(?i)\b(?:api[_-]?key|secret|token|passw(?:or)?d|bearer|authorization)\b\s*[:=]\s*["'][^"'\s]{8,}["']`
- `S7_long_hex` `\b[0-9a-fA-F]{40,}\b`
- `S8_sk_style_key` `\bsk-[A-Za-z0-9_-]{20,}\b`
- `E1_email` `[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}`
- `P1_abs_path` `(?<![A-Za-z0-9_.])/(?:Users|home|root|srv|mnt|opt|Volumes|var/lib)/[^\s"'`)\]]*|\b[A-Za-z]:\\+Users\\+`
- `T1_user_term`: each non-empty, non-`#` line of `--terms-file` is a case-insensitive substring; no terms file means no `T1` hit. The result records only the NUMBER of terms.
- `F1_fixture_file` (one hit per file, line 1): any file with a directory component (case-insensitive) in `fixtures fixture testdata test_data samples golden`; excerpt `size=<n> lines=<n> non_ascii_chars=<n>`.
- `M1_non_text_file` (one hit per file, line 0): every `binary` file and every `symlink`; excerpt `kind=<kind> size=<n>`.
`result` keys: `rules` (id, category, pattern text), `scanned_files`, `skipped_large`, `unreadable`, `hits`, `groups`, `rule_counts`, `url_hosts`, `terms_count`, `tree_digest`.
`groups`: one entry per `(rule, path)`: `{group_id: "<rule>|<path>", rule, path, count, first_line, hit_ids_digest}` (`hit_ids_digest` = sha256 of the sorted hit ids joined by `,`), sorted by `(path, rule)`. Classification is by GROUP.
### 6.1 Classification file and `classify-check`
`{"schema":"sb-provenance/classification/1","scan_content_digest":"<content_digest of the textscan json>","groups":{"<group_id>":{"class":"<CLASS>","reason":"<one sentence>"}}}`
Classes: `SCANNER_DEFINITION` (rule text or test vector of this review tooling), `POLICY_TEXT` (a document or test that discusses licence/provenance policy), `DOC_REFERENCE_URL` (documentation link), `SYNTHETIC_FIXTURE`, `TEST_VECTOR` (invented secret/PII-shaped value in a test), `DIGEST` (a hash value), `ENVIRONMENT_PATH_IN_DOC` (a path of this project's own deployment named in text), `THIRD_PARTY_TEXT`, `PERSONAL_DATA`, `SECRET`, `UNSURE`. The last four are FINDINGS; the others are benign classes. Every reason is non-empty, one sentence, and quotes no secret.
`classify-check --scan textscan.json --classification file.json` exits 0 when every group has exactly one valid class and reason, no unknown group is present and `scan_content_digest` equals the scan's `content_digest`; else exit 4. Stdout is one canonical JSON line: `{"complete": bool, "missing": [...], "unknown": [...], "invalid": [...], "digest_ok": bool, "class_counts": {...}, "findings": [group_id...]}`.

## 7. `similarity` (W5a)
Compares the subject tree with each named reference tree. Never prints reference text: outputs hold reference-relative paths, line numbers and counts only.
- Files considered: text files of at most 1 MiB with a lower-case extension in code `py js ts tsx jsx mjs cjs go rs java kt rb sh bash zsh ps1 c h cpp hpp cs php lua sql toml yaml yml json` or docs `md rst txt`; names of directories never entered: `.git node_modules dist build __pycache__ .venv venv vendor .next coverage target`; symlinks skipped. Counts of skipped files by reason are reported per tree.
- Tokens: docs (`md rst txt`): lower-cased words `[a-z0-9]+`, `k=8`, `w=6`. Code: `TOKEN_RE` = `"(?:\\.|[^"\\\n])*"|'(?:\\.|[^'\\\n])*'|[A-Za-z_][A-Za-z0-9_]*|[0-9][0-9A-Za-z_.]*|\S` over the whole file, `k=12`, `w=8`. Two views of code: `exact` (tokens as they are) and `normalized` (a string token becomes `S`, an identifier `N`, a number `0`, other tokens unchanged). Docs have the same view in both.
- Fingerprints: winnowing. The hash of a k-gram = the first 8 bytes (big-endian integer) of sha256 of the tokens joined by `\x1f`; in each window of `w` k-gram hashes keep the minimum, the rightmost one on ties; one fingerprint is `(hash, token_index)`; a file with fewer than `k+w-1` tokens is `skipped_small`. A file's fingerprint set is the set of its hashes. Token positions map to lines through token start offsets.
- Common filter: a hash present in 4 or more DISTINCT subject files, or in more than 20 reference files of one reference, is dropped from pair counting (the number dropped is reported).
- Pair statistics for each subject file S and reference file R: `shared` = size of the intersection of the two filtered sets; `containment` = shared / size of S's filtered set. Flag rule: view `exact`: `shared >= 20 and containment >= 0.30`, or `shared >= 60`; view `normalized`: `shared >= 40 and containment >= 0.50`, or `shared >= 120`. These constants are fixed and pinned by a test.
- `result` keys per view (`exact`, `normalized`): `parameters` (k, w, thresholds, common limits), `references` (per name: files, tokens, bytes, skipped counts), `subject` (files, tokens, skipped counts), `common_dropped`, `pairs_flagged` (for each flagged pair: subject path, reference name, reference relative path, shared, containment (4 decimals), up to 5 largest merged line spans for each side as `[first,last]`), `top_pairs` (the 25 highest `shared` pairs whether flagged or not, same fields), `per_subject_max` (subject path → highest containment and its reference name, only for files with containment >= 0.05). Ties are ordered by `(-shared, subject path, reference name, reference path)`. All floats are rounded with `round(x, 4)` and written through `json.dumps`.
- A pair is never reported twice for the same pair of files inside one view.

## 8. `sample` (W5b)
Picks a deterministic sample of distinctive text for an open-web search spot check. Product code only: `.py` files under `src/`, `installer/`, `processing/`, `scripts/` (not tests, not `provenance/`), and `.md` files under `docs/` (not `docs/provenance/`).
- Computes the manifest `tree_digest` first and records it.
- Candidates: `string` = an `ast.Constant` str (not part of an f-string) of at least 60 characters after strip with at least 6 words; `identifier` = a function, class or module-level constant name of at least 18 characters with at least 3 underscore-separated parts that is defined exactly once in the scanned code; `doc_sentence` = a sentence of at least 80 characters from a Markdown paragraph (not a table row, code fence or heading).
- A candidate is dropped when its text matches any textscan rule among `N1-N4 L1 L2 S1-S8 E1 P1 U1`, or contains a backslash path, or is entirely a hex digest. The dropped counts per reason are reported.
- Order: key = sha256 hex of `f"{tree_digest}|{kind}|{text}"`; sort ascending by key; take the first 15 `string`, 15 `identifier`, 10 `doc_sentence`. Each item: `{kind, path, line, query, length}`; `query` = the text cut at 100 characters at the last space (an identifier is its own query).
- `limits` additionally says: `Sample lines are chosen by a hash, not by importance.`

## 9. Receipts and evidence
- Sandbox card handoffs and host receipts both quote `content_digest` and the file sha256 lines the tool printed. A receipt that cannot name them is NOT RUN.
- Host receipt comment (default): `PV HOST-A v1 FULL TEXT` / `PV HOST-B v1 FULL TEXT` / `PV AUTHORSHIP v1 FULL TEXT`. Research comments: `PV TEXT CLASSIFICATION v1 FULL TEXT`, `PV WEB SAMPLE v1 FULL TEXT`. A failed or ambiguous check is recorded as FAIL / NOT RUN with the exact error; nothing is invented.
- Verdict words for any table: VERIFIED (named receipt or reproduced), PARTIAL, NOT RUN (exact reason), FAIL.

## 10. Severity scale for the report (used by sbarchitect, not by code)
- HIGH: a likely copy of third-party text or code whose licence is unknown or incompatible; a real secret or personal data in the tree; a fixture that may hold real note content.
- MEDIUM: a UNSURE classification or an UNMAPPED product file that the owner should look at; a licence notice that a vendored piece would require; an unreproduced host fact the conclusion rests on.
- LOW: no LICENSE file (known, owner decision B2), documentation links, build-tool licences recorded, tools not reviewed.
- INFO: counts, expected-empty results.
