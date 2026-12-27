# When a passing test misses a bug

An order has 20 items. Each batch holds ten. All five implementations return two.
Now try three items with a capacity of two. The partial fix returns one, leaving
an item behind. Another implementation gets that right but requests a batch
for an empty order.

Run the [offline comparison](../scripts/benchmark_pr_evidence.py) from the repository
root after [installing CSIS](../README.md#quickstart).

```bash
python -m scripts.benchmark_pr_evidence
python -m scripts.benchmark_pr_evidence --json
python -m pytest tests/test_pr_evidence.py -q
```

The command prints the decision for each case, including the first input that
exposes a bug. With `--json` it also reports each claim, validation error,
failed check and expected reason. The command exits 1 if replay misses a case, a decision or
a reason. The [tests](../tests/test_pr_evidence.py) check all three policies.

## What changed the decision?

Each policy receives the same 14 proposals and the same scripted critic replies.
Three should earn a certificate and eleven should fail under the stated rules.

| Policy | Incorrectly accepted out of 11 | Incorrectly rejected out of 3 |
| --- | ---: | ---: |
| Mock, the six existing checks | 7 | 0 |
| Strict, adding evidence validation | 3 | 0 |
| Replay, also testing the implementation | 0 | 0 |

The mock graders supply passing defaults for absent fields and treat a nonempty
string like `"false"` as true. Strict also caught a passing claim paired with
one failed test and an impossible negative timing ratio. All three policies
accepted both correct implementations and a case exactly at the coverage and
timing limits. All three rejected a coverage drop, a slowdown, two simultaneous
failures and a critic objection.

## What did the functions actually do?

Replay evaluates each candidate on every order size from 0 to 51 and every
capacity from 1 to 25. The reference counts where each batch starts using
`len(range(0, items, capacity))`. The original gets 1,090 inputs wrong and
210 right. We count a missed fix on the former and a regression on the latter.

| Implementation | Missed fixes out of 1,090 | Regressions out of 210 |
| --- | ---: | ---: |
| Original, discards the remainder | 1,090 | 0 |
| Partial fix for orders smaller than one batch | 790 | 0 |
| Always requires at least one batch | 0 | 25 |
| Round up by adding capacity minus one | 0 | 0 |
| Alternate, count a nonzero remainder with `divmod` | 0 | 0 |

## Opt in to evidence validation

Pass `registry=make_strict_pr_registry()` to `Coordinator` after importing the
factory from [csis.verification.pr_evidence](../csis/verification/pr_evidence.py).
The original demo keeps its existing defaults. The strict registry requires
a patch artifact with exactly these fields in `Artifact.extra`.

```json
{"tests_run": 1, "tests_failed": 0, "tests_pass": true, "lint_clean": true,
 "type_clean": true, "coverage_delta": 0.0, "perf_ratio": 1.0}
```

The counts must be integers with at least one test run. Failures must be
between zero and the total. `tests_pass` must match whether failures are zero.
All three flags must be booleans. Coverage change must be finite and between
−1 and 1. The timing ratio must be finite and positive. Existing policy
thresholds still require coverage change ≥ −0.005 and timing ratio ≤ 1.20.
The replay check lives only in the benchmark.

## Limits and sources

This is a deliberately constructed example of [verifier](../csis/agents/verifier.py)
decisions. A certificate is only one step toward a memory update. This comparison
never writes memory, applies a patch or runs text supplied by a user. The test
claims, timing, coverage and critic are scripted. Only the batch results are
measured. The fourteen cases reuse five functions, so the counts cannot estimate
failure rates for real pull requests.

[Wang, Pradel and Liu at ICSE 2026](https://doi.org/10.1145/3744916.3764576)
examined behavioral differences in patches that passed existing tests. Here
two different formulas can pass the same independent specification.
[Peng's Structured Comp-UT preprint](https://arxiv.org/abs/2612.20535)
studies regression checks alongside repairs. That distinction motivates the
two error columns above. The inputs and results here are local to CSIS.
