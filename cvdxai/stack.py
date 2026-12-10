"""Base learners, the attention stack and its save/load format.

Base learners (paper, Section III-B/C):
  tabicl  – TabICLv2 foundation model (in-context learning, no gradient training)
  tabm    – TabM, k = 32, 3 x 512, dropout 0.1
  hybrid  – TabM (k = 16, 2 x 256) on [scaled features, TabICLv2 logit]
  xgboost, lightgbm, catboost – gradient-boosted trees with early stopping
The attention meta-learner combines their logits with patient-specific weights.
"""
from __future__ import annotations

import json
import os
import time
from dataclasses import dataclass
from typing import Dict, List, Optional

import joblib
import numpy as np
import pandas as pd
import torch
from sklearn.model_selection import StratifiedKFold, train_test_split

from .features import FEATURE_NAMES
from .nets import AttentionMetaLearner, TabMClassifier
from .preprocess import Preprocessor, raw_matrix

EPS = 1e-6
MODEL_LABELS = {
    "tabicl": "TabICLv2",
    "hybrid": "Hybrid TabICLv2–TabM",
    "tabm": "TabM",
    "xgboost": "XGBoost",
    "lightgbm": "LightGBM",
    "catboost": "CatBoost",
}
DEEP_MODELS = {"tabicl", "hybrid", "tabm"}
ALL_MODELS = ["tabicl", "hybrid", "tabm", "xgboost", "lightgbm", "catboost"]


def logit(p):
    p = np.clip(np.asarray(p, dtype=np.float64), EPS, 1 - EPS)
    return np.log(p / (1 - p))


def sigmoid(z):
    return 1 / (1 + np.exp(-np.asarray(z, dtype=np.float64)))


# --------------------------------------------------------------------------
# Base learners
# --------------------------------------------------------------------------

def _inner_split(y, frac=0.10, seed=0):
    return train_test_split(np.arange(len(y)), test_size=frac, stratify=y, random_state=seed)


def fit_xgboost(Xr, y, seed=0, n_jobs=None):
    from xgboost import XGBClassifier
    tr, va = _inner_split(y, seed=seed)
    m = XGBClassifier(n_estimators=3000, learning_rate=0.03, max_depth=6, subsample=0.8, colsample_bytree=0.8,
                      eval_metric="auc", early_stopping_rounds=200, tree_method="hist", random_state=seed, n_jobs=n_jobs)
    m.fit(Xr[tr], y[tr], eval_set=[(Xr[va], y[va])], verbose=False)
    return m


def fit_lightgbm(Xr, y, seed=0, n_jobs=None):
    import lightgbm as lgb
    tr, va = _inner_split(y, seed=seed)
    m = lgb.LGBMClassifier(n_estimators=3000, learning_rate=0.03, num_leaves=31, subsample=0.8, subsample_freq=1,
                           colsample_bytree=0.8, random_state=seed, verbose=-1, n_jobs=n_jobs)
    import warnings
    warnings.filterwarnings("ignore", category=FutureWarning)
    warnings.filterwarnings("ignore", message=".*eval_set.*")
    m.fit(Xr[tr], y[tr], eval_set=[(Xr[va], y[va])], eval_metric="auc",
          callbacks=[lgb.early_stopping(200, verbose=False)])
    return m


def fit_catboost(Xr, y, seed=0, n_jobs=None):
    from catboost import CatBoostClassifier
    tr, va = _inner_split(y, seed=seed)
    m = CatBoostClassifier(iterations=2000, learning_rate=0.05, depth=6, eval_metric="AUC", random_seed=seed,
                           od_type="Iter", od_wait=200, use_best_model=True, verbose=False,
                           thread_count=n_jobs or -1)
    m.fit(Xr[tr], y[tr], eval_set=(Xr[va], y[va]))
    return m


class TabICLModel:
    """TabICLv2 with its context kept as plain arrays.

    The fitted sklearn object is never pickled: at load time the context is
    re-read on the serving device (CPU on the web server, GPU on Kaggle).
    """

    def __init__(self, X, y, n_estimators=4, seed=0, device=None, kv_cache=False):
        from tabicl import TabICLClassifier
        self.X, self.y = np.asarray(X, np.float32), np.asarray(y, int)
        self.params = dict(n_estimators=int(n_estimators), random_state=int(seed))
        try:
            self.model = TabICLClassifier(**self.params, device=device, kv_cache=kv_cache)
            self.model.fit(self.X, self.y)
            self.kv_cache = kv_cache
        except Exception:  # cache too big for this machine: fall back to plain inference
            if not kv_cache:
                raise
            import logging
            logging.getLogger("cvdxai").exception("TabICLv2 kv_cache=%r failed; using no cache", kv_cache)
            self.model = TabICLClassifier(**self.params, device=device, kv_cache=False)
            self.model.fit(self.X, self.y)
            self.kv_cache = False

    def predict_proba(self, X):
        return self.model.predict_proba(np.asarray(X, np.float32))


def _kv_mode(v: str, need_gb: float = 6.0):
    """TABICL_KV_CACHE: 0/false = off, repr = light cache, kv/1/true = full cache (default).

    "kv" caches the 30k-row context for every ICL layer, so a new patient only
    runs its own row (seconds on CPU) instead of re-reading the whole context
    (minutes). It needs a few GB of RAM; with less free memory we use "repr".
    """
    v = (v or "").strip().lower()
    if v in ("0", "false", "no", "off"):
        return False
    if v == "repr":
        return "repr"
    try:
        from tabicl._model._cgroup_memory import _cgroup_memory_headroom
        free = _cgroup_memory_headroom()
        if free is None:
            import psutil
            free = psutil.virtual_memory().available
        if free / 1e9 < need_gb:
            import logging
            logging.getLogger("cvdxai").warning("only %.1f GB free: TabICLv2 cache 'repr' instead of 'kv'", free / 1e9)
            return "repr"
    except Exception:
        pass
    return True


def fit_tabicl(Xr, y, seed=0, max_context=30_000, n_estimators=4, device=None, kv_cache=False):
    if len(y) > max_context:
        idx, _ = train_test_split(np.arange(len(y)), train_size=max_context, stratify=y, random_state=seed)
        Xr, y = Xr[idx], y[idx]
    return TabICLModel(Xr, y, n_estimators=n_estimators, seed=seed, device=device, kv_cache=kv_cache)


def tabicl_inner_logits(Xr, y, seed=0, n_inner=3, **kw):
    """Leakage-free TabICLv2 logits for training rows: every row is scored by a
    model whose context did not contain it (inner three-fold loop)."""
    out = np.zeros(len(y))
    for tr, va in StratifiedKFold(n_inner, shuffle=True, random_state=seed).split(Xr, y):
        m = fit_tabicl(Xr[tr], y[tr], seed=seed, **kw)
        out[va] = logit(m.predict_proba(Xr[va])[:, 1])
    return out


def fit_tabm(Xs, y, seed=0, device=None, **kw):
    return TabMClassifier(k=32, width=512, n_layers=3, dropout=0.1, seed=seed, device=device, **kw).fit(Xs, y)


def fit_hybrid(Xs, icl_logit, y, seed=0, device=None, **kw):
    Xh = np.column_stack([Xs, icl_logit]).astype(np.float32)
    return TabMClassifier(k=16, width=256, n_layers=2, dropout=0.1, seed=seed, device=device, **kw).fit(Xh, y)


# --------------------------------------------------------------------------
# Deployed framework
# --------------------------------------------------------------------------

@dataclass
class Prediction:
    risk: np.ndarray            # (n,) probability
    alpha: np.ndarray           # (n, M) attention weights
    base: np.ndarray            # (n, M) base-model probabilities
    models: List[str]


class CVDStack:
    """Trained framework ready for inference."""

    def __init__(self, models: List[str], preprocessor: Preprocessor, bases: Dict[str, object],
                 meta: AttentionMetaLearner, threshold: float, calib_scores: np.ndarray, calib_y: np.ndarray,
                 background: pd.DataFrame, manifest: dict):
        self.models = models
        self.pre = preprocessor
        self.bases = bases
        self.meta = meta
        self.threshold = threshold
        self.calib_order = np.argsort(calib_scores)
        self.calib_scores = calib_scores[self.calib_order]
        self.calib_y = calib_y[self.calib_order]
        self.background = background
        self.manifest = manifest

    # -- core -------------------------------------------------------------
    def base_logits(self, X: pd.DataFrame) -> np.ndarray:
        Xr, Xs = raw_matrix(X), self.pre.transform(X)
        cols, icl = [], None
        for name in self.models:
            m = self.bases[name]
            if name == "tabicl":
                icl = logit(m.predict_proba(Xr)[:, 1])
                cols.append(icl)
            elif name == "hybrid":
                if icl is None:
                    icl = logit(self.bases["tabicl"].predict_proba(Xr)[:, 1])
                cols.append(logit(m.predict_proba(np.column_stack([Xs, icl]))[:, 1]))
            elif name == "tabm":
                cols.append(logit(m.predict_proba(Xs)[:, 1]))
            else:
                cols.append(logit(m.predict_proba(Xr)[:, 1]))
        return np.column_stack(cols)

    def predict(self, X: pd.DataFrame) -> Prediction:
        X = X[FEATURE_NAMES].astype(float)
        Z = self.base_logits(X)
        p, alpha = self.meta.predict(self.pre.transform(X), Z)
        return Prediction(risk=p, alpha=alpha, base=sigmoid(Z), models=self.models)

    def predict_proba(self, X) -> np.ndarray:
        """Risk only; accepts a DataFrame or array in FEATURE_NAMES order."""
        if not isinstance(X, pd.DataFrame):
            X = pd.DataFrame(np.asarray(X, dtype=float), columns=FEATURE_NAMES)
        return self.predict(X).risk

    # -- uncertainty -------------------------------------------------------
    def local_calibration(self, p: float, k: int = 400, z: float = 1.645):
        """Observed event rate among the k validation patients whose out-of-fold
        risk was closest to p, with a Wilson 90% interval."""
        n = len(self.calib_scores)
        k = min(k, n)
        i = int(np.searchsorted(self.calib_scores, p))
        lo = max(0, i - k // 2)
        hi = min(n, lo + k)
        lo = max(0, hi - k)
        ys = self.calib_y[lo:hi]
        m, phat = len(ys), float(ys.mean()) if len(ys) else float("nan")
        denom = 1 + z * z / m
        centre = (phat + z * z / (2 * m)) / denom
        half = z * np.sqrt(phat * (1 - phat) / m + z * z / (4 * m * m)) / denom
        return {"observed_rate": phat, "low": max(0.0, centre - half), "high": min(1.0, centre + half), "n": m}

    # -- persistence -------------------------------------------------------
    def save(self, path: str):
        os.makedirs(path, exist_ok=True)
        self.pre.save(os.path.join(path, "preprocessor.json"))
        for name in self.models:
            m = self.bases[name]
            if name in ("tabm", "hybrid"):
                torch.save(m.state(), os.path.join(path, f"{name}.pt"))
            elif name == "xgboost":
                m.save_model(os.path.join(path, "xgboost.json"))
            elif name == "lightgbm":
                m.booster_.save_model(os.path.join(path, "lightgbm.txt"))
            elif name == "catboost":
                m.save_model(os.path.join(path, "catboost.cbm"))
            elif name == "tabicl":
                np.savez_compressed(os.path.join(path, "tabicl_context.npz"), X=m.X, y=m.y)
                with open(os.path.join(path, "tabicl.json"), "w") as f:
                    json.dump(m.params, f)
        torch.save(self.meta.state(), os.path.join(path, "meta.pt"))
        np.savez(os.path.join(path, "calibration.npz"), scores=self.calib_scores, y=self.calib_y)
        self.background.to_csv(os.path.join(path, "background.csv"), index=False)
        manifest = dict(self.manifest, models=self.models, threshold=self.threshold, features=FEATURE_NAMES)
        with open(os.path.join(path, "manifest.json"), "w") as f:
            json.dump(manifest, f, indent=2)

    @classmethod
    def load(cls, path: str, device: str = "cpu", preprocessor_path: Optional[str] = None) -> "CVDStack":
        with open(os.path.join(path, "manifest.json")) as f:
            manifest = json.load(f)
        models = manifest["models"]
        bases = {}
        for name in models:
            if name in ("tabm", "hybrid"):
                bases[name] = TabMClassifier.from_state(torch.load(os.path.join(path, f"{name}.pt"), map_location="cpu"), device)
            elif name == "xgboost":
                from xgboost import XGBClassifier
                m = XGBClassifier()
                m.load_model(os.path.join(path, "xgboost.json"))
                bases[name] = m
            elif name == "lightgbm":
                import lightgbm as lgb
                bases[name] = _LGBMBooster(lgb.Booster(model_file=os.path.join(path, "lightgbm.txt")))
            elif name == "catboost":
                from catboost import CatBoostClassifier
                m = CatBoostClassifier()
                m.load_model(os.path.join(path, "catboost.cbm"))
                bases[name] = m
            elif name == "tabicl":
                ctx = np.load(os.path.join(path, "tabicl_context.npz"))
                with open(os.path.join(path, "tabicl.json")) as f:
                    prm = json.load(f)
                bases[name] = TabICLModel(ctx["X"], ctx["y"], n_estimators=prm["n_estimators"],
                                          seed=prm["random_state"], device=device,
                                          kv_cache=_kv_mode(os.environ.get("TABICL_KV_CACHE", "kv")))
        meta = AttentionMetaLearner.from_state(torch.load(os.path.join(path, "meta.pt"), map_location="cpu"), device)
        cal = np.load(os.path.join(path, "calibration.npz"))
        bg = pd.read_csv(os.path.join(path, "background.csv"))
        pj = preprocessor_path or os.path.join(path, "preprocessor.json")
        pre = Preprocessor.load(pj) if os.path.exists(pj) else joblib.load(os.path.join(path, "preprocessor.joblib"))
        return cls(models, pre, bases, meta,
                   manifest["threshold"], cal["scores"], cal["y"], bg, manifest)


class _LGBMBooster:
    """Gives a loaded LightGBM Booster the predict_proba interface."""

    def __init__(self, booster):
        self.booster = booster

    def predict_proba(self, X):
        p = self.booster.predict(np.asarray(X, dtype=np.float32))
        return np.column_stack([1 - p, p])


def now_iso() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
