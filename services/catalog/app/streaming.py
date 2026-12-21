"""Strimovanje audio datoteka sa podrskom za HTTP Range (premotavanje u plejeru)."""
import os
from pathlib import Path

from fastapi import HTTPException, Request
from fastapi.responses import Response, StreamingResponse

MEDIA_TYPES = {".mp3": "audio/mpeg", ".wav": "audio/wav", ".ogg": "audio/ogg", ".oga": "audio/ogg",
               ".flac": "audio/flac", ".m4a": "audio/mp4", ".opus": "audio/ogg"}
CHUNK = 64 * 1024


def storage_dir() -> Path:
    return Path(os.getenv("STORAGE_DIR", "/data/audio")).resolve()


def resolve_audio_path(relative: str) -> Path:
    base = storage_dir()
    path = (base / relative).resolve()
    if base not in path.parents and path != base:
        raise HTTPException(400, "Neispravna putanja datoteke")
    return path


def _iter_file(path: Path, start: int, end: int):
    with open(path, "rb") as f:
        f.seek(start)
        remaining = end - start + 1
        while remaining > 0:
            data = f.read(min(CHUNK, remaining))
            if not data:
                break
            remaining -= len(data)
            yield data


def stream_file(path: Path, request: Request):
    size = path.stat().st_size
    media_type = MEDIA_TYPES.get(path.suffix.lower(), "application/octet-stream")
    headers = {"Accept-Ranges": "bytes", "Cache-Control": "private, max-age=3600"}
    range_header = request.headers.get("range")
    if range_header and range_header.startswith("bytes="):
        spec = range_header[6:].split(",")[0].strip()
        start_s, _, end_s = spec.partition("-")
        try:
            if start_s:
                start = int(start_s)
                end = int(end_s) if end_s else size - 1
            else:  # sufiks: poslednjih N bajtova
                start = max(size - int(end_s), 0)
                end = size - 1
        except ValueError:
            raise HTTPException(416, "Neispravan Range zahtev")
        end = min(end, size - 1)
        if start >= size or start > end:
            return Response(status_code=416, headers={"Content-Range": f"bytes */{size}"})
        headers["Content-Range"] = f"bytes {start}-{end}/{size}"
        headers["Content-Length"] = str(end - start + 1)
        return StreamingResponse(_iter_file(path, start, end), status_code=206, media_type=media_type,
                                 headers=headers)
    headers["Content-Length"] = str(size)
    return StreamingResponse(_iter_file(path, 0, size - 1), media_type=media_type, headers=headers)
