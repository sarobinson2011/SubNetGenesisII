"""Render verified evidence. Explanations are descriptive and never alter scoring."""
import json
from itertools import product
def tick(s,p,r,n,b,m):
    return n*max(1,s-b)+(n-1)//2*max(0,p-m)+r*(n>=5)
def reason(state,n,d):
    choices=[(3*b+2*m,b,m) for b,m in product(range(8),repeat=2) if tick(*state,n,b,m)<=d]
    if not choices:
        return 'no feasible action'
    cost,b,m=min(choices)
    return f'boost {b}, mitigation {m}, cost {cost}'
def render(raw,problem,scores):
    runs=json.loads((raw/'run.json').read_bytes())['worlds']
    pred=json.loads((raw/'predictions.json').read_bytes())['worlds']
    cases=json.loads(problem.read_bytes())['cases']
    lines=['# Genesis II decision record','',scores['run_id'],'',
           'Every question asks whether a fresh queue finishes by a deadline. A yes or no costs one credit. Both policies start with 64 possible service and pause pairs. The extra delay after job four remains unknown.','',
           'State triples below give service time, batch pause and extra delay in ticks. A deployment minimises cost with ties resolved by lower boost then lower mitigation.','']
    for world in sorted(runs):
        for arm in ('adaptive','fixed'):
            lines.extend([f'## {world} · {arm}','','| Jobs | Deadline | Answer | Pairs left |','|---:|---:|---|---:|'])
            pairs=list(product(range(1,9),range(8)))
            for n,d,result in runs[world][arm]:
                pairs=[(s,p) for s,p in pairs if (tick(s,p,0,n,0,0)<=d)==result]
                lines.append(f'| {n} | {d} | {"yes" if result else "no"} | {len(pairs)} |')
            lines.append('')
            for (n,d),row in zip(cases,pred[world][arm]):
                witnesses={}
                for s,p in pairs:
                    for r in (0,12):
                        state=(s,p,r)
                        witnesses.setdefault(reason(state,n,d),state)
                if len(witnesses)==1:
                    why=f'All {len(pairs)*2} remaining states agree on {next(iter(witnesses))}.'
                else:
                    why='Two consistent states disagree. '+'. '.join(f'{state} gives {res}' for res,state in list(witnesses.items())[:2])+'.'
                lines.append(f'- **{row["decision"].capitalize()}** for {n} jobs by tick {d}. {why}')
            lines.append('')
    return '\n'.join(lines)+'\n'
