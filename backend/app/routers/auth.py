from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db import Doctor, get_db
from ..schemas import DoctorOut, Token
from ..security import create_token, current_doctor, verify_password

router = APIRouter(prefix="/api/auth", tags=["auth"])


@router.post("/login", response_model=Token)
def login(form: OAuth2PasswordRequestForm = Depends(), db: Session = Depends(get_db)):
    doc = db.scalar(select(Doctor).where(Doctor.email == form.username.lower().strip()))
    if not doc or not doc.is_active or not verify_password(form.password, doc.password_hash):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Wrong email or password")
    return Token(access_token=create_token(doc))


@router.get("/me", response_model=DoctorOut)
def me(doc: Doctor = Depends(current_doctor)):
    return doc
