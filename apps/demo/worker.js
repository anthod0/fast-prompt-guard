export default {
  async fetch(request, env) {
    const url = new URL(request.url);
    if (!/^\/models\/(base|tiny)\.bin$/.test(url.pathname) ||
        !["GET", "HEAD"].includes(request.method))
      return env.ASSETS.fetch(request);

    // Cloudflare can normalize Accept-Encoding before invoking the Worker.
    const accepted = request.cf?.clientAcceptEncoding ?? request.headers.get("accept-encoding") ?? "";
    const brotli = accepted.split(",").some((entry) => {
      const [encoding, quality] = entry.trim().toLowerCase().split(/\s*;\s*q=/);
      return encoding === "br" && (quality === undefined || Number(quality) > 0);
    });
    if (brotli) url.pathname += ".br";
    const asset = await env.ASSETS.fetch(new Request(url, request));
    const headers = new Headers(asset.headers);
    headers.set("Vary", "Accept-Encoding");
    if (brotli && (asset.ok || asset.status === 304)) {
      headers.set("Content-Type", "application/json; charset=utf-8");
      headers.set("Content-Encoding", "br");
      headers.append("Cache-Control", "no-transform");
    }
    return new Response(asset.body, { status: asset.status, headers, encodeBody: "manual" });
  },
};
