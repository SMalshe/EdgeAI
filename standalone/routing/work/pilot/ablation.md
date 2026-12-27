# Ablation: linear, pilot

On sc-val. "After trouble" is the decisions following an error, a refusal or a stall.

| features | training decisions | acceptable tool first | recall@5 | after trouble |
| --- | --- | --- | --- | --- |
| everything | 4586 | 65.9% (62.0%–70.0%) | 88.3% | 62.1% (54.9%–70.1%) |
| no request | 4586 | 49.5% (46.4%–52.3%) | 85.3% | 56.5% (49.6%–63.4%) |
| no observation | 4586 | 55.1% (50.3%–60.1%) | 77.0% | 56.5% (48.8%–63.6%) |
| no history | 4586 | 66.3% (61.8%–70.9%) | 89.0% | 61.3% (54.0%–68.4%) |
| no meta | 4586 | 65.9% (61.9%–70.0%) | 88.3% | 60.5% (52.6%–68.5%) |
| only request | 4586 | 45.6% (37.9%–52.6%) | 77.6% | 50.0% (39.2%–60.8%) |
| only observation | 4586 | 52.3% (47.1%–57.6%) | 81.1% | 40.3% (33.1%–48.0%) |
| only history | 4586 | 53.2% (49.1%–57.2%) | 84.5% | 38.7% (31.1%–47.1%) |
| only meta | 4586 | 49.3% (43.1%–54.7%) | 84.1% | 46.0% (38.4%–53.6%) |
| without perturbed data | 3215 | 57.6% (53.0%–61.9%) | 80.9% | 40.3% (31.7%–49.5%) |
| without programmatic data | 1371 | 66.6% (62.7%–70.5%) | 83.6% | 66.1% (58.7%–72.9%) |
