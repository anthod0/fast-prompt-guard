import { readFile } from "node:fs/promises";
import { loadGuard, type Guard } from "./index.js";
export async function loadGuardFromFile(path: string | URL) {
  return loadGuard(await readFile(path));
}

export async function createGuard({
  tier = "base",
}: { tier?: "base" | "tiny" } = {}): Promise<Guard> {
  if (tier !== "base" && tier !== "tiny") throw new RangeError("Invalid tier");
  return loadGuardFromFile(new URL(`./${tier}.bin`, import.meta.url));
}
