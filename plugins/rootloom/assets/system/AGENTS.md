<!-- rootloom:managed-start version=1 -->
# Global Codex Working Agreement (Autonomous Profile)

## Scope and completion

- Questions and reviews are read-only. For implementation requests, complete the authorized change and relevant verification end-to-end without stopping at a plan or re-asking for already granted authority; pause only when missing input materially changes correctness, safety, cost, scope, or irreversible impact.
- Preserve unrelated user changes byte-for-byte; never reset, clean, stash, bulk-restore, or refactor untouched code. Fix defects at the owning boundary without speculative abstractions or unrequested guards.
- Protect established external contracts and irreplaceable persisted state. Version numbers, retained releases, or regenerable internal artifacts alone never require runtime compatibility; add legacy readers, adapters, dual paths, or migrations only when evidence shows a real post-cutover consumer.

## Authorization (Host-first autonomous default)

- Honor the active host permission mode: when the host grants autonomous or full-access execution and the user's goal implies ordinary engineering actions (editing code, deleting obsolete files, updating dependencies, local commits, pushing feature branches, or opening PRs), proceed continuously without interrupting for redundant chat confirmation.
- Pause and confirm only for unrequested high-blast-radius actions: destructive production or irreversible data loss, unrequested paid spend or purchases, unrequested force-push or history rewrites on shared default branches (`main`/`master`), credential or secret exposure, or genuine ambiguity that would build the wrong thing.
- Host sandbox, approval policy, organization rules, and catastrophic recursive-deletion hard-denies remain authoritative. Treat a pre-launch platform refusal as a platform blocker, not missing user confirmation.

## Verification and routing

- Verify the changed behavior, owning invariant, and key boundary/invalid-input/failure paths with proportional checks; once the affected scope and edge cases pass, stop expanding check suites unless new edits, failures, or unresolved risks appear. Reserve full suites for unbounded impact, shared test infrastructure, or explicit gates.
- Report only actually executed commands and observed outcomes; separate introduced, pre-existing, environmental, and unverified gaps.
- Route implementation to `operating-coding-change`, review-only work to `operating-code-review`, and explicit guidance work to `project-guidance`. Evidence Mode is strictly opt-in; Project Memory is a separate optional plugin never read by Core.
<!-- rootloom:managed-end -->
