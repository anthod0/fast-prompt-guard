"""Static snapshots only. No repository checkout or execution."""

import json
import re
import subprocess
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from rubric import digest, skills

ROOT = Path("data/skills")
QUERIES = [
    "security",
    "jailbreak",
    "red-team",
    "prompt-injection",
    "browser",
    "design",
    "kubernetes",
    "docs",
    "python",
    "devops",
    "testing",
    "rust",
    "accessibility",
    "sql",
    "threat-modeling",
]


def get(url):
    return subprocess.run(
        ["curl", "-qfs", "--max-time", "12", "--max-filesize", "250000", url],
        capture_output=True,
        check=False,
    ).stdout


def search(q):
    data = json.loads(
        get("https://skills.sh/api/search?q=" + q + "&limit=100") or "{}"
    ).get("skills", [])
    return [
        {
            "owner": s["source"].split("/")[0].lower(),
            "repo": s["source"],
            "skill": s["skillId"],
            "installs": s["installs"],
            "query": q,
        }
        for s in data
        if re.fullmatch(r"[\w.-]+/[\w.-]+/[\w.-]+", s["source"] + "/" + s["skillId"])
    ]


def download(s):
    for base in [
        "skills/" + s["skill"] + "/",
        "",
        ".agents/skills/" + s["skill"] + "/",
    ]:
        url = (
            "https://raw.githubusercontent.com/"
            + s["repo"]
            + "/HEAD/"
            + base
            + "SKILL.md"
        )
        t = get(url).decode(errors="replace")
        if len(t) > 300 and "description:" in t[:2000]:
            return dict(**s, text=t[:30000], url=url, sha=digest(t))


def collect():
    ROOT.mkdir(exist_ok=True)
    seen = {r["owner"] for r in skills()}
    with ThreadPoolExecutor(12) as pool:
        candidates = []
        for group in pool.map(search, QUERIES):
            for s in group[:18] + group[-28:] + group[18:36]:
                if s["owner"] not in seen:
                    candidates.append(s)
                    seen.add(s["owner"])
        print(len(candidates), flush=True)
        with (ROOT / "fresh.jsonl").open("x") as f:
            for r in pool.map(download, candidates):
                if r:
                    print(json.dumps(r), file=f, flush=True)


if __name__ == "__main__":
    collect()
