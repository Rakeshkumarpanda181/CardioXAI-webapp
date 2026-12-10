"""Patient-level explanations.

* SHAP (KernelExplainer) on the full stack's log-odds, in the 22 original features.
* LIME on the same prediction function.
* Explanation reliability score = how far SHAP and LIME agree on the top-5 factors.
* Attention summary = model-level explanation (which base learner was trusted).
* Patient text in English, Telugu and Odia (draft templates: have them checked).
"""
from __future__ import annotations

import warnings
from typing import Callable, Dict, List, Optional

import numpy as np
import pandas as pd

from .features import BY_NAME, FEATURE_NAMES, FEATURES
from .stack import DEEP_MODELS, MODEL_LABELS, logit

CONTINUOUS_IDX = [i for i, f in enumerate(FEATURES) if f.kind == "continuous"]
CATEGORICAL_IDX = [i for i, f in enumerate(FEATURES) if f.kind != "continuous"]


def risk_band(p: float, threshold: float) -> str:
    if p >= 0.20:
        return "high"
    if p >= threshold:
        return "moderate"
    return "low"


def shap_values(predict: Callable, x: pd.DataFrame, background: pd.DataFrame,
                nsamples: int = 300, n_background: int = 30, seed: int = 0) -> Dict:
    import shap
    bg = background[FEATURE_NAMES].sample(min(n_background, len(background)), random_state=seed).to_numpy(float)
    f = lambda a: logit(predict(a))
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        expl = shap.KernelExplainer(f, bg)
        phi = expl.shap_values(x[FEATURE_NAMES].to_numpy(float), nsamples=nsamples, silent=True)
    phi = np.asarray(phi).reshape(-1)
    return {"base_value": float(np.asarray(expl.expected_value).reshape(-1)[0]), "values": phi.tolist()}


def lime_weights(predict: Callable, x: pd.DataFrame, background: pd.DataFrame,
                 num_samples: int = 1000, seed: int = 0) -> List[float]:
    from lime.lime_tabular import LimeTabularExplainer
    bg = background[FEATURE_NAMES].to_numpy(float)
    explainer = LimeTabularExplainer(
        bg, feature_names=FEATURE_NAMES, categorical_features=CATEGORICAL_IDX,
        mode="classification", discretize_continuous=True, random_state=seed)
    def fn(a):
        q = predict(a)
        return np.column_stack([1 - q, q])
    exp = explainer.explain_instance(x[FEATURE_NAMES].to_numpy(float)[0], fn,
                                     num_features=len(FEATURE_NAMES), num_samples=num_samples)
    w = np.zeros(len(FEATURE_NAMES))
    for idx, weight in exp.as_map()[1]:
        w[idx] = weight
    return w.tolist()


def reliability(shap_vals: List[float], lime_vals: List[float], k: int = 5) -> Dict:
    s, l = np.abs(shap_vals), np.abs(lime_vals)
    top_s = set(np.argsort(-s)[:k])
    top_l = set(np.argsort(-l)[:k])
    overlap = len(top_s & top_l)
    common = list(top_s & top_l)
    sign_agree = int(sum(np.sign(shap_vals[i]) == np.sign(lime_vals[i]) for i in common))
    from scipy.stats import spearmanr
    rho = float(spearmanr(s, l).statistic) if s.std() > 0 and l.std() > 0 else 0.0
    score = overlap / k
    level = "high" if score >= 0.8 else "moderate" if score >= 0.6 else "low"
    return {"score": score, "level": level, "top_k": k, "overlap": overlap,
            "sign_agreement": sign_agree, "rank_correlation": rho,
            "shap_top": [FEATURE_NAMES[i] for i in np.argsort(-s)[:k]],
            "lime_top": [FEATURE_NAMES[i] for i in np.argsort(-l)[:k]]}


def factor_list(x: pd.DataFrame, shap_vals: List[float], top: int = 8) -> List[Dict]:
    row = x[FEATURE_NAMES].iloc[0]
    order = np.argsort(-np.abs(shap_vals))[:top]
    return [{"feature": FEATURE_NAMES[i], "label": FEATURES[i].label,
             "value": FEATURES[i].option_label(row[FEATURE_NAMES[i]]),
             "contribution": float(shap_vals[i])} for i in order]


def attention_summary(models: List[str], alpha: np.ndarray, base: np.ndarray) -> Dict:
    items = [{"model": m, "label": MODEL_LABELS[m], "weight": float(a), "probability": float(p),
              "deep": m in DEEP_MODELS} for m, a, p in zip(models, alpha, base)]
    items.sort(key=lambda d: -d["weight"])
    spread = float(np.max(base) - np.min(base))
    return {"weights": items, "deep_share": float(sum(i["weight"] for i in items if i["deep"])),
            "model_spread": spread}


# --------------------------------------------------------------------------
# Patient text (EN / TE / OR). Telugu and Odia are DRAFTS: native-speaker review needed.
# --------------------------------------------------------------------------

NAMES = {
    "te": {"stroke": "స్ట్రోక్", "diabetes": "మధుమేహం", "kidney": "మూత్రపిండ వ్యాధి", "copd": "ఊపిరితిత్తుల వ్యాధి (COPD)",
           "depression": "డిప్రెషన్", "arthritis": "కీళ్లనొప్పులు", "asthma": "ఆస్తమా", "bmi": "శరీర బరువు (BMI)",
           "smoking": "ధూమపానం", "heavy_alcohol": "అధిక మద్యపానం", "physical_activity": "శారీరక శ్రమ",
           "general_health": "సాధారణ ఆరోగ్యం", "physical_health_days": "శారీరక అనారోగ్య రోజులు",
           "mental_health_days": "మానసిక అనారోగ్య రోజులు", "difficulty_walking": "నడవడంలో ఇబ్బంది",
           "health_coverage": "ఆరోగ్య బీమా", "cost_barrier": "ఖర్చు వల్ల వైద్యం అందకపోవడం", "sex": "లింగం",
           "age_group": "వయస్సు", "education": "విద్య", "income": "ఆదాయం", "race_ethnicity": "జాతి"},
    "or": {"stroke": "ଷ୍ଟ୍ରୋକ୍", "diabetes": "ମଧୁମେହ", "kidney": "ବୃକକ ରୋଗ", "copd": "ଫୁସଫୁସ ରୋଗ (COPD)",
           "depression": "ଅବସାଦ", "arthritis": "ଗଣ୍ଠିବାତ", "asthma": "ଆଜମା", "bmi": "ଶରୀର ଓଜନ (BMI)",
           "smoking": "ଧୂମପାନ", "heavy_alcohol": "ଅଧିକ ମଦ୍ୟପାନ", "physical_activity": "ଶାରୀରିକ ବ୍ୟାୟାମ",
           "general_health": "ସାଧାରଣ ସ୍ୱାସ୍ଥ୍ୟ", "physical_health_days": "ଶାରୀରିକ ଅସୁସ୍ଥତା ଦିନ",
           "mental_health_days": "ମାନସିକ ଅସୁସ୍ଥତା ଦିନ", "difficulty_walking": "ଚାଲିବାରେ ଅସୁବିଧା",
           "health_coverage": "ସ୍ୱାସ୍ଥ୍ୟ ବୀମା", "cost_barrier": "ଖର୍ଚ୍ଚ ଯୋଗୁଁ ଚିକିତ୍ସା ନ ପାଇବା", "sex": "ଲିଙ୍ଗ",
           "age_group": "ବୟସ", "education": "ଶିକ୍ଷା", "income": "ଆୟ", "race_ethnicity": "ଜାତି"},
}
BANDS = {"en": {"low": "low", "moderate": "moderate", "high": "high"},
         "te": {"low": "తక్కువ", "moderate": "మధ్యస్థ", "high": "అధిక"},
         "or": {"low": "କମ୍", "moderate": "ମଧ୍ୟମ", "high": "ଅଧିକ"}}


def patient_text(lang: str, risk: float, band: str, factors: List[Dict], best_cf: Optional[Dict]) -> str:
    raising = [f["feature"] for f in factors if f["contribution"] > 0][:2] or [factors[0]["feature"]]
    r = f"{risk * 100:.1f}"
    if lang == "te":
        names = ", ".join(NAMES["te"][n] for n in raising)
        s = f"మీ గుండె జబ్బు ప్రమాదం సుమారు {r}% ({BANDS['te'][band]}). దీనిని ఎక్కువగా పెంచుతున్న అంశాలు: {names}. "
        if best_cf:
            ch = ", ".join(NAMES["te"][c["feature"]] for c in best_cf["changes"])
            s += f"{ch} మెరుగుపడితే ప్రమాదం సుమారు {best_cf['risk_after'] * 100:.1f}% కి తగ్గవచ్చు. "
        return s + "ఇది స్క్రీనింగ్ అంచనా మాత్రమే, నిర్ధారణ కాదు. దయచేసి మీ డాక్టర్‌తో మాట్లాడండి."
    if lang == "or":
        names = ", ".join(NAMES["or"][n] for n in raising)
        s = f"ଆପଣଙ୍କ ହୃଦରୋଗ ଆଶଙ୍କା ପ୍ରାୟ {r}% ({BANDS['or'][band]})। ଏହାକୁ ଅଧିକ ବଢ଼ାଉଥିବା କାରଣ: {names}। "
        if best_cf:
            ch = ", ".join(NAMES["or"][c["feature"]] for c in best_cf["changes"])
            s += f"{ch}ରେ ଉନ୍ନତି ହେଲେ ଆଶଙ୍କା ପ୍ରାୟ {best_cf['risk_after'] * 100:.1f}% କୁ କମିପାରେ। "
        return s + "ଏହା କେବଳ ସ୍କ୍ରିନିଂ ଆକଳନ, ରୋଗ ନିର୍ଣ୍ଣୟ ନୁହେଁ। ଦୟାକରି ଡାକ୍ତରଙ୍କ ସହ କଥା ହୁଅନ୍ତୁ।"
    names = " and ".join(BY_NAME[n].label.lower() for n in raising)
    s = f"Your estimated risk of heart disease is about {r}% ({band}). The factors that raise it most are {names}. "
    if best_cf:
        ch = "; ".join(f"{BY_NAME[c['feature']].label.lower()} from {c['from']} to {c['to']}" for c in best_cf["changes"])
        s += f"Changes such as {ch} could lower it to about {best_cf['risk_after'] * 100:.1f}%. "
    return s + "This is a screening estimate, not a diagnosis. Please discuss it with your doctor."
