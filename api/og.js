// Per-wallet OG card (1200x630 PNG) for the Vercel mirror.
// GitHub Pages cannot run this; until the repo is connected in Vercel
// the static og.png is the honest preview and share PNGs are in-browser.
import { ImageResponse } from "@vercel/og";
import React from "react";
export const config = { runtime: "edge" };
const h = React.createElement;
function archetype(s) {
  if (!s.claims && !s.created) return "The Ghost";
  if (s.wins >= 5 && s.created >= 5) return "The Double Agent";
  if (s.created >= 10) return "The Bounty Baron";
  if (s.wins >= 3) return "The Proof Sniper";
  if (s.claims >= 20) return "The Relentless Hunter";
  if (s.posted > s.earned && s.created >= 3) return "The Patron";
  if (s.wins >= 1) return "The Certified Winner";
  if (s.claims >= 1) return "The Rising Hunter";
  return "The Quiet Issuer";
}
export default async function handler(req) {
  const url = new URL(req.url);
  const w = (url.searchParams.get("w") || "").toLowerCase();
  let name = "your year in proofs", arch = "poidh Wrapped 2026", line = "ranked, denominator and all", pfp = null;
  try {
    if (/^0x[0-9a-f]{40}$/.test(w)) {
      const [acct, pop] = await Promise.all([
        fetch(`https://poidh.xyz/account/${w}/data`).then(r => r.json()),
        fetch(new URL("/population.json", url.origin)).then(r => r.json()),
      ]);
      const Y = [1767225600, 1798761600];
      const claims = (acct.claims || []).filter(c => +c.createdAt >= Y[0] && +c.createdAt < Y[1]);
      const wins = claims.filter(c => c.isAccepted).length;
      const created = (acct.bounties || []).filter(b => b.relationship?.createdByProfile).length;
      const dist = pop.distributions.claims, total = pop.population.claims;
      const rank = 1 + dist.filter(n => n > claims.length).length;
      const pct = Math.max(1, Math.round(rank / total * 100));
      arch = archetype({ claims: claims.length, wins, created,
        earned: acct.totals?.eth?.earned?.amountCrypto || 0,
        posted: acct.totals?.eth?.paid?.amountCrypto || 0 });
      name = acct.profile?.farcasterHandle || acct.profile?.twitterHandle || w.slice(0, 6) + "…" + w.slice(-4);
      line = claims.length ? `Top ${pct}% proof hunter — ranked #${rank} of ${total.toLocaleString()} claimants in 2026`
                           : "2026 happened to other people. There is still time.";
      pfp = acct.profile?.pfpUrl || null;
    }
  } catch (e) { /* fall through to generic card, never 500 a preview */ }
  return new ImageResponse(
    h("div", { style: { width: "1200px", height: "630px", display: "flex", flexDirection: "column",
        alignItems: "center", justifyContent: "center", background: "#0d0b08", color: "#f5ead9",
        fontFamily: "sans-serif", padding: "60px", textAlign: "center" } },
      pfp ? h("img", { src: pfp, width: 120, height: 120, style: { borderRadius: "50%" } }) : null,
      h("div", { style: { color: "#ffb224", letterSpacing: "6px", fontSize: 26, marginTop: 24 } },
        `2026 WRAPPED · ${name}`),
      h("div", { style: { fontSize: 92, fontWeight: 900, marginTop: 12 } }, arch),
      h("div", { style: { color: "#2ee6c8", fontSize: 38, marginTop: 18 } }, line),
      h("div", { style: { color: "#b8a88f", fontSize: 26, marginTop: 28 } },
        "poidh Wrapped 2026 — built for poidh bounty #1592")),
    { width: 1200, height: 630 });
}
