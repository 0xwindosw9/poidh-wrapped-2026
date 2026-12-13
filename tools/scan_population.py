#!/usr/bin/env python3
"""Scan every poidh bounty on mainnet/arbitrum/base via public JSON,
keep 2026 activity, and emit:
  - population.json: global totals (with explicit definitions for
    reconciliation), per-wallet distributions used for percentile/rank
    (claims submitted, wins, bounties created, ETH earned gross,
    ETH posted in bounties created), and top-50 leaderboards with
    resolved handles/pfps.
  - population.csv: the full per-wallet dataset, downloadable.
Open methodology: re-run any time to refresh. Definitions:
  - A bounty counts if created in 2026 (UTC) and not canceled.
  - Claims count if they sit on such a bounty.
  - ETH amounts are gross pots before the 2.5% protocol fee.
  - DEGEN-denominated bounties are counted separately, never in ETH sums.
Canceled bounties/claims are tallied separately so anyone can reconcile
our totals against raw on-chain counts that include them."""
import csv, json, os, random, urllib.request, urllib.error, concurrent.futures, time, sys
from collections import defaultdict

CHAINS = {"mainnet": (1, 90), "arbitrum": (120, 400), "base": (920, 1700)}  # ID ranges covering 2026, 404s skipped
Y2026 = (1767225600, 1798761600)  # 2026-01-01 .. 2027-01-01 UTC

# Completeness gate (added 2026-12-13 after a partial fetch overwrote a
# good snapshot: 627 -> 260 bounties). A 404 means "no such bounty";
# every other failure (429, timeout, 5xx) is retried with backoff and,
# if it still fails, counted. The new snapshot is refused (exit 1,
# previous files kept) if any key count drops >5% vs the existing
# snapshot, a chain disappears, or >2% of non-404 fetches failed.
MAX_DROP = 0.05
MAX_FAIL_RATE = 0.02

def fetch_json(url, retries=5):
    """Return parsed JSON, None on a genuine 404, raise after retries."""
    last = None
    for attempt in range(retries):
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 poidh-wrapped-2026 scan"})
        try:
            with urllib.request.urlopen(req, timeout=20) as r:
                return json.load(r)
        except urllib.error.HTTPError as e:
            if e.code == 404:
                return None
            last = e
            wait = float(e.headers.get("Retry-After") or 0) or (2 ** attempt)
        except Exception as e:  # timeout, connection reset, bad JSON...
            last = e
            wait = 2 ** attempt
        time.sleep(min(wait, 30) + random.uniform(0, 1))
    raise last

def fetch_bounty(job):
    chain, i = job
    try:
        d = fetch_json(f"https://poidh.xyz/{chain}/bounty/{i}/data")
    except Exception:
        return ("failed", chain, i, None)
    return ("ok", chain, i, d if d and d.get("id") else None)

def completeness_gate(out):
    """Refuse to overwrite a good snapshot with a partial one."""
    if not os.path.exists("population.json"):
        return
    try:
        old = json.load(open("population.json"))
    except Exception:
        return
    og, ng = old.get("global") or {}, out["global"]
    problems = []
    for k in ("bounties2026", "claims2026", "totalCreated2026", "wallets"):
        if og.get(k) and ng.get(k, 0) < og[k] * (1 - MAX_DROP):
            problems.append(f"{k} {og[k]} -> {ng.get(k)}")
    for chain, n in (og.get("byChain") or {}).items():
        if n and ng["byChain"].get(chain, 0) < n * (1 - MAX_DROP):
            problems.append(f"byChain.{chain} {n} -> {ng['byChain'].get(chain, 0)}")
    for k, n in (old.get("population") or {}).items():
        if n and out["population"].get(k, 0) < n * (1 - MAX_DROP):
            problems.append(f"population.{k} {n} -> {out['population'].get(k, 0)}")
    if problems:
        print("COMPLETENESS GATE: refusing to overwrite snapshot; "
              "counts dropped >5%: " + "; ".join(problems), file=sys.stderr)
        sys.exit(1)

def main():
    jobs = [(c, i) for c, (lo, hi) in CHAINS.items() for i in range(lo, hi + 1)]
    bounties, failed_jobs = [], []
    # 4 workers, not 8: poidh.xyz rate-limits bursts (429s failed run #4
    # on 2026-12-13); a slower first pass plus a gentle second pass over
    # only the failed ids lands far more than hammering harder.
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as ex:
        for status, chain, i, d in ex.map(fetch_bounty, jobs):
            if status == "failed":
                failed_jobs.append((chain, i))
            elif d:
                bounties.append(d)
    if failed_jobs:
        print(f"retrying {len(failed_jobs)} failed fetches slowly",
              file=sys.stderr)
        time.sleep(10)  # let any rate-limit window cool down
        still_failed = []
        with concurrent.futures.ThreadPoolExecutor(max_workers=2) as ex:
            for status, chain, i, d in ex.map(fetch_bounty, failed_jobs):
                if status == "failed":
                    still_failed.append((chain, i))
                elif d:
                    bounties.append(d)
        failed_jobs = still_failed
    failed = len(failed_jobs)
    print(f"fetched {len(bounties)} bounties, {failed} fetches failed "
          f"after retries (of {len(jobs)} ids probed)", file=sys.stderr)
    if failed > MAX_FAIL_RATE * len(jobs):
        print(f"COMPLETENESS GATE: {failed} failed fetches exceeds "
              f"{MAX_FAIL_RATE:.0%} of probed ids; keeping previous snapshot",
              file=sys.stderr)
        sys.exit(1)

    wallets = defaultdict(lambda: {"claims": 0, "wins": 0, "created": 0,
                                   "earnedWei": 0, "postedWei": 0})
    g = {"bounties2026": 0, "claims2026": 0, "completed": 0, "canceled": 0,
         "canceledClaims": 0, "degenBounties": 0, "open": 0,
         "paidWei": 0, "openWei": 0, "byChain": defaultdict(int),
         "byMonth": defaultdict(int)}
    for b in bounties:
        created = int(b.get("createdAt") or 0)
        if not (Y2026[0] <= created < Y2026[1]):
            continue
        chain = {1: "mainnet", 42161: "arbitrum", 8453: "base"}.get(b.get("chainId"), "?")
        is_eth = b.get("currency") == "eth"
        amt = int(b.get("amount") or 0) if is_eth else 0
        if b.get("isCanceled"):
            g["canceled"] += 1
            g["canceledClaims"] += len(b.get("claims") or [])
            continue
        g["bounties2026"] += 1
        g["byChain"][chain] += 1
        g["byMonth"][time.strftime("%Y-%m", time.gmtime(created))] += 1
        if not is_eth:
            g["degenBounties"] += 1
        iss = (b.get("issuer") or "").lower()
        if iss:
            wallets[iss]["created"] += 1
            wallets[iss]["postedWei"] += amt
        win = b.get("winningClaim")
        if win:
            g["completed"] += 1; g["paidWei"] += amt
        else:
            g["open"] += 1; g["openWei"] += amt
        for c in b.get("claims") or []:
            addr = (c.get("issuerAddress") or "").lower()
            if not addr:
                continue
            wallets[addr]["claims"] += 1
            g["claims2026"] += 1
            if win and c.get("claimId") == win.get("claimId"):
                wallets[addr]["wins"] += 1
                wallets[addr]["earnedWei"] += amt

    keys = ("claims", "wins", "created", "earnedWei", "postedWei")
    # Sixth board: sharpshooters — win rate (basis points, wins/claims)
    # among wallets with 10+ claims, so 1-for-1 wallets can't top it.
    for w in wallets.values():
        w["winRate"] = round(w["wins"] / w["claims"] * 10000) if w["claims"] >= 10 else 0
    dist = {k: sorted([w[k] for w in wallets.values() if w[k] > 0], reverse=True)
            for k in keys}
    dist["winRate"] = sorted([w["winRate"] for w in wallets.values()
                              if w["claims"] >= 10], reverse=True)

    # Leaderboards: top 50 per category, handles/pfps resolved once here
    # so the static app needs no extra requests to render them.
    boards = {}
    need_profiles = set()
    for k in keys:
        top = sorted(wallets.items(), key=lambda kv: -kv[1][k])[:50]
        boards[k] = [{"address": a, "value": w[k]} for a, w in top if w[k] > 0]
        need_profiles.update(e["address"] for e in boards[k])
    top = sorted(((a, w) for a, w in wallets.items() if w["claims"] >= 10),
                 key=lambda kv: (-kv[1]["winRate"], -kv[1]["wins"]))[:50]
    boards["winRate"] = [{"address": a, "value": w["winRate"],
                          "wins": w["wins"], "claims": w["claims"]}
                         for a, w in top]
    need_profiles.update(e["address"] for e in boards["winRate"])
    profiles = {}
    def fetch_profile(addr):
        try:
            d = fetch_json(f"https://poidh.xyz/account/{addr}/data")
        except Exception:
            d = None  # handle/pfp is decoration; never fail the scan for it
        p = (d or {}).get("profile") or {}
        return addr, {"handle": p.get("farcasterHandle") or p.get("twitterHandle") or p.get("name"),
                      "pfpUrl": p.get("pfpUrl")}
    with concurrent.futures.ThreadPoolExecutor(max_workers=8) as ex:
        for addr, prof in ex.map(fetch_profile, sorted(need_profiles)):
            profiles[addr] = prof
    for k in boards:
        for e in boards[k]:
            e.update(profiles.get(e["address"], {}))

    out = {"generatedAt": int(time.time()),
           "definitions": "Bounties created in 2026 (UTC), canceled excluded; "
                          "claims on those bounties; ETH gross before 2.5% fee; "
                          "DEGEN counted separately.",
           "global": {**g, "byChain": dict(g["byChain"]),
                      "byMonth": dict(sorted(g["byMonth"].items())),
                      "totalCreated2026": g["bounties2026"] + g["canceled"],
                      "wallets": len(wallets)},
           "population": {k: len(v) for k, v in dist.items()},  # winRate: wallets with 10+ claims
           "distributions": dist,
           "leaderboards": boards}
    completeness_gate(out)
    with open("population.json", "w") as f:
        json.dump(out, f)
    with open("population.csv", "w", newline="") as f:
        wr = csv.writer(f)
        wr.writerow(["address", "claims", "wins", "bounties_created",
                     "eth_earned_gross_wei", "eth_posted_wei"])
        for addr, w in sorted(wallets.items(), key=lambda kv: -kv[1]["claims"]):
            wr.writerow([addr, w["claims"], w["wins"], w["created"],
                         w["earnedWei"], w["postedWei"]])
    print(json.dumps({"global": out["global"], "population": out["population"],
                      "leaderboardTop": {k: v[:2] for k, v in boards.items()}}, indent=1))

if __name__ == "__main__":
    main()
