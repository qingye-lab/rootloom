"""Quality classification and atomic review-bundle reporting."""

from __future__ import annotations

import json
import os
from pathlib import Path
import stat
import tempfile
from typing import Any

from runner.review_run import read_json_no_follow


QUALITY_EXIT_CODES = {
    "REVIEW_EVIDENCE_COMPLETE": 0,
    "REVIEW_REQUIRED_WITH_REDACTIONS": 4,
    "SEMANTIC_REVIEW_ASSERTED": 4,
    "MECHANICALLY_VERIFIED": 4,
    "COMMANDS_PASSED": 4,
    "NO_CHANGE": 3,
    "UNVERIFIED": 4,
    "FAILED": 1,
}
BUNDLE_MARKER = ".rootloom-engineering-bundle.json"
BUNDLE_MARKER_FORMAT = "rootloom-engineering-bundle-owner-v1"
BUNDLE_FILES = {BUNDLE_MARKER, "diff.patch", "test.log", "summary.json"}
MAX_BUNDLE_DIRECTORY_ENTRIES = len(BUNDLE_FILES) + 1
SEMANTIC_REVIEW_LABELS = {
    "unknown": "not-reviewed",
    "partial": "partial-operator-asserted",
    "reviewed": "operator-asserted",
}


def classify_quality_status(
    *,
    gate_errors: list[str],
    post_execution_errors: list[str],
    commands_passed: bool,
    capture_preserved: bool,
    has_change: bool,
    process_convergence: str,
    governed_evidence_complete: bool,
    claim_binding: str,
    redacted_evidence: bool,
    workflow_sealed_evidence: bool,
    semantic_coverage: str,
) -> tuple[str, str]:
    """Derive deterministic quality_status and semantic_review label."""

    semantic_review = SEMANTIC_REVIEW_LABELS[semantic_coverage]
    if (
        gate_errors
        or post_execution_errors
        or not commands_passed
        or not capture_preserved
    ):
        return "FAILED", semantic_review
    if not has_change:
        return "NO_CHANGE", semantic_review
    if process_convergence != "complete":
        return "UNVERIFIED", semantic_review
    if not governed_evidence_complete or claim_binding == "unverified":
        return "UNVERIFIED", semantic_review
    if claim_binding != "complete":
        return "COMMANDS_PASSED", semantic_review
    if redacted_evidence:
        return "REVIEW_REQUIRED_WITH_REDACTIONS", semantic_review
    if workflow_sealed_evidence and semantic_coverage == "reviewed":
        return "REVIEW_EVIDENCE_COMPLETE", semantic_review
    if semantic_coverage == "reviewed":
        return "SEMANTIC_REVIEW_ASSERTED", semantic_review
    return "MECHANICALLY_VERIFIED", semantic_review


def atomic_write(path: Path, value: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary = tempfile.mkstemp(prefix=f".{path.name}.", dir=path.parent)
    try:
        with os.fdopen(descriptor, "wb") as handle:
            handle.write(value)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, path)
    finally:
        try:
            os.unlink(temporary)
        except FileNotFoundError:
            pass


def output_preflight(output: Path) -> None:
    if output.is_symlink():
        raise ValueError("output directory must not be a symlink")
    if not output.exists():
        return
    if not output.is_dir():
        raise ValueError("output path must be a directory")
    entries: set[str] = set()
    for item in output.iterdir():
        entries.add(item.name)
        if len(entries) > MAX_BUNDLE_DIRECTORY_ENTRIES:
            raise ValueError("Rootloom output directory exceeds the entry limit")
    if not entries:
        return
    marker = output / BUNDLE_MARKER
    try:
        payload, _marker_raw = read_json_no_follow(
            marker, label="bundle ownership marker"
        )
    except (FileNotFoundError, OSError, ValueError):
        raise ValueError(
            "nonempty output directory requires a valid Rootloom ownership marker"
        ) from None
    if payload != {"format": BUNDLE_MARKER_FORMAT, "managed_by": "rootloom"}:
        raise ValueError("output directory has an invalid Rootloom ownership marker")
    unexpected = sorted(entries - BUNDLE_FILES)
    if unexpected:
        raise ValueError(
            "Rootloom-owned output directory contains unexpected files: "
            + ", ".join(unexpected)
        )


def invalidate_previous_summary(output: Path) -> None:
    """Prevent an early failure from leaving an authoritative stale result."""

    if not output.exists():
        return
    summary = output / "summary.json"
    try:
        info = summary.lstat()
    except FileNotFoundError:
        return
    if stat.S_ISDIR(info.st_mode):
        raise ValueError("existing bundle summary path must not be a directory")
    summary.unlink()


def write_bundle(output: Path, *, patch: bytes, log: bytes, summary: dict[str, Any]) -> None:
    output.mkdir(parents=True, exist_ok=True)
    marker = (
        json.dumps(
            {"format": BUNDLE_MARKER_FORMAT, "managed_by": "rootloom"},
            ensure_ascii=True,
            indent=2,
            sort_keys=True,
        )
        + "\n"
    ).encode("ascii")
    atomic_write(output / BUNDLE_MARKER, marker)
    atomic_write(output / "diff.patch", patch)
    atomic_write(output / "test.log", log)
    atomic_write(
        output / "summary.json",
        (
            json.dumps(summary, ensure_ascii=True, indent=2, sort_keys=True) + "\n"
        ).encode("ascii"),
    )
