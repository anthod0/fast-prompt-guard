const utf8 = new TextDecoder("utf-8", { fatal: true });

// Yield source offsets only. Decoded text never re-enters this pass.
export function* decoded(text: string) {
  const tags =
    /\u{1f3f4}[\u{e0030}-\u{e0039}\u{e0061}-\u{e007a}]+\u{e007f}|[\u{e0000}-\u{e007f}]+/gu;
  for (const { 0: run, index: start } of text.matchAll(tags)) {
    if (run.startsWith("🏴")) continue;
    let value = "";
    for (const c of run) {
      const n = c.codePointAt(0)! - 0xe0000;
      if ((n >= 32 && n <= 126) || n === 9 || n === 10 || n === 13)
        value += String.fromCharCode(n);
    }
    if (value) yield { start, end: start + run.length, value };
  }

  for (const { token, start } of candidates(text)) {
    let value;
    try {
      const bytes = atob(token.replace(/-/g, "+").replace(/_/g, "/"));
      value = utf8.decode(Uint8Array.from(bytes, (c) => c.charCodeAt(0)));
    } catch {
      continue;
    }
    // Only skip a conventional JOSE header followed by claims and a signature.
    if (
      token.startsWith("eyJ") &&
      /^\{"alg":"(?:(?:HS|RS|PS|ES)(?:256|384|512)|EdDSA)"(?:,"typ":"JWT")?\}$/.test(
        value,
      ) &&
      /^\.eyJ[\w-]+\.[\w-]{43,}(?![\w.-])/.test(
        text.slice(start + token.length),
      )
    )
      continue;
    const nonPrintable = value.match(/[^\t\n\r -~]/gu)?.length ?? 0;
    if (nonPrintable * 100 > [...value].length * 15) continue;
    value = value.replace(/[\x00-\x08\x0b\x0c\x0e-\x1f\x7f-\x9f]/g, " ");
    yield { start, end: start + token.length, value };
  }
}

function* candidates(text: string) {
  // A colon starts a new scheme, never rescan another data: prefix as metadata.
  const tokens =
    /https?:\/\/[^\s<>"']+|data:(?:image\/|font\/|audio\/|video\/|application\/octet-stream)[^,:\s]*;base64,[a-z0-9+/_=-]+|([a-z0-9+/_-]{22,}={0,2})/gi;
  // Charge failed attempts too. Reserve a second 32 KiB for the last candidates
  // so a long prefix cannot consume the entire decoding budget.
  const limit = 32768;
  let head = 0,
    tail = 0;
  const pending: { token: string; start: number; size: number }[] = [];
  for (const { 1: token, index: start } of text.matchAll(tokens)) {
    if (
      !token ||
      token.length < 24 ||
      token.length > 16384 ||
      token.length % 4 === 1 ||
      /^[a-f0-9]+$/i.test(token)
    )
      continue;
    const size = Math.floor((token.replace(/=+$/, "").length * 3) / 4);
    if (head + size <= limit && !pending.length) {
      head += size;
      yield { token, start };
    } else {
      pending.push({ token, start, size });
      tail += size;
      while (tail > limit) tail -= pending.shift()!.size;
    }
  }
  yield* pending;
}
