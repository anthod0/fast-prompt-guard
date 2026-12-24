import { execFileSync } from "node:child_process";
import { readFileSync } from "node:fs";
import { brotliCompressSync, gzipSync } from "node:zlib";
function sizes(name, bytes) {
  console.log(
    name,
    bytes.length,
    gzipSync(bytes, { level: 9 }).length,
    brotliCompressSync(bytes).length,
  );
}
for (const name of ["index", "worker"])
  sizes(
    name,
    execFileSync("bun", [
      "build",
      "dist/" + name + ".js",
      "--target=browser",
      "--minify",
    ]),
  );
for (const name of ["base", "tiny"])
  sizes(name, readFileSync("dist/" + name + ".bin"));
