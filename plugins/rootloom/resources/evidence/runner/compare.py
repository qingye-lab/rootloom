"""Post-verification comparison, evidence revalidation, and sensitive drift detection."""

from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Any, Callable

from runner.baseline import read_baseline_with_hash, repository_identity
from runner.change_contract import load_change_contract
from runner.evidence_paths import (
    validate_no_symlink_chain,
    validate_outside_repository_storage,
)
from runner.review_run import (
    read_json_no_follow,
    validate_contract_seal,
    validate_review_manifest,
)
from runner.state import (
    CaptureDeadline,
    DEFAULT_MAX_GIT_SECONDS,
    DEFAULT_MAX_SENSITIVE_PATHS,
    discover_sensitive_paths,
    metadata_only,
)


REVIEW_MANIFEST = "review.json"
CONTRACT_SEAL = "contract.seal.json"


def load_review_run(
    baseline_path: Path,
    contract_path: Path | None,
    *,
    baseline: dict[str, Any],
    baseline_sha256: str | None,
    contract: dict[str, Any] | None,
) -> tuple[bool, dict[str, Any]]:
    detail: dict[str, Any] = {
        "provided": False,
        "path": None,
        "contract_seal_path": None,
        "valid": False,
        "errors": [],
    }
    if contract_path is None or baseline_path.parent != contract_path.parent:
        detail["errors"].append(
            "baseline and change contract are not in one review run directory"
        )
        return False, detail
    if baseline_path.name != "baseline.json" or contract_path.name != "change-contract.json":
        detail["errors"].append("review run uses unexpected baseline or contract filename")
        return False, detail
    manifest_path = baseline_path.parent / REVIEW_MANIFEST
    seal_path = baseline_path.parent / CONTRACT_SEAL
    detail["path"] = str(manifest_path)
    detail["contract_seal_path"] = str(seal_path)
    try:
        payload, manifest_raw = read_json_no_follow(
            manifest_path, label="review manifest"
        )
        validate_review_manifest(
            payload,
            baseline_name=baseline_path.name,
            baseline_sha256=baseline_sha256 or "",
            baseline=baseline,
        )
        seal, seal_raw = read_json_no_follow(seal_path, label="contract seal")
        validate_contract_seal(
            seal,
            baseline=baseline,
            baseline_sha256=baseline_sha256 or "",
            review_manifest_sha256=hashlib.sha256(manifest_raw).hexdigest(),
            contract_sha256=contract.get("actual_contract_sha256") if contract else "",
            contract_file_sha256=(
                contract.get("actual_contract_file_sha256") if contract else ""
            ),
        )
    except FileNotFoundError:
        detail["errors"].append("review manifest or contract seal is missing")
        return False, detail
    except (OSError, ValueError) as exc:
        detail["errors"].append(f"review run is invalid: {exc}")
        return False, detail
    detail["provided"] = True
    detail["valid"] = True
    detail["contract_sha256"] = contract.get("actual_contract_sha256") if contract else None
    detail["manifest_file_sha256"] = hashlib.sha256(manifest_raw).hexdigest()
    detail["contract_seal_file_sha256"] = hashlib.sha256(seal_raw).hexdigest()
    return True, detail


def validated_external_evidence_path(
    path: Path,
    *,
    repo: Path,
    label: str,
    max_git_seconds: float = DEFAULT_MAX_GIT_SECONDS,
) -> Path:
    lexical = validate_no_symlink_chain(
        path,
        label=label,
        leaf_may_be_missing=False,
    )
    identity = repository_identity(repo, max_git_seconds=max_git_seconds)
    validate_outside_repository_storage(
        lexical,
        repository_roots=(
            Path(identity["worktree"]),
            Path(identity["git_common_dir"]),
        ),
        label=label,
    )
    return lexical


def revalidate_evidence_inputs(
    repo: Path,
    *,
    baseline_path: Path | None,
    baseline: dict[str, Any] | None,
    baseline_sha256: str | None,
    contract_path: Path | None,
    contract: dict[str, Any] | None,
    review_detail: dict[str, Any],
    max_git_seconds: float = DEFAULT_MAX_GIT_SECONDS,
) -> tuple[bool, list[str]]:
    errors: list[str] = []
    expected_review_detail = review_detail
    observed_baseline = baseline
    observed_baseline_sha256 = baseline_sha256
    observed_contract = contract
    try:
        if baseline_path is not None:
            baseline_path = validated_external_evidence_path(
                baseline_path,
                repo=repo,
                label="baseline path",
                max_git_seconds=max_git_seconds,
            )
            observed_baseline, observed_baseline_sha256 = read_baseline_with_hash(
                baseline_path,
                repo,
                max_git_seconds=max_git_seconds,
            )
            if observed_baseline_sha256 != baseline_sha256:
                errors.append("baseline bytes changed during verification")
        if contract_path is not None:
            contract_path = validated_external_evidence_path(
                contract_path,
                repo=repo,
                label="change contract path",
                max_git_seconds=max_git_seconds,
            )
            observed_contract = load_change_contract(contract_path)
            if contract is None or (
                observed_contract["actual_contract_file_sha256"]
                != contract.get("actual_contract_file_sha256")
            ):
                errors.append("change contract bytes changed during verification")
        if review_detail.get("valid") and baseline_path is not None:
            review_valid, observed_review_detail = load_review_run(
                baseline_path,
                contract_path,
                baseline=observed_baseline or {},
                baseline_sha256=observed_baseline_sha256,
                contract=observed_contract,
            )
            if not review_valid:
                errors.extend(
                    f"review evidence changed during verification: {item}"
                    for item in observed_review_detail["errors"]
                )
            else:
                for field, label in (
                    ("manifest_file_sha256", "review manifest bytes"),
                    ("contract_seal_file_sha256", "contract seal bytes"),
                ):
                    if observed_review_detail.get(field) != expected_review_detail.get(
                        field
                    ):
                        errors.append(f"{label} changed during verification")
    except (OSError, ValueError) as exc:
        errors.append(f"evidence input changed during verification: {exc}")
    return not errors, list(dict.fromkeys(errors))


def sensitive_path_changes(
    repo: Path,
    snapshot: dict[str, Any],
    *,
    extra_sensitive: set[str],
    reviewable_paths: set[str] | None = None,
    max_git_seconds: float = DEFAULT_MAX_GIT_SECONDS,
    max_sensitive_paths: int = DEFAULT_MAX_SENSITIVE_PATHS,
    capture_deadline: CaptureDeadline | None = None,
    discover_fn: Callable[..., list[str]] = discover_sensitive_paths,
    metadata_fn: Callable[..., dict[str, Any]] = metadata_only,
) -> dict[str, list[str]]:
    """Compare known sensitive metadata before any changed content is read."""

    before: dict[str, dict[str, Any]] = {}
    for item in snapshot.get("sensitive_paths", []):
        if capture_deadline is not None:
            capture_deadline.checkpoint()
        if not isinstance(item, dict) or not isinstance(item.get("path"), str):
            continue
        before[item["path"]] = item
    current_paths = set(
        discover_fn(
            repo,
            extra_sensitive,
            reviewable_paths=reviewable_paths,
            max_git_seconds=max_git_seconds,
            max_sensitive_paths=max_sensitive_paths,
            capture_deadline=capture_deadline,
        )
    ) | set(before)
    if len(current_paths) > max_sensitive_paths:
        raise ValueError(
            "sensitive preflight exceeds configured "
            f"{max_sensitive_paths}-path budget"
        )
    after = {
        path: metadata_fn(repo, path, capture_deadline=capture_deadline)
        for path in sorted(current_paths)
    }
    changed = sorted(
        path
        for path, metadata in before.items()
        if metadata.get("exists")
        and after[path].get("exists")
        and metadata != after[path]
    )
    missing = sorted(
        path
        for path, metadata in before.items()
        if metadata.get("exists") and not after[path].get("exists")
    )
    added = sorted(
        path
        for path, metadata in after.items()
        if metadata.get("exists") and not before.get(path, {}).get("exists")
    )
    if capture_deadline is not None:
        capture_deadline.checkpoint()
    return {"changed": changed, "missing": missing, "added": added}
