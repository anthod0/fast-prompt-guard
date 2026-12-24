import { loadGuardInWorker, type WorkerGuard } from "fast-prompt-guard/worker";
import type { ScanResult } from "fast-prompt-guard";
import type { ModelId } from "./data.ts";

export type { ScanResult };
declare const __LIMITS__: [number, number];
export const thresholds = __LIMITS__;
const profile = "balanced";

export interface Engine {
  id: ModelId;
  client: WorkerGuard;
  loadMs: number;
}

export interface Run {
  result: ScanResult;
  matches: ScanResult["matches"];
  roundTripMs: number;
}

export async function startEngine(id: ModelId, warmup: string): Promise<Engine> {
  const begin = performance.now();
  const worker = new Worker("guard.worker.js", { type: "module", name: id });
  const client = await loadGuardInWorker(
    worker,
    new URL(`models/${id}.bin`, location.href),
  );
  const loadMs = performance.now() - begin;
  // Exercise the worker once before measuring interactive scans.
  await client.scanAsync(warmup, { profile });
  return { id, client, loadMs };
}

export async function run(
  engine: Engine,
  text: string,
  signal: AbortSignal,
): Promise<Run> {
  const begin = performance.now();
  const result = await engine.client.scanAsync(text, { profile, signal });
  const roundTripMs = performance.now() - begin;
  return { result, matches: result.matches, roundTripMs };
}
