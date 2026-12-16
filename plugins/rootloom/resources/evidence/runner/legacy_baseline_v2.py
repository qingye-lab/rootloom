"""Isolated historical Baseline v2 compatibility helpers.

Current intakes produce Baseline v3 or opt-in Baseline v4. This module isolates
the frozen v2 wire-format compatibility checks so legacy provenance handling
stays separated from current-production v3/v4 code paths.
"""

from __future__ import annotations

from typing import Any, Callable


LEGACY_BASELINE_FORMAT_V2 = "rootloom-change-baseline-v2"
LEGACY_V2_SEALED_PROVENANCE = "operator-sealed"


def is_legacy_v2_baseline(payload: dict[str, Any]) -> bool:
    return payload.get("format") == LEGACY_BASELINE_FORMAT_V2


def is_legacy_v2_sealed(payload: dict[str, Any]) -> bool:
    return (
        is_legacy_v2_baseline(payload)
        and payload.get("evidence_provenance") == LEGACY_V2_SEALED_PROVENANCE
    )


def validate_legacy_v2_baseline(
    payload: dict[str, Any],
    validator: Callable[..., None],
) -> None:
    validator(
        payload,
        version=2,
        sealed_provenance=LEGACY_V2_SEALED_PROVENANCE,
        enforce_current_reviewability_policy=False,
    )
