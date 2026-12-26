# Changelog

## Engine changes after the first practice score (26 Dec 2026)

First score without a model, on the 30 practice incidents: 16 right, 14 stopped without a cause, 0 wrong. The tables are in `eval/first/`. An earlier run had given the same totals, but the counts in some generated log lines did not match the run records, so the generator was corrected and the score taken again. Nothing in the answer keys changed afterwards. The changes below are rules about kinds of evidence, and `tests/test_no_hardcoding.py` checks that no text from the practice incidents is in the engine.

- Log lines that give a reason but no count now link a change to a loss, with the amount taken from the run records.
- When records vanish without a log entry, an edited line that can cause this (a join, a filter, a write mode) links a change to the loss. The amount stays unproven, so confidence is at most Medium.
- A schedule that was paused or switched off now explains runs that stopped.
- An error in which another service gives up is reported as an outage of that service, but only when no recent change could explain it.
- A planned event explains a jump in filtered records only if it names the step, the filter and about the right share. It never explains records that were lost, late or rejected.
- "The job failed" no longer outweighs a specific class such as permissions or rate limits.
- A change that nothing connects to the effect now gives Low confidence, even if the model names it.
- Host names with a port and library names in error messages are no longer mistaken for field names.

A second check found a fault in the first version of these rules. With the true cause removed from each bundle and an innocent change added at the failing step, that change was blamed in 21 of 162 incidents, 2 of them with High confidence. The rules had trusted a change's summary. They now need an edited line, and the same check gives 0 of 162.
