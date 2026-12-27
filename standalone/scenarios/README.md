# scenarios

Office tasks generated from a seed, each with a request, an inbox, a calendar,
files, the outcomes that count as success, and a reference policy that knows
what would help next from *any* state, including after a mistake.

```bash
python3 -m scenarios audit --per-family 40   # prove the graders work (about 20 s)
python3 -m scenarios splits                  # which families are for what
python3 -m scenarios show cal_edit 3         # one scenario in full
```

45 families. 28 were drawn into the splits below; 17 more (`families_train.py`)
only ever train, and give the rarely used tools more than one plot. Whole families are assigned to a split, so a test family shares
no template with training:

| split | families | used for |
|---|---|---|
| `sc-train` | 34 | router training, teacher runs, recovery data |
| `sc-val` | 4 | early stopping, development runs |
| `sc-cal` | 3 | temperature and threshold only |
| `sc-seen` | the 34, new seeds | final: familiar work |
| `sc-test` | 4 | final: unfamiliar work |

The audit follows the reference in several orders, then breaks each run in one
way at a time (a write dropped, doubled, sent to the wrong person, dated wrong,
given wrong numbers) and requires every broken run to fail. Its result goes to
`audit.json`, stamped with a hash of the generator, so editing a family voids it.

This is a simulated office for measurement only. It never touches real mail.
