"""Ad-hoc plejliste prema raspoloženju: tekst ("srećna sam", "tužan sam", "I'm happy") -> raspoloženje ->
žanrovi koji mu odgovaraju -> nasumični dostupni zapisi rangirani i po licnom ukusu korisnika."""
from __future__ import annotations

import random
import re
import unicodedata
from datetime import date

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from fincommon.clients import CatalogClient, ServiceUnavailable
from fincommon.security import CurrentUser, get_current_user

from .clients import get_catalog
from .db import get_db
from .engine import _diverse, _norm, user_profile

MOODS = {
    "happy": {"label": "Srećno", "genres": ["Pop", "Dance", "Funk", "Reggae", "Soul-RnB", "Country", "Electronic",
                                           "Easy Listening"],
              "keywords": ["srec", "sretan", "sretn", "radost", "vesel", "veseo", "happy", "joy", "odlicn",
                           "super", "raspolozen"]},
    "sad": {"label": "Tužno", "genres": ["Blues", "Classical", "Folk", "Acoustic", "Ambient", "Soundtrack",
                                         "Lo-Fi", "Instrumental"],
            "keywords": ["tuz", "sad", "depres", "usamlj", "lonely", "plac", "slomljen", "jad", "nesrec",
                         "unhappy", "down"]},
    "energetic": {"label": "Energično", "genres": ["Rock", "Metal", "Punk", "Electronic", "Dance", "Hip-Hop"],
                  "keywords": ["energ", "trening", "teretan", "workout", "gym", "party", "zurk", "trcanj",
                               "motivis", "pumped"]},
    "calm": {"label": "Opušteno", "genres": ["Ambient", "Classical", "Jazz", "Lo-Fi", "Acoustic", "Easy Listening",
                                             "Instrumental"],
             "keywords": ["miran", "mirn", "opust", "relax", "chill", "calm", "umor", "spav", "sleep", "odmor"]},
    "romantic": {"label": "Romantično", "genres": ["Soul-RnB", "Jazz", "Pop", "Easy Listening", "Acoustic"],
                 "keywords": ["zaljub", "ljubav", "romant", "love", "dejt", "date"]},
    "angry": {"label": "Ljutito", "genres": ["Metal", "Punk", "Rock", "Hip-Hop"],
              "keywords": ["ljut", "besan", "besn", "angry", "nervoz", "frustr", "mad"]},
    "focused": {"label": "Fokusirano", "genres": ["Instrumental", "Classical", "Ambient", "Lo-Fi", "Electronic",
                                                  "Experimental", "Jazz"],
                "keywords": ["fokus", "focus", "ucim", "ucenj", "koncentr", "study", "radim", "work"]},
}
_CYR = dict(zip("абвгдђежзијклљмнњопрстћуфхцчџш",
                ["a", "b", "v", "g", "d", "dj", "e", "z", "z", "i", "j", "k", "l", "lj", "m", "n", "nj", "o",
                 "p", "r", "s", "t", "c", "u", "f", "h", "c", "c", "dz", "s"]))

router = APIRouter()


def _plain(text: str) -> str:
    text = "".join(_CYR.get(ch, ch) for ch in text.lower().replace("đ", "dj"))
    text = unicodedata.normalize("NFKD", text)
    return "".join(ch for ch in text if not unicodedata.combining(ch))


def detect_mood(text: str) -> str | None:
    plain = _plain(text or "").strip()
    if plain in MOODS:
        return plain
    words = re.findall(r"[a-z]+", plain)
    hits = {}
    for key, cfg in MOODS.items():
        n = sum(1 for w in words for kw in cfg["keywords"] if w.startswith(kw))
        if n:
            hits[key] = n
    return max(hits, key=lambda k: hits[k]) if hits else None


class MoodIn(BaseModel):
    mood: str = Field(min_length=1, max_length=200)
    limit: int = Field(default=20, ge=5, le=50)


def build_mood_playlist(db: Session, user_id: int, mood: str, catalog: CatalogClient, limit: int = 20,
                        rnd: random.Random | None = None) -> dict:
    cfg = MOODS[mood]
    rnd = rnd or random.Random()
    prof = user_profile(db, user_id)
    g_norm = _norm(prof["genres"])
    a_norm = _norm(prof["artists"])
    pool = catalog.candidates(genres=cfg["genres"], limit=limit * 5)
    fallback = False
    if not pool:
        pool = catalog.candidates(limit=limit * 2)
        fallback = True
    order = {g.lower(): i for i, g in enumerate(cfg["genres"])}
    ranked = []
    for t in pool:
        fit = 1.0 - 0.08 * order.get((t.get("genre") or "").lower(), len(order))
        personal = 0.5 * g_norm.get(t.get("genre") or "", 0) + 0.3 * max(
            [a_norm.get(a, 0) for a in t.get("artists") or []] or [0])
        ranked.append({"track": t, "score": round(fit + personal + rnd.uniform(0, 0.35), 3),
                       "reason": f"{t.get('genre') or 'Raznovrsno'} odgovara raspoloženju"
                                 + (" i vašem ukusu" if personal > 0 else "")})
    ranked.sort(key=lambda x: -x["score"])
    items = _diverse(ranked, limit)
    explanation = (f"Raspoloženje '{cfg['label']}' mapirano je na žanrove: {', '.join(cfg['genres'])}. "
                   "Zapisi su izabrani nasumično iz tih žanrova i rangirani prema vašem ukusu.")
    if fallback:
        explanation = "U arhivi nema zapisa iz žanrova za ovo raspoloženje, pa je data raznovrsna plejlista."
    return {"mood": mood, "label": cfg["label"], "genres": cfg["genres"],
            "name": f"{cfg['label']} - {date.today().strftime('%d.%m.%Y.')}", "explanation": explanation,
            "items": items}


@router.get("/recommendations/moods")
def list_moods(user: CurrentUser = Depends(get_current_user)):
    return [{"key": k, "label": v["label"], "genres": v["genres"]} for k, v in MOODS.items()]


@router.post("/recommendations/mood")
def mood_playlist(data: MoodIn, user: CurrentUser = Depends(get_current_user), db: Session = Depends(get_db),
                  catalog: CatalogClient = Depends(get_catalog)):
    mood = detect_mood(data.mood)
    if not mood:
        raise HTTPException(422, {"message": "Raspoloženje nije prepoznato. Probajte npr. 'srećan sam', "
                                             "'tužna sam', 'treba mi energija', 'opušteno'.",
                                  "supported": list(MOODS)})
    try:
        return build_mood_playlist(db, user.id, mood, catalog, data.limit)
    except ServiceUnavailable:
        raise HTTPException(503, "Katalog trenutno nije dostupan")
