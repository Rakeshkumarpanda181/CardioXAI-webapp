from datetime import datetime, timedelta, timezone

import bcrypt
from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from jose import JWTError, jwt
from sqlalchemy.orm import Session

from .config import get_settings
from .db import Doctor, get_db

oauth2 = OAuth2PasswordBearer(tokenUrl="/api/auth/login")
ALGO = "HS256"


def hash_password(pw: str) -> str:
    return bcrypt.hashpw(pw.encode()[:72], bcrypt.gensalt()).decode()


def verify_password(pw: str, hashed: str) -> bool:
    try:
        return bcrypt.checkpw(pw.encode()[:72], hashed.encode())
    except ValueError:
        return False


def create_token(doctor: Doctor) -> str:
    s = get_settings()
    exp = datetime.now(timezone.utc) + timedelta(minutes=s.jwt_expire_minutes)
    return jwt.encode({"sub": str(doctor.id), "role": doctor.role, "exp": exp}, s.jwt_secret, algorithm=ALGO)


def current_doctor(token: str = Depends(oauth2), db: Session = Depends(get_db)) -> Doctor:
    err = HTTPException(status.HTTP_401_UNAUTHORIZED, "Not signed in or session expired",
                        headers={"WWW-Authenticate": "Bearer"})
    try:
        payload = jwt.decode(token, get_settings().jwt_secret, algorithms=[ALGO])
        doc = db.get(Doctor, int(payload["sub"]))
    except (JWTError, KeyError, ValueError):
        raise err
    if not doc or not doc.is_active:
        raise err
    return doc


def admin_only(doc: Doctor = Depends(current_doctor)) -> Doctor:
    if doc.role != "admin":
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Admin access needed")
    return doc
