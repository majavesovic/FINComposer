"""Demo izvor: generise sinteticke (originalne, slobodne) WAV melodije sa metapodacima.

Sluzi da sistem odmah ima podatke bez interneta. Namerno ubacuje duplikate, nepotpune
metapodatke i neispravne datoteke da bi se demonstrirala njihova obrada.
"""
import io
import os
import math
import random
import struct
import wave
from typing import Iterator

from .base import FetchError, RawRecord, Source

GENRES = ["Pop", "Rock", "Electronic", "Hip-Hop", "Jazz", "Classical", "Folk", "Blues", "Ambient", "Metal",
          "Reggae", "Soul-RnB", "Funk", "Lo-Fi", "Dance", "Country", "Acoustic", "Punk"]
ADJ = ["Plavi", "Tihi", "Zlatni", "Noćni", "Divlji", "Srebrni", "Daleki", "Srećni", "Tužni", "Ludi", "Mirni",
       "Vatreni", "Ledeni", "Sunčani", "Kišni"]
NOUN = ["Talasi", "Grad", "Vetar", "Snovi", "Put", "Ritam", "Horizont", "Signal", "Sumrak", "Puls", "Okean",
        "Mesec", "Koraci", "Plamen", "Eho"]
FIRST = ["Ana", "Marko", "Jelena", "Nikola", "Mila", "Luka", "Sara", "Stefan", "Iva", "Petar", "Lena", "Vuk"]
BAND = ["Kolektiv", "Orkestar", "Trio", "Bend", "Projekat", "Sound System", "Kvartet", "Ekipa"]
WORDS = ["Ljubav", "Noć", "Leto", "Kiša", "Svetlo", "Senka", "Vreme", "More", "Zvezde", "Jutro", "Pesma", "Tišina",
         "Oblak", "Reka", "Sloboda", "Uspomena"]
TEMPO = {"Metal": 170, "Punk": 180, "Rock": 140, "Dance": 128, "Electronic": 124, "Hip-Hop": 92, "Pop": 116,
         "Funk": 108, "Reggae": 80, "Jazz": 100, "Blues": 76, "Soul-RnB": 84, "Folk": 96, "Country": 104,
         "Classical": 70, "Ambient": 60, "Lo-Fi": 72, "Acoustic": 88}
MAJOR = [0, 2, 4, 5, 7, 9, 11, 12]
MINOR = [0, 2, 3, 5, 7, 8, 10, 12]
SAD = {"Blues", "Ambient", "Classical", "Lo-Fi", "Folk", "Acoustic"}


def synth_wav(seed: int, genre: str, seconds: float, rate: int = 11025) -> bytes:
    rnd = random.Random(seed)
    bpm = TEMPO.get(genre, 100)
    scale = MINOR if genre in SAD else MAJOR
    root = 196.0 * (2 ** (rnd.randint(0, 11) / 12))
    beat = 60.0 / bpm
    notes = [rnd.choice(scale) for _ in range(16)]
    hard = genre in {"Metal", "Punk", "Rock"}
    frames = bytearray()
    n = int(seconds * rate)
    for i in range(n):
        t = i / rate
        step = int(t / (beat / 2))
        freq = root * (2 ** (notes[step % 16] / 12))
        local = (t % (beat / 2)) / (beat / 2)
        env = max(0.0, 1.0 - local) ** 1.5
        s = math.sin(2 * math.pi * freq * t)
        if hard:
            s = max(-0.6, min(0.6, s * 2.5))
        bass = 0.5 * math.sin(2 * math.pi * (root / 2) * t)
        kick = math.sin(2 * math.pi * 55 * t) * max(0.0, 1 - (t % beat) * 12) if genre not in {"Ambient",
                                                                                                "Classical"} else 0
        v = 0.45 * env * s + 0.25 * bass + 0.4 * kick
        fade = min(1.0, t * 2, (seconds - t) * 2)
        frames += struct.pack("<h", int(max(-1, min(1, v * fade)) * 20000))
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(bytes(frames))
    return buf.getvalue()


class DemoSource(Source):
    name = "demo"
    description = "Sinteticki generisane originalne melodije (CC0) - radi bez interneta"

    def __init__(self, http=None, seconds: float | None = None, offset: int = 0):
        super().__init__(http)
        self.seconds = seconds if seconds is not None else float(os.getenv("DEMO_SECONDS", "12"))
        self.offset = offset

    def _meta(self, i: int) -> RawRecord:
        rnd = random.Random(i * 7919)
        genre = GENRES[i % len(GENRES)]
        artist_no = i % 60
        ar = random.Random(artist_no)
        artist = (f"{ar.choice(FIRST)} {ar.choice(NOUN)}" if artist_no % 2 else
                  f"{ar.choice(ADJ)} {ar.choice(BAND)}")
        album = f"{random.Random(artist_no * 31 + i // 8).choice(ADJ)} {random.Random(i // 8).choice(NOUN)}"
        title = f"{rnd.choice(ADJ)} {rnd.choice(WORDS).lower()}"
        if i % 3 == 0:
            title += f" {rnd.choice(WORDS).lower()}"
        title += f" {i}"
        artists = [artist]
        if i % 17 == 0:
            artists.append(f"{rnd.choice(FIRST)} {rnd.choice(NOUN)}")
        rec = RawRecord(source_id=f"demo-{i}", title=title, artists=artists, album=album, genre=genre,
                        duration=self.seconds, year=1990 + (i * 7) % 36,
                        audio_url=None, source_url=f"demo://track/{i}", license="CC0 1.0 (generisano)")
        if i % 40 == 7:  # nepotpuni metapodaci
            rec.album = None
            rec.genre = None
            rec.year = None
        if i % 53 == 11:  # bez naslova -> normalizacija dodeljuje naziv
            rec.title = None
        return rec

    def iter_records(self, limit: int) -> Iterator[RawRecord]:
        produced = 0
        i = self.offset
        while produced < limit:
            rec = self._meta(i)
            yield rec
            produced += 1
            if i % 25 == 24 and produced < limit:  # duplikat istog dela pod drugim ID-jem
                dup = self._meta(i)
                dup.source_id = f"demo-{i}-mirror"
                yield dup
                produced += 1
            i += 1

    def fetch_audio(self, record: RawRecord) -> bytes:
        idx = int(record.source_id.split("-")[1])
        if idx % 50 == 49:
            raise FetchError("Simulirana nedostupna datoteka (HTTP 404)")
        if idx % 50 == 23:
            return b"<html>not audio</html>" * 100  # neispravan sadrzaj
        return synth_wav(idx, record.genre or "Pop", self.seconds)
