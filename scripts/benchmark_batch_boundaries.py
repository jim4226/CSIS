"""Can an implementation pass 1,300 examples but fail at a numeric boundary?

Offline experiment with fixed, local functions. No arbitrary patches run here.
"""

from __future__ import annotations

import argparse
import json
import math

if not __package__:
    # Match the project root used by python -m scripts.benchmark_batch_boundaries.
    import sys
    from pathlib import Path

    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.benchmark_pr_evidence import alternate, original, round_up


def float_ceil(items, capacity):
    """Rounding after binary64 division can lose a partial batch."""
    return math.ceil(items / capacity)


def packed_count(items, capacity):
    """Model a correct result truncated to an unsigned 16-bit counter."""
    return round_up(items, capacity) % (2**16)


# Include two exact implementations and the original as controls.
CANDIDATES = (round_up, alternate, original, float_ceil, packed_count)
BITS = (7, 8, 10, 12, 14, 15, 16, 17, 20, 24, 32, 48, 53)
EXPECTED_FAILURES = {
    "original_grid": {"original"},
    "nearby_grid": {"original"},
    "boundaries": {"original", "float_ceil", "packed_count"},
}


def inputs():
    """Three disjoint panels with identical evaluation budgets."""
    return {
        "original_grid": [(n, c) for n in range(52) for c in range(1, 26)],
        "nearby_grid": [(n, c) for n in range(52, 104) for c in range(1, 26)],
        "boundaries": [
            (c * (2**k) + offset, c)
            for k in BITS
            for c in range(1, 26)
            for offset in (-2, -1, 0, 1)
        ],
    }


def count_is_minimal(items, capacity, count):
    """Exactly enough space, while one fewer batch would be too small."""
    return type(count) is int and count >= 0 and (count - 1) * capacity < items <= count * capacity


def measure(fn, points):
    failures = 0
    first = None
    for items, capacity in points:
        actual = fn(items, capacity)
        if count_is_minimal(items, capacity, actual):
            continue
        failures += 1
        if first is None:
            # Preserve the counterexample exactly in JSON viewers using binary64.
            first = {"items": str(items), "capacity": str(capacity), "actual": str(actual),
                     "expected": str(-(-items // capacity))}
    return {"trials": len(points), "failures": failures, "first_error": first}


def benchmark():
    panels = inputs()
    results = {
        label: {fn.__name__: measure(fn, points) for fn in CANDIDATES}
        for label, points in panels.items()
    }
    found = {
        label: {fn for fn, row in rows.items() if row["failures"]}
        for label, rows in results.items()
    }
    expected_names = {"original", "round_up", "alternate", "float_ceil", "packed_count"}
    complete = (len(CANDIDATES) == len(expected_names)
                and all(set(rows) == expected_names for rows in results.values())
                and all(len(points) == 1300 for points in panels.values())
                and len({point for points in panels.values() for point in points}) == 3900)
    return {"schema": 1, "panels": results, "passed": complete and found == EXPECTED_FAILURES}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--json", action="store_true", help="Print exact counterexamples as strings")
    args = parser.parse_args(argv)
    report = benchmark()
    if args.json:
        print(json.dumps(report, indent=2, allow_nan=False))
    else:
        for label, rows in report["panels"].items():
            print(label)
            for name, row in rows.items():
                error = row["first_error"]
                example = ("  items={items}, capacity={capacity} -> {actual}, expected {expected}"
                           .format(**error) if error else "")
                print(f"  {name:<14} {row['failures']:4d} failures / {row['trials']}{example}")
        print(f"All expected findings reproduced: {report['passed']}")
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
