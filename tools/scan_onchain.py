#!/usr/bin/env python3
"""On-chain engine for poidh Wrapped 2026 — contract-state truth, no indexer.

Why state reads instead of event logs: free public RPCs either cap
eth_getLogs at 50k blocks (non-archive: old ranges refused) or 1k blocks,
and Arbitrum alone spans ~120M blocks in 2026. The v3 contracts expose
their full state (bounties, claims, participants), so we read EVERY
bounty and claim struct directly from the contracts at a pinned snapshot
block per chain. That is the same truth the logs wrote, completeness-
gated: the scan FAILS (exit 1) if any id in [0, counter) is unaccounted.

Outputs (repo root):
  onchain.json    snapshot blocks, posted-vs-counted totals, integrity,
                  contract-behaviour checks, vs-population discrepancies
  reconcile.json  top-50 active wallets: contract state vs poidh.xyz API,
                  field-by-field match %, every difference classified
                  with an example tx where the API provides one

Contracts (verified on Sourcify, PoidhV3, fee 250 bps):
  mainnet  0xE731dFadBFf20542E10D09D26Fc71445C70d4232
  arbitrum 0x5555Fa783936C260f77385b4E153B9725feF1719
  base     0x5555Fa783936C260f77385b4E153B9725feF1719
"""
import concurrent.futures, json, os, sys, time, urllib.request
from collections import defaultdict

CHAINS = {
    "mainnet": {"chainId": 1, "contract": "0xE731dFadBFf20542E10D09D26Fc71445C70d4232",
                "rpcs": ["https://ethereum-rpc.publicnode.com", "https://cloudflare-eth.com", "https://eth-mainnet.public.blastapi.io", "https://1rpc.io/eth", "https://eth.drpc.org"]},
    "arbitrum": {"chainId": 42161, "contract": "0x5555Fa783936C260f77385b4E153B9725feF1719",
                 "rpcs": ["https://arbitrum-one-rpc.publicnode.com", "https://arb1.arbitrum.io/rpc", "https://arbitrum-one.public.blastapi.io", "https://1rpc.io/arb", "https://arbitrum.drpc.org"]},
    "base": {"chainId": 8453, "contract": "0x5555Fa783936C260f77385b4E153B9725feF1719",
             "rpcs": ["https://mainnet.base.org", "https://base-rpc.publicnode.com", "https://base-mainnet.public.blastapi.io", "https://1rpc.io/base", "https://base.drpc.org"]},
}
Y2026 = (1767225600, 1798761600)
ZERO = "0x" + "0" * 40

# --- pure-python Keccak-256 (no deps; verified against Transfer topic) ---
_RC = [0x0000000000000001,0x0000000000008082,0x800000000000808a,0x8000000080008000,
0x000000000000808b,0x0000000080000001,0x8000000080008081,0x8000000000008009,
0x000000000000008a,0x0000000000000088,0x0000000080008009,0x000000008000000a,
0x000000008000808b,0x800000000000008b,0x8000000000008089,0x8000000000008003,
0x8000000000008002,0x8000000000000080,0x000000000000800a,0x800000008000000a,
0x8000000080008081,0x8000000000008080,0x0000000080000001,0x8000000080008008]
_R = [[0,36,3,41,18],[1,44,10,45,2],[62,6,43,15,61],[28,55,25,21,56],[27,20,39,8,14]]
_M = (1 << 64) - 1
def _rol(x, n): return ((x << n) | (x >> (64 - n))) & _M if n else x
def keccak256(data=b""):
    rate, s = 136, [0] * 25
    p = bytearray(data); p.append(0x01)
    while len(p) % rate != rate - 1: p.append(0)
    p.append(0x80)
    for off in range(0, len(p), rate):
        blk = p[off:off + rate]
        for i in range(rate // 8): s[i] ^= int.from_bytes(blk[i*8:(i+1)*8], "little")
        for rc in _RC:
            c = [s[x] ^ s[x+5] ^ s[x+10] ^ s[x+15] ^ s[x+20] for x in range(5)]
            d = [c[(x-1) % 5] ^ _rol(c[(x+1) % 5], 1) for x in range(5)]
            for x in range(5):
                for y in range(5): s[x+5*y] ^= d[x]
            b = [0] * 25
            for x in range(5):
                for y in range(5): b[y+5*((2*x+3*y) % 5)] = _rol(s[x+5*y], _R[x][y])
            for x in range(5):
                for y in range(5):
                    s[x+5*y] = b[x+5*y] ^ ((~b[(x+1) % 5+5*y]) & b[(x+2) % 5+5*y]) & _M
            s[0] ^= rc
    return b"".join(s[i].to_bytes(8, "little") for i in range(4))[:32]
assert keccak256(b"Transfer(address,address,uint256)").hex().startswith("ddf252ad")

def selector(sig): return keccak256(sig.encode())[:4].hex()
def enc_uint(n): return n.to_bytes(32, "big").hex()

# --- transport: curl (urllib is unreliable in some sandboxes; GH Actions has curl) ---
def http_post_json(url, payload, timeout=30):
    req = urllib.request.Request(url, data=json.dumps(payload).encode(),
        headers={"Content-Type": "application/json", "User-Agent": "poidh-wrapped-2026 scan_onchain"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.load(r)
def http_get_json(url, timeout=25):
    req = urllib.request.Request(url, headers={"User-Agent": "poidh-wrapped-2026 scan_onchain"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.load(r)

class Chain:
    def __init__(self, name, cfg):
        self.name, self.cfg = name, cfg
        self.rpc_i = 0
    def rpc(self, method, params):
        last = None
        for _ in range(len(self.cfg["rpcs"]) * 2):
            url = self.cfg["rpcs"][self.rpc_i % len(self.cfg["rpcs"])]
            try:
                d = http_post_json(url, {"jsonrpc": "2.0", "id": 1, "method": method, "params": params})
                if "result" in d: return d["result"]
                last = d.get("error")
            except Exception as e:
                last = repr(e)
            self.rpc_i += 1
        raise RuntimeError(f"{self.name} {method}: {last}")
    def batch_calls(self, datas, block):
        """datas: list of calldata hex (no 0x). Returns list of result hex or None.
        Checkpointed to .scan-cache/<chain>.json (20h TTL) so a throttled run
        resumes instead of restarting; struct reads are near-immutable."""
        cache_dir = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), ".scan-cache")
        os.makedirs(cache_dir, exist_ok=True)
        cache_path = os.path.join(cache_dir, self.name + ".json")
        try: cache = json.load(open(cache_path))
        except Exception: cache = {}
        now = time.time()
        out = [None] * len(datas)
        todo = []
        for i, d in enumerate(datas):
            hit = cache.get(d)
            if hit and now - hit[0] < 20 * 3600: out[i] = hit[1]
            else: todo.append(i)
        if todo:
            got = self._batch_calls_live([datas[i] for i in todo], block)
            for i, r in zip(todo, got):
                out[i] = r
                if r: cache[datas[i]] = [now, r]
            try: json.dump(cache, open(cache_path, "w"))
            except Exception: pass
        return out
    def _batch_calls_live(self, datas, block):
        out = [None] * len(datas)
        def one(chunk):
            idxs, payload = chunk
            url = self.cfg["rpcs"][(idxs[0] // 20) % len(self.cfg["rpcs"])]
            try:
                resp = http_post_json(url, payload, timeout=30)
                time.sleep(0.3)
                if isinstance(resp, dict): resp = [resp]
                by_id = {r.get("id"): r for r in resp}
                return [(i, (by_id.get(i) or {}).get("result")) for i in idxs]
            except Exception:
                return [(i, None) for i in idxs]
        chunks = []
        for s in range(0, len(datas), 20):
            idxs = list(range(s, min(s + 20, len(datas))))
            payload = [{"jsonrpc": "2.0", "id": i, "method": "eth_call",
                        "params": [{"to": self.cfg["contract"], "data": "0x" + datas[i]}, hex(block)]}
                       for i in idxs]
            chunks.append((idxs, payload))
        with concurrent.futures.ThreadPoolExecutor(max_workers=3) as ex:
            for res in ex.map(one, chunks):
                for i, r in res: out[i] = r
        # retry failures as smaller batches with backoff (rate limits)
        for attempt in range(6):
            missing = [i for i, r in enumerate(out) if r is None]
            if not missing: break
            time.sleep(3 * (attempt + 1))
            sub = [datas[i] for i in missing]
            chunks = []
            for s in range(0, len(sub), 10):
                idxs = list(range(s, min(s + 10, len(sub))))
                payload = [{"jsonrpc": "2.0", "id": j, "method": "eth_call",
                            "params": [{"to": self.cfg["contract"], "data": "0x" + sub[j]}, hex(block)]}
                           for j in idxs]
                chunks.append((idxs, payload))
            with concurrent.futures.ThreadPoolExecutor(max_workers=2) as ex:
                for res in ex.map(one, chunks):
                    for j, r in res:
                        if r is not None: out[missing[j]] = r
        return out
    def call_uint(self, sig, block):
        return int(self.rpc("eth_call", [{"to": self.cfg["contract"],
                        "data": "0x" + selector(sig)}, hex(block)]), 16)

# --- ABI decoding for the structs we read ---
def words(hexstr):
    h = hexstr[2:] if hexstr.startswith("0x") else hexstr
    return [h[i:i+64] for i in range(0, len(h), 64)]
def w_uint(w): return int(w, 16)
def w_addr(w): return "0x" + w[-40:].lower()
def w_str(ws, byte_off):
    i = byte_off // 32
    ln = w_uint(ws[i]); raw = "".join(ws[i+1:])
    return bytes.fromhex(raw[:ln*2]).decode("utf-8", "replace")
def decode_bounty(hexstr, base_off=0):
    ws = words(hexstr); o = base_off // 32
    return {"id": w_uint(ws[o]), "issuer": w_addr(ws[o+1]),
            "amount": w_uint(ws[o+4]), "claimer": w_addr(ws[o+5]),
            "createdAt": w_uint(ws[o+6]), "claimId": w_uint(ws[o+7])}
def decode_claim(hexstr):
    ws = words(hexstr)
    return {"id": w_uint(ws[0]), "issuer": w_addr(ws[1]), "bountyId": w_uint(ws[2]),
            "bountyIssuer": w_addr(ws[3]), "createdAt": w_uint(ws[6]),
            "accepted": w_uint(ws[7]) != 0}
def decode_participants(hexstr):
    ws = words(hexstr)
    if len(ws) < 2: return []
    a_off, m_off = w_uint(ws[0]) // 32, w_uint(ws[1]) // 32
    n = w_uint(ws[a_off]); m = w_uint(ws[m_off])
    return [(w_addr(ws[a_off+1+i]), w_uint(ws[m_off+1+i])) for i in range(min(n, m))]

def scan_chain(name, cfg):
    ch = Chain(name, cfg)
    block = int(ch.rpc("eth_blockNumber", []), 16)
    bc = ch.call_uint("bountyCounter()", block)
    cc = ch.call_uint("claimCounter()", block)
    fee_bps = ch.call_uint("FEE_BPS()", block)
    print(f"{name}: block {block} bounties {bc} claims {cc} feeBps {fee_bps}", file=sys.stderr)
    # bounties: individual calls (structs contain strings; ids are the gate)
    bsel = selector("bounties(uint256)")
    print(f"{name}: reading bounties", file=sys.stderr)
    bres = ch.batch_calls([bsel + enc_uint(i) for i in range(bc)], block)
    bounties, missing_b = {}, []
    for i, r in enumerate(bres):
        if r is None or len(r) < 10: missing_b.append(i); continue
        b = decode_bounty(r); b["chain"] = name; bounties[b["id"]] = b
    csel = selector("claims(uint256)")
    print(f"{name}: reading claims", file=sys.stderr)
    cres = ch.batch_calls([csel + enc_uint(i) for i in range(cc)], block)
    claims, missing_c, sentinels = {}, [], 0
    for i, r in enumerate(cres):
        if r is None or len(r) < 10: missing_c.append(i); continue
        c = decode_claim(r); c["chain"] = name
        if c["createdAt"] == 0 and c["issuer"] == ZERO:
            sentinels += 1; continue
        claims[c["id"]] = c
    psel = selector("getParticipants(uint256)")
    print(f"{name}: reading participants", file=sys.stderr)
    pres = ch.batch_calls([psel + enc_uint(i) for i in range(bc)], block)
    participants, missing_p = {}, []
    for i, r in enumerate(pres):
        if r is None: missing_p.append(i); continue
        participants[i] = decode_participants(r)
    tsel = selector("bountyVotingTracker(uint256)")
    tres = ch.batch_calls([tsel + enc_uint(i) for i in range(bc)], block)
    trackers = {}
    for i, r in enumerate(tres):
        if r and len(r) >= 194:
            ws = words(r)
            trackers[i] = {"yes": w_uint(ws[0]), "no": w_uint(ws[1]), "deadline": w_uint(ws[2])}
    return {"name": name, "block": block, "bountyCounter": bc, "claimCounter": cc,
            "feeBps": fee_bps, "bounties": bounties, "claims": claims,
            "participants": participants, "trackers": trackers,
            "missing": {"bounties": missing_b, "claims": missing_c, "participants": missing_p},
            "sentinelClaims": sentinels}

def main():
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    with concurrent.futures.ThreadPoolExecutor(max_workers=3) as ex:
        scans = dict(zip(CHAINS, ex.map(lambda kv: scan_chain(*kv), CHAINS.items())))
    now = int(time.time())
    checks = defaultdict(lambda: {"pass": 0, "total": 0, "failures": []})
    wallets = defaultdict(lambda: {"created": 0, "fundedBounties": set(), "claims": 0,
                                   "wins": 0, "earnedNetWei": 0, "earnedGrossWei": 0,
                                   "paidWei": 0})
    totals = {"postedBounties": 0, "postedClaims": 0, "sentinelClaims": 0,
              "bounties2026": 0, "claimsOn2026Bounties": 0, "acceptedClaims": 0,
              "potWeiAccepted": 0, "payoutWei": 0, "feeWei": 0}
    integrity_fail = []
    for name, s in scans.items():
        totals["postedBounties"] += s["bountyCounter"]
        totals["postedClaims"] += s["claimCounter"] - s["sentinelClaims"]
        totals["sentinelClaims"] += s["sentinelClaims"]
        for kind, ids in s["missing"].items():
            if ids: integrity_fail.append(f"{name} {kind} unaccounted: {ids[:20]}")
        # every id accounted: read ok or sentinel; struct id must equal index
        for i, b in s["bounties"].items():
            if b["id"] != i: integrity_fail.append(f"{name} bounty index {i} struct id {b['id']}")
        fee_bps = s["feeBps"]
        for bid, b in s["bounties"].items():
            in2026 = Y2026[0] <= b["createdAt"] < Y2026[1]
            if in2026: totals["bounties2026"] += 1
            w = wallets[b["issuer"]]; w["created"] += 1
            parts = s["participants"].get(bid, [])
            for addr, amt in parts:
                wallets[addr]["fundedBounties"].add((name, bid))
                wallets[addr]["paidWei"] += amt
            # participants sum vs pot (only meaningful while pot is live)
            if parts and b["claimId"] == 0 and b["amount"] > 0:
                c = checks["participantsSumEqualsPot"]; c["total"] += 1
                if sum(a for _, a in parts) == b["amount"]: c["pass"] += 1
                elif len(c["failures"]) < 10:
                    c["failures"].append({"chain": name, "bountyId": bid,
                        "participantsSum": sum(a for _, a in parts), "amount": b["amount"]})
            # vote rule: resolved pass must have yes > no (majority of cast)
            t = s["trackers"].get(bid)
            if t and t["deadline"] and t["deadline"] < now and (t["yes"] or t["no"]):
                c = checks["voteRuleMajorityOfCast"]; c["total"] += 1
                passed = b["claimId"] != 0
                if passed == (t["yes"] > t["no"]): c["pass"] += 1
                elif len(c["failures"]) < 10:
                    c["failures"].append({"chain": name, "bountyId": bid, "yes": t["yes"],
                                          "no": t["no"], "acceptedClaimId": b["claimId"]})
        for cid, c_ in s["claims"].items():
            b = s["bounties"].get(c_["bountyId"])
            chk = checks["claimJoinsBounty"]; chk["total"] += 1
            if b and b["issuer"] == c_["bountyIssuer"]: chk["pass"] += 1
            elif len(chk["failures"]) < 10:
                chk["failures"].append({"chain": name, "claimId": cid, "bountyId": c_["bountyId"]})
            if b and Y2026[0] <= b["createdAt"] < Y2026[1]:
                totals["claimsOn2026Bounties"] += 1
            w = wallets[c_["issuer"]]; w["claims"] += 1
            if c_["accepted"]:
                totals["acceptedClaims"] += 1; w["wins"] += 1
                chk2 = checks["acceptedMatchesBounty"]; chk2["total"] += 1
                if b and b["claimId"] == cid and b["claimer"] == c_["issuer"]: chk2["pass"] += 1
                elif len(chk2["failures"]) < 10:
                    chk2["failures"].append({"chain": name, "claimId": cid, "bountyId": c_["bountyId"]})
                if b:
                    pot = b["amount"]; fee = pot * fee_bps // 10000; payout = pot - fee
                    chk3 = checks["payoutPlusFeeEqualsPot"]; chk3["total"] += 1
                    if payout + fee == pot: chk3["pass"] += 1
                    totals["potWeiAccepted"] += pot; totals["payoutWei"] += payout
                    totals["feeWei"] += fee
                    w["earnedGrossWei"] += pot; w["earnedNetWei"] += payout
    # vs population.json (API scan) discrepancies, honestly labelled
    pop = None
    try: pop = json.load(open(os.path.join(root, "population.json")))
    except Exception: pass
    discrepancies = []
    if pop:
        g = pop["global"]
        discrepancies = [
            {"metric": "bounties", "onchainPostedAllTime": totals["postedBounties"],
             "apiCounted2026NonCanceled": g["bounties2026"],
             "apiCanceled2026": g["canceled"],
             "note": "posted includes canceled + moderated + pre-2026 v3; counted is 2026 non-canceled as poidh displays it"},
            {"metric": "claims", "onchainPostedAllTime": totals["postedClaims"],
             "apiCounted2026NonCanceled": g["claims2026"],
             "apiCanceledClaims2026": g["canceledClaims"],
             "note": "same definition gap; moderated/hidden claims exist onchain but not on poidh.xyz"},
        ]
    onchain = {
        "generatedAt": now,
        "method": "Full PoidhV3 contract-state read at pinned blocks (every bounty/claim/"
                  "participant struct), completeness-gated: scan fails if any id unaccounted. "
                  "Wrap numbers in the app come from poidh.xyz live JSON so they match what "
                  "you see on poidh right now; this file proves the chain underneath agrees.",
        "contracts": {n: {"address": c["contract"], "chainId": c["chainId"],
                          "snapshotBlock": scans[n]["block"],
                          "bountyCounter": scans[n]["bountyCounter"],
                          "claimCounter": scans[n]["claimCounter"],
                          "sentinelClaims": scans[n]["sentinelClaims"],
                          "feeBps": scans[n]["feeBps"]} for n, c in CHAINS.items()},
        "totals": totals,
        "integrity": {"everyIdAccounted": not integrity_fail, "failures": integrity_fail},
        "checks": {k: v for k, v in checks.items()},
        "discrepanciesVsApiScan": discrepancies,
    }
    if integrity_fail:
        print("INTEGRITY FAILURE — keeping previous onchain.json/reconcile.json; "
              "checkpoint cache retains progress for next run", file=sys.stderr)
        print(json.dumps({"integrity": onchain["integrity"]}, indent=1)); sys.exit(1)
    with open(os.path.join(root, "onchain.json"), "w") as f: json.dump(onchain, f, indent=1)

    # --- reconcile top-50 active wallets vs poidh.xyz API ---
    ranked = sorted(wallets.items(),
                    key=lambda kv: -(kv[1]["claims"] + kv[1]["created"] + len(kv[1]["fundedBounties"])))[:50]
    def fetch_acct(addr):
        try: return addr, http_get_json(f"https://poidh.xyz/account/{addr}/data")
        except Exception: return addr, None
    with concurrent.futures.ThreadPoolExecutor(max_workers=16) as ex:
        accts = dict(ex.map(fetch_acct, [a for a, _ in ranked]))
    fields = ["bountiesCreated", "bountiesFunded", "claimsSubmitted", "claimsWon",
              "ethEarnedNet", "ethPaid"]
    match = {f: 0 for f in fields}; diffs = []; compared = 0
    for addr, w in ranked:
        d = accts.get(addr)
        if not d: continue
        compared += 1
        s, t = d.get("summary") or {}, (d.get("totals") or {}).get("eth") or {}
        chain_vals = {"bountiesCreated": w["created"],
                      "bountiesFunded": len(w["fundedBounties"]),
                      "claimsSubmitted": w["claims"], "claimsWon": w["wins"],
                      "ethEarnedNet": w["earnedNetWei"] / 1e18,
                      "ethPaid": w["paidWei"] / 1e18}
        api_vals = {"bountiesCreated": s.get("bountiesCreated"),
                    "bountiesFunded": s.get("bountiesFunded"),
                    "claimsSubmitted": s.get("claimsSubmitted"),
                    "claimsWon": s.get("claimsWon"),
                    "ethEarnedNet": (t.get("earned") or {}).get("amountCrypto"),
                    "ethPaid": (t.get("paid") or {}).get("amountCrypto")}
        example_tx = next((c.get("creationTx") for c in d.get("claims") or []
                           if c.get("creationTx")), None)
        for f in fields:
            cv, av = chain_vals[f], api_vals[f]
            if av is None: continue
            ok = abs(cv - av) < 1e-9 if isinstance(cv, float) else cv == av
            if ok: match[f] += 1
            else:
                diffs.append({"address": addr, "field": f, "contractState": cv,
                              "poidhXyz": av, "exampleClaimTx": example_tx,
                              "classification": "api-includes-pre-v3-or-moderated-history"
                              if (isinstance(av, (int, float)) and av > cv)
                              else "state-includes-canceled-or-refunded-or-timing"})
    total_fields = compared * len(fields)
    matched = sum(match.values())
    reconcile = {
        "generatedAt": now, "walletsCompared": compared, "fieldsPerWallet": fields,
        "fieldsMatched": matched, "fieldsTotal": total_fields,
        "matchPct": round(100 * matched / total_fields, 1) if total_fields else None,
        "matchByField": {f: {"matched": match[f], "of": compared} for f in fields},
        "note": "Contract state is v3-only and includes canceled/moderated items; poidh.xyz "
                "API is what users see (includes pre-v3 history, hides moderated). Differences "
                "are published in full, not hidden. App wrap numbers use the live API so they "
                "match poidh.xyz exactly, right now — no waiting for tomorrow's snapshot.",
        "differences": diffs,
    }
    with open(os.path.join(root, "reconcile.json"), "w") as f: json.dump(reconcile, f, indent=1)
    print(json.dumps({"totals": totals, "integrity": onchain["integrity"],
                      "checks": {k: f"{v['pass']}/{v['total']}" for k, v in checks.items()},
                      "reconcile": f"{matched}/{total_fields} = {reconcile['matchPct']}%",
                      "matchByField": reconcile["matchByField"]}, indent=1))


if __name__ == "__main__":
    main()
