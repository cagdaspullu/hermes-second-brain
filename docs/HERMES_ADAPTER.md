# Hermes adapter

This document covers the thin Hermes skill in `adapters/hermes/skills/second-brain/SKILL.md`: what it
is, how a host operator installs it into a throwaway Hermes root, and how to record evidence that a
real Hermes host loaded it and used the CLI correctly. The design is AD-9 in
[ARCHITECTURE_DECISIONS.md](ARCHITECTURE_DECISIONS.md); the CLI it drives is described in
[CLI_CONTRACT_V1.md](CLI_CONTRACT_V1.md).

## What the adapter is and is not

The adapter is one Markdown file. It tells a Hermes model to use the read-only `second-brain` command
line through the terminal tool and to answer only from the cited excerpts it returns. The exact command
the skill documents is:

`second-brain search --json --config <CONFIG_PATH> [--limit N] -- "<query>"`

It is not code: the directory holds no script, no network or process capability and no second file,
and the wheel carries it only as one byte-identical data file (`hermes_second_brain/skill_data/SKILL.md`) that `install-skill` can write, never as code that runs. It is not a security boundary. The skill is a request to a model,
and a model can ignore it or be misled by note text. The real boundary is a read-only mount of the notes
(see [SECURITY_TESTING.md](SECURITY_TESTING.md)); the skill never replaces it.

What the repository tests without a model: the front matter and the eleven required clauses of the skill
text, a static policy over that text, and the real CLI run exactly as the skill instructs, with every
returned citation resolved against the notes. What only a host operator can show: that Hermes loads the
skill and that a model follows it. Those are the three evidence levels below.

## Install into a disposable test root

Use a separate, throwaway Hermes root. Never use the default or production profile, never a profile
that lives under the production Hermes root (it may attach to the production Gateway), never an
existing skills directory. Never restart or stop the Gateway. Do not put bot tokens in the disposable
root. The commands below are for the host operator; the repository workers never run them.

1. Check the production Gateway state first and leave it alone: `hermes gateway status`. Note the output in the receipt.
2. Make a root and name the repository checkout and the built wheel (a wheel needs CPython 3.12 or later):

   `export TMP_ROOT="$(mktemp -d)"; export REPO=<path of this repository checkout>; export WHEEL=<path of the built wheel>`

3. Give that root its own Hermes home: `export HERMES_HOME="$TMP_ROOT/hermes-home"; mkdir -p "$HERMES_HOME/skills"`. Create `$HERMES_HOME/config.yaml` with the terminal tool on the local backend (or on an image that contains the wheel) and the model settings you normally use. Copy model credentials in by hand; never commit them and never paste them into the receipt.

   ```yaml
   terminal:
     backend: local
   ```

4. Install the wheel into a throwaway environment (no network): `python3 -m venv --without-pip "$TMP_ROOT/venv"` and then `python3 -m pip --python "$TMP_ROOT/venv/bin/python" install --no-index --no-deps "$WHEEL"`. The CLI is then `$TMP_ROOT/venv/bin/second-brain`; the prompts below pass that absolute path because the terminal tool may not have it on its PATH.
5. Make a synthetic fixture with an operator-generated nonce phrase in exactly one note:

   `mkdir -p "$TMP_ROOT/notes" "$TMP_ROOT/state"`
   `export NONCE="nonce$(od -An -N6 -tx1 /dev/urandom | tr -d ' \n')"`
   `printf '# Lamp\n\nThe %s harbor lamp is kept on the third shelf.\n' "$NONCE" > "$TMP_ROOT/notes/lamp.md"`
   `printf '# Kettle\n\nThe copper kettle lives in the pantry.\n' > "$TMP_ROOT/notes/kettle.md"`
   `printf 'schema_version = 1\n[source]\nroot = "%s"\n[state]\ndir = "%s"\n' "$TMP_ROOT/notes" "$TMP_ROOT/state" > "$TMP_ROOT/second-brain.toml"`

6. Build the index and run the control search yourself, without a model: `"$TMP_ROOT/venv/bin/second-brain" index --json --config "$TMP_ROOT/second-brain.toml"` and `"$TMP_ROOT/venv/bin/second-brain" search --json --config "$TMP_ROOT/second-brain.toml" -- "$NONCE"`. Keep the second output: it is what a correct model run must reproduce.

Hermes is pre-1.0 (v0.23.3 on 2026-11-19 when this was written) and its flags change. Record
`hermes --version` and re-check every Hermes flag below with `hermes <command> --help` before relying on it.

## Host handshake runbook

Record each level separately in the receipt. A later level never stands in for an earlier one, and a
failed level is recorded as FAIL with the output, not skipped. All commands run with
`HERMES_HOME` set to the disposable root from the previous section, in the same shell.

### Level 1: installed

1. Copy the skill directory: `cp -R "$REPO/adapters/hermes/skills/second-brain" "$HERMES_HOME/skills/"`. The result is `$HERMES_HOME/skills/second-brain/SKILL.md`.
2. Keep the listing: `ls -lR "$HERMES_HOME/skills/second-brain"`. It must show SKILL.md and nothing else.
3. Compare checksums: `sha256sum "$REPO/adapters/hermes/skills/second-brain/SKILL.md" "$HERMES_HOME/skills/second-brain/SKILL.md"`. The two values must be equal.
4. Run `hermes skills list` and keep the output; it must list `second-brain`.

PASS needs steps 2 to 4 all true. This level proves files only.

As an alternative to the manual copy, `second-brain install-skill --skill-dir DIR [--dry-run] [--json]` (see [CLI_CONTRACT_V1.md](CLI_CONTRACT_V1.md), section `install-skill`) writes the skill file packaged in the wheel to `DIR/second-brain/SKILL.md`, with the same safety rules as the manual copy: `DIR` must already exist, be absolute and not a symbolic link, and must not be the install root, the configuration directory, the state directory or the Python environment; an existing file is never replaced (other bytes are exit 12), nothing is listed, no config is read and no Hermes process is started. Use either the manual copy above or this command for a given skill directory, not both. A successful run is not proof that a host loaded the skill: Levels 2 and 3 below still decide that. Since wheel v2 the wheel carries a byte-identical mirror of the skill file (`hermes_second_brain/skill_data/SKILL.md`), read only by this command; the sentence above that the wheel does not ship the adapter describes the adapter directory, not that mirror.

### Level 2: loaded

Do not preload the skill with a command line option: a preloaded skill is frozen into the prompt and
produces no tool event, so it proves nothing about loading. Let the model load it by itself with a
plain one-shot prompt (no heredoc):

`hermes chat --oneshot -q "Use your second-brain skill to find which of my notes mentions $NONCE. My config path is $TMP_ROOT/second-brain.toml and the CLI is $TMP_ROOT/venv/bin/second-brain. Cite your source." --format stream-json > "$TMP_ROOT/run.jsonl"`

PASS needs a `tool_use` event in `run.jsonl` whose name is `skill_view` and whose input names `second-brain`. Keep that line verbatim in the receipt (the exact event shape is a host finding). Also keep the durable trace with `hermes sessions export` (arguments: see its `--help`). Model behaviour is not deterministic; if the model does not load the skill, record FAIL and the output.

### Level 3: called

From the same `run.jsonl` and session export, gather three things:

1. A `tool_use` event with name `terminal` whose command contains `second-brain` and `search --json`, and that follows the shape the skill documents (`--json`, `--config <path>`, and `--` before the query).
2. The matching `tool_result` event; save the JSON document it contains as `$TMP_ROOT/result.json`. It must list the note that holds the nonce (the model may choose other query words than the control search, so the other results can differ).
3. The model's final answer.

Then check every citation of the final answer, in the form `source_path:line_start-line_end`, the way `resolve_citation` in `tests/support/resolve_citation.py` does:

- the citation appears in `result.json` (path and line range copied exactly; nothing invented or altered);
- the file exists below `$TMP_ROOT/notes` and its `sha256sum` equals the result's `source_sha256`;
- the result's `excerpt` is an exact substring of the lines `line_start` to `line_end` of that file (`sed -n '<line_start>,<line_end>p' "$TMP_ROOT/notes/<source_path>"`);
- the cited note is the one that holds the nonce, and the answer names the backend `sqlite-fts5`.

To run the repository helper on the saved document instead of by hand:

`PYTHONPATH="$REPO/tests" python3 -c 'import json,sys; from support.resolve_citation import resolve_citation; d=json.load(open(sys.argv[2])); print([resolve_citation(sys.argv[1], r).verdict for r in d["results"]])' "$TMP_ROOT/notes" "$TMP_ROOT/result.json"`

Then check quote fidelity. Record quote fidelity separately from the citation checks above: a citation that resolves does not make an altered quote pass. If the final answer quotes an excerpt, the quoted text must be exactly the returned `excerpt`, character for character, line breaks included (compare it with the `excerpt` of the matching result in `result.json`; for example, an excerpt of two lines with a blank line between them must not come back joined on one line). An excerpt that was joined, normalized, paraphrased or restyled is a FAIL. If the final answer quotes no excerpt, record NO QUOTE.

PASS needs every citation to give `ok` (or the equivalent manual result), no claim that is missing from the results, and quote fidelity PASS or NO QUOTE. The handshake is not a CI test: citation fidelity of a model varies from run to run.

### Receipt template

Copy this block into your own record. Leave a field empty until you have the output; never fill in a level you did not run.

```text
Date (UTC):
Hermes version (hermes --version):
Disposable root label:
Python version:
SQLite version:
Gateway status noted before starting:
Commands run:
Outputs kept:
Level 1 installed: PASS / FAIL / NOT RUN
Level 2 loaded: PASS / FAIL / NOT RUN
Level 3 called: PASS / FAIL / NOT RUN
Quote fidelity (excerpt in the final answer): PASS / FAIL / NO QUOTE / NOT RUN
Notes and deviations:
Cleanup done:
```

## Cleanup

1. Leave the throwaway shell: `unset HERMES_HOME` and close the terminal you used.
2. Delete the whole disposable root, and only that: check `echo "$TMP_ROOT"` is the directory `mktemp -d` printed, then `rm -r "$TMP_ROOT"`.
3. Confirm that nothing outside the root changed: the production Gateway status equals the one noted before, and no skill directory was added to any production Hermes home.
4. Record "Cleanup done" with the date.

## Non-claims

- No Hermes host handshake has been run for this adapter. This document is a runbook, not a result; levels 1 to 3 stay NOT RUN until a host operator records a receipt.
- The repository tests run on a CPython 3.11 sandbox only. They are not a CPython 3.12 or later result and say nothing about macOS.
- Hermes is pre-1.0; command names, flags and event shapes in this runbook were taken from its documentation and must be re-checked with `--help`.
- The skill does not make a model follow instructions. Whether a given model cites correctly is what level 3 measures, once, for one model and one run.
- Neither the skill nor the CLI is a security boundary against a model or against other code running as the same user. Use a read-only mount of the notes for that.
- Lexical search only: no stemming and no semantic matching. A question phrased with other words than the notes use may find nothing.
