import json
from pathlib import Path

FIXTURE = Path(__file__).resolve().parents[3] / "fixtures" / "shift.json"


def load_shift():
    shift = json.loads(FIXTURE.read_text(encoding="utf-8"))
    return shift["profile"], {trial["id"]: trial for trial in shift["trials"]}
