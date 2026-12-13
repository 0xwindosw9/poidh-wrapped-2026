// Per-wallet OG card (1200x630 PNG) on the Vercel production mirror
// (https://poidh-wrapped-2026-five.vercel.app/); GitHub Pages is the
// static mirror with the static og.png preview.
// Archetype derivation + rules come from ../archetype.js — the exact
// code index.html runs — so this card always matches the wrap.
import { ImageResponse } from "@vercel/og";
import React from "react";
import "../archetype.js";
const { archetypeOf, archetypeStats } = globalThis.PoidhArchetype;
export const config = { runtime: "edge" };
const h = React.createElement;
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
      const stats = archetypeStats(acct);
      // Earned = gross pot sum of wins, fetched per bounty exactly as
      // the wrap does; a failed fetch understates rather than guesses.
      let earned = 0n;
      await Promise.all(stats.winsList.map(async c => {
        try {
          const d = await (await fetch(c.bounty.dataUrl)).json();
          if (d && d.currency === "eth") earned += BigInt(d.amount || 0);
        } catch (e) { /* understated, never invented */ }
      }));
      const dist = pop.distributions.claims, total = pop.population.claims;
      const rank = 1 + dist.filter(n => n > stats.claims).length;
      const pct = Math.max(1, Math.round(rank / total * 100));
      arch = archetypeOf({ ...stats, earned })[0];
      name = acct.profile?.farcasterHandle || acct.profile?.twitterHandle || acct.profile?.name
        || w.slice(0, 6) + "…" + w.slice(-4);
      line = stats.claims ? `Top ${pct}% proof hunter — ranked #${rank} of ${total.toLocaleString()} claimants in 2026`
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
