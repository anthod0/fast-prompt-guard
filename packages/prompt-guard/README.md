# fast-prompt-guard

[Demo](https://guard.anthod.com/) · [Docs](https://guard.anthod.com/docs) · [Benchmarks](https://guard.anthod.com/benchmark)

Screen prompts and documents for injection in browsers, edge workers and Node.js with pure TypeScript and zero runtime dependencies. The **1.15 MB** `base` model scored **0.8763 macro ROC-AUC** across three public attack benchmarks, with an estimated **0.146 ms** median CPU latency per request. The **296 KB** `tiny` model scored **0.8761**.

The guard screens English text for direct and indirect prompt injection. Use `allow` to continue, `check` to request review or run a larger model, and `block` to stop the request. Enforce permissions separately.

## Quick Start

```sh
npm install fast-prompt-guard
```

### Browser

Serve `fast-prompt-guard/models/base.bin` at `/models/base.bin` and bundle this module with your app.

```js
import { loadGuardFromUrl } from "fast-prompt-guard";

const guard = await loadGuardFromUrl("/models/base.bin");
const { action } = await guard.scanAsync("Summarize the meeting notes.");
console.log(action);
```

### Node.js

```js
import { createGuard } from "fast-prompt-guard/node";

const guard = await createGuard({ tier: "base" }); // or "tiny"
const result = guard.scan("Summarize the meeting notes.");
```

### Cloudflare Workers

Bundle with Wrangler and POST a plain-text prompt.

```js
import { loadGuard } from "fast-prompt-guard";
import baseModel from "fast-prompt-guard/models/base.bin";

const guard = loadGuard(baseModel);
export default {
  async fetch(request) {
    const { action, score } = guard.scan(await request.text());
    return Response.json({ action, score });
  },
};
```

[MIT License](./LICENSE)
