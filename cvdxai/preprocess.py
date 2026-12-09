"""Preprocessing for the neural models and the meta-learner.

The 7 ordinal/continuous features are quantile-transformed to a normal
distribution and the 15 categorical features are one-hot encoded.
TabICLv2 and the gradient-boosted trees use the coded values directly.
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.preprocessing import OneHotEncoder, QuantileTransformer

from .features import BY_NAME, CATEGORICAL, FEATURE_NAMES, SCALED


class Preprocessor:
    def __init__(self, seed: int = 0):
        cats = [[c for c, _ in BY_NAME[n].options] for n in CATEGORICAL]
        self.ct = ColumnTransformer(
            [
                ("q", QuantileTransformer(output_distribution="normal", n_quantiles=1000,
                                          subsample=1_000_000, random_state=seed), SCALED),
                ("oh", OneHotEncoder(categories=cats, handle_unknown="ignore", sparse_output=False), CATEGORICAL),
            ],
            verbose_feature_names_out=False,
        )

    def fit(self, X: pd.DataFrame) -> "Preprocessor":
        self.ct.fit(X[FEATURE_NAMES])
        return self

    def transform(self, X: pd.DataFrame) -> np.ndarray:
        return self.ct.transform(X[FEATURE_NAMES]).astype(np.float32)

    @property
    def n_out(self) -> int:
        return len(self.ct.get_feature_names_out())


def raw_matrix(X: pd.DataFrame) -> np.ndarray:
    """Coded values in the fixed feature order (for TabICLv2 and the GBDTs)."""
    return X[FEATURE_NAMES].to_numpy(dtype=np.float32)
