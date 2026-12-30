# Do LLM Vulnerability Detectors Hold Up on New Code?

Prompt, labels, raw outputs and scoring code for the paper *"Do LLM Vulnerability Detectors Hold Up on New Code? A Comparison with Slither and Mythril on Solidity Contracts"*.

We compare five LLMs with Slither 0.11.6 and Mythril 0.24.8 on two sets:

- **Set A**: 140 labelled contracts from SmartBugs Curated (public since 2020).
- **Set B**: 40 findings from Code4rena and Sherlock audit contests that started between April 2025 and April 2026, after the models' reported training cutoffs.

## Reproduce the results

No API key is needed. All tables and figures are recomputed from the stored raw outputs in under a minute:

```
pip install numpy scipy matplotlib
python src/analyse.py
python src/sensitivity.py
```

The stored tables were produced with Python 3.14, numpy 2.5.4, scipy 1.18.1 and matplotlib 3.11.2. The random seeds are fixed in the scripts.

## Where each number of the paper comes from

| In the paper | File in `results/` |
|---|---|
| Table 1 (Set A) | `tables/setA_llm_scores.csv`, `tables/setA_static_scores.csv` |
| Table 2 (Set B) | `tables/setB_llm_scores.csv` |
| Table 3 (stability) | `tables/stability.csv` |
| Fig. 1 (expected versus observed recall) | `tables/setB_expected_vs_observed.csv`, `figures/fig2_setB_expected_vs_observed.png` |
| Recall by category | `tables/setA_recall_by_category.csv`, `tables/setB_recall_by_category.csv`, `figures/fig1_setA_recall_by_category.png` |
| Paired tests | `tables/mcnemar_tests.csv` |
| Clustered bootstrap, findings alone in their file, file length, precision when a warning may match any label of its file, B012 | `tables/setB_sensitivity.csv` |
| Cohen's kappa | `data/setB_agreement.csv` |

## Contents

| Path | What it is |
|---|---|
| `prompt.txt` | The prompt used for every model on both sets. `{CODE}` is replaced by the contract with numbered lines |
| `data/setA_map.csv` | Neutral ids (A001–A143) and the matching SmartBugs files. A052–A054 are labelled only "other" and are not used |
| `data/setB_labels.csv` | The 40 findings: category, labelled lines, repository, audited commit and link to the public report |
| `data/setB_agreement.csv` | Categories given independently by two annotators to 8 findings (Cohen's kappa 0.85) |
| `data/file_lengths.csv` | Number of lines of every input file |
| `data/warning_to_dasp.csv` | How Slither and Mythril warnings are mapped to the nine DASP categories. Warnings not listed are discarded |
| `data/smartbugs_*` | Labels and compiler versions from SmartBugs Curated, unchanged, with their licence |
| `results/llm_raw/` | Every model answer: one file per set and model, one line per answer (3 runs). `superseded_B006_B012.jsonl` holds answers that are no longer used, see below |
| `results/static_raw/` | Slither and Mythril reports (zipped) and run logs. Local folder names were removed |
| `results/tables/`, `results/figures/` | Output of `src/analyse.py` and `src/sensitivity.py` |
| `src/analyse.py` | Scores, bootstrap intervals, McNemar tests with Holm correction, stability, expected versus observed recall |
| `src/sensitivity.py` | Clustered bootstrap, findings alone in their file, files of similar length, precision when a warning may match any label of its file, and the alternative category of B012 |
| `src/common.py`, `src/static_tools.py` | Labels, matching rules and warning mapping used by `analyse.py` |
| `src/prepare_inputs.py` | Rebuilds the exact input files and checks them by SHA-256 |
| `src/run_llm.py` | Queries the models again (needs API keys) |
| `src/run_static_setA.py`, `src/run_static_setB.py`, `src/myth_wrapper.py` | Run Slither and Mythril again |

## Things to know

- **Matching.** Contract level: the labelled category is reported anywhere in the file. Line level: a reported line is also within two lines of a labelled line. Labels are incomplete, so precision is a lower bound.
- **Model settings.** Temperature, top_p and seed were not set. The Gemini models ran with thinking level "high" and a limit of 32,000 output tokens, the GPT models with a limit of 8,000.
- **Access.** Gemini was called through Vertex AI on both sets. The GPT models were called through OpenAI on Set A and OpenRouter on Set B. All runs took place in December 2026.
- **Analyser coverage.** On the 140 contracts of Set A, Slither failed on 2 and Mythril on 3; these count as misses. Precision on Set A counts only warnings on the 140 scored contracts. On Set B, Slither could analyse the files of 16 of the 40 findings (14 distinct files) and Mythril the files of 13 findings (12 distinct files). Mythril matched no label on Set B and is not reported there.
- **Corrections of 27 December 2026.** A check of all 40 findings against the public reports showed that B006 and B012 had been paired with the wrong source file. All five models were run again on the correct files, with the same prompt and settings; the old answers are kept in `results/llm_raw/superseded_B006_B012.jsonl`. Slither and Mythril could not analyse the correct files either. The labelled lines of several findings were also corrected to match the reports.
- **Correction of 30 December 2026.** The Set A precision of Slither and Mythril used to count warnings on the three contracts that are not scored (A052–A054). They are now left out: Slither 0.333 → 0.340, Mythril 0.432 → 0.436. Recall is unchanged.
- **B012** is a reversed check that stops the owner from setting the router. It keeps its original category, access_control, but could also be read as denial_of_service. `results/tables/setB_sensitivity.csv` gives the scores under that reading; the conclusions do not change.
- **Source code of Set B is not included**, because it belongs to the audited projects. `src/prepare_inputs.py` downloads it from the original repositories.

## Licence

The code in `src/` is under the MIT licence (`LICENSE`). The `data/smartbugs_*` files come from [SmartBugs Curated](https://github.com/smartbugs/smartbugs-curated) and keep their Apache 2.0 licence (`data/SMARTBUGS_LICENSE`).
