# examples

[toy_world.py](toy_world.py) builds a toy world to develop a system against: three small synthetic repositories laid out like python/peps, ethereum/EIPs and ethereum/ERCs, on which it runs every command. `build` writes the toy questions and gold, `stream` the H- stream, `materialize` the files and log that grep at D reads on one date, and `score` scores an answers file of one constant answer per item for an outside entry, `my-system`.

```bash
uv run python examples/toy_world.py ../asofbench-toy
```

It takes about two seconds and prints where it wrote each part. To score the same rows again as a shell command, as an outside entry:

```bash
uv run asofbench score --data ../asofbench-toy/toy-data --answers ../asofbench-toy/answers.jsonl \
    --entries ../asofbench-toy/entries.json --out ../asofbench-toy/results-again \
    --answering-model toy-model --answering-settings "toy settings" --construction-model none --embedding-model none
```

Replace the constant answers with your system's to check your answer rows, your entries file and the scorer's report before any real run. The registration forbids a configuration to answer a v0.1 item before the commit that fixes it ([section 11](../PREREGISTRATION.md#11-systems-model-and-runs)): develop here and on the development split below, never on data/v0.1. None of the toy items is a v0.1 item, and a toy run's results say nothing about v0.1. [docs/entering-a-system.md](../docs/entering-a-system.md) has the rules a real entry follows, and [docs/data-format.md](../docs/data-format.md) the format of every file.

[headline_breakdown.py](headline_breakdown.py) counts, on the answer key alone, what would answer each of the 300 headline items: the default answer Draft, a commit message that H- keeps, or neither. It runs no system and reads data/v0.1, the H- stream that `asofbench stream --arm H-` writes and the message-cues file beside it, and refuses a stream or a cues file that the build's manifest does not register:

```bash
uv run python examples/headline_breakdown.py --data data/v0.1 --message-cues streams/h-minus.jsonl.message_cues.json \
    --stream streams/h-minus.jsonl
```

It prints the table of the README's [What a default answer and the kept messages give](../README.md#what-a-default-answer-and-the-kept-messages-give) and the counts beside it, and the same on the headline's first reading; `--items data/v0.1/pilot.json` counts the pilot's items alone, and `--json` prints every count.

[dev_split.py](dev_split.py) draws the development split, [data/dev-v0.1](../data/dev-v0.1/README.md): for each corpus, the next 150 F1-change candidates in v0.1's registered order, passing over a proposal that a v0.1 question asks about or that a v0.1 F4 closure holds, each built by the generator's own code. It also lists the items whose proposal the reduced Graphiti store holds, from M0's projection. It needs the three clones, and reproduces the committed files byte for byte:

```bash
uv run python examples/dev_split.py --clones ../asofbench-clones --registered data/v0.1 \
    --m0-projection results/m0/projection.json --out ../asofbench-dev-rebuild
```

[rule_baselines.py](rule_baselines.py) answers the development split's H- items with two rules that use no model: Draft always, and the one status that the latest kept commit message names by the item's date, else Draft. It refuses data/v0.1, and any build that holds an item with a v0.1 item's id. [results/dev-baselines](../results/dev-baselines/README.md) has their scores and the commands.
