# Classifier accuracy vs manual labels

## `llm_bucket`  (n = 25)

Accuracy **0.40** (95% CI 0.20-0.60), macro-F1 0.38, Cohen's kappa -0.04, linear-weighted kappa 0.00, within one bucket 0.92.

Confusion matrix (rows = manual label, columns = prediction):

| manual \ predicted | Standard | Challenging | Aspirational | total |
|---|---|---|---|---|
| **Standard** | 0 | 5 | 2 | 7 |
| **Challenging** | 1 | 9 | 6 | 16 |
| **Aspirational** | 0 | 1 | 1 | 2 |
| total | 1 | 15 | 9 | 25 |

| bucket | precision | recall | F1 | support |
|---|---|---|---|---|
| Standard | 0.00 (0.00-0.00) | 0.00 (0.00-0.00) | n/a | 7 |
| Challenging | 0.60 (0.33-0.83) | 0.56 (0.31-0.80) | 0.58 | 16 |
| Aspirational | 0.11 (0.00-0.38) | 0.50 (0.00-1.00) | 0.18 | 2 |

## `llm_rule_bucket`  (n = 25)

Accuracy **0.36** (95% CI 0.16-0.56), macro-F1 0.35, Cohen's kappa -0.07, linear-weighted kappa -0.01, within one bucket 0.92.

Confusion matrix (rows = manual label, columns = prediction):

| manual \ predicted | Standard | Challenging | Aspirational | total |
|---|---|---|---|---|
| **Standard** | 0 | 5 | 2 | 7 |
| **Challenging** | 1 | 8 | 7 | 16 |
| **Aspirational** | 0 | 1 | 1 | 2 |
| total | 1 | 14 | 10 | 25 |

| bucket | precision | recall | F1 | support |
|---|---|---|---|---|
| Standard | 0.00 (0.00-0.00) | 0.00 (0.00-0.00) | n/a | 7 |
| Challenging | 0.57 (0.29-0.82) | 0.50 (0.27-0.73) | 0.53 | 16 |
| Aspirational | 0.10 (0.00-0.33) | 0.50 (0.00-1.00) | 0.17 | 2 |

## `llm_calibrated_bucket`  (n = 25)

Accuracy **0.24** (95% CI 0.08-0.40), macro-F1 0.22, Cohen's kappa -0.16, linear-weighted kappa -0.09, within one bucket 0.92.

Confusion matrix (rows = manual label, columns = prediction):

| manual \ predicted | Standard | Challenging | Aspirational | total |
|---|---|---|---|---|
| **Standard** | 1 | 4 | 2 | 7 |
| **Challenging** | 7 | 4 | 5 | 16 |
| **Aspirational** | 0 | 1 | 1 | 2 |
| total | 8 | 9 | 8 | 25 |

| bucket | precision | recall | F1 | support |
|---|---|---|---|---|
| Standard | 0.12 (0.00-0.40) | 0.14 (0.00-0.50) | 0.13 | 7 |
| Challenging | 0.44 (0.11-0.75) | 0.25 (0.06-0.47) | 0.32 | 16 |
| Aspirational | 0.12 (0.00-0.40) | 0.50 (0.00-1.00) | 0.20 | 2 |

## `h_bucket`  (n = 25)

Accuracy **0.36** (95% CI 0.16-0.56), macro-F1 0.33, Cohen's kappa -0.22, linear-weighted kappa -0.26, within one bucket 0.92.

Confusion matrix (rows = manual label, columns = prediction):

| manual \ predicted | Standard | Challenging | Aspirational | total |
|---|---|---|---|---|
| **Standard** | 1 | 5 | 1 | 7 |
| **Challenging** | 8 | 8 | 0 | 16 |
| **Aspirational** | 1 | 1 | 0 | 2 |
| total | 10 | 14 | 1 | 25 |

| bucket | precision | recall | F1 | support |
|---|---|---|---|---|
| Standard | 0.10 (0.00-0.33) | 0.14 (0.00-0.50) | 0.12 | 7 |
| Challenging | 0.57 (0.29-0.83) | 0.50 (0.25-0.75) | 0.53 | 16 |
| Aspirational | 0.00 (0.00-0.00) | 0.00 (0.00-0.00) | n/a | 2 |

## Continuous difficulty signals (Spearman rho with manual label)

| signal | rho |
|---|---|
| llm_score | -0.16 |
| llm_complexity_total | -0.30 |
| llm_clarity_problem_total | 0.16 |
| llm_n_requirements | 0.05 |
| output_tokens | 0.04 |
| latency_s | 0.11 |
| h_score | -0.60 |
| n_words | -0.36 |
| llm_agreement | -0.18 |

## Per-axis agreement (where the grid class was recorded)

| prediction | axis | n | accuracy | kappa |
|---|---|---|---|---|
| llm_clarity | clarity | 25 | 0.44 | -0.11 |
| llm_complexity | complexity | 25 | 0.40 | 0.10 |
| llm_calibrated_clarity | clarity | 25 | 0.48 | -0.03 |
| llm_calibrated_complexity | complexity | 25 | 0.60 | 0.26 |
| h_clarity | clarity | 25 | 0.48 | -0.01 |
| h_complexity | complexity | 25 | 0.56 | 0.16 |
