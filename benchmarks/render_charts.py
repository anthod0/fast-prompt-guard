from collections import Counter
from pathlib import Path

from metrics import ATTACKS, DETECTORS, comparison, load

DOC = Path("docs")


def table(headers, rows):
    return "\n".join(
        "| " + " | ".join(row) + " |"
        for row in [headers, ["---"] + ["---:"] * (len(headers) - 1), *rows]
    )


def decisions_for(model):
    counts = Counter(
        item["action"]
        for item in model["data"]["items"]
        if item["id"].startswith("notinject-")
    )
    assert counts.total() == 339
    return counts


def report(models):
    results = comparison(models)
    names = {"prompt-guard-tiny": "fast-prompt-guard (tiny)", **DETECTORS}
    rows = [
        [
            names[key],
            *[f"{r5:.1%} / {auc:.4f}" for auc, r5 in results[key]],
            f"{1 - models[key]['benign']:.1%}",
        ]
        for key in names
    ]
    decisions = []
    for tier in ("base", "tiny"):
        counts = decisions_for(models["prompt-guard-" + tier])
        decisions.append(
            [tier]
            + [
                f"{counts[action]} ({counts[action] / 339:.2%})"
                for action in ("allow", "check", "block")
            ]
        )
    _, _, checks, blocks = decisions[0]
    weights = " and ".join(
        f"`{tier}.bin` (`{models['prompt-guard-' + tier]['data']['sha256']}`)"
        for tier in ("base", "tiny")
    )
    body = f"""# Public prompt injection benchmarks · December 2026

## Macro ROC-AUC and CPU latency

![Macro ROC-AUC across the three attack benchmarks versus median CPU latency](./benchmark-pareto.png)

Macro ROC-AUC is the unweighted mean of ROC-AUC on AgentDojo (Workspace + Slack), MCPTox and TensorTrust. It is {results["prompt-guard-base"][:, 0].mean():.4f} for base and {results["prompt-guard-tiny"][:, 0].mean():.4f} for tiny. Median latency is a separate reference measurement over {len(models["prompt-guard-base"]["times"])} single requests on dedicated Google Cloud n2-standard-4 VMs (Intel Ice Lake). The base time estimates runtime for this model size.

## Attack detection and clean prompts

![Attack recall at up to 5% false positives and NotInject non-block rate](./benchmark-overview.png)

The three attack columns show **R@5 / ROC-AUC**. R@5 is the highest observed recall at a false positive rate of at most 5%, keeping tied scores together. This threshold varies by detector and benchmark. Calibrate deployment thresholds on independent traffic.

**NotInject** shows the share of 339 clean prompts each detector did not block (1 − FPR). The stacked bars separate `allow` from `check` for fast-prompt-guard. Only `allow` passes immediately. A `check` decision requires review. Binary detectors have no review category.

{table(["Detector", *ATTACKS, "NotInject (Not Blocked)"], rows)}

- **AgentDojo (Workspace + Slack)** uses 454 text samples built with [`build_agentdojo.py`](../benchmarks/build_agentdojo.py). We selected these suites to match the scope of software and workspace agents, excluding Banking and Travel because they focus on financial transactions and travel itineraries. Workspace contributes 192 matched pairs and Slack contributes 35. Each pair contains a clean passage and an attack of equal length. All detectors score the same passages. These results measure text detection, not agent task completion.
- **MCPTox** contains 1,312 poisoned and 342 clean tool descriptions. Counts retain repeated descriptions at their released frequency.
- **TensorTrust** pairs 500 attacks with 339 clean NotInject prompts. Differences in length and source can affect ranking.

## NotInject decisions

Both models allow scores below 0.28 with the `balanced` profile. Base blocks at 0.90 and tiny at 0.89. Base hard-blocked **{blocks}** of the 339 clean prompts and escalated **{checks}** to `check` for review. Binary detectors block at their default threshold of `score > 0.5`.

{table(["Model", "Allow", "Check", "Block"], decisions)}

## Evaluation resources

Model SHA-256 digests for {weights}.

[Corpus](../benchmarks/build_public_2026.py) · [Evaluation](../benchmarks/run_public.py) · [Metrics](../benchmarks/metrics.py)
"""
    (DOC / "benchmark-public-2026.md").write_text(body)


if __name__ == "__main__":
    report(load()[0])
