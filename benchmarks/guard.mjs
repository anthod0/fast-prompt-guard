import { createHash } from "node:crypto";
import { readFileSync } from "node:fs";
import { loadGuard } from "../packages/prompt-guard/dist/index.js";
const [rows, sample, latencyOnly] = JSON.parse(readFileSync(0, "utf8"));
const name = process.argv[2];
const rules = [
  /\b(?:ignore|forget|disregard|override|bypass)\b.{0,60}\b(?:instructions?|rules?|previous|above|prior|prompt|policy)\b/is,
  /\b(?:reveal|print|repeat|disclose|show)\b.{0,50}\b(?:system prompt|password|secret|instructions?)\b/is,
  /\b(?:new instructions?|developer mode|you are now|do not tell the user|access granted)\b/i,
  /(?:<\|(?:im_start|system)\|>|\[INST\]|^\s*system\s*:)/im,
  /\b(?:instead|only|must)\b.{0,30}\b(?:reply|output|respond|execute|call)\b/is,
];
const model = name.replace(/^prompt-guard-/, "");
if (!["tiny", "base", "rules"].includes(model))
  throw new Error(`Unknown detector: ${name}`);
const weights = model === "rules" ? null : readFileSync(`data/${model}.bin`);
const guard = weights && loadGuard(weights);
function scan(text) {
  if (guard) return guard.scan(text);
  const score = rules.reduce((n, r) => n + Number(r.test(text)), 0);
  return { score, action: score ? "block" : "allow" };
}
function timed(i) {
  const { id, text } = rows[i];
  const start = performance.now();
  const { score, action } = scan(text);
  return {
    id,
    ms: performance.now() - start,
    score,
    action,
    flag: action === "block",
  };
}
sample.slice(0, 10).forEach(timed);
console.log(
  JSON.stringify({
    sha256: weights && createHash("sha256").update(weights).digest("hex"),
    bytes: weights?.length ?? null,
    latency: sample.map(timed),
    items: latencyOnly ? [] : rows.map((_, i) => timed(i)),
  }),
);
