from typing import Optional

from pydantic import BaseModel, Field


class TrackOut(BaseModel):
    id: int
    title: str
    artists: list[str]
    artist: str
    album: Optional[str] = None
    genre: Optional[str] = None
    duration: Optional[float] = None
    year: Optional[int] = None
    source: str
    source_url: Optional[str] = None
    license: Optional[str] = None
    available: bool
    stream_url: str


class SearchPage(BaseModel):
    items: list[TrackOut]
    total: int
    page: int
    page_size: int
    pages: int


class IdsIn(BaseModel):
    ids: list[int] = Field(default_factory=list, max_length=1000)


class CandidatesIn(BaseModel):
    genres: list[str] = Field(default_factory=list)
    artists: list[str] = Field(default_factory=list)
    exclude: list[int] = Field(default_factory=list)
    limit: int = Field(default=100, ge=1, le=500)


class IngestedTrack(BaseModel):
    """Payload događaja track.ingested koji salje ingestion-service."""
    source: str
    source_id: str
    title: str
    artists: list[str] = Field(default_factory=list)
    album: Optional[str] = None
    genre: Optional[str] = None
    duration: Optional[float] = None
    year: Optional[int] = None
    source_url: Optional[str] = None
    license: Optional[str] = None
    file_path: str
    file_size: Optional[int] = None
    checksum: Optional[str] = None
