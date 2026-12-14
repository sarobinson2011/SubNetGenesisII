# SubNetGenesis II | Can a queue choose its own experiments?

A service has to meet four workload deadlines at the lowest synthetic cost. Its service speed and pauses are unknown. Each question specifies a queue length and deadline. The simulator reports only whether that deadline was met. Can a policy use six answers to make better decisions than a panel of six questions optimised before the first answer?

## Reading a decision

The policy constructs 160 possible experiments from two integer ranges. It computes which questions leave enough credits to distinguish every remaining service and pause combination. The fixed comparator optimises the partition induced by the six questions jointly through greedy addition and single replacements. It cannot change the questions after seeing results.

Each case evaluates 64 combinations of service boost and pause mitigation. A decision to deploy requires the same least-cost solution under every state consistent with the observations. A refusal to choose can be correct. A pause after job four is invisible to every legal question, so a six-job deadline can depend on something no allowed experiment will reveal. A deadline below the minimum time for six jobs is instead demonstrably infeasible. No actual deployment occurs.

## Operator

Use the pinned ZIP and its separately supplied digest from a fresh directory. One run uses one disposable Multipass Ubuntu 24.04 VM, 4 CPUs, 4 GiB guest memory and 8 GiB guest disk. Host checks require Ubuntu with KVM, at least four CPUs, 6 GiB available memory and 10 GiB free storage. Run the supplied command as the ordinary operator. Keep the machine awake. Ctrl+C on the watcher leaves the background process running. Read status.json and runner.log in the printed directory. Return SubNetGenesisII-Return.tar.gz privately with its separately printed SHA-256, even on STOPPED. Do not repeat an eligible attempt. If ownership cannot be established the VM may be retained for inspection.

Four simulated worlds run inside a single loopback-only namespace. This measures a bounded decision rule with exact integer arithmetic. It does not measure the speed of the VM or real HTTP traffic, predict performance outside the model, or permit arbitrary code generation. Prior knowledge includes the simulator equations, support and cost function. The schedule is committed before provisioning. The code and trusted operator enforce information flow and checkpoint order. Hashes support replay, not independent remote attestation.

## Formal first, comparison second

Verify the package and return against independently supplied digests. Extract the pinned ZIP into kit. From a fresh directory run the following with KIT_SHA and RETURN_SHA set to the trusted values. No scripts from the return archive are executed.

    python3 -IB kit/first.py SubNetGenesisII-rc1.zip "$KIT_SHA" SubNetGenesisII-Return.tar.gz "$RETURN_SHA" sealed
    sha256sum sealed/formal.json

Record that first score before invoking Engineering. Then run

    python3 -IB kit/review.py SubNetGenesisII-rc1.zip "$KIT_SHA" SubNetGenesisII-Return.tar.gz "$RETURN_SHA" comparison
    cmp sealed/formal.json comparison/score1.json
    cat comparison/comparison.json

A successful replay alone is insufficient. Check empirical_pass, agreement, custody, namespace, targeted cleanup and the control record. Retain all records privately. See ANCHOR.md for the immutable criteria. A stopped attempt requires diagnosis before any further action.

The comparison folder includes decisions.md with the remaining state count after each question, the reason for each decision and two disagreeing states for every abstention.
