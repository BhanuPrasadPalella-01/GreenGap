# How to run GreenGap

You need Python 3.11 or newer and Git. You do not need an API key, a language model or an account. The first run downloads a few small Python packages, so it needs the internet.

## Run the demo

On macOS or Linux, open a terminal and type:

```bash
git clone https://github.com/BhanuPrasadPalella-01/GreenGap
cd GreenGap
./run.sh demo
```

This investigates the 30 practice incidents, which takes a few seconds, and then prints:

```
Reports: http://127.0.0.1:8080/  (Ctrl+C stops the server)
```

Open that address in a browser.

On Windows, use WSL with the commands above, or type these in PowerShell. We have not tested GreenGap on Windows.

```powershell
git clone https://github.com/BhanuPrasadPalella-01/GreenGap
cd GreenGap
py -3 -m venv .venv
.venv\Scripts\python -m pip install -e .
.venv\Scripts\greengap run incidents --provider none
.venv\Scripts\greengap serve
```

## Watch a running pipeline

```bash
./run.sh live
```

This starts a small SQL pipeline in a SQLite database under `out/`, checks that it is healthy, and changes one job. GreenGap reads the database through a read-only connection, notices that records go missing, and writes a package. The last lines show a command that tries the proposed fix on a copy of the database and counts the records again. The pipeline itself is not changed.

To watch the pipeline yourself, use two terminals: run `.venv/bin/greengap watch <database>` in one, and `.venv/bin/python scripts/local_platform.py break <database> --fault filter` in the other.

## What to look at

The first page suggests four incidents to open: a clear cause, a case where no cause could be shown, a case where the data tries to give the AI orders, and a false alarm. The rest are listed below them.

The top of each report fits on one laptop screen. Read it in order:

1. **Records**: how many went in, how many came out, and where the rest went.
2. **Recent changes**: the one named as the cause, and the ones that were cleared.
3. **Impact**: how much was affected, and what is still open.
4. **Proposed fix**: always marked NOT APPLIED.
5. **Your decision**: type a name and choose. The choice is saved in `out/decisions/` and nothing else happens.

The menu at the top jumps to the evidence, the timeline, the confidence rules and the read-only proof. "Next to decide" opens the next incident that has no decision.

## Run your own incident

```bash
./run.sh path/to/incident --provider none
./run.sh serve
```

The path can be one incident folder or a folder of them. The README lists the files that GreenGap reads.

## Run it with a language model

The model runs on your own computer with [Ollama](https://ollama.com). The download is about 5 GB.

```bash
ollama pull qwen2.5:7b
./run.sh incidents/INC-934A3
```

One incident takes about 2.5 minutes on an Apple M4 with 16 GB. With `--quick`, the rules decide first and the model only reads the changes that they leave open, which takes seconds:

```bash
./run.sh incidents --quick
```

To see the reports from our own runs with this model, without installing it:

```bash
./run.sh serve --out out/practice
```

## If something goes wrong

| What you see | What to do |
|---|---|
| `GreenGap needs Python 3.11 or newer` | Install it from [python.org](https://www.python.org/downloads/), then run the command again |
| `ensurepip is not available` on Ubuntu or Debian | Run `sudo apt install python3-venv`, delete the `.venv` folder, and try again |
| The port is already in use | Run `./run.sh serve --port 8090` and open http://127.0.0.1:8090/ |
| `permission denied: ./run.sh` | Run `sh run.sh demo` |
| "No reports yet" on the page | Run `./run.sh incidents/ --provider none` first |
| The first install stopped halfway | Delete the `.venv` folder and run the command again |

If Python is missing but Docker is running, `./run.sh path/to/incident` uses the Dockerfile. The image has not been built or tested yet, and showing the reports needs Python either way.
