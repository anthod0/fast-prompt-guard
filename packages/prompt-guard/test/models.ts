import { loadGuard } from "fast-prompt-guard";
import base from "fast-prompt-guard/models/base.bin";
import tiny from "fast-prompt-guard/models/tiny.bin";

for (const model of [base, tiny] satisfies ArrayBuffer[]) {
  loadGuard(model);
}
