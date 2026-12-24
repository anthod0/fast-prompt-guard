import {
  loadGuardFromUrl,
  type AsyncOptions,
  type Guard,
  type ScanResult,
} from "./index.js";

type Message =
  | { id: number; type: "load"; url: string }
  | {
      id: number;
      type: "scan";
      text: string;
      options: Omit<AsyncOptions, "signal">;
    }
  | { id: number; type: "abort" };
type Reply = { id: number; result?: ScanResult; error?: string };

export function createWorkerHandler(send: (reply: Reply) => void) {
  let guard: Guard | undefined;
  const running = new Map<number, AbortController>();
  return async ({ data }: MessageEvent<Message>) => {
    const { id } = data;
    if (data.type === "abort") {
      running.get(id)?.abort();
      return;
    }
    try {
      if (data.type === "load") {
        guard = await loadGuardFromUrl(data.url);
        send({ id });
      } else {
        if (!guard) throw new Error("Model not loaded");
        const controller = new AbortController();
        running.set(id, controller);
        const result = await guard.scanAsync(data.text, {
          ...data.options,
          signal: controller.signal,
        });
        send({ id, result });
      }
    } catch (error) {
      send({ id, error: String(error) });
    } finally {
      running.delete(id);
    }
  };
}

export interface WorkerGuard {
  scanAsync(text: string, options?: AsyncOptions): Promise<ScanResult>;
  terminate(): void;
}
export async function loadGuardInWorker(
  worker: Worker,
  url: string | URL,
): Promise<WorkerGuard> {
  let next = 0,
    closed = false;
  const pending = new Map<number, (reply: Reply) => void>();
  function call(message: Message, signal?: AbortSignal) {
    return new Promise<ScanResult | undefined>((resolve, reject) => {
      signal?.throwIfAborted();
      if (closed) throw new Error("Worker terminated");
      const { id } = message;
      function abort() {
        pending.delete(id);
        reject(signal!.reason);
        worker.postMessage({ id, type: "abort" });
      }
      signal?.addEventListener("abort", abort, { once: true });
      pending.set(id, (reply) => {
        signal?.removeEventListener("abort", abort);
        if (reply.error) reject(new Error(reply.error));
        else resolve(reply.result);
      });
      try {
        worker.postMessage(message);
      } catch (error) {
        pending.delete(id);
        signal?.removeEventListener("abort", abort);
        reject(error);
      }
    });
  }
  function terminate() {
    closed = true;
    worker.terminate();
    for (const [id, finish] of pending)
      finish({ id, error: "Worker terminated" });
    pending.clear();
  }
  worker.onmessage = ({ data }: MessageEvent<Reply>) => {
    pending.get(data.id)?.(data);
    pending.delete(data.id);
  };
  worker.onerror = terminate;
  worker.onmessageerror = terminate;
  try {
    await call({ id: next++, type: "load", url: String(url) });
  } catch (error) {
    terminate();
    throw error;
  }
  return {
    async scanAsync(text, { signal, ...options } = {}) {
      const result = await call(
        { id: next++, type: "scan", text, options },
        signal,
      );
      return result!;
    },
    terminate,
  };
}
