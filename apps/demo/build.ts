// Builds the static demo into dist/: bundles, page assets, staged model files and Brotli copies.
import { $ } from "bun";
import { cp, mkdir, readdir, rm } from "node:fs/promises";
import { join } from "node:path";
import { brotliCompressSync, constants } from "node:zlib";

const here = import.meta.dir;
const root = join(here, "../..");
const out = join(here, "dist");
const packageDist = join(root, "packages/prompt-guard/dist");

await $`bun run build`.cwd(join(root, "packages/prompt-guard")).quiet();
await rm(out, { recursive: true, force: true });
await mkdir(join(out, "models"), { recursive: true });

for (const name of ["base", "tiny"])
  await cp(join(packageDist, `${name}.bin`), join(out, "models", `${name}.bin`));

const base = await Bun.file(join(out, "models/base.bin")).json();
const result = await Bun.build({
  define: {
    __LIMITS__: JSON.stringify(base.limits.balanced),
  },
  entrypoints: [
    join(here, "src/main.ts"),
    join(here, "src/docs.ts"),
    join(here, "src/guard.worker.ts"),
  ],
  outdir: out,
  target: "browser",
  minify: true,
  naming: "[name].[ext]",
  tsconfig: join(here, "tsconfig.json"),
});
if (!result.success) {
  for (const log of result.logs) console.error(log);
  process.exit(1);
}
for (const file of [
  "index.html",
  "docs.html",
  "styles.css",
  "favicon.svg",
  "favicon.ico",
])
  await cp(join(here, "src", file), join(out, file));
for (const file of ["benchmark-overview.png", "benchmark-pareto.png"])
  await cp(join(root, "docs", file), join(out, file));

const template = await Bun.file(join(here, "src/benchmark.html")).text();
const report = await Bun.file(join(root, "docs/benchmark-public-2026.md")).text();
const html = new HTMLRewriter()
  .on('a[href^="../benchmarks/"]', {
    element(link) {
      const path = link.getAttribute("href")!.slice(3);
      link.setAttribute("href", `https://github.com/anthod0/fast-prompt-guard/blob/main/${path}`);
      link.setAttribute("target", "_blank");
      link.setAttribute("rel", "noopener noreferrer");
    },
  })
  .on("table", {
    element(table) {
      table.setAttribute("class", "data");
      table.before('<div class="table-wrap">', { html: true });
      table.after("</div>", { html: true });
    },
  })
  .on("img", {
    element(image) {
      const src = Bun.escapeHTML(image.getAttribute("src")!);
      image.setAttribute("class", "chart");
      image.before(`<a href="${src}">`, { html: true });
      image.after("</a>", { html: true });
    },
  })
  .transform(Bun.markdown.html(report));
await Bun.write(join(out, "benchmark.html"), template.replace("<!-- report -->", () => html));

// Standalone ES modules for the no-package example and reference patterns.
await mkdir(join(out, "runtime"));
for (const file of [
  "index",
  "request",
  "decode",
  "patterns",
  "unicode",
])
  await cp(join(packageDist, file + ".js"), join(out, "runtime", file + ".js"));

async function* files(dir: string): AsyncGenerator<string> {
  for (const entry of await readdir(dir, { withFileTypes: true })) {
    const path = join(dir, entry.name);
    if (entry.isDirectory()) yield* files(path);
    else yield path;
  }
}
for await (const path of files(out)) {
  const bytes = new Uint8Array(await Bun.file(path).arrayBuffer());
  const br = brotliCompressSync(bytes, {
    params: { [constants.BROTLI_PARAM_QUALITY]: 11 },
  });
  await Bun.write(path + ".br", br);
  console.log(
    path.slice(out.length + 1).padEnd(22),
    String(bytes.length).padStart(9),
    "raw",
    String(br.length).padStart(9),
    "br",
  );
}
await Bun.write(join(out, ".nojekyll"), "");

await Bun.write(join(out, "_headers"), "/models/*.bin\n  Content-Type: application/json; charset=utf-8\n");
