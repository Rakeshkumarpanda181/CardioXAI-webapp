import logging
from typing import Optional

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, status
from fastapi.responses import Response
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from cvdxai.explain import patient_text
from cvdxai.features import validate_record

from ..db import Doctor, Feedback, Prediction, SessionLocal, audit, get_db, utcnow
from ..schemas import DeleteIn, FeedbackIn, FeedbackOut, Page, PatientInput, PatientText, PredictionOut, PredictionSummary
from ..security import current_doctor
from ..services.model_service import model_service
from ..services.report import build_pdf

router = APIRouter(prefix="/api/predictions", tags=["predictions"])
log = logging.getLogger("cardioxai.predictions")


def _ready():
    if not model_service.ready:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, model_service.error or "Model is still loading")


def _get(db: Session, pid: int, doc: Doctor) -> Prediction:
    p = db.get(Prediction, pid)
    if not p or (doc.role != "admin" and p.doctor_id != doc.id):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Prediction not found")
    return p


def run_explanations(pid: int):
    """Background job: SHAP + LIME + reliability, then DiCE counterfactuals."""
    db = SessionLocal()
    try:
        p = db.get(Prediction, pid)
        if p is None:
            return
        if p.explanation_status != "done":
            p.explanation_status = "running"
            db.commit()
            try:
                p.explanation = model_service.explain(p.inputs)
                p.explanation_status = "done"
            except Exception:
                log.exception("explanation failed for %s", pid)
                p.explanation_status = "failed"
            db.commit()
        if p.counterfactual_status != "done":
            p.counterfactual_status = "running"
            db.commit()
            try:
                p.counterfactuals = model_service.counterfactuals(p.inputs, risk_before=p.risk)
                p.counterfactual_status = "done"
            except Exception:
                log.exception("counterfactuals failed for %s", pid)
                p.counterfactual_status = "failed"
            db.commit()
    finally:
        db.close()


def resume_unfinished():
    """After a restart, finish explanation jobs that were cut off (statuses left at pending/running)."""
    if not model_service.ready:
        return
    db = SessionLocal()
    try:
        busy = ("pending", "running")
        ids = db.scalars(select(Prediction.id).where(
            (Prediction.explanation_status.in_(busy)) | (Prediction.counterfactual_status.in_(busy)))
            .order_by(Prediction.id.desc()).limit(20)).all()
        for pid in ids:
            p = db.get(Prediction, pid)
            if p.explanation_status == "running":
                p.explanation_status = "pending"
            if p.counterfactual_status == "running":
                p.counterfactual_status = "pending"
        db.commit()
    finally:
        db.close()
    for pid in ids:
        run_explanations(pid)


@router.post("", response_model=PredictionOut, status_code=201)
def create(body: PatientInput, tasks: BackgroundTasks, db: Session = Depends(get_db),
           doc: Doctor = Depends(current_doctor)):
    _ready()
    try:
        record = validate_record(body.answers)
    except ValueError as e:
        raise HTTPException(422, str(e))
    out = model_service.predict(record)
    p = Prediction(doctor_id=doc.id, inputs=record, risk=out["risk"], band=out["band"], threshold=out["threshold"],
                   uncertainty=out["uncertainty"], attention=out["attention"], action=out["action"],
                   model_version=out["model_version"])
    db.add(p)
    db.commit()
    db.refresh(p)
    audit(db, "predict", doc.id, target=f"prediction:{p.id}")
    tasks.add_task(run_explanations, p.id)
    return p


@router.get("", response_model=Page)
def list_predictions(limit: int = Query(25, le=200), offset: int = 0,
                     band: Optional[str] = Query(None, pattern="^(low|moderate|high)$"),
                     diagnosis: Optional[str] = Query(None, pattern="^(unknown|cvd|no_cvd)$"),
                     q: Optional[str] = Query(None, max_length=20),
                     db: Session = Depends(get_db), doc: Doctor = Depends(current_doctor)):
    """Assessment list with optional filters: risk band, diagnosis status and '#id' search."""
    conds = []
    if doc.role != "admin":
        conds.append(Prediction.doctor_id == doc.id)
    if band:
        conds.append(Prediction.band == band)
    if diagnosis == "unknown":
        conds.append(~Prediction.id.in_(select(Feedback.prediction_id).where(Feedback.diagnosis.in_(("cvd", "no_cvd")))))
    elif diagnosis:
        conds.append(Prediction.id.in_(select(Feedback.prediction_id).where(Feedback.diagnosis == diagnosis)))
    if q:
        digits = q.strip().lstrip("#")
        if digits.isdigit():
            conds.append(Prediction.id == int(digits))
        else:
            return Page(items=[], total=0)
    rows = db.scalars(select(Prediction).where(*conds).order_by(Prediction.id.desc()).limit(limit).offset(offset)).all()
    items = [PredictionSummary(id=r.id, risk=r.risk, band=r.band, confidence=r.uncertainty.get("confidence", ""),
                               created_at=r.created_at, doctor_name=r.doctor.name, has_feedback=r.feedback is not None,
                               diagnosis=r.feedback.diagnosis if r.feedback else "unknown") for r in rows]
    return Page(items=items, total=db.scalar(select(func.count(Prediction.id)).where(*conds)) or 0)


def _delete(db: Session, p: Prediction):
    if p.feedback is not None:
        db.delete(p.feedback)
    db.delete(p)


@router.delete("/{pid}", status_code=204)
def delete_one(pid: int, db: Session = Depends(get_db), doc: Doctor = Depends(current_doctor)):
    """Permanently delete one assessment (and its feedback). Doctors: their own; admins: any."""
    p = _get(db, pid, doc)
    _delete(db, p)
    db.commit()
    audit(db, "delete_prediction", doc.id, target=f"prediction:{pid}")
    return Response(status_code=204)


@router.post("/delete")
def delete_many(body: DeleteIn, db: Session = Depends(get_db), doc: Doctor = Depends(current_doctor)):
    """Permanently delete several assessments at once."""
    done = []
    for pid in sorted(set(body.ids)):
        p = db.get(Prediction, pid)
        if p and (doc.role == "admin" or p.doctor_id == doc.id):
            _delete(db, p)
            done.append(pid)
    db.commit()
    if done:
        audit(db, "delete_prediction", doc.id, target=f"{len(done)} assessments")
    return {"deleted": done}


@router.get("/{pid}", response_model=PredictionOut)
def get_one(pid: int, db: Session = Depends(get_db), doc: Doctor = Depends(current_doctor)):
    return _get(db, pid, doc)


@router.post("/{pid}/explain", response_model=PredictionOut)
def retry_explanations(pid: int, tasks: BackgroundTasks, db: Session = Depends(get_db),
                       doc: Doctor = Depends(current_doctor)):
    _ready()
    p = _get(db, pid, doc)
    if p.explanation_status == "failed":
        p.explanation_status = "pending"
    if p.counterfactual_status == "failed":
        p.counterfactual_status = "pending"
    db.commit()
    tasks.add_task(run_explanations, p.id)
    return p


@router.get("/{pid}/patient-text", response_model=PatientText)
def get_patient_text(pid: int, lang: str = Query("en", pattern="^(en|te|or)$"), db: Session = Depends(get_db),
                     doc: Doctor = Depends(current_doctor)):
    p = _get(db, pid, doc)
    if p.explanation_status != "done":
        raise HTTPException(status.HTTP_409_CONFLICT, "Explanations are still being prepared")
    best = (p.counterfactuals or {}).get("best") if p.counterfactual_status == "done" else None
    text = patient_text(lang, p.risk, p.band, p.explanation["factors"], best)
    return PatientText(lang=lang, text=text, draft_translation=lang != "en")


@router.put("/{pid}/feedback", response_model=FeedbackOut)
def save_feedback(pid: int, body: FeedbackIn, db: Session = Depends(get_db), doc: Doctor = Depends(current_doctor)):
    p = _get(db, pid, doc)
    fb = p.feedback or Feedback(prediction_id=p.id, doctor_id=doc.id)
    for k, v in body.model_dump().items():
        setattr(fb, k, v)
    fb.updated_at = utcnow()
    db.add(fb)
    db.commit()
    db.refresh(fb)
    return fb


@router.get("/{pid}/report.pdf")
def report(pid: int, db: Session = Depends(get_db), doc: Doctor = Depends(current_doctor)):
    p = _get(db, pid, doc)
    pdf = build_pdf(p, model_service.manifest)
    audit(db, "report_pdf", doc.id, target=f"prediction:{p.id}")
    return Response(pdf, media_type="application/pdf",
                    headers={"Content-Disposition": f'attachment; filename="cardioxai-report-{p.id}.pdf"'})
