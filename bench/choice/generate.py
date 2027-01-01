"""Collect edit choices. Finish this process before starting any recovery."""

from __future__ import annotations

import argparse
import random
import sys
from pathlib import Path

from ..controlled import elapsed, timer
from ..evidence import read, require, sha
from ..kernels import evaluate, flip, function
from ..record_inputs import MODULES, Library
from ..study import atomic
from ..verify_fresh import read_gz, write
from .local import PIN, Local, prompt

ROOT = Path(__file__).resolve().parent
SEEDS = range(416101, 416105)
STEPS = 3
WORKERS = 4
MAX_TOKENS = 768
OUTPUT = "choices.json.gz"


def protocol():
    files = [ROOT / p for p in ("generate.py", "local.py", "score.c")]
    files.extend(ROOT.parent / p for p in ("kernels.py", "record_inputs.py"))
    return sha([sys.version, PIN, *[sha(p.read_bytes()) for p in files]])


def initials(k, seed):
    base = k.broken(seed)
    agents = []
    for i in range(WORKERS):
        rng = random.Random(f"q3-record:{seed}:{i}:{k.name}")
        indices = rng.sample(range(48), 12)
        orders = [rng.sample(range(len(k.sites)), len(k.sites)) for _ in range(STEPS)]
        agents.append((indices, orders))
    return base, agents


def ask(k, text, indices, choices):
    """A local failing example and old/new pairs. No output or process can supply code."""
    fn = function(text, k.fn, k.env)
    for i in indices:
        args, expected = k.public[i]
        actual = evaluate(fn, args)
        if actual != expected:
            symptom = f"{k.fn}{ascii(args)[:100]} expected {ascii(expected)[:70]} got {ascii(actual)[:70]}."
            break
    else:
        symptom = f"{k.fn} passed the local examples. Check for another bug."
    entries = []
    for label, j in zip("ABCD", choices):
        site = k.sites[j]
        line = site[0]
        old = text.splitlines()[line].strip()
        new = flip(text, site).splitlines()[line].strip()
        entries.append(f"{label}. {old} -> {new}".encode("ascii", "backslashreplace").decode())
    return "Choose one Python change to try.\n" + symptom + "\n" + "\n".join(entries)


def start_states(k, seed):
    base, agents = initials(k, seed)
    return [
        {
            "indices": indices,
            "orders": orders,
            "text": base,
            "used": [],
            "best": k.measure(base, indices=indices),
            "history": [],
        }
        for indices, orders in agents
    ]


def remaining(agent, step):
    return [i for i in agent["orders"][step] if i not in agent["used"]][:4]


def apply(k, agent, choice):
    agent["used"].append(choice)
    proposal = flip(agent["text"], k.sites[choice])
    value = k.measure(proposal, indices=agent["indices"])
    agent["history"].append(proposal)
    if value.bit_count() > agent["best"].bit_count():
        agent.update(best=value, text=proposal)
    return value


def decide(k, agents, step, responses, *, control=False):
    require(len(responses) == len(agents), "incomplete model responses")
    events = []
    for a, r in zip(agents, responses, strict=True):
        choices = remaining(a, step)
        prompt_id = sha(prompt(ask(k, a["text"], a["indices"], choices)).encode())
        if not control:
            require(r["prompt"] == prompt_id, "prompt or history changed")
        j = 0 if control else max(range(len(choices)), key=r["logits"].__getitem__)
        pick = choices[j]
        old = a["best"]
        actual = apply(k, a, pick)
        events.append(
            {
                "menu": choices,
                "index": j,
                "site": pick,
                "before": old,
                "after": actual,
                "proposal": sha(a["history"][-1]),
                "current": sha(a["text"]),
            }
        )
    return events


def collect(k, agents, step, scorer):
    requests = [ask(k, a["text"], a["indices"], remaining(a, step)) for a in agents]
    counts = [len(scorer.tokens(prompt(r))) for r in requests]
    require(max(counts) <= MAX_TOKENS, "prompt too long")
    batches = []
    start = 0
    for i in range(len(requests) + 1):
        if i == len(requests) or sum(counts[start : i + 1]) > MAX_TOKENS:
            batches.append(scorer.choose(requests[start:i]))
            start = i
    return batches


def run(folder, model, library):
    begin = timer()
    folder.mkdir(parents=True, exist_ok=True)
    pin = protocol()
    identity = {"weights": PIN, "driver": pin, "library": sha(library.read_bytes())}
    scorer = Local(model, library)
    record = {"identity": identity, "startup": elapsed(begin), "tasks": {}, "modules": {}}
    for name in MODULES:
        begin = timer()
        k = Library(name)
        record["modules"][name] = {"cost": elapsed(begin), "sites": len(k.sites)}
        for seed in SEEDS:
            key = f"{name}-{seed}"
            path = folder / (key + ".json")
            task = {"identity": identity, "key": key, "rounds": []}
            if path.exists():
                stamp, task = read(path)
                require(
                    stamp == sha(task) and task["identity"] == identity and task["key"] == key,
                    "checkpoint drift",
                )
            begin = timer()
            agents = start_states(k, seed)
            task.setdefault("init", elapsed(begin))
            for step in range(STEPS):
                old = len(task["rounds"]) > step
                begin = timer()
                batches = (
                    task["rounds"][step]["batches"] if old else collect(k, agents, step, scorer)
                )
                responses = [r for batch in batches for r in batch["responses"]]
                changes = decide(k, agents, step, responses)
                if old:
                    require(changes == task["rounds"][step]["changes"], "different replay")
                else:
                    task["rounds"].append(
                        {"batches": batches, "changes": changes, "cost": elapsed(begin)}
                    )
                    atomic(path, [sha(task), task])
            require(len(task["rounds"]) == STEPS, "extra requests")
            record["tasks"][key] = {j: task[j] for j in ("init", "rounds")}
            print(key, [a["used"] for a in agents], flush=True)
    require(protocol() == pin, "generator changed during collection")
    dst = folder / OUTPUT
    if not dst.exists():
        write(dst, record)
    saved = read_gz(dst)
    require(
        record["identity"] == saved["identity"] and record["tasks"] == saved["tasks"],
        "archive changed",
    )
    print("choices", sha(saved), flush=True)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("folder", type=Path)
    p.add_argument("--gguf", type=Path, required=True)
    p.add_argument("--library", type=Path, required=True)
    args = p.parse_args()
    with args.gguf.open("rb") as weights:
        run(args.folder, weights, args.library)
