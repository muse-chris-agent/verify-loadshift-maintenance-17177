# Isolated Blind Model Trial Report

## Protocol

This trial ran an independent external AI model (`gpt-6.3-astra` via OpenAI Codex CLI `--json`) inside a physically isolated clean-room workspace containing only the starter source tree and task environment. Hidden tests, solutions, checkpoints, and audit files were absent during every model turn and were never shown or applied to the trial workspace.

## Measured Results

| Step | Stage | Model | Input / Output Tokens (API Metered) | Wall Time | Outcome |
| ---: | :--- | :--- | :--- | ---: | :--- |
| 1 | blind_model_attempt_M1 | gpt-6.3-astra | 21193 / 78 | 6.083 s | edited 0 file(s) |
| 2 | blind_model_attempt_M2 | gpt-6.3-astra | 21423 / 60 | 6.046 s | edited 0 file(s) |
| 3 | blind_model_attempt_M3 | gpt-6.3-astra | 20481 / 2626 | 56.678 s | edited 2 file(s) |
| 4 | blind_model_attempt_M4 | gpt-6.3-astra | 21081 / 892 | 22.044 s | edited 1 file(s) |
| 5 | blind_model_live_grading | gpt-6.3-astra (cumulative clean-room diff) | 0 / 0 | 32.894 s | exit 1;   "violation_count": 11 / } |

## Calibration Summary

- Total API-metered tokens consumed: `84178` input tokens, `3656` output tokens.
- Distinct files modified autonomously by the blind model: `3` (`workspace/ls_config.py, workspace/ls_reserve.py, workspace/ls_settlement.py`).
- Complete unified diff preserved in `audit/model_trial_diff.patch` (`6469` bytes), verified clean with `git apply --check`.
- Final blind model live grading outcome: `exit 1` (`exit 1;   "violation_count": 11 | }`).
