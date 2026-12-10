from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db import Doctor, PasswordReset, audit, get_db, utcnow
from ..schemas import ChangePasswordIn, DoctorOut, ForgotIn, Token, TokenWithUser
from ..security import (client_ip, create_token, current_doctor, forgot_limiter, hash_password, login_limiter,
                        verify_password)

router = APIRouter(prefix="/api/auth", tags=["auth"])


@router.post("/login", response_model=Token)
def login(request: Request, form: OAuth2PasswordRequestForm = Depends(), db: Session = Depends(get_db)):
    email, ip = form.username.lower().strip(), client_ip(request)
    key = f"{email}|{ip}"
    wait = login_limiter.retry_after(key)
    if wait:
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS,
                            f"Too many wrong attempts. Try again in {max(1, wait // 60)} minute(s) or use Forgot password.",
                            headers={"Retry-After": str(wait)})
    doc = db.scalar(select(Doctor).where(Doctor.email == email))
    if not doc or not doc.is_active or not verify_password(form.password, doc.password_hash):
        login_limiter.hit(key)
        audit(db, "login_failed", doc.id if doc else None, target=email if not doc else "", ip=ip)
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Wrong email or password")
    login_limiter.reset(key)
    audit(db, "login_ok", doc.id, ip=ip)
    return Token(access_token=create_token(doc))


def must_change(db: Session, doc: Doctor) -> bool:
    return db.scalar(select(PasswordReset.id).where(PasswordReset.doctor_id == doc.id,
                                                    PasswordReset.status == "temp_set")) is not None


def doctor_out(db: Session, doc: Doctor) -> DoctorOut:
    out = DoctorOut.model_validate(doc)
    out.must_change_password = must_change(db, doc)
    return out


@router.get("/me", response_model=DoctorOut)
def me(doc: Doctor = Depends(current_doctor), db: Session = Depends(get_db)):
    return doctor_out(db, doc)


FORGOT_MSG = ("If this e-mail has an account, your hospital admin has been notified. "
              "They will give you a temporary password in person.")


@router.post("/forgot")
def forgot(body: ForgotIn, request: Request, db: Session = Depends(get_db)):
    """Always gives the same answer, so nobody can learn which e-mails have accounts."""
    ip = client_ip(request)
    if forgot_limiter.retry_after(ip):
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, "Too many requests. Please try again later.")
    forgot_limiter.hit(ip)
    doc = db.scalar(select(Doctor).where(Doctor.email == body.email.lower().strip()))
    if doc and doc.is_active:
        open_req = db.scalar(select(PasswordReset).where(PasswordReset.doctor_id == doc.id,
                                                         PasswordReset.status == "requested"))
        if open_req is None:  # one open request per account
            db.add(PasswordReset(doctor_id=doc.id))
            db.commit()
            audit(db, "reset_requested", doc.id, ip=ip)
    return {"message": FORGOT_MSG}


@router.post("/change-password", response_model=TokenWithUser)
def change_password(body: ChangePasswordIn, request: Request, doc: Doctor = Depends(current_doctor),
                    db: Session = Depends(get_db)):
    if not verify_password(body.current_password, doc.password_hash):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Current password is wrong")
    if body.new_password == body.current_password:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Choose a password different from the current one")
    doc.password_hash = hash_password(body.new_password)
    for r in db.scalars(select(PasswordReset).where(PasswordReset.doctor_id == doc.id,
                                                    PasswordReset.status.in_(("requested", "temp_set")))):
        r.status, r.resolved_at = "done", utcnow()
    db.commit()
    audit(db, "password_changed", doc.id, ip=client_ip(request))
    # old sessions end with the old password; hand this device a fresh token
    return TokenWithUser(access_token=create_token(doc), user=doctor_out(db, doc))
