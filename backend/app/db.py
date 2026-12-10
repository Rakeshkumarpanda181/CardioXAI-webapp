from datetime import datetime, timezone

from sqlalchemy import (JSON, Boolean, Column, DateTime, Float, ForeignKey, Integer, String, Text, UniqueConstraint,
                        create_engine)
from sqlalchemy.orm import declarative_base, relationship, sessionmaker

from .config import get_settings

settings = get_settings()
_url = settings.database_url
if _url.startswith("postgres://"):  # Supabase/Heroku style URL
    _url = _url.replace("postgres://", "postgresql+psycopg://", 1)
elif _url.startswith("postgresql://"):
    _url = _url.replace("postgresql://", "postgresql+psycopg://", 1)

engine = create_engine(
    _url,
    connect_args={"check_same_thread": False} if _url.startswith("sqlite") else {},
    pool_pre_ping=True,
)
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
Base = declarative_base()


def utcnow():
    return datetime.now(timezone.utc)


class Doctor(Base):
    __tablename__ = "doctors"
    id = Column(Integer, primary_key=True)
    name = Column(String(120), nullable=False)
    email = Column(String(200), unique=True, nullable=False, index=True)
    hospital = Column(String(200), default="")
    role = Column(String(20), default="doctor")  # doctor | admin
    password_hash = Column(String(200), nullable=False)
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime(timezone=True), default=utcnow)
    predictions = relationship("Prediction", back_populates="doctor")


class PasswordReset(Base):
    """Forgot-password requests. The hospital admin sets a temporary password
    (no e-mail server needed); the doctor must choose a new one at next sign-in."""
    __tablename__ = "password_resets"
    id = Column(Integer, primary_key=True)
    doctor_id = Column(Integer, ForeignKey("doctors.id"), nullable=False, index=True)
    status = Column(String(20), default="requested")  # requested | temp_set | done
    created_at = Column(DateTime(timezone=True), default=utcnow)
    resolved_at = Column(DateTime(timezone=True), nullable=True)
    doctor = relationship("Doctor")


class Prediction(Base):
    """One anonymised assessment. No name, phone, Aadhaar or hospital ID is stored."""
    __tablename__ = "predictions"
    id = Column(Integer, primary_key=True)
    doctor_id = Column(Integer, ForeignKey("doctors.id"), nullable=False, index=True)
    inputs = Column(JSON, nullable=False)
    risk = Column(Float, nullable=False)
    band = Column(String(20), nullable=False)
    threshold = Column(Float, nullable=False)
    uncertainty = Column(JSON, nullable=False)
    attention = Column(JSON, nullable=False)
    action = Column(Text, nullable=False)
    model_version = Column(String(50), nullable=False)
    explanation_status = Column(String(20), default="pending")  # pending | running | done | failed
    explanation = Column(JSON)
    counterfactual_status = Column(String(20), default="pending")
    counterfactuals = Column(JSON)
    created_at = Column(DateTime(timezone=True), default=utcnow, index=True)
    doctor = relationship("Doctor", back_populates="predictions")
    feedback = relationship("Feedback", back_populates="prediction", uselist=False)


class Feedback(Base):
    __tablename__ = "feedback"
    __table_args__ = (UniqueConstraint("prediction_id", name="uq_feedback_prediction"),)
    id = Column(Integer, primary_key=True)
    prediction_id = Column(Integer, ForeignKey("predictions.id"), nullable=False)
    doctor_id = Column(Integer, ForeignKey("doctors.id"), nullable=False)
    trust = Column(Integer)            # 1–5
    usefulness = Column(Integer)       # 1–5
    factors_agree = Column(String(10))  # yes | partly | no
    diagnosis = Column(String(20), default="unknown")  # unknown | cvd | no_cvd
    comment = Column(Text, default="")
    created_at = Column(DateTime(timezone=True), default=utcnow)
    updated_at = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)
    prediction = relationship("Prediction", back_populates="feedback")


class AuditLog(Base):
    """Who did what and when (no patient answers are stored here)."""
    __tablename__ = "audit_log"
    id = Column(Integer, primary_key=True)
    at = Column(DateTime(timezone=True), default=utcnow, index=True)
    doctor_id = Column(Integer, ForeignKey("doctors.id"), nullable=True, index=True)
    action = Column(String(40), nullable=False)   # login_ok, login_failed, predict, view, report, export, ...
    target = Column(String(80), default="")       # e.g. prediction:12, doctor:3
    ip = Column(String(64), default="")
    doctor = relationship("Doctor")


def audit(db, action: str, doctor_id=None, target: str = "", ip: str = ""):
    """Write one audit row; never breaks the request if logging fails."""
    try:
        db.add(AuditLog(action=action, doctor_id=doctor_id, target=target[:80], ip=(ip or "")[:64]))
        db.commit()
    except Exception:
        db.rollback()


def init_db():
    Base.metadata.create_all(engine)


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
