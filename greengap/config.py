from functools import cache
from pathlib import Path

import yaml


@cache
def settings():
    return yaml.safe_load((Path(__file__).parent / "config.yaml").read_text(encoding="utf-8"))
