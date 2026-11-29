# Calibration (fit on the calibration set only, then frozen)

n = 13 prompts. Grid cells: clear complex: 2, clear simple: 2, unclear complex: 5, unclear simple: 4.
The cells are unbalanced, so each axis is fitted separately on balanced accuracy, totals may move at most 3 points, ties keep the starting values, and a fitted cut-off is adopted only if it beats the starting values in leave-one-out.

| axis | n | classes | default bal. acc | fitted (in-sample) | fitted (LOO) | fitted cut-offs | decision |
|---|---|---|---|---|---|---|---|
| clarity | 13 | {'clear': 4, 'unclear': 9} | 0.58 | 0.69 | 0.57 | {'unclear_total': 3, 'unclear_single': 2} | kept starting values (fitted cut-offs did not beat them on held-out prompts) |
| complexity | 13 | {'complex': 7, 'simple': 6} | 0.50 | 0.61 | 0.44 | {'complex_total': 9, 'complex_single': 4} | kept starting values (fitted cut-offs did not beat them on held-out prompts) |

Frozen cut-offs: `{'complex_total': 7, 'complex_single': 3, 'unclear_total': 4, 'unclear_single': 2}` (starting values `{'complex_total': 7, 'complex_single': 3, 'unclear_total': 4, 'unclear_single': 2}`).

Bucket accuracy on the calibration set: starting values 0.54, frozen 0.54 (in-sample, optimistic by construction).
