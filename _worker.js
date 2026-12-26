// Cloudflare Pages edge router:
// - Redirects alias domains (lean-e.xerj.org, lean.xerj.org) -> https://leane.xerj.org (301)
// - Preserves _headers security/CORS/MIME/Link metadata on static assets from env.ASSETS

export default {
  async fetch(request, env) {
    const url = new URL(request.url);
    if (url.hostname === "lean-e.xerj.org" || url.hostname === "lean.xerj.org") {
      url.hostname = "leane.xerj.org";
      url.protocol = "https:";
      url.port = "";
      return Response.redirect(url.toString(), 301);
    }

    const res = await env.ASSETS.fetch(request);
    const out = new Response(res.body, res);
    out.headers.set("Access-Control-Allow-Origin", "*");
    out.headers.set("Access-Control-Allow-Methods", "GET, HEAD, OPTIONS");
    out.headers.set("X-Content-Type-Options", "nosniff");
    out.headers.set("Vary", "Accept");

    const p = url.pathname;
    if (p === "/" || p === "/index.html") {
      out.headers.set(
        "Link",
        '</llms.txt>; rel="alternate"; type="text/plain", </index.md>; rel="alternate"; type="text/markdown", </sitemap.xml>; rel="sitemap"; type="application/xml"'
      );
    } else if (p === "/index.md" || p.endsWith(".md")) {
      out.headers.set("Content-Type", "text/markdown; charset=utf-8");
    } else if (p === "/llms.txt") {
      out.headers.set("Content-Type", "text/plain; charset=utf-8");
    } else if (p === "/manifest.webmanifest") {
      out.headers.set("Content-Type", "application/manifest+json; charset=utf-8");
    } else if (p.endsWith(".mjs")) {
      out.headers.set("Content-Type", "application/javascript; charset=utf-8");
    } else if (p.startsWith("/dist/") && p.endsWith(".tar.gz")) {
      out.headers.set("Content-Type", "application/gzip");
      out.headers.set("Cache-Control", "public, max-age=86400");
    }
    return out;
  },
};
