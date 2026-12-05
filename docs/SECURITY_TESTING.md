# Security testing (P1.6)

What the read-only boundary tests prove, what they do not prove, and what a host operator must still run.
Everything here uses synthetic fixtures only: invented notes, invented canary strings, a decoy environment
file, a decoy key directory under a temporary HOME and a fake secret in the environment. Nothing real is read.

## Non-claims (read first)

- The standalone CLI reads the source notes read-only: the only commands that write are `index` (state dir)
  and `install-skill` (exactly one file `<DIR>/second-brain/SKILL.md`, see "The install-skill write boundary"
  below). It is not a sandbox against other code running as the same OS user.
- There is no per-container disk quota.
- A hardlink inside the source root to a file outside it exposes that file's content to the indexer. This is
  an accepted, documented property (AD-5), not a sandbox; the mitigation is a dedicated read-only source
  mount (agent mode).
- The audit-hook test is a regression tripwire, not proof. It cannot see SQLite's own opens of the database
  and journal files, stat/lstat calls or ctypes use; hooks are process-wide and cannot be removed; a dir_fd
  open reports only the relative name.
- Results from the sandbox are CPython 3.11.18 / SQLite 3.46.1 only. Nothing here is evidence for CPython
  3.12 or later, for macOS or for a real read-only mount.

## How to run

From the repository root (the sub-package needs the top-level directory flag, otherwise discovery silently
runs nothing):

```
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src python3 -B -W error -m unittest discover -s tests/security -t tests -v
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src python3 -B -W error -m unittest discover -s tests/security -t tests -p test_os_read_only_boundary.py -v
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src python3 -B -W error -m unittest discover -s tests -v
```

The first command runs the whole security suite, the second only the OS-level module, the third the full
suite (which includes tests/security because it has an __init__.py). Read the "Ran N tests" line: N must be
greater than zero for the security suite. These forms were checked: discover -s tests/security without
-t tests, and python -m unittest tests.security.test_os_read_only_boundary without tests on the path, do
not work.

## Host operator runbook: real read-only mount

The mount-level module skips in the sandbox with this exact reason:
"host operator must provide a real read-only mount (see docs/SECURITY_TESTING.md)".

On a host with Podman, bind the synthetic golden notes read-only and point the variable at them (adapt the
image so it has Python >= 3.12 and this repository; the network stays off):

```
podman run --rm --network none -v <fixtures>:/ro-fixture:ro -v <repo>:/repo:ro \
  -e SECOND_BRAIN_TEST_RO_SOURCE=/ro-fixture -w /repo <image> \
  env PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src python3 -B -W error -m unittest discover \
  -s tests/security -t tests -p test_os_read_only_boundary.py -v
```

<fixtures> is a copy of tests/fixtures/golden/notes. The state directory of those runs is a writable
temporary directory inside the container, never inside /ro-fixture. With the variable set the module first
requires statvfs ST_RDONLY on that directory and fails (it does not skip) before it attempts any change.
It then asserts that the kernel refuses create, open-for-write, truncate, unlink, rename, mkdir, chmod,
symlink, hardlink and utime with EROFS, that doctor, status, index and search succeed in standalone and
agent mode, that source_mount_read_only is true, and that the bytes are unchanged.

Status of the host evidence: not produced by the sandbox. macOS arm64: no support claim. The owner-supplied
macOS arm64 results are recorded in [HOST_EVIDENCE_RUNBOOK.md](HOST_EVIDENCE_RUNBOOK.md#recorded-host-results)
and are not agent-reproduced. Agent mode stays disabled there until a human accepts the ST_RDONLY evidence for
a read-only volume.

## Matrix: acceptance bullet, test, where it ran

"Sandbox" = ran in the 3.11.18 / 3.46.1 sandbox. "Host" = needs an operator. Test names are
file::class::test and are checked to exist by test_security_testing_doc.py.

| Acceptance bullet | Test (file::class::test) | Sandbox | Host operator |
| --- | --- | --- | --- |
| Source tree unchanged by doctor, status, index, search (normal tree) | test_source_immutability.py::SourceImmutabilityTest::test_a_normal_tree_is_left_byte_identical | ran | - |
| Source tree unchanged (hostile tree: every symlink kind, FIFO, socket, hidden/archive, odd, long, Unicode and non-UTF-8 names, hardlink; the non-UTF-8 entry is created only where the filesystem allows it, otherwise one test is skipped with the precise reason) | test_source_immutability.py::SourceImmutabilityTest::test_a_hostile_tree_is_left_byte_identical | ran | - |
| The non-UTF-8 entry exists in the hostile tree when the filesystem can hold one; on a filesystem that rejects such names this is the one test that skips, with the precise reason | test_hostile_tree.py::HostileTreeOnThisFilesystemTest::test_a_non_utf8_name_is_part_of_the_hostile_tree_when_the_filesystem_can_hold_one | ran | - |
| The same expectations hold on a filesystem that rejects non-UTF-8 names (simulated only while the tree is built; the CLI child process is real): complete index, no error | test_path_confinement.py::HostileTreeOnAFilesystemThatRejectsNonUtf8NamesTest::test_the_index_is_complete_without_errors_and_still_indexes_exactly_the_notes_it_should | ran (simulation, not a macOS run) | - |
| The snapshot used for that proof can see every kind of change | test_tree_snapshot.py::ExactSnapshotSensitivityTest::test_notices_an_mtime_only_change | ran | - |
| Write/delete denial by the OS | test_os_read_only_boundary.py::HostReadOnlyMountTest::test_the_os_itself_denies_every_kind_of_change_with_erofs | skipped (reason above) | required |
| Mount reported read-only (statvfs ST_RDONLY) and commands work on it in both modes | test_os_read_only_boundary.py::HostReadOnlyMountTest::test_every_command_succeeds_and_leaves_the_bytes_unchanged_in_both_modes | skipped | required |
| The probe tells denial from success; the module skips with the exact reason; it refuses a directory that is not a read-only mount | test_os_boundary_skip_contract.py::OsModuleContractTest::test_a_directory_that_is_not_a_read_only_mount_is_refused_before_any_change | ran | - |
| Agent mode needs a read-only mount | test_os_read_only_boundary.py::AgentModeFailsClosedOnAWritableSourceTest::test_agent_mode_exits_nine_for_every_command_that_uses_the_config | ran (exit 9) | confirms true on the mount |
| Permission bits (WEAK, not mount evidence; skipped when the process bypasses permission bits, as in the default sandbox user which has CAP_DAC_OVERRIDE) | test_os_read_only_boundary.py::WeakChmodCopyTest::test_weak_permission_bits_deny_most_changes_with_eacces_but_not_chmod | skipped in the default sandbox; passed with capabilities dropped (see the card log) | - |
| Traversal: root with .. components, root that is a symlink, symlinked ancestor, dangling root | test_path_confinement.py::ConfiguredRootCanonicalisationTest::test_a_root_with_dotdot_components_is_canonicalised | ran | - |
| Symlink (file, directory, dangling, cycle, outside the root) never followed or indexed; FIFO and socket never opened | test_path_confinement.py::SymlinkAndSpecialFileConfinementTest::test_only_regular_notes_inside_the_root_are_indexed_and_nothing_outside_is_read | ran | - |
| Same with the default excludes switched off | test_path_confinement.py::SymlinkAndSpecialFileConfinementTest::test_switching_the_default_excludes_off_still_never_follows_links_or_opens_special_files | ran | - |
| Hidden and archive directories excluded by default | test_path_confinement.py::SymlinkAndSpecialFileConfinementTest::test_only_regular_notes_inside_the_root_are_indexed_and_nothing_outside_is_read | ran | - |
| scan.exclude cannot widen access (rejected with CONFIG_INVALID, exit 3, naming scan.exclude[N]) | test_path_confinement.py::ExcludeGlobsCannotWidenAccessTest::test_widening_looking_globs_are_rejected_with_the_offending_index | ran | - |
| State dir equal to, inside or containing the source, also through symlinks and .. | test_path_confinement.py::StateDirectoryMustStayOutsideSourceTest::test_state_dir_below_a_symlink_to_the_source_root | ran | - |
| index never writes under the source root | test_path_confinement.py::StateDirectoryMustStayOutsideSourceTest::test_state_dir_inside_the_source_root_even_when_it_does_not_exist_yet | ran | - |
| Hardlink: ordinary indexed note, never written, removing it leaves the other inode untouched | test_hardlink_behavior.py::HardlinkBehaviorTest::test_deleting_the_link_from_the_source_leaves_the_other_inode_untouched | ran | - |
| No access to sibling roots, decoy dotenv file, decoy key directory, agent socket (audit tripwire) | test_audit_tripwire.py::TripwireOnTheRealCodeTest::test_there_are_no_policy_violations_and_no_leaked_decoys | ran | - |
| The tripwire is not vacuous (open, write, socket, subprocess, follow-symlink, read-canary mutations) | test_audit_tripwire.py::TripwireFiresOnInjectedOffencesTest::test_a_scanner_that_follows_symlinks_is_reported | ran | - |
| No network, process or native-code capability; write-capable code only in allow-listed adapter functions | test_static_capability_scan.py::CapabilityScanOfSourceTest::test_every_write_capable_site_is_allow_listed | ran | - |
| No production socket is reachable: no socket, subprocess or ctypes import and no such event | test_static_capability_scan.py::CapabilityScanOfSourceTest::test_no_forbidden_import_or_dynamic_import_exists_anywhere | ran | - |
| Prompt injection: instruction-like text returned only as data in escaped JSON | test_prompt_injection.py::HostileNoteTest::test_json_returns_the_hostile_text_as_a_string_value_of_the_excerpt_only | ran | - |
| Text mode never emits raw control sequences; a file name cannot forge result lines | test_prompt_injection.py::HostileFileNameTest::test_text_mode_names_cannot_inject_lines_or_raw_escapes | ran | - |
| Notes with NUL are scan errors, other notes still searchable | test_prompt_injection.py::HostileNoteTest::test_a_note_with_a_nul_character_is_a_scan_error_and_other_notes_still_work | ran | - |
| Redaction: no environment secret, dotenv secret or key text in any output or in the index | test_audit_tripwire.py::TripwireOnTheRealCodeTest::test_there_are_no_policy_violations_and_no_leaked_decoys | ran | - |
| install-skill writes exactly one file with the packaged bytes (dry run writes nothing, a repeat is unchanged, a modified file stays byte-equal, relative, missing and symlink directories are refused) | test_wv2_boundary_end_to_end.py::InstallTest::test_an_install_writes_exactly_one_file_with_the_packaged_bytes | ran (subprocess) | - |
| The write-capable skill directory adapter is reachable only from InstallSkill (attribute walk over the built application) | test_wv2_boundary_composition.py::BuiltApplicationTest::test_the_adapter_instance_sits_only_below_install_skill | ran | - |
| The same, in the source of the composition root (one adapter object, handed straight to InstallSkill) | test_wv2_boundary_composition.py::CompositionSourceTest::test_the_adapter_object_is_handed_only_to_install_skill | ran | - |
| doctor, status, index and search never open, stat, list or create anything inside a Hermes-shaped canary directory (canary tree identical afterwards) | test_wv2_boundary_readonly_commands.py::ReadOnlyCommandsDoNotTouchTheCanaryTest::test_no_command_opens_stats_lists_or_creates_anything_inside_the_canary_home | ran | - |
| That tripwire is not vacuous (a command that lists, stats, opens or creates inside the canary is reported) | test_wv2_boundary_readonly_commands.py::TripwireIsNotVacuousTest::test_a_listing_of_the_hermes_home_by_a_command_is_reported | ran | - |
| install-skill touches only the contract paths and never lists a directory (real adapters, canary-filled Hermes-shaped directory) | test_wv2_skill_adapter_audit.py::HermesShapedInstallTest::test_a_real_install_touches_only_the_contract_paths_and_every_canary_is_identical_afterwards | ran | - |
| install-skill never reads a config file (missing SECOND_BRAIN_CONFIG, no config) | test_wv2_cli_install_skill.py::NeverReadsTheConfigTest::test_it_works_with_a_missing_explicit_config_in_the_environment_and_never_opens_it | ran | - |

## The install-skill write boundary

Since wheel v2 the only commands that write are `index` (state dir) and `install-skill` (exactly one file
`<DIR>/second-brain/SKILL.md`). `install-skill` writes below a directory the caller names, creates only
`<DIR>/second-brain` (when absent), one temporary file there and the target, never replaces a file, never lists
`DIR`, never reads a config and never detects a Hermes directory. The rows at the end of the matrix are the proof:
the end-to-end test shows exactly one new file with the packaged bytes, the composition tests show that only
`InstallSkill` holds the write-capable adapter, and the canary test runs `doctor`, `status`, `index` and `search`
in a world whose HOME holds a Hermes-shaped canary directory (named by `HERMES_HOME`) and finds no open, stat,
listing or creation inside it.

Limits, in addition to the non-claims above: the audit hook has no stat event, so the canary test wraps `os.stat`,
`os.lstat` and `os.access` as well; native code (SQLite's own opens, `DirEntry.stat`) stays invisible to both, so this
is a regression tripwire, not proof. The static capability scan allow-lists the write functions of
`adapters/skill_directory.py` one by one, each with a reason, and keeps the write flags out of every other module.
The skill directory protection (install root, config dir, state dir, Python environment) uses the environment given
to the composition; with no home known, the XDG defaults are skipped. A custom `state.dir` and a custom installer
`--prefix` are not known to `install-skill`. This is the same-user threat model and sandbox evidence only (CPython
3.11.18); it says nothing about a Hermes host loading the installed file.

## Filesystem capabilities

Some fixtures depend on what the filesystem under the temporary directory can hold. The tests detect that
capability from the created tree; they never branch on the platform name, and Linux coverage is unchanged.

- Non-UTF-8 file names. tests/fs_helpers.py `create_raw_named_file` creates the raw name b"bad-name-\xff.md"
  and treats only a refusal of that creating open with errno.EILSEQ (APFS) or errno.EINVAL (for example
  macOS exFAT, strict-encoding casefold filesystems) as "this filesystem cannot hold such a name". The errnos are
  compared by symbol because EILSEQ is 84 on Linux and 92 on macOS. Every other OSError propagates. On such a
  filesystem the hostile tree leaves out that one kind (CreatedTree.skipped holds the precise reason) and the
  index exit code and error list the tests expect are derived from the created tree (0 and none instead of 10
  and bad_name); the only skip this adds is the dedicated test named in the matrix above. The scanner's own
  real-filesystem bad_name test already skipped on such a filesystem and now gives the same precise reason. The bad_name behaviour itself stays
  covered everywhere by the in-memory scanner tests.
- Case and normalisation. A default APFS volume is case-insensitive and normalisation-insensitive, so paths that
  differ only by case (archive / Archive) cannot coexist. The exclusion fixtures give every name its own
  numbered parent directory, so no two created paths differ only by case and all eight default-excluded names
  are exercised on every filesystem; `case_alias_groups` (pure, unit-tested) states this and a guard test pins it.
- The simulation of a rejecting filesystem (`rejecting_raw_names`) only patches Python's open() while a tree is
  built in the test process. It is a regression aid, not a macOS run: no macOS result is produced here, see the
  [recorded host results](HOST_EVIDENCE_RUNBOOK.md#recorded-host-results).

## Behaviour documented by the tests

- Configured source root: a root with .. components or one that is itself a symlink is canonicalised with
  realpath (strict) and the canonical path is what is used and shown. A dangling root fails closed
  (CONFIG_INVALID).
- scan.exclude can only remove paths. An empty glob, one over 256 characters, one with NUL or a backslash,
  one starting with / or !, one with a .. component, or more than 256 globs is rejected with CONFIG_INVALID
  (exit 3); the error names scan.exclude[N]. Accepted globs only ever shrink the indexed set.
- use_default_excludes = false removes only the default excludes (dot-prefixed components, archive
  directories); symlink and non-regular-file rules stay in force. A name such as ..foo.md starts with a dot
  and is therefore excluded by default.
- State dir: it may not equal, lie under or contain the source root, also when the overlap only appears
  after resolving .. or a symlink. Such a config fails closed and creates nothing.
- Text presenter sanitising rule: every control character except newline and tab (C0, DEL, C1, U+2028,
  U+2029, bidi controls) is shown as a visible \xNN or \uNNNN escape, and a newline inside a single-line
  field (a file name, a message) is shown as \n so it cannot start a forged line. JSON mode relies on JSON
  escaping plus the extra escapes of AD-4.
- Audit tripwire policy (tests/security/audit_policy.py): absolute opens only under the source root, the state
  dir, the config file, the standard library, site-packages and the package source; relative-name opens only
  with names of regular files and directories that exist in the source root (canary names are unique);
  write-type events only under the state dir (os.makedirs may create its missing parents); no socket,
  subprocess, exec, spawn, fork, ctypes or network-client event; sqlite3 connections only to :memory: or
  under the state dir. The documented ignore list is empty.
- Static capability scan: tests/security/capability_scan.py (rules) and test_static_capability_scan.py (the
  allow-list with a reason per entry; stale entries also fail).

## Defects found by this suite

- D1 (fixed): the text presenter let a newline inside a file name start a line that looked like a result
  header or a "not indexed:" line. Fix: adapters/text_presenter.py now shows a newline inside a single-line
  field as \n. Regression tests: test_prompt_injection.py::HostileFileNameTest and
  test_adapter_search_presenters.py::TextSearchTest::test_a_newline_in_the_path_cannot_start_a_forged_result_line.
