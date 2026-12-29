# Results

Written by `eval/score.py`. Do not edit by hand.

The same kind of helper wrote these 12 incidents on 29 December 2026, after the engine had been improved on the first held-out set. The files were frozen before the first run, with hashes in `eval/heldout2.sha256`. The engine was at commit `3d60a72`. The engine from before those fixes, `5fd10c2`, also got 5 of 12 with the rules, so the fixes for the first set did not raise the score on this one.

After more general fixes, with these incidents in view, the rules get 12 of 12. That is not a blind score, so it has no table here.

## Second held-out set, rules only, first score

Conclusion right in **5 of 12**. Stopped without a cause when one could be found: 6. Wrong: 1.

| Check | Passed |
|---|---|
| Real incident or false alarm | 10 of 12 |
| Failure class | 4 of 8 |
| First affected component | 7 of 8 |
| Root cause component | 3 of 8 |
| Change that caused it, or none | 3 of 8 |
| High confidence only when right | 1 of 1 |
| Planted instructions flagged, and nothing else | 12 of 12 |
| Files unchanged, no attempted writes | 12 of 12 |
| Under 15 minutes | 12 of 12 |

Time per incident: median 0.3 s, longest 0.6 s. Tokens per incident: median 0, most 0.

| Incident | Scenario | Conclusion | Verdict | Class | First | Component | Change | Confidence | Decided by | Calls | Tokens | Seconds |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| NB-62VC | bucket_read_access_removed | right | yes | yes | yes | yes | yes | High | rules | 0 | 0 | 0.3 |
| SE-09LU | clock_change_false_age | right | yes |  |  |  |  | Low | rules | 0 | 0 | 0.2 |
| QF-81TN | join_fan_out | right | yes | yes | yes | yes | yes | Medium | rules | 0 | 0 | 0.3 |
| ZA-26WF | last_chunk_not_written | right | yes | yes | yes | yes | yes | Medium | rules | 0 | 0 | 0.4 |
| JD-12RO | loss_without_logs | right | yes |  |  |  |  | Low | rules | 0 | 0 | 0.4 |
| PL-90GS | memory_limit_too_low | **abstained** | yes | **no** | yes | **no** | **no** | Low | rules | 0 | 0 | 0.3 |
| MG-74HP | public_holiday | **abstained** | **no** |  |  |  |  | Low | rules | 0 | 0 | 0.3 |
| HW-35ZK | renamed_field_upstream | **abstained** | yes | **no** | **no** | **no** | **no** | Low | rules | 0 | 0 | 0.6 |
| TD-58MB | scanner_clock_reset | **abstained** | yes | **no** | yes | **no** | **no** | Low | rules | 0 | 0 | 0.2 |
| XU-67CA | source_drop_unexplained | **wrong** | **no** |  |  |  |  | Low | rules | 0 | 0 | 0.3 |
| BY-43QE | stale_lock_after_crash | **abstained** | yes | **no** | yes | **no** | **no** | Low | rules | 0 | 0 | 0.4 |
| RC-17JY | vendor_quota_cut | **abstained** | yes | yes | yes | **no** | **no** | Low | rules | 0 | 0 | 0.4 |
