#!/usr/bin/env python3
"""Dry/mock test: aggregate_events + no-key fallback labelling.
Run: python3 tools/test_event_logs.py  (no network, no keys)"""
import os, sys, tempfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
for k in ("ETHERSCAN_API_KEY", "TENDERLY_ACCESS_KEY", "INFURA_API_KEY", "ANKR_API_KEY"):
    os.environ.pop(k, None)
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
assert "ANKR_API_KEY" in so.scan_indexer_events("/tmp", "base", 99999999)[1]
os.environ["INFURA_API_KEY"] = ""  # empty secret (unset in Actions) = no key
assert so.scan_indexer_events("/tmp", "base", 99999999)[0] is None
print("mock event-log test OK:", counts, "| no-key fallback labelled for mainnet+base")

# --- Infura Base path (mock transport, no network) ---
real_post, real_sleep = so.http_post_json, so.time.sleep
delays = []
so.time.sleep = lambda s: delays.append(s)
try:
    os.environ.update(INFURA_API_KEY="testkey123", ETHERSCAN_API_KEY="ek",
                      TENDERLY_ACCESS_KEY="tk")  # Infura must win for Base
    calls = []
    def fake_post(url, payload, timeout=60):
        calls.append((url, payload))
        assert url == "https://base-mainnet.infura.io/v3/testkey123", url
        p = payload["params"][0]
        assert payload["method"] == "eth_getLogs"
        assert p["address"] == so.CHAINS["base"]["contract"]
        frm, to = int(p["fromBlock"], 16), int(p["toBlock"], 16)
        assert to - frm + 1 <= 10_000, (frm, to)  # proven Infura range limit
        return {"result": logs if frm == so.EVENT_LOG_START["base"] else []}
    so.http_post_json = fake_post
    with tempfile.TemporaryDirectory() as root:
        end = so.EVENT_LOG_START["base"] + 250_000
        agg3, label = so.scan_indexer_events(root, "base", end)
        assert len(calls) == 26, calls  # 25x10k + 1
        assert agg3[A]["paidWei"] == 1000 and agg3[B]["earnedNetWei"] == 1462
        assert label.startswith("event logs via Infura free tier"), label
        # global limiter starts at proven 0.45 req/s: ~2.22s spacing
        assert delays and all(d <= 2.23 for d in delays), delays
        assert any(d > 2.1 for d in delays), delays
        ckpt = os.path.join(root, ".scan-cache", "base-logs.jsonl")
        assert len(open(ckpt).readlines()) == 26
        calls.clear()  # checkpoint reuse: second run fetches nothing
        agg4, _ = so.scan_indexer_events(root, "base", end)
        assert calls == [] and agg4[B]["paidWei"] == 300
    # adaptive split on error, then success at half span
    spans = []
    def flaky_post(url, payload, timeout=60):
        p = payload["params"][0]
        spans.append(int(p["toBlock"], 16) - int(p["fromBlock"], 16) + 1)
        if len(spans) == 1: raise RuntimeError("query timeout")
        return {"result": []}
    so.http_post_json = flaky_post
    with tempfile.TemporaryDirectory() as root:
        so.scan_indexer_events(root, "base", so.EVENT_LOG_START["base"] + 9_999)
        assert spans == [10_000, 5_000, 5_000], spans
    # truncation guard: full 10,000-result page splits, never checkpoints
    spans.clear()
    def full_post(url, payload, timeout=60):
        p = payload["params"][0]
        spans.append(int(p["toBlock"], 16) - int(p["fromBlock"], 16) + 1)
        return {"result": [{"topics": ["0x" + "00" * 32], "data": "0x"}] * 10_000
                if len(spans) == 1 else []}
    so.http_post_json = full_post
    with tempfile.TemporaryDirectory() as root:
        so.scan_indexer_events(root, "base", so.EVENT_LOG_START["base"] + 9_999)
        assert spans == [10_000, 5_000, 5_000], spans
    # progress log every 100 chunks + throttle retries same span
    import contextlib, io
    spans.clear(); delays.clear()
    def prog_post(url, payload, timeout=60):
        p = payload["params"][0]
        spans.append(int(p["toBlock"], 16) - int(p["fromBlock"], 16) + 1)
        if len(spans) == 1: raise RuntimeError("429 too many requests")
        return {"result": []}
    so.http_post_json = prog_post
    err = io.StringIO()
    with tempfile.TemporaryDirectory() as root, contextlib.redirect_stderr(err):
        so.scan_indexer_events(root, "base", so.EVENT_LOG_START["base"] + 2_499_999)
    assert all(x == 10_000 for x in spans) and len(spans) == 251, spans[:3]
    assert "100 chunks fetched" in err.getvalue() and "200 chunks fetched" in err.getvalue(), err.getvalue()
    assert "no split" in err.getvalue(), err.getvalue()
    # shared cooldown: throttle halves 0.45 req/s -> ~4.4s spacing (+jitter)
    assert any(d > 4.3 for d in delays), delays[:5]
    # parallelism proof: 4 workers must be inside fetch together
    import threading
    barrier = threading.Barrier(4)
    seen = []
    def conc_post(url, payload, timeout=60):
        seen.append(1)
        if len(seen) <= 4:
            barrier.wait(timeout=10)  # breaks if fewer than 4 workers
        return {"result": []}
    so.http_post_json = conc_post
    with tempfile.TemporaryDirectory() as root:
        so.scan_indexer_events(root, "base", so.EVENT_LOG_START["base"] + 399_999)
    assert len(seen) == 40, seen
    # key redaction: transport/RPC errors never leak the key
    so.http_post_json = lambda *a, **k: (_ for _ in ()).throw(
        RuntimeError("curl failed https://base-mainnet.infura.io/v3/testkey123"))
    try:
        so._infura_chunk(so.CHAINS["base"]["contract"], 1, 2, "testkey123")
        raise AssertionError("expected RuntimeError")
    except RuntimeError as ex:
        assert "testkey123" not in str(ex) and "<INFURA_API_KEY>" in str(ex)
    so.http_post_json = lambda *a, **k: {"error": {"message": "bad key testkey123"}}
    try:
        so._infura_chunk(so.CHAINS["base"]["contract"], 1, 2, "testkey123")
        raise AssertionError("expected RuntimeError")
    except RuntimeError as ex:
        assert "testkey123" not in str(ex)
finally:
    so.http_post_json, so.time.sleep = real_post, real_sleep
    for k in ("ETHERSCAN_API_KEY", "TENDERLY_ACCESS_KEY", "INFURA_API_KEY", "ANKR_API_KEY"):
        os.environ.pop(k, None)
print("mock Infura Base test OK: 10k chunks (proven limit), 4 workers, "
      "global 0.45 req/s limiter (proven start), shared throttle cooldown, "
      "progress/100 chunks, throttle retry same span, checkpoint reuse, "
      "adaptive split, key redacted, Infura priority")

# --- Ankr primary + interval cache + budget + AIMD + explained join ---
real_post, real_sleep = so.http_post_json, so.time.sleep
so.time.sleep = lambda s: None
try:
    os.environ.update(ANKR_API_KEY="ankrtok", INFURA_API_KEY="ik")
    calls = []
    def ankr_post(url, payload, timeout=60):
        calls.append(url)
        assert url == "https://rpc.ankr.com/base/ankrtok", url  # Ankr wins
        p = payload["params"][0]
        frm, to = int(p["fromBlock"], 16), int(p["toBlock"], 16)
        assert to - frm + 1 <= 3_000, (frm, to)
        return {"result": []}
    so.http_post_json = ankr_post
    with tempfile.TemporaryDirectory() as root:
        end = so.EVENT_LOG_START["base"] + 29_999
        agg5, label5 = so.scan_indexer_events(root, "base", end)
        assert len(calls) == 10 and "Ankr Freemium" in label5 and "coverage 100%" in label5
        calls.clear()  # interval reuse: nothing refetched
        so.scan_indexer_events(root, "base", end); assert calls == []
    # old 10k Infura cache reused under Ankr 3k partition (interval union)
    import json as _json
    with tempfile.TemporaryDirectory() as root:
        os.makedirs(os.path.join(root, ".scan-cache"))
        start = so.EVENT_LOG_START["base"]
        with open(os.path.join(root, ".scan-cache", "base-logs.jsonl"), "w") as f:
            f.write(_json.dumps({"from": start, "to": start + 9_999, "logs": logs}) + "\n")
        calls.clear()
        agg6, _ = so.scan_indexer_events(root, "base", start + 14_999)
        assert len(calls) == 2, calls  # only 5k gap, in 3k chunks
        assert agg6[B]["paidWei"] == 300  # cached logs counted once (dedupe)
    # budget slice: incomplete raises, checkpoint kept, gate not passed
    with tempfile.TemporaryDirectory() as root:
        try:
            so.scan_indexer_events(root, "base", so.EVENT_LOG_START["base"] + 999_999,
                                   budget_seconds=0.0001)
            raise AssertionError("expected IncompleteScan")
        except so.IncompleteScan as e:
            assert e.covered < e.total
    # throttle never splits, even past old 8-retry limit
    spans2 = []
    def throttle_post(url, payload, timeout=60):
        p = payload["params"][0]
        spans2.append(int(p["toBlock"], 16) - int(p["fromBlock"], 16) + 1)
        if len(spans2) <= 10: raise RuntimeError("429 too many requests")
        return {"result": []}
    so.http_post_json = throttle_post
    with tempfile.TemporaryDirectory() as root:
        so.scan_indexer_events(root, "base", so.EVENT_LOG_START["base"] + 2_999)
        assert spans2 == [3_000] * 11, spans2
    # AIMD: throttle halves, 200 successes recover toward ceiling
    lim = so._RateLimiter(10.0)
    assert abs(lim.throttle(0) - 5.0) < 1e-9
    for _ in range(200): lim.success()
    assert abs(1.0 / lim.interval - 6.25) < 1e-9
    for _ in range(2000): lim.success()
    assert abs(1.0 / lim.interval - 10.0) < 1e-9  # ceiling, never above
    # Ankr key redaction
    so.http_post_json = lambda *a, **k: (_ for _ in ()).throw(
        RuntimeError("curl https://rpc.ankr.com/base/ankrtok failed"))
    try:
        so._ankr_chunk(so.CHAINS["base"]["contract"], 1, 2, "ankrtok")
        raise AssertionError("expected RuntimeError")
    except RuntimeError as ex:
        assert "ankrtok" not in str(ex) and "<ANKR_API_KEY>" in str(ex)
    # explained join helpers
    d = {"bounties": [{"protocolVersion": "v3", "url": "https://poidh.xyz/base/bounty/7",
                       "relationship": {"createdByProfile": True, "fundedByProfile": True}}],
         "claims": [{"protocolVersion": "x", "bounty": {"protocolVersion": "v3",
                     "url": "https://poidh.xyz/base/bounty/7"},
                     "claimId": 3, "isAccepted": True}]}
    it = so._api_item_sets(d)
    assert it["created"] == {("base", 7)} and it["claims"] == {("base", 3)} and it["wins"] == {("base", 3)}
    assert so._hidden_items({("base", 3), ("base", 4)}, it["claims"]) == [{"chain": "base", "id": 4}]
    assert so._merge_intervals([(0, 9999), (5000, 12000)], 0, 14999) == [(0, 12000)]
    assert so._interval_gaps([(0, 9999)], 0, 14999, 3000) == [(10000, 12999), (13000, 14999)]
finally:
    so.http_post_json, so.time.sleep = real_post, real_sleep
    for k in ("ETHERSCAN_API_KEY", "TENDERLY_ACCESS_KEY", "INFURA_API_KEY", "ANKR_API_KEY"):
        os.environ.pop(k, None)
print("mock Ankr test OK: Ankr priority 3k/8w/10req-s, interval cache reuse, "
      "budget IncompleteScan + gate, throttle no-split x10, AIMD recovery, "
      "key redacted, explained-rate join helpers")

# --- funded net>0 + onChainId join + regression guard (91.3% fix) ---
C = "0x" + "cc" * 20
logs2 = [
 # A creates bounty 7 (1000) and bounty 8 (0): own-created net tracked,
 # zero-amount creation is not funded (API contributionAmount never 0)
 {"topics": [sig["BountyCreated"], topic_uint(7), topic_addr(A)], "data": data(0, 0, 1000)},
 {"topics": [sig["BountyCreated"], topic_uint(8), topic_addr(A)], "data": data(0, 0, 0)},
 # B joins 7 (500) then withdraws fully -> net 0, NOT funded
 {"topics": [sig["BountyJoined"], topic_uint(7), topic_addr(B)], "data": data(500)},
 {"topics": [sig["WithdrawFromOpenBounty"], topic_uint(7), topic_addr(B)], "data": data(500)},
 # C joins 7 (500), withdraws partially (200) -> net 300, still funded
 {"topics": [sig["BountyJoined"], topic_uint(7), topic_addr(C)], "data": data(500)},
 {"topics": [sig["WithdrawFromOpenBounty"], topic_uint(7), topic_addr(C)], "data": data(200)},
]
agg7, _ = so.aggregate_events(logs2)
assert agg7[A]["paidByBountyWei"][7] == 1000 and agg7[A]["funded"] == {7}, agg7[A]
assert agg7[A]["fundedEver"] == {7, 8}
assert agg7[B]["funded"] == set() and agg7[B]["fundedEver"] == {7} and agg7[B]["paidWei"] == 0
assert agg7[C]["funded"] == {7} and agg7[C]["paidWei"] == 300
# regression guard: old-match broken by new definition = failure;
# old-diff fixed by new definition (kenny/poidhbot case) = pass
assert so._funded_regression_guard([("a", 350, 345, 345), ("b", 313, 307, 307),
                                    ("c", 38, 37, 35)]) == []
assert so._funded_regression_guard([("d", 10, 9, 10)])[0]["address"] == "d"
# onChainId join: site bountyId/URL id differs from onChainId (Base/Arb)
d2 = {"bounties": [{"protocolVersion": "v3", "chain": "base", "bountyId": 1592,
                    "onChainId": 42, "url": "https://poidh.xyz/base/bounty/1592",
                    "relationship": {"createdByProfile": True, "fundedByProfile": True}}],
      "claims": [{"bounty": {"protocolVersion": "v3", "chain": "base", "onChainId": 42},
                  "chain": "base", "claimId": 999, "onChainId": 55, "isAccepted": True}]}
it2 = so._api_item_sets(d2)
assert it2["created"] == {("base", 42)} and it2["funded"] == {("base", 42)}, it2
assert it2["claims"] == {("base", 55)} and it2["wins"] == {("base", 55)}, it2
# hidden items now exactly the diff size, not hundreds
assert so._hidden_items({("base", 42), ("base", 43)}, it2["funded"]) == [{"chain": "base", "id": 43}]
print("mock funded-net/onChainId test OK: full-withdraw not funded, partial "
      "funded, created paidByBountyWei tracked, zero-create excluded, "
      "regression guard, onChainId join")
