from __future__ import annotations

import json
import posixpath
from pathlib import Path
from typing import Any


def load_state(path: str | Path) -> dict[str, Any]:
    """Load state JSON from disk."""
    return json.loads(Path(path).read_text(encoding="utf-8"))


def save_state(path: str | Path, state: dict[str, Any]) -> None:
    """Persist state JSON to disk with UTF-8 encoding."""
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(
        json.dumps(state, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )


def _normalize_path(raw: str) -> str:
    """Normalize slashes and trailing separators for prefix comparison."""
    cleaned = raw.replace("\\", "/").strip()
    if not cleaned:
        return ""
    normalized = posixpath.normpath(cleaned)
    if normalized == "/":
        return "/"
    return normalized.rstrip("/")


def _single_path_conflicts(path_a: str, path_b: str) -> bool:
    if not path_a or not path_b:
        return False
    if path_a == path_b:
        return True
    if path_a == "/" and path_b.startswith("/"):
        return True
    if path_b == "/" and path_a.startswith("/"):
        return True
    if path_a == "." and not path_b.startswith("/"):
        return True
    if path_b == "." and not path_a.startswith("/"):
        return True
    return path_a.startswith(path_b + "/") or path_b.startswith(path_a + "/")


def paths_conflict(paths_a: list[str], paths_b: list[str]) -> bool:
    """Return True if any path in paths_a equals or prefixes any path in paths_b."""
    norm_a = [_normalize_path(p) for p in paths_a]
    norm_b = [_normalize_path(p) for p in paths_b]
    for a in norm_a:
        for b in norm_b:
            if _single_path_conflicts(a, b):
                return True
    return False


def select_runnable_batches(state: dict[str, Any]) -> list[dict[str, Any]]:
    """Select pending batches with satisfied dependencies and disjoint owned_paths."""
    batches: list[dict[str, Any]] = state.get("batches", [])
    status_by_id = {b["id"]: b.get("status") for b in batches}

    occupied_paths: list[str] = []
    for batch in batches:
        if batch.get("status") == "running":
            occupied_paths.extend(batch.get("owned_paths", []))

    selected: list[dict[str, Any]] = []
    for batch in batches:
        if batch.get("status") != "pending":
            continue
        deps = batch.get("depends_on", [])
        if not all(status_by_id.get(dep_id) == "passed" for dep_id in deps):
            continue
        candidate_paths = batch.get("owned_paths", [])
        if paths_conflict(candidate_paths, occupied_paths):
            continue
        selected.append(batch)
        occupied_paths.extend(candidate_paths)

    return selected


def record_attempt_result(
    state: dict[str, Any],
    batch_id: str,
    passed: bool,
    evidence: list[str] | None = None,
    error: str | None = None,
) -> dict[str, Any]:
    """Record a batch attempt result, apply circuit breaker, and update top-level status."""
    batches: list[dict[str, Any]] = state.get("batches", [])
    target = next((b for b in batches if b.get("id") == batch_id), None)
    if target is None:
        raise KeyError(f"Batch not found: {batch_id}")

    max_attempts = int(state.get("max_attempts_per_batch", 3))
    target["attempts"] = int(target.get("attempts", 0)) + 1

    if passed:
        target["status"] = "passed"
        if evidence:
            target.setdefault("evidence", []).extend(evidence)
        target["last_error"] = None
    else:
        target["last_error"] = error
        if target["attempts"] >= max_attempts:
            target["status"] = "blocked"
        else:
            target["status"] = "pending"

    statuses = [b.get("status") for b in batches]
    if all(s == "passed" for s in statuses):
        state["status"] = "completed"
    elif (
        any(s == "blocked" for s in statuses)
        and not any(s == "running" for s in statuses)
        and not select_runnable_batches(state)
    ):
        state["status"] = "blocked"
    else:
        state["status"] = "running"

    return state


def check_handoff_compliance(
    handoff_path: str | Path,
    max_lines: int = 40,
) -> tuple[bool, int]:
    """Check whether a handoff markdown file stays within max_lines."""
    content = Path(handoff_path).read_text(encoding="utf-8")
    line_count = len(content.splitlines())
    return (line_count <= max_lines, line_count)
