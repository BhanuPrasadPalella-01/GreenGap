A separate Claude helper wrote these 12 incidents on 29 December 2026: nine real ones with a cause to find, two of them with overlapping faults, two false alarms and one that cannot be decided. The helper was told not to open the engine, and it reported that it had not. The files were frozen before the first run, with hashes in `eval/heldout6.sha256`.

The first score, with the engine at commit `6c3ef61`, was 7 of 12, with the rules and with `--quick`. The model was not needed for any answer. On the same incidents, the engine before the last two rounds of work (`a5a56e3`) got 5, and the engine from before all fixes (`cb2a246`) got 3. This is the only set where the fixes raised the score on new incidents. With 12 incidents, the difference is small and may partly be chance.

One answer was wrong with High confidence: a timeout change was blamed although the log said that a certificate had expired. High now needs a change that came right before the trouble.

The last table was made after general fixes for mistakes seen in this set, so it is not a blind score.
