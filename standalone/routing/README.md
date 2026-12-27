# routing

Routers that choose which tools a small model sees before each step, the data
they learn from, and the tools to measure them. The design and the results so
far are in [plan 7](../../future%20plans/7%20-%20Probabilistic%20tool%20injection.md).

```bash
python3 -m routing status          # what has evidence, and the next command
python3 -m routing data            # verified decision records, about 5 s
python3 -m routing train           # fit, calibrate, report, about 20 s
python3 -m routing crossval        # accuracy on families a router never saw, about 40 s
```

`python3 -m routing --help` lists the rest. Everything under "These run a model"
needs Ollama. Everything else is offline.

| file | what |
|---|---|
| `data.py` | decision records from reference runs, passed teacher runs and recoveries |
| `features.py` | what a learned router sees: request, last result, history, counters |
| `routers.py`, `pair.py` | frequent, Markov, keyword, BM25, embedding, linear, MLP, and a scorer that reads tool text and so can rank tools it never saw |
| `train.py`, `jobs.py` | fitting, in parallel processes |
| `evaluate.py` | ranking, coverage, calibration; intervals resample scenarios |
| `diagnostic.py` | the oracle and its size-matched random control |
| `distractors.py` | up to 186 overlapping extra tools |
| `live.py` | what an `inject-*` condition name means |
| `recovery.py` | exact snapshots, teacher recoveries, counterfactual continuations |
| `outcome.py`, `escalate.py` | choosing a model and tools by expected success; handing over stalled steps |
| `status.py` | the stage table, and the verdict against the prespecified margin |

Needs `numpy`; training also needs `torch`. The app needs neither.
`work/<name>/data` and `models` are not in git: they are rebuilt from seeds. The
reports next to them are.
