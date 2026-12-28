"""Osnova za izvore (scraper-e): HTTP sa ponovnim pokusajima, ogranicenjem ucestalosti i robots.txt."""
from __future__ import annotations

import logging
import os
import threading
import time
from dataclasses import dataclass, field
from typing import Iterator, Optional
from urllib import robotparser
from urllib.parse import urlparse

import httpx

log = logging.getLogger("ingestion.http")
USER_AGENT = os.getenv("INGEST_USER_AGENT",
                       "FINComposerBot/1.0 (student project; +https://github.com/fincomposer)")


@dataclass
class RawRecord:
    source_id: str
    title: Optional[str] = None
    artists: list[str] = field(default_factory=list)
    album: Optional[str] = None
    genre: Optional[str] = None
    duration: Optional[float] = None
    year: Optional[int] = None
    audio_url: Optional[str] = None
    source_url: Optional[str] = None
    license: Optional[str] = None
    local_path: Optional[str] = None


class FetchError(Exception):
    pass


class RobotsDisallowed(FetchError):
    pass


class HttpClient:
    def __init__(self, min_interval: Optional[float] = None, retries: int = 3, timeout: float = 30.0,
                 transport: Optional[httpx.BaseTransport] = None, respect_robots: bool = True):
        self.min_interval = float(os.getenv("INGEST_REQUEST_INTERVAL", "1.0")) if min_interval is None \
            else min_interval
        self.retries = retries
        self.respect_robots = respect_robots
        self._client = httpx.Client(timeout=timeout, follow_redirects=True, transport=transport,
                                    headers={"User-Agent": USER_AGENT})
        self._last = 0.0
        self._lock = threading.Lock()
        self._robots: dict[str, robotparser.RobotFileParser] = {}

    def _throttle(self):
        with self._lock:
            wait = self._last + self.min_interval - time.monotonic()
            if wait > 0:
                time.sleep(wait)
            self._last = time.monotonic()

    def allowed(self, url: str) -> bool:
        if not self.respect_robots:
            return True
        p = urlparse(url)
        base = f"{p.scheme}://{p.netloc}"
        rp = self._robots.get(base)
        if rp is None:
            rp = robotparser.RobotFileParser()
            try:
                r = self._client.get(f"{base}/robots.txt")
                rp.parse(r.text.splitlines() if r.status_code == 200 else [])
            except httpx.HTTPError:
                rp.parse([])
            self._robots[base] = rp
        return rp.can_fetch(USER_AGENT, url)

    def get(self, url: str, params: Optional[dict] = None) -> httpx.Response:
        if not self.allowed(url):
            raise RobotsDisallowed(f"robots.txt zabranjuje {url}")
        last: Exception | None = None
        for attempt in range(1, self.retries + 1):
            self._throttle()
            try:
                r = self._client.get(url, params=params)
                if r.status_code == 429 or r.status_code >= 500:
                    delay = float(r.headers.get("Retry-After", 2 ** attempt))
                    last = FetchError(f"HTTP {r.status_code} za {url}")
                    time.sleep(min(delay, 30) * (1 if self.min_interval else 0))
                    continue
                if r.status_code >= 400:
                    raise FetchError(f"HTTP {r.status_code} za {url}")
                return r
            except httpx.HTTPError as exc:
                last = FetchError(f"Mrezna greška za {url}: {exc}")
                time.sleep((2 ** attempt) * (1 if self.min_interval else 0))
        raise last or FetchError(url)

    def get_json(self, url: str, params: Optional[dict] = None) -> dict:
        return self.get(url, params).json()

    def get_bytes(self, url: str) -> bytes:
        return self.get(url).content


class Source:
    name = "base"
    description = ""

    def __init__(self, http: Optional[HttpClient] = None):
        self.http = http or HttpClient()

    def available(self) -> tuple[bool, str]:
        return True, "ok"

    def iter_records(self, limit: int) -> Iterator[RawRecord]:  # pragma: no cover - apstraktno
        raise NotImplementedError

    def fetch_audio(self, record: RawRecord) -> bytes:
        if record.local_path:
            with open(record.local_path, "rb") as f:
                return f.read()
        if not record.audio_url:
            raise FetchError("Zapis nema URL audio datoteke")
        return self.http.get_bytes(record.audio_url)
