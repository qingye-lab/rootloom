#!/usr/bin/env python3
"""Select and run Rootloom tests from changed repository paths."""

from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
import json
import os
from pathlib import Path
import re
import shlex
import subprocess
import sys
import time
from typing import Iterable
import unittest


ROOT = Path(__file__).resolve().parents[1]

GROUP_MODULES = {
    "setup": ("tests.test_setup_rootloom", "tests.test_simple_lock"),
    "guidance": ("tests.test_component_hook", "tests.test_seed_project_guidance"),
    "packaging": ("tests.test_host_adapters", "tests.test_portable_plugin"),
    "change": ("tests.test_core_reset_eval", "tests.test_core_reset_runner"),
    "evidence": ("tests.test_engineering_change", "tests.test_evidence_orchestrator"),
    "memory": ("tests.test_project_memory",),
    "web": ("tests.test_website",),
}
GROUP_ORDER = tuple(GROUP_MODULES)
PORTABLE_GROUPS = {"setup", "guidance", "packaging", "evidence", "memory"}

# Additional environments prove runtime/OS integration, not every business assertion.
# Primary keeps the complete affected modules. Keep named cases here so both previews
# and CI expose the exact repeat budget; validate_repo checks names and group ownership.
COMPATIBILITY_TESTS = {
    "setup": (
        # File modes, atomic replacement/recovery, link refusal, and real file locking.
        "tests.test_setup_rootloom.SetupRootloomTests.test_install_merges_user_owned_agents_and_rollback_restores_mode",
        "tests.test_setup_rootloom.SetupRootloomTests.test_interrupted_apply_is_completed_from_transaction_journal",
        "tests.test_setup_rootloom.SetupRootloomTests.test_symlinked_target_is_refused",
        "tests.test_simple_lock.SimpleLockTests.test_lock_is_exclusive_and_removed_on_exit",
    ),
    "guidance": (
        # Git discovery/write round trip, concurrent replacement, and CLI link identity.
        "tests.test_seed_project_guidance.ProjectGuidanceSeederTests.test_seed_is_evidence_backed_and_idempotent",
        "tests.test_seed_project_guidance.ProjectGuidanceSeederTests.test_refresh_refuses_concurrent_guidance_edit",
        "tests.test_seed_project_guidance.ProjectGuidanceSeederTests.test_validation_rejects_duplicate_markers_and_cli_symlinks",
        # Native hook process entry point and environment forwarding.
        "tests.test_component_hook.ComponentHookTests.test_disabled_hook_exits_without_invoking_handler",
    ),
    "packaging": (
        # Filesystem generation, symlink containment, and cache replacement/readback.
        "tests.test_portable_plugin.PortablePluginTests.test_generator_builds_an_isolated_package",
        "tests.test_portable_plugin.PortablePluginTests.test_generator_rejects_symlinked_output_and_source",
        "tests.test_portable_plugin.PortablePluginTests.test_artifact_context_receipt_cache_and_validation",
        # Execute packaged host shell commands, including spaces and missing Python.
        "tests.test_host_adapters.HostAdapterTests.test_adapter_commands_are_read_only_and_share_identical_context",
        "tests.test_host_adapters.HostAdapterTests.test_malformed_oversize_plan_and_missing_interpreter_are_non_destructive",
    ),
    "change": (
        # Python AST/event decoding and subprocess/environment isolation in eval tooling.
        "tests.test_core_reset_eval.CoreResetEvalTests.test_activated_context_resolves_quoted_paths_with_spaces",
        "tests.test_core_reset_runner.CoreResetRunnerTests.test_execute_run_isolates_runtime_and_setup_homes",
    ),
    "evidence": (
        # Real Git + subprocess + file publication round trip, then distinct OS edges.
        "tests.test_engineering_change.EngineeringChangeTests.test_writes_compact_summary_and_verification_bundle",
        "tests.test_engineering_change.EngineeringChangeTests.test_begin_review_seals_repository_actual_reviewable_path_spelling",
        "tests.test_engineering_change.EngineeringChangeTests.test_reviewable_paths_reject_hardlinks_at_intake_and_capture",
        "tests.test_engineering_change.EngineeringChangeTests.test_review_directory_publication_never_replaces_an_empty_destination",
        "tests.test_engineering_change.EngineeringChangeTests.test_evidence_entry_points_reject_linked_worktree_git_common_directory",
        "tests.test_engineering_change.EngineeringChangeTests.test_review_and_bundle_outputs_reject_symlinked_parent_components",
        "tests.test_engineering_change.EngineeringChangeTests.test_ignored_sensitive_baseline_is_metadata_only_and_guards_deletion",
        "tests.test_engineering_change.EngineeringChangeTests.test_non_utf8_git_path_is_serialized_with_ascii_escapes",
        "tests.test_engineering_change.EngineeringChangeTests.test_untracked_text_patches_apply_for_empty_and_nonempty_files",
        "tests.test_engineering_change.EngineeringChangeTests.test_verification_terminates_a_leaked_descendant_process_group",
        "tests.test_engineering_change.EngineeringChangeTests.test_missing_verification_executable_is_a_bounded_failed_result",
        "tests.test_engineering_change.EngineeringChangeTests.test_verification_output_budget_is_aggregate_and_strict",
        "tests.test_engineering_change.EngineeringChangeTests.test_unborn_repository_git_capture_closes_inherited_stdin",
    ),
    "memory": (
        # CLI persistence and actual concurrent locked writers, plus path containment.
        "tests.test_project_memory.ProjectMemoryTests.test_init_and_record_failure",
        "tests.test_project_memory.ProjectMemoryTests.test_concurrent_writers_reload_under_lock_without_lost_updates",
        "tests.test_project_memory.ProjectMemoryTests.test_symlinked_memory_directory_is_refused",
    ),
    "web": (
        # Standard-library HTML parser compatibility and zero-telemetry site contract.
        "tests.test_website.WebsiteContractTests.test_shared_validator_rejects_telemetry_and_entry_drift",
    ),
}

TEST_GROUPS = {
    "tests/test_setup_rootloom.py": {"setup"},
    "tests/test_simple_lock.py": {"setup"},
    "tests/test_component_hook.py": {"guidance"},
    "tests/test_seed_project_guidance.py": {"guidance"},
    "tests/test_host_adapters.py": {"packaging"},
    "tests/test_portable_plugin.py": {"packaging"},
    "tests/test_core_reset_eval.py": {"change"},
    "tests/test_core_reset_runner.py": {"change"},
    "tests/test_engineering_change.py": {"evidence"},
    "tests/test_evidence_orchestrator.py": {"evidence"},
    "tests/test_project_memory.py": {"memory"},
    "tests/test_website.py": {"web"},
}

FULL_FALLBACK_PATHS = {
    ".github/workflows/ci.yml",
    "Makefile",
    "scripts/impact_tests.py",
    "scripts/validate_repo.py",
    "tests/test_impact_tests.py",
}

DOCUMENTATION_NAMES = {
    ".editorconfig",
    ".gitattributes",
    ".gitignore",
    "AGENTS.md",
    "CHANGELOG.md",
    "CODE_OF_CONDUCT.md",
    "CONTRIBUTING.md",
    "CONTRIBUTING.zh-CN.md",
    "DESIGN.md",
    "LICENSE",
    "PRODUCT.md",
    "README.md",
    "README.zh-CN.md",
    "SECURITY.md",
    "SUPPORT.md",
}


@dataclass(frozen=True)
class Selection:
    groups: tuple[str, ...]
    fallback_full: bool
    portable: bool
    codex: bool
    reasons: tuple[str, ...]

    @property
    def modules(self) -> tuple[str, ...]:
        return tuple(
            module
            for group in self.groups
            for module in GROUP_MODULES[group]
        )

    @property
    def mode(self) -> str:
        if self.fallback_full:
            return "full"
        if self.groups:
            return "focused"
        return "validate"


def normalize_path(raw_path: str) -> str | None:
    path = raw_path.replace("\\", "/")
    while path.startswith("./"):
        path = path[2:]
    if not path or path.startswith("/"):
        return None
    parts = path.split("/")
    if any(part in {"", ".", ".."} for part in parts):
        return None
    return path


def select_paths(paths: Iterable[str]) -> Selection:
    groups: set[str] = set()
    reasons: list[str] = []
    fallback_full = False
    codex = False

    for raw_path in paths:
        path = normalize_path(raw_path)
        if path is None:
            fallback_full = True
            reasons.append(f"unsafe or empty changed path: {raw_path!r}")
            continue
        if path in FULL_FALLBACK_PATHS:
            fallback_full = True
            if path in {".github/workflows/ci.yml", "Makefile"}:
                codex = True
            reasons.append(f"shared test infrastructure: {path}")
            continue
        if path in TEST_GROUPS:
            groups.update(TEST_GROUPS[path])
            continue
        if path == "tests/antigravity_compatibility_smoke.py":
            groups.add("packaging")
            continue
        if path in {
            "tests/compatibility_smoke.py",
            "tests/portable_compatibility_smoke.py",
            "tests/live_smoke.py",
        }:
            codex = True
            continue
        if path.startswith("plugins/rootloom/skills/operating-coding-change/"):
            groups.update(("change", "packaging"))
        elif path.startswith("plugins/rootloom/skills/operating-code-review/"):
            groups.update(("change", "packaging"))
        elif path.startswith("plugins/rootloom/skills/project-guidance/"):
            groups.update(("guidance", "packaging"))
        elif path.startswith("plugins/rootloom/skills/setup-rootloom/"):
            groups.add("setup")
            codex = True
        elif path.startswith("plugins/rootloom/resources/evidence/"):
            groups.add("evidence")
        elif path.startswith("plugins/rootloom/resources/contracts/"):
            groups.add("change")
        elif path.startswith("plugins/rootloom/assets/system/"):
            groups.update(("setup", "change"))
            codex = True
        elif path.startswith("plugins/rootloom/hooks/"):
            groups.add("guidance")
            codex = True
        elif path == "plugins/rootloom/lib/rootloom_lock.py":
            groups.update(("setup", "guidance", "packaging"))
        elif path == "plugins/rootloom/lib/rootloom_paths.py":
            groups.update(("setup", "evidence"))
        elif path.startswith("plugins/rootloom/lib/"):
            fallback_full = True
            reasons.append(f"unclassified shared Core library: {path}")
        elif path.startswith("plugins/rootloom/.codex-plugin/"):
            groups.update(("setup", "packaging"))
            codex = True
        elif path.startswith("plugins/rootloom/assets/"):
            groups.add("setup")
            codex = True
        elif path.startswith("portable/rootloom/skills/"):
            groups.add("packaging")
        elif path == "portable/rootloom/plugin.json":
            groups.add("packaging")
            codex = True
        elif path.startswith("portable/rootloom/"):
            groups.add("packaging")
        elif path.startswith("adapters/rootloom/"):
            groups.add("packaging")
        elif path.startswith("experiments/rootloom-memory/"):
            groups.add("memory")
        elif path.startswith("evals/core-reset/"):
            groups.add("change")
        elif path in {
            "scripts/sync_host_adapters.py",
            "scripts/sync_portable_plugin.py",
        }:
            groups.add("packaging")
        elif path == "index.html" or path.startswith("site/"):
            groups.add("web")
        elif path == ".github/workflows/codex-compatibility.yml":
            codex = True
        elif path == ".github/workflows/pages.yml":
            groups.add("web")
        elif path == ".github/workflows/release-evidence.yml":
            groups.update(("setup", "packaging"))
        elif path.startswith(".github/workflows/") or path.startswith(
            ".github/actions/"
        ):
            fallback_full = True
            reasons.append(f"unclassified automation path: {path}")
        elif path.startswith(".github/"):
            pass
        elif (
            path in DOCUMENTATION_NAMES
            or path.startswith("docs/")
            or path.startswith("assets/")
        ):
            pass
        else:
            fallback_full = True
            reasons.append(f"unclassified changed path: {path}")

    ordered_groups = tuple(group for group in GROUP_ORDER if group in groups)
    return Selection(
        groups=ordered_groups,
        fallback_full=fallback_full,
        portable=fallback_full or bool(groups & PORTABLE_GROUPS),
        codex=codex,
        reasons=tuple(reasons),
    )


def select_groups(groups: Iterable[str]) -> Selection:
    selected = set(groups)
    ordered_groups = tuple(group for group in GROUP_ORDER if group in selected)
    return Selection(
        groups=ordered_groups,
        fallback_full=False,
        portable=bool(selected & PORTABLE_GROUPS),
        codex=False,
        reasons=(),
    )


def git_path_output(argv: list[str]) -> tuple[list[str], str | None]:
    completed = subprocess.run(
        argv,
        cwd=ROOT,
        capture_output=True,
        check=False,
    )
    if completed.returncode != 0:
        detail = completed.stderr.decode("utf-8", errors="replace").strip()
        return [], f"{' '.join(argv[:2])} failed: {detail or completed.returncode}"
    return [
        item.decode("utf-8", errors="surrogateescape")
        for item in completed.stdout.split(b"\0")
        if item
    ], None


def changed_paths(
    base: str | None,
    head: str | None,
    *,
    include_untracked: bool = False,
) -> tuple[list[str], str | None]:
    if not base or set(base) == {"0"}:
        return [], "comparison base is unavailable"
    comparison = [
        "git",
        "diff",
        "--name-only",
        "--no-renames",
        "--diff-filter=ACDMRTUXB",
        "-z",
        base,
    ]
    if head is not None:
        comparison.append(head)
    paths, error = git_path_output(comparison)
    if error is not None or head is not None or not include_untracked:
        return paths, error
    untracked, error = git_path_output(
        ["git", "ls-files", "--others", "--exclude-standard", "-z"]
    )
    if error is not None:
        return [], error
    return list(dict.fromkeys((*paths, *untracked))), None


def resolve_selection(args: argparse.Namespace) -> Selection:
    if getattr(args, "groups", None) is not None or getattr(
        args, "fallback_full", None
    ) is not None:
        raw_groups = (getattr(args, "groups", None) or "").strip()
        selected_groups = tuple(
            group
            for group in (item.strip() for item in raw_groups.split(","))
            if group
        )
        unknown = [group for group in selected_groups if group not in GROUP_MODULES]
        if unknown:
            return Selection(
                (),
                True,
                True,
                False,
                (f"unknown preselected group: {', '.join(unknown)}",),
            )
        ordered = tuple(group for group in GROUP_ORDER if group in set(selected_groups))
        fallback = bool(getattr(args, "fallback_full", False))
        return Selection(
            groups=ordered,
            fallback_full=fallback,
            portable=fallback or bool(set(ordered) & PORTABLE_GROUPS),
            codex=False,
            reasons=("preselected fallback-full",) if fallback else (),
        )
    if args.group:
        return select_groups(args.group)
    if args.path:
        return select_paths(args.path)
    paths, error = changed_paths(
        args.base,
        args.head,
        include_untracked=args.include_untracked,
    )
    if error is not None:
        return Selection((), True, True, False, (error,))
    return select_paths(paths)


def write_github_output(
    output_path: Path,
    selection: Selection,
    *,
    canonical_full: bool,
    full_matrix: bool,
    include_macos: bool = True,
) -> None:
    primary_mode = "full" if canonical_full else selection.mode
    python_edge = not full_matrix and (selection.fallback_full or bool(selection.modules))
    portable = full_matrix or selection.portable
    portable_os = (
        ["macos-latest", "windows-latest"]
        if include_macos or full_matrix
        else ["windows-latest"]
    )
    lines = (
        f"primary-mode={primary_mode}",
        f"groups={','.join(selection.groups)}",
        f"fallback-full={str(selection.fallback_full).lower()}",
        f"python-edge={str(python_edge).lower()}",
        f"portable={str(portable).lower()}",
        f"portable-os={json.dumps(portable_os)}",
        f"codex={str(selection.codex).lower()}",
        f"full-matrix={str(full_matrix).lower()}",
    )
    with output_path.open("a", encoding="utf-8") as output:
        output.write("\n".join(lines) + "\n")


def resolve_jobs(raw: str | int) -> int:
    if isinstance(raw, int):
        if raw < 1:
            raise argparse.ArgumentTypeError("jobs must be at least 1 or 'auto'")
        return raw
    value = raw.strip().lower()
    if value == "auto":
        return max(1, min(os.cpu_count() or 1, 4))
    try:
        parsed = int(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError("jobs must be at least 1 or 'auto'") from exc
    if parsed < 1:
        raise argparse.ArgumentTypeError("jobs must be at least 1 or 'auto'")
    return parsed


def _flatten_suite(suite: unittest.TestSuite) -> list[str] | None:
    test_ids: list[str] = []
    for item in suite:
        if isinstance(item, unittest.TestSuite):
            nested = _flatten_suite(item)
            if nested is None:
                return None
            test_ids.extend(nested)
        else:
            if type(item).__name__ == "_FailedTest":
                return None
            test_ids.append(item.id())
    return test_ids


def discover_unittest_ids(command: list[str]) -> list[str] | None:
    if len(command) < 4 or command[1:3] != ["-m", "unittest"]:
        return None
    if str(ROOT) not in sys.path:
        sys.path.insert(0, str(ROOT))
    loader = unittest.TestLoader()
    try:
        if command[3] == "discover":
            targets = sorted(
                f"tests.{path.stem}"
                for path in (ROOT / "tests").glob("test_*.py")
                if path.is_file()
            )
            if not targets:
                return None
            suite = loader.loadTestsFromNames(targets)
        else:
            targets = [item for item in command[3:] if not item.startswith("-")]
            if not targets:
                return None
            suite = loader.loadTestsFromNames(targets)
    except Exception:
        return None
    test_ids = _flatten_suite(suite)
    if not test_ids:
        return None
    return sorted(dict.fromkeys(test_ids))


def run_unittest_parallel(command: list[str], *, jobs: int) -> int | None:
    if jobs <= 1:
        return None
    test_ids = discover_unittest_ids(command)
    if test_ids is None or len(test_ids) < 8:
        return None
    worker_count = min(jobs, len(test_ids))
    shards = [test_ids[index::worker_count] for index in range(worker_count)]
    # Keep per-worker argv safely below platform limits (especially Windows CreateProcess).
    if any(sum(len(name) + 1 for name in shard) > 16000 for shard in shards):
        return None

    environment = dict(os.environ)
    environment["PYTHONDONTWRITEBYTECODE"] = "1"
    started = time.monotonic()

    def execute_shard(shard: list[str]) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [sys.executable, "-m", "unittest", *shard],
            cwd=ROOT,
            env=environment,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            check=False,
        )

    with ThreadPoolExecutor(max_workers=worker_count) as pool:
        results = list(pool.map(execute_shard, shards))

    elapsed = time.monotonic() - started
    failed_code = 0
    skipped = 0
    for index, completed in enumerate(results, start=1):
        match = re.search(r"skipped=(\d+)", completed.stderr)
        if match:
            skipped += int(match.group(1))
        if completed.returncode != 0:
            failed_code = completed.returncode
            print(
                f"--- Worker {index}/{worker_count} FAILED (exit {completed.returncode}) ---",
                file=sys.stderr,
                flush=True,
            )
            if completed.stdout:
                print(completed.stdout, end="", flush=True)
            if completed.stderr:
                print(completed.stderr, end="", file=sys.stderr, flush=True)
    if failed_code == 0:
        skip_note = f" (skipped={skipped})" if skipped else ""
        print(
            f"Ran {len(test_ids)} tests in {elapsed:.2f}s across {worker_count} workers{skip_note} — OK",
            flush=True,
        )
    return failed_code


def run_command(argv: list[str]) -> int:
    environment = dict(os.environ)
    environment["PYTHONDONTWRITEBYTECODE"] = "1"
    return subprocess.run(argv, cwd=ROOT, env=environment, check=False).returncode


def test_commands(selection: Selection, args: argparse.Namespace) -> list[list[str]]:
    commands: list[list[str]] = []
    if args.lane == "primary":
        commands.append([sys.executable, "scripts/validate_repo.py"])
        discover = args.canonical_full or selection.fallback_full
        modules = selection.modules
    elif args.lane == "python":
        discover = selection.fallback_full
        modules = selection.modules
    elif args.lane == "portable" and args.full_matrix:
        discover = False
        modules = tuple(
            module
            for group in GROUP_ORDER
            if group in PORTABLE_GROUPS
            for module in GROUP_MODULES[group]
        )
    else:
        discover = False
        groups = GROUP_ORDER if selection.fallback_full else selection.groups
        modules = tuple(
            case
            for group in groups
            if args.lane != "portable" or group in PORTABLE_GROUPS
            for case in COMPATIBILITY_TESTS[group]
        )
    if discover:
        commands.append(
            [
                sys.executable, "-m", "unittest", "discover",
                "-s", "tests", "-p", "test_*.py", "-v",
            ]
        )
    elif modules:
        commands.append([sys.executable, "-m", "unittest", "-v", *modules])
    return commands


def report_selection(selection: Selection, args: argparse.Namespace) -> None:
    report = {
        "mode": "full" if args.canonical_full and args.lane == "primary" else selection.mode,
        "groups": list(selection.groups),
        "lane": args.lane,
        "portable": args.full_matrix or selection.portable,
        "codex": selection.codex,
        "reasons": list(selection.reasons),
        "commands": test_commands(selection, args),
    }
    if getattr(args, "json", False):
        print(json.dumps(report, indent=2), flush=True)
        return
    print(
        "Impact selection:",
        f"mode={report['mode']}",
        f"groups={','.join(selection.groups) or 'none'}",
        f"lane={args.lane}",
        f"portable={report['portable']}",
        f"codex={selection.codex}",
        flush=True,
    )
    for reason in selection.reasons:
        print(f"Impact fallback: {reason}", file=sys.stderr, flush=True)
    if args.command == "select":
        for command in report["commands"]:
            print(f"Planned: {shlex.join(command)}", flush=True)


def run_tests(selection: Selection, args: argparse.Namespace) -> int:
    report_selection(selection, args)
    commands = test_commands(selection, args)
    jobs = resolve_jobs(getattr(args, "jobs", 1))
    if not commands:
        print("No impact-scoped checks selected.", flush=True)
    for command in commands:
        print(f"Running: {shlex.join(command)}", flush=True)
        parallel_result = run_unittest_parallel(command, jobs=jobs)
        result = run_command(command) if parallel_result is None else parallel_result
        if result != 0:
            return result
    return 0


def boolean(value: str) -> bool:
    if value not in {"true", "false"}:
        raise argparse.ArgumentTypeError("expected true or false")
    return value == "true"


def parser() -> argparse.ArgumentParser:
    cli = argparse.ArgumentParser(description=__doc__)
    subparsers = cli.add_subparsers(dest="command", required=True)
    for command in ("select", "run"):
        subparser = subparsers.add_parser(command)
        subparser.add_argument("--base")
        subparser.add_argument("--head")
        subparser.add_argument("--path", action="append")
        subparser.add_argument("--group", action="append", choices=GROUP_ORDER)
        subparser.add_argument(
            "--groups",
            help="Comma-separated precomputed component groups from CI scope output",
        )
        subparser.add_argument(
            "--fallback-full",
            type=boolean,
            default=None,
            help="Precomputed full-suite fallback flag from CI scope output",
        )
        subparser.add_argument("--include-untracked", action="store_true")
        subparser.add_argument("--canonical-full", type=boolean, default=False)
        subparser.add_argument("--full-matrix", type=boolean, default=False)
        subparser.add_argument(
            "--lane", choices=("primary", "python", "compatibility", "portable"), default="primary"
        )
        if command == "select":
            subparser.add_argument("--github-output", type=Path)
            subparser.add_argument(
                "--include-macos",
                type=boolean,
                default=True,
                help="Include macos-latest in portable-os CI matrix output",
            )
            subparser.add_argument(
                "--json", action="store_true",
                help="Print the planned checks as JSON without running them",
            )
        else:
            subparser.add_argument(
                "--jobs",
                default="1",
                help="Parallel unittest worker count ('auto' or positive integer; default: 1)",
            )
    return cli


def main() -> int:
    args = parser().parse_args()
    selection = resolve_selection(args)
    if args.command == "select":
        if args.github_output is not None:
            write_github_output(
                args.github_output,
                selection,
                canonical_full=args.canonical_full,
                full_matrix=args.full_matrix,
                include_macos=args.include_macos,
            )
        report_selection(selection, args)
        return 0
    return run_tests(selection, args)


if __name__ == "__main__":
    raise SystemExit(main())
