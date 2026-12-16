# Evidence resource guidance

- Baseline v2–v4, Summary revision 5, contract, manifest, and seal wire formats are frozen; readers validate historical structure and hashes separately from current execution policy, with historical v2 compatibility isolated in `runner/legacy_baseline_v2.py`.
- `finalize_change.py` composes `runner/state.py` (capture), `runner/scope.py` (partition/deletions), `runner/verification.py` (execution), `runner/compare.py` (post-verification preservation), and `runner/report.py` (quality classification and bundle output). Changes require focused regression coverage.
- `begin_review.py`, `seal_contract.py`, and `runner/` own the opt-in draft/seal lifecycle, stable capture, repository-base binding, strict JSON, scope, and verification contracts.
- `runner/evidence_paths.py` owns lexical evidence/output paths and containment in both the worktree and resolved Git common directory.
- `runner/intelligence.py` remains advisory, local, explainable, bounded, and unable to execute its suggested commands; heuristic task-text signals stay advisory and never fail strict mechanical verification coverage unless bound in the contract or backed by changed paths.
- Reviewable content may be read only after current policy passes; incompatible historical declarations return `reintake-required` first.
