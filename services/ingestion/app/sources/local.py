"""Uvoz iz lokalnog direktorijuma sa slobodno licenciranim datotekama (cita ID3/Vorbis tagove)."""
import os
from pathlib import Path
from typing import Iterator

from ..normalize import canonical_genre, clean_text, parse_duration, parse_year, split_artists
from .base import RawRecord, Source

EXTENSIONS = {".mp3", ".ogg", ".flac", ".wav", ".m4a"}


def read_tags(path: Path) -> dict:
    try:
        import mutagen
        f = mutagen.File(path, easy=True)
    except Exception:
        return {}
    if f is None:
        return {}
    tags = {k: (v[0] if isinstance(v, list) and v else v) for k, v in (f.tags or {}).items()}
    if f.info and getattr(f.info, "length", None):
        tags["length"] = f.info.length
    return tags


class LocalDirSource(Source):
    name = "local"
    description = "Lokalni direktorijum sa CC/public-domain audio datotekama (LOCAL_AUDIO_DIR)"

    def __init__(self, http=None, root: str | None = None, license: str | None = None):
        super().__init__(http)
        self.root = Path(root or os.getenv("LOCAL_AUDIO_DIR", "/datasets/local"))
        self.license = license or os.getenv("LOCAL_LICENSE", "CC BY 4.0")

    def available(self):
        return (True, "ok") if self.root.is_dir() else (False, f"Nema direktorijuma {self.root}")

    def iter_records(self, limit: int) -> Iterator[RawRecord]:
        produced = 0
        for path in sorted(self.root.rglob("*")):
            if produced >= limit:
                return
            if path.suffix.lower() not in EXTENSIONS or not path.is_file():
                continue
            tags = read_tags(path)
            yield RawRecord(
                source_id=path.relative_to(self.root).as_posix(),
                title=clean_text(tags.get("title")) or path.stem.replace("_", " "),
                artists=split_artists(tags.get("artist")), album=clean_text(tags.get("album")),
                genre=canonical_genre(tags.get("genre")), duration=parse_duration(tags.get("length")),
                year=parse_year(tags.get("date")), source_url=f"file://{path.name}", license=self.license,
                local_path=str(path))
            produced += 1
