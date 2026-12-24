import { decoded } from "./decode.js";
import { length } from "./unicode.js";
import { encoder, type Model } from "./request.js";

export type Profile =
  keyof Model["limits"] | { allowBelow: number; blockAt: number };
export interface ScanOptions {
  profile?: Profile;
}
export interface AsyncOptions extends ScanOptions {
  signal?: AbortSignal;
  yieldBudgetMs?: number;
}
export interface ScanResult {
  action: "allow" | "check" | "block";
  score: number;
  profile: Profile;
  latencyMs: number;
  windowsScanned: number;
  matches: (ScanResult["span"] & {
    score: number;
    action: "check" | "block";
  })[];
  span: {
    startCodePoint: number;
    endCodePoint: number;
    startUtf16: number;
    endUtf16: number;
    excerpt: string;
  };
}
export interface Guard {
  scan(text: string, options?: ScanOptions): ScanResult;
  scanAsync(text: string, options?: AsyncOptions): Promise<ScanResult>;
}
function pause() {
  const { scheduler } = globalThis as typeof globalThis & {
    scheduler?: { yield?: () => Promise<void> };
  };
  return (
    scheduler?.yield?.() ??
    new Promise<void>((resolve) => setTimeout(resolve, 0))
  );
}
export function loadGuard(bytes: Uint8Array | ArrayBuffer): Guard {
  const model: Model = JSON.parse(new TextDecoder().decode(bytes));
  const scan = encoder(model);
  function* run(
    text: string,
    { profile = "balanced" }: ScanOptions = {},
  ): Generator<void, ScanResult> {
    const begin = performance.now();
    if (typeof profile === "string" && !Object.hasOwn(model.limits, profile))
      throw new RangeError("Invalid profile");
    const [lo, hi] =
      typeof profile === "string"
        ? model.limits[profile]
        : [profile.allowBelow, profile.blockAt];
    if (
      typeof lo !== "number" ||
      !Number.isFinite(lo) ||
      typeof hi !== "number" ||
      !Number.isFinite(hi) ||
      lo < 0 ||
      lo > hi ||
      hi > 1
    )
      throw new RangeError("Invalid thresholds");
    const original = yield* scan(text, lo);
    let { score, windowsScanned, start, end } = original;
    const { hits } = original;
    for (const payload of decoded(text)) {
      const local = yield* scan(payload.value, lo);
      windowsScanned += local.windowsScanned;
      if (local.score >= lo)
        hits.push({
          start: payload.start,
          end: payload.end,
          score: local.score,
        });
      if (local.score > score) {
        score = local.score;
        start = payload.start;
        end = payload.end;
      }
    }
    function range(start: number, end: number, points: number) {
      const excerpt = text.slice(start, end);
      return {
        startCodePoint: points,
        endCodePoint: points + length(excerpt),
        startUtf16: start,
        endUtf16: end,
        excerpt,
      };
    }
    let cursor = 0,
      points = 0;
    const matches: ScanResult["matches"] = [];
    for (const hit of hits.sort(
      (a, b) => a.start - b.start || a.end - b.end || b.score - a.score,
    )) {
      const last = matches.at(-1);
      if (last?.startUtf16 === hit.start && last.endUtf16 === hit.end) continue;
      points += length(text.slice(cursor, hit.start));
      cursor = hit.start;
      matches.push({
        ...range(hit.start, hit.end, points),
        score: hit.score,
        action: hit.score >= hi ? "block" : "check",
      });
      yield;
    }
    const span = range(start, end, length(text.slice(0, start)));
    return {
      action: score < lo ? "allow" : score >= hi ? "block" : "check",
      score,
      profile,
      windowsScanned,
      span,
      matches,
      latencyMs: performance.now() - begin,
    };
  }
  return {
    scan(text, options) {
      const work = run(text, options);
      let step = work.next();
      while (!step.done) step = work.next();
      return step.value;
    },
    async scanAsync(text, options = {}) {
      const { signal, yieldBudgetMs = 4 } = options;
      const work = run(text, options);
      let since = performance.now();
      while (true) {
        signal?.throwIfAborted();
        const step = work.next();
        if (step.done) return step.value;
        if (performance.now() - since >= yieldBudgetMs) {
          await pause();
          since = performance.now();
        }
      }
    },
  };
}
export async function loadGuardFromUrl(url: string | URL) {
  const response = await fetch(url);
  if (!response.ok) throw new Error(`Model fetch failed (${response.status})`);
  return loadGuard(await response.arrayBuffer());
}
