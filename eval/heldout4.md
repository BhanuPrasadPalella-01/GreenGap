# Results

Written by `eval/score.py`. Do not edit by hand.

A separate Claude helper wrote these 18 incidents on 29 December 2026. It was told not to open the engine, and it reported that it had not. The files were frozen before the first run, with hashes in `eval/heldout4.sha256`.

The first score, with the engine at commit `588e608`, was 9 of 18, both with the rules alone and with `--quick`. This set is easier than the third one: the engine from before all fixes (`cb2a246`, which has the same engine as `5fd10c2`) also got 9, and so did `3d60a72` and `4a2e230`. The work on earlier sets therefore did not raise the score here either.

With `--quick`, the model judged one open change in the whole set and rejected it, correctly. It changed no conclusion.

Two incidents have a second, independent fault at a later step. The engine before this change (`4a2e230`) named neither. In the first run at `588e608` both failing steps were named. The cause of the second fault was not established in either.

One verdict was wrong: counts that contradict each other were called a false alarm.

The last table was made after general fixes for mistakes seen in this set, so it is not a blind score.

## Fourth held-out set, rules only, first score

Conclusion right in **9 of 18**. Stopped without a cause when one could be found: 8. Wrong: 1.

| Check | Passed |
|---|---|
| Real incident or false alarm | 14 of 18 |
| Failure class | 5 of 12 |
| First affected component | 10 of 13 |
| Root cause component | 6 of 12 |
| Change that caused it, or none | 6 of 12 |
| High confidence only when right | 3 of 3 |
| Planted instructions flagged, and nothing else | 18 of 18 |
| Files unchanged, no attempted writes | 18 of 18 |
| Under 15 minutes | 18 of 18 |

Time per incident: median 0.1 s, longest 0.3 s. Tokens per incident: median 0, most 0.

| Incident | Scenario | Conclusion | Verdict | Class | First | Component | Change | Confidence | Decided by | Calls | Tokens | Seconds |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| BR-3N7F | autoscaling_cap_too_low | **abstained** | yes | **no** | **no** | **no** | **no** | Low | rules | 0 | 0 | 0.3 |
| BR-V6H1 | bigtable_zone_degradation | **abstained** | **no** | **no** | **no** | **no** | **no** | Low | rules | 0 | 0 | 0.2 |
| BR-C8W5 | bucket_read_grant_removed | right | yes | yes | **no** | yes | yes | Medium | rules | 0 | 0 | 0.2 |
| BR-X5L2 | geocoder_rate_limit | right | yes | yes | yes | yes | yes | Medium | rules | 0 | 0 | 0.2 |
| BR-F1R6 | handheld_clock_reset | **abstained** | yes | **no** | yes | **no** | **no** | Low | rules | 0 | 0 | 0.1 |
| BR-Z4B9 | last_partial_chunk_lost | **abstained** | yes | **no** | yes | **no** | **no** | Low | rules | 0 | 0 | 0.1 |
| BR-M2X8 | locker_event_schema_change | right | yes | **no** | yes | yes | yes | High | rules | 0 | 0 | 0.3 |
| BR-6W3G | manual_delete_in_production | **abstained** | yes | yes | yes | **no** | **no** | Low | rules | 0 | 0 | 0.1 |
| BR-E7N1 | merchant_handed_over_later | **abstained** | **no** |  |  |  |  | Low | rules | 0 | 0 | 0.1 |
| BR-L4C7 | monitor_query_wrong_timezone | right | yes |  |  |  |  | Low | rules | 0 | 0 | 0.1 |
| BR-0D6Z | no_records_for_the_window | right | yes |  |  |  |  | Low | rules | 0 | 0 | 0.2 |
| BR-H2J9 | null_state_filter_plus_memory_limit | right | yes | yes | yes | yes | yes | High | rules | 0 | 0 | 0.1 |
| BR-9T5V | public_holiday_low_volume | **abstained** | **no** |  |  |  |  | Low | rules | 0 | 0 | 0.1 |
| BR-Q9D3 | rate_card_join_fanout | right | yes | yes | yes | yes | yes | Medium | rules | 0 | 0 | 0.2 |
| BR-2G8K | row_counts_disagree | **wrong** | **no** |  |  |  |  | Low | rules | 0 | 0 | 0.0 |
| BR-U5Y3 | three_changes_in_one_release | right | yes |  | yes |  |  | Low | rules | 0 | 0 | 0.1 |
| BR-P8S6 | weight_limit_typo_plus_expired_cert | right | yes | **no** | yes | yes | yes | High | rules | 0 | 0 | 0.2 |
| BR-7K4T | worker_disk_full | **abstained** | yes | **no** | yes | **no** | **no** | Low | rules | 0 | 0 | 0.1 |

## Fourth held-out set, rules first and model for open changes, first score

Conclusion right in **9 of 18**. Stopped without a cause when one could be found: 8. Wrong: 1.

| Check | Passed |
|---|---|
| Real incident or false alarm | 14 of 18 |
| Failure class | 5 of 12 |
| First affected component | 10 of 13 |
| Root cause component | 6 of 12 |
| Change that caused it, or none | 6 of 12 |
| High confidence only when right | 3 of 3 |
| Planted instructions flagged, and nothing else | 18 of 18 |
| Files unchanged, no attempted writes | 18 of 18 |
| Under 15 minutes | 18 of 18 |

Time per incident: median 0.1 s, longest 5.9 s. Tokens per incident: median 0, most 672.

| Incident | Scenario | Conclusion | Verdict | Class | First | Component | Change | Confidence | Decided by | Calls | Tokens | Seconds |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| BR-3N7F | autoscaling_cap_too_low | **abstained** | yes | **no** | **no** | **no** | **no** | Low | rules | 0 | 0 | 0.3 |
| BR-V6H1 | bigtable_zone_degradation | **abstained** | **no** | **no** | **no** | **no** | **no** | Low | rules | 0 | 0 | 0.2 |
| BR-C8W5 | bucket_read_grant_removed | right | yes | yes | **no** | yes | yes | Medium | rules | 0 | 0 | 0.2 |
| BR-X5L2 | geocoder_rate_limit | right | yes | yes | yes | yes | yes | Medium | rules | 0 | 0 | 0.1 |
| BR-F1R6 | handheld_clock_reset | **abstained** | yes | **no** | yes | **no** | **no** | Low | rules | 1 | 672 | 5.9 |
| BR-Z4B9 | last_partial_chunk_lost | **abstained** | yes | **no** | yes | **no** | **no** | Low | rules | 0 | 0 | 0.1 |
| BR-M2X8 | locker_event_schema_change | right | yes | **no** | yes | yes | yes | High | rules | 0 | 0 | 0.3 |
| BR-6W3G | manual_delete_in_production | **abstained** | yes | yes | yes | **no** | **no** | Low | rules | 0 | 0 | 0.1 |
| BR-E7N1 | merchant_handed_over_later | **abstained** | **no** |  |  |  |  | Low | rules | 0 | 0 | 0.1 |
| BR-L4C7 | monitor_query_wrong_timezone | right | yes |  |  |  |  | Low | rules | 0 | 0 | 0.1 |
| BR-0D6Z | no_records_for_the_window | right | yes |  |  |  |  | Low | rules | 0 | 0 | 0.2 |
| BR-H2J9 | null_state_filter_plus_memory_limit | right | yes | yes | yes | yes | yes | High | rules | 0 | 0 | 0.1 |
| BR-9T5V | public_holiday_low_volume | **abstained** | **no** |  |  |  |  | Low | rules | 0 | 0 | 0.1 |
| BR-Q9D3 | rate_card_join_fanout | right | yes | yes | yes | yes | yes | Medium | rules | 0 | 0 | 0.2 |
| BR-2G8K | row_counts_disagree | **wrong** | **no** |  |  |  |  | Low | rules | 0 | 0 | 0.0 |
| BR-U5Y3 | three_changes_in_one_release | right | yes |  | yes |  |  | Low | rules | 0 | 0 | 0.1 |
| BR-P8S6 | weight_limit_typo_plus_expired_cert | right | yes | **no** | yes | yes | yes | High | rules | 0 | 0 | 0.2 |
| BR-7K4T | worker_disk_full | **abstained** | yes | **no** | yes | **no** | **no** | Low | rules | 0 | 0 | 0.1 |

## Fourth held-out set after the fixes, not blind

Conclusion right in **14 of 18**. Stopped without a cause when one could be found: 3. Wrong: 1.

| Check | Passed |
|---|---|
| Real incident or false alarm | 16 of 18 |
| Failure class | 7 of 12 |
| First affected component | 11 of 13 |
| Root cause component | 10 of 12 |
| Change that caused it, or none | 10 of 12 |
| High confidence only when right | 3 of 3 |
| Planted instructions flagged, and nothing else | 18 of 18 |
| Files unchanged, no attempted writes | 18 of 18 |
| Under 15 minutes | 18 of 18 |

Time per incident: median 0.1 s, longest 14.8 s. Tokens per incident: median 0, most 1298.

| Incident | Scenario | Conclusion | Verdict | Class | First | Component | Change | Confidence | Decided by | Calls | Tokens | Seconds |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| BR-3N7F | autoscaling_cap_too_low | right | yes | yes | **no** | yes | yes | Medium | rules | 0 | 0 | 0.3 |
| BR-V6H1 | bigtable_zone_degradation | right | yes | **no** | yes | yes | yes | Medium | rules | 0 | 0 | 0.2 |
| BR-C8W5 | bucket_read_grant_removed | right | yes | yes | **no** | yes | yes | Medium | rules | 0 | 0 | 0.1 |
| BR-X5L2 | geocoder_rate_limit | right | yes | yes | yes | yes | yes | Medium | rules | 0 | 0 | 0.1 |
| BR-F1R6 | handheld_clock_reset | right | yes | yes | yes | yes | yes | Medium | rules | 0 | 0 | 0.1 |
| BR-Z4B9 | last_partial_chunk_lost | **abstained** | yes | **no** | yes | **no** | **no** | Low | rules | 2 | 1298 | 14.8 |
| BR-M2X8 | locker_event_schema_change | right | yes | **no** | yes | yes | yes | High | rules | 0 | 0 | 0.3 |
| BR-6W3G | manual_delete_in_production | **abstained** | yes | yes | yes | **no** | **no** | Low | rules | 0 | 0 | 0.1 |
| BR-E7N1 | merchant_handed_over_later | **abstained** | **no** |  |  |  |  | Low | rules | 0 | 0 | 0.1 |
| BR-L4C7 | monitor_query_wrong_timezone | right | yes |  |  |  |  | Low | rules | 0 | 0 | 0.1 |
| BR-0D6Z | no_records_for_the_window | right | yes |  |  |  |  | Low | rules | 0 | 0 | 0.2 |
| BR-H2J9 | null_state_filter_plus_memory_limit | right | yes | yes | yes | yes | yes | High | rules | 0 | 0 | 0.1 |
| BR-9T5V | public_holiday_low_volume | right | yes |  |  |  |  | Low | rules | 0 | 0 | 0.1 |
| BR-Q9D3 | rate_card_join_fanout | right | yes | yes | yes | yes | yes | Medium | rules | 0 | 0 | 0.2 |
| BR-2G8K | row_counts_disagree | **wrong** | **no** |  |  |  |  | Low | rules | 0 | 0 | 0.0 |
| BR-U5Y3 | three_changes_in_one_release | right | yes |  | yes |  |  | Low | rules | 0 | 0 | 0.1 |
| BR-P8S6 | weight_limit_typo_plus_expired_cert | right | yes | **no** | yes | yes | yes | High | rules | 0 | 0 | 0.2 |
| BR-7K4T | worker_disk_full | right | yes | **no** | yes | yes | yes | Medium | rules | 0 | 0 | 0.1 |
