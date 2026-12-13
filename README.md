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
  images). Post/cast buttons open X/Farcaster composers; the OG image
  is a real static PNG naming bounty #1592 (per-wallet OG would need
  a server — this is a static site, so link previews show the same
  card for everyone; the downloadable/shareable PNG is per-wallet).
- **Honest limits**: population claims are counted on 2026-created bounties
  while your wrap counts claims created in 2026, so edge cases can differ
  by a hair. A failed pot fetch understates earned ETH rather than guessing.

## Run it

Static site, no build step: serve this folder (`python3 -m http.server`) or
deploy to GitHub Pages. Refresh the snapshot with
`python3 tools/scan_population.py`.

MIT licensed.

## The engine underneath (contract-state proof)

Your wrap numbers come from poidh.xyz live JSON, so they match your poidh
profile exactly, right now — including pre-v3 history poidh displays, and
excluding moderated/hidden items poidh doesn't show. No waiting for
tomorrow's snapshot: a claim submitted today is in your wrap today.

Underneath, `tools/scan_onchain.py` reads the **full PoidhV3 contract
state** on Ethereum (`0xE731…4232`), Arbitrum and Base (`0x5555…1719`,
verified on Sourcify, 2.5% fee) at pinned snapshot blocks: every bounty,
claim and participant struct, completeness-gated — the scan exits nonzero
if any id in `[0, counter)` is unaccounted for. Why state reads instead of
event logs: free public RPCs cap `eth_getLogs` at 50k blocks and refuse
archive ranges (Arbitrum spans ~120M blocks in 2026); contract state is
the same truth the logs wrote, readable in full. Outputs: `onchain.json`
(posted-vs-counted totals, integrity, contract-behaviour checks:
claim→bounty joins, accepted-claim consistency, participants-sum-equals-
pot, vote majority-of-cast, payout+fee=pot) and `reconcile.json` (top-50
active wallets, contract state vs poidh.xyz field by field, every
difference classified and published). A GitHub Action refreshes both
daily alongside the population scan.

Honest limits: contract state is v3-only and includes canceled/moderated
items, so it will differ from poidh.xyz where pre-v3 history or moderation
is involved — that difference is the point of the reconcile file, not a
bug we hide. Farcaster, honestly: cast sharing works, and the embed
meta + manifest (`.well-known/farcaster.json`) are served — but the
signed `accountAssociation` is **unsigned** because the owner has no
Farcaster account to sign it (and GitHub Pages project sites can't
serve `/.well-known` at a domain root). So this is **not** a verified
Farcaster mini-app and we don't claim otherwise.
