# poidh Wrapped 2026 — your year in proofs, ranked

Built for [poidh bounty #1592](https://poidh.xyz/base/bounty/1592).

Every other Wrapped tells you what *you* did. This one also tells you exactly
where you stand — **ranked #N of every** proof hunter, issuer and winner on
poidh in 2026, percentile with the denominator always shown. Swipe the story,
then scroll the dashboard: ranks with the rival above you, standout moments,
proof gallery, your social circle (favourite issuer, nemesis, winners of your
bounties), a public leaderboard, compare-any-rival, and receipts for every
stat down to the on-chain transaction.

## Routes

- `/` — your wrap (story + dashboard, `?w=wallet-or-ENS` deep link)
- `/all/` — the whole poidh year, month heatmap included
- `/leaderboard/` — every wallet ranked (`?w=0x…` highlights your row)
- `/vs/` — rival vs rival, ranks included
- `/method/` — definitions + contract-state proof + reconcile results

## How the data is pulled and counted

- **Your wrap**: `GET https://poidh.xyz/account/[address]/data` (public JSON,
  read-only, no sign-up, no wallet connection, nothing to sign). ENS names
  resolve via a public ENS resolver; deep links work as `?w=address-or-ENS`.
  Only activity created in **2026 (UTC)** on Ethereum mainnet, Arbitrum and
  Base counts. Canceled bounties are excluded everywhere.
- **ETH** is shown **gross** (full pot) with the after-fee amount alongside
  (poidh takes 2.5%). Contributed uses your recorded contribution per bounty;
  pots for wins are fetched per-bounty from
  `poidh.xyz/[chain]/bounty/[id]/data`. DEGEN-denominated activity is
  reported separately, never mixed into ETH sums. Win rate is decided-only.
- **The ranking**: `tools/scan_population.py` scans every bounty ID in the
  2026 ranges on all three chains via the same public JSON. A bounty counts
  if created in 2026 and **not canceled**; claims count if they sit on such
  a bounty. Canceled bounties/claims are tallied separately in the app's
  global wrap so totals reconcile against raw on-chain counts — we rank the
  year *as poidh displays it*, so moderated entries inflate nobody.
  Per-wallet distributions (claims, wins, bounties created, ETH earned,
  ETH posted) plus top-50 leaderboards in six categories (hunters, winners,
  issuers, earners, patrons, and sharpshooters — win % among wallets
  with 10+ claims) with resolved handles land in
  `population.json`; the full per-wallet dataset is `population.csv`.
  A GitHub Action re-runs the scan daily; the snapshot date is in the footer.
- **Ranks & ties**: rank = 1 + wallets strictly above you (ties share a
  rank). Percentile = rank ÷ population, shown as "top X%" only in the top
  half; denominators are always printed.
- **Share cards**: generated client-side on a canvas with your real pfp
  (1200×675 for X, 1080×1350 portrait), headline = your rank. The
  "Share PNG card…" button uses the Web Share API to attach the PNG
  file itself where the browser supports file sharing; otherwise it
  downloads the PNG and opens the X composer (X intents can't attach
  images). Post/cast/copy buttons share the Vercel production
  `/share?w=0x…` link, whose preview is the per-wallet dynamic OG card;
  the main link preview is the static `og.png` naming bounty #1592,
  hosted on Vercel.
- **Honest limits**: population claims are counted on 2026-created bounties
  while your wrap counts claims created in 2026, so edge cases can differ
  by a hair. A failed pot fetch understates earned ETH rather than guessing.

## Run it

No build step: production is Vercel (see below); locally serve this
folder (`python3 -m http.server`). Refresh the snapshot with
`python3 tools/scan_population.py`.

MIT licensed.

## The engine underneath (contract-state proof)

Your wrap numbers come from poidh.xyz live JSON, so they match your poidh
profile exactly, right now — including pre-v3 history poidh displays, and
excluding moderated/hidden items poidh doesn't show. No waiting for
tomorrow's snapshot: a claim submitted today is in your wrap today.

Underneath, `tools/scan_onchain.py` reads the **full PoidhV3 contract
state** on Ethereum (`0xE731…4232`), Arbitrum and Base (`0x5555…1719`,
verified on Sourcify, 2.5% fee) at pinned snapshot blocks via Multicall3:
every bounty, claim and participant struct, completeness-gated — the scan
exits nonzero if any id in `[0, counter)` is unaccounted for. Why state
reads instead of event logs: free public RPCs cap `eth_getLogs` at 50k
blocks and refuse archive ranges (Arbitrum spans ~120M blocks in 2026);
contract state is the same truth the logs wrote, readable in full.
A GitHub Action refreshes both scans daily alongside the population scan.

**Proof, latest complete run (snapshot 2026-12-13 UTC; numbers below are that snapshot — the daily bot refreshes the JSON, which is authoritative):**
[`onchain.json`](onchain.json) · [`reconcile.json`](reconcile.json)

- Posted to v3, all-time: **830 bounties / 6,480 claims**;
  `everyIdAccounted: true`, failures: none.
- Checks: claim→bounty joins **6,480/6,480** · accepted-claim consistency
  **516/516** · payout+fee=pot **516/516** · participants-sum=pot **89/89**.
  Vote majority-of-cast is **0/0, honestly not claimed**: the
  `bountyVotingTracker` state reads all-zero for every bounty at snapshot
  (not retained after resolution), so the vote rule cannot be re-verified
  from contract state.
- Reconcile: the 50 most active wallets, contract state vs poidh.xyz
  (like-for-like, v3 only) — **225/300 fields match exactly
  (75.0%)**, full denominator, no fields excluded. All 75 differences
  are published and classified in `reconcile.json`. Created/won match
  49/50 each; claimsSubmitted 31/50 (moderated claims state keeps,
  API hides — kept honest); ethEarnedNet 38/50.
  Funded/paid (29/50 each): Arbitrum comes from event logs
  (all-time incl. canceled, matching the API; official Arbitrum
  RPC serves 5M-block log ranges without a key) and mainnet from
  Etherscan V2 event logs via indexer key. Base stays
  contract-state fallback, honestly labelled in
  `reconcile.json`: Etherscan V2's free tier does not cover Base
  (chain 8453), and the Infura free-tier Base log scan was
  throttled ("Too Many Requests", -32005) in the latest run, so
  that chain fell back rather than publishing partial logs.
  State participants lose canceled/refunded history, hence the
  remaining funded/paid gap.
- Counted 2026 view (population snapshot, same day): **633 live bounties /
  5,909 claims / 1,432 wallets (1,348 claimants + issuers who never claimed)** — non-canceled, as poidh displays it.
  Posted-vs-counted both labelled; the gap is canceled (196 bounties,
  250 claims) + moderated/hidden items, not missing data.

Honest limits: contract state is v3-only and includes canceled/moderated
items, so it will differ from poidh.xyz where pre-v3 history or moderation
is involved — that difference is the point of the reconcile file, not a
bug we hide. Farcaster, honestly: cast sharing works, and the embed
meta + manifest (`.well-known/farcaster.json`) are served — but the
signed `accountAssociation` is **unsigned** because the owner has no
Farcaster account to sign it. The manifest points at the Vercel
production domain. So this is **not** a verified
Farcaster mini-app and we don't claim otherwise.


## Archetype distribution (snapshot 2026-12-13 UTC)

Across the 1,417 ranked wallets in the earlier 2026-12-13 `population.csv` snapshot (population has since grown to 1,432; distribution not yet recomputed), applying the wrap's
archetype rules (Patron approximated from posted-vs-earned in the open
dataset; Ghosts are not in the ranked population by definition):
Rising Hunter 73.4% · Certified Winner 14.5% · Quiet Issuer 5.1% ·
Proof Sniper 3.5% · Relentless Hunter 1.8% · Patron 1.3% ·
Bounty Baron 0.5%. Seven archetypes occur; the largest is 73%, and each
wallet's archetype is shown with the data reason it was assigned.

## Vercel production + GitHub Pages mirror

Production is on Vercel: https://poidh-wrapped-2026-five.vercel.app/
(no build command, output = repo root). `api/og.js` serves a per-wallet
1200×630 PNG (archetype + rank with denominator + pfp) and
`/share?w=0x…` injects that dynamic `og:image`, so link previews show
the wallet's own card. Archetype derivation and rules live in one
shared file, `archetype.js`, loaded by `index.html` and imported by
`api/og.js` — wrap, share PNG and OG card cannot disagree.
GitHub Pages (https://0xwindosw9.github.io/poidh-wrapped-2026/) is the
static mirror; its link preview is the static `og.png`, and the
in-browser share PNG is shared as an attached file there.

## Optional: indexer keys for full event-log reconcile

Arbitrum funded/paid/earned already come from event logs (no key
needed). Base + mainnet log history needs indexer keys because free
public RPCs cap `eth_getLogs` at 10–100 blocks. Set as GitHub Actions
secrets (never commit keys):

- `ANKR_API_KEY` — **primary for Base**: Ankr Freemium (free sign-in,
  no card), endpoint `rpc.ankr.com/base/<token>`, 3,000-block chunks,
  8 workers behind a global 10 req/s AIMD limiter (throttle halves +
  shared cooldown, 200 successes recover ×1.25; throttle never splits
  a chunk). Cold backfill ≈9,898 chunks ≈17 min, run in 10-minute
  budget slices with cache saves between slices.
- `INFURA_API_KEY` — Base fallback (10,000-block chunks, 0.45 req/s).
- `ETHERSCAN_API_KEY` — mainnet (its free tier denies Base).
- `TENDERLY_ACCESS_KEY` — honoured as a further Base fallback.

Checkpoint is an **interval cache**: coverage is the union of cached
ranges, only gaps are fetched, logs dedupe by
`(transactionHash, logIndex)` — switching provider/chunk size never
refetches covered blocks. **Completeness gate:** event-log numbers
publish only at 100% interval coverage; partial coverage stays
labelled contract-state fallback in `reconcile.json`. Reconcile also
publishes an **explained rate**: exact matches plus differences proven
per item by joining state claim/bounty IDs against the poidh.xyz API
lists (`hiddenItems` in `reconcile.json`) — moderated/hidden items
are proven, never trimmed to inflate the exact-match %.
