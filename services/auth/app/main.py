"""auth-service: registracija, prijava, odjava, profil i validacija sesija."""
import logging
import os
import uuid
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
from typing import Optional

from fastapi import Depends, FastAPI, Header, HTTPException, Response, status
from sqlalchemy import or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from fincommon.db import wait_for_db
from fincommon.security import create_access_token, decode_token, extract_bearer

from .db import Base, SessionLocal, engine, get_db
from .models import User, UserSession
from .schemas import LoginIn, PasswordChange, RegisterIn, TokenOut, UserOut, UserUpdate
from .security import hash_password, verify_password

log = logging.getLogger("auth-service")
logging.basicConfig(level=logging.INFO)


def ensure_admin() -> None:
    username = os.getenv("ADMIN_USERNAME", "admin")
    password = os.getenv("ADMIN_PASSWORD", "")
    if not password:
        return
    with SessionLocal() as db:
        if db.scalar(select(User).where(User.username == username)):
            return
        db.add(User(username=username, email=os.getenv("ADMIN_EMAIL", "admin@fincomposer.local"),
                    display_name="Administrator", password_hash=hash_password(password), role="admin"))
        try:
            db.commit()
            log.info("Kreiran administratorski nalog '%s'", username)
        except IntegrityError:  # pragma: no cover - druga replika ga je upravo kreirala
            db.rollback()


@asynccontextmanager
async def lifespan(app: FastAPI):
    wait_for_db(engine)
    Base.metadata.create_all(engine)
    ensure_admin()
    yield


app = FastAPI(title="FINComposer auth-service", version="1.0.0", lifespan=lifespan)


def _aware(dt: datetime) -> datetime:
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def current_session(authorization: Optional[str] = Header(default=None),
                    db: Session = Depends(get_db)) -> tuple[User, UserSession]:
    token = extract_bearer(authorization)
    if not token:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Potrebna je prijava")
    claims = decode_token(token)
    sess = db.get(UserSession, claims.get("sid", ""))
    now = datetime.now(timezone.utc)
    if not sess or sess.revoked_at is not None or _aware(sess.expires_at) < now:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Sesija nije aktivna, prijavite se ponovo")
    user = db.get(User, sess.user_id)
    if not user:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Korisnik ne postoji")
    return user, sess


def current_user(ctx=Depends(current_session)) -> User:
    return ctx[0]


@app.get("/health")
def health():
    return {"status": "ok", "service": "auth"}


@app.post("/auth/register", response_model=UserOut, status_code=201)
def register(data: RegisterIn, db: Session = Depends(get_db)):
    exists = db.scalar(select(User).where(or_(User.username == data.username, User.email == data.email.lower())))
    if exists:
        raise HTTPException(status.HTTP_409_CONFLICT, "Korisničko ime ili email su već zauzeti")
    user = User(username=data.username, email=data.email.lower(),
                display_name=data.display_name or data.username,
                password_hash=hash_password(data.password), role="user")
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


@app.post("/auth/login", response_model=TokenOut)
def login(data: LoginIn, db: Session = Depends(get_db)):
    ident = data.username.strip()
    user = db.scalar(select(User).where(or_(User.username == ident, User.email == ident.lower())))
    if not user or not verify_password(data.password, user.password_hash):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Pogrešno korisničko ime ili lozinka")
    ttl = int(os.getenv("JWT_TTL_MINUTES", "240"))
    sess = UserSession(id=uuid.uuid4().hex, user_id=user.id,
                       expires_at=datetime.now(timezone.utc) + timedelta(minutes=ttl))
    db.add(sess)
    db.commit()
    token = create_access_token(user.id, user.username, user.role, sess.id, ttl)
    return TokenOut(access_token=token, expires_in=ttl * 60, user=UserOut.model_validate(user))


@app.post("/auth/logout", status_code=204)
def logout(ctx=Depends(current_session), db: Session = Depends(get_db)):
    _, sess = ctx
    sess = db.merge(sess)
    sess.revoked_at = datetime.now(timezone.utc)
    db.commit()
    return Response(status_code=204)


@app.get("/auth/validate")
def validate(ctx=Depends(current_session)):
    """Koriste ga ostali servisi da provere da sesija nije odjavljena."""
    user, sess = ctx
    return {"id": user.id, "username": user.username, "role": user.role, "sid": sess.id}


@app.get("/auth/me", response_model=UserOut)
def me(user: User = Depends(current_user)):
    return user


def _apply_update(target: User, data: UserUpdate, actor: User, db: Session) -> User:
    if data.email is not None and data.email.lower() != target.email:
        if db.scalar(select(User).where(User.email == data.email.lower(), User.id != target.id)):
            raise HTTPException(status.HTTP_409_CONFLICT, "Email je već zauzet")
        target.email = data.email.lower()
    if data.display_name is not None:
        target.display_name = data.display_name
    if data.role is not None and data.role != target.role:
        if actor.role != "admin":
            raise HTTPException(status.HTTP_403_FORBIDDEN, "Samo administrator može da menja uloge")
        target.role = data.role
    db.commit()
    db.refresh(target)
    return target


@app.put("/auth/me", response_model=UserOut)
def update_me(data: UserUpdate, user: User = Depends(current_user), db: Session = Depends(get_db)):
    user = db.merge(user)
    return _apply_update(user, data, user, db)


@app.put("/auth/me/password", status_code=204)
def change_password(data: PasswordChange, ctx=Depends(current_session), db: Session = Depends(get_db)):
    user, sess = ctx
    user = db.merge(user)
    if not verify_password(data.current_password, user.password_hash):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Trenutna lozinka nije ispravna")
    user.password_hash = hash_password(data.new_password)
    # odjavi sve ostale sesije korisnika
    now = datetime.now(timezone.utc)
    for other in db.scalars(select(UserSession).where(UserSession.user_id == user.id,
                                                      UserSession.id != sess.id,
                                                      UserSession.revoked_at.is_(None))):
        other.revoked_at = now
    db.commit()
    return Response(status_code=204)


@app.get("/auth/users", response_model=list[UserOut])
def list_users(user: User = Depends(current_user), db: Session = Depends(get_db)):
    if user.role != "admin":
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Potrebna su administratorska prava")
    return list(db.scalars(select(User).order_by(User.id)))


@app.put("/auth/users/{user_id}", response_model=UserOut)
def update_user(user_id: int, data: UserUpdate, actor: User = Depends(current_user), db: Session = Depends(get_db)):
    if actor.id != user_id and actor.role != "admin":
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Ne možete menjati podatke drugih korisnika")
    target = db.get(User, user_id)
    if not target:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Korisnik ne postoji")
    return _apply_update(target, data, actor, db)
