"""Neural parts of the framework, in plain PyTorch.

* TabM: a parameter-efficient ensemble of k MLPs built from BatchEnsemble
  layers (shared weight W, per-member adapters r_i, s_i and biases b_i):
      h_i^(l+1) = phi(((h_i^(l) * r_i) W) * s_i + b_i)
  The prediction is the mean of the member probabilities (Eq. 2 of the paper).
* The hybrid TabICLv2–TabM is the same network fed [x_scaled, logit_TabICLv2].
* The attention meta-learner turns [x_scaled, z] into patient-specific
  weights alpha(x) = softmax(MLP([x, z])) and predicts
      p(x) = sigmoid(a * sum_m alpha_m(x) z_m + b)          (Eqs. 4–5)
"""
from __future__ import annotations

import copy
import math
from typing import Optional

import numpy as np
import torch
from sklearn.metrics import roc_auc_score
from torch import nn


def _device(device: Optional[str] = None) -> torch.device:
    if device:
        return torch.device(device)
    return torch.device("cuda" if torch.cuda.is_available() else "cpu")


class BatchEnsembleLinear(nn.Module):
    def __init__(self, d_in: int, d_out: int, k: int):
        super().__init__()
        self.k = k
        self.weight = nn.Parameter(torch.empty(d_in, d_out))
        self.r = nn.Parameter(torch.empty(k, d_in))
        self.s = nn.Parameter(torch.empty(k, d_out))
        self.bias = nn.Parameter(torch.empty(k, d_out))
        nn.init.kaiming_uniform_(self.weight.T, a=math.sqrt(5))
        # random-sign init of adapters, as in BatchEnsemble/TabM
        with torch.no_grad():
            self.r.copy_(torch.where(torch.rand(k, d_in) < 0.5, -1.0, 1.0))
            self.s.copy_(torch.where(torch.rand(k, d_out) < 0.5, -1.0, 1.0))
            bound = 1 / math.sqrt(d_in)
            self.bias.uniform_(-bound, bound)

    def forward(self, x: torch.Tensor) -> torch.Tensor:  # x: (B, k, d_in)
        return ((x * self.r) @ self.weight) * self.s + self.bias


class TabMNet(nn.Module):
    def __init__(self, d_in: int, k: int = 32, width: int = 512, n_layers: int = 3, dropout: float = 0.1):
        super().__init__()
        self.k = k
        layers, d = [], d_in
        for _ in range(n_layers):
            layers += [BatchEnsembleLinear(d, width, k), nn.ReLU(), nn.Dropout(dropout)]
            d = width
        self.body = nn.Sequential(*layers)
        self.head = BatchEnsembleLinear(d, 1, k)

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        """Returns member logits of shape (B, k)."""
        h = x.unsqueeze(1).expand(-1, self.k, -1)
        return self.head(self.body(h)).squeeze(-1)


class AttentionMetaNet(nn.Module):
    def __init__(self, d_x: int, n_models: int, hidden: int = 64):
        super().__init__()
        self.score = nn.Sequential(
            nn.Linear(d_x + n_models, hidden), nn.ReLU(),
            nn.Linear(hidden, hidden), nn.ReLU(),
            nn.Linear(hidden, n_models),
        )
        self.a = nn.Parameter(torch.tensor(1.0))
        self.b = nn.Parameter(torch.tensor(0.0))

    def forward(self, x: torch.Tensor, z: torch.Tensor):
        alpha = torch.softmax(self.score(torch.cat([x, z], dim=1)), dim=1)
        logit = self.a * (alpha * z).sum(dim=1) + self.b
        return logit, alpha


# --------------------------------------------------------------------------
# Training helpers with early stopping on an inner validation split
# --------------------------------------------------------------------------

def _split(n: int, frac: float, seed: int, y: np.ndarray):
    from sklearn.model_selection import train_test_split
    idx = np.arange(n)
    return train_test_split(idx, test_size=frac, stratify=y, random_state=seed)


class TabMClassifier:
    """sklearn-like wrapper around TabMNet."""

    def __init__(self, k=32, width=512, n_layers=3, dropout=0.1, lr=1e-3, weight_decay=1e-4,
                 batch_size=1024, max_epochs=60, patience=8, val_frac=0.10, seed=0, device=None):
        self.cfg = dict(k=k, width=width, n_layers=n_layers, dropout=dropout)
        self.lr, self.wd, self.bs = lr, weight_decay, batch_size
        self.max_epochs, self.patience, self.val_frac, self.seed = max_epochs, patience, val_frac, seed
        self.device = device
        self.net: Optional[TabMNet] = None
        self.d_in: Optional[int] = None

    def fit(self, X: np.ndarray, y: np.ndarray) -> "TabMClassifier":
        torch.manual_seed(self.seed)
        dev = _device(self.device)
        X = np.asarray(X, np.float32)
        y = np.asarray(y, np.float32)
        self.d_in = X.shape[1]
        tr, va = _split(len(y), self.val_frac, self.seed, y)
        net = TabMNet(self.d_in, **self.cfg).to(dev)
        opt = torch.optim.AdamW(net.parameters(), lr=self.lr, weight_decay=self.wd)
        lossf = nn.BCEWithLogitsLoss()
        Xt, yt = torch.from_numpy(X[tr]).to(dev), torch.from_numpy(y[tr]).to(dev)
        Xv = torch.from_numpy(X[va]).to(dev)
        best, best_state, bad = -1.0, None, 0
        g = torch.Generator(device="cpu").manual_seed(self.seed)
        for _ in range(self.max_epochs):
            net.train()
            perm = torch.randperm(len(tr), generator=g)
            for i in range(0, len(tr), self.bs):
                b = perm[i:i + self.bs].to(dev)
                out = net(Xt[b])  # (B, k): each member trained on the same batch
                loss = lossf(out, yt[b].unsqueeze(1).expand_as(out))
                opt.zero_grad()
                loss.backward()
                opt.step()
            pv = self._proba_tensor(net, Xv)
            auc = roc_auc_score(y[va], pv) if len(np.unique(y[va])) > 1 else 0.5
            if auc > best:
                best, best_state, bad = auc, copy.deepcopy(net.state_dict()), 0
            else:
                bad += 1
                if bad >= self.patience:
                    break
        net.load_state_dict(best_state)
        self.net = net.eval()
        self.val_auc_ = best
        return self

    @staticmethod
    @torch.no_grad()
    def _proba_tensor(net, X: torch.Tensor, bs: int = 8192) -> np.ndarray:
        net.eval()
        out = [torch.sigmoid(net(X[i:i + bs])).mean(dim=1) for i in range(0, len(X), bs)]
        return torch.cat(out).cpu().numpy()

    def predict_proba(self, X: np.ndarray) -> np.ndarray:
        dev = next(self.net.parameters()).device
        p = self._proba_tensor(self.net, torch.from_numpy(np.asarray(X, np.float32)).to(dev))
        return np.column_stack([1 - p, p])

    # persistence -----------------------------------------------------------
    def state(self) -> dict:
        return {"cfg": self.cfg, "d_in": self.d_in, "state_dict": {k: v.cpu() for k, v in self.net.state_dict().items()}}

    @classmethod
    def from_state(cls, st: dict, device: str = "cpu") -> "TabMClassifier":
        m = cls(**st["cfg"], device=device)
        m.d_in = st["d_in"]
        m.net = TabMNet(m.d_in, **st["cfg"])
        m.net.load_state_dict(st["state_dict"])
        m.net.to(_device(device)).eval()
        return m


class AttentionMetaLearner:
    def __init__(self, hidden=64, lr=1e-3, weight_decay=1e-4, batch_size=1024, max_epochs=200,
                 patience=15, val_frac=0.15, seed=0, device=None):
        self.hidden, self.lr, self.wd, self.bs = hidden, lr, weight_decay, batch_size
        self.max_epochs, self.patience, self.val_frac, self.seed = max_epochs, patience, val_frac, seed
        self.device = device
        self.net: Optional[AttentionMetaNet] = None

    def fit(self, X: np.ndarray, Z: np.ndarray, y: np.ndarray) -> "AttentionMetaLearner":
        torch.manual_seed(self.seed)
        dev = _device(self.device)
        X, Z, y = (np.asarray(a, np.float32) for a in (X, Z, y))
        tr, va = _split(len(y), self.val_frac, self.seed, y)
        net = AttentionMetaNet(X.shape[1], Z.shape[1], self.hidden).to(dev)
        opt = torch.optim.AdamW(net.parameters(), lr=self.lr, weight_decay=self.wd)
        lossf = nn.BCEWithLogitsLoss()
        T = lambda a, i: torch.from_numpy(a[i]).to(dev)
        Xt, Zt, yt, Xv, Zv, yv = T(X, tr), T(Z, tr), T(y, tr), T(X, va), T(Z, va), T(y, va)
        best, best_state, bad = float("inf"), None, 0
        g = torch.Generator(device="cpu").manual_seed(self.seed)
        for _ in range(self.max_epochs):
            net.train()
            perm = torch.randperm(len(tr), generator=g)
            for i in range(0, len(tr), self.bs):
                b = perm[i:i + self.bs].to(dev)
                logit, _ = net(Xt[b], Zt[b])
                loss = lossf(logit, yt[b])
                opt.zero_grad()
                loss.backward()
                opt.step()
            net.eval()
            with torch.no_grad():
                vl = lossf(net(Xv, Zv)[0], yv).item()
            if vl < best - 1e-5:
                best, best_state, bad = vl, copy.deepcopy(net.state_dict()), 0
            else:
                bad += 1
                if bad >= self.patience:
                    break
        net.load_state_dict(best_state)
        self.net = net.eval()
        return self

    @torch.no_grad()
    def predict(self, X: np.ndarray, Z: np.ndarray):
        dev = next(self.net.parameters()).device
        logit, alpha = self.net(torch.from_numpy(np.asarray(X, np.float32)).to(dev),
                                torch.from_numpy(np.asarray(Z, np.float32)).to(dev))
        return torch.sigmoid(logit).cpu().numpy(), alpha.cpu().numpy()

    def state(self) -> dict:
        n_models = self.net.score[-1].out_features
        d_x = self.net.score[0].in_features - n_models
        return {"hidden": self.hidden, "d_x": d_x, "n_models": n_models,
                "state_dict": {k: v.cpu() for k, v in self.net.state_dict().items()}}

    @classmethod
    def from_state(cls, st: dict, device: str = "cpu") -> "AttentionMetaLearner":
        m = cls(hidden=st["hidden"], device=device)
        m.net = AttentionMetaNet(st["d_x"], st["n_models"], st["hidden"])
        m.net.load_state_dict(st["state_dict"])
        m.net.to(_device(device)).eval()
        return m
