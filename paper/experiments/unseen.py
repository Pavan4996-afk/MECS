"""Masked vs unmasked full model on test examples whose entities never occur in training."""
import json, sys
from pathlib import Path
exec(Path(sys.argv[2]).read_text().split("variants = [")[0])  # reuse data, cache, builders from ablation.py
seen = {x.subject.lower() for x in train} | {x.object.lower() for x in train}
both_unseen = [i for i, x in enumerate(test) if x.subject.lower() not in seen and x.object.lower() not in seen]
print("test examples with both entities unseen in training:", len(both_unseen), flush=True)
res = {"n_unseen": len(both_unseen), "n_test": len(test)}
for name, mask in (("masked", True), ("unmasked", False)):
    xtr, xte = build(["word", "char", "dense"], mask)
    clf = _make_svc({"C": 0.5}, seed); clf.fit(xtr, ytr); pred = clf.predict(xte)
    yu = [yte[i] for i in both_unseen]; pu = [pred[i] for i in both_unseen]
    p, r, f, _ = precision_recall_fscore_support(yu, pu, labels=sorted(set(yu)), average="macro", zero_division=0)
    _, _, freal, _ = precision_recall_fscore_support(yu, pu, labels=[l for l in sorted(set(yu)) if l in real], average="macro", zero_division=0)
    res[name] = dict(precision=p, recall=r, f1=f, accuracy=accuracy_score(yu, pu), f1_real=freal,
                     labels=sorted(set(yu)), support={l: yu.count(l) for l in sorted(set(yu))})
    print(name, f"P={p:.4f} R={r:.4f} F1={f:.4f} Acc={res[name]['accuracy']:.4f} F1real={freal:.4f}", flush=True)
(Path(sys.argv[1]) / "unseen.json").write_text(json.dumps(res, indent=2)); print("support", res["masked"]["support"])
