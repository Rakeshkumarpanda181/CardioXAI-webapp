"""Constrained DiCE counterfactuals (paper, Section III-F).

* Only modifiable factors change, and only in the healthy direction
  (BMI down but not below 18.5 kg/m², smoking only towards former, ...).
  Age, sex, race/ethnicity, education, income and diagnosed conditions stay fixed.
* Two sets: "lifestyle" (BMI, smoking, physical activity, heavy alcohol) and
  "extended" (+ general health, poor physical/mental-health days, coverage, cost barrier).
* Targets are tried in order: below the screening threshold, below 20 %,
  and a 25 % relative reduction. The probability is rescaled to
  sigmoid(logit p - logit t) so DiCE's 0.5 boundary falls at the target t.
* DiCE searches with a fast surrogate (configurable), then every candidate is
  re-scored with the full framework and kept only if it really meets the target.
"""
from __future__ import annotations

import warnings
from typing import Callable, Dict, List, Optional

import numpy as np
import pandas as pd

from .features import BY_NAME, FEATURE_NAMES, FEATURES
from .stack import logit, sigmoid

CONTINUOUS = [f.name for f in FEATURES if f.kind == "continuous"]
LIFESTYLE = [f.name for f in FEATURES if f.cf_set == "lifestyle"]
EXTENDED = LIFESTYLE + [f.name for f in FEATURES if f.cf_set == "extended"]
OUTCOME = "_above_target"


class _RescaledModel:
    """predict_proba for DiCE: class 1 = 'risk at or above target t'."""

    def __init__(self, predict: Callable, target: float):
        self.predict = predict
        self.t = target

    def predict_proba(self, df: pd.DataFrame) -> np.ndarray:
        X = df[FEATURE_NAMES].astype(float)
        q = sigmoid(logit(self.predict(X)) - logit(self.t))
        return np.column_stack([1 - q, q])


def permitted(x: pd.Series, names: List[str]) -> Dict[str, list]:
    """Healthy-direction ranges for this patient; features that cannot move are dropped."""
    out = {}
    for n in names:
        f, v = BY_NAME[n], float(x[n])
        if f.kind == "continuous":
            lo = f.cf_floor if f.cf_floor is not None else f.min
            if f.healthy_direction == "down" and v > lo:
                out[n] = [lo, v]
        elif f.cf_allowed is not None:
            allowed = f.cf_allowed.get(int(v), (int(v),))
            if len(allowed) > 1:
                out[n] = [str(a) for a in allowed]
        else:
            codes = [c for c, _ in f.options]
            if f.healthy_direction == "down":
                allowed = [c for c in codes if c <= v]
            elif f.healthy_direction == "up":
                allowed = [c for c in codes if c >= v]
            else:
                allowed = [int(v)]
            if len(allowed) > 1:
                out[n] = [str(a) for a in allowed]
    return out


def _changes(x: pd.Series, cf: pd.Series) -> List[Dict]:
    out = []
    for n in FEATURE_NAMES:
        f = BY_NAME[n]
        a, b = float(x[n]), float(cf[n])
        if f.kind == "continuous":
            b = round(b, 1) if n == "bmi" else float(round(b))
            if (n == "bmi" and abs(a - b) < 0.5) or (n != "bmi" and a == b):
                continue
        elif int(a) == int(b):
            continue
        out.append({"feature": n, "label": f.label, "from": f.option_label(a), "to": f.option_label(b),
                    "from_value": a, "to_value": b})
    return out


def _dice_frame(df: pd.DataFrame) -> pd.DataFrame:
    d = df[FEATURE_NAMES].copy()
    for n in FEATURE_NAMES:
        if n not in CONTINUOUS:
            d[n] = d[n].astype(int).astype(str)
        else:
            d[n] = d[n].astype(float)
    return d


def counterfactuals(x: pd.DataFrame, full_predict: Callable, background: pd.DataFrame, threshold: float,
                    surrogate_predict: Optional[Callable] = None, total_cfs: int = 3,
                    sample_size: int = 1000, seed: int = 0, risk_before: Optional[float] = None) -> Dict:
    """Search with the (fast) surrogate for every set and target first, then re-score
    all candidates with the full framework in ONE batch, so the slow model runs once."""
    import dice_ml

    search_predict = surrogate_predict or full_predict
    row = x[FEATURE_NAMES].iloc[0].astype(float)
    p0 = float(risk_before) if risk_before is not None else float(full_predict(x[FEATURE_NAMES])[0])
    targets = []
    if p0 >= threshold:
        targets.append(("below the screening threshold", threshold))
    if p0 >= 0.20:
        targets.append(("below 20%", 0.20))
    targets.append(("25% relative reduction", p0 * 0.75))

    bg = _dice_frame(background)
    query = _dice_frame(x)
    plan = []  # (set_name, perm, [(target_name, t, candidates)])
    for set_name, names in (("lifestyle", LIFESTYLE), ("extended", EXTENDED)):
        perm = permitted(row, names)
        found = []
        if perm:
            for target_name, t in targets:
                model = _RescaledModel(search_predict, t)
                data_df = bg.copy()
                data_df[OUTCOME] = (model.predict_proba(bg)[:, 1] >= 0.5).astype(int)
                if data_df[OUTCOME].nunique() < 2:  # DiCE needs both classes in the data
                    data_df.loc[data_df.index[0], OUTCOME] = 1 - data_df[OUTCOME].iloc[0]
                d = dice_ml.Data(dataframe=data_df, continuous_features=CONTINUOUS, outcome_name=OUTCOME)
                m = dice_ml.Model(model=model, backend="sklearn")
                exp = dice_ml.Dice(d, m, method="random")
                try:
                    with warnings.catch_warnings():
                        warnings.simplefilter("ignore")
                        res = exp.generate_counterfactuals(
                            query, total_CFs=total_cfs, desired_class=0, features_to_vary=list(perm),
                            permitted_range=perm, sample_size=sample_size, random_seed=seed, verbose=False)
                    cf_df = res.cf_examples_list[0].final_cfs_df
                except Exception:  # DiCE raises when nothing is found
                    cf_df = None
                if cf_df is not None and len(cf_df):
                    found.append((target_name, t, cf_df[FEATURE_NAMES].astype(float).drop_duplicates()))
        plan.append((set_name, perm, found))

    allc = [c for _, _, found in plan for _, _, c in found]
    scores = iter(full_predict(pd.concat(allc, ignore_index=True)) if allc else [])  # one full-stack call
    results = {"risk_before": p0, "threshold": threshold, "sets": []}
    for set_name, perm, found in plan:
        entry = {"set": set_name, "varied": list(perm), "target": None, "counterfactuals": []}
        scored = [(tn, t, c, [next(scores) for _ in range(len(c))]) for tn, t, c in found]
        if not perm:
            entry["note"] = "No factor in this set can change in the healthy direction."
            results["sets"].append(entry)
            continue
        for target_name, t, cands, p_new in scored:
            kept = []
            for (_, cf), p in sorted(zip(cands.iterrows(), p_new), key=lambda z: z[1]):
                ch = _changes(row, cf)
                if ch and p < t:
                    kept.append({"changes": ch, "risk_after": float(p), "relative_reduction": float(1 - p / p0),
                                 "below_threshold": bool(p < threshold)})
            if kept:
                entry["target"] = target_name
                entry["counterfactuals"] = kept[:total_cfs]
                break
        if not entry["counterfactuals"]:
            entry["note"] = "No counterfactual met any target with this set of factors."
        results["sets"].append(entry)
    allcf = [c for s in results["sets"] for c in s["counterfactuals"]]
    results["best"] = min(allcf, key=lambda c: c["risk_after"]) if allcf else None
    return results
