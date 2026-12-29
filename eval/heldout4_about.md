A separate Claude helper wrote these 18 incidents on 29 December 2026. It was told not to open the engine, and it reported that it had not. The files were frozen before the first run, with hashes in `eval/heldout4.sha256`.

The first score, with the engine at commit `588e608`, was 9 of 18, both with the rules alone and with `--quick`. This set is easier than the third one: the engine from before all fixes (`cb2a246`, which has the same engine as `5fd10c2`) also got 9, and so did `3d60a72` and `4a2e230`. The work on earlier sets therefore did not raise the score here either.

With `--quick`, the model judged one open change in the whole set and rejected it, correctly. It changed no conclusion.

Two incidents have a second, independent fault at a later step. The engine before this change (`4a2e230`) named neither. In the first run at `588e608` both failing steps were named. The cause of the second fault was not established in either.

One verdict was wrong: counts that contradict each other were called a false alarm.

The last table was made after general fixes for mistakes seen in this set, so it is not a blind score.
