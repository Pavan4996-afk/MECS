import json, sys, time, tempfile, statistics as st
from pathlib import Path
from mecs.app import _services_on_session
from mecs.infrastructure.db import Base, create_db_engine, make_session_factory
from mecs.samples import CASES, HERE
d = Path(tempfile.mkdtemp()); e = create_db_engine(f"sqlite:///{d/'t.db'}"); Base.metadata.create_all(e)
svc = _services_on_session(make_session_factory(e)(), models_root=Path.home()/".mecs"/"models")
# warm-up: load spaCy, MiniLM and the classifier once (excluded from timings)
w = svc.create_investigation("warm"); ev = svc.import_evidence(w.id, sorted((HERE/"cinder").iterdir())[0])
svc.extract_entities(ev.id); svc.discover_relationships(w.id); svc.conclude_case(w.id)
rows = []
for c in CASES:
    inv = svc.create_investigation(c.name + " t")
    t0 = time.perf_counter(); words = 0
    for p in sorted((HERE / c.folder).iterdir()):
        if p.suffix not in (".txt", ".csv", ".json"): continue
        ev = svc.import_evidence(inv.id, p); words += len(ev.content.split()); svc.extract_entities(ev.id)
    t1 = time.perf_counter(); rels = svc.discover_relationships(inv.id); t2 = time.perf_counter()
    con = svc.conclude_case(inv.id); t3 = time.perf_counter()
    ents = svc.list_entities(inv.id)
    rows.append(dict(case=c.name, words=words, entities=len(ents), relationships=len(rels),
                     ingest_s=t1-t0, discover_s=t2-t1, conclude_s=t3-t2, total_s=t3-t0,
                     suspect=con.prime.name, score=con.prime.score, expected=c.suspect))
    print(f"{c.name:42s} words={words:4d} rels={len(rels):3d} ingest={t1-t0:.2f}s discover={t2-t1:.2f}s conclude={t3-t2:.3f}s", flush=True)
tot = [r["total_s"] for r in rows]
print(f"median total {st.median(tot):.2f}s, max {max(tot):.2f}s, mean words {st.mean(r['words'] for r in rows):.0f}")
(Path(sys.argv[1]) / "timing.json").write_text(json.dumps(rows, indent=2))
