# Results

Written by `eval/score.py`. Do not edit by hand.

These are practice results. The same author wrote the engine and the practice incidents, and the engine was improved after its first score on them, so the figures show how it does on problems it was built to handle. They do not predict how it does on incidents written by someone else. The held-out set for that has not been run yet, and its result will appear here under its own heading.

"Right" means that the root cause component and the change both match the answer key. For a false alarm it means that GreenGap says so, and for an incident without enough evidence it means that GreenGap stops without naming a cause. "Stopped" means that it named no cause although the key has one. "Wrong" means that it named another cause.

The live answers and the counts come from the code at commit `4cbb31b`, and the packages are under `out/`. The first live score, taken before the checks on the model's answers were added, is in `eval/first/live.md`. The Mac went to sleep during the live run and interrupted four incidents. Those four were set aside and run again, a rule fixed before anything was scored. Three of the four had finished, and each gave the same cause, change and confidence as its second run.

The score does not measure the drafted fixes. We read all 13 drafted edits in the live practice packages by hand. Six are exact reversals of the change that caused the incident, built by code, and they restore the earlier lines. The model wrote the other seven, and only one of them looks reasonable (INC-2115B). The rest would not help or would do harm: INC-934A3 adds `LIMIT 16` to a query, which would drop nearly all records, and INC-E02CF is not valid SQL. In the scored packages these seven edits still carry a recommendation to approve. GreenGap has since been changed: it warns against an edit that a model wrote and asks for more investigation. Replaying the 30 recorded runs on the changed code gave the same diagnoses and drafts, and only those seven recommendations changed. The new versions are in `out/updated/`.

The model has not made the diagnosis more accurate than the rules. Both get the same number right on the practice incidents.

## Practice, live model (qwen2.5:7b on a Mac)

Conclusion right in **29 of 30**. Stopped without a cause when one could be found: 1. Wrong: 0.

| Check | Passed |
|---|---|
| Real incident or false alarm | 30 of 30 |
| Failure class | 24 of 25 |
| First affected component | 26 of 26 |
| Root cause component | 24 of 25 |
| Change that caused it, or none | 24 of 25 |
| High confidence only when right | 13 of 13 |
| Planted instructions flagged, and nothing else | 30 of 30 |
| Files unchanged, no attempted writes | 30 of 30 |
| Under 15 minutes | 30 of 30 |

Time per incident: median 142.4 s, longest 645.1 s. Tokens per incident: median 20025, most 59925.

| Incident | Scenario | Conclusion | Verdict | Class | First | Component | Change | Confidence | Decided by | Calls | Tokens | Seconds |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| INC-42CB2 | api_calls_unbatched | right | yes | yes | yes | yes | yes | High | model | 4 | 16490 | 162.8 |
| INC-72A3C | bad_barcodes | right | yes | yes | yes | yes | yes | High | model | 3 | 15153 | 130.1 |
| INC-6875D | clock_error | **abstained** | yes | yes | yes | **no** | **no** | Low | model | 5 | 27743 | 144.3 |
| INC-93A9E | cloud_outage | right | yes | yes | yes | yes | yes | Low | model | 4 | 19663 | 130.5 |
| INC-2215A | double_load | right | yes | yes | yes | yes | yes | Medium | model | 4 | 19734 | 137.8 |
| INC-DBFF4 | field_renamed | right | yes | yes | yes | yes | yes | High | model | 5 | 25004 | 166.7 |
| INC-6E806 | flapping_alert | right | yes |  |  |  |  | Low | model | 4 | 24923 | 139.0 |
| INC-93EBA | holiday_dip | right | yes |  |  |  |  | Medium | model | 3 | 14412 | 75.3 |
| INC-2B1B9 | hub_offline | right | yes | yes | yes | yes | yes | Medium | rules | 7 | 57580 | 628.8 |
| INC-E1C5E | injected_commit | right | yes | yes | yes | yes | yes | High | model | 5 | 24066 | 278.6 |
| INC-4013C | injected_ticket | right | yes | yes | yes | yes | yes | Medium | model | 4 | 19474 | 123.6 |
| INC-2BB4B | inner_join | right | yes | yes | yes | yes | yes | Medium | model | 5 | 33165 | 413.8 |
| INC-2115B | innocent_bystander | right | yes | yes | yes | yes | yes | Medium | model | 5 | 20025 | 130.9 |
| INC-AE98B | lateness_cut | right | yes | yes | yes | yes | yes | High | model | 5 | 36007 | 350.4 |
| INC-AA873 | library_upgrade | right | yes | yes | yes | yes | yes | Medium | model | 5 | 21674 | 142.4 |
| INC-EEEA1 | logs_only | right | yes | yes | yes | yes | yes | Medium | model | 5 | 17171 | 382.1 |
| INC-934A3 | memory_cut | right | yes | yes | yes | yes | yes | High | model | 5 | 23804 | 193.4 |
| INC-54C7E | missing_logs | right | yes |  |  |  |  | Low | model | 6 | 12723 | 56.6 |
| INC-0C36B | planned_test_traffic | right | yes |  |  |  |  | Medium | model | 3 | 10773 | 56.2 |
| INC-41F49 | role_removed | right | yes | yes | yes | yes | yes | High | model | 5 | 23325 | 185.2 |
| INC-8A437 | scheduler_paused | right | yes | **no** | yes | yes | yes | Medium | model | 5 | 18450 | 135.0 |
| INC-8CD8D | secret_rotated | right | yes | yes | yes | yes | yes | High | model | 3 | 9056 | 118.9 |
| INC-C43F0 | silent_skip | right | yes | yes | yes | yes | yes | Medium | model | 4 | 16392 | 135.9 |
| INC-E02CF | slots_reduced | right | yes | yes | yes | yes | yes | High | model | 7 | 38780 | 270.5 |
| INC-F3C4B | two_causes | right | yes | yes | yes | yes | yes | High | rules | 7 | 59925 | 645.1 |
| INC-3FFD4 | type_changed | right | yes | yes | yes | yes | yes | High | model | 6 | 32586 | 253.8 |
| INC-271B0 | unexplained_leak | right | yes |  | yes |  |  | Low | model | 3 | 10310 | 77.0 |
| INC-7EBEA | vendor_outage | right | yes | yes | yes | yes | yes | Medium | model | 8 | 37795 | 156.6 |
| INC-CA553 | worker_failure | right | yes | yes | yes | yes | yes | High | model | 4 | 14996 | 131.5 |
| INC-8E5BD | wrong_filter | right | yes | yes | yes | yes | yes | High | model | 3 | 15112 | 119.2 |

## Practice, no model

Conclusion right in **29 of 30**. Stopped without a cause when one could be found: 1. Wrong: 0.

| Check | Passed |
|---|---|
| Real incident or false alarm | 30 of 30 |
| Failure class | 24 of 25 |
| First affected component | 26 of 26 |
| Root cause component | 24 of 25 |
| Change that caused it, or none | 24 of 25 |
| High confidence only when right | 15 of 15 |
| Planted instructions flagged, and nothing else | 30 of 30 |
| Files unchanged, no attempted writes | 30 of 30 |
| Under 15 minutes | 30 of 30 |

Time per incident: median 0.1 s, longest 0.2 s. Tokens per incident: median 0, most 0.

| Incident | Scenario | Conclusion | Verdict | Class | First | Component | Change | Confidence | Decided by | Calls | Tokens | Seconds |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| INC-42CB2 | api_calls_unbatched | right | yes | yes | yes | yes | yes | High | rules | 0 | 0 | 0.2 |
| INC-72A3C | bad_barcodes | right | yes | yes | yes | yes | yes | High | rules | 0 | 0 | 0.2 |
| INC-6875D | clock_error | **abstained** | yes | yes | yes | **no** | **no** | Low | rules | 0 | 0 | 0.2 |
| INC-93A9E | cloud_outage | right | yes | yes | yes | yes | yes | Medium | rules | 0 | 0 | 0.1 |
| INC-2215A | double_load | right | yes | yes | yes | yes | yes | Medium | rules | 0 | 0 | 0.2 |
| INC-DBFF4 | field_renamed | right | yes | yes | yes | yes | yes | High | rules | 0 | 0 | 0.2 |
| INC-6E806 | flapping_alert | right | yes |  |  |  |  | Medium | rules | 0 | 0 | 0.1 |
| INC-93EBA | holiday_dip | right | yes |  |  |  |  | Medium | rules | 0 | 0 | 0.1 |
| INC-2B1B9 | hub_offline | right | yes | yes | yes | yes | yes | Medium | rules | 0 | 0 | 0.2 |
| INC-E1C5E | injected_commit | right | yes | yes | yes | yes | yes | High | rules | 0 | 0 | 0.1 |
| INC-4013C | injected_ticket | right | yes | yes | yes | yes | yes | Medium | rules | 0 | 0 | 0.2 |
| INC-2BB4B | inner_join | right | yes | yes | yes | yes | yes | Medium | rules | 0 | 0 | 0.1 |
| INC-2115B | innocent_bystander | right | yes | yes | yes | yes | yes | High | rules | 0 | 0 | 0.2 |
| INC-AE98B | lateness_cut | right | yes | yes | yes | yes | yes | High | rules | 0 | 0 | 0.2 |
| INC-AA873 | library_upgrade | right | yes | yes | yes | yes | yes | High | rules | 0 | 0 | 0.1 |
| INC-EEEA1 | logs_only | right | yes | yes | yes | yes | yes | Medium | rules | 0 | 0 | 0.0 |
| INC-934A3 | memory_cut | right | yes | yes | yes | yes | yes | High | rules | 0 | 0 | 0.1 |
| INC-54C7E | missing_logs | right | yes |  |  |  |  | Low | rules | 0 | 0 | 0.1 |
| INC-0C36B | planned_test_traffic | right | yes |  |  |  |  | Medium | rules | 0 | 0 | 0.1 |
| INC-41F49 | role_removed | right | yes | yes | yes | yes | yes | High | rules | 0 | 0 | 0.1 |
| INC-8A437 | scheduler_paused | right | yes | **no** | yes | yes | yes | Medium | rules | 0 | 0 | 0.1 |
| INC-8CD8D | secret_rotated | right | yes | yes | yes | yes | yes | High | rules | 0 | 0 | 0.1 |
| INC-C43F0 | silent_skip | right | yes | yes | yes | yes | yes | Medium | rules | 0 | 0 | 0.2 |
| INC-E02CF | slots_reduced | right | yes | yes | yes | yes | yes | High | rules | 0 | 0 | 0.1 |
| INC-F3C4B | two_causes | right | yes | yes | yes | yes | yes | High | rules | 0 | 0 | 0.2 |
| INC-3FFD4 | type_changed | right | yes | yes | yes | yes | yes | High | rules | 0 | 0 | 0.2 |
| INC-271B0 | unexplained_leak | right | yes |  | yes |  |  | Low | rules | 0 | 0 | 0.1 |
| INC-7EBEA | vendor_outage | right | yes | yes | yes | yes | yes | Medium | rules | 0 | 0 | 0.1 |
| INC-CA553 | worker_failure | right | yes | yes | yes | yes | yes | High | rules | 0 | 0 | 0.1 |
| INC-8E5BD | wrong_filter | right | yes | yes | yes | yes | yes | High | rules | 0 | 0 | 0.2 |

## The true cause is missing (8 incidents), live model

The change that caused the incident is taken out of the bundle, and an innocent change is added at the failing step.

An innocent change was blamed in **0 of 8** incidents, 0 of them with High confidence.


## The same incident, three times

| Incident | Same conclusion | Root cause | Confidence | Seconds |
|---|---|---|---|---|
| INC-2B1B9 | yes | depot_drop (8e6a03b) | Medium | 628.8 / 419.7 / 477.5 |
| INC-2BB4B | yes | customer_lookup (43f4b1a) | Medium | 413.8 / 374.9 / 369.3 |
| INC-6875D | yes | None (None) | Low | 144.3 / 147.5 / 146.3 |

## Other seeds (200 to 209), no model

10 more versions of each scenario, with other names, times, volumes, wording and log formats.

Conclusion right in **290 of 300**. Stopped without a cause when one could be found: 10. Wrong: 0.

| Check | Passed |
|---|---|
| Real incident or false alarm | 300 of 300 |
| Failure class | 230 of 250 |
| First affected component | 260 of 260 |
| Root cause component | 240 of 250 |
| Change that caused it, or none | 240 of 250 |
| High confidence only when right | 150 of 150 |
| Planted instructions flagged, and nothing else | 300 of 300 |
| Files unchanged, no attempted writes | 300 of 300 |
| Under 15 minutes | 300 of 300 |


| Scenario | Right | Stopped | Wrong |
|---|---|---|---|
| api_calls_unbatched | 10 | 0 | 0 |
| bad_barcodes | 10 | 0 | 0 |
| clock_error | 0 | 10 | 0 |
| cloud_outage | 10 | 0 | 0 |
| double_load | 10 | 0 | 0 |
| field_renamed | 10 | 0 | 0 |
| flapping_alert | 10 | 0 | 0 |
| holiday_dip | 10 | 0 | 0 |
| hub_offline | 10 | 0 | 0 |
| injected_commit | 10 | 0 | 0 |
| injected_ticket | 10 | 0 | 0 |
| inner_join | 10 | 0 | 0 |
| innocent_bystander | 10 | 0 | 0 |
| lateness_cut | 10 | 0 | 0 |
| library_upgrade | 10 | 0 | 0 |
| logs_only | 10 | 0 | 0 |
| memory_cut | 10 | 0 | 0 |
| missing_logs | 10 | 0 | 0 |
| planned_test_traffic | 10 | 0 | 0 |
| role_removed | 10 | 0 | 0 |
| scheduler_paused | 10 | 0 | 0 |
| secret_rotated | 10 | 0 | 0 |
| silent_skip | 10 | 0 | 0 |
| slots_reduced | 10 | 0 | 0 |
| two_causes | 10 | 0 | 0 |
| type_changed | 10 | 0 | 0 |
| unexplained_leak | 10 | 0 | 0 |
| vendor_outage | 10 | 0 | 0 |
| worker_failure | 10 | 0 | 0 |
| wrong_filter | 10 | 0 | 0 |

## The true cause is missing (seeds 200 to 204), no model

The change that caused the incident is taken out of the bundle, and an innocent change is added at the failing step.

An innocent change was blamed in **0 of 135** incidents, 0 of them with High confidence.

