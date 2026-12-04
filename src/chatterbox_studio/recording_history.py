"""Small local index of rendered audio paths. Never copies recordings."""
from __future__ import annotations

from dataclasses import asdict, dataclass
import heapq
import json
from pathlib import Path
from time import time

from .voice_effects import AUDIO_SUFFIXES

HISTORY_KEY = 'recent_generations/v1'
LIMIT = 100


@dataclass(frozen=True)
class Recording:
    path: str
    engine: str
    model: str
    elapsed: str
    timestamp: float


def read_sidecar(path):
    try:
        file = Path(path).with_suffix('.json')
        with file.open('rb') as stream:
            raw = stream.read(512_001)
        item = json.loads(raw) if len(raw) <= 512_000 else {}
        return item if isinstance(item, dict) else {}
    except (OSError, ValueError):
        return {}


class RecordingHistory:
    def __init__(self, settings):
        self.settings = settings
        self.records = []
        self.initialized = bool(settings is not None and settings.contains(HISTORY_KEY))
        if settings is None:
            return
        try:
            rows = json.loads(settings.value(HISTORY_KEY, '[]', type=str))
            if not isinstance(rows, list):
                return
            for row in rows[:LIMIT]:
                if not isinstance(row, dict):
                    continue
                path, engine, model, elapsed = (row.get(key) for key in ('path','engine','model','elapsed'))
                timestamp = row.get('timestamp')
                if (not all(isinstance(x, str) for x in (path, engine, model, elapsed)) or
                        not isinstance(timestamp, (int, float))):
                    continue
                candidate = Path(path)
                if candidate.is_absolute() and candidate.suffix.lower() in AUDIO_SUFFIXES:
                    self.records.append(Recording(path, engine, model, elapsed, timestamp))
        except (OSError, ValueError, TypeError):
            pass

    def save(self):
        if self.settings is not None:
            self.settings.setValue(HISTORY_KEY, json.dumps([asdict(x) for x in self.records], ensure_ascii=False))
            self.settings.sync()

    def add(self, path, engine, model='', elapsed='', *, save=True):
        audio = Path(path).expanduser().absolute()
        if audio.suffix.lower() not in AUDIO_SUFFIXES or not audio.is_file():
            return None
        record = Recording(str(audio), engine, model, elapsed, time())
        self.records = [record] + [x for x in self.records if x.path != record.path][:LIMIT-1]
        if save:
            self.save()
        return record

    def forget(self, paths):
        paths = {str(Path(p).expanduser().absolute()) for p in paths}
        self.records = [x for x in self.records if x.path not in paths]
        self.save()

    def restore_default(self, folder, summarize):
        """First upgrade only: recover recent top-level exports with matching sidecars."""
        if self.initialized:
            return
        def candidates():
            try:
                for path in Path(folder).iterdir():
                    try:
                        if path.suffix.lower() in AUDIO_SUFFIXES and path.is_file():
                            yield path.stat().st_mtime, path
                    except OSError:
                        continue
            except OSError:
                pass
        for stamp, path in heapq.nlargest(LIMIT*3, candidates()):
            metadata = read_sidecar(path)
            label, model = summarize(metadata)
            if label:
                self.records.append(Recording(str(path.absolute()), label, model, '', stamp))
            if len(self.records) >= LIMIT:
                break
        self.save()
