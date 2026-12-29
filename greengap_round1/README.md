# GreenGap
Read-only AI agent that takes one abnormal signal and finds what went wrong, where and why, citing evidence.

**Run** (Python 3, no installs): set `LLM_API_KEY`, `LLM_MODEL`, `LLM_BASE_URL`, then `python agent.py incidents/missing_records`.
Traces and token and tool-call totals are saved in `traces/`.

**Implemented:** LLM tool loop, three read-only tools, check that claims cite retrieved evidence IDs, basic masking, three synthetic sample incidents.

**Added after the submission (29 December 2026):** an answer is refused until every file was read with `read_file`, in all its parts of 6,000 characters. A search or a listing does not count. Files named like an answer key are hidden from the agent. The traces are from before this change. Reading every file does not make the diagnosis right: in a trial with `qwen2.5:7b`, the agent read both files of `missing_records` and still called it a false alarm.

**Limits:** citation IDs are checked, not whether the evidence truly supports the claim. Masking and injection protection are basic. Tools read local files, not live platforms.

**Next:** dependency tracing, metrics tools, hidden-incident testing, Level 2 approval package.

**AI assistance:** initial code and sample incidents were drafted with an AI assistant, named in `USAGE_DECLARATION.md`.
