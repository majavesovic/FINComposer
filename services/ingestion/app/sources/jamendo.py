"""Jamendo API v3 (muzika pod Creative Commons licencama). Potreban je besplatan JAMENDO_CLIENT_ID.

Preuzimaju se samo zapisi kod kojih API vraca audiodownload_allowed=true.
"""
import os
from typing import Iterator

from ..normalize import canonical_genre, clean_text, parse_duration, parse_year, split_artists
from .base import RawRecord, Source

API_URL = "https://api.jamendo.com/v3.0/tracks/"


class JamendoSource(Source):
    name = "jamendo"
    description = "Jamendo API (Creative Commons), zahteva JAMENDO_CLIENT_ID"

    def __init__(self, http=None, client_id: str | None = None, page_size: int = 200):
        super().__init__(http)
        self.client_id = client_id if client_id is not None else os.getenv("JAMENDO_CLIENT_ID", "")
        self.page_size = page_size

    def available(self):
        return (True, "ok") if self.client_id else (False, "Nije postavljen JAMENDO_CLIENT_ID")

    def iter_records(self, limit: int) -> Iterator[RawRecord]:
        if not self.client_id:
            raise RuntimeError("JAMENDO_CLIENT_ID nije postavljen")
        offset = 0
        produced = 0
        while produced < limit:
            data = self.http.get_json(API_URL, params={
                "client_id": self.client_id, "format": "json", "limit": self.page_size, "offset": offset,
                "include": "musicinfo licenses", "audiodlformat": "mp31", "order": "popularity_total"})
            results = data.get("results", [])
            if not results:
                return
            for t in results:
                offset += 1
                if not t.get("audiodownload_allowed", False) or not t.get("audiodownload"):
                    continue
                genres = (t.get("musicinfo") or {}).get("tags", {}).get("genres", [])
                yield RawRecord(
                    source_id=str(t["id"]), title=clean_text(t.get("name")),
                    artists=split_artists(t.get("artist_name")), album=clean_text(t.get("album_name")),
                    genre=canonical_genre(genres), duration=parse_duration(t.get("duration")),
                    year=parse_year(t.get("releasedate")), audio_url=t.get("audiodownload"),
                    source_url=t.get("shareurl"), license=clean_text(t.get("license_ccurl")))
                produced += 1
                if produced >= limit:
                    return
