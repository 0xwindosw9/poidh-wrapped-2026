// Share page: server-rendered og:image pointing at /api/og?w=… so X and
// Farcaster previews show the wallet's own card (archetype from the
// shared archetype.js via api/og.js — same code as the wrap). Humans
// get redirected into the wrap. Vercel production; GitHub Pages is
// the static mirror and keeps the static preview.
export const config = { runtime: "edge" };
export default function handler(req) {
  const url = new URL(req.url);
  const w = url.searchParams.get("w") || "";
  const og = `${url.origin}/api/og?w=${encodeURIComponent(w)}`;
  const dest = `/?w=${encodeURIComponent(w)}`;
  const html = `<!doctype html><html><head><meta charset="utf-8">
<title>poidh Wrapped 2026 — your year in proofs, ranked</title>
<meta property="og:title" content="poidh Wrapped 2026 — your year in proofs, ranked">
<meta property="og:description" content="Ranked against every proof hunter of 2026, percentile with the denominator shown. Built for poidh bounty #1592.">
<meta property="og:url" content="${url.origin}/share?w=${encodeURIComponent(w)}">
<meta property="og:image" content="${og}">
<meta name="twitter:card" content="summary_large_image">
<meta name="twitter:image" content="${og}">
<meta http-equiv="refresh" content="0;url=${dest}">
</head><body><a href="${dest}">Open your wrap →</a></body></html>`;
  return new Response(html, { headers: { "content-type": "text/html; charset=utf-8" } });
}
