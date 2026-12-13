#!/usr/bin/env python3
"""Dry/mock test: aggregate_events + no-key fallback labelling.
Run: python3 tools/test_event_logs.py  (no network, no keys)"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
os.environ.pop("ETHERSCAN_API_KEY", None); os.environ.pop("TENDERLY_ACCESS_KEY", None)
import scan_onchain as so
def topic_addr(a): return "0x" + "0" * 24 + a[2:]
def topic_uint(n): return "0x" + format(n, "064x")
def data(*words): return "0x" + "".join(format(w, "064x") for w in words)
A = "0x" + "aa" * 20; B = "0x" + "bb" * 20
sig = {n: "0x" + so.keccak256(s.encode()).hex() for n, s in so.EVENT_SIGS.items()}
logs = [
 {"topics": [sig["BountyCreated"], topic_uint(7), topic_addr(A)], "data": data(0, 0, 1000)},
 {"topics": [sig["BountyJoined"], topic_uint(7), topic_addr(B)], "data": data(500)},
 {"topics": [sig["WithdrawFromOpenBounty"], topic_uint(7), topic_addr(B)], "data": data(200)},
 {"topics": [sig["ClaimAccepted"], topic_uint(7), topic_uint(3), topic_addr(B)], "data": data(0, 1500, 1462)},
 {"topics": ["0x" + "00" * 32], "data": "0x"},  # unrelated event ignored
]
agg, counts = so.aggregate_events(logs)
assert agg[A]["funded"] == {7} and agg[A]["paidWei"] == 1000, agg[A]
assert agg[B]["funded"] == {7} and agg[B]["paidWei"] == 300 and agg[B]["earnedNetWei"] == 1462, agg[B]
assert counts == {"BountyCreated": 1, "BountyJoined": 1, "WithdrawFromOpenBounty": 1, "ClaimAccepted": 1}, counts
for chain in ("mainnet", "base"):
    agg2, reason = so.scan_indexer_events("/tmp", chain, 99999999)
    assert agg2 is None and "fallback" in reason, (chain, reason)
print("mock event-log test OK:", counts, "| no-key fallback labelled for mainnet+base")
