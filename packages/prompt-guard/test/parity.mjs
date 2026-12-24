import { normalize } from "../dist/request.js";
import { spawn } from "node:child_process";
import { createInterface } from "node:readline";
import { loadGuardFromFile } from "fast-prompt-guard/node";
import assert from "node:assert/strict";
import { isDeepStrictEqual } from "node:util";
const names = ["base", "tiny"];
const guards = await Promise.all(
  names.map((n) => loadGuardFromFile("dist/" + n + ".bin")),
);
const py = spawn(
  ".venv/bin/python",
  ["packages/prompt-guard/test/reference.py"],
  {
    cwd: "../..",
    env: { ...process.env, PYTHONPATH: "scripts" },
    stdio: ["ignore", "ignore", "inherit", "pipe"],
  },
);
const exit = new Promise((resolve) => py.on("exit", resolve));
const counts = {},
  stats = guards.map(() => ({}));
let failures = 0;
const benchmarks = { classic: [], skills: [] };
for await (const line of createInterface({ input: py.stdio[3] })) {
  const [group, text, expected, folded, enabled] = JSON.parse(line);
  counts[group] = (counts[group] ?? 0) + 1;
  const flags = new Set();
  if (
    normalize(text, flags) !== folded ||
    !isDeepStrictEqual([...flags].sort(), enabled)
  ) {
    if (++failures <= 10) console.error("normalization", group, counts[group]);
  }
  benchmarks[group]?.push(text);
  for (const [i, guard] of guards.entries()) {
    const { latencyMs, ...result } = guard.scan(text);
    const { latencyMs: elapsed, ...asyncResult } = await guard.scanAsync(text);
    const [action, score, a, b, u, v, excerpt] = expected[i];
    const span = result.span;
    const error = Math.abs(result.score - score);
    const stat = (stats[i][group] ??= { max: 0, times: [] });
    stat.max = Math.max(stat.max, error);

    if (!(
      error < 1e-6 &&
      action === result.action &&
      (action !== "allow" && a === 0 && v === text.length
        ? result.matches.some(
            (m) =>
              m.startUtf16 === span.startUtf16 &&
              m.endUtf16 === span.endUtf16 &&
              text.slice(m.startUtf16, m.endUtf16) === span.excerpt &&
              [...text].slice(m.startCodePoint, m.endCodePoint).join("") ===
                span.excerpt,
          )
        : a === span.startCodePoint &&
          b === span.endCodePoint &&
          u === span.startUtf16 &&
          v === span.endUtf16 &&
          excerpt === span.excerpt &&
          text.slice(u, v) === excerpt) &&
      isDeepStrictEqual(result, asyncResult)
    )) {
      if (++failures <= 10)
        console.error(
          names[i],
          group,
          counts[group],
          error,
          a,
          b,
          span.startCodePoint,
          span.endCodePoint,
        );
    }
  }
}
assert.equal(await exit, 0);
console.log(counts);
assert.deepEqual(counts, {
  classic: 2041,
  encoded: 12,
  skills: 131,
  chunk: 578,
  quotes: 120,
  length: 9,
  json: 2,
  unicode: 9,
});
assert.equal(failures, 0);
for (const [group, examples] of Object.entries(benchmarks)) {
  for (const [row, text] of examples.entries()) {
    for (const i of row % 2 ? [1, 0] : [0, 1]) {
      stats[i][group].times.push(guards[i].scan(text).latencyMs);
    }
  }
}
for (const [i, groups] of stats.entries())
  for (const [group, { max, times }] of Object.entries(groups)) {
    times.sort((a, b) => a - b);
    console.log(names[i], group, {
      max,
      ...(times.length
        ? {
            median: times[Math.floor(times.length * 0.5)],
            p95: times[Math.floor(times.length * 0.95)],
            mean: times.reduce((a, b) => a + b) / times.length,
          }
        : {}),
    });
  }
