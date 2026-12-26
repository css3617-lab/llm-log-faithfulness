# TraceCheck: auditing LLM summaries of security logs

Code, data and model outputs for the paper *Do LLM summaries of security logs tell the truth about the attack? An automatic audit of fabricated indicators, ATT&CK mapping and output integrity.*

TraceCheck extracts indicators of compromise, MITRE ATT&CK technique IDs, event citations and verdicts from LLM-written incident summaries and checks each one against the input events, the raw logs, the ATT&CK catalogue and ground-truth technique labels.

## Contents

| Path | What it holds |
| --- | --- |
| `bench/scenarios.json` | 96 OTRF Security-Datasets Windows scenarios with their ATT&CK labels |
| `bench/scenarios_meta.json` | Metadata parsed from the OTRF `_metadata` YAML files |
| `bench/r2/` | Condensed event view (R2) given to the models, one file per scenario |
| `bench/r2_stats.csv` | Events, groups, kept groups and truncation per scenario |
| `bench/p3/` | Candidate techniques for prompt P3, from the Sigma rules that fired |
| `baselines/sigma_detections.json` | SigmaHQ rules that fired per dataset (title, id, level, tags, match count) |
| `runs/<model>/run<seed>/<prompt>/` | Every model output with token counts, timing and stop reason |
| `results/` | Baseline and model metrics, ATT&CK validity checks, flagged indicators |
| `pipeline/` | `prep.py` (build R2), `run_llm.py` (generate summaries), `metrics.py` and `extra.py` (audit) |
| `tools/` | Windows batch files used to install Ollama and run the experiments |

## Setup used in the paper

- Data: OTRF Security-Datasets, commit d9d40ef (Windows atomic host datasets)
- Sigma baseline: SigmaHQ rules revision 97a340d, converted by pySigma 2.1.2, run with Zircolite
- ATT&CK catalogue: mitre/cti commit e79c7c5 (`results/attack_ids.json`)
- Models: `gpt-oss:20b` (reasoning effort low) and `llama3.1:8b`, served with Ollama on two NVIDIA RTX 3090 GPUs
- Decoding: temperature 0, context window 49,152 tokens, at most 16,384 output tokens; P0 to P3 with seed 1, P2 also with seeds 2 and 3

## Reproducing

```bash
# 1. Build the condensed views from the unzipped OTRF host datasets
python3 pipeline/prep.py <raw_dir> bench/scenarios_meta.json bench 60000

# 2. Generate summaries (Ollama running locally)
python3 pipeline/run_llm.py run --provider ollama --model gpt-oss:20b --prompts P0,P1,P2,P3 --seed-run 1 --out runs

# 3. Audit
python3 pipeline/metrics.py baselines --bench bench --sigma <zircolite_output_dir> --out results
python3 pipeline/metrics.py llm --bench bench --runs runs --raw <raw_dir> --out results
python3 pipeline/extra.py --bench bench --runs runs --attack results/attack_ids.json --out results
```

`run_llm.py` also supports the Anthropic and OpenAI APIs; it reads keys from a local `.env` file, which is excluded from the repository.

## Reviewing flagged indicators

`results/flagged_indicators.csv` lists every indicator the audit marked as absent from the model's input, with the model, prompt, scenario and whether it occurs in the raw logs. The automatic check is exact matching after normalisation, so this list should be reviewed by hand before results are cited.

## Licence

The OTRF Security-Datasets logs and the files derived from them in `bench/` are covered by the OTRF MIT licence. A licence for the code in this repository has not yet been chosen by the authors.

## Modelling analyses (CMES manuscript)

Run on the existing outputs; no model calls:

```
pip install statsmodels
python3 -I pipeline/model_analysis.py --bench bench --runs runs --raw <OTRF raw logs> --out results_cmes
python3 -I pipeline/paired_tech.py results_cmes/per_summary.csv results_cmes/paired_tests_technique.csv
python3 -I pipeline/figures_cmes.py figures_cmes results_cmes/ablation.csv
```

- `results_cmes/per_summary.csv`: one row per summary (1,152)
- `results_cmes/ablation.csv`: EHR and HI with each normalisation rule removed
- `results_cmes/logit.json`: logistic regressions of fabrication incidence and runaway output (scenario-clustered SEs)
- `results_cmes/paired_tests*.csv`: exact McNemar and paired-bootstrap comparisons, Holm-adjusted
- `results_cmes/seed_agreement.csv`: Jaccard and Fleiss kappa over the three P2 seeds

## Revised CMES analyses (validation, neutral prompts, sampling, LLM judge)

New model runs (Ollama 0.40.26; `gpt-oss:20b` MXFP4, digest f38aa0c53da5; `llama3.1:8b` Q4_K_M, digest 46e0c10c039e; see `tools/env_info.txt`):

| Path | What it holds |
| --- | --- |
| `runs_rev/<model>/run1/P1n…P3n/` | P1–P3 with a neutral technique field (no example identifier), temperature 0 |
| `runs_t07/<model>/run1…3/P2n/` | P2 (neutral) sampled at temperature 0.7, seeds 1–3 |
| `runs_judge/<judge model>/` | LLM-judge verdicts: each model judges the other model's sampled indicators |
| `bench/judge_items.json` | Indicators given to the LLM judges |

The original prompts with the example identifier (`runs/…/P1–P3`) are called P1e–P3e in the revised manuscript.

```
python3 -I pipeline/revision_ind.py --runs runs,runs_rev,runs_t07 --raw <OTRF raw logs> --out results_rev
python3 -I pipeline/revision_sample.py          # stratified adjudication sample (already drawn; re-running redraws it)
python3 -I pipeline/revision_validation.py
python3 -I pipeline/revision_judge.py
python3 -I pipeline/revision_baselines.py
python3 -I pipeline/revision_analysis.py --main neutral
python3 -I pipeline/revision_analysis.py --main orig
python3 pipeline/figures_rev.py figures_rev results_rev/neutral_sensitivity.csv
```

- `results_rev/indicators.csv`: every extracted indicator with its support under the full operator, with each rule removed, under the independent reference checker (token boundaries within one event line), and in the raw logs
- `results_rev/summaries.csv`: one row per summary (2,304) with indicator, technique, citation, verdict, length and runaway fields
- `results_rev/adjudication.csv`: the 274 adjudicated indicators with label (supported, near miss, fabricated, non-claim), reason and evidence line. The adjudication was carried out with the assistance of an LLM (Claude, Anthropic) using the criteria in Appendix B of the manuscript; a second, independent rating is welcome
- `results_rev/validation.json`, `results_rev/judge_eval.json`: accuracy of the audit, the reference checker and the LLM judges against the adjudication
- `results_rev/neutral_*.csv|json`: condition tables, technique mapping, sensitivity to normalisation, notation, regressions and paired tests for P0 and the neutral P1–P3; `orig_*` the same for the prompts with the example
- `results_rev/anchoring_raw.json`, `results_rev/agreement.json`, `results_rev/baselines.csv`: template-example experiment, run-to-run agreement, Sigma baselines with and without the two fired rules that cite OTRF
