import io
import wave

import pytest

from app.normalize import (canonical_genre, clean_text, dedup_key, norm_key, parse_duration, parse_year,
                           split_artists)
from app.storage import InvalidAudio, audio_duration, checksum, detect_format, save_audio, storage_dir, \
    validate_audio
from app.sources.demo import synth_wav


def test_clean_text():
    assert clean_text("  Hello \n  World ") == "Hello World"
    assert clean_text(["A", "B"]) == "A"
    assert clean_text([]) is None
    assert clean_text(None) is None
    assert clean_text("   ") is None


def test_canonical_genre():
    assert canonical_genre("hip hop") == "Hip-Hop"
    assert canonical_genre("Electronica; IDM") == "Electronic"
    assert canonical_genre(["", "Deep House Music"]) == "Electronic"
    assert canonical_genre("Polka Party") == "Polka Party"
    assert canonical_genre(None) is None
    assert canonical_genre([None, ""]) is None


def test_parse_duration_and_year():
    assert parse_duration("3:30") == 210.0
    assert parse_duration("1:02:03") == 3723.0
    assert parse_duration("215.5") == 215.5
    assert parse_duration(12) == 12.0
    assert parse_duration("abc") is None
    assert parse_duration("") is None
    assert parse_duration(-5) is None
    assert parse_year("2019-05-01") == 2019
    assert parse_year("bez godine") is None
    assert parse_year(None) is None


def test_split_artists_and_keys():
    assert split_artists("Ana & Marko feat. Iva") == ["Ana", "Marko", "Iva"]
    assert split_artists(["Ana", "ana", None]) == ["Ana"]
    assert split_artists(None) == []
    assert norm_key("Pesma (2011 Remaster)!") == "pesma"
    assert dedup_key("Pesma", "Ana", 181) == dedup_key("pesma (remastered version)", "ANA", 180)
    assert dedup_key("x", "y", None).endswith("|?")


def test_detect_and_validate():
    wav = synth_wav(1, "Pop", 0.5)
    assert validate_audio(wav) == ".wav"
    assert detect_format(b"ID3" + b"\0" * 10) == ".mp3"
    assert detect_format(b"\xff\xfb\x90\x00") == ".mp3"
    assert detect_format(b"OggS....") == ".ogg"
    assert detect_format(b"fLaC....") == ".flac"
    assert detect_format(b"\0\0\0\x20ftypM4A ") == ".m4a"
    with pytest.raises(InvalidAudio):
        validate_audio(b"small")
    with pytest.raises(InvalidAudio):
        validate_audio(b"<html>" * 500)


def test_duration_and_save():
    wav = synth_wav(2, "Rock", 1.0)
    assert audio_duration(wav, ".wav") == 1.0
    assert audio_duration(b"junk", ".mp3") is None
    assert audio_duration(b"junk", ".wav") is None
    digest = checksum(wav)
    rel = save_audio("test", wav, ".wav", digest)
    assert rel == f"test/{digest[:2]}/{digest}.wav"
    assert (storage_dir() / rel).read_bytes() == wav
    assert save_audio("test", wav, ".wav", digest) == rel  # idempotentno


def test_synth_wav_is_valid():
    data = synth_wav(5, "Ambient", 0.3)
    with wave.open(io.BytesIO(data)) as w:
        assert w.getnchannels() == 1 and w.getframerate() == 11025
