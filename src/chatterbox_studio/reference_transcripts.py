"""Optional local transcripts keyed by the audio bytes, not by filename."""
from hashlib import file_digest
from pathlib import Path

from PyQt6.QtCore import QSettings


def _key(path):
    path = Path(path).expanduser()
    if not path.is_file():
        raise ValueError("Select a reference audio file first.")
    if path.stat().st_size > 128 * 1024 ** 2:
        raise ValueError("Choose a reference audio file under 128 MiB.")
    with path.open("rb") as stream:
        key = file_digest(stream, "sha256").hexdigest()
    return "ReferenceTranscripts/" + key


def _settings():
    return QSettings("KaotickJay", "Voice Studio Reference Transcripts")


def read_transcript(path):
    return _settings().value(_key(path), "", type=str)


def save_transcript(path, text):
    if len(text) > 4000:
        raise ValueError("The reference transcript must be at most 4,000 characters.")
    key = _key(path)
    settings = _settings()
    if text.strip():
        settings.setValue(key, text)
    else:
        settings.remove(key)
    settings.sync()
    if settings.status() != QSettings.Status.NoError:
        raise OSError("The local transcript could not be saved.")
