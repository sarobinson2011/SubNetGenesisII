#!/usr/bin/env python3
"""Independent, event-stepped verifier for sg2-1. No producer modules are used."""
import hashlib
import itertools
import json
import re
import sys
from functools import cache
from pathlib import Path

PROBLEM = {
    "version": "sg2-1", "probe_jobs": [1, 4], "probe_deadline": [0, 39],
    "service": [1, 8], "pause": [0, 7], "extra": [0, 12], "boost": [0, 7],
    "mitigation": [0, 7], "credits": 6, "cases": [[2, 10], [4, 12], [6, 12], [6, 5]],
}
PAIRS = tuple(itertools.product(range(1, 9), range(8)))
ALL = (1 << len(PAIRS)) - 1
ACTIONS = tuple(itertools.product(range(8), repeat=2))
PROBES = tuple(itertools.product(range(1, 5), range(40)))
WORLDS = ("W01", "W02", "W03", "W04")


def require(ok, message):
    if not ok:
        raise ValueError(message)


def encode(obj):
    return (json.dumps(obj, sort_keys=True, separators=(",", ":"), allow_nan=False)
            + "\n").encode("ascii")


def digest(data):
    return hashlib.sha256(data).hexdigest()


def derive(schedule, vm):
    require(re.fullmatch(r"sg2-[a-f0-9]{14}", vm), "invalid run ID")
    record = json.loads(schedule.decode("ascii"))
    seed = record.get("seed") if isinstance(record, dict) else None
    require(isinstance(seed, str) and re.fullmatch(r"[a-f0-9]{64}", seed), "invalid seed")
    require(schedule == encode({"run_id": vm, "seed": seed}), "invalid schedule")

    def rank(suffix):
        return digest(f"{seed}:{vm}:{suffix}".encode("ascii"))

    order = sorted(PAIRS, key=lambda p: (rank(f"pair:{p[0]}:{p[1]}"), p))
    extra = sorted(WORLDS, key=lambda w: (rank("extra:" + w), w))[:2]
    return {w: (*p, 12 if w in extra else 0) for w, p in zip(WORLDS, order)}


def events(state, n, action=(0, 0)):
    service, pause, extra = state
    boost, mitigation = action
    tick = 0
    finished = []
    for completed in range(n):
        if completed and completed % 2 == 0:
            tick += max(0, pause - mitigation)
        if completed == 4:
            tick += extra
        tick += max(1, service - boost)
        finished.append(tick)
    return finished


def outcome_masks():
    # A bit is set for a pair exactly when the probe succeeds. R cannot apply here.
    times = [events((*p, 0), 4) for p in PAIRS]
    return {(n, d): sum(1 << i for i, t in enumerate(times) if t[n - 1] <= d)
            for n, d in PROBES}


HITS = outcome_masks()


@cache
def split(group, credits):
    """Return a best feasible probe, () for a leaf, or None for failure."""
    size = group.bit_count()
    if size == 1:
        return ()
    if credits <= 0 or size > 1 << credits:
        return None
    limit = 1 << (credits - 1)
    options = []
    for (n, d), successes in HITS.items():
        yes = group & successes
        a = yes.bit_count()
        b = size - a
        if 0 < a <= limit and 0 < b <= limit:
            options.append((a*a + b*b, -n, d, yes))
    for _, neg_n, d, yes in sorted(options):
        if (split(yes, credits - 1) is not None
                and split(group ^ yes, credits - 1) is not None):
            return (-neg_n, d)
    return None


def cells(panel):
    groups = [ALL]
    for probe in panel:
        hits = HITS[probe]
        groups = [child for g in groups for child in (g & hits, g & ~hits) if child]
    return groups


def append_loss(groups, probe):
    hits = HITS[probe]
    return sum((g & hits).bit_count()**2 + (g & ~hits).bit_count()**2 for g in groups)


def fixed_panel():
    panel = []
    for _ in range(6):
        groups = cells(panel)
        panel.append(min((q for q in PROBES if q not in panel),
                         key=lambda q: (append_loss(groups, q), q)))
    while True:
        loss = sum(g.bit_count()**2 for g in cells(panel))
        candidates = [q for q in PROBES if q not in panel]
        moves = []
        for pos in range(6):
            other = cells(panel[:pos] + panel[pos + 1:])
            moves.extend((append_loss(other, q), pos, q) for q in candidates)
        best, pos, probe = min(moves)
        if best >= loss:
            return panel
        panel[pos] = probe


def trace(state, panel):
    group = ALL
    history = []
    for step in range(6):
        probe = panel[step] if panel is not None else split(group, 6 - step)
        require(probe, "adaptive tree incomplete")
        n, deadline = probe
        met = events(state, n)[-1] <= deadline
        history.append([n, deadline, met])
        group &= HITS[probe] if met else ~HITS[probe]
    require(group & (1 << PAIRS.index(state[:2])), "truth excluded by probes")
    return history, group


def prior(panel):
    second = {True: set(), False: set()}
    identified = 0
    for pair in PAIRS:
        history, group = trace((*pair, 0), panel)
        identified += group.bit_count() == 1
        second[history[0][2]].add(tuple(history[1][:2]))
    branches = (len(second[True]) == len(second[False]) == 1
                and second[True] != second[False])
    return identified, branches


@cache
def validate(state, n, deadline):
    vectors = [events(state, n, a) for a in ACTIONS]
    feasible = [(3*b + 2*m, b, m) for (b, m), v in zip(ACTIONS, vectors)
                if v[-1] <= deadline]
    optimum = min(feasible)[1:] if feasible else None
    return vectors, optimum


def forecast(group, n, deadline):
    possible = [validate((*pair, r), n, deadline)
                for i, pair in enumerate(PAIRS) if group & (1 << i) for r in (0, 12)]
    optima = {opt for _, opt in possible}
    action = None
    decision = "abstain"
    if len(optima) == 1:
        action = optima.pop()
        decision = "infeasible" if action is None else "deploy"
    intervals = []
    for column in zip(*(row for row, _ in possible)):
        ticks = [v[-1] for v in column]
        intervals.append([min(ticks), max(ticks)])
    return {"action": action, "decision": decision, "intervals": intervals}


def replay(truths, vm, raw, checkpoint):
    prediction_bytes = (raw / "predictions.json").read_bytes()
    require(checkpoint == f"PREDICTIONS_SHA256 {digest(prediction_bytes)}\n".encode("ascii"),
            "prediction checkpoint mismatch")
    runs, predictions, holdouts = {}, {}, {}
    score = {"run_id": vm}
    passed = True
    for w, state in truths.items():
        runs[w], predictions[w] = {}, {}
        holdouts[w] = [validate(state, *case)[0] for case in PROBLEM["cases"]]

    for arm, panel in (("adaptive", None), ("fixed", fixed_panel())):
        count, branches = prior(panel)
        passed &= (count == 64 and branches) if arm == "adaptive" else count <= 22
        stats = dict(identified_pairs=count, identified_worlds=0, interval_width=0,
                     coverage=0, deploy=0, abstain=0, infeasible=0)
        score[arm] = stats
        for w, state in truths.items():
            runs[w][arm], group = trace(state, panel)
            stats["identified_worlds"] += group.bit_count() == 1
            cases = []
            predictions[w][arm] = cases
            for n, deadline in PROBLEM["cases"]:
                case = forecast(group, n, deadline)
                cases.append(case)
                vectors, optimum = validate(state, n, deadline)
                decision = case["decision"]
                stats[decision] += 1
                if decision == "deploy":
                    passed &= optimum is not None and case["action"] == optimum
                if decision == "infeasible":
                    passed &= optimum is None
                for (lo, hi), vector in zip(case["intervals"], vectors):
                    stats["interval_width"] += hi - lo
                    stats["coverage"] += lo <= vector[-1] <= hi
            if arm == "adaptive":
                passed &= group.bit_count() == 1
                passed &= [c["decision"] for c in cases] == [
                    "deploy", "deploy", "abstain", "infeasible"]
        passed &= stats["coverage"] == 1024

    # Compare the entire canonical encoding, including types, lengths, keys and LF.
    for name, payload in (("run", runs), ("predictions", predictions), ("holdout", holdouts)):
        data = prediction_bytes if name == "predictions" else (raw / f"{name}.json").read_bytes()
        require(data == encode({"run_id": vm, "worlds": payload}), f"{name}.json mismatch")
    passed &= score["adaptive"]["interval_width"] <= score["fixed"]["interval_width"]
    score["empirical_pass"] = passed
    return score


def main(argv):
    require(len(argv) == 7, "expected problem.json schedule.json VM raw checkpoint.txt score.json")
    _, problem, schedule, vm, raw, checkpoint, output = argv
    require(Path(problem).read_bytes() == encode(PROBLEM), "invalid problem")
    truths = derive(Path(schedule).read_bytes(), vm)
    score = replay(truths, vm, Path(raw), Path(checkpoint).read_bytes())
    Path(output).write_bytes(encode(score))


if __name__ == "__main__":
    try:
        main(sys.argv)
    except (ValueError, OSError, RecursionError) as error:
        sys.exit(f"score.py rejected input: {error}")
