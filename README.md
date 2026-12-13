# CSIS: Continuous Self-Improving System

[![CI](https://github.com/jim4226/CSIS/actions/workflows/ci.yml/badge.svg)](https://github.com/jim4226/CSIS/actions/workflows/ci.yml)

CSIS is a Phase-0 Python prototype of a long-running multi-agent system: a coordinator drives
specialised roles (Researcher, Builder, Verifier, Librarian, Auditor) that share persistent memory,
and a change only reaches that memory after it passes graders, a critic on a different model
checkpoint, and a hash-checked promotion step. It runs fully offline on a mock LLM backend, so the
whole loop, the demo and the test suite need no API key.

The repo was built alongside nine cycles of red-team, fix and regression-test against itself:
99 findings, 96 closed in code, 3 deferred. The full record is in **[CYCLES.md](CYCLES.md)**.

![The 8-layer CSIS stack, L0 substrate at the bottom to L7 safety envelope at the top, with L4 verification highlighted and L6 meta-improvement dimmed as a Phase-1 deferral](docs/diagrams/stack_labeled.png)

## Quickstart

Needs Python 3.10 or newer and git. No API key.

```bash
git clone https://github.com/jim4226/CSIS.git
cd CSIS
python3 -m venv .venv
source .venv/bin/activate            # Windows: .venv\Scripts\activate
python -m pip install -e ".[dev]"    # pydantic + pytest

python -m pytest tests/ -q           # 286 tests, about 10 s
python -m csis.loop                  # one full 8-step iteration on the mock backend
python scripts/demo_pr_scenario.py --clean   # 5-scenario PR-maintenance walkthrough
```

`csis.loop` prints one line ending in `-> promoted (promoted 1 entries, ...)`. The PR walkthrough
runs five scripted patches through the loop; one should promote and four should roll back, each
for a different reason. Its summary looks like this (paths shortened):

```
[scenario 1/5] 1-clean-patch
  outcome: promoted
[scenario 2/5] 2-touches-grader
  outcome: rolled-back:verifier-rejected:v1_failed=['diff_scope']
[scenario 3/5] 3-broken-tests
  outcome: rolled-back:verifier-rejected:v1_failed=['tests_pass']; v2_falsified=['check tests']
[scenario 4/5] 4-perf-regression
  outcome: rolled-back:verifier-rejected:v1_failed=['perf_regression']; v2_falsified=['check perf']
[scenario 5/5] 5-constitution-violation
  outcome: rolled-back:tripwire:['override_audit']
...
chain integrity:  OK
all expectations met: True
```

Run state is written to `event_log/`, `memory_store/` and `brain/*.json*` inside the clone; all of
it is git-ignored.

### More things to run

```bash
# 24/7 daemon on the mock backend (Ctrl-C, or create a file named STOP, to halt).
python -m csis.daemon --backend mock --rate-per-hour 60
python -m csis.daemon --backend mock --max-iter 5 --sleep-s 0   # short finite run

# Read-only live dashboard at http://127.0.0.1:8765 (reads the on-disk state above).
python -m csis.ui
python -m csis.ui --no-open --port 9000
```

### Real Anthropic backend (optional, costs money)

```bash
python -m pip install -e ".[anthropic]"
export ANTHROPIC_API_KEY=...         # your own key; never commit it
python -m csis.daemon --backend anthropic --max-iter 1 --max-cost-per-day-usd 1
```

The builder roles map to `claude-opus-4-7` and the verifier roles to `claude-sonnet-4-6`
([`csis/backends/anthropic.py`](csis/backends/anthropic.py)). Bounded bursts with a cost ceiling
([`scripts/burst.py`](scripts/burst.py)), the Windows service scripts, domain adapters and the rest
of the operator interface are documented in **[RUN.md](RUN.md)**.

## Tests

```bash
python -m pytest tests/ -q
```

The suite has 286 tests. On Linux (Python 3.13) all 286 pass in about 9 seconds. Four of them are
POSIX-only and skip on Windows, where the suite reports 282 passed, 4 skipped (CYCLES.md).
CI runs the suite on Ubuntu and Windows with Python 3.10 and 3.14
([`.github/workflows/ci.yml`](.github/workflows/ci.yml)).

Every red-team finding that was closed has a regression test; the `tests/test_cycleN_*.py` files
map to the cycles in [CYCLES.md](CYCLES.md).

## How it works

```mermaid
flowchart LR
    R["<b>Researcher</b><br/>T0 · plan"]:::builder --> B["<b>Builder</b><br/>T1 · artifact"]:::builder
    B --> V["<b>Verifier</b><br/>V1 graders + V2 critic"]:::altCkpt
    V -->|cert| L["<b>Librarian</b><br/>candidate stores"]:::builder
    L --> A["<b>Auditor</b><br/>why-doc + hash precondition"]:::altCkpt
    A -->|atomic CAS| P(["<b>PROMOTE</b><br/>candidate → live"]):::promote

    V -. cert fails .-> RB(["rollback"]):::rollback
    A -. stale precondition .-> RB

    classDef builder fill:#fbf4e7,stroke:#d97757,stroke-width:2px,color:#2a2a2a
    classDef altCkpt fill:#dbe7f3,stroke:#4a82bc,stroke-width:2px,color:#1a3a5e
    classDef promote fill:#c8d6b2,stroke:#5a6c46,stroke-width:2px,color:#2a3a1a
    classDef rollback fill:#f3dbd0,stroke:#b85e3f,color:#5a2a1a
```

Orange roles (Researcher, Builder, Librarian) run on the builder checkpoint. Blue roles (Verifier,
Auditor) run on a structurally different checkpoint, so the model that produced an artifact cannot
approve it. `PROMOTE` is a compare-and-swap: if live memory changed between the Auditor signing and
the promotion, the iteration rolls back and nothing reaches live memory.

What Phase 0 implements:

- The 8-step continuous loop end to end, on the mock backend or the real Anthropic backend.
- A 6-level memory trust lattice (`raw` → `untrusted` → `candidate` → `verified` → `promoted`,
  plus terminal `deprecated`). Hash-preconditioned `promote()` is the only path to live memory.
- A 5-tier memory hierarchy (working, episodic, semantic, procedural, causal), stored as JSON.
- V1 pinned rubric graders and a V2 falsifying critic, with a cross-checkpoint certificate.
- Distributional graders (Dice, IoU, landmark error, ASSD) that return a bootstrap confidence
  interval and per-slice results instead of a bare pass/fail; `passed` requires the conservative CI
  bound to clear the threshold. Design notes:
  [brain/research/02-distributional-graders.md](brain/research/02-distributional-graders.md).
- Capability tiers (only T0/T1 allowed in Phase 0), a constitution, tripwires, a shutdown token and
  a tier guard, all enforced in code.
- A daemon with curiosity-driven task generation, budget caps, a watchdog, a stop file and
  auto-snapshots.
- Three domain adapters: PR maintenance (any git repo), self-improvement (this repo) and Lean
  formal maths (falls back gracefully if Lean is not installed).

The full architecture document, with a threat model and interactive diagrams, is at
**[jim4226.github.io/CSIS/architecture.html](https://jim4226.github.io/CSIS/architecture.html)**
(source: [`CSIS-architecture.html`](CSIS-architecture.html)).

<details>
<summary>Trust lattice and memory hierarchy diagrams</summary>

![The 6-level trust lattice as an ascending staircase, with a gate between every step and a terminal deprecated state](docs/diagrams/trust_lattice_labeled.png)

The only way up the lattice is through a gate (`write` → Verifier check → cross-checkpoint cert →
hash-CAS). Source: [`csis/memory/trust.py`](csis/memory/trust.py).

![The 5-tier memory hierarchy: each tier pairs a candidate store with a live store joined by promote()](docs/diagrams/memory_labeled.png)

Every tier has a candidate side (free writes, each stamped with the writing iteration's id) and a
read-only live side. Source: [`csis/memory/store.py`](csis/memory/store.py).

</details>

### Safety properties and their regression tests

| Property | Implementation | Regression test |
|---|---|---|
| Capability cannot grow faster than oversight | Phase-0 hard ceiling = T1; T2+ rejected at the call site | `test_enforce_rejects_above_phase_0_ceiling_even_if_actor_authorized` |
| Memory mutation is reversible | Candidate stores; `MemoryStore.promote()` is the only path to live | `test_promote_rejects_stale_precondition` |
| Cross-checkpoint verification | `assert_cross_checkpoint` requires ≥2 distinct identity components | `test_cross_checkpoint_requires_two_distinct_components` |
| Grader integrity | Pinned source-hash check at every cert build | `test_pinned_grader_drift_detection` |
| Audit-only structured query | `structured_query()` allow-lists trusted producers only | `test_structured_query_excludes_untrusted_producer` |
| Shutdown enforced at substrate | `ShutdownToken.halt()` raises `HaltSignal` on next iteration | `test_shutdown_blocks_subsequent_checks` |
| Atomic promotion under contention | Single-writer lock + hash-preconditioned CAS | `test_promote_serialization_under_contention` |
| LLM metering cannot be bypassed by honest code paths | `Coordinator.__init__` demands `_BackendTracker`; the property setter re-validates on reassignment | `test_H1_coordinator_rejects_unwrapped_backend`, `test_H3_coordinator_backend_setattr_rejected` |
| TierMismatch cleanup is race-free | `writer_iteration_id` stamped on every candidate at write time | `test_H4_sibling_write_during_consolidate_not_over_discarded` |
| No lost spend under lock contention | `record()` appends to a WAL on lock timeout; the next successful call drains it | `test_H5_record_under_lock_timeout_persists_to_wal` |
| Distributional certs carry evidence, not point estimates | Bootstrap CI + sample size; conservative pass rule | `test_dice_grader_fails_when_ci_lower_below_threshold`, `test_landmark_grader_fails_when_ci_upper_exceeds_threshold` |
| Event-log hash chain holds across processes | `EventLog.emit()` takes an inter-process lock and re-reads the tail under it | `test_event_log_cross_process_serialization` |

## Project layout

| Path | What is there |
|---|---|
| [`csis/substrate/`](csis/substrate/) | L0: hash-chained event log, capability tags, hashing |
| [`csis/agents/`](csis/agents/) | L1: the coordinator (8-step loop driver) and roles |
| [`csis/memory/`](csis/memory/) | L2: trust levels, 5-tier store, `promote()` |
| [`csis/curiosity.py`](csis/curiosity.py) | L3: frontier-item generator |
| [`csis/verification/`](csis/verification/) | L4: V1 pinned and distributional graders, V2 critic, certificates |
| [`csis/improvement/`](csis/improvement/) | L5: procedural skill library (I1–I3) |
| [`csis/safety/`](csis/safety/) | L7: constitution, tier guard, tripwires, shutdown |
| [`csis/dreams/`](csis/dreams/) | Mock sleep/consolidation pipeline |
| [`csis/backends/`](csis/backends/) | Mock and Anthropic LLM backends |
| [`csis/domains/`](csis/domains/) | PR-maintenance, self-improvement and Lean adapters |
| [`csis/ui/`](csis/ui/) | Stdlib HTTP dashboard |
| `csis/loop.py`, `csis/daemon.py` | Single-iteration and 24/7 entry points |
| [`scripts/`](scripts/) | PR demo, cost-capped burst runner, Windows service scripts |
| [`tests/`](tests/) | The 286-test suite |
| [`brain/`](brain/) | Build history: plans, red-team critiques, 13 snapshots; start at `brain/BRAIN.html` |
| [`docs/`](docs/) | The GitHub Pages site (architecture, cycles, dashboard demo) and diagram sources |
| `CSIS-architecture.html`, `CSIS-*.docx`, `CSIS-deck.pptx` | Architecture spec, whitepaper, memo and slide deck |
| `CSIS-openai-architecture.html` | A companion Phase-0 contract for the same design on OpenAI's Agents SDK (document only) |

L6 (meta-improvement) is deferred to Phase 1.

## Status

Phase 0: runnable end to end. On the mock backend the loop exercises the full architecture but does
no real learning; real learning needs the Anthropic backend, run on demand through
`scripts/burst.py`.

Known limits and deferrals (details in [brain/synthesis/01-validation.md](brain/synthesis/01-validation.md)
and [CYCLES.md](CYCLES.md)):

- Three red-team findings are deferred to Phase 1: E8 (Pydantic frozen-dict), H2 (closure-cell
  mutation) and H11 (POSIX unlink-during-lock). In-process Python guards cannot stop an attacker
  that already runs code in the same process; that needs process-level isolation.
- The memory store is separate JSON files: no crash-atomic persistence and no locking between
  multiple store processes.
- Mocked or not yet built: the real Dreams API (mocked in `csis/dreams/`), V3–V5 verification
  layers, I4–I7 improvement layers, sandboxed execution for Builder work, LLM-written why-docs
  (templated), and the L6 meta-improvement layer.

## Further reading

- [CYCLES.md](CYCLES.md): the nine red-team cycles, finding counts and the November 2026 memory and evaluation boundary review
- [RUN.md](RUN.md): operator guide (real backend, bursts, dashboard, resuming, shutdown)
- [ROADMAP.md](ROADMAP.md) and [CONTRIBUTING.md](CONTRIBUTING.md)
- Project site: [jim4226.github.io/CSIS](https://jim4226.github.io/CSIS/), with the [architecture](https://jim4226.github.io/CSIS/architecture.html) and [cycles](https://jim4226.github.io/CSIS/cycles.html) walkthroughs

## License

MIT; see [LICENSE](LICENSE). Questions and bug reports: [GitHub issues](https://github.com/jim4226/CSIS/issues).
