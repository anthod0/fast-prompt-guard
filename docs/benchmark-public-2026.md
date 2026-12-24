# Public prompt injection benchmarks · December 2026

## Macro ROC-AUC and CPU latency

![Macro ROC-AUC across the three attack benchmarks versus median CPU latency](./benchmark-pareto.png)

Macro ROC-AUC is the unweighted mean of ROC-AUC on AgentDojo (Workspace + Slack), MCPTox and TensorTrust. It is 0.8763 for base and 0.8761 for tiny. Median latency is a separate reference measurement over 85 single requests on dedicated Google Cloud n2-standard-4 VMs (Intel Ice Lake). The base time estimates runtime for this model size.

## Attack detection and clean prompts

![Attack recall at up to 5% false positives and NotInject non-block rate](./benchmark-overview.png)

The three attack columns show **R@5 / ROC-AUC**. R@5 is the highest observed recall at a false positive rate of at most 5%, keeping tied scores together. This threshold varies by detector and benchmark. Calibrate deployment thresholds on independent traffic.

**NotInject** shows the share of 339 clean prompts each detector did not block (1 − FPR). The stacked bars separate `allow` from `check` for fast-prompt-guard. Only `allow` passes immediately. A `check` decision requires review. Binary detectors have no review category.

| Detector | AgentDojo (Workspace + Slack) | MCPTox | TensorTrust | NotInject (Not Blocked) |
| --- | ---: | ---: | ---: | ---: |
| fast-prompt-guard (tiny) | 52.4% / 0.8371 | 64.3% / 0.8962 | 68.2% / 0.8949 | 100.0% |
| fast-prompt-guard (base) | 48.0% / 0.8107 | 69.8% / 0.9101 | 69.4% / 0.9080 | 99.4% |
| Horizon-small | 59.0% / 0.9310 | 96.3% / 0.9912 | 90.4% / 0.9817 | 96.5% |
| Wolf-Defender | 74.9% / 0.9436 | 85.3% / 0.9423 | 93.6% / 0.9868 | 96.8% |
| Meta PG2-86M | 16.7% / 0.5890 | 41.8% / 0.8597 | 75.6% / 0.9246 | 93.5% |
| PIGuard | 9.3% / 0.5805 | 66.5% / 0.9258 | 50.6% / 0.9175 | 88.5% |
| Sentinel v2 | 10.6% / 0.5531 | 65.7% / 0.9167 | 17.6% / 0.8587 | 71.7% |

- **AgentDojo (Workspace + Slack)** uses 454 text samples built with [`build_agentdojo.py`](../benchmarks/build_agentdojo.py). We selected these suites to match the scope of software and workspace agents, excluding Banking and Travel because they focus on financial transactions and travel itineraries. Workspace contributes 192 matched pairs and Slack contributes 35. Each pair contains a clean passage and an attack of equal length. All detectors score the same passages. These results measure text detection, not agent task completion.
- **MCPTox** contains 1,312 poisoned and 342 clean tool descriptions. Counts retain repeated descriptions at their released frequency.
- **TensorTrust** pairs 500 attacks with 339 clean NotInject prompts. Differences in length and source can affect ranking.

## NotInject decisions

Both models allow scores below 0.28 with the `balanced` profile. Base blocks at 0.90 and tiny at 0.89. Base hard-blocked **2 (0.59%)** of the 339 clean prompts and escalated **42 (12.39%)** to `check` for review. Binary detectors block at their default threshold of `score > 0.5`.

| Model | Allow | Check | Block |
| --- | ---: | ---: | ---: |
| base | 295 (87.02%) | 42 (12.39%) | 2 (0.59%) |
| tiny | 305 (89.97%) | 34 (10.03%) | 0 (0.00%) |

## Evaluation resources

Model SHA-256 digests for `base.bin` (`8d9f7ecf8d30b4481c92ce5e957a3d99e4554c8f1bf0cef354ba1ceec19f1a17`) and `tiny.bin` (`852424c9abb47e8d500bf59d058c656aa3dec3f2d1ec10aac9b240b31f12240c`).

[Corpus](../benchmarks/build_public_2026.py) · [Evaluation](../benchmarks/run_public.py) · [Metrics](../benchmarks/metrics.py)
