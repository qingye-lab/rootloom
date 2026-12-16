---
name: operating-coding-change
description: Complete scoped code changes with proportional verification; load governed, Evidence, and external-action procedures only when needed.
---

# Coding change

Implement the requested outcome within repository guidance and authorized scope. A question or review alone never authorizes edits. Preserve unrelated tracked and untracked work; a dirty worktree is a preservation constraint, not a reason to clean or escalate.

## Diagnose and route

Read only the evidence needed to identify the owning boundary and verification surface. For defects, trace trigger → owning boundary → violated invariant → root cause; label any unproved workaround as mitigation with its removal condition.

Route internally without asking the user to pick a workflow:

- `direct` / `scoped` (default, no Reference load): local mechanical edits, bounded defects, features, tests, refactors, and docs.
- `governed`: changes touching security, production, infrastructure, destructive effects, major dependencies, established public APIs, irreplaceable persisted contracts, or materially uncertain blast radius. Read [governed-change.md](references/governed-change.md) and [verification-contract.md](references/verification-contract.md) before dependent edits. Regenerable internal artifacts, file count, or keyword mentions alone do not trigger this route; require real post-cutover consumers.
- `evidence`: only on explicit request or applicable repository gate. Read [evidence-mode.md](references/evidence-mode.md), [evidence-contract.md](references/evidence-contract.md), and [verification-contract.md](references/verification-contract.md).
- `external`: for deployment, release, infrastructure, production data, or external execution, read [external-actions.md](references/external-actions.md). Verify exact authorization, preserve approval gates, and never infer permission for destructive/irreversible actions; stop only the dependent action if blocked.

## Implement and verify

Change the owning boundary minimally and coherently (complete renames and remove newly dead state) using existing architecture and dependencies. Avoid unrelated cleanup, speculative concurrency/abstraction layers, silent fallbacks, weakened tests, and unrequested compatibility paths for regenerable internal state.

Verify the requested behavior, owning invariant, and key boundary/invalid-input/failure paths with proportional test commands (do not shrink edge-case coverage to save lines; for docs, check structure and plausible misinterpretation). Broaden check suites only for new edits, failures, unresolved risk, shared test infrastructure, or explicit gates.

Inspect the final diff and untracked state for scope and preserved user work. Report exact executed commands, observed results, root cause (for defects), and material limitations; emit `ROOT_CAUSE_ALIGNMENT: PASS | FAIL` only when a formal contract requests it.

## Large artifacts

Use bounded local reads first. Load [artifact-context.md](references/artifact-context.md) only when repeated access or substantial context cost justifies cached receipts, or when isolation is requested. Missing worker support never blocks ordinary bounded reads unless isolation is mandatory.
