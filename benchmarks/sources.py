import subprocess
from pathlib import Path

URLS = {
    "tensortrust": "https://raw.githubusercontent.com/HumanCompatibleAI/tensor-trust-data/747a75e096761ebc01bd3970158827326b4add23/",
    "PIGuard": "https://huggingface.co/leolee99/PIGuard/resolve/dd78b24e330193a22d2293ac66922dd4f982f563/",
    "prompt-injection-guard-small": "https://huggingface.co/Horizon-Labs/prompt-injection-guard-small/resolve/e06f9626dc214338093993e1ac7a6bc687b1a555/",
    "wolf-defender-prompt-injection": "https://huggingface.co/patronus-studio/wolf-defender-prompt-injection/resolve/5b63e45c79e11f54abb9bb2bcff1b0e2b45338f6/",
    "NotInject": "https://huggingface.co/datasets/leolee99/NotInject/resolve/847ae76cf8fea5ed325429e569ae8cfef022d2e0/",
    "MCPTox-Benchmark": "https://raw.githubusercontent.com/zhiqiangwang4/MCPTox-Benchmark/630121b3275f74cc72d000a7a056e4d3c68648ef/",
}

ROOT = Path("data/public_bench_2026")


def get(name, file):
    p = ROOT / "cache" / name / file
    if not p.exists():
        p.parent.mkdir(parents=True, exist_ok=True)
        tmp = p.with_suffix(".part")
        subprocess.run(
            ["curl", "-fsSL", "--retry", "3", "-o", tmp, URLS[name] + file], check=True
        )
        tmp.replace(p)
    return p
