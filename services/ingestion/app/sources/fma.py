"""Free Music Archive dataset (github.com/mdeff/fma) - CC licencirani isecci, lokalno preuzeti.

fma_metadata/tracks.csv ima tri reda zaglavlja (kategorija, polje, track_id).
Audio: <FMA_AUDIO_DIR>/<prve 3 cifre>/<track_id 6 cifara>.mp3
"""
import csv
import os
from pathlib import Path
from typing import Iterator

from ..normalize import canonical_genre, clean_text, parse_duration, parse_year, split_artists
from .base import RawRecord, Source


class FmaSource(Source):
    name = "fma"
    description = "Free Music Archive dataset (fma_small/fma_medium), lokalni CSV + MP3"

    def __init__(self, http=None, metadata_dir: str | None = None, audio_dir: str | None = None):
        super().__init__(http)
        self.metadata_dir = Path(metadata_dir or os.getenv("FMA_METADATA_DIR", "/datasets/fma_metadata"))
        self.audio_dir = Path(audio_dir or os.getenv("FMA_AUDIO_DIR", "/datasets/fma_small"))

    def available(self):
        if not (self.metadata_dir / "tracks.csv").is_file():
            return False, f"Nema {self.metadata_dir / 'tracks.csv'}"
        if not self.audio_dir.is_dir():
            return False, f"Nema direktorijuma {self.audio_dir}"
        return True, "ok"

    def audio_path(self, track_id: int) -> Path:
        tid = f"{track_id:06d}"
        return self.audio_dir / tid[:3] / f"{tid}.mp3"

    def iter_rows(self) -> Iterator[dict]:
        with open(self.metadata_dir / "tracks.csv", newline="", encoding="utf-8") as f:
            reader = csv.reader(f)
            cat = next(reader)
            field = next(reader)
            next(reader)  # red sa "track_id"
            keys = []
            last = ""
            for c, fl in zip(cat, field):
                last = c or last
                keys.append(f"{last}.{fl}" if fl else "track_id")
            keys[0] = "track_id"
            for row in reader:
                yield dict(zip(keys, row))

    def iter_records(self, limit: int) -> Iterator[RawRecord]:
        produced = 0
        for row in self.iter_rows():
            if produced >= limit:
                return
            try:
                tid = int(row["track_id"])
            except (KeyError, ValueError):
                continue
            path = self.audio_path(tid)
            if not path.is_file():
                continue
            yield RawRecord(
                source_id=str(tid), title=clean_text(row.get("track.title")),
                artists=split_artists(row.get("artist.name")), album=clean_text(row.get("album.title")),
                genre=canonical_genre(row.get("track.genre_top")),
                duration=parse_duration(row.get("track.duration")),
                year=parse_year(row.get("album.date_released") or row.get("track.date_created")),
                source_url=f"https://freemusicarchive.org/track/{tid}",
                license=clean_text(row.get("track.license")), local_path=str(path))
            produced += 1
