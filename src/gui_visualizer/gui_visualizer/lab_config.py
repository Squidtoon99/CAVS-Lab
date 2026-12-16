"""Read the same lab settings used by the PowerShell launchers."""
import json
import os
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]


def load_config():
    override = os.environ.get('CAVS_LAB_CONFIG')
    local = REPO / 'config' / 'lab.local.json'
    path = Path(override) if override else local if local.is_file() else REPO / 'config' / 'lab.example.json'
    with path.open(encoding='utf-8-sig') as stream:
        return json.load(stream)
