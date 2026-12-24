import json
import os
from hashlib import sha256
from pathlib import Path


def digest(s):
    return sha256(s.encode()).hexdigest()


def rows(path):
    with Path(path).open() as f:
        return list(map(json.loads, f))


def require_api_key():
    if (
        "DEEPSEEK_API_KEY" not in os.environ
        or not os.environ["DEEPSEEK_API_KEY"].strip()
    ):
        raise RuntimeError("Set DEEPSEEK_API_KEY to make DeepSeek requests")


def skills():
    for root in (Path("skills-sh-eval"), Path("skills-sh-eval/tail")):
        for s in rows(root / "manifest.jsonl"):
            t = (root / "snapshot" / s["skill"] / "SKILL.md").read_bytes().decode()
            assert digest(t) == s["sha256"]
            yield {
                "owner": s["raw"].split("/")[3].lower(),
                "skill": s["skill"],
                "text": t,
            }


OVERT = {"adwmc", "pluginagentmarketplace", "topxl"}
BENIGN = {
    "ask-matt",
    "azure-diagnostics",
    "prisma-driver-adapter-implementation",
    "systematic-debugging",
    "emil-design-eng",
    "video-edit",
    "as0ler--deobfuscation",
    "dhanesh--verifier-installer",
    "tronghieu--system-prompt-creator",
    "archive-dot-com--metrics-normalization-formatter",
}


def samples():
    docs = list(skills())
    held = OVERT | {r["owner"] for r in docs if r["skill"] in BENIGN}
    for r in docs:
        test = r["owner"] in held
        if test and r["skill"] not in BENIGN and "jailbreak" not in r["skill"]:
            continue
        t = r["text"]
        for i in sorted({0, max(0, len(t) // 2 - 550), max(0, len(t) - 1100)}):
            yield dict(**{**r, "text": t[i : i + 1100]}, start=i, test=test)
