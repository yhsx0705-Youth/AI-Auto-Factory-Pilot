# AI-Auto-Factory-Pilot

**Lightweight Python multi-agent orchestration pilot: persistent state machine, path-prefix mutex isolation, 3-fail circuit breaker, bounded handoff memory, and automated verifier gates.**

Built with **pure Python 3.12 standard library** (zero third-party runtime dependencies for core orchestration and tests).

## Why This Exists

Giving AI coding agents more tools often makes long tasks *less* reliable: overlapping file edits, silent context drift, hallucinated numeric bounds, and unverified outputs. This pilot demonstrates a minimal, auditable guardrail architecture:

1. **Contract & Persistent State (`.ai_run/02_STATE.json`)** — Deterministic batch scheduling (`select_runnable_batches`) with explicit dependencies and resumability after interruptions.
2. **File Ownership Mutex** — Prevents parallel workers from claiming overlapping `owned_paths` prefixes.
3. **3-Fail Circuit Breaker** — Stops runaway retry loops automatically after repeated failures.
4. **Bounded Cross-Batch Memory (`.ai_run/03_HANDOFF.md`)** — Enforces a strict 40-line handoff compliance check so downstream workers inherit only crisp pitfalls and verified facts.
5. **Strict Input / Boundary Validation (`src/storyboard.py`)** — Validates 9:16 storyboard JSON schemas, layout safe zones, 15-character subtitle limits, and rejects `NaN`/`Inf` numeric values via `math.isfinite`.
6. **Independent Verifier Gate** — Zero-context verification caught two real bugs during the pilot (a 16-char subtitle exceeding the 15-char cap and missing `math.isfinite` guard letting `NaN` bypass safe-zone checks), which are now locked in as permanent regression tests.

## Demo Output

A 20-second vertical demo rendered from the validated storyboard spec is included at [`demo/output_20s_agent_boundaries.mp4`](demo/output_20s_agent_boundaries.mp4).

## Quick Start

```bash
# Run CLI summary against sample storyboard + .ai_run state
python cli_demo.py

# Run all 15 unit tests (standard library unittest)
python -m unittest discover -s tests -v
```

## Repository Structure

```text
├── src/
│   ├── state_runner.py      # State loading, path mutex, runnable batch selector, handoff validator
│   └── storyboard.py        # Storyboard schema compiler, safe-zone & NaN/Inf checks
├── tests/
│   ├── test_state_runner.py # 8 tests: mutex conflicts, circuit breaker, handoff limit
│   └── test_storyboard.py   # 7 tests: valid compilation, NaN/Inf & subtitle boundary guards
├── samples/
│   └── demo_storyboard.json # Sample 5-scene 9:16 storyboard spec
├── .ai_run/                 # Sample persisted state & bounded handoff card
├── demo/                    # Rendered 20s MP4 output sample
└── cli_demo.py              # Zero-dependency inspection CLI
```

## Verification Snapshot

- `test_state_runner.py`: **8 / 8 PASS** (mutex overlap rejection, concurrent conflict check, 3-fail breaker, 40-line handoff check)
- `test_storyboard.py`: **7 / 7 PASS** (582 frames / 5 scenes, safe-zone enforcement, subtitle length & `NaN`/`Inf` negative cases)
- `python cli_demo.py`: **Exit code 0**

## License

MIT © 2026 Youth (`yhsx0705-Youth`)
