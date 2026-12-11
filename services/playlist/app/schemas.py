from datetime import datetime
from typing import Any, Optional

from pydantic import BaseModel, Field


class PlaylistIn(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    description: str = Field(default="", max_length=2000)
    is_public: bool = False


class PlaylistUpdate(BaseModel):
    name: Optional[str] = Field(default=None, min_length=1, max_length=100)
    description: Optional[str] = Field(default=None, max_length=2000)
    is_public: Optional[bool] = None


class PlaylistOut(BaseModel):
    id: int
    name: str
    description: str
    is_public: bool
    owner_id: int
    owner_username: str
    track_count: int
    created_at: datetime
    updated_at: datetime


class ItemOut(BaseModel):
    position: int
    track_id: int
    added_at: datetime
    track: Optional[dict[str, Any]] = None
    available: bool


class PlaylistDetail(PlaylistOut):
    items: list[ItemOut]
    is_owner: bool


class AddTrack(BaseModel):
    track_id: int = Field(gt=0)


class AddTracks(BaseModel):
    track_ids: list[int] = Field(min_length=1, max_length=500)


class Reorder(BaseModel):
    track_ids: list[int]
