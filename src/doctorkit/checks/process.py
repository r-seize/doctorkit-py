"""doctorkit.checks.process - command availability and version check factories."""
from __future__ import annotations

import re
import shutil
import subprocess
from typing import Callable, Optional, Pattern, Tuple, Union

from .._types import CheckResult

_MAX_DETAIL_LEN = 2000


def _truncate(s: str, max_len: int = _MAX_DETAIL_LEN) -> str:
    return s if len(s) <= max_len else s[:max_len] + "…"


def command_check(
    cmd: str,
    *,
    min_version: Optional[str] = None,
    version_flag: str = "--version",
) -> Callable[[], CheckResult]:
    """Return a check function that verifies *cmd* is on PATH.

    If *min_version* is given (e.g. "18.0"), the reported version must be
    greater than or equal to it.  Version strings are compared numerically
    segment by segment (X.Y.Z).
    """
    def _check() -> CheckResult:
        path = shutil.which(cmd)
        if path is None:
            return CheckResult(
                status="fail",
                message=f"{cmd} not found on PATH",
                hint=f"Install {cmd} and ensure it is on your PATH",
            )

        if min_version is None:
            return CheckResult(status="ok", message=f"{cmd} found at {path}")

        try:
            result = subprocess.run(
                [cmd, version_flag],
                capture_output=True,
                text=True,
                timeout=5,
            )
            first_line = (result.stdout + result.stderr).strip().split("\n")[0]
            version = _extract_version(first_line)

            if version is None:
                return CheckResult(
                    status="warn",
                    message=f"{cmd} found but version unreadable: {first_line!r}",
                )
            if _version_gte(version, min_version):
                return CheckResult(status="ok", message=f"{cmd} {version}")
            return CheckResult(
                status="fail",
                message=f"{cmd} {version} is below minimum {min_version}",
                hint=f"Upgrade {cmd} to {min_version} or higher",
            )
        except Exception as exc:  # noqa: BLE001
            return CheckResult(
                status="warn",
                message=f"{cmd} found but version check failed: {exc}",
            )

    return _check


def exec_check(
    command: str,
    *,
    cwd: Optional[str] = None,
    expected_exit_code: int = 0,
    stdout_match: Optional[Union[str, Pattern[str]]] = None,
    stderr_match: Optional[Union[str, Pattern[str]]] = None,
    timeout: float = 5.0,
) -> Callable[[], CheckResult]:
    """Return a check function that runs *command* through a shell and
    validates its exit code, stdout, and/or stderr.

    *command* is passed to the shell as-is (``subprocess.run(..., shell=True)``),
    so it may contain pipes, redirection, or multiple words (e.g. "npm test").
    The command, exit code, and captured stdout/stderr are exposed on the
    result's ``details``.
    """
    stdout_pattern = re.compile(stdout_match) if isinstance(stdout_match, str) else stdout_match
    stderr_pattern = re.compile(stderr_match) if isinstance(stderr_match, str) else stderr_match

    def _check() -> CheckResult:
        try:
            result = subprocess.run(
                command,
                shell=True,
                cwd=cwd,
                capture_output=True,
                text=True,
                timeout=timeout,
            )
        except subprocess.TimeoutExpired:
            return CheckResult(
                status="fail",
                message=f"{command} timed out after {timeout:.0f}s",
                details={"command": command, "exit_code": None, "stdout": "", "stderr": ""},
            )

        stdout = result.stdout or ""
        stderr = result.stderr or ""
        details = {
            "command": command,
            "exit_code": result.returncode,
            "stdout": _truncate(stdout),
            "stderr": _truncate(stderr),
        }

        if result.returncode != expected_exit_code:
            return CheckResult(
                status="fail",
                message=f"{command} exited with code {result.returncode}, expected {expected_exit_code}",
                hint=stderr.strip().splitlines()[0] if stderr.strip() else None,
                details=details,
            )
        if stdout_pattern is not None and not stdout_pattern.search(stdout):
            return CheckResult(
                status="fail",
                message=f"{command} stdout did not match {stdout_pattern.pattern!r}",
                details=details,
            )
        if stderr_pattern is not None and not stderr_pattern.search(stderr):
            return CheckResult(
                status="fail",
                message=f"{command} stderr did not match {stderr_pattern.pattern!r}",
                details=details,
            )
        return CheckResult(status="ok", message=f"{command} exited {result.returncode}", details=details)

    return _check


def git_status_check(*, cwd: Optional[str] = None) -> Callable[[], CheckResult]:
    """Return a check function that verifies the git working tree at *cwd* is clean.

    Fails with the number of uncommitted changes if ``git status --porcelain``
    reports any, or if *cwd* is not a git repository.
    """
    def _check() -> CheckResult:
        try:
            result = subprocess.run(
                ["git", "status", "--porcelain"],
                capture_output=True,
                text=True,
                timeout=5,
                cwd=cwd,
            )
            if result.returncode != 0:
                message = result.stderr.strip() or "git status failed"
                return CheckResult(
                    status="fail",
                    message=f"git status failed: {message}",
                    hint="Ensure git is installed and this directory is a git repository",
                )

            changed = [line for line in result.stdout.split("\n") if line.strip()]
            if not changed:
                return CheckResult(status="ok", message="working tree clean")
            return CheckResult(
                status="fail",
                message=f"{len(changed)} uncommitted change(s)",
                hint="Run: git status",
            )
        except Exception as exc:  # noqa: BLE001
            return CheckResult(
                status="fail",
                message=f"git status failed: {exc}",
                hint="Ensure git is installed and this directory is a git repository",
            )

    return _check


def _extract_version(text: str) -> Optional[str]:
    m = re.search(r"(\d+\.\d+(?:\.\d+)?)", text)
    return m.group(1) if m else None


def _version_gte(v: str, minimum: str) -> bool:
    def parse(s: str) -> Tuple[int, ...]:
        return tuple(int(x) for x in s.split("."))
    try:
        return parse(v) >= parse(minimum)
    except ValueError:
        return False
