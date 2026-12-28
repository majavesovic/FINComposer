"""Normalizacija metapodataka i kljucevi za otkrivanje duplikata."""
import re
import unicodedata
from typing import Iterable, Optional

GENRE_MAP = {
    "pop": "Pop", "synthpop": "Pop", "indie pop": "Pop",
    "rock": "Rock", "indie": "Rock", "alternative": "Rock", "grunge": "Rock", "post-rock": "Rock",
    "electronic": "Electronic", "electronica": "Electronic", "electro": "Electronic", "techno": "Electronic",
    "house": "Electronic", "trance": "Electronic", "idm": "Electronic", "dubstep": "Electronic",
    "drum and bass": "Electronic", "chiptune": "Electronic", "synthwave": "Electronic",
    "dance": "Dance", "edm": "Dance", "disco": "Dance",
    "hip-hop": "Hip-Hop", "hip hop": "Hip-Hop", "hiphop": "Hip-Hop", "rap": "Hip-Hop", "trip-hop": "Hip-Hop",
    "jazz": "Jazz", "swing": "Jazz", "bebop": "Jazz",
    "classical": "Classical", "orchestral": "Classical", "baroque": "Classical", "piano": "Classical",
    "folk": "Folk", "singer-songwriter": "Folk",
    "blues": "Blues",
    "ambient": "Ambient", "chillout": "Ambient", "drone": "Ambient", "new age": "Ambient",
    "lofi": "Lo-Fi", "lo-fi": "Lo-Fi", "downtempo": "Lo-Fi", "chillhop": "Lo-Fi",
    "metal": "Metal", "heavy metal": "Metal",
    "punk": "Punk", "hardcore": "Punk",
    "reggae": "Reggae", "dub": "Reggae", "ska": "Reggae",
    "soul": "Soul-RnB", "rnb": "Soul-RnB", "r&b": "Soul-RnB", "soul-rnb": "Soul-RnB",
    "funk": "Funk",
    "country": "Country", "bluegrass": "Country",
    "experimental": "Experimental", "noise": "Experimental", "avant-garde": "Experimental",
    "instrumental": "Instrumental",
    "soundtrack": "Soundtrack", "cinematic": "Soundtrack", "film": "Soundtrack",
    "acoustic": "Acoustic",
    "world": "International", "international": "International", "latin": "International",
    "balkan": "International",
    "easy listening": "Easy Listening", "lounge": "Easy Listening",
    "spoken": "Spoken", "old-time / historic": "Historic", "historic": "Historic",
}
_KEYS_BY_LENGTH = sorted(GENRE_MAP, key=len, reverse=True)


def clean_text(value) -> Optional[str]:
    if value is None:
        return None
    if isinstance(value, (list, tuple)):
        value = value[0] if value else None
        if value is None:
            return None
    value = re.sub(r"\s+", " ", str(value)).strip()
    value = "".join(ch for ch in value if unicodedata.category(ch)[0] != "C")
    return value[:300] or None


def norm_key(value: Optional[str]) -> str:
    if not value:
        return ""
    value = unicodedata.normalize("NFKD", value.lower().replace("đ", "dj"))
    value = "".join(ch for ch in value if not unicodedata.combining(ch))
    value = re.sub(r"\(.*?(remaster|version|edit|mix).*?\)", "", value)
    value = re.sub(r"[^\w\s]", " ", value)
    return re.sub(r"\s+", " ", value).strip()


def canonical_genre(raw) -> Optional[str]:
    if isinstance(raw, (list, tuple)):
        for item in raw:
            g = canonical_genre(item)
            if g:
                return g
        return None
    text = clean_text(raw)
    if not text:
        return None
    first = re.split(r"[;,/|]", text)[0].strip() or text
    low = first.lower()
    if low in GENRE_MAP:
        return GENRE_MAP[low]
    whole = text.lower()
    for key in _KEYS_BY_LENGTH:
        if re.search(rf"(^|[^a-z]){re.escape(key)}([^a-z]|$)", whole):
            return GENRE_MAP[key]
    return first[:40].title()


def parse_duration(value) -> Optional[float]:
    if value is None or value == "":
        return None
    try:
        if isinstance(value, (int, float)):
            d = float(value)
        elif ":" in str(value):
            parts = [float(p) for p in str(value).split(":")]
            d = 0.0
            for p in parts:
                d = d * 60 + p
        else:
            d = float(value)
    except (TypeError, ValueError):
        return None
    return round(d, 2) if 0 < d < 24 * 3600 else None


def parse_year(value) -> Optional[int]:
    if value is None:
        return None
    m = re.search(r"(1[89]\d\d|20\d\d)", str(value))
    return int(m.group(1)) if m else None


def split_artists(value) -> list[str]:
    if value is None:
        return []
    items: Iterable = value if isinstance(value, (list, tuple)) else re.split(r"\s*(?:;|&| feat\.? | ft\.? )\s*",
                                                                              str(value))
    out = []
    for item in items:
        c = clean_text(item)
        if c and c.lower() not in {x.lower() for x in out}:
            out.append(c)
    return out


def dedup_key(title: Optional[str], artist: Optional[str], duration: Optional[float]) -> str:
    bucket = str(int(round(duration / 3))) if duration else "?"
    return f"{norm_key(title)}|{norm_key(artist)}|{bucket}"
