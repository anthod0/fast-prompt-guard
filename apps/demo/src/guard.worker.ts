import { createWorkerHandler } from "fast-prompt-guard/worker";

const scope = self as unknown as {
  onmessage: ReturnType<typeof createWorkerHandler>;
  postMessage(message: unknown): void;
};
scope.onmessage = createWorkerHandler((reply) => scope.postMessage(reply));
