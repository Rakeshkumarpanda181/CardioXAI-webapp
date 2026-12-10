from datetime import datetime
from typing import Any, Dict, List, Literal, Optional

from pydantic import BaseModel, EmailStr, Field, field_validator


class Token(BaseModel):
    access_token: str
    token_type: str = "bearer"


class DoctorOut(BaseModel):
    id: int
    name: str
    email: str
    hospital: str
    role: str
    is_active: bool
    must_change_password: bool = False

    model_config = {"from_attributes": True}


class TokenWithUser(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: DoctorOut


class ForgotIn(BaseModel):
    email: str = Field(min_length=3, max_length=200)


class ChangePasswordIn(BaseModel):
    current_password: str = Field(min_length=1, max_length=72)
    new_password: str = Field(min_length=8, max_length=72)


class ResetRequestOut(BaseModel):
    id: int
    doctor_id: int
    name: str
    email: str
    hospital: str
    status: str
    created_at: datetime


class TempPasswordIn(BaseModel):
    password: str = Field(min_length=8, max_length=72)


class DoctorCreate(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    email: EmailStr
    hospital: str = ""
    role: Literal["doctor", "admin"] = "doctor"
    password: str = Field(min_length=8, max_length=72)


class DoctorUpdate(BaseModel):
    is_active: Optional[bool] = None
    role: Optional[Literal["doctor", "admin"]] = None
    password: Optional[str] = Field(default=None, min_length=8, max_length=72)


class PatientInput(BaseModel):
    """The 22 answers. Validated in detail against the feature specification."""
    answers: Dict[str, float]
    consent: bool

    @field_validator("consent")
    @classmethod
    def must_consent(cls, v):
        if not v:
            raise ValueError("Patient consent is required before a prediction")
        return v


class FeedbackIn(BaseModel):
    trust: Optional[int] = Field(default=None, ge=1, le=5)
    usefulness: Optional[int] = Field(default=None, ge=1, le=5)
    factors_agree: Optional[Literal["yes", "partly", "no"]] = None
    diagnosis: Literal["unknown", "cvd", "no_cvd"] = "unknown"
    comment: str = Field(default="", max_length=2000)


class FeedbackOut(FeedbackIn):
    id: int
    prediction_id: int
    updated_at: Optional[datetime] = None

    model_config = {"from_attributes": True}


class PredictionOut(BaseModel):
    id: int
    doctor_id: int
    inputs: Dict[str, Any]
    risk: float
    band: str
    threshold: float
    uncertainty: Dict[str, Any]
    attention: Dict[str, Any]
    action: str
    model_version: str
    explanation_status: str
    explanation: Optional[Dict[str, Any]] = None
    counterfactual_status: str
    counterfactuals: Optional[Dict[str, Any]] = None
    created_at: datetime
    feedback: Optional[FeedbackOut] = None

    model_config = {"from_attributes": True}


class PredictionSummary(BaseModel):
    id: int
    risk: float
    band: str
    confidence: str
    created_at: datetime
    doctor_name: str
    has_feedback: bool
    diagnosis: str


class DeleteIn(BaseModel):
    ids: List[int] = Field(min_length=1, max_length=200)


class PatientText(BaseModel):
    lang: str
    text: str
    draft_translation: bool


class Page(BaseModel):
    items: List[PredictionSummary]
    total: int
