# Usage declaration

`scripts/usage.py` writes this file from the `usage.json` of every run committed under `out/`. Do not edit it by hand; change `scripts/usage.md`.

## Model and machine

- Model in every live run: {models}, version `845dbda0ea48`, 7.6B parameters, Q4_K_M, Apache 2.0 licence.
- Ollama 0.40.6 on an Apple M4 Mac with 16 GB of memory. No request left the machine.
- Temperature 0, seed 7, context 16,384 tokens. The settings are in `greengap/config.yaml`, and each package records the prompt versions that it used.
- No external API was used, and no money was spent on models. Support for Gemini is in the code, but it has never been run.

## Totals

{table}

Copies are counted once. The replayed packages in `out/updated/` used no new tokens. Test runs during development were not kept, so they are missing from this table. So is a fourth interrupted run, which was cut off before it wrote its usage. Minutes are the running time of the agent. They leave out the breaks between incidents and any time the machine was asleep.

Each incident has a cap of 25 model calls, 40 tool calls, 250,000 tokens and 10 minutes for the investigation. A reply that is already being written when the time runs out can take a little longer.

## Libraries

pydantic (MIT), PyYAML (MIT), httpx (BSD), Jinja2 (BSD), and pytest (MIT) for the tests.

## Who did what

The team chose the problem and the approach, submitted Level 1, and made the main decisions for Level 2: a free model that runs on a laptop, read-only access, a person who approves every fix, and testing on incidents that the engine had not seen. The team also set the order of the work and decided what was published.

AI tools did much of the building. Claude Code with Claude Opus 5.6 wrote the Level 2 code, tests, practice incidents and documents, directed by the team. Separate Claude helpers, which were not shown the engine, wrote the six held-out sets. Level 1 started from code and sample incidents drafted with Claude. GreenGap does not use Claude when it runs.
