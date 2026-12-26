# Causal-Chain Threshold Calibration (M13-03)

- **Current pass threshold:** `0.8`
- **Calibration status:** `uncalibrated` (awaiting engineer-labelled sample under decision D17)
- **Judge model default:** `claude-sonnet-4-5` (overridable via `EVAL_JUDGE_MODEL`)

Once domain engineers label a sample of investigation chains, record the sample size, inter-rater agreement, and calibrated threshold here and set `calibrated: true` in `evals/thresholds.yaml`.
