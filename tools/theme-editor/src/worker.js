// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (c) 2026 bolagnaise. Serves the web theme editor (public/) on Cloudflare Workers.
export default {
  async fetch(request, env) {
    const res = await env.ASSETS.fetch(request);
    const out = new Response(res.body, res);
    out.headers.set("X-Content-Type-Options", "nosniff");
    out.headers.set("Referrer-Policy", "no-referrer");
    // The goggle web app opens from here and posts back, so keep opener links working.
    out.headers.set("Cross-Origin-Opener-Policy", "unsafe-none");
    return out;
  },
};
