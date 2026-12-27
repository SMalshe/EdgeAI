"""Fitting the learned routers. The only module that needs torch.

Losses
  next    cross-entropy on the tool a verified run used next. It estimates what
          demonstrations do, not which tools are necessary.
  multi   masked binary cross-entropy: verified alternatives are positive,
          writes that could only do harm are negative, everything else is
          unknown and contributes nothing. Scores are then independent, so the
          result can be used with top-k or a token budget but never with a
          probability-mass policy.

Early stopping watches the loss on validation FAMILIES. Temperature and the
mass threshold come from the calibration families, which nothing else sees -
except for the pair scorer, which makes both out of its own folds (fit_pair).
"""
import numpy as np

from harness.injection import StateView

from .features import BLOCKS, Featurizer
from .pair import Pair
from .routers import Learned, dense, softmax

DEFAULTS = {"lr": 1e-3, "batch": 64, "epochs": 50, "weight_decay": 1e-4, "patience": 5, "dropout": 0.1,
            "hidden": (128, 64), "balance": 0.5, "seed": 0}
# The plan's 50 epochs were set for the MLP, which stops itself well before.
# Single-layer models and the pair scorer learn slowly enough at this rate to
# run into that ceiling, so theirs is one early stopping can reach first.
LONG = 300


def views_of(records):
    """The StateViews inside a list of records."""
    return [StateView.from_dict(r["view"]) for r in records]


def _net(torch, sizes, dropout):
    """A plain feed-forward network of the given layer sizes."""
    nn, layers = torch.nn, []
    for i, (a, b) in enumerate(zip(sizes, sizes[1:])):
        layers.append(nn.Linear(a, b))
        if i < len(sizes) - 2:
            layers += [nn.ReLU(), nn.Dropout(dropout)]
    return nn.Sequential(*layers)


def _fit(net, loss_of, n_train, cfg, torch):
    """AdamW with early stopping. loss_of(net, indexes or None): None = validation."""
    opt = torch.optim.AdamW(net.parameters(), lr=cfg["lr"], weight_decay=cfg["weight_decay"])
    best, best_state, bad, history = float("inf"), None, 0, []
    order = torch.Generator().manual_seed(cfg["seed"])
    for epoch in range(cfg["epochs"]):
        net.train()
        total = 0.0
        for idx in torch.randperm(n_train, generator=order).split(cfg["batch"]):
            loss = loss_of(net, idx)
            opt.zero_grad()
            loss.backward()
            opt.step()
            total += loss.item() * len(idx)
        net.eval()
        with torch.no_grad():
            val = loss_of(net, None).item()
        history.append([round(total / n_train, 4), round(val, 4)])
        if val < best - 1e-4:
            best, bad = val, 0
            best_state = {k: v.clone() for k, v in net.state_dict().items()}
        else:
            bad += 1
            if bad >= cfg["patience"]:
                break
    net.load_state_dict(best_state)
    layers = [(m.weight.detach().numpy().T.copy(), m.bias.detach().numpy().copy())
              for m in net if isinstance(m, torch.nn.Linear)]
    return layers, {"best_val_loss": round(best, 4), "epochs": len(history), "history": history}


def _class_weights(y, n, power):
    """Rare tools count for more, tempered: 0 = off, 1 = fully balanced."""
    c = np.bincount(y, minlength=n).astype(np.float32)
    w = np.where(c > 0, (c.sum() / np.maximum(c, 1)) ** power, 0)
    return w / (w * c).sum() * c.sum()


def fit(train, val, classes, hidden=(), blocks=BLOCKS, loss="next", text="tfidf", embed_model=None,
        embedder=None, size=1500, **over):
    """A Learned router: hidden=() is logistic regression."""
    import torch
    cfg = {**DEFAULTS, **({} if hidden else {"epochs": LONG}), **over, "hidden": tuple(hidden)}
    torch.manual_seed(cfg["seed"])
    feats = Featurizer(classes, blocks, text, size, embed_model, embedder)
    tv = views_of(train)
    feats.fit(tv, [r["scenario_id"] for r in train])
    X, V = torch.from_numpy(feats.transform(tv)), torch.from_numpy(feats.transform(views_of(val)))
    at = {t: i for i, t in enumerate(classes)}

    if loss == "next":
        y, yv = (np.array([at[r["target_tool"]] for r in rs]) for rs in (train, val))
        w = torch.from_numpy(_class_weights(y, len(classes), cfg["balance"]).astype(np.float32))
        y, yv = torch.from_numpy(y), torch.from_numpy(yv)
        ce = torch.nn.functional.cross_entropy

        def loss_of(net, idx):
            return ce(net(V), yv) if idx is None else ce(net(X[idx]), y[idx], weight=w)
    elif loss == "multi":
        def targets(rs):
            Y, M = np.zeros((len(rs), len(classes)), np.float32), np.zeros((len(rs), len(classes)), np.float32)
            for i, r in enumerate(rs):
                for t in [r["target_tool"], *r["verified_alternatives"]]:
                    Y[i, at[t]] = M[i, at[t]] = 1
                for t in r["negatives"]:
                    M[i, at[t]] = 1
            return torch.from_numpy(Y), torch.from_numpy(M)
        (Y, M), (Yv, Mv) = targets(train), targets(val)
        bce = torch.nn.functional.binary_cross_entropy_with_logits

        def loss_of(net, idx):
            x, t, m = (V, Yv, Mv) if idx is None else (X[idx], Y[idx], M[idx])
            return (bce(net(x), t, reduction="none") * m).sum() / m.sum()
    else:
        raise ValueError(f"unknown loss {loss!r}")

    net = _net(torch, [X.shape[1], *hidden, len(classes)], cfg["dropout"])
    layers, log = _fit(net, loss_of, len(train), cfg, torch)
    router = Learned(feats, layers, multilabel=loss == "multi")
    return router, {**log, "config": {**cfg, "loss": loss, "text": text, "blocks": list(feats.blocks)},
                    "inputs": int(X.shape[1]), "parameters": router.parameters()}


def fit_pair(records, names, hidden=(32,), distractors=(), folds=5, **over):
    """The pair scorer: (router, log, left_out).

    One member per fold of FAMILIES, each stopped early on the fold it did not
    train on. left_out is (records, log-probabilities) for those folds: every
    record scored by the one member that never saw its family. It is what the
    router should be calibrated on, because it is how unsure it ought to be
    about work it does not know, measured over every training family instead of
    a handful set aside.

    `distractors` are extra registered tools mixed into the candidates, so it
    learns to rank against tools that are never right."""
    import random

    import torch
    cfg = {**DEFAULTS, "epochs": LONG, **over, "hidden": tuple(hidden)}
    pool, fams = list(names) + list(distractors), sorted({r["family"] for r in records})
    if len(fams) < folds:
        raise ValueError(f"{len(fams)} families cannot be split into {folds} folds")
    random.Random(cfg["seed"] + 1).shuffle(fams)
    fold_of = {f: i % folds for i, f in enumerate(fams)}
    fold = np.array([fold_of[r["family"]] for r in records])
    router = Pair()
    X = torch.from_numpy(np.stack([router.matrix(v, pool) for v in views_of(records)]))
    y = torch.tensor([pool.index(r["target_tool"]) for r in records])
    ce, S, logs = torch.nn.functional.cross_entropy, np.zeros((len(records), len(names))), []
    for k in range(folds):
        a, b = (torch.from_numpy(np.where(m)[0]) for m in (fold != k, fold == k))
        A, ya, B, yb = X[a], y[a], X[b], y[b]
        torch.manual_seed(cfg["seed"] + k)
        net = _net(torch, [X.shape[-1], *hidden, 1], cfg["dropout"])
        layers, log = _fit(net, lambda n, i: ce(n(B)[..., 0], yb) if i is None else ce(n(A[i])[..., 0], ya[i]),
                           len(a), dict(cfg, seed=cfg["seed"] + k), torch)
        router.members.append(layers)
        logs.append(log)
        z = dense(layers, B[:, :len(names)].numpy())[..., 0]
        S[b.numpy()] = np.log(np.maximum(softmax(z), 1e-30))
    return router, {"config": {**cfg, "loss": "pair", "folds": folds}, "inputs": int(X.shape[-1]),
                    "parameters": router.parameters(), "epochs": max(x["epochs"] for x in logs),
                    "best_val_loss": round(float(np.mean([x["best_val_loss"] for x in logs])), 4),
                    "history": [x["history"] for x in logs]}, (records, S)
