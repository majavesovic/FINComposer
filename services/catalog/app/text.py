import re
import unicodedata

_SPECIAL = str.maketrans({"đ": "dj", "Đ": "dj", "ß": "ss", "æ": "ae", "ø": "o", "ł": "l"})
_CYR = dict(zip("абвгдђежзијклљмнњопрстћуфхцчџш",
                ["a", "b", "v", "g", "d", "dj", "e", "z", "z", "i", "j", "k", "l", "lj", "m", "n", "nj", "o",
                 "p", "r", "s", "t", "c", "u", "f", "h", "c", "c", "dz", "s"]))


def normalize(value: str | None) -> str:
    """Mala slova, bez dijakritika, cirilica -> latinica, sabijeni razmaci (za pretragu i deduplikaciju)."""
    if not value:
        return ""
    value = value.lower().translate(_SPECIAL)
    value = "".join(_CYR.get(ch, ch) for ch in value)
    value = unicodedata.normalize("NFKD", value)
    value = "".join(ch for ch in value if not unicodedata.combining(ch))
    return re.sub(r"\s+", " ", value).strip()


def like_pattern(value: str) -> str:
    escaped = normalize(value).replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{escaped}%"
