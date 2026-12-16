"""Scope attribution, dangerous-deletion checks, and task-partition helpers."""

from __future__ import annotations

import hashlib
from pathlib import Path
import sys
from typing import Any


PLUGIN_LIB = Path(__file__).resolve().parents[3] / "lib"
if str(PLUGIN_LIB) not in sys.path:
    sys.path.insert(0, str(PLUGIN_LIB))
from rootloom_paths import is_protected_deletion_path

from runner.state import filter_untracked_patch


def dangerous_deletions(
    changes: list[dict[str, str]],
    *,
    extra_sensitive: set[str] | None = None,
    reviewable_paths: set[str] | None = None,
) -> list[str]:
    dangerous: set[str] = set()
    for item in changes:
        if "D" in item["status"] and is_protected_deletion_path(
            item["path"],
            extra_sensitive=extra_sensitive,
            reviewable_paths=reviewable_paths,
        ):
            dangerous.add(item["path"])
        if (
            "R" in item["status"]
            and item["original_path"]
            and is_protected_deletion_path(
                item["original_path"],
                extra_sensitive=extra_sensitive,
                reviewable_paths=reviewable_paths,
            )
        ):
            dangerous.add(item["original_path"])
    return sorted(dangerous)


def captured_changes(
    snapshot: dict[str, Any], baseline_guard: dict[str, list[str] | bool]
) -> list[dict[str, str]]:
    """Combine Git status with metadata-only sensitive changes."""

    git_change_paths = {
        item.get(field)
        for item in snapshot["changes"]
        for field in ("path", "original_path")
        if item.get(field)
    }
    sensitive_task_changes = [
        {"status": status, "path": path, "original_path": ""}
        for status, paths in (
            ("??", baseline_guard["added"]),
            (" M", baseline_guard["changed"]),
            (" D", baseline_guard["missing"]),
        )
        for path in paths
        if path not in git_change_paths
    ]
    return [*snapshot["changes"], *sensitive_task_changes]


def partition_task_changes(
    *,
    baseline: dict[str, Any] | None,
    snapshot: dict[str, Any],
    tracked_patch: bytes,
    current_changes: list[dict[str, str]],
    baseline_guard: dict[str, list[str] | bool],
) -> dict[str, Any]:
    """Attribute captured state to the task without claiming ambiguous precision."""

    preexisting_changes = (
        list(baseline.get("preexisting_changes", [])) if baseline is not None else []
    )
    preexisting_keys = {
        (item.get("status"), item.get("path"), item.get("original_path"))
        for item in preexisting_changes
        if isinstance(item, dict)
    }
    preexisting_paths = {
        item.get(field)
        for item in preexisting_changes
        if isinstance(item, dict)
        for field in ("path", "original_path")
        if item.get(field)
    }
    current_paths = {
        item.get(field)
        for item in current_changes
        for field in ("path", "original_path")
        if item.get(field)
    }
    removed_preexisting_paths = sorted(preexisting_paths - current_paths)
    task_changes = [
        item
        for item in current_changes
        if (item.get("status"), item.get("path"), item.get("original_path"))
        not in preexisting_keys
    ]
    tracked_patch_changed = baseline is None or (
        hashlib.sha256(tracked_patch).hexdigest()
        != baseline.get("tracked_patch_sha256")
    )
    baseline_state_changed = baseline is None or (
        snapshot != baseline.get("snapshot") or tracked_patch_changed
    )
    change_partition = "no-baseline" if baseline is None else "exact"
    if (
        baseline is not None
        and baseline_state_changed
        and preexisting_changes
        and current_changes
    ):
        overlap_paths = set(baseline_guard["changed"])
        if tracked_patch_changed:
            overlap_paths.update(
                item.get(field)
                for item in preexisting_changes
                if isinstance(item, dict) and item.get("status") != "??"
                for field in ("path", "original_path")
                if item.get(field) in current_paths
            )
        baseline_untracked = {
            item["path"]: item
            for item in baseline.get("snapshot", {}).get("untracked", [])
            if isinstance(item, dict) and isinstance(item.get("path"), str)
        }
        current_untracked = {
            item["path"]: item
            for item in snapshot.get("untracked", [])
            if isinstance(item, dict) and isinstance(item.get("path"), str)
        }
        for item in preexisting_changes:
            if not isinstance(item, dict) or item.get("status") != "??":
                continue
            path = item.get("path")
            if (
                isinstance(path, str)
                and path in current_paths
                and baseline_untracked.get(path) != current_untracked.get(path)
            ):
                overlap_paths.add(path)
        if overlap_paths:
            task_changes = [
                item
                for item in current_changes
                if (
                    item.get("status"),
                    item.get("path"),
                    item.get("original_path"),
                )
                not in preexisting_keys
                or any(
                    item.get(field) in overlap_paths
                    for field in ("path", "original_path")
                )
            ]
            change_partition = "conservative-overlap"
    if removed_preexisting_paths:
        change_partition = "preexisting-state-removed"
    return {
        "preexisting_changes": preexisting_changes,
        "removed_preexisting_paths": removed_preexisting_paths,
        "task_changes": task_changes,
        "change_partition": change_partition,
        "tracked_patch_changed": tracked_patch_changed,
    }


def task_evidence_patch(
    *,
    baseline: dict[str, Any] | None,
    tracked_patch: bytes,
    untracked_patch: bytes,
    task_changes: list[dict[str, str]],
) -> bytes:
    """Build the patch from the same task partition used for scope and risk."""

    tracked_patch_changed = baseline is None or (
        hashlib.sha256(tracked_patch).hexdigest()
        != baseline.get("tracked_patch_sha256")
    )
    task_tracked_patch = tracked_patch if tracked_patch_changed else b""
    task_untracked_paths = {
        item["path"]
        for item in task_changes
        if item.get("status") == "??" and item.get("path")
    }
    task_untracked_patch = filter_untracked_patch(
        untracked_patch, task_untracked_paths
    )
    return (
        task_tracked_patch
        + (b"\n" if task_tracked_patch and task_untracked_patch else b"")
        + task_untracked_patch
    )


def select_enforced_behaviors(
    all_planned_behaviors: list[dict[str, str]],
    contract: dict[str, Any] | None,
) -> tuple[list[dict[str, str]], list[str]]:
    """Separate enforced mechanical/path/contract behaviors from prose-only heuristics."""

    contract_claim_ids = (
        set(contract.get("verification_claim_bindings", {}))
        | set(contract.get("verification_claims", {}))
        if contract is not None
        else set()
    )
    enforced = [
        item
        for item in all_planned_behaviors
        if item.get("basis", "mechanical") != "heuristic-text"
        or item["id"] in contract_claim_ids
    ]
    advisory_only = [
        item["id"]
        for item in all_planned_behaviors
        if item.get("basis") == "heuristic-text"
        and item["id"] not in contract_claim_ids
    ]
    return enforced, advisory_only
