# CSIS: Continuous Self-Improving System

[![CI](https://github.com/jim4226/CSIS/actions/workflows/ci.yml/badge.svg)](https://github.com/jim4226/CSIS/actions/workflows/ci.yml)

**When should a software agent be allowed to change shared memory?** CSIS is a Python prototype
that keeps proposed changes separate. A verifier checks the evidence, a critic challenges the
proposal, and an auditor checks that the original memory is still current before promotion.

[Replay the five proposals in your browser](https://jim4226.github.io/jim4226/csis/)

**Offline demo.** The [script](scripts/demo_pr_scenario.py) supplies five mock pull requests,
including test outcomes, performance data and critic replies. Expect one promotion and four rollbacks.
This checks decision logic. It cannot establish model accuracy, autonomous learning or production safety.

**Can a passing test hide a bug?** Five functions agree that 20 items fit in two batches of ten.
One still assigns a batch to an empty order. In a [14-case comparison](docs/pr-evidence.md),
the default verifier accepted seven cases that should fail. Checking the evidence caught four.
Running the functions on 1,300 inputs caught the other three.

**Does the choice of inputs matter?** In a [follow-up experiment](docs/batch-boundaries.md),
a floating-point implementation and a 16-bit counter each passed two grids of 1,300
small examples. The same budget spent near numeric boundaries exposed 26 errors in
the first and 697 in the second.

**Evidence.** The [nine-cycle review log](CYCLES.md#the-numbers) reports 99 findings, 96 marked closed
and **3 deferred** (E8, H2, H11). The “Open” column excludes deferred items and shows zero.
Cycles 3 and 4 refer to the same review, so the number of distinct findings is uncertain.

**Contributions.** Jaron Mohammed contributed the [architecture proposal](brain/snapshots/00-initial.md)
and [validation of memory updates and evaluation inputs](https://github.com/jim4226/CSIS/pull/136).
Claude [co-authored the prototype](https://github.com/jim4226/CSIS/commit/2db801a0f66646a5bf9b7bb989321b31b7df8597).
AI agents conducted the internal reviews.

[Simulated dashboard](https://jim4226.github.io/CSIS/dashboard-demo.html) · [Architecture](https://jim4226.github.io/CSIS/architecture.html) · [Tests](#tests) · [Limitations](#status) · [Citation and license](#citation-and-license)

## Quickstart

Use Python 3.10+ and Git. Installation downloads [Pydantic and pytest](pyproject.toml).
The demo and tests need no API key or external dataset. Use Bash or Zsh for the commands below.

```bash
git clone -b feat/batch-boundary-audit https://github.com/jim4226/CSIS.git
cd CSIS
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -e ".[dev]"
python scripts/demo_pr_scenario.py --report-dir demo-report
python -m pytest tests/ -q
```

In PowerShell, create the environment with `py -m venv .venv` and activate it with
`.\.venv\Scripts\Activate.ps1`. Look for `all expectations met: True` in the demo output.

Open `demo-report/decisions.html` offline, then expand any proposal to inspect its graders,
critic objections and event numbers. [See the JSON from a clean run](docs/pr-decisions.json).
The command exits with a failure if it promotes the wrong proposal, rolls one back for the
wrong reason or stores the wrong entries. One accepted patch out of five can still be wrong.

Use a new folder each time. `--report-dir` keeps the event log, budget and memory in that
folder and refuses to reuse an existing directory. Only the decision summary is needed to
compare runs. The [regression tests](tests/test_pr_report.py) replay the example and swap the
identities of accepted and rejected patches to check that the verdict changes.

<details>
<summary>Expected decisions for each mock pull request</summary>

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

</details>

Without `--report-dir`, the demo writes local state under `event_log/`, `memory_store/` and `brain/`. To replay from a
clean demo state, `python scripts/demo_pr_scenario.py --clean` deletes the demo event log and
demo memory before running again.

### Compare three ways to verify a claim

```bash
python -m scripts.benchmark_pr_evidence
python -m scripts.benchmark_pr_evidence --json
```

The [comparison](scripts/benchmark_pr_evidence.py) uses the same candidates and scripted critic
for every policy. It runs only the five built-in functions, writes no memory and accepts no
external code. The [stricter evidence checks](csis/verification/pr_evidence.py) are opt-in.
See [individual errors, assumptions and sources](docs/pr-evidence.md).

### More things to run

```bash
# One scripted iteration. Expect a promotion.
python -m csis.loop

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

[CI for commit `b076beb`](https://github.com/jim4226/CSIS/actions/runs/49142251941)
reported **286 passed on Ubuntu** and **282 passed, 4 skipped on Windows** with Python 3.14.
The [workflow](.github/workflows/ci.yml) also tests Python 3.10 on both platforms.

The [regression tests](tests/) cover many findings. Some share a fix, and some closures record
documentation changes. The [cycle 9 table](brain/snapshots/11-cycle9-shipped.md) identifies
which findings have individual tests.

## How it works

![The 8-layer CSIS stack, L0 substrate at the bottom to L7 safety envelope at the top, with L4 verification highlighted and L6 meta-improvement dimmed as a Phase-1 deferral](docs/diagrams/stack_labeled.png)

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

Phase 0 runs end to end with scripted replies. The optional Anthropic backend can supply model
responses. Demonstrating improvement over time would require an independent evaluation.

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

## Citation and license

If you use CSIS, cite *CSIS (Continuous Self-Improving System)*, the CSIS contributors,
[software repository](https://github.com/jim4226/CSIS), and the exact commit from
`git rev-parse HEAD`. Include the backend and scenarios used.

[MIT license](LICENSE) · [GitHub issues](https://github.com/jim4226/CSIS/issues)
