#!/usr/bin/env python3
"""Publish gate for snapshot commits (FINAL-CHECKLIST-92).

Refuses to publish a degraded reconcile snapshot over a good one:
- Base funded/paid/earned source must be event logs, not the
  contract-state fallback (e.g. Ankr/Etherscan outage).
- Denominator must stay >= 300 fields.
- matchPct must not drop vs the previously published snapshot
  (a drop needs manual review, not a silent bot commit).

Usage: publish_gate.py NEW_reconcile.json [PREVIOUS_reconcile.json]
Exit 0 = publish, 1 = blocked (reasons on stdout).
"""
import json
import sys


def gate(new, prev=None):
    reasons = []
    src = (new.get("fundedPaidEarnedSources") or {}).get("base", "")
    if "event logs" not in src or "fallback" in src:
        reasons.append(f"Base source is not event logs: {src!r}")
    total = new.get("fieldsTotal") or 0
    if total < 300:
        reasons.append(f"denominator shrank: fieldsTotal={total} < 300")
    if prev:
        prev_pct, new_pct = prev.get("matchPct"), new.get("matchPct")
        if prev_pct is not None and new_pct is not None and new_pct < prev_pct:
            reasons.append(
                f"matchPct dropped {prev_pct} -> {new_pct}; manual review required")
    return reasons


def main(argv):
    new = json.load(open(argv[1]))
    prev = json.load(open(argv[2])) if len(argv) > 2 else None
    reasons = gate(new, prev)
    if reasons:
        print("PUBLISH GATE BLOCKED:")
        for r in reasons:
            print(" -", r)
        return 1
    print(f"publish gate ok: {new.get('fieldsMatched')}/{new.get('fieldsTotal')} "
          f"= {new.get('matchPct')}% exact, Base event logs")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
