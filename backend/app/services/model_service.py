"""Loads the trained framework once and runs predictions and explanations."""
from __future__ import annotations

import json
import logging
import os
import sys
import threading
import time
from typing import Dict, Optional

import numpy as np
import pandas as pd

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", ".."))
if ROOT not in sys.path:  # make the shared cvdxai package importable
    sys.path.insert(0, ROOT)

from cvdxai import counterfactual, explain  # noqa: E402
from cvdxai.features import BY_NAME, FEATURE_NAMES, FEATURES, records_to_frame  # noqa: E402
from cvdxai.stack import CVDStack  # noqa: E402

from ..config import get_settings  # noqa: E402

log = logging.getLogger("cardioxai.model")


class ModelService:
    def __init__(self):
        self.stack: Optional[CVDStack] = None
        self.lock = threading.Lock()
        self.error: Optional[str] = None
        self._full_cost: Optional[float] = None  # seconds per row, measured once
        self.timings: Dict[str, float] = {}       # last durations in seconds (diagnostics only)

    # -- loading -----------------------------------------------------------
    def resolve_dir(self) -> str:
        s = get_settings()
        if s.hf_model_repo:
            from huggingface_hub import snapshot_download
            log.info("downloading model %s (%s) from Hugging Face", s.hf_model_repo, s.hf_model_version or "root")
            pattern = [f"{s.hf_model_version}/*"] if s.hf_model_version else None
            local = snapshot_download(repo_id=s.hf_model_repo, repo_type="model", token=s.hf_token or None,
                                      allow_patterns=pattern)
            return os.path.join(local, s.hf_model_version) if s.hf_model_version else local
        path = s.model_dir
        if not os.path.isabs(path):
            path = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", path))
        return path

    @staticmethod
    def override(path: str) -> Optional[str]:
        """A portable preprocessor shipped with the app for models whose own file is
        an old scikit-learn pickle (v1.0 was trained on Colab with scikit-learn 1.6)."""
        if os.path.exists(os.path.join(path, "preprocessor.json")):
            return None
        try:
            with open(os.path.join(path, "manifest.json")) as f:
                version = json.load(f).get("version", "")
        except OSError:
            return None
        cand = os.path.join(os.path.dirname(__file__), "..", "..", "model_overrides", version, "preprocessor.json")
        return os.path.abspath(cand) if os.path.exists(cand) else None

    def load(self):
        try:
            path = self.resolve_dir()
            self.stack = CVDStack.load(path, device=get_settings().device, preprocessor_path=self.override(path))
            q = self.stack.background[FEATURE_NAMES]
            self.p01, self.p99 = q.quantile(0.01), q.quantile(0.99)
            log.info("model loaded from %s: %s", path, self.stack.models)
            self.error = None
        except Exception as e:  # keep the API up and report the problem on /api/health
            log.exception("model failed to load")
            self.error = f"{type(e).__name__}: {e}"

    @property
    def ready(self) -> bool:
        return self.stack is not None

    @property
    def manifest(self) -> dict:
        return self.stack.manifest if self.stack else {}

    def predict_fn(self, X) -> np.ndarray:
        with self.lock:
            return self.stack.predict_proba(X)

    def surrogate_fn(self):
        """Fast search model for DiCE (the result is always re-scored by the full stack)."""
        s = get_settings()
        choice = s.dice_surrogate
        if choice == "full" or (choice == "auto" and "tabicl" not in self.stack.models):
            return None
        name = "catboost" if choice == "auto" else choice  # CatBoost: largest weight after TabICLv2
        base = self.stack.bases.get(name)
        if base is None:
            return None

        def fn(X):
            A = X[FEATURE_NAMES] if isinstance(X, pd.DataFrame) else X  # SHAP/LIME pass arrays in feature order
            return base.predict_proba(np.asarray(A, dtype=np.float32))[:, 1]
        return fn

    # -- prediction ----------------------------------------------------------
    def diagnostics(self) -> Dict:
        tab = self.stack.bases.get("tabicl") if self.stack else None
        return {"tabicl_cache": getattr(tab, "kv_cache", None) if tab else None,
                "full_stack_s_per_row": None if self._full_cost is None else round(self._full_cost, 4),
                "last_seconds": {k: round(v, 1) for k, v in self.timings.items()}}

    def predict(self, record: Dict) -> Dict:
        t0 = time.perf_counter()
        s = get_settings()
        x = records_to_frame([record])
        with self.lock:
            pr = self.stack.predict(x)
        p = float(pr.risk[0])
        thr = float(self.stack.threshold)
        band = explain.risk_band(p, thr)
        att = explain.attention_summary(pr.models, pr.alpha[0], pr.base[0])
        local = self.stack.local_calibration(p, k=s.calibration_neighbours)
        unusual = [BY_NAME[n].label for n in FEATURE_NAMES
                   if BY_NAME[n].kind == "continuous" and not (self.p01[n] <= record[n] <= self.p99[n])]
        spread = att["model_spread"]
        if spread > 0.10 or unusual:
            confidence = "low"
        elif spread > 0.05:
            confidence = "moderate"
        else:
            confidence = "high"
        if band == "high" or confidence == "low":
            action = ("High risk or low model confidence: refer to a cardiologist and arrange clinical tests "
                      "(blood pressure, lipid profile, ECG).")
            refer = True
        elif band == "moderate":
            action = (f"Above the {thr * 100:.1f}% screening threshold: send for clinical tests such as "
                      "blood pressure, lipid profile and ECG.")
            refer = False
        else:
            action = "Below the screening threshold: routine follow-up and general lifestyle advice."
            refer = False
        uncertainty = {
            "confidence": confidence, "refer": refer, "model_spread": spread,
            "observed_rate": local["observed_rate"], "interval_low": local["low"], "interval_high": local["high"],
            "neighbours": local["n"], "unusual_inputs": unusual,
        }
        self.timings["predict"] = time.perf_counter() - t0
        return {"risk": p, "band": band, "threshold": thr, "attention": att, "uncertainty": uncertainty,
                "action": action, "model_version": str(self.manifest.get("version", "unknown"))}

    def chunked_predict_fn(self, X, chunk: int = 512) -> np.ndarray:
        """Full stack in small chunks: the lock is released between chunks, so a doctor's
        new prediction never waits behind a long explanation job."""
        X = X if isinstance(X, pd.DataFrame) else pd.DataFrame(np.asarray(X, dtype=float), columns=FEATURE_NAMES)
        return np.concatenate([self.predict_fn(X.iloc[i:i + chunk]) for i in range(0, len(X), chunk)])

    def measure_full_stack(self) -> float:
        """Seconds per row for the full stack, measured once on background rows."""
        if self._full_cost is None:
            probe = self.stack.background[FEATURE_NAMES].sample(64, replace=True, random_state=0)
            self.predict_fn(probe.iloc[:2])  # warm-up
            t = time.perf_counter()
            self.predict_fn(probe)
            self._full_cost = (time.perf_counter() - t) / len(probe)
            log.info("full stack: %.4f s per row", self._full_cost)
        return self._full_cost

    def full_stack_affordable(self) -> bool:
        s = get_settings()
        tab = self.stack.bases.get("tabicl")
        if tab is not None and getattr(tab, "kv_cache", False) is not True:
            return False  # without the full context cache TabICLv2 is far too slow to probe
        rows = s.shap_nsamples * s.shap_background + s.lime_samples
        return self.measure_full_stack() * rows <= s.explain_budget_s

    def _explainer_fn(self):
        """Which model SHAP/LIME query.

        full: the deployed attention stack itself (most faithful).
        surrogate: the CatBoost base model (fast).
        auto (default): the full stack whenever the whole explanation fits the time
        budget on this server, otherwise the surrogate. The page says which was used.
        """
        s = get_settings()
        sur = self.surrogate_fn()
        if s.explain_model == "full" or sur is None:
            return self.chunked_predict_fn, "full stack"
        if s.explain_model == "surrogate":
            return sur, "surrogate"
        return (self.chunked_predict_fn, "full stack") if self.full_stack_affordable() else (sur, "surrogate")

    def explain(self, record: Dict) -> Dict:
        t0 = time.perf_counter()
        s = get_settings()
        x = records_to_frame([record])
        fn, which = self._explainer_fn()
        self.timings["explain_model_choice"] = time.perf_counter() - t0
        sh = explain.shap_values(fn, x, self.stack.background, nsamples=s.shap_nsamples, n_background=s.shap_background)
        li = explain.lime_weights(fn, x, self.stack.background, num_samples=s.lime_samples)
        self.timings["explanations"] = time.perf_counter() - t0
        return {"explained_model": which, "base_value": sh["base_value"], "shap": dict(zip(FEATURE_NAMES, sh["values"])),
                "lime": dict(zip(FEATURE_NAMES, li)), "factors": explain.factor_list(x, sh["values"]),
                "reliability": explain.reliability(sh["values"], li)}

    def counterfactuals(self, record: Dict, risk_before: Optional[float] = None) -> Dict:
        t0 = time.perf_counter()
        s = get_settings()
        x = records_to_frame([record])
        try:
            return counterfactual.counterfactuals(x, self.predict_fn, self.stack.background, float(self.stack.threshold),
                                              surrogate_predict=self.surrogate_fn(),
                                              sample_size=s.dice_sample_size, risk_before=risk_before)
        finally:
            self.timings["counterfactuals"] = time.perf_counter() - t0

    @staticmethod
    def schema() -> Dict:
        groups: Dict[str, list] = {}
        for f in FEATURES:
            groups.setdefault(f.group, []).append(f.to_schema())
        return {"groups": [{"name": g, "features": fs} for g, fs in groups.items()]}


model_service = ModelService()
