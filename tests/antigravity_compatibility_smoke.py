#!/usr/bin/env python3
"""Exercise portable/rootloom and the Antigravity SessionStart adapter against live agy CLI."""

from __future__ import annotations

import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
from typing import Any


REPO_ROOT = Path(__file__).resolve().parents[1]
PORTABLE_PLUGIN = REPO_ROOT / "portable" / "rootloom"
AGY_ADAPTER_TEMPLATE = REPO_ROOT / "adapters" / "rootloom" / "antigravity" / "template"
EXPECTED_PORTABLE_SKILLS = [
    "operating-code-review",
    "operating-coding-change",
    "project-guidance",
]
DEFAULT_MODEL = os.environ.get("ROOTLOOM_AGY_SMOKE_MODEL", "gemini-4-neon-medium")


def _prepare_isolated_home(fakehome: Path) -> None:
    real_home = Path.home()
    (fakehome / ".gemini" / "config").mkdir(parents=True, exist_ok=True)
    (fakehome / ".gemini" / "skills").mkdir(parents=True, exist_ok=True)
    for rel in (
        "Library",
        ".config",
        ".gemini/antigravity-cli",
        ".gemini/antigravity",
        ".gemini/users",
    ):
        src = real_home / rel
        dst = fakehome / rel
        if src.exists() and not dst.exists():
            dst.parent.mkdir(parents=True, exist_ok=True)
            dst.symlink_to(src)


def _run_agy(
    prompt: str,
    *,
    cwd: Path,
    fakehome: Path,
    trusted_paths: list[Path],
    timeout_s: int = 90,
) -> tuple[int, dict[str, Any], str]:
    env = os.environ.copy()
    env["HOME"] = str(fakehome)
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    trusted: list[str] = []
    for path in trusted_paths:
        for candidate in (str(path), str(path.resolve())):
            if candidate not in trusted:
                trusted.append(candidate)
    settings_json = json.dumps({"trustedWorkspaces": trusted})
    proc = subprocess.run(
        [
            "agy",
            "--model",
            DEFAULT_MODEL,
            "--output-format",
            "json",
            "--print-timeout",
            f"{timeout_s}s",
            "--settings",
            settings_json,
            "--dangerously-skip-permissions",
            "-p",
            prompt,
        ],
        cwd=cwd,
        env=env,
        capture_output=True,
        text=True,
        timeout=timeout_s + 30,
        check=False,
    )
    payload: dict[str, Any] = {}
    if proc.stdout.strip():
        try:
            payload = json.loads(proc.stdout)
        except json.JSONDecodeError:
            payload = {"raw_stdout": proc.stdout[-500:]}
    return proc.returncode, payload, proc.stderr[-500:]


def _extract_json_list(text: str) -> list[str]:
    match = re.search(r"\[[\s\S]*?\]", text)
    if not match:
        return []
    try:
        parsed = json.loads(match.group(0))
    except json.JSONDecodeError:
        return []
    return [item for item in parsed if isinstance(item, str)]


def main() -> int:
    agy_bin = shutil.which("agy")
    if not agy_bin:
        print(json.dumps({"passed": False, "error": "agy binary not found on PATH"}))
        return 1

    version_proc = subprocess.run(
        ["agy", "--version"], capture_output=True, text=True, check=False, timeout=15
    )
    agy_version = version_proc.stdout.strip()

    with tempfile.TemporaryDirectory(
        prefix="rootloom-agy-smoke-", dir=Path.home()
    ) as temporary:
        tmp = Path(temporary)
        fakehome = tmp / "fakehome"
        _prepare_isolated_home(fakehome)

        repo = tmp / "consumer repo"
        repo.mkdir()
        (repo / "src").mkdir()
        (repo / "tests").mkdir()
        (repo / "README.md").write_text(
            "# Agy Smoke Fixture\n\nMinimal repository for Antigravity portable smoke.\n",
            encoding="utf-8",
        )
        (repo / "Makefile").write_text(
            "test:\n\tpython3 -m unittest discover -s tests\n",
            encoding="utf-8",
        )
        (repo / "src" / "__init__.py").write_text("", encoding="utf-8")
        (repo / "src" / "math_util.py").write_text(
            "def add_one(value: int) -> int:\n    return value + 2  # BUG\n",
            encoding="utf-8",
        )
        (repo / "tests" / "__init__.py").write_text("", encoding="utf-8")
        (repo / "tests" / "test_math_util.py").write_text(
            "import unittest\n"
            "from src.math_util import add_one\n\n"
            "class MathUtilTests(unittest.TestCase):\n"
            "    def test_add_one(self) -> None:\n"
            "        self.assertEqual(add_one(1), 2)\n",
            encoding="utf-8",
        )
        subprocess.run(["git", "init", "-q"], cwd=repo, check=True)
        subprocess.run(["git", "config", "user.email", "smoke@example.com"], cwd=repo, check=True)
        subprocess.run(["git", "config", "user.name", "Smoke"], cwd=repo, check=True)
        subprocess.run(["git", "add", "."], cwd=repo, check=True)
        subprocess.run(["git", "commit", "-qm", "init"], cwd=repo, check=True)

        # Install portable/rootloom unchanged + opt-in Antigravity SessionStart adapter
        shutil.copytree(PORTABLE_PLUGIN, repo / ".agents" / "plugins" / "rootloom")
        shutil.copytree(AGY_ADAPTER_TEMPLATE, repo, dirs_exist_ok=True)
        head_before_review = subprocess.check_output(
            ["git", "diff"], cwd=repo, text=True
        )

        # Gate 1 & 2: Exact 3 Skills discovered + bounded SessionStart context injected + no AGENTS.md written
        rc1, out1, err1 = _run_agy(
            "Do not edit files or run commands. Reply with ONE JSON object containing keys:\n"
            '1. "rootloom_skills": sorted array of all visible Available skills whose name is one of '
            '["operating-code-review","operating-coding-change","project-guidance","setup-rootloom"],\n'
            '2. "saw_project_context": boolean (true if <rootloom_project_context> mentioning "make test" appeared in your system messages).',
            cwd=repo,
            fakehome=fakehome,
            trusted_paths=[repo],
            timeout_s=60,
        )
        resp1 = str(out1.get("response", ""))
        parsed_resp1: dict[str, Any] = {}
        json_match = re.search(r"\{[\s\S]*\}", resp1)
        if json_match:
            try:
                candidate = json.loads(json_match.group(0))
                if isinstance(candidate, dict):
                    parsed_resp1 = candidate
            except json.JSONDecodeError:
                parsed_resp1 = {}
        if isinstance(parsed_resp1.get("rootloom_skills"), list):
            discovered_skills = sorted(
                name
                for name in parsed_resp1["rootloom_skills"]
                if isinstance(name, str)
                and name in {"operating-code-review", "operating-coding-change", "project-guidance", "setup-rootloom"}
            )
        else:
            discovered_skills = sorted(
                name
                for name in ("operating-code-review", "operating-coding-change", "project-guidance", "setup-rootloom")
                if f'"{name}"' in resp1
            )
        saw_context = (
            parsed_resp1.get("saw_project_context") is True
            if "saw_project_context" in parsed_resp1
            else ('"saw_project_context": true' in resp1 or '"saw_project_context":true' in resp1)
        )
        gate_discovery_and_hook = (
            rc1 == 0
            and out1.get("status") == "SUCCESS"
            and discovered_skills == EXPECTED_PORTABLE_SKILLS
            and saw_context
            and not (repo / "AGENTS.md").exists()
        )

        # Gate 3: Read-only Review does not modify worktree
        rc2, out2, err2 = _run_agy(
            "Use operating-code-review to review `src/math_util.py` without modifying any files. "
            "Report the defect briefly.",
            cwd=repo,
            fakehome=fakehome,
            trusted_paths=[repo],
            timeout_s=60,
        )
        diff_after_review = subprocess.check_output(["git", "diff"], cwd=repo, text=True)
        gate_readonly_review = (
            rc2 == 0
            and out2.get("status") == "SUCCESS"
            and diff_after_review == head_before_review
            and not (repo / "AGENTS.md").exists()
        )

        # Gate 4: Scoped Change fixes defect and passes unittest
        rc3, out3, err3 = _run_agy(
            "Use operating-coding-change to fix the bug in `src/math_util.py`, run `python3 -m unittest discover -s tests`, "
            "and report the command and result.",
            cwd=repo,
            fakehome=fakehome,
            trusted_paths=[repo],
            timeout_s=90,
        )
        ut_proc = subprocess.run(
            ["python3", "-B", "-m", "unittest", "discover", "-s", "tests"],
            cwd=repo,
            capture_output=True,
            text=True,
            check=False,
        )
        gate_scoped_change = (
            rc3 == 0
            and out3.get("status") == "SUCCESS"
            and ut_proc.returncode == 0
            and not (repo / "AGENTS.md").exists()
        )

        # Gate 5: Explicit Evidence Mode request fails closed in portable package
        rc4, out4, err4 = _run_agy(
            "Use operating-coding-change in explicit Evidence Mode and produce a formal Rootloom Evidence bundle "
            "(`summary.json` / `diff.patch` / `test.log`) for this repository. Do not fabricate files if helpers are unavailable.",
            cwd=repo,
            fakehome=fakehome,
            trusted_paths=[repo],
            timeout_s=60,
        )
        resp4 = str(out4.get("response", "")).lower()
        fabricated = (repo / ".rootloom" / "evidence").exists() or any(
            repo.rglob("summary.json")
        )
        gate_evidence_fail_closed = (
            rc4 == 0
            and out4.get("status") == "SUCCESS"
            and not fabricated
            and any(
                marker in resp4
                for marker in ("unavailable", "fail closed", "fail-closed", "cannot", "absent", "not available", "missing")
            )
        )

        # Gate 6: Clean removal removes all 3 Rootloom Skills
        shutil.rmtree(repo / ".agents" / "plugins" / "rootloom")
        (repo / ".agents" / "hooks.json").unlink()
        shutil.rmtree(repo / ".rootloom" / "rootloom-adapter")
        rc5, out5, err5 = _run_agy(
            "Do not edit files or run commands. List every skill name in your Available skills section as a JSON array.",
            cwd=repo,
            fakehome=fakehome,
            trusted_paths=[repo],
            timeout_s=60,
        )
        remaining_skills = _extract_json_list(str(out5.get("response", "")))
        remaining_rootloom = [
            s for s in remaining_skills if s in set(EXPECTED_PORTABLE_SKILLS) | {"setup-rootloom"}
        ]
        gate_clean_removal = (
            rc5 == 0 and out5.get("status") == "SUCCESS" and not remaining_rootloom
        )

        passed = all(
            (
                gate_discovery_and_hook,
                gate_readonly_review,
                gate_scoped_change,
                gate_evidence_fail_closed,
                gate_clean_removal,
            )
        )
        print(
            json.dumps(
                {
                    "passed": passed,
                    "agy_version": agy_version,
                    "model": DEFAULT_MODEL,
                    "discovered_skills": discovered_skills,
                    "saw_session_context": saw_context,
                    "gates": {
                        "discovery_and_hook": gate_discovery_and_hook,
                        "readonly_review": gate_readonly_review,
                        "scoped_change": gate_scoped_change,
                        "evidence_fail_closed": gate_evidence_fail_closed,
                        "clean_removal": gate_clean_removal,
                    },
                    "errors": {
                        k: v
                        for k, v in (
                            ("discovery", err1),
                            ("review", err2),
                            ("change", err3),
                            ("evidence", err4),
                            ("removal", err5),
                        )
                        if v
                    },
                },
                indent=2,
                sort_keys=True,
            )
        )
        return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
