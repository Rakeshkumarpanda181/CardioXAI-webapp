import hashlib
import threading
import time
from collections import defaultdict, deque
from datetime import datetime, timedelta, timezone

import bcrypt
from fastapi import Depends, HTTPException, Request, status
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


def _pw_version(doctor: Doctor) -> str:
    """Short fingerprint of the password hash: a password change or reset ends all old sessions."""
    return hashlib.sha256(doctor.password_hash.encode()).hexdigest()[:16]


def create_token(doctor: Doctor) -> str:
    s = get_settings()
    exp = datetime.now(timezone.utc) + timedelta(minutes=s.jwt_expire_minutes)
    return jwt.encode({"sub": str(doctor.id), "role": doctor.role, "pwv": _pw_version(doctor), "exp": exp},
                      s.jwt_secret, algorithm=ALGO)


def client_ip(request: Request) -> str:
    fwd = request.headers.get("x-forwarded-for", "")
    return fwd.split(",")[0].strip() if fwd else (request.client.host if request.client else "")


class RateLimiter:
    """In-memory sliding window: at most `limit` events per `window` seconds per key."""

    def __init__(self, limit: int, window: float):
        self.limit, self.window = limit, window
        self.events = defaultdict(deque)
        self.lock = threading.Lock()

    def retry_after(self, key: str) -> int:
        now = time.monotonic()
        with self.lock:
            q = self.events[key]
            while q and now - q[0] > self.window:
                q.popleft()
            return int(self.window - (now - q[0])) + 1 if len(q) >= self.limit else 0

    def hit(self, key: str):
        with self.lock:
            self.events[key].append(time.monotonic())

    def reset(self, key: str):
        with self.lock:
            self.events.pop(key, None)


login_limiter = RateLimiter(limit=5, window=15 * 60)    # 5 wrong passwords per account+IP per 15 min
forgot_limiter = RateLimiter(limit=5, window=60 * 60)   # 5 reset requests per IP per hour


def current_doctor(token: str = Depends(oauth2), db: Session = Depends(get_db)) -> Doctor:
    err = HTTPException(status.HTTP_401_UNAUTHORIZED, "Not signed in or session expired",
                        headers={"WWW-Authenticate": "Bearer"})
    try:
        payload = jwt.decode(token, get_settings().jwt_secret, algorithms=[ALGO])
        doc = db.get(Doctor, int(payload["sub"]))
    except (JWTError, KeyError, ValueError):
        raise err
    if not doc or not doc.is_active or payload.get("pwv") != _pw_version(doc):
        raise err
    return doc


def admin_only(doc: Doctor = Depends(current_doctor)) -> Doctor:
    if doc.role != "admin":
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Admin access needed")
    return doc
