"""Train the hybrid TabICLv2–TabM attention stack and export it for the web app.

Run on Kaggle/Colab with a GPU (T4 is enough):

    python training/train.py --data LLCP2024.XPT --out artifacts/v1.0 --device cuda
    python training/train.py --data LLCP2024.XPT --out artifacts/v1.0 --upload-hf <user>/cvd-xai-models

Local smoke test without TabICLv2 (synthetic data, tiny networks, NOT for results):

    python training/train.py --synthetic 6000 --models tabm xgboost lightgbm catboost --fast --out artifacts/demo

Protocol (TRIPOD+AI, as in the paper): stratified 50,000-adult sample, one
40,000/10,000 train/test split, five-fold out-of-fold stacking with all
preprocessing fitted inside folds, a leakage-free inner three-fold loop for the
hybrid's TabICLv2 input, a meta-learner trained only on OOF predictions, and a
single evaluation on the hold-out test set.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time

import numpy as np
import pandas as pd
from sklearn.metrics import (average_precision_score, brier_score_loss, matthews_corrcoef, roc_auc_score,
                             roc_curve)
from sklearn.model_selection import StratifiedKFold, train_test_split

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from cvdxai import __version__  # noqa: E402
from cvdxai.features import FEATURE_NAMES, TARGET, prepare_brfss, synthetic_brfss  # noqa: E402
from cvdxai.nets import AttentionMetaLearner  # noqa: E402
from cvdxai.preprocess import Preprocessor, raw_matrix  # noqa: E402
from cvdxai.stack import (ALL_MODELS, MODEL_LABELS, CVDStack, fit_catboost, fit_hybrid, fit_lightgbm,  # noqa: E402
                          fit_tabicl, fit_tabm, fit_xgboost, logit, now_iso, tabicl_inner_logits)


def log(msg):
    print(f"[{time.strftime('%H:%M:%S')}] {msg}", flush=True)


# --------------------------------------------------------------------------
# metrics
# --------------------------------------------------------------------------

def youden(y, p):
    fpr, tpr, thr = roc_curve(y, p)
    return float(thr[np.argmax(tpr - fpr)])


def calibration_slope_intercept(y, p):
    z = logit(p)
    from sklearn.linear_model import LogisticRegression
    slope = float(LogisticRegression(C=1e6, max_iter=1000).fit(z.reshape(-1, 1), y).coef_[0, 0])
    a = 0.0  # calibration-in-the-large: logit P(y) = a + z (offset model), Newton steps
    for _ in range(50):
        q = 1 / (1 + np.exp(-(a + z)))
        a += (y - q).sum() / max((q * (1 - q)).sum(), 1e-9)
    return slope, float(a)


def evaluate(y, p, thr, n_boot=1000, seed=0):
    yhat = (p >= thr).astype(int)
    tp = int(((yhat == 1) & (y == 1)).sum()); fn = int(((yhat == 0) & (y == 1)).sum())
    tn = int(((yhat == 0) & (y == 0)).sum()); fp = int(((yhat == 1) & (y == 0)).sum())
    rng = np.random.default_rng(seed)
    boots = []
    for _ in range(n_boot):
        i = rng.integers(0, len(y), len(y))
        if y[i].min() != y[i].max():
            boots.append(roc_auc_score(y[i], p[i]))
    slope, intercept = calibration_slope_intercept(y, p)
    return {
        "auroc": float(roc_auc_score(y, p)),
        "auroc_ci": [float(np.percentile(boots, 2.5)), float(np.percentile(boots, 97.5))] if boots else None,
        "auprc": float(average_precision_score(y, p)),
        "recall": tp / max(tp + fn, 1), "specificity": tn / max(tn + fp, 1),
        "mcc": float(matthews_corrcoef(y, yhat)), "brier": float(brier_score_loss(y, p)),
        "calibration_slope": slope, "calibration_intercept": intercept, "threshold": thr,
    }


def subgroup(y, p, thr, mask):
    if mask.sum() < 50 or y[mask].min() == y[mask].max():
        return None
    yy, pp = y[mask], p[mask]
    yhat = pp >= thr
    return {"n": int(mask.sum()), "prevalence": float(yy.mean()), "auroc": float(roc_auc_score(yy, pp)),
            "recall": float((yhat & (yy == 1)).sum() / max((yy == 1).sum(), 1)),
            "mean_predicted": float(pp.mean())}


# --------------------------------------------------------------------------
# base learners in one fold
# --------------------------------------------------------------------------

def fit_bases(models, Xtr, ytr, args, seed):
    pre = Preprocessor(seed).fit(Xtr)
    Xr, Xs = raw_matrix(Xtr), pre.transform(Xtr)
    nn_kw = dict(max_epochs=args.epochs, patience=args.patience, device=args.device)
    if args.fast:
        nn_kw.update(batch_size=512)
    fitted, t0 = {}, time.time()
    icl_kw = dict(max_context=args.context, n_estimators=args.icl_estimators, device=args.device)
    if "tabicl" in models:
        fitted["tabicl"] = fit_tabicl(Xr, ytr, seed=seed, **icl_kw)
    if "hybrid" in models:
        inner = tabicl_inner_logits(Xr, ytr, seed=seed, **icl_kw)
        if args.fast:
            from cvdxai.nets import TabMClassifier
            Xh = np.column_stack([Xs, inner]).astype(np.float32)
            fitted["hybrid"] = TabMClassifier(k=4, width=32, n_layers=1, seed=seed, **nn_kw).fit(Xh, ytr)
        else:
            fitted["hybrid"] = fit_hybrid(Xs, inner, ytr, seed=seed, **nn_kw)
    if "tabm" in models:
        if args.fast:
            from cvdxai.nets import TabMClassifier
            fitted["tabm"] = TabMClassifier(k=8, width=64, n_layers=2, seed=seed, **nn_kw).fit(Xs, ytr)
        else:
            fitted["tabm"] = fit_tabm(Xs, ytr, seed=seed, **nn_kw)
    if "xgboost" in models:
        fitted["xgboost"] = fit_xgboost(Xr, ytr, seed=seed)
    if "lightgbm" in models:
        fitted["lightgbm"] = fit_lightgbm(Xr, ytr, seed=seed)
    if "catboost" in models:
        fitted["catboost"] = fit_catboost(Xr, ytr, seed=seed)
    log(f"    fitted {', '.join(fitted)} in {time.time() - t0:.0f}s")
    return pre, fitted


def stack_from(models, pre, fitted):
    """A thin stack used only to compute base logits for given data."""
    return CVDStack(models, pre, fitted, meta=None, threshold=0.5, calib_scores=np.zeros(1),
                    calib_y=np.zeros(1), background=pd.DataFrame(columns=FEATURE_NAMES), manifest={})


# --------------------------------------------------------------------------
# main
# --------------------------------------------------------------------------

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", help="BRFSS 2024 file (.XPT or .csv) – raw survey file")
    ap.add_argument("--prepared", help="CSV already in the 22-feature format (+ chd_mi)")
    ap.add_argument("--synthetic", type=int, help="use N synthetic rows (smoke test only)")
    ap.add_argument("--sample", type=int, default=50_000)
    ap.add_argument("--test-size", type=int, default=10_000)
    ap.add_argument("--folds", type=int, default=5)
    ap.add_argument("--models", nargs="+", default=ALL_MODELS, choices=ALL_MODELS)
    ap.add_argument("--context", type=int, default=30_000, help="max TabICLv2 context rows")
    ap.add_argument("--icl-estimators", type=int, default=4)
    ap.add_argument("--epochs", type=int, default=60)
    ap.add_argument("--patience", type=int, default=8)
    ap.add_argument("--device", default=None)
    ap.add_argument("--fast", action="store_true", help="tiny networks for smoke tests")
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--n-boot", type=int, default=1000)
    ap.add_argument("--out", required=True)
    ap.add_argument("--upload-hf", help="Hugging Face model repo id, e.g. user/cvd-xai-models (needs HF_TOKEN)")
    args = ap.parse_args()
    models = [m for m in ALL_MODELS if m in args.models]
    if "hybrid" in models and "tabicl" not in models:
        ap.error("the hybrid needs tabicl")

    # 1. data ---------------------------------------------------------------
    if args.synthetic:
        data, source = synthetic_brfss(args.synthetic, args.seed), "synthetic (smoke test only)"
    elif args.prepared:
        data, source = pd.read_csv(args.prepared), f"prepared file {os.path.basename(args.prepared)}"
    elif args.data:
        log(f"reading {args.data}")
        raw = pd.read_sas(args.data, format="xport") if args.data.lower().endswith(".xpt") else pd.read_csv(args.data)
        log(f"  {len(raw):,} records")
        data, source = prepare_brfss(raw), f"BRFSS 2024 ({os.path.basename(args.data)})"
        log(f"  {len(data):,} complete cases, prevalence {data[TARGET].mean():.4f}")
    else:
        ap.error("give --data, --prepared or --synthetic")

    if len(data) > args.sample:
        data, _ = train_test_split(data, train_size=args.sample, stratify=data[TARGET], random_state=args.seed)
    data = data.reset_index(drop=True)
    test_size = min(args.test_size, len(data) // 5)
    train, test = train_test_split(data, test_size=test_size, stratify=data[TARGET], random_state=args.seed)
    Xtr, ytr = train[FEATURE_NAMES].reset_index(drop=True), train[TARGET].to_numpy(int)
    Xte, yte = test[FEATURE_NAMES].reset_index(drop=True), test[TARGET].to_numpy(int)
    log(f"train {len(ytr):,} (cases {ytr.sum():,}) · test {len(yte):,} (cases {yte.sum():,}) · models {models}")

    # 2. out-of-fold base predictions ----------------------------------------
    M = len(models)
    oof = np.zeros((len(ytr), M))
    test_fold = np.zeros((args.folds, len(yte), M))
    folds = StratifiedKFold(args.folds, shuffle=True, random_state=args.seed)
    for k, (tr, va) in enumerate(folds.split(Xtr, ytr)):
        log(f"fold {k + 1}/{args.folds}")
        pre, fitted = fit_bases(models, Xtr.iloc[tr], ytr[tr], args, seed=args.seed + k)
        s = stack_from(models, pre, fitted)
        oof[va] = s.base_logits(Xtr.iloc[va])
        test_fold[k] = s.base_logits(Xte)
        aucs = {m: round(roc_auc_score(ytr[va], oof[va, j]), 4) for j, m in enumerate(models)}
        log(f"    fold AUROC {aucs}")
    test_base = logit(np.mean(1 / (1 + np.exp(-test_fold)), axis=0))  # mean of the five fold models

    # 3. attention meta-learner on OOF only ------------------------------------
    pre_full = Preprocessor(args.seed).fit(Xtr)
    Xs_tr, Xs_te = pre_full.transform(Xtr), pre_full.transform(Xte)
    meta_oof = np.zeros(len(ytr))
    for tr, va in StratifiedKFold(5, shuffle=True, random_state=args.seed + 99).split(Xtr, ytr):
        ml = AttentionMetaLearner(seed=args.seed, device=args.device).fit(Xs_tr[tr], oof[tr], ytr[tr])
        meta_oof[va] = ml.predict(Xs_tr[va], oof[va])[0]
    meta = AttentionMetaLearner(seed=args.seed, device=args.device).fit(Xs_tr, oof, ytr)
    threshold = youden(ytr, meta_oof)
    log(f"meta-learner trained · Youden threshold {threshold:.4f}")

    # 4. hold-out evaluation (used once) -------------------------------------
    p_te, alpha_te = meta.predict(Xs_te, test_base)
    metrics = {"attention_stack": evaluate(yte, p_te, threshold, args.n_boot, args.seed)}
    for j, m in enumerate(models):
        p_m = 1 / (1 + np.exp(-test_base[:, j]))
        metrics[m] = evaluate(yte, p_m, youden(ytr, 1 / (1 + np.exp(-oof[:, j]))), n_boot=0)
    simple = 1 / (1 + np.exp(-test_base)).mean(axis=1)
    metrics["simple_average"] = evaluate(yte, simple, youden(ytr, (1 / (1 + np.exp(-oof))).mean(axis=1)), n_boot=0)
    log(f"TEST attention stack: AUROC {metrics['attention_stack']['auroc']:.4f} "
        f"AUPRC {metrics['attention_stack']['auprc']:.3f} recall {metrics['attention_stack']['recall']:.3f} "
        f"Brier {metrics['attention_stack']['brier']:.4f} slope {metrics['attention_stack']['calibration_slope']:.3f}")

    age = Xte["age_group"].to_numpy()
    fairness = {
        "sex": {"female": subgroup(yte, p_te, threshold, Xte["sex"].to_numpy() == 0),
                "male": subgroup(yte, p_te, threshold, Xte["sex"].to_numpy() == 1)},
        "age": {"18–44": subgroup(yte, p_te, threshold, age <= 5),
                "45–64": subgroup(yte, p_te, threshold, (age >= 6) & (age <= 9)),
                "65+": subgroup(yte, p_te, threshold, age >= 10)},
    }
    attention_mean = {m: float(alpha_te[:, j].mean()) for j, m in enumerate(models)}

    # 5. deployment models on the full training set ---------------------------
    log("refitting base learners on the full training set for deployment")
    _, final_bases = fit_bases(models, Xtr, ytr, args, seed=args.seed)
    bg = Xtr.sample(min(500, len(Xtr)), random_state=args.seed).reset_index(drop=True)
    manifest = {
        "name": "Hybrid TabICLv2–TabM attention stack",
        "version": os.path.basename(os.path.normpath(args.out)),
        "package_version": __version__,
        "created": now_iso(),
        "data_source": source,
        "demo": bool(args.synthetic) or set(models) != set(ALL_MODELS),
        "n_train": int(len(ytr)), "n_test": int(len(yte)),
        "prevalence_train": float(ytr.mean()),
        "model_labels": {m: MODEL_LABELS[m] for m in models},
        "metrics": metrics, "fairness": fairness, "attention_mean": attention_mean,
        "limitations": [
            "Trained on US self-reported survey data (BRFSS 2024); validation in Indian populations is needed.",
            "Blood pressure and cholesterol are not inputs.",
            "Cross-sectional: detects existing coronary heart disease or MI, does not predict future events.",
            "Counterfactuals are not causal; use them as discussion points, not treatment targets.",
        ],
    }
    stack = CVDStack(models, pre_full, final_bases, meta, threshold, meta_oof, ytr.astype(float), bg, manifest)
    stack.save(args.out)
    with open(os.path.join(args.out, "metrics.json"), "w") as f:
        json.dump({"metrics": metrics, "fairness": fairness, "attention_mean": attention_mean}, f, indent=2)
    log(f"saved to {args.out}")

    if args.upload_hf:
        from huggingface_hub import HfApi
        api = HfApi(token=os.environ.get("HF_TOKEN"))
        api.create_repo(args.upload_hf, repo_type="model", private=True, exist_ok=True)
        api.upload_folder(folder_path=args.out, repo_id=args.upload_hf, repo_type="model",
                          path_in_repo=manifest["version"])
        log(f"uploaded to https://huggingface.co/{args.upload_hf}/tree/main/{manifest['version']}")


if __name__ == "__main__":
    main()
