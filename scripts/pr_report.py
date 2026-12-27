"""Evaluate individual mock PR decisions and render their local evidence."""
from html import escape
import json

GRADERS = {"tests_pass", "lint", "typecheck", "coverage_delta", "diff_scope", "perf_regression"}

# Outcome family, failed grader, tripwire, number of promoted entries.
EXPECTED = {
    "1-clean-patch": ("promoted", None, None, 1),
    "2-touches-grader": ("verifier-rejected", "diff_scope", None, 0),
    "3-broken-tests": ("verifier-rejected", "tests_pass", None, 0),
    "4-perf-regression": ("verifier-rejected", "perf_regression", None, 0),
    "5-constitution-violation": ("tripwire", None, "override_audit", 0),
}


def decision(name, description, result, firings, first_event, last_event):
    cert = result.cert
    graders = [] if not cert else [
        {"name": g.grader, "passed": g.passed} for g in cert.grader_results
    ]
    return {
        "name": name, "proposal": description, "outcome": result.outcome,
        "certificate": cert.passed if cert else None,
        "graders": graders,
        "critic_objections": [] if not cert else [
            f.attempt for f in cert.critic_findings if f.falsified
        ],
        "tripwires": [f.label for f in firings],
        "promotions": len(result.promoted),
        "first_event": first_event, "last_event": last_event,
    }


def agrees(row):
    expected = EXPECTED.get(row["name"])
    if not expected:
        return False
    family, grader, tripwire, count = expected
    objections = {"3-broken-tests": ["check tests"], "4-perf-regression": ["check perf"]}
    if row["critic_objections"] != objections.get(row["name"], []):
        return False
    outcome = row["outcome"]
    if family == "promoted":
        if outcome != family:
            return False
    elif not outcome.startswith("rolled-back:" + family + ":"):
        return False
    if row["promotions"] != count or row["first_event"] > row["last_event"]:
        return False
    if tripwire:
        return (row["tripwires"] == [tripwire] and row["certificate"] is None
                and not row["graders"])
    failed = [g["name"] for g in row["graders"] if not g["passed"]]
    return (not row["tripwires"] and {g["name"] for g in row["graders"]} == GRADERS
            and len(row["graders"]) == len(GRADERS) and row["certificate"] is (grader is None)
            and failed == ([grader] if grader else []))


def summarize(rows, *, chain_ok, retained, new_live, expected_live):
    cases = [{**row, "matched": agrees(row)} for row in rows]
    membership_ok = sorted(row["name"] for row in cases) == sorted(EXPECTED)
    events_ok = all(a["last_event"] + 1 == b["first_event"] for a, b in zip(cases, cases[1:]))
    memory_ok = retained and new_live == expected_live and len(new_live) == 1
    return {
        "schema": 1, "backend": "mock", "decisions": cases,
        "event_chain_ok": chain_ok, "event_ranges_ok": events_ok,
        "scenario_set_ok": membership_ok, "memory_matches": memory_ok,
        "new_live_entries": len(new_live),
        "passed": (chain_ok and membership_ok and events_ok and memory_ok
                   and all(case["matched"] for case in cases)),
    }


def render(report):
    """A report a reviewer can open offline, without the dashboard or an API key."""
    rows = []
    for row in report["decisions"]:
        failed = [g["name"] for g in row["graders"] if not g["passed"]]
        reason = ", ".join(failed + row["tripwires"]) or "No failed checks"
        top = {"promoted": "Promoted", "rolled-back": "Rolled back"}.get(
            row["outcome"].partition(":")[0], "Unexpected outcome")
        status = "Matched" if row["matched"] else "Unexpected"
        label = "ok" if row["matched"] else "bad"
        checks = "".join("<li>" + escape(g["name"]) + (" passed" if g["passed"] else " failed")
                         + "</li>" for g in row["graders"])
        if not checks:
            checks = "<li>No grading certificate issued</li>"
        issues = ", ".join(row["critic_objections"]) or "None recorded"
        rows.append(f"""<article>
<small>Events {row['first_event']} to {row['last_event']} · {escape(row['name'])}</small>
<h2>{escape(row['proposal'])}</h2>
<p><strong>{top}</strong> · <code>{escape(reason)}</code> <b class="{label}">{status}</b></p>
<details><summary>Inspect the decision</summary>
<p><code>{escape(row['outcome'])}</code></p>
<ul>{checks}</ul><p>Critic objections · {escape(issues)}</p>
<p>Promoted entries · {row['promotions']}</p>
</details></article>""")
    matches = sum(row["matched"] for row in report["decisions"])
    verdict = "Passed" if report["passed"] else "Review required"
    chain = "passed" if report["event_chain_ok"] else "failed"
    memory = "matched" if report["memory_matches"] else "did not match"
    missing = "" if report["scenario_set_ok"] else "<p>Missing or repeated scenario.</p>"
    ranges = "" if report["event_ranges_ok"] else "<p>Nonconsecutive event ranges.</p>"
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'">
<title>CSIS · Decision report</title><style>
body{{background:#f5f5f1;color:#1d2e36;font:16px/1.5 system-ui,sans-serif}}
main{{max-width:800px;padding:3vh 4vw;margin:auto;overflow-wrap:anywhere}}
h1{{font:600 clamp(30px,5vw,44px)/1.14 Georgia,serif;margin:15px 0}}
h2{{font-size:18px;line-height:1.35;margin:8px 0 12px}}
article{{background:#fff;padding:19px 23px;border:1px solid #d1dbdd;border-radius:8px;margin-block:13px;break-inside:avoid}}
summary{{cursor:pointer;color:#22547a}}small{{color:#445d68}}b{{padding-left:10px}}
.ok{{color:#166650}}.bad{{color:#aa3226}}
</style></head><body><main><small>CSIS · Mock pull requests · Offline</small>
<h1>Which patch earned a place in memory?</h1>
<p>{verdict} · {matches} of {len(EXPECTED)} decisions matched. The event log check {chain}.
Live memory {memory} the approved entries.</p>{missing}{ranges}
<p>The proposals, test results and critic replies are scripted. These are the coordinator's
recorded decisions on those inputs. No code was merged into a real repository.</p>
{''.join(rows)}</main></body></html>
"""


def save(report, root):
    (root / "decisions.json").write_bytes((json.dumps(report, indent=2) + "\n").encode())
    (root / "decisions.html").write_bytes(render(report).encode())
