# SubNetGenesis II

**Which question should a queue ask next?** With six yes-or-no measurements per simulated world, Genesis II generates a decision tree from queue lengths and deadlines. Each answer selects the next question. A fixed panel optimises all six questions before receiving any answers.

## Private qualification · v0.1.0

| Measure | Adaptive | Fixed |
|---|---:|---:|
| Service and pause pairs identified uniquely across the full model | 64 of 64 | 2 of 64 |
| Pairs identified in the Ubuntu run | 4 of 4 | 1 of 4 |
| Supported deployment recommendations | 8 | 2 |
| Abstentions | 4 | 10 |
| Proven infeasible deadlines | 4 | 4 |
| Validation times inside forecast intervals | 1,024 of 1,024 | 1,024 of 1,024 |

A pause after the fourth job cannot be measured by probes limited to four jobs. When two consistent states require different actions, the policy abstains. Neither policy made an incorrect deployment recommendation. The comparison measures how often each could justify one.

The four worlds use the same known deterministic queue model in one isolated Ubuntu VM. Results describe the frozen model and comparator. They do not establish performance on real services or arbitrary world generation.

## Rebuild

Run `python3 -IB build.py SubNetGenesisII-rc1.zip` from the repository root. The qualified RC1 bytes have SHA-256 `7189b91ac7a7a79f4aff33a417701590df4e3ce2d8f67b198d6f6850251b74ab`.

[Protocol and criteria](kit/ANCHOR.md) · [Operator and independent replay instructions](kit/README.md)

Raw evidence and operator details stay outside Git. Formal scored the evidence before comparison. Both scorers agreed across repeated replay and rejected eleven altered inputs each.
