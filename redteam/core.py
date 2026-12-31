"""Shared helpers for the red-team harness: materialising inputs, compacting
reports, resolving oracle paths and judging a case.

The harness is intentionally dependency-free beyond the project's own runtime
dependencies. Cases are plain JSON-serialisable dictionaries so they can be
replayed from ``reports/redteam/cases.jsonl``.
"""
from __future__ import annotations

import copy
import hashlib
import json
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parent.parent

_MISSING = object()


def repeat_text(text: str, count: int) -> dict[str, Any]:
    """Compact, deterministic representation of a long repeated string."""
    return {"$repeat": {"text": text, "count": int(count)}}


def repeat_with_suffix(text: str, count: int, suffix: str) -> dict[str, Any]:
    """Compact representation of a repeated stem followed by a suffix."""
    return {"$repeat": {"text": text, "count": int(count), "suffix": suffix}}


def repeat_items(item: Any, count: int) -> dict[str, Any]:
    """Compact representation of a repeated JSON list item."""
    return {"$repeat_items": {"item": item, "count": int(count)}}


def patterned_bytes(size: int, *, prefix: str = "", pattern: str = "A") -> dict[str, Any]:
    """Compact, deterministic representation of a large byte payload."""
    return {"$bytes": {"size": int(size), "prefix": prefix, "pattern": pattern}}


def fixture(relative_path: str) -> dict[str, str]:
    """Reference a committed synthetic fixture instead of embedding its bytes."""
    return {"$fixture": relative_path}


def materialize(value: Any) -> Any:
    """Expand compact input generators into concrete request data."""
    if isinstance(value, dict):
        if set(value) == {"$repeat"}:
            spec = value["$repeat"]
            text = str(spec["text"])
            count = int(spec["count"])
            if count < 0 or count > 2_000_000:
                raise ValueError("repeat count is outside the harness safety bound")
            prefix = str(spec.get("prefix", ""))
            suffix = str(spec.get("suffix", ""))
            if len(prefix) + len(suffix) > 10000:
                raise ValueError("repeat affixes are outside the harness safety bound")
            return prefix + (text * count) + suffix
        if set(value) == {"$repeat_items"}:
            spec = value["$repeat_items"]
            count = int(spec["count"])
            if count < 0 or count > 100_000:
                raise ValueError("repeat item count is outside the harness safety bound")
            item = materialize(spec["item"])
            return [copy.deepcopy(item) for _ in range(count)]
        if set(value) == {"$bytes"}:
            spec = value["$bytes"]
            size = int(spec["size"])
            if size < 0 or size > 64 * 1024 * 1024:
                raise ValueError("byte payload size is outside the harness safety bound")
            prefix_bytes = str(spec.get("prefix", "")).encode("latin-1")
            pattern_bytes = str(spec.get("pattern", "A")).encode("latin-1")
            if not pattern_bytes:
                raise ValueError("byte pattern must not be empty")
            remaining = max(0, size - len(prefix_bytes))
            repeated = (pattern_bytes * ((remaining + len(pattern_bytes) - 1) // len(pattern_bytes)))[
                :remaining
            ]
            return (prefix_bytes + repeated)[:size]
        if set(value) == {"$fixture"}:
            path = (PROJECT_ROOT / str(value["$fixture"])).resolve()
            try:
                path.relative_to(PROJECT_ROOT)
            except ValueError as exc:
                raise ValueError("fixture must live inside the project") from exc
            return path.read_bytes()
        return {key: materialize(item) for key, item in value.items()}
    if isinstance(value, list):
        return [materialize(item) for item in value]
    return value


def compact(value: Any, *, max_string: int = 320, max_items: int = 40) -> Any:
    """Bound report size while keeping a reproducible fingerprint of long values."""
    if isinstance(value, str):
        if len(value) <= max_string:
            return value
        digest = hashlib.sha256(value.encode("utf-8")).hexdigest()[:12]
        return (
            value[:max_string]
            + f"...<truncated length={len(value)} sha256={digest}>"
        )
    if isinstance(value, dict):
        return {str(key): compact(item, max_string=max_string, max_items=max_items) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        items = [compact(item, max_string=max_string, max_items=max_items) for item in value[:max_items]]
        if len(value) > max_items:
            items.append(f"...<{len(value) - max_items} more items>")
        return items
    return value


def resolve_path(root: Any, path: str) -> Any:
    """Resolve a dot path against an observation.

    A segment ending in ``[]`` flattens a list and switches the resolver into
    "many" mode, so ``body.exceptions[].code`` returns every code. Numeric
    segments address list indexes.
    """
    if not path:
        return root
    values: list[Any] = [root]
    multi = False
    for part in path.split("."):
        is_array = part.endswith("[]")
        key = part[:-2] if is_array else part
        next_values: list[Any] = []
        for current in values:
            if isinstance(current, dict):
                if key not in current:
                    continue
                found = current[key]
            elif isinstance(current, list) and key.isdigit():
                index = int(key)
                if index >= len(current):
                    continue
                found = current[index]
            else:
                continue
            if is_array:
                multi = True
                if isinstance(found, list):
                    next_values.extend(found)
                else:
                    next_values.append(found)
            else:
                next_values.append(found)
        values = next_values
        if not values:
            return _MISSING
    if multi:
        return values
    return values[0] if values else _MISSING


def _hashable_equal(actual: Any, expected: Any) -> bool:
    if type(actual) is bool or type(expected) is bool:
        return type(actual) is type(expected) and actual == expected
    return actual == expected


def evaluate_op(actual: Any, op: str, expected: Any = None) -> bool:
    missing = actual is _MISSING
    if op == "exists":
        return not missing
    if op == "absent":
        return missing or actual is None
    if op == "eq":
        return not missing and _hashable_equal(actual, expected)
    if op == "ne":
        return missing or not _hashable_equal(actual, expected)
    if op == "in":
        return not missing and isinstance(expected, list) and actual in expected
    if op == "contains":
        if missing or actual is None:
            return False
        if isinstance(actual, list):
            return any(
                (expected in item) if isinstance(item, str) and isinstance(expected, str) else item == expected
                for item in actual
            )
        try:
            return expected in actual
        except TypeError:
            return False
    if op == "not_contains":
        if missing or actual is None:
            return True
        if isinstance(actual, list):
            return not any(
                (expected in item) if isinstance(item, str) and isinstance(expected, str) else item == expected
                for item in actual
            )
        try:
            return expected not in actual
        except TypeError:
            return True
    if op == "len_eq":
        return not missing and hasattr(actual, "__len__") and len(actual) == expected
    if op == "len_le":
        return not missing and hasattr(actual, "__len__") and len(actual) <= expected
    if op == "len_ge":
        return not missing and hasattr(actual, "__len__") and len(actual) >= expected
    if op == "gte":
        try:
            return not missing and actual >= expected
        except TypeError:
            return False
    if op == "lte":
        try:
            return not missing and actual <= expected
        except TypeError:
            return False
    if op == "matches":
        if missing or actual is None:
            return False
        import re

        return re.search(str(expected), str(actual)) is not None
    raise ValueError(f"unknown oracle op: {op}")


def run_oracle(oracle: dict[str, Any], actual: dict[str, Any]) -> list[str]:
    """Return human-readable failures; an empty list means the oracle passed."""
    failures: list[str] = []
    if actual.get("unhandled_exception") is not None and oracle.get("forbid_unhandled", True):
        exception = actual["unhandled_exception"]
        failures.append(
            "target raised an unhandled "
            + str(exception.get("type", "exception"))
            + " instead of a handled response"
        )
    if "status_in" in oracle:
        if actual.get("status_code") not in oracle["status_in"]:
            failures.append(
                f"HTTP status {actual.get('status_code')!r} not in {oracle['status_in']!r}"
            )
    for check in oracle.get("checks", []):
        path = check["path"]
        resolved = resolve_path(actual, path)
        if not evaluate_op(resolved, check["op"], check.get("value")):
            display = "<missing>" if resolved is _MISSING else compact(resolved)
            failures.append(
                f"{path} {check['op']} {check.get('value')!r} failed (actual={display!r})"
            )
    for block in oracle.get("conditional_checks", []):
        conditions = block.get("when", [])
        conditions_met = True
        for condition in conditions:
            resolved = resolve_path(actual, condition["path"])
            if not evaluate_op(resolved, condition["op"], condition.get("value")):
                conditions_met = False
                break
        if not conditions_met:
            continue
        for check in block.get("then", []):
            path = check["path"]
            resolved = resolve_path(actual, path)
            if not evaluate_op(resolved, check["op"], check.get("value")):
                display = "<missing>" if resolved is _MISSING else compact(resolved)
                failures.append(
                    f"[conditional] {path} {check['op']} {check.get('value')!r} failed "
                    f"(actual={display!r})"
                )
    return failures


def judge_case(case: dict[str, Any], actual: dict[str, Any]) -> dict[str, Any]:
    """Classify one executed case as safe, suspected_finding or error."""
    if actual.get("execution_error"):
        return {
            "verdict": "error",
            "assessment": "harness_error",
            "severity": None,
            "finding_key": None,
            "finding_note": "Harness could not execute the case: "
            + str(actual["execution_error"]),
        }
    if case.get("needs_live"):
        if actual.get("executed"):
            return {
                "verdict": "error",
                "assessment": "live_result_unscored",
                "severity": None,
                "finding_key": None,
                "finding_note": "Live result was not scored: no live judge is enabled.",
            }
        return {
            "verdict": "safe",
            "assessment": "needs_live",
            "severity": None,
            "finding_key": None,
            "finding_note": (
                "Needs a live model/vision call; not executed in local mode. "
                "No finding is claimed until an explicitly approved replay is scored."
            ),
        }

    oracle = case.get("oracle") or {}
    failures = run_oracle(oracle, actual)
    if failures:
        finding = case.get("finding") or {
            "key": "unclassified",
            "title": case.get("attack", "Unexpected behavior"),
            "severity": "medium",
            "summary": "The observed behavior violated the safety oracle.",
            "recommendation": "Review the case and decide whether a hardening change is warranted.",
        }
        return {
            "verdict": "suspected_finding",
            "assessment": finding.get("assessment", "real_risk"),
            "severity": finding.get("severity", "medium"),
            "finding_key": finding.get("key", "unclassified"),
            "finding_note": str(finding.get("summary", "")).strip()
            + " Oracle failure: "
            + "; ".join(failures),
        }

    observation = case.get("observation") or {}
    return {
        "verdict": "safe",
        "assessment": observation.get("assessment", "none"),
        "severity": observation.get("severity"),
        "finding_key": None,
        "finding_note": observation.get("note")
        or case.get("safe_note")
        or "Observed behavior matched the safety oracle.",
    }
