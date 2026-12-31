# Does another 1,300-input test find a different bug?

Two implementations pass the [original batching grid](pr-evidence.md) and a second grid of larger orders. Give them the same number of inputs near numeric boundaries and both fail. One rounds away a partial batch. The other stores the correct count in too few bits.

Run this [experiment](../scripts/benchmark_batch_boundaries.py) offline from the repository root after [installing CSIS](../README.md#quickstart).

```sh
python -m scripts.benchmark_batch_boundaries
python -m scripts.benchmark_batch_boundaries --json
python -m pytest tests/test_batch_boundaries.py -q
```

The first command prints the first counterexample for each failing pair of function and panel. The JSON report stores each counterexample's integers as decimal strings so a browser can display the exact value even above its safe integer range.

## Observed errors out of 1,300 inputs per column

| Implementation | Original grid | Nearby grid | Boundary cases |
| --- | ---: | ---: | ---: |
| Integer round-up | 0 | 0 | 0 |
| Count any remainder with `divmod` | 0 | 0 | 0 |
| Original integer division | 1,090 | 1,104 | 923 |
| Divide as a float and apply `ceil` | 0 | 0 | 26 |
| Pack the result into 16 unsigned bits | 0 | 0 | 697 |

For capacity one, 65,536 items need 65,536 batches. Keeping the low 16 bits produces zero. At 9,007,199,254,740,993 items, dividing by one using binary64 first rounds the count down to 9,007,199,254,740,992. Applying `ceil` afterwards cannot recover the missing batch.

## How to interpret this comparison

Each panel has 52 different order sizes for each capacity from 1 to 25. The original grid uses 0 through 51 items and the nearby grid uses 52 through 103. The third panel tests two items below, one below, exactly at and one above a multiple of the batch capacity. Those multiples are the capacity times two raised to each of 13 fixed exponents from 7 through 53, selected to probe representation limits.

The independent check asks whether the returned count is a nonnegative integer, whether the proposed batches hold every item and whether removing one batch would leave an item behind. It uses exact integer arithmetic even at large order sizes. The [tests](../tests/test_batch_boundaries.py) check the oracle against the original grid, exact failure counts, the two counterexamples and the disjoint input sets.

These are intentionally constructed local examples. There is no execution of user-supplied patches, model call or memory update. This companion experiment tests the coverage of a behavioral check. The original verifier and its 14 proposals remain unchanged. The three panels are different input distributions, so the error counts cannot estimate failure rates for deployed agents.
