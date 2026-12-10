"""HTTP klijenti za sinhronu komunikaciju izmedju servisa."""
from __future__ import annotations

import os
from typing import Iterable, Optional

import httpx

from .security import internal_headers


class ServiceUnavailable(Exception):
    pass


class CatalogClient:
    def __init__(self, base_url: Optional[str] = None, timeout: float = 5.0):
        self.base_url = (base_url or os.getenv("CATALOG_SERVICE_URL", "http://catalog-service:8000")).rstrip("/")
        self.timeout = timeout

    def _post(self, path: str, json: dict) -> list | dict:
        try:
            r = httpx.post(f"{self.base_url}{path}", json=json, headers=internal_headers(), timeout=self.timeout)
            r.raise_for_status()
            return r.json()
        except httpx.HTTPError as exc:
            raise ServiceUnavailable(f"Katalog nije dostupan: {exc}") from exc

    def get_tracks(self, ids: Iterable[int]) -> dict[int, dict]:
        ids = [int(i) for i in ids]
        if not ids:
            return {}
        data = self._post("/catalog/internal/tracks", {"ids": ids})
        return {int(t["id"]): t for t in data}

    def candidates(self, genres: Optional[list[str]] = None, artists: Optional[list[str]] = None,
                   exclude: Optional[list[int]] = None, limit: int = 100) -> list[dict]:
        return self._post("/catalog/internal/candidates", {
            "genres": genres or [], "artists": artists or [], "exclude": exclude or [], "limit": limit})
