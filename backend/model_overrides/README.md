Portable preprocessors for trained models whose own `preprocessor.joblib` was pickled with an
older scikit-learn (model v1.0 was trained on Colab with scikit-learn 1.6). The server uses
`model_overrides/<version>/preprocessor.json` only when the model folder has no `preprocessor.json`.
Converted with `cvdxai.preprocess.Preprocessor.from_legacy`; output identical to the original (max diff 0.0).
