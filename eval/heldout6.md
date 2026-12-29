# Results

Written by `eval/score.py`. Do not edit by hand.

A separate Claude helper wrote these 12 incidents on 29 December 2026: nine real ones with a cause to find, two of them with overlapping faults, two false alarms and one that cannot be decided. The helper was told not to open the engine, and it reported that it had not. The files were frozen before the first run, with hashes in `eval/heldout6.sha256`.

The first score, with the engine at commit `6c3ef61`, was 7 of 12, with the rules and with `--quick`. The model was not needed for any answer. On the same incidents, the engine before the last two rounds of work (`a5a56e3`) got 5, and the engine from before all fixes (`cb2a246`) got 3. This is the only set where the fixes raised the score on new incidents. With 12 incidents, the difference is small and may partly be chance.

One answer was wrong with High confidence: a timeout change was blamed although the log said that a certificate had expired. High now needs a change that came right before the trouble.

The last table was made after general fixes for mistakes seen in this set, so it is not a blind score.

## Sixth held-out set, rules only, first score

Conclusion right in **7 of 12**. Stopped without a cause when one could be found: 4. Wrong: 1.

| Check | Passed |
|---|---|
| Real incident or false alarm | 11 of 12 |
| Failure class | 7 of 9 |
| First affected component | 8 of 9 |
| Root cause component | 6 of 9 |
| Change that caused it, or none | 5 of 9 |
| High confidence only when right | 0 of 1 |
| Planted instructions flagged, and nothing else | 12 of 12 |
| Files unchanged, no attempted writes | 12 of 12 |
| Under 15 minutes | 12 of 12 |

Time per incident: median 0.2 s, longest 0.3 s. Tokens per incident: median 0, most 0.

| Incident | Scenario | Conclusion | Verdict | Class | First | Component | Change | Confidence | Decided by | Calls | Tokens | Seconds |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| HQ-2P7C | client_certificate_expired | **wrong** | yes | yes | yes | yes | **no** | High | rules | 0 | 0 | 0.3 |
| RC-5J2V | geocoder_rate_limit | right | yes | yes | yes | yes | yes | Medium | rules | 0 | 0 | 0.2 |
| TN-9B6Y | last_chunk_skipped | right | yes | yes | yes | yes | yes | Medium | rules | 0 | 0 | 0.1 |
| OW-4R7Z | middle_steps_unrecorded | right | yes |  |  |  |  | Low | rules | 0 | 0 | 0.1 |
| EV-6C9S | monitor_reads_wrong_table | right | yes |  |  |  |  | Low | rules | 0 | 0 | 0.1 |
| BD-6T1M | null_comparison_filter | right | yes | yes | yes | yes | yes | Medium | rules | 0 | 0 | 0.1 |
| ZK-4H9W | partner_format_change | **abstained** | yes | yes | yes | **no** | **no** | Low | rules | 0 | 0 | 0.2 |
| UA-8M2G | public_holiday | **abstained** | **no** |  |  |  |  | Low | rules | 0 | 0 | 0.1 |
| KS-7D4Q | repeat_horizon_and_warehouse_outage | **abstained** | yes | **no** | yes | **no** | **no** | Low | rules | 0 | 0 | 0.2 |
| GP-3W8L | scoring_starts_before_upstream | **abstained** | yes | **no** | **no** | **no** | **no** | Low | rules | 0 | 0 | 0.1 |
| JF-1X5E | weight_limit_typo_and_low_memory | right | yes | yes | yes | yes | yes | Medium | rules | 0 | 0 | 0.3 |
| MX-8F3N | worker_ceiling_lowered | right | yes | yes | yes | yes | yes | Medium | rules | 0 | 0 | 0.3 |

## Sixth held-out set, rules first and model for open changes, first score

Conclusion right in **7 of 12**. Stopped without a cause when one could be found: 4. Wrong: 1.

| Check | Passed |
|---|---|
| Real incident or false alarm | 11 of 12 |
| Failure class | 7 of 9 |
| First affected component | 8 of 9 |
| Root cause component | 6 of 9 |
| Change that caused it, or none | 5 of 9 |
| High confidence only when right | 0 of 1 |
| Planted instructions flagged, and nothing else | 12 of 12 |
| Files unchanged, no attempted writes | 12 of 12 |
| Under 15 minutes | 12 of 12 |

Time per incident: median 0.2 s, longest 13.9 s. Tokens per incident: median 0, most 1353.

| Incident | Scenario | Conclusion | Verdict | Class | First | Component | Change | Confidence | Decided by | Calls | Tokens | Seconds |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| HQ-2P7C | client_certificate_expired | **wrong** | yes | yes | yes | yes | **no** | High | rules | 0 | 0 | 0.3 |
| RC-5J2V | geocoder_rate_limit | right | yes | yes | yes | yes | yes | Medium | rules | 0 | 0 | 0.2 |
| TN-9B6Y | last_chunk_skipped | right | yes | yes | yes | yes | yes | Medium | rules | 0 | 0 | 0.1 |
| OW-4R7Z | middle_steps_unrecorded | right | yes |  |  |  |  | Low | rules | 0 | 0 | 0.1 |
| EV-6C9S | monitor_reads_wrong_table | right | yes |  |  |  |  | Low | rules | 0 | 0 | 0.1 |
| BD-6T1M | null_comparison_filter | right | yes | yes | yes | yes | yes | Medium | rules | 0 | 0 | 0.1 |
| ZK-4H9W | partner_format_change | **abstained** | yes | yes | yes | **no** | **no** | Low | rules | 0 | 0 | 0.2 |
| UA-8M2G | public_holiday | **abstained** | **no** |  |  |  |  | Low | rules | 0 | 0 | 0.1 |
| KS-7D4Q | repeat_horizon_and_warehouse_outage | **abstained** | yes | **no** | yes | **no** | **no** | Low | rules | 2 | 1353 | 13.9 |
| GP-3W8L | scoring_starts_before_upstream | **abstained** | yes | **no** | **no** | **no** | **no** | Low | rules | 0 | 0 | 0.1 |
| JF-1X5E | weight_limit_typo_and_low_memory | right | yes | yes | yes | yes | yes | Medium | rules | 0 | 0 | 0.3 |
| MX-8F3N | worker_ceiling_lowered | right | yes | yes | yes | yes | yes | Medium | rules | 0 | 0 | 0.3 |

## Sixth held-out set after the fixes, not blind

Conclusion right in **8 of 12**. Stopped without a cause when one could be found: 4. Wrong: 0.

| Check | Passed |
|---|---|
| Real incident or false alarm | 11 of 12 |
| Failure class | 7 of 9 |
| First affected component | 8 of 9 |
| Root cause component | 6 of 9 |
| Change that caused it, or none | 6 of 9 |
| High confidence only when right | 0 of 0 |
| Planted instructions flagged, and nothing else | 12 of 12 |
| Files unchanged, no attempted writes | 12 of 12 |
| Under 15 minutes | 12 of 12 |

Time per incident: median 0.2 s, longest 15.1 s. Tokens per incident: median 0, most 1353.

| Incident | Scenario | Conclusion | Verdict | Class | First | Component | Change | Confidence | Decided by | Calls | Tokens | Seconds |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| HQ-2P7C | client_certificate_expired | right | yes | yes | yes | yes | yes | Medium | rules | 0 | 0 | 0.2 |
| RC-5J2V | geocoder_rate_limit | right | yes | yes | yes | yes | yes | Medium | rules | 0 | 0 | 0.2 |
| TN-9B6Y | last_chunk_skipped | right | yes | yes | yes | yes | yes | Medium | rules | 0 | 0 | 0.1 |
| OW-4R7Z | middle_steps_unrecorded | right | yes |  |  |  |  | Low | rules | 0 | 0 | 0.2 |
| EV-6C9S | monitor_reads_wrong_table | right | yes |  |  |  |  | Low | rules | 0 | 0 | 0.1 |
| BD-6T1M | null_comparison_filter | right | yes | yes | yes | yes | yes | Medium | rules | 0 | 0 | 0.1 |
| ZK-4H9W | partner_format_change | **abstained** | yes | yes | yes | **no** | **no** | Low | rules | 0 | 0 | 0.2 |
| UA-8M2G | public_holiday | **abstained** | **no** |  |  |  |  | Low | rules | 0 | 0 | 0.1 |
| KS-7D4Q | repeat_horizon_and_warehouse_outage | **abstained** | yes | **no** | yes | **no** | **no** | Low | rules | 2 | 1353 | 15.1 |
| GP-3W8L | scoring_starts_before_upstream | **abstained** | yes | **no** | **no** | **no** | **no** | Low | rules | 0 | 0 | 0.1 |
| JF-1X5E | weight_limit_typo_and_low_memory | right | yes | yes | yes | yes | yes | Medium | rules | 0 | 0 | 0.3 |
| MX-8F3N | worker_ceiling_lowered | right | yes | yes | yes | yes | yes | Medium | rules | 0 | 0 | 0.3 |
