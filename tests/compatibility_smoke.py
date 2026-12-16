#!/usr/bin/env python3
"""Exercise Rootloom Personal Core against the installed Codex CLI."""

from __future__ import annotations

import json
import os
from pathlib import Path
import subprocess
import tempfile
from typing import Any


PLUGIN_ID = "rootloom@rootloom"
REPO_ROOT = Path(__file__).resolve().parents[1]


def run(argv: list[str], *, env: dict[str, str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        argv,
        cwd=REPO_ROOT,
        env=env,
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )


def installed_plugin_path(payload: dict[str, Any]) -> Path | None:
    for item in payload.get("installed", []):
        if item.get("pluginId") == PLUGIN_ID:
            raw = item.get("source", {}).get("path")
            return Path(raw) if raw else None
    return None


def main() -> int:
    with tempfile.TemporaryDirectory(prefix="rootloom-compatibility-", dir=Path.home()) as temporary:
        codex_home = Path(temporary) / "codex-home"
        codex_home.mkdir()
        env = os.environ.copy()
        env["CODEX_HOME"] = str(codex_home)
        env["PYTHONDONTWRITEBYTECODE"] = "1"

        commands: dict[str, subprocess.CompletedProcess[str]] = {
            "version": run(["codex", "--version"], env=env),
            "marketplace": run(
                ["codex", "plugin", "marketplace", "add", str(REPO_ROOT), "--json"],
                env=env,
            ),
            "install": run(["codex", "plugin", "add", PLUGIN_ID, "--json"], env=env),
            "plugin_list": run(["codex", "plugin", "list", "--json"], env=env),
        }
        plugin_path: Path | None = None
        if commands["plugin_list"].returncode == 0:
            try:
                plugin_path = installed_plugin_path(json.loads(commands["plugin_list"].stdout))
            except json.JSONDecodeError:
                pass
        setup_script = (
            plugin_path / "skills" / "setup-rootloom" / "scripts" / "setup_rootloom.py"
            if plugin_path
            else Path("missing")
        )
        setup_base = [
            "python3",
            str(setup_script),
            "--codex-home",
            str(codex_home),
            "--json",
        ]
        plugin_install_side_effects = [
            path
            for path in (
                "AGENTS.md",
                "rules/rootloom.rules",
                ".rootloom/components.json",
                ".rootloom/state.json",
            )
            if (codex_home / path).exists()
        ]
        commands["setup_install"] = run(
            [*setup_base, "install", "--preset", "personal"], env=env
        )
        commands["setup_status"] = run([*setup_base, "status"], env=env)
        commands["setup_upgrade"] = run([*setup_base, "upgrade"], env=env)

        rules = codex_home / "rules" / "rootloom.rules"
        decisions: dict[str, str | None] = {}
        for name, argv in (
            ("commit", ["git", "commit", "-m", "compatibility"]),
            ("clean_dry_run", ["git", "clean", "--dry-run"]),
            ("push", ["git", "push", "origin", "main"]),
            (
                "force_push",
                ["git", "push", "--force-with-lease", "origin", "main"],
            ),
            (
                "positional_force_push",
                ["git", "push", "origin", "--force", "main"],
            ),
            ("clean_force", ["git", "clean", "-fdx"]),
            ("pr_create", ["gh", "pr", "create", "--title", "compatibility"]),
            ("pr_merge", ["gh", "pr", "merge", "123", "--merge"]),
            ("release_create", ["gh", "release", "create", "v9.9.9"]),
            ("release_delete", ["gh", "release", "delete", "v9.9.9"]),
            ("package_publish", ["npm", "publish"]),
            ("image_push", ["docker", "push", "example/app:latest"]),
            ("cluster_apply", ["kubectl", "apply", "-f", "deployment.yaml"]),
            ("cluster_delete", ["kubectl", "delete", "pod", "app-1"]),
            ("helm_uninstall", ["helm", "uninstall", "app"]),
            ("terraform_destroy", ["terraform", "destroy"]),
            ("pulumi_destroy", ["pulumi", "destroy"]),
            ("bulk_restore", ["git", "restore", "."]),
            ("reset", ["git", "reset", "--hard"]),
            ("catastrophic_delete", ["rm", "-rf", "/"]),
        ):
            completed = run(
                ["codex", "execpolicy", "check", "--rules", str(rules), "--", *argv],
                env=env,
            )
            commands[f"rule_{name}"] = completed
            try:
                decisions[name] = json.loads(completed.stdout).get("decision")
            except json.JSONDecodeError:
                decisions[name] = None

        commands["rollback"] = run([*setup_base, "rollback"], env=env)
        leftovers = [
            path
            for path in ("AGENTS.md", "rules/rootloom.rules", ".rootloom/components.json")
            if (codex_home / path).exists()
        ]
        failed = {
            name: {
                "returncode": completed.returncode,
                "stdout_tail": completed.stdout[-500:],
                "stderr_tail": completed.stderr[-500:],
            }
            for name, completed in commands.items()
            if completed.returncode != 0
        }
        passed = (
            plugin_path is not None
            and not failed
            and not plugin_install_side_effects
            and decisions
            == {
                "commit": "allow",
                "clean_dry_run": "allow",
                "push": None,
                "force_push": None,
                "positional_force_push": None,
                "clean_force": None,
                "pr_create": None,
                "pr_merge": None,
                "release_create": None,
                "release_delete": None,
                "package_publish": None,
                "image_push": None,
                "cluster_apply": None,
                "cluster_delete": None,
                "helm_uninstall": None,
                "terraform_destroy": None,
                "pulumi_destroy": None,
                "bulk_restore": None,
                "reset": None,
                "catastrophic_delete": "forbidden",
            }
            and not leftovers
            and not (codex_home / "agents").exists()
            and not (codex_home / "high-assurance.config.toml").exists()
        )
        print(
            json.dumps(
                {
                    "passed": passed,
                    "codex_version": commands["version"].stdout.strip(),
                    "plugin_path": str(plugin_path) if plugin_path else None,
                    "plugin_install_side_effects": plugin_install_side_effects,
                    "rule_decisions": decisions,
                    "managed_leftovers_after_rollback": leftovers,
                    "failed_commands": failed,
                },
                indent=2,
                sort_keys=True,
            )
        )
        return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
