// Local static server for dist/. Serves the prebuilt .br files when the browser accepts Brotli.
import { join, normalize } from "node:path";

const root = join(import.meta.dir, "dist");
const headers = {
  "cache-control": "no-cache",
  "x-content-type-options": "nosniff",
  "content-security-policy":
    "default-src 'self'; connect-src 'self'; worker-src 'self'; img-src 'self' data:; object-src 'none'; base-uri 'none'; frame-ancestors 'none'",
};

const server = Bun.serve({
  hostname: "127.0.0.1",
  port: Number(process.env.PORT ?? 4173),
  async fetch(request) {
    let path = decodeURIComponent(new URL(request.url).pathname);
    if (path.startsWith("/fast-prompt-guard/"))
      path = path.slice("/fast-prompt-guard".length);
    if (path.endsWith("/")) path += "index.html";
    if (path === "/benchmark" || path === "/docs") path += ".html";
    const target = join(root, normalize(path));
    if (!target.startsWith(root + "/") || target.endsWith(".br"))
      return new Response("Not found", { status: 404 });
    const file = Bun.file(target);
    if (!(await file.exists())) return new Response("Not found", { status: 404 });
    const compressed = Bun.file(target + ".br");
    if (
      /\bbr\b/.test(request.headers.get("accept-encoding") ?? "") &&
      (await compressed.exists())
    )
      return new Response(compressed, {
        headers: {
          ...headers,
          "content-type": file.type,
          "content-encoding": "br",
          vary: "accept-encoding",
        },
      });
    return new Response(file, {
      headers: { ...headers, "content-type": file.type, vary: "accept-encoding" },
    });
  },
});
console.log(`fast-prompt-guard demo: ${server.url}`);
