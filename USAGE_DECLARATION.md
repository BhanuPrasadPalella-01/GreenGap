# Usage declaration

`scripts/usage.py` writes this file from the `usage.json` of every run committed under `out/`. Do not edit it by hand; change `scripts/usage.md`.

## Model and machine

- Model in every live run: `qwen2.5:7b` through ollama, version `845dbda0ea48`, 7.6B parameters, Q4_K_M, Apache 2.0 licence.
- Ollama 0.40.6 on an Apple M4 Mac with 16 GB of memory. No request left the machine.
- Temperature 0, seed 7, context 16,384 tokens. The settings are in `greengap/config.yaml`, and each package records the prompt versions that it used.
- No external API was used, and no money was spent on models. Support for Gemini is in the code, but it has never been run.

## Totals

| Runs | Incidents | Model calls | Tool calls | Tokens in | Tokens out | Minutes |
|---|---|---|---|---|---|---|
| First live run: practice, hidden cause and repeats | 44 | 212 | 277 | 996,836 | 90,252 | 145.5 |
| Final practice run | 30 | 142 | 144 | 658,829 | 57,482 | 101.2 |
| Final run with the true cause hidden | 8 | 33 | 45 | 159,849 | 15,288 | 21.9 |
| Final repeats | 6 | 34 | 86 | 216,710 | 21,656 | 32.3 |
| Runs interrupted by sleep, then run again | 3 | 14 | 9 | 60,166 | 5,864 | 24.0 |
| Practice without a model | 30 | 0 | 0 | 0 | 0 | 0.1 |
| Held-out set | 12 | 58 | 48 | 280,670 | 22,582 | 42.8 |
| Held-out set without a model | 12 | 0 | 0 | 0 | 0 | 0.0 |
| Second held-out set | 12 | 63 | 55 | 324,215 | 29,724 | 52.5 |
| Second held-out set without a model | 12 | 0 | 0 | 0 | 0 | 0.1 |
| Third held-out set without a model | 18 | 0 | 0 | 0 | 0 | 0.1 |
| Fourth held-out set, rules first and model for open changes | 18 | 2 | 0 | 1,106 | 192 | 0.3 |
| Fifth held-out set, rules first and model for open changes | 8 | 2 | 0 | 905 | 132 | 0.2 |
| Sixth held-out set, rules first and model for open changes | 12 | 2 | 0 | 1,163 | 190 | 0.3 |
| **Total** | 225 | 562 | 664 | 2,700,449 | 243,362 | 421.3 |

Copies are counted once. The replayed packages in `out/updated/` used no new tokens. Test runs during development were not kept, so they are missing from this table. So is a fourth interrupted run, which was cut off before it wrote its usage. Minutes are the running time of the agent. They leave out the breaks between incidents and any time the machine was asleep.

Each incident has a cap of 25 model calls, 40 tool calls, 250,000 tokens and 10 minutes for the investigation. A reply that is already being written when the time runs out can take a little longer.

## Libraries

pydantic (MIT), PyYAML (MIT), httpx (BSD), Jinja2 (BSD), and pytest (MIT) for the tests.

## Who did what

The team chose the problem and the approach, submitted Level 1, and made the main decisions for Level 2: a free model that runs on a laptop, read-only access, a person who approves every fix, and testing on incidents that the engine had not seen. The team also set the order of the work and decided what was published.

AI tools did much of the building. Claude Code with Claude Opus 5.6 wrote the Level 2 code, tests, practice incidents and documents, directed by the team. Separate Claude helpers, which were not shown the engine, wrote the six held-out sets. Level 1 started from code and sample incidents drafted with Claude. GreenGap does not use Claude when it runs.
