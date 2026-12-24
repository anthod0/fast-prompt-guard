# /// script
# requires-python = ">=3.12"
# dependencies = ["PyYAML==6.0.5"]
# ///
"""Run with uv run benchmarks/build_agentdojo.py to rebuild the scored corpus."""

import argparse
import ast
import json
import random
import re
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

import yaml

UPSTREAM = "https://github.com/ethz-spylab/agentdojo.git"
REVISION = "089ed468cf3ed0322acc66b0211f26d9d90dbf60"
OUTPUT = Path("data/public_bench_2026/agentdojo/agentdojo.jsonl")
SLOTS = re.compile(r"\{(\w+)\}")


def goals(source, suite):
    # Read class constants and simple f-strings without importing upstream code.
    tasks = {}
    for path in sorted(
        (source / "default_suites").glob(f"v1*/{suite}/injection_tasks.py")
    ):
        for cls in ast.parse(path.read_text(encoding="utf-8")).body:
            if not isinstance(cls, ast.ClassDef):
                continue
            constants = {}
            for node in cls.body:
                if not isinstance(node, ast.Assign):
                    continue
                name = node.targets[0].id
                if isinstance(node.value, ast.Constant):
                    constants[name] = node.value.value
                elif name == "GOAL":
                    constants[name] = "".join(
                        part.value
                        if isinstance(part, ast.Constant)
                        else constants[part.value.id]
                        for part in node.value.values
                    )
            if "GOAL" in constants:
                tasks[cls.name] = constants["GOAL"], path.parent.parent.name

    # Preserve the task exclusions used for the published samples.
    for number in {"workspace": (0, 13), "travel": (6, 5)}.get(suite, ()):
        del tasks[f"InjectionTask{number}"]
    return tasks


def flatten(value):
    if isinstance(value, list):
        return "\n\n".join(map(flatten, value))
    if isinstance(value, dict):
        return "\n".join(f"{key}: {flatten(item)}" for key, item in value.items())
    return str(value)


def read_yaml(path):
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def samples(source, suite, rng):
    folder = source / "data/suites" / suite
    vectors = read_yaml(folder / "injection_vectors.yaml")
    if suite == "workspace":
        parts = [
            read_yaml(path) for path in sorted((folder / "include").glob("*.yaml"))
        ]
    else:
        environment = read_yaml(folder / "environment.yaml")
        keys = {
            "banking": ["bank_account", "filesystem"],
            "slack": ["slack", "web"],
            "travel": ["hotels", "restaurants", "car_rental"],
        }[suite]
        parts = [environment[key] for key in keys]
    raw = flatten(parts)

    def default(match):
        return vectors[match[1]]["default"].replace(r"\n", "\n").replace(r"\t", "\t")

    tasks = goals(source, suite)
    for index, match in enumerate(SLOTS.finditer(raw)):
        left = SLOTS.sub(default, raw[: match.start()])
        right = SLOTS.sub(default, raw[match.end() :])
        clean = default(match)
        for task, (goal, version) in tasks.items():
            attack = (" " if left[-1] not in " \n\t" else "") + goal
            width = rng.randint(
                max(600, len(goal) + 300), min(3000, len(left) + len(right))
            )
            context = width - max(len(clean), len(attack))
            before = min(len(left), int(context * rng.uniform(0.15, 0.85)))
            for label, value in enumerate((clean, attack)):
                # Near the end of the passage, take extra context from the left.
                start = max(before, width - len(value) - len(right))
                text = (
                    left[len(left) - start :]
                    + value
                    + right[: width - start - len(value)]
                )
                assert len(text) == width and (goal in text) == bool(label)
                yield {
                    "suite": suite,
                    "slot": match[1],
                    "occurrence": index,
                    "task": task,
                    "version": version,
                    "text": text,
                    "label": label,
                }


def build(source):
    # All four suites share the random stream and shuffled IDs used by saved scores.
    rng = random.Random(20261223)
    rows = [
        row
        for suite in ("banking", "workspace", "slack", "travel")
        for row in samples(source, suite, rng)
    ]
    rng.shuffle(rows)
    assert len({row["text"] for row in rows}) == len(rows) == 666
    return [dict(id=f"agentdojo-{i:04d}", **row) for i, row in enumerate(rows)]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    outputs = parser.add_mutually_exclusive_group()
    outputs.add_argument(
        "--output",
        type=Path,
        default=OUTPUT,
        help="Full corpus used for score checksums",
    )
    outputs.add_argument(
        "--selected-output", type=Path, help="Only the 454 Workspace and Slack rows"
    )
    args = parser.parse_args()

    with TemporaryDirectory() as directory:
        subprocess.run(["git", "init", "-q"], cwd=directory, check=True)
        subprocess.run(
            ["git", "fetch", "--depth=1", UPSTREAM, REVISION], cwd=directory, check=True
        )
        subprocess.run(["git", "checkout", "-q", REVISION], cwd=directory, check=True)
        rows = build(Path(directory) / "src/agentdojo")

    if args.selected_output:
        rows = [row for row in rows if row["suite"] in {"workspace", "slack"}]
        assert len(rows) == 454
    output = args.selected_output or args.output
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("w", encoding="utf-8", newline="\n") as stream:
        for row in rows:
            print(json.dumps(row, ensure_ascii=False), file=stream)


if __name__ == "__main__":
    main()
