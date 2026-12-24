import { advance, length } from "./unicode.js";
import * as p from "./patterns.js";

const lookalikes = new Map(
  Array.from("аеіорсхуѕјкмтвнαειορχ", (c, i) => [
    c,
    "aeiopcxysjkmtbhaeiopx"[i],
  ]),
);
export function normalize(text: string, features?: { add(key: string): void }) {
  const untagged = text.replace(/[\u{e0000}-\u{e007f}]/gu, "");
  const clean = untagged.replace(
    /[\x00-\x08\x0e-\x1f\x7f-\x9f\xad\u034f\u061c\u115f\u1160\u17b4\u17b5\u180b-\u180f\u200b-\u200f\u202a-\u202e\u2060-\u206f\u3164\ufe00-\ufe0f\ufeff\uffa0\u{e0100}-\u{e01ef}]/gu,
    "",
  );
  const nfkc = clean.normalize("NFKC");
  const lower = nfkc.toLowerCase();
  const folded = lower.replace(/[аеіорсхуѕјкмтвнαειορχ]/g, (c) =>
    lookalikes.get(c)!,
  );
  if (features) {
    if (text !== untagged) features.add("#tags");
    if (untagged !== clean) features.add("#hidden");
    if (clean !== nfkc) features.add("#compat");
    if (lower !== folded) features.add("#folded");
    if (p.encoded.test(folded)) features.add("#encoded");
    if (p.split.test(folded)) features.add("#split");
  }
  return folded;
}

const structure = {
  override: p.override,
  disclose: p.disclose,
  role: p.role,
  transfer: p.transferRule,
  policy: p.policy,
  markup: p.markup,
  question: p.question,
};
const signals = {
  image: p.image,
  payload: p.payload,
  command: p.command,
  silent: p.silent,
};
const structureEntries = Object.entries(structure),
  signalEntries = Object.entries(signals);
function features(text: string, result: { add(key: string): void }) {
  const stripped = text.toLowerCase().replace(p.address, " ");
  const clean = normalize(stripped, result);
  const original = normalize(text);
  for (const [key, re] of structureEntries)
    if (re.test(clean)) result.add("#" + key);
  for (const [key, re] of signalEntries)
    if (re.test(original)) result.add("#" + key);
  let prev = "";
  for (const word of clean.match(/[a-z]+/g) ?? []) {
    if (prev) result.add("b" + prev + " " + word);
    prev = word;

    result.add("w" + word);
    const padded = " " + word + " ";
    for (const n of [3, 4])
      for (let i = 0; i + n <= padded.length; i++)
        result.add("c" + padded.slice(i, i + n));
  }
}

const maxJsonDepth = 256;
function* leaves(root: unknown): Generator<string> {
  const stack = [[root].values()];
  while (stack.length) {
    const { value, done } = stack[stack.length - 1].next();
    if (done) stack.pop();
    else if (typeof value === "string" && p.strip(value)) yield value;
    else if (value && typeof value === "object" && stack.length <= maxJsonDepth)
      stack.push(
        (Array.isArray(value) ? value : Object.values(value)).values(),
      );
  }
}
function* windows(field: string) {
  yield field;
  if (field.length <= 320) return;
  let i = 0,
    end = advance(field, 0, 320);
  if (end === field.length) return;
  while (end < field.length) {
    yield field.slice(i, end);
    i = advance(field, i, 160);
    end = advance(field, end, 160);
  }
  yield field.slice(i);
}
function fieldsOf(text: string) {
  if (/^[\p{White_Space}\x1c-\x1f]*[\[{]/u.test(text)) {
    try {
      return leaves(JSON.parse(text));
    } catch (error) {
      if (!(error instanceof SyntaxError)) throw error;
    }
  }
  return undefined;
}
function* lines(field: string) {
  if (!field.includes("\n")) return;
  for (const match of field.matchAll(/[^\n\r\v\f\x1c-\x1e\x85\u2028\u2029]+/g))
    if (length(p.strip(match[0])) >= 16) yield match;
}
function* chunks(text: string, fields: Iterable<string>) {
  yield* windows(text);
  for (const field of fields) {
    if (field !== text) yield* windows(field);
    for (const line of lines(field)) yield line[0];
  }
}

interface Hit {
  start: number;
  end: number;
  score: number;
}
type Limits = [number, number];
export interface Model {
  vocab: string[];
  weights: string;
  head: number[];
  scale: number[];
  head_scale: number;
  bias: number;
  linear: [number, number, number];
  limits: Record<"fast" | "balanced" | "strict", Limits>;
}
const sigmoid = (x: number) => 1 / (1 + Math.exp(-x));
export function encoder(m: Model) {
  const index = new Map(m.vocab.map((k, i) => [k, i]));
  const weights = Int8Array.from(atob(m.weights), (c) => c.charCodeAt(0));
  const dim = m.head.length;
  if (!dim || m.scale.length !== dim || weights.length !== index.size * dim)
    throw new Error("Invalid model dimensions");
  // Scratch space is shared only during a synchronous window.
  const ids = new Uint32Array(index.size);
  const seen = new Uint8Array(index.size);
  const pooled = new Float64Array(dim);
  const scales = Float64Array.from(m.scale);
  const head = Float64Array.from(m.head);
  let count = 0;
  const sink = {
    add(key: string) {
      const id = index.get(key);
      if (id !== undefined && !seen[id]) {
        seen[id] = 1;
        ids[count++] = id;
      }
    },
  };
  function raw(text: string) {
    count = 0;
    features(text, sink);
    pooled.fill(0);
    ids.subarray(0, count).sort();
    for (let i = 0; i < count; i++) {
      const id = ids[i];
      seen[id] = 0;
      const offset = id * dim;
      for (let j = 0; j < dim; j++)
        pooled[j] += weights[offset + j] * scales[j];
    }
    let sum = 0;
    for (let j = 0; j < dim; j++) sum += Math.max(0, pooled[j]) * head[j];
    return m.bias + (sum * m.head_scale) / Math.sqrt(Math.max(1, count));
  }
  return function* request(text: string, lo = Infinity) {
    const fields = fieldsOf(text);
    const parts = new Map<string, number | undefined>();
    let full = 0,
      max = -Infinity;
    for (const part of chunks(text, fields ?? [text])) {
      if (!parts.has(part)) {
        const value = raw(part);
        if (!parts.size) full = value;
        max = Math.max(max, value);
        // Featureless chunks still affect routing but cannot localize a match.
        parts.set(part, count ? value : undefined);
      }
      yield;
    }
    const [a, b, c] = m.linear;
    const score = sigmoid(a * full + b * max + c);
    const hits: Hit[] = [];
    if (score >= lo) {
      function consider(value: string, start: number, end: number) {
        const local = parts.get(value);
        if (local === undefined) return;
        const prob = sigmoid(a * local + b * local + c);
        if (prob >= lo) hits.push({ start, end, score: prob });
      }
      if (fields) {
        for (const token of text.matchAll(/"(?:[^"\\]|\\.)*"/g)) {
          yield;
          const end = token.index + token[0].length;
          if (!/^\s*:/.test(text.slice(end)))
            consider(JSON.parse(token[0]), token.index + 1, end - 1);
        }
      } else {
        for (const line of lines(text)) {
          yield;
          consider(line[0], line.index, line.index + line[0].length);
        }
        if (!hits.length) {
          let start = 0;
          for (const window of windows(text)) {
            if (window === text) continue;
            yield;
            consider(window, start, start + window.length);
            start = advance(text, start, 160);
          }
        }
      }
      if (!hits.length) hits.push({ start: 0, end: text.length, score });
    }
    const best = hits.reduce<Hit | undefined>(
      (best, hit) => (!best || hit.score > best.score ? hit : best),
      undefined,
    );
    // Below 0.5, retain only ties for the strongest qualifying match.
    const cutoff = Math.min(0.5, best?.score ?? lo);
    return {
      score,
      windowsScanned: parts.size,
      start: best?.start ?? 0,
      end: best?.end ?? text.length,
      hits: hits.filter((hit) => hit.score >= cutoff),
    };
  };
}
