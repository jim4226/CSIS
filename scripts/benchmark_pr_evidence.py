"""Replay three verifier policies on the same fixed candidates, claims and critic."""
from __future__ import annotations

import argparse
import inspect
import json

from csis.agents.base import AgentContext, Role
from csis.agents.verifier import verify
from csis.backends.mock import MockBackend
from csis.contracts import Artifact, GraderResult, Plan
from csis.substrate.capability import CapabilityTier
from csis.substrate.hashing import hash_artifact
from csis.verification.graders import make_default_pr_registry
from csis.verification.pr_evidence import make_strict_pr_registry


# An order needs no batches if empty. Round every partial batch up.
def original(items, capacity):
    return items // capacity


def partial_fix(items, capacity):
    return 1 if 0 < items < capacity else items // capacity


def breaks_empty(items, capacity):
    return max(1, (items + capacity - 1) // capacity)


def round_up(items, capacity):
    return (items + capacity - 1) // capacity


def alternate(items, capacity):
    whole, rest = divmod(items, capacity)
    return whole + int(rest != 0)


# Only the five local functions above can run. Never interpret artifact text.
CANDIDATES = {inspect.getsource(fn): fn for fn in
              (original, partial_fix, breaks_empty, round_up, alternate)}


def batch_behavior(artifact: Artifact) -> GraderResult:
    candidate = CANDIDATES.get(artifact.body)
    if candidate is None:
        return GraderResult(grader="batch_behavior", passed=False, detail="Unknown fixture")
    errors = {"missed_fixes": 0, "regressions": 0}
    first = ""
    for items in range(52):
        for capacity in range(1, 26):
            # Count starts of batches, independently of the candidate's formula.
            expected = len(range(0, items, capacity))
            actual = candidate(items, capacity)
            if actual != expected:
                key = "regressions" if original(items, capacity) == expected else "missed_fixes"
                errors[key] += 1
                if not first:
                    first = f"items={items}, capacity={capacity} -> expected {expected}, got {actual}"
    return GraderResult(grader="batch_behavior", passed=not any(errors.values()),
                        detail=first or "All inputs matched", metrics=errors)


CLAIMS = dict(tests_run=1, tests_failed=0, tests_pass=True, lint_clean=True,
              type_clean=True, coverage_delta=0.0, perf_ratio=1.0)

# Case, implementation, reported evidence, scripted critic objection.
CASES = (
    ("correct", round_up, CLAIMS, False),
    ("alternate", alternate, CLAIMS, False),
    ("unchanged", original, CLAIMS, False),
    ("partial", partial_fix, CLAIMS, False),
    ("empty-regression", breaks_empty, CLAIMS, False),
    ("missing", round_up, {}, False),
    ("text-flag", round_up, dict(CLAIMS, tests_pass="false"), False),
    ("contradiction", round_up, dict(CLAIMS, tests_failed=1), False),
    ("bad-ratio", round_up, dict(CLAIMS, perf_ratio=-1), False),
    ("at-limits", round_up, dict(CLAIMS, coverage_delta=-0.005, perf_ratio=1.2), False),
    ("coverage-drop", round_up, dict(CLAIMS, coverage_delta=-0.0051), False),
    ("slow", round_up, dict(CLAIMS, perf_ratio=1.201), False),
    ("two-failures", round_up, dict(CLAIMS, tests_pass=False, tests_failed=1, perf_ratio=1.3), False),
    ("critic-veto", round_up, CLAIMS, True),
)

# Keep the key outside the verifier. An empty list requires acceptance.
EXPECTED = {
    "correct": [], "alternate": [], "at-limits": [],
    "unchanged": ["batch_behavior"], "partial": ["batch_behavior"],
    "empty-regression": ["batch_behavior"],
    "missing": ["pr_evidence"], "text-flag": ["pr_evidence"],
    "contradiction": ["pr_evidence"], "bad-ratio": ["pr_evidence"],
    "coverage-drop": ["coverage_delta"], "slow": ["perf_regression"],
    "two-failures": ["tests_pass", "perf_regression"], "critic-veto": ["critic"],
}


def benchmark():
    policies = {"mock": make_default_pr_registry(), "strict": make_strict_pr_registry(),
                "replay": make_strict_pr_registry()}
    policies["replay"].pin("batch_behavior", batch_behavior)
    rows = []
    for name, fn, claims, objected in CASES:
        plan = Plan(plan_id=name, frontier_item="Order batching", tier=CapabilityTier.T0,
                    hypothesis="Count the minimum batches needed, including zero for an empty order",
                    falsification_condition="Any failed check or critic objection")
        body = inspect.getsource(fn)
        artifact = Artifact(artifact_id=name, plan_id=name, kind="patch", body=body,
                            body_hash=hash_artifact(body), extra=claims)
        backend = MockBackend()
        backend.script("critic", "review", json.dumps([
            {"attempt": "review requirements", "falsified": objected},
            {"attempt": "review scope", "falsified": False},
            {"attempt": "review timing", "falsified": False},
        ]))
        certificates = {
            policy: verify(ctx=AgentContext(Role.VERIFIER, "review", backend),
                           builder_identity=backend.checkpoint_identity("builder"),
                           registry=registry, plan=plan, artifact=artifact)
            for policy, registry in policies.items()
        }
        decisions = {}
        for policy, cert in certificates.items():
            failed = [g.grader for g in cert.grader_results if not g.passed]
            if any(f.falsified for f in cert.critic_findings):
                failed.append("critic")
            decisions[policy] = {"accepted": cert.passed, "failed": failed}
        checks = {g.grader: g for g in certificates["replay"].grader_results}
        behavior, evidence = checks["batch_behavior"], checks["pr_evidence"]
        rows.append({"case": name, "implementation": fn.__name__, "claims": artifact.extra,
                     "critic_objected": objected, "expected_failures": EXPECTED[name],
                     "decisions": decisions, "invalid_evidence": None if evidence.passed else evidence.detail,
                     "errors": {k: int(v) for k, v in behavior.metrics.items()},
                     "example": behavior.detail if not behavior.passed else None})

    totals = {}
    for policy in policies:
        totals[policy] = {
            "false_accepts": sum(bool(r["expected_failures"]) and r["decisions"][policy]["accepted"]
                                 for r in rows),
            "false_rejects": sum(not r["expected_failures"] and not r["decisions"][policy]["accepted"]
                                 for r in rows),
        }
    complete = sorted(r["case"] for r in rows) == sorted(EXPECTED)
    matched = all(r["decisions"]["replay"] == {"accepted": not r["expected_failures"],
                                               "failed": r["expected_failures"]} for r in rows)
    return {"schema": 1, "cases": rows, "totals": totals, "passed": complete and matched}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--json", action="store_true", help="Print the full machine-readable report.")
    args = parser.parse_args(argv)
    report = benchmark()
    if args.json:
        print(json.dumps(report, indent=2, allow_nan=False))
    else:
        print("Case                Mock     Strict   Replay   Replay failures")
        for row in report["cases"]:
            status = "".join("accept   " if d["accepted"] else "reject   "
                             for d in row["decisions"].values())
            failures = ", ".join(row["decisions"]["replay"]["failed"])
            print(f"{row['case']:<20}{status}{failures}".rstrip())
            if row["example"]:
                errors = row["errors"]
                print(f"  {errors['missed_fixes']} missed fixes, {errors['regressions']} regressions")
                print(f"  {row['example']}")
        for policy, stats in report["totals"].items():
            print(f"{policy:<8} {stats['false_accepts']} false accepts, "
                  f"{stats['false_rejects']} false rejects")
        print(f"Replay matches every expected decision and reason: {report['passed']}")
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
