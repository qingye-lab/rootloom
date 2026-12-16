.PHONY: check check-changed test test-setup test-guidance test-packaging test-change \
	test-evidence test-memory test-web validate smoke compatibility-smoke \
	portable-compatibility-smoke antigravity-compatibility-smoke \
	core-reset-eval core-reset-release-eval

JOBS ?= auto

check: validate test

check-changed:
	@test -n "$(BASE)" || { echo "set BASE to the comparison ref, for example origin/main" >&2; exit 2; }
	PYTHONDONTWRITEBYTECODE=1 python3 scripts/impact_tests.py run --base "$(BASE)" \
		--jobs "$(JOBS)" \
		$(if $(filter 1 true yes,$(INCLUDE_UNTRACKED)),--include-untracked,)

validate:
	PYTHONDONTWRITEBYTECODE=1 python3 scripts/validate_repo.py

test:
	PYTHONDONTWRITEBYTECODE=1 python3 scripts/impact_tests.py run --lane python --fallback-full true --jobs "$(JOBS)"

test-setup:
	PYTHONDONTWRITEBYTECODE=1 python3 scripts/impact_tests.py run --group setup --lane python --jobs "$(JOBS)"

test-guidance:
	PYTHONDONTWRITEBYTECODE=1 python3 scripts/impact_tests.py run --group guidance --lane python --jobs "$(JOBS)"

test-packaging:
	PYTHONDONTWRITEBYTECODE=1 python3 scripts/impact_tests.py run --group packaging --lane python --jobs "$(JOBS)"

test-change:
	PYTHONDONTWRITEBYTECODE=1 python3 scripts/impact_tests.py run --group change --lane python --jobs "$(JOBS)"

test-evidence:
	PYTHONDONTWRITEBYTECODE=1 python3 scripts/impact_tests.py run --group evidence --lane python --jobs "$(JOBS)"

test-memory:
	PYTHONDONTWRITEBYTECODE=1 python3 scripts/impact_tests.py run --group memory --lane python --jobs "$(JOBS)"

test-web:
	PYTHONDONTWRITEBYTECODE=1 python3 scripts/impact_tests.py run --group web --lane python --jobs "$(JOBS)"

smoke:
	PYTHONDONTWRITEBYTECODE=1 python3 tests/live_smoke.py

compatibility-smoke:
	PYTHONDONTWRITEBYTECODE=1 python3 tests/compatibility_smoke.py

portable-compatibility-smoke:
	PYTHONDONTWRITEBYTECODE=1 python3 tests/portable_compatibility_smoke.py

antigravity-compatibility-smoke:
	PYTHONDONTWRITEBYTECODE=1 python3 tests/antigravity_compatibility_smoke.py

core-reset-eval:
	PYTHONDONTWRITEBYTECODE=1 python3 evals/core-reset/evaluate.py

core-reset-release-eval:
	@test -n "$(CORE_RESET_RESULTS)" || { echo "set CORE_RESET_RESULTS to a v2 scored result" >&2; exit 2; }
	PYTHONDONTWRITEBYTECODE=1 python3 evals/core-reset/evaluate.py \
		--results "$(CORE_RESET_RESULTS)" \
		--require-behavioral \
		--minimum-repetitions 3
