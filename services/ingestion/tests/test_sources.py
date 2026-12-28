import csv
import json
import os

import httpx
import pytest

from app.sources.base import FetchError, HttpClient, RawRecord, RobotsDisallowed, Source
from app.sources.demo import synth_wav
from app.sources.fma import FmaSource
from app.sources.internet_archive import InternetArchiveSource, SerbianArchiveSource, license_allowed
from app.sources.jamendo import JamendoSource
from app.sources.local import LocalDirSource
from app.sources.registry import get_source


def mock_http(handler, robots="User-agent: *\nAllow: /\n"):
    def wrapped(request):
        if request.url.path == "/robots.txt":
            return httpx.Response(200, text=robots)
        return handler(request)
    return HttpClient(min_interval=0, transport=httpx.MockTransport(wrapped))


IA_META = {
    "metadata": {"identifier": "album1", "title": "Netlabel Album", "creator": "Artist A",
                 "date": "2008-03-01", "subject": ["electronic", "ambient"],
                 "licenseurl": "http://creativecommons.org/licenses/by-nc-sa/3.0/"},
    "files": [
        {"name": "01 First.flac", "source": "original", "format": "Flac", "title": "First"},
        {"name": "01 First.mp3", "source": "derivative", "format": "VBR MP3", "original": "01 First.flac",
         "title": "First", "length": "200.5", "track": "1"},
        {"name": "01 First_64kb.mp3", "source": "derivative", "format": "64Kbps MP3",
         "original": "01 First.flac", "title": "First", "length": "200.5", "track": "1"},
        {"name": "02_Second.mp3", "source": "original", "format": "VBR MP3", "length": "3:10", "track": "2",
         "creator": "Artist B", "genre": "Techno"},
        {"name": "cover.jpg", "source": "original", "format": "JPEG"},
    ],
}


def ia_handler(request):
    path = request.url.path
    if path.startswith("/services/search/v1/scrape"):
        if request.url.params.get("cursor"):
            return httpx.Response(200, json={"items": [], "count": 0})
        return httpx.Response(200, json={"items": [
            {"identifier": "album1"},
            {"identifier": "closed", "licenseurl": "http://example.com/all-rights-reserved"},
            {"identifier": "broken"}], "cursor": "next"})
    if path == "/metadata/album1":
        return httpx.Response(200, json=IA_META)
    if path == "/metadata/broken":
        return httpx.Response(404)
    return httpx.Response(404)


def test_internet_archive_parsing():
    src = InternetArchiveSource(http=mock_http(ia_handler))
    recs = list(src.iter_records(10))
    assert [r.source_id for r in recs] == ["album1/01 First_64kb.mp3", "album1/02_Second.mp3"]
    first, second = recs
    assert first.title == "First" and first.artists == ["Artist A"] and first.album == "Netlabel Album"
    assert first.genre == "Electronic" and first.duration == 200.5 and first.year == 2008
    assert first.audio_url == "https://archive.org/download/album1/01%20First_64kb.mp3"
    assert second.title == "02 Second" and second.artists == ["Artist B"] and second.genre == "Electronic"
    assert second.duration == 190.0
    assert list(src.iter_records(1))[0].source_id.endswith("64kb.mp3")


def test_internet_archive_skips_long_and_large_files():
    meta = json.loads(json.dumps(IA_META))
    meta["files"] += [
        {"name": "03_Mix.mp3", "source": "original", "format": "VBR MP3", "length": "3600", "track": "3"},
        {"name": "04_Big.mp3", "source": "original", "format": "VBR MP3", "length": "200", "size": "99999999",
         "track": "4"},
        {"name": "05_Ok.mp3", "source": "original", "format": "VBR MP3", "length": "180", "size": "3000000",
         "track": "5"},
        {"name": "06_Bad.mp3", "source": "original", "format": "VBR MP3", "size": "x", "track": "6"},
    ]
    src = InternetArchiveSource(http=mock_http(ia_handler), max_files_per_item=3)
    names = [r.source_id.split("/")[1] for r in src.records_for_item("album1", meta)]
    assert names == ["01 First_64kb.mp3", "02_Second.mp3", "05_Ok.mp3"]


def test_internet_archive_license_filter():
    assert license_allowed("https://creativecommons.org/publicdomain/zero/1.0/")
    assert not license_allowed(None)
    meta = json.loads(json.dumps(IA_META))
    meta["metadata"]["licenseurl"] = ""
    assert InternetArchiveSource(http=mock_http(ia_handler)).records_for_item("x", meta) == []


def test_serbian_archive_source():
    seen = {}

    def handler(request):
        if request.url.path.startswith("/services/search/v1/scrape"):
            seen["q"] = request.url.params["q"]
        return ia_handler(request)

    src = SerbianArchiveSource(http=mock_http(handler))
    assert src.name == "internet_archive_srb" and src.max_files == 10
    recs = list(src.iter_records(5))
    assert "srpski" in seen["q"] and "beograd" in seen["q"]
    assert recs and all(r.license for r in recs)  # samo zapisi sa CC licencom


def test_robots_respected():
    http = mock_http(lambda r: httpx.Response(200, json={}), robots="User-agent: *\nDisallow: /\n")
    with pytest.raises(RobotsDisallowed):
        http.get("https://example.org/anything")


def test_http_retries_and_errors():
    calls = {"n": 0}

    def flaky(request):
        calls["n"] += 1
        return httpx.Response(503) if calls["n"] < 2 else httpx.Response(200, content=b"ok")

    http = mock_http(flaky)
    assert http.get_bytes("https://example.org/f") == b"ok"
    with pytest.raises(FetchError):
        mock_http(lambda r: httpx.Response(404)).get("https://example.org/missing")
    with pytest.raises(FetchError):
        mock_http(lambda r: httpx.Response(500)).get("https://example.org/down")

    def boom(request):
        raise httpx.ConnectError("no route")
    with pytest.raises(FetchError):
        mock_http(boom).get("https://example.org/x")


def test_base_fetch_audio(tmp_path):
    f = tmp_path / "a.wav"
    f.write_bytes(b"abc")
    src = Source(http=mock_http(lambda r: httpx.Response(200, content=b"remote")))
    assert src.fetch_audio(RawRecord(source_id="1", local_path=str(f))) == b"abc"
    assert src.fetch_audio(RawRecord(source_id="1", audio_url="https://x.org/a")) == b"remote"
    with pytest.raises(FetchError):
        src.fetch_audio(RawRecord(source_id="1"))
    assert src.available() == (True, "ok")


def jamendo_handler(request):
    offset = int(request.url.params["offset"])
    if offset > 0:
        return httpx.Response(200, json={"results": []})
    return httpx.Response(200, json={"results": [
        {"id": 11, "name": "Song", "duration": 180, "artist_name": "Band", "album_name": "LP",
         "releasedate": "2015-06-01", "audiodownload": "https://prod.jamendo.com/?trackid=11",
         "audiodownload_allowed": True, "shareurl": "https://jamendo.com/track/11",
         "license_ccurl": "http://creativecommons.org/licenses/by/3.0/",
         "musicinfo": {"tags": {"genres": ["rock", "indie"]}}},
        {"id": 12, "name": "Locked", "audiodownload_allowed": False},
    ]})


def test_jamendo():
    src = JamendoSource(http=mock_http(jamendo_handler), client_id="abc")
    recs = list(src.iter_records(5))
    assert len(recs) == 1
    r = recs[0]
    assert (r.source_id, r.title, r.artists, r.genre, r.year) == ("11", "Song", ["Band"], "Rock", 2015)
    assert JamendoSource(client_id="").available()[0] is False
    with pytest.raises(RuntimeError):
        list(JamendoSource(client_id="").iter_records(1))
    assert len(list(src.iter_records(1))) == 1


def test_fma_source(tmp_path):
    meta = tmp_path / "meta"
    audio = tmp_path / "audio"
    meta.mkdir()
    (audio / "000").mkdir(parents=True)
    (audio / "000" / "000002.mp3").write_bytes(b"ID3" + b"\0" * 2000)
    with open(meta / "tracks.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["", "album", "album", "artist", "track", "track", "track", "track"])
        w.writerow(["", "title", "date_released", "name", "duration", "genre_top", "license", "title"])
        w.writerow(["track_id", "", "", "", "", "", "", ""])
        w.writerow(["2", "AWOL - A Way Of Life", "2009-01-05 00:00:00", "AWOL", "168", "Hip-Hop",
                    "Attribution-NonCommercial-ShareAlike 3.0", "Food"])
        w.writerow(["3", "x", "", "y", "1", "Pop", "CC", "Missing audio"])
        w.writerow(["bad", "x", "", "y", "1", "Pop", "CC", "Bad id"])
    src = FmaSource(metadata_dir=str(meta), audio_dir=str(audio))
    assert src.available() == (True, "ok")
    recs = list(src.iter_records(10))
    assert len(recs) == 1
    r = recs[0]
    assert (r.title, r.artists, r.album, r.genre, r.year, r.duration) == (
        "Food", ["AWOL"], "AWOL - A Way Of Life", "Hip-Hop", 2009, 168.0)
    assert src.fetch_audio(r).startswith(b"ID3")
    assert FmaSource(metadata_dir=str(tmp_path / "x"), audio_dir=str(audio)).available()[0] is False
    assert FmaSource(metadata_dir=str(meta), audio_dir=str(tmp_path / "x")).available()[0] is False


def test_local_source(tmp_path):
    (tmp_path / "sub").mkdir()
    (tmp_path / "sub" / "My_Song.wav").write_bytes(synth_wav(1, "Pop", 0.5))
    (tmp_path / "notes.txt").write_text("x")
    src = LocalDirSource(root=str(tmp_path), license="CC0")
    recs = list(src.iter_records(10))
    assert len(recs) == 1 and recs[0].title == "My Song" and recs[0].source_id == "sub/My_Song.wav"
    assert recs[0].duration == 0.5 and recs[0].license == "CC0"
    assert LocalDirSource(root=str(tmp_path / "nema")).available()[0] is False


def test_registry():
    assert get_source("demo").name == "demo"
    with pytest.raises(KeyError):
        get_source("spotify")
