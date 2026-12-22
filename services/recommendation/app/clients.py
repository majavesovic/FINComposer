import os

import httpx

from fincommon.clients import CatalogClient, ServiceUnavailable
from fincommon.security import internal_headers


class PlaylistClient:
    def __init__(self, base_url: str | None = None):
        self.base_url = (base_url or os.getenv("PLAYLIST_SERVICE_URL", "http://playlist-service:8000")).rstrip("/")

    def similarity_data(self, user_id: int) -> dict:
        try:
            r = httpx.get(f"{self.base_url}/playlists/internal/similarity-data", params={"user_id": user_id},
                          headers=internal_headers(), timeout=5)
            r.raise_for_status()
            return r.json()
        except httpx.HTTPError as exc:
            raise ServiceUnavailable(str(exc)) from exc


def get_catalog() -> CatalogClient:
    return CatalogClient()


def get_playlists() -> PlaylistClient:
    return PlaylistClient()
