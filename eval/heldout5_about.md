A separate Claude helper wrote these 8 incidents on 29 December 2026 to test overlapping faults. Six have two independent faults, and two have one fault with a later step that fails because of it. The helper was told not to open the engine, and it reported that it had not. The files were frozen before the first run, with hashes in `eval/heldout5.sha256`.

The first score, with the engine at commit `7d7f6d1`, was 1 of 8 with the rules. The engine before this work (`a5a56e3`) got the same. With `--quick` it was also 1 of 8, and the model blamed an innocent change once: a renamed local variable.

In the first run the engine named the second failing step in 3 of the 6 incidents with two faults, and its cause in 1 of the 5 where the evidence gives one. It did not present either knock-on failure as a separate fault, which the earlier engine did once.

The last table was made after general fixes for mistakes seen in this set, so it is not a blind score. The one wrong answer names the second fault as if it were the first.
