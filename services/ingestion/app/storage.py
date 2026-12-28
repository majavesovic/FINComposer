"""Cuvanje audio datoteka u datotecnom skladistu i provera integriteta."""
import hashlib
import io
import os
import tempfile
import wave
from pathlib import Path
from typing import Optional

MIN_SIZE = 1024


class InvalidAudio(Exception):
    pass


def storage_dir() -> Path:
    return Path(os.getenv("STORAGE_DIR", "/data/audio"))


def detect_format(data: bytes) -> str:
    if data[:3] == b"ID3" or (len(data) > 1 and data[0] == 0xFF and (data[1] & 0xE0) == 0xE0):
        return ".mp3"
    if data[:4] == b"RIFF" and data[8:12] == b"WAVE":
        return ".wav"
    if data[:4] == b"OggS":
        return ".ogg"
    if data[:4] == b"fLaC":
        return ".flac"
    if data[4:8] == b"ftyp":
        return ".m4a"
    raise InvalidAudio("Nepoznat ili neispravan audio format")


def validate_audio(data: bytes) -> str:
    if not data or len(data) < MIN_SIZE:
        raise InvalidAudio(f"Datoteka je premala ({len(data or b'')} B)")
    return detect_format(data)


def audio_duration(data: bytes, ext: str) -> Optional[float]:
    try:
        if ext == ".wav":
            with wave.open(io.BytesIO(data)) as w:
                return round(w.getnframes() / float(w.getframerate()), 2)
        import mutagen
        f = mutagen.File(io.BytesIO(data))
        if f is not None and f.info and getattr(f.info, "length", None):
            return round(float(f.info.length), 2)
    except Exception:
        return None
    return None


def checksum(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def save_audio(source: str, data: bytes, ext: str, digest: str) -> str:
    """Atomican upis; vraca relativnu putanju u skladistu."""
    rel = Path(source) / digest[:2] / f"{digest}{ext}"
    target = storage_dir() / rel
    target.parent.mkdir(parents=True, exist_ok=True)
    if not target.exists():
        fd, tmp = tempfile.mkstemp(dir=target.parent, suffix=".part")
        with os.fdopen(fd, "wb") as f:
            f.write(data)
        os.replace(tmp, target)
    return rel.as_posix()
