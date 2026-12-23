"""The frozen study of past insider purchases and contracts (trials A1 and A2). Built by ``build_alt_study.py``."""
from functools import lru_cache
from pathlib import Path
import json


@lru_cache(maxsize=1)
def load():
    return json.loads((Path(__file__).parent/'alt_study.json').read_text())
