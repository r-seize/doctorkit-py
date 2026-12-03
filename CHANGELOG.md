# Changelog

All notable changes to `doctorkit-core` are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/).

## [0.1.4] - Unreleased

### Added
- `details` field on `CheckResult`/`CheckRecord`/the JSON `checks[]` entries: a plain dict of structured diagnostic data (e.g. `{"command": ..., "exit_code": ..., "stdout": ..., "stderr": ...}`). Surfaced in the JSON payload, the TAP diagnostic block, and (with `verbose=True`) printed under the check line in human output.
- `exec_check` (process): runs an arbitrary command through a shell and validates its exit code (default: must be `0`), plus optional `stdout_match` / `stderr_match` patterns. The command, exit code, and captured stdout/stderr are exposed on the result's `details`.

No breaking changes — drop-in replacement for `doctorkit-core@0.1.3`.

## [0.1.3] - 2026-10-11

### Added
- `port_available_check` (network): verifies that a local port is free, the opposite of `tcp_check`. Fails with `"Port <n> is already in use"` when the port is already bound. Options: `host` (default `0.0.0.0`).
- `git_status_check` (process): verifies that the git working tree is clean. Fails with the number of uncommitted changes, or if the directory isn't a git repository. Options: `cwd`.
- `file_content_check` (filesystem): verifies that a file matches (or doesn't match) a regex pattern, generalizing the pattern already used by `envfile_vars_check` to any file. Options: `should_match` (default `True`; set `False` to assert the pattern is absent).
- `enabled` check option on `check()`/`add()`: a boolean, or a callable evaluated at run time (e.g. `enabled=lambda: "CI" not in os.environ`). A disabled check behaves as if it were never registered.
- GitHub Actions annotations: new `github_actions=True` run option emits `::error::`/`::warning::` workflow commands for every fail/warn/error check, so failures surface as inline annotations on the PR diff. Ignored when combined with `json_output`, `junit_xml`, or `tap`.
- Markdown output: new `markdown=True` run option emits a Markdown results table instead of human output. `markdown_file` writes the same table to a file independently of stdout, pairing naturally with GitHub's `$GITHUB_STEP_SUMMARY`.
- `summary.total`: `RunSummary` and the JSON payload now expose `total` (`ok + warn + fail + skipped`).

No breaking changes — drop-in replacement for `doctorkit-core@0.1.2`.

## [0.1.2] - 2026-09-23

### Added
- `ssl_cert_check` (network): verifies TLS certificate validity and upcoming expiry. Returns `warn` when expiry is within `min_days_remaining` days (default 14). Returns `fail` if the certificate is already expired or the TLS handshake fails. Options: `port` (default 443), `min_days_remaining`, `timeout` (default 10s).
- `disk_space_check` (filesystem): verifies available disk space using `shutil.disk_usage`. Fails when free space falls below `min_free_gb` (default 1 GB). Defaults to the home directory. Options: `min_free_gb`.
- TAP version 13 output: new `tap=True` run option emits TAP v13, consumable by any compatible reporter. Test lines use the tag/check-name format. Skipped checks include a `# SKIP` directive. Failed/warn checks include a YAML diagnostic block.
- `RunSummary.error`: new field that counts checks that raised an unexpected exception, separately from `summary.fail`. Additive change — `summary.fail` behaviour is unchanged.
- `total_ms` in JSON output: the JSON payload now exposes `total_ms` (total wall-clock time in ms), matching what `run_detailed()` already returned.

## [0.1.1] - 2026-09-21

### Changed
- Package published as `doctorkit-core`. The PyPI/npm-aligned name is `doctorkit-core`, matching the TypeScript package (`pip install doctorkit-core`).

### Fixed
- Corrected repository URL in `pyproject.toml` (now points to `doctorkit-py`).
- Publish workflow triggers on release edited and supports manual dispatch.
- Loosened timeout duration assertion to reduce flakiness on slow CI runners.

## [0.1.0] - 2026-07-30

### Added
- Health-check engine for CLI tools. Declare checks, get structured diagnostics with zero dependencies.
- Check registration: `@doctor.check()` (decorator) and `doctor.add()` (programmatic, for loops).
- Dependency chains: `depends_on` cascade-skips downstream checks when a dependency fails.
- Wave-based parallel execution: DAG scheduling with `concurrent.futures`, configurable with `max_concurrency`.
- Per-check timeouts and retries: abandon hanging checks cleanly (background thread enforcement).
- Slow check detection: flag passing checks that take too long (global or per-check threshold).
- Human, JSON, and JUnit XML output: human output for terminals, JSON/XML for CI pipelines.
- File output: `json_file` / `junit_file` write results to files independently of stdout format.
- Fix callbacks: register repair functions that run automatically on `run(fix=True)`.
- `run_detailed()`: returns a structured `RunResult` instead of a bare exit code, for programmatic use.
- Built-in check library: `env`, `filesystem`, `network`, `process` factories with zero extra dependencies.
- `doctorkit init`: scans your project and generates a starter `doctor.py`.

[0.1.3]: https://github.com/r-seize/doctorkit-py/releases/tag/v0.1.3
[0.1.2]: https://github.com/r-seize/doctorkit-py/releases/tag/v0.1.2
[0.1.1]: https://github.com/r-seize/doctorkit-py/releases/tag/v0.1.1
[0.1.0]: https://github.com/r-seize/doctorkit-py/releases/tag/v0.1.0
