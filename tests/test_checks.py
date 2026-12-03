"""Tests for doctorkit built-in check factories."""
import os
import tempfile
import unittest.mock as mock

import pytest

from doctorkit.checks.env import env_check, envfile_check, envfile_vars_check
from doctorkit.checks.filesystem import (
    dir_exists_check,
    disk_space_check,
    file_content_check,
    file_exists_check,
    writable_check,
)
from doctorkit.checks.network import port_available_check, ssl_cert_check
from doctorkit.checks.process import command_check, exec_check, git_status_check, _extract_version, _version_gte


# ---------------------------------------------------------------------------
# env checks
# ---------------------------------------------------------------------------


class TestEnvCheck:
    def test_variable_set(self, monkeypatch):
        monkeypatch.setenv("MY_VAR", "hello")
        result = env_check("MY_VAR")()
        assert result.status == "ok"
        assert "MY_VAR" in result.message

    def test_variable_missing(self, monkeypatch):
        monkeypatch.delenv("MY_VAR", raising=False)
        result = env_check("MY_VAR")()
        assert result.status == "fail"
        assert "MY_VAR" in result.message

    def test_pattern_match(self, monkeypatch):
        monkeypatch.setenv("MY_VAR", "sk-ant-abc123")
        result = env_check("MY_VAR", pattern=r"sk-ant-.+")()
        assert result.status == "ok"

    def test_pattern_no_match(self, monkeypatch):
        monkeypatch.setenv("MY_VAR", "wrong")
        result = env_check("MY_VAR", pattern=r"sk-ant-.+")()
        assert result.status == "fail"
        assert "format" in result.message

    def test_custom_hint(self, monkeypatch):
        monkeypatch.delenv("MISSING", raising=False)
        result = env_check("MISSING", hint="custom hint")()
        assert result.hint == "custom hint"


class TestEnvfileCheck:
    def test_existing_file(self, tmp_path):
        f = tmp_path / ".env"
        f.write_text("FOO=bar")
        result = envfile_check(str(f))()
        assert result.status == "ok"

    def test_missing_file(self, tmp_path):
        result = envfile_check(str(tmp_path / ".env"))()
        assert result.status == "fail"
        assert "not found" in result.message


# ---------------------------------------------------------------------------
# filesystem checks
# ---------------------------------------------------------------------------


class TestDirExistsCheck:
    def test_existing_dir(self, tmp_path):
        result = dir_exists_check(str(tmp_path))()
        assert result.status == "ok"

    def test_missing_dir(self, tmp_path):
        result = dir_exists_check(str(tmp_path / "nonexistent"))()
        assert result.status == "fail"
        assert "Run: mkdir" in result.hint

    def test_path_is_file_not_dir(self, tmp_path):
        f = tmp_path / "file.txt"
        f.write_text("x")
        result = dir_exists_check(str(f))()
        assert result.status == "fail"
        assert "not a directory" in result.message


class TestFileExistsCheck:
    def test_existing_file(self, tmp_path):
        f = tmp_path / "file.txt"
        f.write_text("x")
        result = file_exists_check(str(f))()
        assert result.status == "ok"

    def test_missing_file(self, tmp_path):
        result = file_exists_check(str(tmp_path / "missing.txt"))()
        assert result.status == "fail"
        assert "not found" in result.message

    def test_path_is_dir_not_file(self, tmp_path):
        result = file_exists_check(str(tmp_path))()
        assert result.status == "fail"
        assert "not a file" in result.message


class TestWritableCheck:
    def test_writable_dir(self, tmp_path):
        result = writable_check(str(tmp_path))()
        assert result.status == "ok"

    def test_missing_path(self, tmp_path):
        result = writable_check(str(tmp_path / "nonexistent"))()
        assert result.status == "fail"
        assert "does not exist" in result.message

    def test_non_writable_dir(self, tmp_path):
        d = tmp_path / "readonly"
        d.mkdir()
        os.chmod(str(d), 0o555)
        try:
            result = writable_check(str(d))()
            assert result.status == "fail"
            assert "not writable" in result.message
        finally:
            os.chmod(str(d), 0o755)


# ---------------------------------------------------------------------------
# disk_space_check
# ---------------------------------------------------------------------------


class TestDiskSpaceCheck:
    def test_ok_with_zero_minimum(self):
        result = disk_space_check(tempfile.gettempdir(), min_free_gb=0)()
        assert result.status == "ok"
        assert "GB free" in result.message

    def test_fail_when_minimum_impossibly_high(self):
        result = disk_space_check(tempfile.gettempdir(), min_free_gb=9_999_999)()
        assert result.status == "fail"
        assert "minimum" in result.message
        assert "disk space" in result.hint

    def test_fail_on_nonexistent_path(self):
        result = disk_space_check("/nonexistent/path/xyz")()
        assert result.status == "fail"

    def test_defaults_to_home_directory(self):
        result = disk_space_check(min_free_gb=0)()
        assert result.status == "ok"
        assert os.path.expanduser("~") in result.message


# ---------------------------------------------------------------------------
# file_content_check
# ---------------------------------------------------------------------------


class TestFileContentCheck:
    def _tmp_file(self, tmp_path, content="hello world\nversion: 1.2.3\n"):
        p = tmp_path / "a.txt"
        p.write_text(content)
        return str(p)

    def test_ok_when_pattern_matches(self, tmp_path):
        path = self._tmp_file(tmp_path)
        result = file_content_check(path, r"version: \d+\.\d+\.\d+")()
        assert result.status == "ok"

    def test_fail_when_pattern_does_not_match(self, tmp_path):
        path = self._tmp_file(tmp_path)
        result = file_content_check(path, r"nonexistent-pattern")()
        assert result.status == "fail"
        assert "does not contain" in result.message

    def test_ok_when_should_match_false_and_absent(self, tmp_path):
        path = self._tmp_file(tmp_path)
        result = file_content_check(path, r"forbidden", should_match=False)()
        assert result.status == "ok"

    def test_fail_when_should_match_false_and_present(self, tmp_path):
        path = self._tmp_file(tmp_path)
        result = file_content_check(path, r"hello", should_match=False)()
        assert result.status == "fail"
        assert "forbidden" in result.message

    def test_fail_when_file_does_not_exist(self):
        result = file_content_check("/nonexistent/path/xyz", r"a")()
        assert result.status == "fail"
        assert "Cannot read" in result.message


# ---------------------------------------------------------------------------
# ssl_cert_check
# ---------------------------------------------------------------------------


class _FakeTlsSocket:
    def __init__(self, cert):
        self._cert = cert

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def getpeercert(self):
        return self._cert


def _patch_tls(monkeypatch, cert):
    """Make ssl_cert_check see *cert* without touching the network."""
    import socket
    import ssl

    class _Ctx:
        def wrap_socket(self, sock, server_hostname=None):
            return _FakeTlsSocket(cert)

    monkeypatch.setattr(socket, "create_connection", lambda *a, **k: _FakeTlsSocket(None))
    monkeypatch.setattr(ssl, "create_default_context", lambda: _Ctx())


def _not_after(days_from_now: float) -> str:
    import time

    return time.strftime("%b %d %H:%M:%S %Y GMT", time.gmtime(time.time() + days_from_now * 86400))


class TestSslCertCheck:
    def test_returns_callable(self):
        assert callable(ssl_cert_check("example.com"))

    def test_fails_gracefully_on_invalid_hostname(self):
        result = ssl_cert_check("__invalid_host_that_does_not_exist__.example", timeout=2)()
        assert result.status == "fail"

    def test_ok_when_far_from_expiry(self, monkeypatch):
        _patch_tls(monkeypatch, {"notAfter": _not_after(90)})
        result = ssl_cert_check("example.com")()
        assert result.status == "ok"
        assert "expires in" in result.message

    def test_warn_when_close_to_expiry(self, monkeypatch):
        _patch_tls(monkeypatch, {"notAfter": _not_after(5)})
        result = ssl_cert_check("example.com")()
        assert result.status == "warn"
        assert "Renew" in result.hint

    def test_min_days_remaining_is_configurable(self, monkeypatch):
        _patch_tls(monkeypatch, {"notAfter": _not_after(20)})
        assert ssl_cert_check("example.com")().status == "ok"
        assert ssl_cert_check("example.com", min_days_remaining=30)().status == "warn"

    def test_fail_when_expired(self, monkeypatch):
        _patch_tls(monkeypatch, {"notAfter": _not_after(-3)})
        result = ssl_cert_check("example.com")()
        assert result.status == "fail"
        assert "expired" in result.message

    def test_fail_when_verification_reports_expired(self, monkeypatch):
        import socket
        import ssl

        def _raise(*a, **k):
            err = ssl.SSLCertVerificationError(1, "certificate verify failed")
            err.verify_message = "certificate has expired"
            raise err

        monkeypatch.setattr(socket, "create_connection", _raise)
        result = ssl_cert_check("example.com")()
        assert result.status == "fail"
        assert "expired" in result.message

    def test_fail_when_no_certificate(self, monkeypatch):
        _patch_tls(monkeypatch, {})
        result = ssl_cert_check("example.com")()
        assert result.status == "fail"
        assert "no certificate" in result.message


# ---------------------------------------------------------------------------
# process checks
# ---------------------------------------------------------------------------


class TestPortAvailableCheck:
    def test_ok_on_free_port(self):
        result = port_available_check(58391)()
        assert result.status == "ok"
        assert "available" in result.message

    def test_fail_when_port_already_bound(self):
        import socket as _socket

        server = _socket.socket(_socket.AF_INET, _socket.SOCK_STREAM)
        server.bind(("0.0.0.0", 58392))
        server.listen(1)
        try:
            result = port_available_check(58392)()
            assert result.status == "fail"
            assert "already in use" in result.message
        finally:
            server.close()


class TestGitStatusCheck:
    def test_returns_callable(self):
        assert callable(git_status_check())

    def test_ok_on_clean_repo(self):
        import subprocess

        with tempfile.TemporaryDirectory() as tmp_dir:
            subprocess.run(["git", "init", "-q"], cwd=tmp_dir, check=True)
            subprocess.run(["git", "config", "user.email", "test@test.com"], cwd=tmp_dir, check=True)
            subprocess.run(["git", "config", "user.name", "test"], cwd=tmp_dir, check=True)
            with open(os.path.join(tmp_dir, "a.txt"), "w") as f:
                f.write("hello")
            subprocess.run(["git", "add", "."], cwd=tmp_dir, check=True)
            subprocess.run(["git", "commit", "-q", "-m", "init"], cwd=tmp_dir, check=True)

            result = git_status_check(cwd=tmp_dir)()
            assert result.status == "ok"

    def test_fail_on_uncommitted_changes(self):
        import subprocess

        with tempfile.TemporaryDirectory() as tmp_dir:
            subprocess.run(["git", "init", "-q"], cwd=tmp_dir, check=True)
            with open(os.path.join(tmp_dir, "a.txt"), "w") as f:
                f.write("hello")

            result = git_status_check(cwd=tmp_dir)()
            assert result.status == "fail"
            assert "uncommitted change" in result.message

    def test_fail_when_not_a_git_repository(self):
        with tempfile.TemporaryDirectory() as tmp_dir:
            result = git_status_check(cwd=tmp_dir)()
            assert result.status == "fail"


class TestCommandCheck:
    def test_command_on_path(self):
        result = command_check("python3")()
        assert result.status in ("ok", "warn")

    def test_command_not_found(self):
        result = command_check("__nonexistent_cmd_xyz__")()
        assert result.status == "fail"
        assert "not found on PATH" in result.message

    def test_min_version_satisfied(self):
        result = command_check("python3", min_version="3.0")()
        assert result.status in ("ok", "warn")

    def test_min_version_too_high(self):
        result = command_check("python3", min_version="99.0")()
        assert result.status in ("fail", "warn")

    def test_extract_version(self):
        assert _extract_version("Python 3.11.2") == "3.11.2"
        assert _extract_version("v18.0.0") == "18.0.0"
        assert _extract_version("no version here") is None

    def test_version_gte(self):
        assert _version_gte("3.11", "3.9") is True
        assert _version_gte("3.9", "3.11") is False
        assert _version_gte("18.0.0", "18.0") is True
        assert _version_gte("18.0", "18.0") is True


class TestExecCheck:
    def test_ok_when_exit_code_zero(self):
        result = exec_check("exit 0")()
        assert result.status == "ok"
        assert result.details["exit_code"] == 0

    def test_fail_when_exit_code_does_not_match(self):
        result = exec_check("exit 3")()
        assert result.status == "fail"
        assert "exited with code 3" in result.message
        assert result.details["exit_code"] == 3

    def test_ok_when_expected_exit_code_matches_nonzero(self):
        result = exec_check("exit 3", expected_exit_code=3)()
        assert result.status == "ok"

    def test_fail_when_stdout_does_not_match(self):
        result = exec_check("echo hello", stdout_match="goodbye")()
        assert result.status == "fail"
        assert "stdout did not match" in result.message

    def test_ok_when_stdout_matches(self):
        result = exec_check("echo hello world", stdout_match="hello")()
        assert result.status == "ok"
        assert "hello world" in result.details["stdout"]

    def test_fails_on_timeout(self):
        result = exec_check("sleep 2", timeout=0.1)()
        assert result.status == "fail"
        assert "timed out" in result.message


class TestEnvfileVarsCheck:
    def test_all_vars_defined_in_env_file(self, tmp_path, monkeypatch):
        monkeypatch.delenv("DATABASE_URL", raising=False)
        example = tmp_path / ".env.example"
        example.write_text("DATABASE_URL=\nAPI_KEY=\n")
        env = tmp_path / ".env"
        env.write_text("DATABASE_URL=postgres://localhost\nAPI_KEY=secret\n")
        result = envfile_vars_check(str(example), env_file=str(env))()
        assert result.status == "ok"
        assert "2" in result.message

    def test_missing_var_fails(self, tmp_path, monkeypatch):
        monkeypatch.delenv("API_KEY", raising=False)
        example = tmp_path / ".env.example"
        example.write_text("API_KEY=\n")
        env = tmp_path / ".env"
        env.write_text("")
        result = envfile_vars_check(str(example), env_file=str(env))()
        assert result.status == "fail"
        assert "API_KEY" in result.message

    def test_var_set_in_process_env_is_accepted(self, tmp_path, monkeypatch):
        monkeypatch.setenv("MY_SECRET", "value")
        example = tmp_path / ".env.example"
        example.write_text("MY_SECRET=\n")
        env = tmp_path / ".env"
        env.write_text("")
        result = envfile_vars_check(str(example), env_file=str(env))()
        assert result.status == "ok"

    def test_missing_example_file_fails(self, tmp_path):
        result = envfile_vars_check(str(tmp_path / "missing.example"))()
        assert result.status == "fail"
        assert "not found" in result.message

    def test_empty_example_ok(self, tmp_path):
        example = tmp_path / ".env.example"
        example.write_text("# just a comment\n\n")
        result = envfile_vars_check(str(example))()
        assert result.status == "ok"

    def test_comments_and_blank_lines_ignored(self, tmp_path, monkeypatch):
        monkeypatch.delenv("REAL_VAR", raising=False)
        example = tmp_path / ".env.example"
        example.write_text("# comment\n\nREAL_VAR=x\n")
        env = tmp_path / ".env"
        env.write_text("REAL_VAR=value\n")
        result = envfile_vars_check(str(example), env_file=str(env))()
        assert result.status == "ok"

    def test_no_env_file_still_checks_process_env(self, tmp_path, monkeypatch):
        monkeypatch.setenv("PRESENT_VAR", "yes")
        monkeypatch.delenv("ABSENT_VAR", raising=False)
        example = tmp_path / ".env.example"
        example.write_text("PRESENT_VAR=\nABSENT_VAR=\n")
        result = envfile_vars_check(str(example), env_file=str(tmp_path / "nonexistent.env"))()
        assert result.status == "fail"
        assert "ABSENT_VAR" in result.message
