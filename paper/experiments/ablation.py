"""Feature ablation for the MECS relation classifier on the exact published split.
Every variant: CalibratedClassifierCV(LinearSVC(C=0.5, balanced), cv=3), trained on the
55,100-example train split, scored once on the 11,811-example test split."""
import json, sys, time
from pathlib import Path
import numpy as np
import scipy.sparse as sp
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics import precision_recall_fscore_support, accuracy_score, confusion_matrix
from mecs.ml.dataset import generate_synthetic, load_jsonl, split_dataset
from mecs.ml.features import RelationFeaturizer
from mecs.ml.classifier import _make_svc
from mecs.infrastructure.embeddings import SentenceTransformerEmbedder

out = Path(sys.argv[1]); seed = 42
examples = generate_synthetic(12000, seed) + load_jsonl(Path("data/external/real.jsonl"))
train, val, test = split_dataset(examples, seed)
print("sizes", len(examples), len(train), len(val), len(test), flush=True)

cache = out / "emb_cache.npz"
texts = sorted({ex.text for ex in train + test})
if cache.exists():
    z = np.load(cache, allow_pickle=True); idx = {t: i for i, t in enumerate(z["texts"])}; E = z["emb"]
else:
    t0 = time.time(); E = np.asarray(SentenceTransformerEmbedder().encode(texts), dtype=np.float32)
    np.savez(cache, texts=np.array(texts, dtype=object), emb=E); idx = {t: i for i, t in enumerate(texts)}
    print(f"embedded {len(texts)} texts in {time.time()-t0:.0f}s", flush=True)

feat = RelationFeaturizer(embedder=None)  # only for mask/surface helpers
def dense(xs): return sp.csr_matrix(np.hstack([E[[idx[x.text] for x in xs]],
                    np.array([feat._surface(x.text, x.subject, x.object) for x in xs])]))
def corpus(xs, mask): return [feat.mask_entities(x.text, x.subject, x.object) if mask else x.text for x in xs]
def tfidf(kind):
    if kind == "word": return TfidfVectorizer(ngram_range=(1, 2), min_df=3, max_features=60000)
    return TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5), min_df=3, max_features=60000)

def build(blocks, mask=True):
    tr, te = [], []
    for b in blocks:
        if b == "dense": tr.append(dense(train)); te.append(dense(test)); continue
        v = tfidf(b); tr.append(v.fit_transform(corpus(train, mask))); te.append(v.transform(corpus(test, mask)))
    return sp.hstack(tr, format="csr"), sp.hstack(te, format="csr")

ytr = [x.relation for x in train]; yte = [x.relation for x in test]
labels = sorted(set(yte)); real = [l for l in labels if l not in ("contacted", "transacted_with")]
variants = [
    ("Embedding + surface features only", ["dense"], True),
    ("Word TF-IDF only (masked)", ["word"], True),
    ("Word + character TF-IDF (masked)", ["word", "char"], True),
    ("Full model, entities NOT masked", ["word", "char", "dense"], False),
    ("Full model (MECS)", ["word", "char", "dense"], True),
]
results = []
for name, blocks, mask in variants:
    t0 = time.time(); xtr, xte = build(blocks, mask)
    clf = _make_svc({"C": 0.5}, seed); clf.fit(xtr, ytr); pred = clf.predict(xte)
    p, r, f, _ = precision_recall_fscore_support(yte, pred, labels=labels, average="macro", zero_division=0)
    _, _, f_real, _ = precision_recall_fscore_support(yte, pred, labels=real, average="macro", zero_division=0)
    acc = accuracy_score(yte, pred)
    row = dict(name=name, dims=int(xtr.shape[1]), precision=p, recall=r, f1=f, accuracy=acc, f1_real4=f_real,
               seconds=round(time.time()-t0, 1))
    if name.startswith("Full model (MECS)"):
        row["confusion"] = confusion_matrix(yte, pred, labels=labels).tolist(); row["labels"] = labels
    results.append(row)
    print(f"{name:40s} dims={row['dims']:7d} P={p:.4f} R={r:.4f} F1={f:.4f} Acc={acc:.4f} F1real={f_real:.4f} ({row['seconds']}s)", flush=True)
    (out / "ablation.json").write_text(json.dumps(results, indent=2))
majority = max(set(yte), key=yte.count); pm = [majority]*len(yte)
p, r, f, _ = precision_recall_fscore_support(yte, pm, labels=labels, average="macro", zero_division=0)
print(f"MAJORITY({majority}) P={p:.4f} R={r:.4f} F1={f:.4f} Acc={accuracy_score(yte, pm):.4f}", flush=True)
results.append(dict(name="Majority class (no_relation)", precision=p, recall=r, f1=f, accuracy=accuracy_score(yte, pm)))
(out / "ablation.json").write_text(json.dumps(results, indent=2))
print("done", flush=True)
