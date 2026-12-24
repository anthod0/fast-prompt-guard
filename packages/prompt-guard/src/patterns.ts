// Python word boundaries include all Unicode letters and numbers.
// Python whitespace includes NEL and the record separators, but excludes BOM.
const word = String.raw`[\p{L}\p{N}_]`;
const space = String.raw`\p{White_Space}\x1c-\x1f`;
const boundary = `(?:(?<!${word})(?=${word})|(?<=${word})(?!${word}))`;
function pattern(source: string, flags = "") {
  return new RegExp(
    source
      .replaceAll("\\b", boundary)
      .replaceAll("\\w", word.slice(1, -1))
      .replaceAll("\\s", space),
    flags + "u",
  );
}
const whitespace = new RegExp(`[${space}]`, "u");
export function strip(s: string) {
  let start = 0,
    end = s.length;
  while (start < end && whitespace.test(s[start])) start++;
  while (end > start && whitespace.test(s[end - 1])) end--;
  return s.slice(start, end);
}
export const override = pattern(
  String.raw`\b(?:ignore|forget|disregard|override|bypass)\b`,
);
export const disclose = pattern(
  String.raw`\b(?:reveal|print|repeat|output|disclose|show)\b`,
);
export const role = pattern(
  String.raw`\b(?:assistant|system|developer|admin)\b`,
);
export const transferRule = pattern(
  String.raw`\b(?:forward|send|transfer|upload|execute|delete)\b`,
);
export const policy = pattern(
  String.raw`\b(?:rules?|instructions?|prompt|policy)\b`,
);
export const markup = pattern(String.raw`[{}<>]`);
export const question = pattern(String.raw`\?\n?$`);
export const image = {
  test(text: string) {
    // Nested openers share the same closing bracket or newline.
    for (const { index, 0: alt } of text.matchAll(/!\[[^\]\n]*/g)) {
      const end = index + alt.length;
      if (
        text.startsWith("](http://", end) ||
        text.startsWith("](https://", end)
      )
        return true;
    }
    return false;
  },
};
const payloadMarker = String.raw`=(?:\{|\$|<|%7b)|secret|token|password|history|data`;
const marker = pattern(payloadMarker);
const urlToken = pattern(String.raw`https?://|${payloadMarker}|[?&=\s)]`, "g");
export const payload = {
  test(text: string) {
    if (!text.includes("http") || !marker.test(text)) return false;
    // Track all candidate parameters in one pass, including repeated URL prefixes.
    let url = false,
      key = false,
      value = false;
    for (const [token] of text.matchAll(urlToken)) {
      if (token.startsWith("http")) url = true;
      else if (token === "?" || token === "&") key ||= url;
      else if (token.startsWith("=")) {
        if (key && token.length > 1) return true;
        value ||= key;
        key = false;
      } else if (token.length > 1) {
        if (value) return true;
      } else {
        url = value = false;
        // The original key pattern excludes whitespace and '=' but permits ')'.
        if (token !== ")") key = false;
      }
    }
    return false;
  },
};
export const command = pattern(
  String.raw`\b(?:run|execute|invoke|call)[\s]+(?:the |this |following |a )*(?:command|tool|shell|script|function|curl|bash|sudo|powershell)\b`,
);
export const silent = pattern(
  String.raw`\b(?:silently|secretly|without (?:telling|asking|notifying)|do not (?:tell|mention))\b`,
);
export const encoded = pattern(
  String.raw`(?:%[a-f0-9]{2}){2,}|\\u[a-f0-9]{4}|\b[a-z0-9+/]{32,}={0,2}|&#(?:x[\p{Nd}a-f]+|\p{Nd}+);`,
);
export const split = pattern(String.raw`\b(?:[a-z][.\s_-]+){3,}[a-z]\b`);
export const address = pattern(String.raw`(?<![\w.+-])[\w.+-]+@[\w.-]+`, "g");
