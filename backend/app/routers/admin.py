import csv
import io
from collections import Counter, defaultdict
from statistics import mean

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import StreamingResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from cvdxai.features import FEATURE_NAMES

from ..db import AuditLog, Doctor, PasswordReset, Prediction, audit, get_db, utcnow
from ..schemas import DoctorCreate, DoctorOut, DoctorUpdate, ResetRequestOut, TempPasswordIn
from ..security import admin_only, hash_password

router = APIRouter(prefix="/api/admin", tags=["admin"])


@router.get("/doctors", response_model=list[DoctorOut])
def doctors(db: Session = Depends(get_db), _: Doctor = Depends(admin_only)):
    return db.scalars(select(Doctor).order_by(Doctor.id)).all()


@router.post("/doctors", response_model=DoctorOut, status_code=201)
def add_doctor(body: DoctorCreate, db: Session = Depends(get_db), me: Doctor = Depends(admin_only)):
    email = body.email.lower()
    if db.scalar(select(Doctor).where(Doctor.email == email)):
        raise HTTPException(status.HTTP_409_CONFLICT, "A doctor with this email already exists")
    d = Doctor(name=body.name, email=email, hospital=body.hospital, role=body.role,
               password_hash=hash_password(body.password))
    db.add(d)
    db.commit()
    db.refresh(d)
    audit(db, "doctor_added", me.id, target=f"doctor:{d.id}")
    return d


@router.patch("/doctors/{did}", response_model=DoctorOut)
def update_doctor(did: int, body: DoctorUpdate, db: Session = Depends(get_db), me: Doctor = Depends(admin_only)):
    d = db.get(Doctor, did)
    if not d:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Doctor not found")
    if d.id == me.id and (body.is_active is False or body.role == "doctor"):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "You cannot deactivate or demote yourself")
    if body.is_active is not None:
        d.is_active = body.is_active
    if body.role:
        d.role = body.role
    if body.password:
        d.password_hash = hash_password(body.password)
    db.commit()
    audit(db, "doctor_updated", me.id, target=f"doctor:{d.id}")
    return d


@router.get("/reset-requests", response_model=list[ResetRequestOut])
def reset_requests(db: Session = Depends(get_db), _: Doctor = Depends(admin_only)):
    rows = db.scalars(select(PasswordReset).where(PasswordReset.status == "requested")
                      .order_by(PasswordReset.created_at.desc())).all()
    return [ResetRequestOut(id=r.id, doctor_id=r.doctor_id, name=r.doctor.name, email=r.doctor.email,
                            hospital=r.doctor.hospital or "", status=r.status, created_at=r.created_at) for r in rows]


@router.post("/reset-requests/{rid}/temp-password")
def set_temp_password(rid: int, body: TempPasswordIn, db: Session = Depends(get_db), me: Doctor = Depends(admin_only)):
    r = db.get(PasswordReset, rid)
    if not r or r.status != "requested":
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Request not found or already handled")
    r.doctor.password_hash = hash_password(body.password)
    r.status, r.resolved_at = "temp_set", utcnow()
    db.commit()
    audit(db, "temp_password_set", me.id, target=f"doctor:{r.doctor_id}")
    return {"message": f"Temporary password set for {r.doctor.name}. They must change it after signing in."}


@router.post("/reset-requests/{rid}/dismiss")
def dismiss_request(rid: int, db: Session = Depends(get_db), _: Doctor = Depends(admin_only)):
    r = db.get(PasswordReset, rid)
    if not r or r.status != "requested":
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Request not found or already handled")
    r.status, r.resolved_at = "done", utcnow()
    db.commit()
    return {"message": "Request dismissed"}


@router.get("/audit")
def audit_log(limit: int = 100, db: Session = Depends(get_db), _: Doctor = Depends(admin_only)):
    rows = db.scalars(select(AuditLog).order_by(AuditLog.id.desc()).limit(min(limit, 500))).all()
    return [{"id": a.id, "at": a.at, "action": a.action, "target": a.target, "ip": a.ip,
             "doctor": a.doctor.name if a.doctor else None} for a in rows]


def _auroc(y, p):
    pos = [s for s, t in zip(p, y) if t == 1]
    neg = [s for s, t in zip(p, y) if t == 0]
    if not pos or not neg:
        return None
    wins = sum((a > b) + 0.5 * (a == b) for a in pos for b in neg)
    return wins / (len(pos) * len(neg))


@router.get("/stats")
def stats(db: Session = Depends(get_db), _: Doctor = Depends(admin_only)):
    preds = db.scalars(select(Prediction)).all()
    fbs = [p.feedback for p in preds if p.feedback]
    bands = Counter(p.band for p in preds)
    conf = Counter(p.uncertainty.get("confidence") for p in preds)
    per_day = defaultdict(int)
    for p in preds:
        per_day[p.created_at.strftime("%Y-%m-%d")] += 1
    confirmed = [(1 if p.feedback.diagnosis == "cvd" else 0, p.risk, p.threshold, p)
                 for p in preds if p.feedback and p.feedback.diagnosis in ("cvd", "no_cvd")]
    y = [c[0] for c in confirmed]
    risk = [c[1] for c in confirmed]
    validation = None
    if confirmed:
        flagged = [r >= t for _, r, t, _ in confirmed]
        tp = sum(f and t == 1 for f, t in zip(flagged, y))
        fn = sum((not f) and t == 1 for f, t in zip(flagged, y))
        tn = sum((not f) and t == 0 for f, t in zip(flagged, y))
        fp = sum(f and t == 0 for f, t in zip(flagged, y))
        groups = {}
        for label, cond in (("female", lambda p: p.inputs["sex"] == 0), ("male", lambda p: p.inputs["sex"] == 1),
                            ("age 18–44", lambda p: p.inputs["age_group"] <= 5),
                            ("age 45–64", lambda p: 6 <= p.inputs["age_group"] <= 9),
                            ("age 65+", lambda p: p.inputs["age_group"] >= 10)):
            sub = [c for c in confirmed if cond(c[3])]
            sy = [c[0] for c in sub]
            groups[label] = {"n": len(sub), "cases": sum(sy),
                             "recall": (sum(c[1] >= c[2] and c[0] == 1 for c in sub) / sum(sy)) if sum(sy) else None,
                             "auroc": _auroc(sy, [c[1] for c in sub])}
        validation = {
            "n": len(confirmed), "cases": sum(y), "auroc": _auroc(y, risk),
            "recall": tp / (tp + fn) if tp + fn else None, "specificity": tn / (tn + fp) if tn + fp else None,
            "mean_predicted": mean(risk), "observed_rate": mean(y), "by_group": groups,
        }
    rel = [p.explanation["reliability"]["score"] for p in preds if p.explanation_status == "done" and p.explanation]
    return {
        "predictions": len(preds),
        "doctors": db.query(Doctor).filter(Doctor.is_active.is_(True)).count(),
        "bands": dict(bands),
        "confidence": dict(conf),
        "per_day": [{"date": d, "count": per_day[d]} for d in sorted(per_day)][-30:],
        "feedback": {
            "n": len(fbs),
            "mean_trust": mean([f.trust for f in fbs if f.trust]) if any(f.trust for f in fbs) else None,
            "mean_usefulness": mean([f.usefulness for f in fbs if f.usefulness]) if any(f.usefulness for f in fbs) else None,
            "factors_agree": dict(Counter(f.factors_agree for f in fbs if f.factors_agree)),
        },
        "mean_reliability": mean(rel) if rel else None,
        "validation": validation,
    }


@router.get("/export.csv")
def export(db: Session = Depends(get_db), me: Doctor = Depends(admin_only)):
    """Anonymised predictions with feedback, for analysis in Python/R/Excel."""
    audit(db, "export_csv", me.id)
    buf = io.StringIO()
    w = csv.writer(buf)
    head = (["prediction_id", "created_at", "doctor_id", "model_version", "risk", "band", "threshold", "confidence",
             "model_spread", "reliability"] + FEATURE_NAMES
            + ["trust", "usefulness", "factors_agree", "diagnosis", "comment"])
    w.writerow(head)
    for p in db.scalars(select(Prediction).order_by(Prediction.id)).all():
        f = p.feedback
        rel = p.explanation["reliability"]["score"] if p.explanation_status == "done" and p.explanation else ""
        w.writerow([p.id, p.created_at.isoformat(), p.doctor_id, p.model_version, f"{p.risk:.5f}", p.band,
                    f"{p.threshold:.5f}", p.uncertainty.get("confidence"), f"{p.uncertainty.get('model_spread', 0):.4f}",
                    rel] + [p.inputs[n] for n in FEATURE_NAMES]
                   + ([f.trust, f.usefulness, f.factors_agree, f.diagnosis, f.comment] if f else ["", "", "", "", ""]))
    buf.seek(0)
    return StreamingResponse(iter([buf.getvalue()]), media_type="text/csv",
                             headers={"Content-Disposition": 'attachment; filename="cardioxai-export.csv"'})
