import json
import math
import os
from pathlib import Path

CONFIG = Path(os.environ.get("APPDATA") or Path.home() / ".config") / "MediaPlayer"
MAX_POSITIONS = 200
MIN_SIZE = (800, 450)
MAX_SAVED_DIMENSION = 32768


def file_key(path):
    size = os.path.getsize(path)
    return f"{os.path.normcase(os.path.abspath(path))}|{size}"


def valid(data):
    if not isinstance(data, dict):
        return False
    size = data.get("size")
    playlist = data.get("playlist")
    positions = data.get("positions")
    return (
        type(data.get("volume")) is int and 0 <= data["volume"] <= 100
        and isinstance(size, list) and len(size) == 2
        and all(type(x) is int and minimum <= x <= MAX_SAVED_DIMENSION
                for x, minimum in zip(size, MIN_SIZE))
        and data.get("hwdec") in ("auto-safe", "no")
        and isinstance(data.get("sub_font"), str) and bool(data["sub_font"].strip())
        and isinstance(playlist, list) and all(isinstance(x, str) and x for x in playlist)
        and isinstance(positions, dict)
        and all(type(t) in (float, int) and math.isfinite(t) and t >= 0
                for t in positions.values())
    )


class Settings:
    def __init__(self, folder=CONFIG):
        self.path = folder / "settings.json"
        self.recovered = False
        self.data = dict(volume=75, size=[1100, 650], hwdec="auto-safe",
                         sub_font="Nirmala UI", playlist=[], positions={})
        if self.path.exists():
            try:
                data = json.loads(self.path.read_text(encoding="utf-8"))
                if not valid(data):
                    raise ValueError("Invalid settings")
                self.data = data
                self.trim()
            except (ValueError, OverflowError, RecursionError):
                self.path.replace(self.path.with_suffix(".json.bak"))
                self.recovered = True

    def trim(self):
        positions = self.data["positions"]
        while len(positions) > MAX_POSITIONS:
            del positions[next(iter(positions))]

    def remember(self, key, seconds):
        if key:
            positions = self.data["positions"]
            positions.pop(key, None)
            if seconds > 0:
                positions[key] = seconds
                self.trim()

    def save(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(self.data, ensure_ascii=False, allow_nan=False),
                       encoding="utf-8")
        tmp.replace(self.path)
