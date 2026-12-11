import json, sys
from pathlib import Path
exec(Path(sys.argv[2]).read_text().split("variants = [")[0])
syn_keys = {(x.text, x.subject, x.object) for x in generate_synthetic(12000, seed)}
is_syn = [(x.text, x.subject, x.object) in syn_keys for x in test]
xtr, xte = build(["word", "char", "dense"], True)
clf = _make_svc({"C": 0.5}, seed); clf.fit(xtr, ytr); pred = list(clf.predict(xte))
out = {}
for name, keep in (("all", [True]*len(test)), ("public corpora only", [not s for s in is_syn]), ("synthetic only", is_syn)):
    yy = [y for y, k in zip(yte, keep) if k]; pp = [p for p, k in zip(pred, keep) if k]
    labs = sorted(set(yy))
    p, r, f, _ = precision_recall_fscore_support(yy, pp, labels=labs, average="macro", zero_division=0)
    pc = precision_recall_fscore_support(yy, pp, labels=labs, zero_division=0)
    out[name] = dict(n=len(yy), precision=p, recall=r, f1=f, accuracy=accuracy_score(yy, pp),
                     per_class={l: dict(p=float(pc[0][i]), r=float(pc[1][i]), f1=float(pc[2][i]), n=int(pc[3][i])) for i, l in enumerate(labs)})
    print(f"{name:22s} n={len(yy):6d} P={p:.4f} R={r:.4f} F1={f:.4f} Acc={out[name]['accuracy']:.4f}")
    for l, v in out[name]["per_class"].items(): print(f"     {l:16s} P={v['p']:.3f} R={v['r']:.3f} F1={v['f1']:.3f} n={v['n']}")
(Path(sys.argv[1]) / "bysource.json").write_text(json.dumps(out, indent=2))
