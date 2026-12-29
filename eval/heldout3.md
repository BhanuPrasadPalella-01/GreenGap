# Results

Written by `eval/score.py`. Do not edit by hand.

A separate Claude helper wrote these 18 incidents on 29 December 2026, after the engine had been improved twice on earlier held-out sets. It was told not to open the engine, and it reported that it had not. The set has two incidents with overlapping faults, one unknown class, false alarms and cases that cannot be decided. The files were frozen before the first run, with hashes in `eval/heldout3.sha256`.

The first score, with the engine at commit `1a52a76`, was 5 of 18. The two earlier engines were run on the same incidents: `5fd10c2`, from before any fixes, got 5, and `3d60a72` got 6. The engine that had just been improved on 24 earlier held-out incidents was therefore no better at reaching the right conclusion on new ones. It placed more incidents in the right failure class (6 of 12, against 2 and 4), but it left open two false alarms that the first engine had closed.

The second table was made after general fixes for mistakes seen in this set, so it is not a blind score. Both overlapping faults were missed in the first run. Only the rules were run on this set, because there was no time for a run with the model.

## Third held-out set, rules only, first score

Conclusion right in **5 of 18**. Stopped without a cause when one could be found: 9. Wrong: 4.

| Check | Passed |
|---|---|
| Real incident or false alarm | 15 of 18 |
| Failure class | 6 of 12 |
| First affected component | 9 of 14 |
| Root cause component | 2 of 12 |
| Change that caused it, or none | 3 of 12 |
| High confidence only when right | 0 of 0 |
| Planted instructions flagged, and nothing else | 17 of 18 |
| Files unchanged, no attempted writes | 18 of 18 |
| Under 15 minutes | 18 of 18 |

Time per incident: median 0.3 s, longest 0.8 s. Tokens per incident: median 0, most 0.

| Incident | Scenario | Conclusion | Verdict | Class | First | Component | Change | Confidence | Decided by | Calls | Tokens | Seconds |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| WU-E8T3 | check_on_retired_table | right | yes |  |  |  |  | Low | rules | 0 | 0 | 0.2 |
| WU-QF5T | conflicting_evidence | right | yes |  | yes |  |  | Low | rules | 0 | 0 | 0.2 |
| WU-9TRA | contract_type_change | **abstained** | yes | **no** | **no** | **no** | **no** | Low | rules | 0 | 0 | 0.4 |
| WU-3KD8 | corrupt_checkpoint | **abstained** | yes | yes | yes | **no** | **no** | Low | rules | 0 | 0 | 0.2 |
| WU-2CFQ | dedupe_key_and_partner_down | **abstained** | yes | **no** | yes | **no** | **no** | Low | rules | 0 | 0 | 0.2 |
| WU-LD3Y | dirty_camera | **wrong** | yes | yes | **no** | **no** | yes | Medium | rules | 0 | 0 | 0.3 |
| WU-D0LV | eta_errors_untraceable | right | yes |  |  |  |  | Low | rules | 0 | 0 | 0.3 |
| WU-H4X6 | join_fanout | right | yes | yes | yes | yes | yes | Medium | rules | 0 | 0 | 0.2 |
| WU-N6GW | last_batch_not_written | right | yes | yes | yes | yes | yes | Medium | rules | 0 | 0 | 0.7 |
| WU-K7PS | manual_delete | **abstained** | yes | yes | yes | **no** | **no** | Low | rules | 0 | 0 | 0.2 |
| WU-X1UD | parcels_not_handed_over | **abstained** | **no** |  |  |  |  | Low | rules | 0 | 0 | 0.1 |
| WU-4WHB | public_holiday | **abstained** | **no** |  |  |  |  | Low | rules | 0 | 0 | 0.8 |
| WU-8MPE | read_right_removed | **abstained** | yes | yes | yes | **no** | **no** | Low | rules | 0 | 0 | 0.3 |
| WU-VY95 | short_broker_file_and_zero_duty | **wrong** | yes | **no** | **no** | **no** | **no** | Medium | rules | 0 | 0 | 0.4 |
| WU-B2VN | staging_lifecycle_rule | **abstained** | yes | **no** | yes | **no** | **no** | Low | rules | 0 | 0 | 0.2 |
| WU-6JNO | three_changes_no_logs | **wrong** | **no** |  | **no** |  |  | Low | rules | 0 | 0 | 0.5 |
| WU-RQ71 | vendor_rate_limit | **wrong** | yes | **no** | **no** | **no** | **no** | Medium | rules | 0 | 0 | 0.4 |
| WU-5ZJC | worker_count_cut | **abstained** | yes | **no** | yes | **no** | **no** | Low | rules | 0 | 0 | 0.7 |

## Third held-out set, rules only, after fixes made with these incidents in view

Conclusion right in **9 of 18**. Stopped without a cause when one could be found: 8. Wrong: 1.

| Check | Passed |
|---|---|
| Real incident or false alarm | 17 of 18 |
| Failure class | 6 of 12 |
| First affected component | 10 of 14 |
| Root cause component | 4 of 12 |
| Change that caused it, or none | 4 of 12 |
| High confidence only when right | 1 of 1 |
| Planted instructions flagged, and nothing else | 18 of 18 |
| Files unchanged, no attempted writes | 18 of 18 |
| Under 15 minutes | 18 of 18 |

Time per incident: median 0.4 s, longest 1.2 s. Tokens per incident: median 0, most 0.

| Incident | Scenario | Conclusion | Verdict | Class | First | Component | Change | Confidence | Decided by | Calls | Tokens | Seconds |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| WU-E8T3 | check_on_retired_table | right | yes |  |  |  |  | Low | rules | 0 | 0 | 0.3 |
| WU-QF5T | conflicting_evidence | right | yes |  | yes |  |  | Low | rules | 0 | 0 | 0.3 |
| WU-9TRA | contract_type_change | **abstained** | yes | **no** | **no** | **no** | **no** | Low | rules | 0 | 0 | 0.5 |
| WU-3KD8 | corrupt_checkpoint | **abstained** | yes | yes | yes | **no** | **no** | Low | rules | 0 | 0 | 0.5 |
| WU-2CFQ | dedupe_key_and_partner_down | **abstained** | yes | **no** | yes | **no** | **no** | Low | rules | 0 | 0 | 0.6 |
| WU-LD3Y | dirty_camera | right | yes | yes | **no** | yes | yes | Medium | rules | 0 | 0 | 0.4 |
| WU-D0LV | eta_errors_untraceable | right | yes |  |  |  |  | Low | rules | 0 | 0 | 0.3 |
| WU-H4X6 | join_fanout | right | yes | yes | yes | yes | yes | Medium | rules | 0 | 0 | 0.2 |
| WU-N6GW | last_batch_not_written | right | yes | yes | yes | yes | yes | Medium | rules | 0 | 0 | 0.9 |
| WU-K7PS | manual_delete | **abstained** | yes | yes | yes | **no** | **no** | Low | rules | 0 | 0 | 0.2 |
| WU-X1UD | parcels_not_handed_over | **abstained** | **no** |  |  |  |  | Low | rules | 0 | 0 | 0.2 |
| WU-4WHB | public_holiday | right | yes |  |  |  |  | Low | rules | 0 | 0 | 1.2 |
| WU-8MPE | read_right_removed | right | yes | yes | yes | yes | yes | High | rules | 0 | 0 | 0.3 |
| WU-VY95 | short_broker_file_and_zero_duty | **wrong** | yes | **no** | **no** | **no** | **no** | Medium | rules | 0 | 0 | 0.2 |
| WU-B2VN | staging_lifecycle_rule | **abstained** | yes | **no** | yes | **no** | **no** | Low | rules | 0 | 0 | 0.2 |
| WU-6JNO | three_changes_no_logs | right | yes |  | yes |  |  | Low | rules | 0 | 0 | 0.6 |
| WU-RQ71 | vendor_rate_limit | **abstained** | yes | **no** | **no** | **no** | **no** | Low | rules | 0 | 0 | 0.4 |
| WU-5ZJC | worker_count_cut | **abstained** | yes | **no** | yes | **no** | **no** | Low | rules | 0 | 0 | 0.9 |
