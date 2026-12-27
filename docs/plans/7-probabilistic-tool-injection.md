# 7. Probabilistic tool injection

> **As built.** Everything that can be built without running a language model.
> From the repository root, `python3 -m routing status` shows which stages have
> evidence and prints the next command. No agent has been run with injection
> yet, so nothing here shows that it helps.

## The question
Before each step, a small router picks the few tools that look useful and the
model sees only those. Does a 3B-8B model then finish more tasks, or finish as
many for less, than when it sees every tool?

## How it works
1. `harness/injection.py` keeps a record of the run: calls made, the last
   result, errors, stalls. It holds nothing the model could not also know.
2. A router scores each tool from that record. A policy turns scores into a set:
   the top k, enough probability mass, or a token budget.
3. The model sees that set plus `think` and `done`. A hidden tool does not run
   even if the model names it.
4. If the router breaks, the model gets every authorized tool. The router can
   never grant a tool that was not authorized.

It is off by default (`agent.INJECT = None`). With it off, the baseline sends
exactly what it sent before; `tests/test_baseline_frozen.py` checks that against
a fingerprint taken from the code before this work.

## Offline results
On `routing/work/pilot`: 1,020 training scenarios from 34 families, 4,586
decisions. These say whether the needed tool would have been in view. They do not
say whether a model does better for it.

Every family below is predicted by a router that never saw it. "Needed" means any
tool the reference policy accepts at that step. The full registry is 14 tools and
1,117 schema tokens.

| router, calibrated | runs where the needed tool is never hidden, 21 development families | same, 3 calibration families | tools shown | schema tokens |
|---|---|---|---|---|
| **pair** | **99.5%** | **98.5%** | 6.8 | 498 |
| linear | 95.5% | 100% | 10.9 | 858 |
| MLP | 86.9% | 100% | 10.0 | 767 |
| Markov | 93.9% | 100% | 10.8 | 846 |

Tools and tokens are for the development families. On the calibration families
the other three get to 100% by showing 12.5 to 13.1 of the 14 tools.

The development number is the optimistic end: the fixes below were chosen with
those families in view. The calibration families' totals were watched, but their
individual misses were not read. `sc-test` has not been looked at.

### What was weak, and what fixed it
The first version hid a needed tool in about one unfamiliar run in six on the
development families, and in half the runs on the calibration families.

- **Three tools had a single training family each**, so holding it out left
  nothing to learn them from. 17 training-only families were added.
- **Confidence was tuned on three or four families.** The pair scorer is now five
  small models, each trained without one fold of families, and it is calibrated on
  the folds they never saw.
- **It could not connect "drop it" or a second job in the same request to a
  tool.** It now matches clause by clause, and looks at what is still undone.
- **Large registries.** Probability spread thinly over useless tools put 128 of 200
  on show. A floor relative to the best tool brings that to 69 (2,993 tokens of
  9,466) with nothing needed hidden on `sc-val`. At a fixed top 5, coverage at 200
  tools is 93.1%.
- **Prompt cache.** The tool list changed on 92-94% of steps. `+keep` leaves it
  alone while it still covers the choice: 32-44% of steps, for about 70-100 more
  tokens.
- **The MLP** is worse than the linear model on the development families, so it is
  out of the live runs.

## What could still sink it
- **Prompt caching.** Tool docs sit in the system prompt, so changing them every
  step makes the server re-read the whole conversation. Fewer tokens can mean a
  slower run. `+keep` changes the list less often and `+tail` puts the docs at the
  end instead. Reports show time to first token, which decides between them.
- **The oracle may not help either.** If perfect selection does not beat the full
  registry, or random tools do as well, stop there. That test comes first among
  the injection runs because it is cheap and needs no training.

## Running it
One model at a time, with nothing else heavy open. Every run resumes if stopped,
but not after the harness code changes.

| stage | command | runs |
|---|---|---|
| 2. Baseline, two models | `python3 -m bench run --model MODEL --conditions raw,harness --trials 3 --name plan7-baseline-MODEL` | 396 per model |
| 3. **Gate:** oracle, random, full | `... --split sc-val --conditions oracle --name plan7-oracle-MODEL` | 144 |
| 9. **Gate:** real routers | `... --split sc-val --conditions routers --name plan7-routers-MODEL` | 192 |
| 10. Policies, fallback, discovery, cache | `... --split sc-val --conditions policies,injection-options --name plan7-policies-MODEL` | 480 |
| 11. Recovery data | `python3 -m routing recover --model SMALL --teacher BIG --condition inject-pair@cal` | |
| 12. 50 and 200 tools | see `routing status`; needs `--num-ctx 16384` | 192 |
| 13-14. Escalation, model and tools together | see `routing status` | |
| Final | `python3 -m routing prespec`, then one `sc-test --heldout` run, then `routing verdict` | |

Before trusting the labels, read `routing/work/pilot/audit-sample.md` (56
records) and tick what you agree with. Claude read them and found none wrong, which
is not the same as a person checking.

## Differences from the written plan
- The registry has 14 routable tools plus `think` and `done`. `save_memory` and
  `recall_memories` count as routable.
- Early stopping may run to 300 epochs for the linear and pair models. At the
  plan's 50 they were cut off while improving.
- The pair scorer is an addition. A classifier with one output per tool cannot
  rank a tool added later, which the larger-registry stage needs.
- Approval gates are the two marked above. Code past them exists, but has no
  evidence.
