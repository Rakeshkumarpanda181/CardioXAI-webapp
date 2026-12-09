"""The 22 low-cost BRFSS indicators used by the CVD model.

Every feature is stored with clean integer codes (or floats for BMI and days).
The same specification drives training, the API's input validation, the web
form and the counterfactual constraints, so there is one source of truth.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

import numpy as np
import pandas as pd

YES_NO = [(0, "No"), (1, "Yes")]


@dataclass(frozen=True)
class Feature:
    name: str
    label: str
    group: str
    kind: str  # "binary" | "categorical" | "ordinal" | "continuous"
    options: Tuple[Tuple[int, str], ...] = ()
    min: Optional[float] = None
    max: Optional[float] = None
    step: Optional[float] = None
    unit: str = ""
    # Counterfactual settings: None = fixed; "down" = only lower values are
    # healthier; "up" = only higher values are healthier.
    healthy_direction: Optional[str] = None
    cf_set: Optional[str] = None  # "lifestyle" | "extended" | None
    cf_floor: Optional[float] = None  # e.g. BMI never below 18.5
    cf_allowed: Optional[Dict[int, Tuple[int, ...]]] = None  # explicit moves
    brfss: Tuple[str, ...] = field(default_factory=tuple)  # candidate BRFSS columns

    @property
    def is_numeric_input(self) -> bool:
        return self.kind == "continuous"

    @property
    def scaled(self) -> bool:
        """True for the 7 ordinal/continuous features (quantile-transformed)."""
        return self.kind in ("ordinal", "continuous")

    def option_label(self, value) -> str:
        if self.kind == "continuous":
            return f"{float(value):g}{(' ' + self.unit) if self.unit else ''}"
        for code, label in self.options:
            if int(value) == code:
                return label
        return str(value)

    def to_schema(self) -> dict:
        return {
            "name": self.name,
            "label": self.label,
            "group": self.group,
            "kind": self.kind,
            "options": [{"value": c, "label": l} for c, l in self.options],
            "min": self.min,
            "max": self.max,
            "step": self.step,
            "unit": self.unit,
            "modifiable": self.cf_set is not None,
        }


AGE_GROUPS = (
    (1, "18–24"), (2, "25–29"), (3, "30–34"), (4, "35–39"), (5, "40–44"),
    (6, "45–49"), (7, "50–54"), (8, "55–59"), (9, "60–64"), (10, "65–69"),
    (11, "70–74"), (12, "75–79"), (13, "80 or older"),
)

FEATURES: List[Feature] = [
    # Chronic conditions (fixed in counterfactuals)
    Feature("stroke", "Ever told had a stroke", "Chronic conditions", "binary", tuple(YES_NO), brfss=("CVDSTRK3",)),
    Feature("diabetes", "Diabetes", "Chronic conditions", "categorical",
            ((0, "No"), (1, "Prediabetes / borderline"), (2, "Yes")), brfss=("DIABETE4", "DIABETE3")),
    Feature("kidney", "Kidney disease", "Chronic conditions", "binary", tuple(YES_NO), brfss=("CHCKDNY2", "CHCKDNY1")),
    Feature("copd", "COPD, emphysema or chronic bronchitis", "Chronic conditions", "binary", tuple(YES_NO), brfss=("CHCCOPD3", "CHCCOPD2")),
    Feature("depression", "Depressive disorder", "Chronic conditions", "binary", tuple(YES_NO), brfss=("ADDEPEV3", "ADDEPEV2")),
    Feature("arthritis", "Arthritis", "Chronic conditions", "binary", tuple(YES_NO), brfss=("HAVARTH4", "HAVARTH5", "HAVARTH3")),
    Feature("asthma", "Asthma (ever)", "Chronic conditions", "binary", tuple(YES_NO), brfss=("ASTHMA3",)),
    # Lifestyle
    Feature("bmi", "Body-mass index", "Lifestyle", "continuous", min=12.0, max=70.0, step=0.1, unit="kg/m²",
            healthy_direction="down", cf_set="lifestyle", cf_floor=18.5, brfss=("_BMI5",)),
    Feature("smoking", "Smoking status", "Lifestyle", "categorical",
            ((0, "Never smoked"), (1, "Former smoker"), (2, "Smokes some days"), (3, "Smokes every day")),
            cf_set="lifestyle", cf_allowed={3: (3, 2, 1), 2: (2, 1), 1: (1,), 0: (0,)}, brfss=("_SMOKER3",)),
    Feature("heavy_alcohol", "Heavy alcohol use", "Lifestyle", "binary", tuple(YES_NO),
            healthy_direction="down", cf_set="lifestyle", brfss=("_RFDRHV9", "_RFDRHV8", "_RFDRHV7")),
    Feature("physical_activity", "Any physical activity, past 30 days", "Lifestyle", "binary", tuple(YES_NO),
            healthy_direction="up", cf_set="lifestyle", brfss=("_TOTINDA",)),
    # Health status
    Feature("general_health", "Self-rated general health", "Health status", "ordinal",
            ((1, "Excellent"), (2, "Very good"), (3, "Good"), (4, "Fair"), (5, "Poor")),
            healthy_direction="down", cf_set="extended", brfss=("GENHLTH",)),
    Feature("physical_health_days", "Days of poor physical health, past 30", "Health status", "continuous",
            min=0, max=30, step=1, unit="days", healthy_direction="down", cf_set="extended", cf_floor=0, brfss=("PHYSHLTH",)),
    Feature("mental_health_days", "Days of poor mental health, past 30", "Health status", "continuous",
            min=0, max=30, step=1, unit="days", healthy_direction="down", cf_set="extended", cf_floor=0, brfss=("MENTHLTH",)),
    Feature("difficulty_walking", "Serious difficulty walking or climbing stairs", "Health status", "binary", tuple(YES_NO),
            brfss=("DIFFWALK",)),
    # Access and demographics
    Feature("health_coverage", "Has health-care coverage", "Access and demographics", "binary", tuple(YES_NO),
            healthy_direction="up", cf_set="extended", brfss=("_HLTHPL2", "_HLTHPL1", "_HCVU653")),
    Feature("cost_barrier", "Could not see a doctor because of cost, past year", "Access and demographics", "binary", tuple(YES_NO),
            healthy_direction="down", cf_set="extended", brfss=("MEDCOST1", "MEDCOST")),
    Feature("sex", "Sex", "Access and demographics", "binary", ((0, "Female"), (1, "Male")), brfss=("SEXVAR", "_SEX")),
    Feature("age_group", "Age group", "Access and demographics", "ordinal", AGE_GROUPS, brfss=("_AGEG5YR",)),
    Feature("education", "Education", "Access and demographics", "ordinal",
            ((1, "Did not finish high school"), (2, "High school graduate"), (3, "Some college"), (4, "College graduate")),
            brfss=("_EDUCAG",)),
    Feature("income", "Household income", "Access and demographics", "ordinal",
            ((1, "Lowest"), (2, "Low"), (3, "Lower-middle"), (4, "Middle"), (5, "Upper-middle"), (6, "High"), (7, "Highest")),
            brfss=("_INCOMG1",)),
    Feature("race_ethnicity", "Race / ethnicity", "Access and demographics", "categorical",
            ((1, "White"), (2, "Black"), (3, "Other race"), (4, "Multiracial"), (5, "Hispanic")),
            brfss=("_RACEGR3",)),
]

FEATURE_NAMES: List[str] = [f.name for f in FEATURES]
BY_NAME: Dict[str, Feature] = {f.name: f for f in FEATURES}
SCALED = [f.name for f in FEATURES if f.scaled]          # 7 features
CATEGORICAL = [f.name for f in FEATURES if not f.scaled]  # 15 features
TARGET = "chd_mi"

assert len(FEATURES) == 22 and len(SCALED) == 7 and len(CATEGORICAL) == 15


def validate_record(record: dict) -> dict:
    """Check one patient's answers and return them as clean numbers."""
    clean, errors = {}, []
    for f in FEATURES:
        if f.name not in record or record[f.name] is None:
            errors.append(f"{f.name}: missing")
            continue
        v = record[f.name]
        try:
            v = float(v)
        except (TypeError, ValueError):
            errors.append(f"{f.name}: not a number")
            continue
        if f.kind == "continuous":
            if not (f.min <= v <= f.max):
                errors.append(f"{f.name}: must be between {f.min:g} and {f.max:g}")
            clean[f.name] = v
        else:
            codes = {c for c, _ in f.options}
            if int(v) != v or int(v) not in codes:
                errors.append(f"{f.name}: must be one of {sorted(codes)}")
            clean[f.name] = int(v)
    if errors:
        raise ValueError("; ".join(errors))
    return clean


def records_to_frame(records: List[dict]) -> pd.DataFrame:
    df = pd.DataFrame(records)[FEATURE_NAMES].astype(float)
    return df


# --------------------------------------------------------------------------
# BRFSS 2024 preparation (used by training only)
# --------------------------------------------------------------------------

def _pick(df: pd.DataFrame, candidates: Tuple[str, ...], name: str) -> pd.Series:
    for c in candidates:
        if c in df.columns:
            return df[c]
    raise KeyError(f"None of {candidates} found for feature '{name}'. Check the BRFSS codebook and update features.py.")


def prepare_brfss(raw: pd.DataFrame) -> pd.DataFrame:
    """Map BRFSS calculated/raw variables to the 22 clean features + outcome.

    Rows with refused / don't-know / missing answers are dropped
    (complete-case analysis, as in the paper).
    VERIFY the column names against the BRFSS 2024 codebook before training.
    """
    out = pd.DataFrame(index=raw.index)
    yn = lambda s: s.map({1: 1, 2: 0})  # 1 yes, 2 no; 7/9 -> NaN

    out[TARGET] = _pick(raw, ("_MICHD",), TARGET).map({1: 1, 2: 0})
    out["stroke"] = yn(_pick(raw, BY_NAME["stroke"].brfss, "stroke"))
    out["diabetes"] = _pick(raw, BY_NAME["diabetes"].brfss, "diabetes").map({1: 2, 2: 0, 3: 0, 4: 1})
    out["kidney"] = yn(_pick(raw, BY_NAME["kidney"].brfss, "kidney"))
    out["copd"] = yn(_pick(raw, BY_NAME["copd"].brfss, "copd"))
    out["depression"] = yn(_pick(raw, BY_NAME["depression"].brfss, "depression"))
    out["arthritis"] = yn(_pick(raw, BY_NAME["arthritis"].brfss, "arthritis"))
    out["asthma"] = yn(_pick(raw, BY_NAME["asthma"].brfss, "asthma"))
    bmi = _pick(raw, BY_NAME["bmi"].brfss, "bmi") / 100.0
    out["bmi"] = bmi.where((bmi >= 12) & (bmi <= 70))
    out["smoking"] = _pick(raw, BY_NAME["smoking"].brfss, "smoking").map({1: 3, 2: 2, 3: 1, 4: 0})
    out["heavy_alcohol"] = _pick(raw, BY_NAME["heavy_alcohol"].brfss, "heavy_alcohol").map({1: 0, 2: 1})
    out["physical_activity"] = _pick(raw, BY_NAME["physical_activity"].brfss, "physical_activity").map({1: 1, 2: 0})
    out["general_health"] = _pick(raw, BY_NAME["general_health"].brfss, "general_health").where(lambda s: s.between(1, 5))
    for name in ("physical_health_days", "mental_health_days"):
        s = _pick(raw, BY_NAME[name].brfss, name).replace({88: 0})
        out[name] = s.where(s.between(0, 30))
    out["difficulty_walking"] = yn(_pick(raw, BY_NAME["difficulty_walking"].brfss, "difficulty_walking"))
    out["health_coverage"] = _pick(raw, BY_NAME["health_coverage"].brfss, "health_coverage").map({1: 1, 2: 0})
    out["cost_barrier"] = yn(_pick(raw, BY_NAME["cost_barrier"].brfss, "cost_barrier"))
    out["sex"] = _pick(raw, BY_NAME["sex"].brfss, "sex").map({1: 1, 2: 0})
    out["age_group"] = _pick(raw, BY_NAME["age_group"].brfss, "age_group").where(lambda s: s.between(1, 13))
    out["education"] = _pick(raw, BY_NAME["education"].brfss, "education").where(lambda s: s.between(1, 4))
    out["income"] = _pick(raw, BY_NAME["income"].brfss, "income").where(lambda s: s.between(1, 7))
    out["race_ethnicity"] = _pick(raw, BY_NAME["race_ethnicity"].brfss, "race_ethnicity").where(lambda s: s.between(1, 5))

    out = out.dropna().astype(float)
    out[TARGET] = out[TARGET].astype(int)
    return out


def synthetic_brfss(n: int, seed: int = 0) -> pd.DataFrame:
    """Synthetic BRFSS-like data for local testing ONLY (never for results)."""
    rng = np.random.default_rng(seed)
    age = rng.integers(1, 14, n)
    sex = rng.integers(0, 2, n)
    gh = np.clip(np.round(rng.normal(2.4 + 0.09 * age, 1.0)), 1, 5)
    d = pd.DataFrame({
        "stroke": rng.binomial(1, 0.02 + 0.006 * age),
        "diabetes": rng.choice([0, 1, 2], n, p=[0.8, 0.05, 0.15]),
        "kidney": rng.binomial(1, 0.04, n),
        "copd": rng.binomial(1, 0.07, n),
        "depression": rng.binomial(1, 0.2, n),
        "arthritis": rng.binomial(1, 0.08 + 0.03 * age),
        "asthma": rng.binomial(1, 0.14, n),
        "bmi": np.clip(rng.normal(28.5, 6, n), 14, 65).round(1),
        "smoking": rng.choice([0, 1, 2, 3], n, p=[0.58, 0.27, 0.05, 0.10]),
        "heavy_alcohol": rng.binomial(1, 0.06, n),
        "physical_activity": rng.binomial(1, 0.76, n),
        "general_health": gh,
        "physical_health_days": np.clip(np.round(rng.exponential(2 + gh, n)), 0, 30),
        "mental_health_days": np.clip(np.round(rng.exponential(3, n)), 0, 30),
        "difficulty_walking": rng.binomial(1, np.clip(0.03 + 0.04 * (gh - 1), 0, 1)),
        "health_coverage": rng.binomial(1, 0.92, n),
        "cost_barrier": rng.binomial(1, 0.1, n),
        "sex": sex,
        "age_group": age,
        "education": rng.choice([1, 2, 3, 4], n, p=[0.08, 0.25, 0.27, 0.40]),
        "income": rng.integers(1, 8, n),
        "race_ethnicity": rng.choice([1, 2, 3, 4, 5], n, p=[0.72, 0.08, 0.06, 0.03, 0.11]),
    }).astype(float)
    logit = (-7.0 + 0.24 * d.age_group + 0.45 * d.sex + 0.5 * d.general_health + 0.8 * d.stroke
             + 0.25 * d.diabetes + 0.5 * d.kidney + 0.4 * d.copd + 0.5 * d.difficulty_walking
             + 0.12 * d.smoking + 0.015 * (d.bmi - 27) + 0.15 * d.arthritis)
    d[TARGET] = rng.binomial(1, 1 / (1 + np.exp(-logit)))
    return d
