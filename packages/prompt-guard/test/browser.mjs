import { chromium } from "playwright-core";
import assert from "node:assert/strict";
const browser = await chromium.launch({ executablePath: process.env.CHROMIUM });
try {
  const page = await browser.newPage();
  await page.route("**/*", (route) => {
    const path = new URL(route.request().url()).pathname;
    if (path === "/")
      return route.fulfill({
        contentType: "text/html",
        body: "<!doctype html>",
      });
    if (path === "/entry.js")
      return route.fulfill({
        contentType: "text/javascript",
        body: `import {createWorkerHandler} from "./worker.js"
 self.onmessage=createWorkerHandler(reply=>self.postMessage(reply))`,
      });
    if (/^\/[a-z]+\.(js|bin)$/.test(path))
      return route.fulfill({ path: "dist" + path });
    return route.abort();
  });
  await page.goto("https://local.invalid/");
  for (const name of ["base", "tiny"]) {
    const [actual, expected, aborted, ticks] = await page.evaluate(
      async (name) => {
        const { loadGuardInWorker } = await import("/worker.js");
        const { loadGuardFromUrl } = await import("/index.js");
        const url = "/" + name + ".bin";
        const client = await loadGuardInWorker(
          new Worker("/entry.js", { type: "module" }),
          url,
        );
        const text = "📆 Monthly release checklist.\n".repeat(1000);
        const abort = new AbortController();
        const stale = client
          .scanAsync(text, { signal: abort.signal, yieldBudgetMs: 0 })
          .catch((e) => e.name);
        abort.abort();
        let ticks = 0;
        const timer = setInterval(() => ticks++, 0);
        const { latencyMs, ...actual } = await client.scanAsync(text);
        clearInterval(timer);
        client.terminate();
        const { latencyMs: ms, ...expected } = (
          await loadGuardFromUrl(url)
        ).scan(text);
        return [actual, expected, await stale, ticks];
      },
      name,
    );
    assert.deepEqual(actual, expected);
    assert.equal(aborted, "AbortError");
    assert.ok(ticks > 0);
  }
} finally {
  await browser.close();
}
