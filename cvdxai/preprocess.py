"""Preprocessing for the neural models and the meta-learner.

The 7 ordinal/continuous features are quantile-transformed to a normal
distribution and the 15 categorical features are one-hot encoded.
TabICLv2 and the gradient-boosted trees use the coded values directly.

The fitted state is saved as plain JSON (quantiles + categories), never as a
pickle, so a model trained on Colab/Kaggle loads with any scikit-learn version.
"""
from __future__ import annotations

import json

import numpy as np
import pandas as pd
from sklearn.preprocessing import OneHotEncoder, QuantileTransformer

from .features import BY_NAME, CATEGORICAL, FEATURE_NAMES, SCALED


def _encoder(categories):
    oh = OneHotEncoder(categories=categories, handle_unknown="ignore", sparse_output=False)
    # fit on a tiny frame holding every category once: the result depends only on `categories`
    width = max(len(c) for c in categories)
    dummy = pd.DataFrame({n: [c[i % len(c)] for i in range(width)] for n, c in zip(CATEGORICAL, categories)})
    return oh.fit(dummy.astype(float))


class Preprocessor:
    def __init__(self, seed: int = 0):
        self.seed = seed
        self.qt = QuantileTransformer(output_distribution="normal", n_quantiles=1000, subsample=1_000_000,
                                      random_state=seed)
        self.oh = None

    def fit(self, X: pd.DataFrame) -> "Preprocessor":
        self.qt.fit(X[SCALED].to_numpy(float))
        self.oh = _encoder([[float(c) for c, _ in BY_NAME[n].options] for n in CATEGORICAL])
        return self

    def transform(self, X: pd.DataFrame) -> np.ndarray:
        if getattr(self, "ct", None) is not None:  # old pickled preprocessors
            return self.ct.transform(X[FEATURE_NAMES]).astype(np.float32)
        q = self.qt.transform(X[SCALED].to_numpy(float))
        o = self.oh.transform(X[CATEGORICAL].astype(float))
        return np.hstack([q, o]).astype(np.float32)

    @property
    def n_out(self) -> int:
        return len(SCALED) + sum(len(c) for c in self.oh.categories_)

    # portable persistence -------------------------------------------------
    def state(self) -> dict:
        return {"scaled": SCALED, "categorical": CATEGORICAL,
                "n_quantiles": int(self.qt.n_quantiles_),
                "quantiles": np.asarray(self.qt.quantiles_).tolist(),
                "references": np.asarray(self.qt.references_).tolist(),
                "categories": [np.asarray(c, float).tolist() for c in self.oh.categories_]}

    def save(self, path: str):
        with open(path, "w") as f:
            json.dump(self.state(), f)

    @classmethod
    def from_state(cls, st: dict) -> "Preprocessor":
        if st["scaled"] != SCALED or st["categorical"] != CATEGORICAL:
            raise ValueError("feature order in the saved preprocessor differs from cvdxai.features")
        p = cls()
        qt = p.qt
        qt.n_quantiles_ = st["n_quantiles"]
        qt.quantiles_ = np.asarray(st["quantiles"], dtype=np.float64)
        qt.references_ = np.asarray(st["references"], dtype=np.float64)
        qt.n_features_in_ = len(SCALED)
        p.oh = _encoder(st["categories"])
        return p

    @classmethod
    def load(cls, path: str) -> "Preprocessor":
        with open(path) as f:
            return cls.from_state(json.load(f))

    @classmethod
    def from_legacy(cls, old) -> "Preprocessor":
        """Convert a pickled ColumnTransformer-based preprocessor (v1.0 artifacts)."""
        q = old.ct.named_transformers_["q"]
        oh = old.ct.named_transformers_["oh"]
        return cls.from_state({"scaled": SCALED, "categorical": CATEGORICAL, "n_quantiles": int(q.n_quantiles_),
                               "quantiles": np.asarray(q.quantiles_).tolist(),
                               "references": np.asarray(q.references_).tolist(),
                               "categories": [np.asarray(c, float).tolist() for c in oh.categories_]})


def raw_matrix(X: pd.DataFrame) -> np.ndarray:
    """Coded values in the fixed feature order (for TabICLv2 and the GBDTs)."""
    return X[FEATURE_NAMES].to_numpy(dtype=np.float32)
