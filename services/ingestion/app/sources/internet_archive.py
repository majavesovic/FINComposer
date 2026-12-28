"""Internet Archive (archive.org) scraper - kolekcija netlabels (Creative Commons licence).

Koristi zvanicne javne API-je (Scrape API i Metadata API), postuje robots.txt,
ogranicava ucestalost zahteva i preuzima samo stavke sa CC/public-domain licencom.
"""
import os
from pathlib import PurePosixPath
from typing import Iterator
from urllib.parse import quote

from ..normalize import canonical_genre, clean_text, parse_duration, parse_year, split_artists
from .base import FetchError, RawRecord, Source

SCRAPE_URL = "https://archive.org/services/search/v1/scrape"
META_URL = "https://archive.org/metadata/{identifier}"
DOWNLOAD_URL = "https://archive.org/download/{identifier}/{name}"
DEFAULT_QUERY = "collection:(netlabels) AND mediatype:(audio)"
FORMAT_PREFERENCE = ["64Kbps MP3", "VBR MP3", "128Kbps MP3", "MP3", "Ogg Vorbis"]
ALLOWED_LICENSES = ("creativecommons.org", "publicdomain")


def license_allowed(url) -> bool:
    url = clean_text(url) or ""
    return any(x in url.lower() for x in ALLOWED_LICENSES)


class InternetArchiveSource(Source):
    name = "internet_archive"
    description = "archive.org netlabels kolekcija (Creative Commons), javni API"

    def __init__(self, http=None, query: str | None = None, max_files_per_item: int | None = None,
                 max_seconds: float | None = None, max_mb: float | None = None):
        super().__init__(http)
        self.query = query or os.getenv("IA_QUERY", DEFAULT_QUERY)
        # najvise 5 pesama po albumu -> vise razlicitih izvodjaca i albuma
        self.max_files = max_files_per_item or int(os.getenv("IA_MAX_FILES_PER_ITEM", "5"))
        # preskacu se predugacke numere (DJ miksevi i sl.) i prevelike datoteke - stedi prostor na disku
        self.max_seconds = max_seconds or float(os.getenv("IA_MAX_TRACK_SECONDS", "420"))
        self.max_bytes = (max_mb or float(os.getenv("IA_MAX_FILE_MB", "8"))) * 1024 * 1024

    def iter_identifiers(self) -> Iterator[dict]:
        cursor = None
        while True:
            params = {"q": self.query, "fields": "identifier,title,creator,date,subject,licenseurl",
                      "count": 500}
            if cursor:
                params["cursor"] = cursor
            data = self.http.get_json(SCRAPE_URL, params=params)
            for item in data.get("items", []):
                yield item
            cursor = data.get("cursor")
            if not cursor or not data.get("items"):
                return

    @staticmethod
    def pick_files(files: list[dict]) -> list[dict]:
        groups: dict[str, dict] = {}
        for f in files:
            fmt = f.get("format", "")
            if fmt not in FORMAT_PREFERENCE:
                continue
            key = f.get("original") if f.get("source") == "derivative" and f.get("original") else f["name"]
            current = groups.get(key)
            if current is None or FORMAT_PREFERENCE.index(fmt) < FORMAT_PREFERENCE.index(current["format"]):
                groups[key] = f
        return sorted(groups.values(), key=lambda f: (str(f.get("track", "")).zfill(4), f["name"]))

    def records_for_item(self, identifier: str, meta: dict) -> list[RawRecord]:
        md = meta.get("metadata", {})
        if not license_allowed(md.get("licenseurl")):
            return []
        records = []
        for f in self.pick_files(meta.get("files", [])):
            if len(records) >= self.max_files:
                break
            duration = parse_duration(f.get("length"))
            try:
                size = int(f.get("size") or 0)
            except ValueError:
                size = 0
            if (duration and duration > self.max_seconds) or size > self.max_bytes:
                continue
            name = f["name"]
            title = clean_text(f.get("title")) or PurePosixPath(name).stem.replace("_", " ")
            artists = split_artists(f.get("artist") or f.get("creator") or md.get("creator"))
            records.append(RawRecord(
                source_id=f"{identifier}/{name}", title=title, artists=artists,
                album=clean_text(f.get("album")) or clean_text(md.get("title")),
                genre=canonical_genre(f.get("genre") or md.get("subject")),
                duration=duration, year=parse_year(md.get("date") or md.get("year")),
                audio_url=DOWNLOAD_URL.format(identifier=identifier, name=quote(name)),
                source_url=f"https://archive.org/details/{identifier}",
                license=clean_text(md.get("licenseurl")),
            ))
        return records

    def iter_records(self, limit: int) -> Iterator[RawRecord]:
        produced = 0
        for item in self.iter_identifiers():
            if produced >= limit:
                return
            ident = item.get("identifier")
            if not ident or (item.get("licenseurl") and not license_allowed(item.get("licenseurl"))):
                continue
            try:
                meta = self.http.get_json(META_URL.format(identifier=ident))
            except FetchError:
                continue
            for rec in self.records_for_item(ident, meta):
                yield rec
                produced += 1
                if produced >= limit:
                    return


SERBIAN_QUERY = (
    'mediatype:(audio) AND ('
    'subject:(serbian OR serbia OR srpski OR srpska OR srbija OR beograd OR belgrade OR "novi sad" OR nis OR '
    'yugoslavia OR jugoslavija OR yugoslav OR "ex-yu" OR balkan) '
    'OR language:(srp OR serbian OR "srpski") '
    'OR title:(srpski OR srpska OR beograd OR belgrade OR srbija) '
    'OR creator:(beograd OR belgrade))'
)


class SerbianArchiveSource(InternetArchiveSource):
    """Srpska i ex-YU muzika sa Internet Archive-a. Preuzimaju se SAMO stavke pod Creative Commons /
    public domain licencom (proverava se licenseurl svake stavke) - komercijalna muzika se preskace."""
    name = "internet_archive_srb"
    description = "Internet Archive - srpska i ex-YU muzika (samo Creative Commons / public domain)"

    def __init__(self, http=None, query: str | None = None, max_files_per_item: int | None = None,
                 max_seconds: float | None = None, max_mb: float | None = None):
        super().__init__(http, query=query or os.getenv("IA_SRB_QUERY", SERBIAN_QUERY),
                         max_files_per_item=max_files_per_item or int(os.getenv("IA_SRB_MAX_FILES_PER_ITEM", "10")),
                         max_seconds=max_seconds, max_mb=max_mb)
