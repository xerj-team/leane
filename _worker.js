// Legacy LeanE domains (leane.xerj.org, lean.xerj.org, lean-e.xerj.org) -> canonical https://leant.org (301)
export default {
  async fetch(request) {
    const src = new URL(request.url);
    const dst = new URL(src.pathname + src.search, "https://leant.org");
    return Response.redirect(dst.toString(), 301);
  },
};
