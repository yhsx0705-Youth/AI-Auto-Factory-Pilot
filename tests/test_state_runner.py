from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from src.state_runner import (
    check_handoff_compliance,
    load_state,
    paths_conflict,
    record_attempt_result,
    save_state,
    select_runnable_batches,
)


def _make_batch(
    batch_id: str,
    status: str = "pending",
    depends_on: list[str] | None = None,
    owned_paths: list[str] | None = None,
    attempts: int = 0,
) -> dict:
    return {
        "id": batch_id,
        "status": status,
        "depends_on": list(depends_on or []),
        "owned_paths": list(owned_paths or []),
        "attempts": attempts,
        "evidence": [],
        "last_error": None,
    }


class TestStateRunner(unittest.TestCase):
    def test_load_and_save_state_roundtrip(self) -> None:
        state = {
            "status": "running",
            "max_attempts_per_batch": 3,
            "batches": [_make_batch("B1", owned_paths=["src/a.py"])],
        }
        with tempfile.TemporaryDirectory() as tmp:
            state_path = Path(tmp) / "nested" / "state.json"
            save_state(state_path, state)
            loaded = load_state(state_path)
            self.assertEqual(loaded, state)

    def test_paths_conflict_normalization_and_prefix(self) -> None:
        self.assertTrue(paths_conflict(["src\\a.py"], ["src/a.py"]))
        self.assertTrue(paths_conflict(["src/pkg/"], ["src\\pkg\\mod.py"]))
        self.assertTrue(paths_conflict(["src/pkg/mod.py"], ["src/pkg"]))
        self.assertFalse(paths_conflict(["src/pkg"], ["src/pkg2/mod.py"]))
        self.assertFalse(paths_conflict(["src/a.py"], ["src/b.py"]))

    def test_parallel_selection_disjoint_and_deps_met(self) -> None:
        state = {
            "status": "running",
            "batches": [
                _make_batch("B1", status="passed", owned_paths=["src/core.py"]),
                _make_batch(
                    "B2",
                    status="pending",
                    depends_on=["B1"],
                    owned_paths=["src/a.py"],
                ),
                _make_batch(
                    "B3",
                    status="pending",
                    depends_on=["B1"],
                    owned_paths=["src/b.py"],
                ),
                _make_batch(
                    "B4",
                    status="pending",
                    depends_on=["B2"],
                    owned_paths=["src/c.py"],
                ),
            ],
        }
        selected = select_runnable_batches(state)
        self.assertEqual([b["id"] for b in selected], ["B2", "B3"])

    def test_conflict_blocking_prefix_and_running_batch(self) -> None:
        state = {
            "status": "running",
            "batches": [
                _make_batch(
                    "B_RUN",
                    status="running",
                    owned_paths=["src\\shared\\"],
                ),
                _make_batch(
                    "B_CONFLICT_RUNNING",
                    status="pending",
                    owned_paths=["src/shared/utils.py"],
                ),
                _make_batch(
                    "B_FIRST",
                    status="pending",
                    owned_paths=["src/feature/"],
                ),
                _make_batch(
                    "B_CONFLICT_SELECTED",
                    status="pending",
                    owned_paths=["src/feature/handler.py"],
                ),
                _make_batch(
                    "B_DISJOINT",
                    status="pending",
                    owned_paths=["src/feature2/handler.py"],
                ),
            ],
        }
        selected = select_runnable_batches(state)
        self.assertEqual([b["id"] for b in selected], ["B_FIRST", "B_DISJOINT"])

    def test_circuit_breaker_transitions_on_1st_2nd_3rd_failure(self) -> None:
        state = {
            "status": "running",
            "max_attempts_per_batch": 3,
            "batches": [
                _make_batch("B1", status="running", owned_paths=["src/a.py"]),
                _make_batch(
                    "B2",
                    status="pending",
                    depends_on=["B1"],
                    owned_paths=["src/b.py"],
                ),
            ],
        }

        record_attempt_result(state, "B1", passed=False, error="fail 1")
        b1 = state["batches"][0]
        self.assertEqual(b1["attempts"], 1)
        self.assertEqual(b1["status"], "pending")
        self.assertEqual(b1["last_error"], "fail 1")
        self.assertEqual(state["status"], "running")

        record_attempt_result(state, "B1", passed=False, error="fail 2")
        self.assertEqual(b1["attempts"], 2)
        self.assertEqual(b1["status"], "pending")
        self.assertEqual(b1["last_error"], "fail 2")
        self.assertEqual(state["status"], "running")

        record_attempt_result(state, "B1", passed=False, error="fail 3")
        self.assertEqual(b1["attempts"], 3)
        self.assertEqual(b1["status"], "blocked")
        self.assertEqual(b1["last_error"], "fail 3")
        self.assertEqual(state["status"], "blocked")

    def test_completed_status_transition_and_evidence(self) -> None:
        state = {
            "status": "running",
            "max_attempts_per_batch": 3,
            "batches": [
                _make_batch("B1", status="running", owned_paths=["src/a.py"]),
                _make_batch(
                    "B2",
                    status="pending",
                    depends_on=["B1"],
                    owned_paths=["src/b.py"],
                ),
            ],
        }

        record_attempt_result(state, "B1", passed=False, error="transient")
        record_attempt_result(
            state, "B1", passed=True, evidence=["unittest ok"]
        )
        b1 = state["batches"][0]
        self.assertEqual(b1["attempts"], 2)
        self.assertEqual(b1["status"], "passed")
        self.assertIsNone(b1["last_error"])
        self.assertEqual(b1["evidence"], ["unittest ok"])
        self.assertEqual(state["status"], "running")

        record_attempt_result(
            state, "B2", passed=True, evidence=["b2 verified"]
        )
        self.assertEqual(state["batches"][1]["status"], "passed")
        self.assertEqual(state["status"], "completed")

    def test_record_attempt_unknown_batch_raises(self) -> None:
        state = {"status": "running", "batches": []}
        with self.assertRaises(KeyError):
            record_attempt_result(state, "MISSING", passed=True)

    def test_check_handoff_compliance_pass_and_fail(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            ok_path = Path(tmp) / "handoff_ok.md"
            ok_path.write_text(
                "\n".join(f"line {i}" for i in range(1, 41)) + "\n",
                encoding="utf-8",
            )
            self.assertEqual(check_handoff_compliance(ok_path), (True, 40))

            too_long_path = Path(tmp) / "handoff_long.md"
            too_long_path.write_text(
                "\n".join(f"line {i}" for i in range(1, 42)) + "\n",
                encoding="utf-8",
            )
            self.assertEqual(
                check_handoff_compliance(too_long_path), (False, 41)
            )


if __name__ == "__main__":
    unittest.main()
