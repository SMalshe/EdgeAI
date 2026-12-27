# Unseen families, cross-validated: pilot

Every family counts equally, and is predicted by a router that never saw it. "Calibrated" shows enough tools to cover 98.0% of decisions on families left out of training. The test families are not touched.

## 21 development families

The features and the training-only families were chosen with these in view, so read them as the optimistic end.

| router | policy | acceptable tool in view | runs with no omission | tools shown | schema tokens | worst family, runs |
| --- | --- | --- | --- | --- | --- | --- |
| pair | top 5 | 95.6% | 90.2% | 5.0 | 348 | 37.8% |
| pair | calibrated | 99.7% | 99.5% | 6.8 | 498 | 94.4% |
| linear | top 5 | 84.0% | 64.9% | 5.0 | 382 | 2.1% |
| linear | calibrated | 98.4% | 95.5% | 10.9 | 858 | 25.0% |
| mlp | top 5 | 83.4% | 65.1% | 5.0 | 372 | 0.0% |
| mlp | calibrated | 93.5% | 86.9% | 10.0 | 767 | 5.7% |
| markov | top 5 | 66.5% | 33.7% | 5.0 | 371 | 0.0% |
| markov | calibrated | 97.7% | 93.9% | 10.8 | 846 | 6.2% |

## 3 calibration families

Never fitted to here, and their misses were not read.

| router | policy | acceptable tool in view | runs with no omission | tools shown | schema tokens | worst family, runs |
| --- | --- | --- | --- | --- | --- | --- |
| pair | top 5 | 92.8% | 73.4% | 5.0 | 315 | 21.5% |
| pair | calibrated | 99.6% | 98.5% | 7.0 | 490 | 95.4% |
| linear | top 5 | 97.6% | 92.2% | 5.0 | 358 | 84.6% |
| linear | calibrated | 100.0% | 100.0% | 13.1 | 1046 | 100.0% |
| mlp | top 5 | 93.1% | 73.8% | 5.0 | 354 | 21.5% |
| mlp | calibrated | 100.0% | 100.0% | 12.8 | 1016 | 100.0% |
| markov | top 5 | 74.4% | 37.1% | 5.0 | 343 | 4.1% |
| markov | calibrated | 100.0% | 100.0% | 12.5 | 977 | 100.0% |

## Runs with no omission, calibrated, by family

| family | pair | linear | mlp | markov |
| --- | --- | --- | --- | --- |
| cal_conflict | 100.0% | 98.3% | 11.9% | 93.2% |
| cal_edit | 98.1% | 100.0% | 5.7% | 96.2% |
| cal_lookup | 100.0% | 100.0% | 100.0% | 100.0% |
| cal_maybe_full | 100.0% | 100.0% | 100.0% | 100.0% |
| cal_schedule_notify | 100.0% | 100.0% | 100.0% | 100.0% |
| email_conditional | 100.0% | 100.0% | 81.6% | 100.0% |
| email_lookup | 100.0% | 100.0% | 100.0% | 100.0% |
| email_reply_fact | 100.0% | 100.0% | 100.0% | 100.0% |
| email_summarize | 100.0% | 100.0% | 100.0% | 100.0% |
| email_two_people | 100.0% | 100.0% | 100.0% | 100.0% |
| mem_from_email | 100.0% | 100.0% | 60.4% | 100.0% |
| mem_pref_schedule | 100.0% | 97.3% | 100.0% | 95.9% |
| mem_recall | 100.0% | 100.0% | 100.0% | 97.4% |
| mem_save | 94.4% | 100.0% | 100.0% | 100.0% |
| off_email_to_sheet | 100.0% | 100.0% | 100.0% | 98.7% |
| off_sheet_message | 100.0% | 100.0% | 100.0% | 100.0% |
| off_sheet_to_deck | 100.0% | 100.0% | 100.0% | 100.0% |
| rem_from_email | 100.0% | 25.0% | 100.0% | 6.2% |
| x_budget_branch | 100.0% | 100.0% | 100.0% | 97.5% |
| x_cancel_notify | 100.0% | 100.0% | 100.0% | 95.2% |
| x_costs_pipeline | 98.8% | 90.2% | 87.8% | 93.9% |
| x_deck_from_email | 100.0% | 94.4% | 78.9% | 100.0% |
| x_move_from_email | 95.4% | 100.0% | 100.0% | 100.0% |
| x_two_proposals | 98.3% | 100.0% | 98.3% | 98.3% |
