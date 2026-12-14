"""Probe construction and exact inference using only the public problem and bits."""
from functools import cache
from itertools import product


def domain(bounds):
    lo, hi = bounds
    return range(lo, hi + 1)


def finish(jobs, state, action):
    service, pause, extra = state
    boost, mitigation = action
    return (jobs * max(1, service - boost)
            + ((jobs - 1) // 2) * max(0, pause - mitigation)
            + (extra if jobs >= 5 else 0))


def adaptive_design(prior, masks, credits):
    """Find the first viable split by rank, memoizing failures and successes."""
    def solvable(support, left):
        return support.bit_count() == 1 or choose(support, left) is not None

    @cache
    def choose(support, left):
        if left == 0 or support.bit_count() > 2 ** left:
            return None
        choices = []
        for (jobs, deadline), mask in masks.items():
            yes = support & mask
            no = support ^ yes
            if not yes or not no:
                continue
            a, b = yes.bit_count(), no.bit_count()
            if max(a, b) <= 2 ** (left - 1):
                choices.append((a*a + b*b, -jobs, deadline, no, yes))
        for _, negative_jobs, deadline, no, yes in sorted(choices):
            if solvable(no, left - 1) and solvable(yes, left - 1):
                return -negative_jobs, deadline
        return None

    # Compile the chosen tree by following all possible public prior pairs.
    # The table is indexed by an arm's own prefix of observed answers.
    table = {}
    for index in range(prior.bit_count()):
        target = 1 << index
        history = ()
        support = prior
        for left in range(credits, 0, -1):
            probe = choose(support, left)
            if probe is None:
                raise ValueError("no identifying split within budget")
            table[history] = probe
            yes = support & masks[probe]
            met = bool(target & yes)
            history += (met,)
            support = yes if met else support ^ yes
        if support != target:
            raise ValueError("adaptive design failed exact identification")
    if table[False,] == table[True,]:
        raise ValueError("second probe must depend on the first observation")
    return table


def fixed_design(prior, masks, credits):
    """Greedy joint discrimination followed by best single-coordinate moves."""
    def partition(panel):
        cells = [prior]
        for probe in panel:
            mask = masks[probe]
            cells = [part for cell in cells
                     for part in (cell & mask, cell & ~mask) if part]
        return cells

    def loss_after(cells, probe):
        score = 0
        mask = masks[probe]
        for cell in cells:
            yes = (cell & mask).bit_count()
            no = cell.bit_count() - yes
            score += yes*yes + no*no
        return score

    panel = []
    for _ in range(credits):
        cells = partition(panel)
        loss, selected = min((loss_after(cells, probe), probe)
                             for probe in masks if probe not in panel)
        panel.append(selected)

    while True:
        # Cell sizes are invariant under permutation. Partition on the five
        # retained probes once per position, then score each replacement.
        moves = []
        for i in range(credits):
            retained = partition(panel[:i] + panel[i+1:])
            moves.extend((loss_after(retained, probe), i, probe)
                         for probe in masks if probe not in panel)
        new_loss, index, selected = min(moves)
        if new_loss >= loss:
            return tuple(panel)
        panel[index] = selected
        loss = new_loss


def predict_case(case, states, actions):
    jobs, deadline = case
    columns = [[] for _ in actions]
    optima = set()
    for state in states:
        feasible = []
        for column, action in zip(columns, actions):
            tick = finish(jobs, state, action)
            column.append(tick)
            if tick <= deadline:
                boost, mitigation = action
                feasible.append((3 * boost + 2 * mitigation, action))
        optima.add(min(feasible)[1] if feasible else None)

    action = None
    decision = "abstain"
    if len(optima) == 1:
        action = next(iter(optima))
        decision = "infeasible" if action is None else "deploy"
    return {"decision": decision, "action": action,
            "intervals": [[min(col), max(col)] for col in columns]}


class Policy:
    """The shared design depends solely on the problem. Histories are per arm."""
    def __init__(self, problem):
        self.credits = problem["credits"]
        self.cases = problem["cases"]
        self.extra = problem["extra"]
        self.actions = tuple(product(domain(problem["boost"]),
                                     domain(problem["mitigation"])))
        self.pairs = tuple(product(domain(problem["service"]),
                                   domain(problem["pause"])))
        self.prior = (1 << len(self.pairs)) - 1
        self.masks = {}
        for jobs, deadline in product(domain(problem["probe_jobs"]),
                                      domain(problem["probe_deadline"])):
            # No permitted probe can observe a pause after job four.
            self.masks[jobs, deadline] = sum(
                1 << i for i, (s, p) in enumerate(self.pairs)
                if finish(jobs, (s, p, 0), (0, 0)) <= deadline)
        self.adaptive = adaptive_design(self.prior, self.masks, self.credits)
        self.fixed = fixed_design(self.prior, self.masks, self.credits)

    def next_probe(self, arm, history):
        if len(history) >= self.credits or any(type(x) is not bool for x in history):
            raise ValueError("invalid probe history")
        if arm == "adaptive":
            return self.adaptive[history]
        if arm == "fixed":
            return self.fixed[len(history)]
        raise ValueError("unknown arm")

    def forecast(self, arm, history):
        if len(history) != self.credits:
            raise ValueError("incomplete probe history")
        support = self.prior
        for i, met in enumerate(history):
            if type(met) is not bool:
                raise ValueError("expected a binary observation")
            mask = self.masks[self.next_probe(arm, history[:i])]
            support &= mask if met else ~mask
        if not support:
            raise ValueError("inconsistent observations")
        states = [(s, p, r) for i, (s, p) in enumerate(self.pairs)
                  if support & (1 << i) for r in self.extra]
        return [predict_case(case, states, self.actions) for case in self.cases]
