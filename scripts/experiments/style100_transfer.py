"""Does 100STYLE help the stage-one pose inbetweener on our own recordings?

Endpoints condition only (no plan): the recordings are not labelled yet. Test people
(P3_blue, P3_red) never appear in any training data. 100STYLE is split by style (last 10
styles held out). Joint error in torso lengths, mean over inner frames and the nine upper joints
(nose, ears, shoulders, wrists, hips): most clips are framed above the knee.

python style100_transfer.py STYLE.npz REAL.npz OUT.json
"""

import json
import sys
import time

import numpy as np
import torch

from language_guided_drawing_inbetweening.models.pose_inbetween import NUM_REGIONS, PoseInbetweener

torch.set_num_threads(16)
TEST = {"P3_blue", "P3_red"}


def fit(model, X, epochs, lr, seed=0, batch=256, vw=1.0, max_steps=None):
    g = torch.Generator().manual_seed(seed)
    X = torch.from_numpy(X.reshape(len(X), 16, -1))
    steps = epochs * ((len(X) + batch - 1) // batch)
    if max_steps:
        steps = min(steps, max_steps)
    opt = torch.optim.AdamW(model.parameters(), lr=lr, weight_decay=1e-4)
    sch = torch.optim.lr_scheduler.OneCycleLR(opt, lr, total_steps=steps)
    zero = torch.zeros(batch, 16, NUM_REGIONS)
    model.train()
    k = 0
    while k < steps:
        for idx in torch.randperm(len(X), generator=g).split(batch):
            if k >= steps:
                break
            y = X[idx]
            out = model(y[:, 0], y[:, -1], zero[: len(idx)])
            v = (out[:, 1:] - out[:, :-1]) - (y[:, 1:] - y[:, :-1])
            loss = ((out - y) ** 2).mean() + vw * (v**2).mean()
            opt.zero_grad()
            loss.backward()
            opt.step()
            sch.step()
            k += 1
    return model.eval()


@torch.no_grad()
def err(model, X):
    Y = torch.from_numpy(X.reshape(len(X), 16, -1))
    if model is None:
        t = torch.linspace(0, 1, 16).view(1, -1, 1)
        out = Y[:, :1] + t * (Y[:, -1:] - Y[:, :1])
    else:
        out = torch.cat(
            [model(y[:, 0], y[:, -1], torch.zeros(len(y), 16, NUM_REGIONS)) for y in Y.split(1024)]
        )
    d = (out - Y).view(len(X), 16, -1, 2).norm(dim=-1)[:, 1:-1]
    return round(float(d.mean()), 4)


def upper(P):
    """Stage format: drop ankles if present, hip midpoint of the first frame at the origin."""
    P = P[:, :, :9]
    return (P - ((P[:, :1, 7] + P[:, :1, 8]) / 2)[:, :, None]).astype(np.float32)


def main(style_npz, real_npz, out):
    S = np.load(style_npz)
    R = np.load(real_npz)
    sp, styles = S["poses"], S["style"]
    keep = (
        np.abs(sp).max(axis=(1, 2, 3)) <= 8
    )  # a fixed camera keeps the performer within ~8 torso lengths
    sp = upper(sp)
    rp, who = upper(R["poses"]), R["person"]
    names = sorted(set(styles))
    held = set(names[-10:])
    s_tr = sp[keep & ~np.isin(styles, list(held))]
    s_te = sp[keep & np.isin(styles, list(held))]
    r_te = rp[np.isin(who, list(TEST))]
    r_tr = rp[~np.isin(who, list(TEST))]
    print(
        f"100STYLE train {len(s_tr)} / held-out styles {len(s_te)}; real train {len(r_tr)} / test people {len(r_te)}",
        flush=True,
    )

    res = {
        "windows": {
            "style_train": len(s_tr),
            "style_heldout": len(s_te),
            "real_train": len(r_tr),
            "real_test": len(r_te),
        },
        "error": {},
    }

    def report(name, m):
        res["error"][name] = {
            "real test people": err(m, r_te),
            "100STYLE held-out styles": err(m, s_te),
        }
        print(
            f"{name:40s} real {res['error'][name]['real test people']:.4f}   100STYLE {res['error'][name]['100STYLE held-out styles']:.4f}",
            flush=True,
        )

    report("linear (no learning)", None)
    t = time.time()
    torch.manual_seed(0)
    pre = fit(PoseInbetweener(), s_tr, epochs=int(sys.argv[4]) if len(sys.argv) > 4 else 6, lr=2e-3)
    print(f"  pretrain {time.time() - t:.0f}s", flush=True)
    torch.save(pre.state_dict(), out.replace(".json", "_pretrained.pt"))
    report("100STYLE only", pre)
    torch.manual_seed(0)
    report("real only", fit(PoseInbetweener(), r_tr, epochs=300, lr=2e-3))
    ft = PoseInbetweener()
    ft.load_state_dict(pre.state_dict())
    report("100STYLE, then real fine-tune", fit(ft, r_tr, epochs=100, lr=5e-4))
    ft2 = PoseInbetweener()
    ft2.load_state_dict(pre.state_dict())
    report("100STYLE, then light real fine-tune", fit(ft2, r_tr, epochs=20, lr=2e-4))
    json.dump(res, open(out, "w"), indent=1)


if __name__ == "__main__":
    main(*sys.argv[1:4])
