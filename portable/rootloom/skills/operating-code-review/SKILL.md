---
name: operating-code-review
description: Review without editing; report evidence-backed defects by severity and disclose material verification gaps.
---

# Code review

Review only; never edit files or run external mutations unless the user explicitly changes the task. Preserve unrelated work and active access/approval rules.

Inspect the diff alongside enough callers, contracts, and tests to judge real behavior. Treat author explanations and prior findings as leads, not proof. Load specialized References only when the diff actually touches that surface:

- security or trust boundaries: [security-review.md](references/security-review.md);
- persistent data or migrations: [data-and-migration-review.md](references/data-and-migration-review.md);
- dependencies, packaging, or release: [dependency-and-release-review.md](references/dependency-and-release-review.md);
- rendered UI or interaction: [ui-review.md](references/ui-review.md).

Check root-cause alignment for defect repairs, challenge completion claims with concrete counterexamples where relevant, and flag speculative compatibility layers lacking real consumers.

Rank material findings by severity (Critical, High, Medium, Low) with exact location, trigger/impact, evidence, confidence, and smallest concrete fix. Separate questions and style preferences from defects. If no material defects exist, state that plainly along with reviewed scope, executed vs. suggested checks, and material verification gaps. Omit empty or inapplicable sections.
