"""doctorkit - terminal rendering.

All ANSI constants and output formatting live here.
No business logic, no I/O beyond writing to the provided stream.
"""
from __future__ import annotations

import json
import xml.dom.minidom
import xml.etree.ElementTree as ET
from typing import Any, Dict, List

from ._types import _FixRunResult, _Result

# ---------------------------------------------------------------------------
# ANSI escape codes
# ---------------------------------------------------------------------------

# Foreground colors - used for the summary line and inline tags (slow, etc.)
_COLORS: Dict[str, str] = {
    "ok":      "\033[32m",
    "warn":    "\033[33m",
    "fail":    "\033[31m",
    "skipped": "\033[90m",
    "error":   "\033[35m",
}

_RESET      = "\033[0m"
_BOLD       = "\033[1m"
_DIM        = "\033[2m"
_CLEAR_LINE = "\033[2K\r"  # erase current line, carriage-return

# ---------------------------------------------------------------------------
# Badge system - colored background labels instead of Unicode symbols
# ---------------------------------------------------------------------------

_BADGES: Dict[str, str] = {
    "ok":      "[GOOD]",
    "warn":    "[WARN]",
    "fail":    "[FAIL]",
    "skipped": "[SKIPPED]",
    "error":   "[ERROR]",
}

# Each entry is bg_color + fg_color (applied together before the label text)
_BADGE_COLORS: Dict[str, str] = {
    "ok":      "\033[42m\033[30m",   # green bg, black text
    "warn":    "\033[43m\033[30m",   # yellow bg, black text
    "fail":    "\033[41m\033[97m",   # red bg, bright-white text
    "skipped": "\033[44m\033[97m",   # blue bg, bright-white text
    "error":   "\033[45m\033[97m",   # magenta bg, bright-white text
}

# ---------------------------------------------------------------------------
# Fix badge system
# ---------------------------------------------------------------------------

_FIX_BADGES: Dict[str, str] = {
    "fixed":      "[FIXED]",
    "fix_failed": "[FIX FAILED]",
    "fix_error":  "[FIX ERROR]",
}

_FIX_BADGE_COLORS: Dict[str, str] = {
    "fixed":      "\033[42m\033[30m",   # green bg, black text
    "fix_failed": "\033[41m\033[97m",   # red bg, bright-white text
    "fix_error":  "\033[45m\033[97m",   # magenta bg, bright-white text
}

# ---------------------------------------------------------------------------
# Public helpers
# ---------------------------------------------------------------------------


def _c(text: str, use_color: bool, color: str = "") -> str:
    """Wrap *text* with an ANSI *color* code if *use_color* is True."""
    return f"{color}{text}{_RESET}" if use_color and color else text


def _fix_badge(status: str, use_color: bool) -> str:
    """Return a colored-background label for a fix *status*."""
    label = _FIX_BADGES.get(status, f"[{status.upper()}]")
    if not use_color:
        return label
    color = _FIX_BADGE_COLORS.get(status, "")
    return f"{color}{label}{_RESET}"


def _badge(status: str, use_color: bool) -> str:
    """Return a colored-background label for *status*, or plain text if no color."""
    label = _BADGES.get(status, f"[{status.upper()}]")
    if not use_color:
        return label
    color = _BADGE_COLORS.get(status, "")
    return f"{color}{label}{_RESET}"


def _print_result(
    r: _Result,
    *,
    verbose: bool,
    use_color: bool,
    out: Any,
) -> None:
    b = _badge(r.status, use_color)

    if r.status == "ok":
        if r.is_slow:
            slow_tag = _c("<- slow", use_color, _COLORS["warn"])
            print(f"  {b} {r.name} ({r.duration_ms:.0f}ms) {slow_tag}", file=out)
        elif verbose:
            print(f"  {b} {r.name}: {r.message} ({r.duration_ms:.0f}ms)", file=out)
        else:
            print(f"  {b} {r.name}", file=out)
        return

    if r.status == "skipped":
        reason = f" ({r.skip_reason})" if r.skip_reason else ""
        print(
            f"  {b} {_c(r.name, use_color, _DIM)}{reason}",
            file=out,
        )
        return

    # fail / warn / error
    dur = f" ({r.duration_ms:.0f}ms)" if r.duration_ms else ""
    print(f"  {b} {r.name}: {r.message}{dur}", file=out)
    if r.hint:
        print(_c(f"    -> {r.hint}", use_color, _DIM), file=out)
    if verbose and r.details:
        for key, value in r.details.items():
            rendered = value if isinstance(value, str) else json.dumps(value, ensure_ascii=False)
            print(_c(f"    {key}: {rendered}", use_color, _DIM), file=out)
    if r.status == "error" and verbose and r.exc_traceback:
        for line in r.exc_traceback.rstrip().splitlines():
            print(_c(f"    {line}", use_color, _DIM), file=out)


def _print_fix_section(
    results: List[_Result],
    *,
    use_color: bool,
    out: Any,
) -> None:
    """Print the [fixes] section for any result that has a fix_result."""
    fix_results = [r for r in results if r.fix_result is not None]
    if not fix_results:
        return
    print(f"\n{_c('[fixes]', use_color, _BOLD)}", file=out)
    for r in fix_results:
        fr: _FixRunResult = r.fix_result  # type: ignore[assignment]
        b = _fix_badge(fr.status, use_color)
        print(f"  {b} {r.name}: {fr.message}", file=out)
        if fr.status == "fix_error" and fr.exc_traceback:
            for line in fr.exc_traceback.rstrip().splitlines():
                print(_c(f"    {line}", use_color, _DIM), file=out)


def _render_tap(results: List[_Result]) -> str:
    """Render check results as TAP version 13."""
    lines: List[str] = ["TAP version 13", f"1..{len(results)}"]

    for n, r in enumerate(results, start=1):
        prefix = f"{r.tag}/{r.name}"

        if r.status == "skipped":
            reason = f" # SKIP {r.skip_reason}" if r.skip_reason else " # SKIP"
            lines.append(f"ok {n} - {prefix}{reason}")
        elif r.status == "ok":
            lines.append(f"ok {n} - {prefix}")
        else:
            # warn, fail, error - warn still counts as a passing test
            lines.append(f"{'ok' if r.status == 'warn' else 'not ok'} {n} - {prefix}")
            lines.append("  ---")
            if r.status in ("warn", "error"):
                lines.append(f"  severity: {r.status}")
            lines.append(f"  message: {json.dumps(r.message, ensure_ascii=False)}")
            if r.hint:
                lines.append(f"  hint: {json.dumps(r.hint, ensure_ascii=False)}")
            if r.details:
                lines.append(f"  details: {json.dumps(r.details, ensure_ascii=False)}")
            lines.append(f"  duration_ms: {round(r.duration_ms)}")
            if r.exc_traceback:
                lines.append(f"  traceback: {json.dumps(r.exc_traceback, ensure_ascii=False)}")
            lines.append("  ...")

    return "\n".join(lines)


# ---------------------------------------------------------------------------
# GitHub Actions workflow command annotations
# ---------------------------------------------------------------------------

# Escaping rules per the GitHub Actions workflow commands spec:
# https://docs.github.com/en/actions/using-workflows/workflow-commands-for-github-actions
def _gha_escape_data(s: str) -> str:
    return s.replace("%", "%25").replace("\r", "%0D").replace("\n", "%0A")


def _gha_escape_property(s: str) -> str:
    return _gha_escape_data(s).replace(":", "%3A").replace(",", "%2C")


def _gha_annotation(r: _Result) -> "str | None":
    """Render a single ``::error::``/``::warning::`` workflow command for a
    fail/warn/error result, so it surfaces as a GitHub Actions annotation.
    Returns ``None`` for statuses that don't warrant an annotation.
    """
    if r.status not in ("fail", "warn", "error"):
        return None

    command = "warning" if r.status == "warn" else "error"
    title = _gha_escape_property(f"{r.tag}/{r.name}")
    body = f"{r.message} — {r.hint}" if r.hint else r.message

    return f"::{command} title={title}::{_gha_escape_data(body)}"


# ---------------------------------------------------------------------------
# Markdown summary renderer
# ---------------------------------------------------------------------------

_MARKDOWN_LABELS: Dict[str, str] = {
    "ok": "OK",
    "warn": "WARN",
    "fail": "FAIL",
    "skipped": "SKIPPED",
    "error": "ERROR",
}


def _escape_markdown_cell(s: str) -> str:
    return s.replace("|", "\\|").replace("\n", " ").replace("\r", " ")


def _render_markdown(results: List[_Result], total_ms: float) -> str:
    """Render check results as a Markdown table plus a bold summary line -
    suitable for ``$GITHUB_STEP_SUMMARY`` or a PR comment body.
    """
    lines: List[str] = [
        "## doctorkit results",
        "",
        "| Status | Check | Tag | Duration | Message |",
        "|---|---|---|---|---|",
    ]

    for r in results:
        status = _MARKDOWN_LABELS.get(r.status, r.status.upper())
        duration = f"{round(r.duration_ms)}ms" if r.duration_ms else "-"
        if r.status == "skipped":
            message = r.skip_reason or ""
        elif r.hint:
            message = f"{r.message} — {r.hint}"
        else:
            message = r.message

        lines.append(
            f"| {status} | {_escape_markdown_cell(r.name)} | {_escape_markdown_cell(r.tag)} "
            f"| {duration} | {_escape_markdown_cell(message)} |"
        )

    ok_n = sum(1 for r in results if r.status == "ok")
    warn_n = sum(1 for r in results if r.status == "warn")
    fail_n = sum(1 for r in results if r.status in ("fail", "error"))
    skip_n = sum(1 for r in results if r.status == "skipped")

    parts: List[str] = []
    if ok_n:
        parts.append(f"{ok_n} ok")
    if warn_n:
        parts.append(f"{warn_n} warn")
    if fail_n:
        parts.append(f"{fail_n} fail")
    if skip_n:
        parts.append(f"{skip_n} skipped")

    summary = ", ".join(parts) or "0 checks"
    lines.append("")
    lines.append(f"**{summary} - {total_ms:.0f}ms total**")

    return "\n".join(lines)


def _render_junit_xml(results: List[_Result]) -> str:
    """Render check results as a JUnit XML string."""
    seen_tags: List[str] = []
    by_tag: Dict[str, List[_Result]] = {}
    for r in results:
        if r.tag not in by_tag:
            seen_tags.append(r.tag)
            by_tag[r.tag] = []
        by_tag[r.tag].append(r)

    root = ET.Element("testsuites")

    for tag in seen_tags:
        tag_results = by_tag[tag]
        suite = ET.SubElement(root, "testsuite")
        suite.set("name", tag)
        suite.set("tests", str(len(tag_results)))
        suite.set("failures", str(sum(1 for r in tag_results if r.status in ("fail", "error"))))
        suite.set("skipped", str(sum(1 for r in tag_results if r.status == "skipped")))
        suite.set("time", f"{sum(r.duration_ms for r in tag_results) / 1000:.3f}")

        for r in tag_results:
            tc = ET.SubElement(suite, "testcase")
            tc.set("name", r.name)
            tc.set("classname", tag)
            tc.set("time", f"{r.duration_ms / 1000:.3f}")

            if r.status == "skipped":
                el = ET.SubElement(tc, "skipped")
                if r.skip_reason:
                    el.set("message", r.skip_reason)
            elif r.status in ("fail", "error"):
                el = ET.SubElement(tc, "failure")
                el.set("message", r.message)
                if r.exc_traceback:
                    el.text = r.exc_traceback

    raw = ET.tostring(root, encoding="unicode")
    return xml.dom.minidom.parseString(raw).toprettyxml(indent="  ")
