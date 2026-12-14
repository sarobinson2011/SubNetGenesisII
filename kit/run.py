"""Run both policies, commit the forecasts, then gather validation vectors."""
import hashlib
from itertools import product
import json
import os
from pathlib import Path
import re
import sys

# Isolated Python (-I) excludes the script directory. Load the pinned siblings.
sys.path.insert(0, str(Path(__file__).resolve().parent))
import guest
import policy
from schedule import canonical, checked_problem, write_once


ARMS = ("adaptive", "fixed")


def derive_worlds(problem, schedule, vm):
    seed = json.loads(schedule)["seed"]
    if (not isinstance(seed, str) or not re.fullmatch(r"[0-9a-f]{64}", seed)
            or schedule != canonical({"run_id": vm, "seed": seed})):
        raise ValueError("invalid schedule or VM mismatch")

    def digest(suffix):
        data = f"{seed}:{vm}:{suffix}".encode("ascii")
        return hashlib.sha256(data).digest()

    def pair_rank(pair):
        s, p = pair
        return digest(f"pair:{s}:{p}"), s, p

    s0, s1 = problem["service"]
    p0, p1 = problem["pause"]
    pairs = product(range(s0, s1 + 1), range(p0, p1 + 1))
    chosen = sorted(pairs, key=pair_rank)[:4]
    ids = ("W01", "W02", "W03", "W04")
    delayed = sorted(ids, key=lambda w: (digest(f"extra:{w}"), w))[:2]
    return {w: (s, p, problem["extra"][int(w in delayed)])
            for w, (s, p) in zip(ids, chosen)}


def collect(problem, worlds):
    design = policy.Policy(problem)
    traces, forecasts = {}, {}
    for world, truth in worlds.items():
        traces[world], forecasts[world] = {}, {}
        for arm in ARMS:
            trace = []
            history = ()
            for _ in range(problem["credits"]):
                probe = design.next_probe(arm, history)
                met = guest.observe(truth, probe)
                trace.append([*probe, met])
                history += (met,)
            traces[world][arm] = trace
            forecasts[world][arm] = design.forecast(arm, history)
    return traces, forecasts


def validate(problem, worlds):
    b0, b1 = problem["boost"]
    m0, m1 = problem["mitigation"]
    actions = tuple(product(range(b0, b1 + 1), range(m0, m1 + 1)))
    return {world: [[guest.simulate(truth, jobs, b, m) for b, m in actions]
                    for jobs, _ in problem["cases"]]
            for world, truth in worlds.items()}


def main(problem_path, schedule_path, vm, raw_path):
    problem = checked_problem(Path(problem_path).read_bytes(), vm)
    worlds = derive_worlds(problem, Path(schedule_path).read_bytes(), vm)
    raw = Path(raw_path)
    raw.mkdir(mode=0o700)

    def record(name, data):
        payload = canonical({"run_id": vm, "worlds": data})
        write_once(raw / name, payload)
        return payload

    traces, forecasts = collect(problem, worlds)
    record("run.json", traces)
    predictions = record("predictions.json", forecasts)
    print("PREDICTIONS_SHA256", hashlib.sha256(predictions).hexdigest(), flush=True)
    record("holdout.json", validate(problem, worlds))


if __name__ == "__main__":
    os.umask(0o077)
    main(*sys.argv[1:])
