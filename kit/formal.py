#!/usr/bin/env python3
"""Independent analytical replay for SubNetGenesis II, protocol sg2-1."""

import hashlib
import json
import re
import sys
from functools import cache
from itertools import product
from pathlib import Path


PROBLEM = {
    "version": "sg2-1", "probe_jobs": [1, 4], "probe_deadline": [0, 39],
    "service": [1, 8], "pause": [0, 7], "extra": [0, 12], "boost": [0, 7],
    "mitigation": [0, 7], "credits": 6,
    "cases": [[2, 10], [4, 12], [6, 12], [6, 5]],
}


def domain(name):
    low, high = PROBLEM[name]
    return range(low, high + 1)


PAIRS = tuple(product(domain("service"), domain("pause")))
QUERIES = tuple(product(domain("probe_jobs"), domain("probe_deadline")))
ACTIONS = tuple(product(domain("boost"), domain("mitigation")))
WORLDS = ("W01", "W02", "W03", "W04")
ARMS = ("adaptive", "fixed")
CREDITS = PROBLEM["credits"]
ALL = (1 << len(PAIRS)) - 1


def wire(obj):
    return (json.dumps(obj, separators=(",", ":"), sort_keys=True,
                       ensure_ascii=True, allow_nan=False) + "\n").encode("ascii")


def require(condition, message):
    if not condition:
        raise ValueError(message)


def derive_truths(schedule, vm):
    require(re.fullmatch(r"sg2-[a-f0-9]{14}", vm), "invalid VM name")
    data = schedule.read_bytes()
    obj = json.loads(data.decode("ascii"))
    seed = obj.get("seed") if isinstance(obj, dict) else None
    require(isinstance(seed, str) and re.fullmatch(r"[0-9a-f]{64}", seed),
            "invalid schedule seed")
    require(data == wire({"run_id": vm, "seed": seed}), "schedule mismatch")

    def rank(label):
        return hashlib.sha256(f"{seed}:{vm}:{label}".encode("ascii")).digest()

    pairs = sorted(PAIRS, key=lambda p: (rank(f"pair:{p[0]}:{p[1]}"), *p))
    delayed = sorted(WORLDS, key=lambda w: (rank("extra:" + w), w))[:2]
    return {w: (*pair, 12 if w in delayed else 0)
            for w, pair in zip(WORLDS, pairs)}


def tick(j, state, action=(0, 0)):
    s, p, r = state
    b, m = action
    return (j * max(1, s - b) + ((j - 1) // 2) * max(0, p - m)
            + (r if j >= 5 else 0))


# Bit i refers to PAIRS[i]. Every legal probe is invariant to R.
YES = {(n, d): sum(1 << i for i, pair in enumerate(PAIRS)
                   if tick(n, (*pair, 0)) <= d) for n, d in QUERIES}


@cache
def split(cell, remaining):
    """Return the first feasible query in objective order for a nonsingleton."""
    size = cell.bit_count()
    if remaining == 0 or size > 1 << remaining:
        return None
    capacity = 1 << (remaining - 1)
    choices = []
    for (n, d), mask in YES.items():
        left = cell & mask
        a = left.bit_count()
        b = size - a
        if 0 < a <= capacity and 0 < b <= capacity:
            choices.append((a*a + b*b, -n, d, left, cell ^ left))
    for _, neg_n, d, left, right in sorted(choices):
        if all(child.bit_count() == 1 or split(child, remaining - 1) is not None
               for child in (left, right)):
            return -neg_n, d
    return None


def fixed_panel():
    # Each row of this bit matrix marks pairs giving the same answer as its
    # row index. Intersection over the panel leaves one square per cell,
    # so the number of set bits is precisely the sum of squared cell sizes.
    k = len(PAIRS)
    agreement = {
        q: sum((mask if mask & (1 << i) else ALL ^ mask) << (i * k)
               for i in range(k))
        for q, mask in YES.items()
    }

    def matrix(panel):
        result = (1 << (k * k)) - 1
        for q in panel:
            result &= agreement[q]
        return result

    panel = []
    for _ in range(CREDITS):
        current = matrix(panel)
        _, q = min(((current & agreement[q]).bit_count(), q)
                   for q in QUERIES if q not in panel)
        panel.append(q)
    while True:
        omitted = [matrix(panel[:i] + panel[i+1:]) for i in range(CREDITS)]
        loss, position, q = min(
            ((base & agreement[q]).bit_count(), i, q)
            for i, base in enumerate(omitted) for q in QUERIES if q not in panel
        )
        if loss >= matrix(panel).bit_count():
            return tuple(panel)
        panel[position] = q


def prior_paths():
    panel = fixed_panel()
    paths = {arm: {} for arm in ARMS}
    for i, pair in enumerate(PAIRS):
        for arm in ARMS:
            cell = ALL
            trace = []
            for t in range(CREDITS):
                q = split(cell, CREDITS - t) if arm == "adaptive" else panel[t]
                require(q is not None, "no feasible adaptive query")
                met = bool(YES[q] & (1 << i))
                trace.append((*q, met))
                cell &= YES[q] if met else ALL ^ YES[q]
            paths[arm][pair] = trace, cell
    second = {(trace[0][2], trace[1][:2])
              for trace, _ in paths["adaptive"].values()}
    require(len(second) == 2 and len({q for _, q in second}) == 2
            and {bit for bit, _ in second} == {True, False},
            "adaptive second query must depend on the first answer")
    return paths


def optimum(times, deadline):
    feasible = (a for a, t in zip(ACTIONS, times) if t <= deadline)
    return min(feasible, key=lambda a: (3*a[0] + 2*a[1], *a), default=None)


def forecast(cell, n, deadline):
    rows = [[tick(n, (*pair, r), a) for a in ACTIONS]
            for i, pair in enumerate(PAIRS) if cell & (1 << i)
            for r in PROBLEM["extra"]]
    choices = {optimum(row, deadline) for row in rows}
    action = None
    decision = "abstain"
    if len(choices) == 1:
        action = choices.pop()
        decision = "infeasible" if action is None else "deploy"
    return {"decision": decision, "action": action,
            "intervals": [(min(col), max(col)) for col in zip(*rows)]}


def replay(vm, truths, raw, checkpoint):
    received = (raw / "predictions.json").read_bytes()
    digest = hashlib.sha256(received).hexdigest()
    require(checkpoint.read_bytes() == f"PREDICTIONS_SHA256 {digest}\n".encode("ascii"),
            "checkpoint mismatch")
    paths = prior_paths()
    metrics = {}
    for arm in ARMS:
        count = sum(cell.bit_count() == 1 for _, cell in paths[arm].values())
        metrics[arm] = dict(identified_pairs=count, identified_worlds=0,
                            coverage=0, interval_width=0,
                            deploy=0, abstain=0, infeasible=0)

    traces, predictions, holdout = {}, {}, {}
    passed = True
    required = ("deploy", "deploy", "abstain", "infeasible")
    for w, truth in truths.items():
        traces[w], predictions[w], holdout[w] = {}, {}, []
        for n, _ in PROBLEM["cases"]:
            holdout[w].append([[tick(j, truth, a) for j in range(1, n + 1)]
                               for a in ACTIONS])
        for arm in ARMS:
            trace, cell = paths[arm][truth[:2]]
            traces[w][arm] = trace
            predictions[w][arm] = []
            counts = metrics[arm]
            counts["identified_worlds"] += int(cell.bit_count() == 1)
            for c, (n, deadline) in enumerate(PROBLEM["cases"]):
                case = forecast(cell, n, deadline)
                predictions[w][arm].append(case)
                decision = case["decision"]
                counts[decision] += 1
                times = [vector[-1] for vector in holdout[w][c]]
                best = optimum(times, deadline)
                if decision == "deploy":
                    passed &= best is not None and best == case["action"]
                elif decision == "infeasible":
                    passed &= best is None
                if arm == "adaptive":
                    passed &= decision == required[c]
                for (lo, hi), actual in zip(case["intervals"], times, strict=True):
                    counts["interval_width"] += hi - lo
                    counts["coverage"] += int(lo <= actual <= hi)

    # Comparing the entire expected serialization also rejects duplicate keys,
    # extra data, type substitutions (including True for 1), and missing rows.
    for name, expected in (("run", traces), ("predictions", predictions),
                           ("holdout", holdout)):
        data = received if name == "predictions" else (raw / (name + ".json")).read_bytes()
        require(data == wire({"run_id": vm, "worlds": expected}),
                f"{name}.json differs from canonical analytical replay")
    a, f = metrics["adaptive"], metrics["fixed"]
    passed &= a["identified_worlds"] == 4 and a["identified_pairs"] == 64
    passed &= f["identified_pairs"] <= 22 and a["interval_width"] <= f["interval_width"]
    passed &= a["coverage"] == f["coverage"] == 1024
    return {"run_id": vm, "empirical_pass": passed, **metrics}


def main(args):
    if len(args) != 6:
        raise ValueError("expected problem.json schedule.json VM raw checkpoint.txt score.json")
    problem, schedule, vm, raw, checkpoint, output = args
    require(Path(problem).read_bytes() == wire(PROBLEM), "problem mismatch")
    truths = derive_truths(Path(schedule), vm)
    score = replay(vm, truths, Path(raw), Path(checkpoint))
    Path(output).write_bytes(wire(score))


if __name__ == "__main__":
    try:
        main(sys.argv[1:])
    except (OSError, ValueError, RecursionError) as error:
        sys.exit(f"formal replay rejected: {error}")
