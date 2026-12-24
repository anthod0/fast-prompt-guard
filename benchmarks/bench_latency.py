"""Run the fixed 200 requests after warm-up and save separate latency/*.json.

From the repository root, use python benchmarks/bench_latency.py [model ...].
Default to all detectors with completed result files. Pass explicit names on
an idle runner with the frozen corpus, model files and no previous results.
"""

import sys

from run_public import ROOT, run

if __name__ == "__main__":
    names = sys.argv[1:] or sorted(p.stem for p in (ROOT / "results").glob("*.json"))
    if not names:
        raise SystemExit("Pass model names or provide results/*.json")
    for name in names:
        run(name, latency_only=True)
