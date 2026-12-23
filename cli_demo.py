from __future__ import annotations

import sys
from collections import Counter
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from src.state_runner import (
    check_handoff_compliance,
    load_state,
    select_runnable_batches,
)
from src.storyboard import compile_storyboard


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    storyboard_path = ROOT_DIR / "samples" / "demo_storyboard.json"
    state_path = ROOT_DIR / ".ai_run" / "02_STATE.json"
    handoff_path = ROOT_DIR / ".ai_run" / "03_HANDOFF.md"

    compiled = compile_storyboard(storyboard_path)
    state = load_state(state_path)
    runnable = select_runnable_batches(state)
    handoff_ok, handoff_lines = check_handoff_compliance(handoff_path)

    print("=== Storyboard Summary ===")
    print(f"Title             : {compiled['title']}")
    print(f"Valid             : {compiled['valid']}")
    print(f"Safe Zone OK      : {compiled['safe_zone_ok']}")
    print(f"Total Frames      : {compiled['total_frames']}")
    print(f"Total Duration (s): {compiled['total_duration_sec']:.3f}")
    if compiled["errors"]:
        print("Errors            :")
        for err in compiled["errors"]:
            print(f"  - {err}")
    print("Scenes            :")
    for scene in compiled["timeline"]:
        print(
            f"  - {scene['id']} ({scene['template']}): "
            f"frames {scene['start_frame']}..{scene['end_frame']} "
            f"({scene['frames']}f, {scene['start_sec']:.3f}s..{scene['end_sec']:.3f}s)"
        )

    batches = state.get("batches", [])
    status_counts = Counter(b.get("status", "unknown") for b in batches)
    counts_summary = ", ".join(
        f"{status}={count}" for status, count in sorted(status_counts.items())
    )
    runnable_ids = [b["id"] for b in runnable]

    print("\n=== State Summary (.ai_run/02_STATE.json) ===")
    print(f"Project Status    : {state.get('status', 'unknown')}")
    print(f"Batch Counts      : {counts_summary or 'none'} (total={len(batches)})")
    print(f"Next Runnable     : {', '.join(runnable_ids) if runnable_ids else 'none'}")

    print("\n=== Handoff Compliance (.ai_run/03_HANDOFF.md) ===")
    status_label = "PASS" if handoff_ok else "FAIL"
    print(f"Compliance        : {status_label} ({handoff_lines} / 40 lines)")

    if not compiled["valid"] or not handoff_ok:
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
