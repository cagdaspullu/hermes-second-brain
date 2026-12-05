# hermes-second-brain

Search your Markdown notes from the command line, and give an AI agent a way to quote them exactly.

`hermes-second-brain` reads a folder of Markdown notes, builds a small SQLite index from it, and searches that index by keyword. Every hit comes back with the note's path, the line range, a SHA-256 of the note and an excerpt: the beginning of the passage, at most its first 600 characters. The line range covers the whole passage, so a long passage is shown only in part. Whatever you put on top (a shell script, or an agent such as Hermes) can point at the exact place an answer came from.

I wanted something I could trust near my notes, so it is boring on purpose. It never writes to the notes folder. It needs nothing beyond Python. The search is plain keyword matching: no embeddings, no reranking, no server.

## Status

Version 0.1.0, early alpha, one person's project.

So far I have installed it with pip and run it on Linux x86_64 (Python 3.12 and 3.14) and on macOS arm64 (Python 3.13 from conda). On Linux I also installed it with `uv tool install` and with `pipx install`, both from the wheel file. That is a record of what I tried, not a promise that it works elsewhere. I have not tried Windows.

## How it works

```mermaid
flowchart LR
    notes["Your Markdown notes<br/>(never written to)"] --> scan["Scan<br/>skips hidden files, archive folders, symlinks"]
    scan --> chunk["Split into passages<br/>(up to 1,100 characters)"]
    chunk --> index[("SQLite FTS5 index<br/>in a separate state folder")]
    query["second-brain search"] --> index
    index --> hits["Cited passages<br/>path, lines, SHA-256, excerpt"]
    hits --> agent["Hermes skill<br/>or your own script"]
    agent --> answer["An answer that points<br/>back to your notes"]
```

The index lives in a state folder that must be outside your notes. `second-brain index` builds a fresh index next to the old one and swaps it in when it is complete, so a search never sees a half-built file.

## Install

You need Python 3.12 or newer, and the SQLite that ships with it must have FTS5 (most builds do).

```
pip install hermes-second-brain
```

If you prefer an isolated command-line tool, use `pipx install hermes-second-brain` or `uv tool install hermes-second-brain`. I tried both on Linux, installing from the wheel file rather than from PyPI, and both worked.

Then check your setup:

```
second-brain doctor
```

You should see `ok    fts5` followed by your SQLite and Python versions. If FTS5 is missing, `doctor` fails, and `index` and `search` exit with code 4. `status` and `install-skill` do not need it. There is no slower fallback.

## Quick start

Create `~/.config/second-brain/config.toml`. You can keep it somewhere else and pass `--config PATH`, or point the `SECOND_BRAIN_CONFIG` environment variable at it.

```toml
schema_version = 1

[source]
root = "/path/to/notes"           # absolute path to your notes folder

[state]
dir = "/path/to/state"            # optional; default: second-brain under $XDG_STATE_HOME, else ~/.local/state

[scan]
exclude = ["drafts"]              # optional; extra things to skip
```

The state folder cannot be your notes folder, sit inside it, or contain it. Build the index and search it:

```
second-brain index
second-brain search sqlite keyword
```

A result looks like this (the score will differ with your notes):

```
1. reading.md:1-7  1.74504249e-06
    # Reading list

    Things I want to read this month.

    ## Databases

    SQLite FTS5 gives fast keyword search without a server.
```

The number after the line range is the match score (SQLite's bm25 rank with the sign flipped, so higher is better). It is a small number, around 1e-6 for common words, and only useful for comparing hits within one search. Add `--json` if a program is reading the output, and `--limit N` (1 to 50, default 10) to change how many hits you get.

When you add or edit notes, run `second-brain index` again. `second-brain status` tells you whether the index is `fresh` or `stale` and how many notes were added, changed or deleted since the last build.

## How search behaves

Every word in your query has to appear in the same passage. Case and accents are ignored, so "cafe" finds "Café", and the Turkish dotted and dotless i are both treated as plain i. Beyond that, words are matched as written: there are no operators, no wildcards, no stemming and no synonyms. If you search for "tomato" you will not find "tomatoes". A passage is a run of paragraphs up to 1,100 characters, so a very long paragraph can be split.

## What counts as a note

A note is a regular file ending in `.md` or `.markdown`, in any letter case. By default the scan skips:

- anything whose name starts with a dot, such as `.git`, `.obsidian` and `.DS_Store`
- folders called `archive`, `archives` or `_archive`
- symlinks, which are never followed
- files larger than 8 MiB, or that are not valid UTF-8 (these are counted as scan errors, and `status` shows the count)

`scan.exclude` takes globs and can only remove more paths, never add. A glob without a slash matches a name at any depth, and `**` matches any number of folders. `use_default_excludes = false` turns off the dot and archive rules, but never the symlink rule.

## Using it with Hermes

The package carries a short skill file for the [Hermes](https://github.com/NousResearch/hermes-agent) agent. It tells the agent to answer from your notes only through `second-brain search`, and to quote what comes back. To put the file in place:

```
second-brain install-skill --skill-dir /path/to/your/hermes/skills
```

The folder must already exist and be an absolute path. The command writes one file, `second-brain/SKILL.md`, inside it. It never overwrites a file that is already there (an identical file is left as it is and a different one is refused with an error), and `--dry-run` shows what it would do without writing anything. Copying the file does not prove that your Hermes loads it, so ask the agent a question about your notes to find out.

You can also copy `SKILL.md` by hand, or ignore the skill and call `second-brain search --json` from your own code.

## Safety

- The notes folder is read only as far as this tool goes. `index` writes inside the state folder and nowhere else, and `install-skill` writes the one file described above.
- No command uses the network.
- Symlinks are never opened, so a link cannot pull in a file from outside your notes. A hard link is different: it is an ordinary file, so a hard link inside the folder to a file outside would be indexed. If that matters, put the notes on a read-only mount and set `mode = "agent"` under `[security]`. In that mode the tool refuses to run unless it can see the mount is read only.

## Exit codes

`0` means success. `2` is a usage error. `3` is a bad or missing config, `4` means SQLite has no FTS5, `5` means you have not built an index yet, and `6` means the index is damaged or belongs to another notes folder. `7` means the search query is not valid, `8` is an I/O error, and `9` means the notes folder is not read only while `mode = "agent"` is set. `10` means the index was built but some files could not be indexed. `11`, `12` and `13` come from `install-skill`: an unusable target folder, an existing file that is different, and a failed integrity check on the packaged skill. With `--json` the errors of the other codes are printed as JSON on stdout; a usage error (`2`) is still plain text from the argument parser.

## Removing it

`pip uninstall hermes-second-brain` removes the program. Your config file, the state folder and any `SKILL.md` you installed stay where they are, so delete them yourself if you want them gone.

## License

MIT. See the `LICENSE` file.
