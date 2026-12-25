# fast-prompt-guard

**[Try the live demo →](https://guard.anthod.com/)**

Screen prompts and documents for injection in browsers, edge workers and Node.js with pure TypeScript and zero runtime dependencies. The **1.15 MB** `base` model scored **0.8763 macro ROC-AUC** across three public attack benchmarks, with an estimated **0.146 ms** median CPU latency per request. The **296 KB** `tiny` model scored **0.8761**.

![Macro ROC-AUC across the three attack benchmarks versus median CPU latency](./docs/benchmark-pareto.png)

[Benchmarks](docs/benchmark-public-2026.md)

## Detection scope

fast-prompt-guard screens **English text** for two kinds of prompt injection against software and workspace agents.

- **Direct** — Jailbreaks and instruction overrides in user prompts.
- **Indirect** — Instructions hidden in tool outputs, MCP tool descriptions and long documents.

It targets data exfiltration, unauthorized access, permission changes and destructive actions. Domain-specific transactions and physical device control are out of scope.

## Quick Start

```sh
npm install fast-prompt-guard
```

[Docs](https://guard.anthod.com/docs)

### Browser

Serve [base.bin](./packages/prompt-guard/dist/base.bin) at `/models/base.bin` and bundle this module with your app.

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

## Local Development

For a fresh checkout, stage the bundled models in the local `data/` directory before building.

```sh
mkdir -p data
cp packages/prompt-guard/dist/base.bin packages/prompt-guard/dist/tiny.bin data/
cd packages/prompt-guard
bun install --frozen-lockfile
bun run build
```

[MIT License](./LICENSE) · [LINUX DO Community](https://linux.do)
