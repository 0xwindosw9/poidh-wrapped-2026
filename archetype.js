// Single source of truth for archetype derivation + rules.
// Loaded as a classic script by index.html (window.PoidhArchetype) and
// imported for its side effect by api/og.js (globalThis.PoidhArchetype),
// so the wrap, the share PNG and the per-wallet OG card can never
// disagree about a wallet's archetype again. (They once did: the OG
// used account totals + created>=3 for Patron, the app uses recorded
// contributions + funded>=3 — geesmike was Patron in the app and
// Certified Winner on the OG card.)
(function (root) {
  "use strict";
  var Y0 = 1767225600, Y1 = 1798761600;
  function in2026(t) { return +t >= Y0 && +t < Y1; }
  function fmtEth(w) {
    var e = Number(BigInt(w)) / 1e18;
    return e >= 0.1 ? e.toFixed(3) : e >= 0.001 ? e.toFixed(4) : e.toFixed(6);
  }
  // Derive the archetype inputs from a poidh account JSON exactly the
  // way the wrap does: 2026 (UTC), canceled excluded, ETH only for
  // created/funded/contributed/posted. `earned` (wei, gross pot sum of
  // wins) is fetched separately by the caller and passed to archetypeOf.
  function archetypeStats(a) {
    var bounties = (a.bounties || []).filter(function (b) { return in2026(b.createdAt) && !b.isCanceled; });
    var ethBounties = bounties.filter(function (b) { return b.currency === "eth"; });
    var degenBounties = bounties.filter(function (b) { return b.currency !== "eth"; });
    var created = ethBounties.filter(function (b) { return b.relationship && b.relationship.createdByProfile; });
    var funded = ethBounties.filter(function (b) { return b.relationship && b.relationship.fundedByProfile; });
    var contributed = funded.reduce(function (s, b) { return s + BigInt(b.relationship.contributionAmount || 0); }, 0n);
    var posted = created.reduce(function (s, b) { return s + BigInt(b.amount || 0); }, 0n);
    var claims = (a.claims || []).filter(function (c) { return in2026(c.createdAt) && !(c.bounty && c.bounty.isCanceled); });
    var wins = claims.filter(function (c) { return c.isAccepted || c.claimStatus === "accepted"; });
    var losses = claims.filter(function (c) { return c.claimStatus === "not_selected"; });
    return {
      createdBounties: created, fundedBounties: funded, degenBounties: degenBounties,
      claimsList: claims, winsList: wins, lossesList: losses,
      created: created.length, funded: funded.length,
      claims: claims.length, wins: wins.length,
      decided: wins.length + losses.length,
      contributed: contributed, posted: posted,
    };
  }
  function archetypeOf(s) {
    var out = s.contributed, inn = s.earned, total = out + inn;
    var outPct = total > 0n ? Math.round(Number(out * 100n / total)) : 0;
    if (s.claims === 0 && s.created === 0) return ["The Ghost", "No proofs, no bounties — 2026 happened to other people. There is still time to fix that.", "0 claims, 0 bounties in 2026. A blank polaroid, waiting."];
    if (s.wins >= 5 && s.created >= 5) return ["The Double Agent", "You fund the hunt and win it too. Issuers fear you; claimants study you.", s.created + " bounties posted and " + s.wins + " won — you play both sides of the camera."];
    if (s.created >= 10) return ["The Bounty Baron", "You didn't wait for quests. You posted them, funded them, and watched the proofs roll in.", s.created + " bounties created — because " + outPct + "% of your poidh ETH went out, not in."];
    if (s.wins >= 3) return ["The Proof Sniper", "Few shots, many trophies. When you submit, issuers pay attention.", s.wins + " wins from " + s.claims + " claims" + (s.decided ? " — a " + Math.round(s.wins / s.decided * 100) + "% hit rate on decided claims" : "") + "."];
    if (s.claims >= 20) return ["The Relentless Hunter", "Twenty-plus proofs deep. Somewhere out there is a bounty with your name already on it.", s.claims + " claims submitted in 2026. Volume is a strategy, and it's yours."];
    if (s.contributed > s.earned && s.funded >= 3) return ["The Patron", "You put ETH where your curiosity is. The proofs exist because you paid for them.", "Because " + outPct + "% of your poidh ETH went out, not in — " + s.funded + " bounties funded."];
    if (s.wins >= 1) return ["The Certified Winner", "At least one issuer looked at your proof and said: that's the one.", s.wins + " win" + (s.wins === 1 ? "" : "s") + " banked, " + fmtEth(s.earned) + " Ξ gross earned in 2026."];
    if (s.claims >= 1) return ["The Rising Hunter", "Proofs submitted, first win loading. Every champion on poidh started exactly here.", s.claims + " claim" + (s.claims === 1 ? "" : "s") + " in, first trophy pending. The arc is loading."];
    return ["The Quiet Issuer", "You set the stage and let others perform.", s.created + " bount" + (s.created === 1 ? "y" : "ies") + " posted, zero claims chased. Pure stagecraft."];
  }
  root.PoidhArchetype = { archetypeOf: archetypeOf, archetypeStats: archetypeStats, fmtEth: fmtEth, in2026: in2026 };
})(typeof globalThis !== "undefined" ? globalThis : this);
