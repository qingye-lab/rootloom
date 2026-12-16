from __future__ import annotations

from pathlib import Path
import tempfile
import unittest
from unittest import mock

from scripts import validate_repo as validator


ROOT = Path(__file__).resolve().parents[1]


class WebsiteContractTests(unittest.TestCase):
    def test_current_site_satisfies_zero_telemetry_static_contract(self) -> None:
        errors: list[str] = []
        validator.validate_website(errors, validator.repository_files())
        self.assertEqual(errors, [])
        for manifest in (
            "package.json",
            "pnpm-lock.yaml",
            "package-lock.json",
            "yarn.lock",
            "bun.lock",
        ):
            self.assertFalse((ROOT / manifest).exists())
        main_js = (ROOT / "site" / "main.js").read_text(encoding="utf-8")
        for router_signal in ("pushState", "replaceState", "popstate"):
            self.assertNotIn(router_signal, main_js)

    def test_shared_validator_rejects_telemetry_and_entry_drift(self) -> None:
        sources = {
            relative: (ROOT / relative).read_text(encoding="utf-8")
            for relative in ("index.html", "site/main.js", "site/styles.css")
        }
        index = sources["index.html"]
        cases = (
            (
                "external telemetry script",
                "index.html",
                index + '<script defer src="https://vibeloft.ai/telemetry/v1.js"></script>',
                "third-party or retired telemetry scripts",
            ),
            (
                "retired credential remnant",
                "notes.md",
                "token=vl_web." + ("A" * 43),
                "retired VibeLoft browser auth key",
            ),
            (
                "second HTML entry",
                "extra.html",
                "<html></html>",
                "one global HTML entry",
            ),
            (
                "collector call in host js",
                "site/main.js",
                "trackPageView();",
                "retired telemetry or external collector",
            ),
            (
                "canonical origin mismatch",
                "index.html",
                index.replace(validator.WEBSITE_PRODUCTION_URL, "https://example.invalid/"),
                "canonical URL differs",
            ),
        )
        for label, relative, content, expected in cases:
            with (
                self.subTest(case=label),
                tempfile.TemporaryDirectory(prefix="rootloom-web-") as temporary,
            ):
                root = Path(temporary)
                files: list[Path] = []
                for name, value in {**sources, relative: content}.items():
                    target = root / name
                    target.parent.mkdir(parents=True, exist_ok=True)
                    target.write_text(value, encoding="utf-8")
                    files.append(target)
                errors: list[str] = []
                with mock.patch.object(validator, "ROOT", root):
                    validator.validate_website(errors, sorted(files))
                self.assertTrue(any(expected in error for error in errors), errors)


if __name__ == "__main__":
    unittest.main()
