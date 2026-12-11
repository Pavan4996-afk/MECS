# Development History

All 148 commits, oldest first. The project was built in vertical slices:
each feature got a spec, an implementation plan, its own branch, TDD implementation,
code review, and a merge only once the full gate was green. `HANDOFF.md` narrates the
reasoning; this is the precise record.

| # | Commit | Date | Message |
|---|---|---|---|
| 1 | `df6c0f0` | 2026-06-28 | Add MECS design spec and project scaffolding |
| 2 | `e4ad9a3` | 2026-06-28 | Install impeccable design skill; switch UI direction to dark/modern/interactive |
| 3 | `48e545e` | 2026-06-28 | Run impeccable init: add PRODUCT.md and DESIGN.md |
| 4 | `81e42dd` | 2026-06-28 | Add Slice 1 (Foundation) implementation plan |
| 5 | `1f0e36d` | 2026-06-28 | Add session handoff file |
| 6 | `733828b` | 2026-06-28 | feat: scaffold mecs package, toolchain, and venv |
| 7 | `043cabd` | 2026-06-28 | feat: add settings module |
| 8 | `0dc92a2` | 2026-06-28 | feat: add structured logging setup |
| 9 | `c7d6b24` | 2026-06-28 | feat: add database core, app_meta repository, and alembic migration |
| 10 | `87eca53` | 2026-06-28 | feat: add dark theme and main window shell |
| 11 | `9da1e46` | 2026-06-28 | feat: add composition root, entry point, and check script |
| 12 | `d53a66b` | 2026-06-28 | docs: add Slice 1 shell preview and update handoff |
| 13 | `c733c3f` | 2026-06-28 | fix: align PyQt6 stack to coherent 6.11.x; stabilize headless Qt tests |
| 14 | `ea95c09` | 2026-06-28 | docs: record PyQt6 version-coherence watch-out in handoff |
| 15 | `3319fbe` | 2026-06-29 | chore: ignore iCloud conflicted-copy artifacts; record venv-corruption fix in handoff |
| 16 | `ac349b9` | 2026-06-29 | docs: move project out of iCloud to ~/dev; update handoff paths and notes |
| 17 | `f1acc80` | 2026-06-29 | docs: add Slice A plan; add pypdf dependency |
| 18 | `8daec3c` | 2026-06-29 | feat: add Investigation/Evidence domain entities |
| 19 | `da686d8` | 2026-06-29 | feat: add investigation/evidence persistence and migration |
| 20 | `855d80e` | 2026-06-29 | feat: add pluggable evidence importer framework (txt, pdf) |
| 21 | `5f80d36` | 2026-06-29 | feat: add investigation/evidence use-cases |
| 22 | `e0fe777` | 2026-06-29 | feat: add evidence view, wire into shell, composition root services |
| 23 | `22b1363` | 2026-06-29 | Merge Slice A: investigations + evidence import |
| 24 | `7a6de0a` | 2026-06-29 | docs: record Slice A completion in handoff |
| 25 | `0d92119` | 2026-06-29 | docs: add Slice B plan; pin spaCy + en_core_web_sm |
| 26 | `3cfab64` | 2026-06-29 | feat: add Entity domain entity |
| 27 | `ec70bf2` | 2026-06-29 | feat: add entity persistence and migration |
| 28 | `11efef0` | 2026-06-29 | feat: add spaCy entity extractor |
| 29 | `4379a08` | 2026-06-29 | feat: add entity extraction use-cases |
| 30 | `be47534` | 2026-06-29 | feat: add entities view, extraction wiring, services |
| 31 | `8cfb744` | 2026-06-29 | Merge Slice B: spaCy entity extraction |
| 32 | `f7a918c` | 2026-06-29 | docs: record Slice B completion in handoff |
| 33 | `78af87a` | 2026-06-29 | docs: add Slice C plan; add sentence-transformers/networkx/vis-network assets |
| 34 | `bdb0556` | 2026-06-29 | feat: add relationship domain types, ports, and 4 explainable algorithms |
| 35 | `7ba48e7` | 2026-06-29 | feat: add relationship aggregator and engine |
| 36 | `7b34d7e` | 2026-06-29 | feat: add relationship persistence and migration 0004 |
| 37 | `d029b7f` | 2026-06-29 | feat: add sentence-transformer embedder and relationship use-cases |
| 38 | `6957d2e` | 2026-06-29 | feat: add offline vis-network graph html builder |
| 39 | `a0c4bc8` | 2026-06-29 | feat: add knowledge graph view, relationship discovery wiring, services |
| 40 | `2b2bd6a` | 2026-06-29 | Merge Slice C: relationship engine + knowledge graph |
| 41 | `3a1bdb2` | 2026-06-29 | docs: record Slice C completion in handoff |
| 42 | `d46513d` | 2026-06-29 | fix: replace crashing QtWebEngine graph with native Qt QGraphicsView |
| 43 | `5fccfff` | 2026-06-29 | docs: record QtWebEngine crash fix (native Qt graph) in handoff |
| 44 | `be31e69` | 2026-06-29 | docs: add Slice D plan; pin scikit-learn + joblib |
| 45 | `3d3ccb6` | 2026-06-29 | feat: add relation dataset schema, synthetic generator, stratified split |
| 46 | `911a6fb` | 2026-06-29 | feat: add relation featurizer (embedding + trigger + surface) |
| 47 | `16eba90` | 2026-06-29 | feat: add relation classifier (logistic regression) and P/R/F1 evaluation |
| 48 | `4de277a` | 2026-06-29 | feat: add model registry and training pipeline (python -m mecs.ml.train) |
| 49 | `31c2d17` | 2026-06-29 | feat: add ClassifierAlgorithm (5th algorithm), wire trained model into engine |
| 50 | `16dc243` | 2026-06-29 | feat: add ML workspace view (model metrics) and wire into shell |
| 51 | `2cca9eb` | 2026-06-29 | feat: train relation classifier on 12,000 examples; save metrics evidence |
| 52 | `24fe78b` | 2026-06-29 | docs: record Slice D completion in handoff |
| 53 | `a77cbeb` | 2026-06-29 | Merge Slice D: training pipeline + classifier + model registry |
| 54 | `a1af27e` | 2026-06-29 | docs: add Slice E plan (timeline + search) |
| 55 | `db28cf8` | 2026-06-29 | feat: add timeline (date parsing + BuildTimeline use-case) |
| 56 | `270e367` | 2026-06-29 | feat: add timeline view, wire into Timeline tab |
| 57 | `7dc82a2` | 2026-06-29 | feat: add advanced search (repo search + SearchEverything use-case) |
| 58 | `1460b0a` | 2026-06-29 | feat: add search view + top-bar search wired into shell |
| 59 | `6dcad15` | 2026-06-29 | Merge Slice E: timeline + advanced search |
| 60 | `08c5410` | 2026-06-29 | docs: record Slice E completion in handoff |
| 61 | `4da0bfa` | 2026-06-29 | docs: record user decisions (real datasets + F/G order) for next session |
| 62 | `c1f24e8` | 2026-06-29 | feat(ml): mix REAL SemEval-2010 Task 8 + Wiki80 into relation training (F0) |
| 63 | `612cbf2` | 2026-06-29 | Merge F0: real SemEval + Wiki80 datasets mixed into training |
| 64 | `2015bd2` | 2026-06-29 | docs: record F0 (real datasets) completion in handoff |
| 65 | `f3528d8` | 2026-06-29 | feat: Slice F — Reports (Markdown/HTML/CSV/JSON/PDF) |
| 66 | `09dd599` | 2026-06-29 | Merge Slice F: Reports (Markdown/HTML/CSV/JSON/PDF) — completes import→report flow |
| 67 | `c081533` | 2026-06-29 | docs: record Slice F (Reports) completion in handoff |
| 68 | `87b64d1` | 2026-06-30 | docs: add Slice G plan (remaining modules, sub-sliced) |
| 69 | `877a88d` | 2026-06-30 | feat(import): add CSV, JSON, DOCX evidence importers (Slice G1) |
| 70 | `1f975f6` | 2026-06-30 | Merge Slice G1: CSV/JSON/DOCX evidence importers |
| 71 | `d51c330` | 2026-06-30 | feat(ui): add Settings tab (Slice G2) |
| 72 | `78ebc3a` | 2026-06-30 | Merge Slice G2: Settings tab |
| 73 | `497ea87` | 2026-06-30 | feat: Backup & Recovery — export/restore investigations (Slice G3) |
| 74 | `2fff6de` | 2026-06-30 | Merge Slice G3: Backup & Recovery (export/restore investigations) |
| 75 | `ee2028a` | 2026-06-30 | feat(ui): ML-workspace "Train model" button — threaded training (Slice G4) |
| 76 | `2acb0d3` | 2026-06-30 | Merge Slice G4: ML-workspace Train button (threaded) |
| 77 | `dbc5fb4` | 2026-06-30 | feat(import): OCR for images + scanned PDFs (Slice G5) |
| 78 | `44010a4` | 2026-06-30 | Merge Slice G5: OCR for images + scanned PDFs |
| 79 | `91f529e` | 2026-06-30 | docs: record Slice G completion — full roadmap done (96 tests) |
| 80 | `9f90b36` | 2026-06-30 | refactor(ml): RuleAlgorithm precision pass — directional, trigger-between |
| 81 | `f4bca0b` | 2026-06-30 | Merge: RuleAlgorithm precision pass (directional, trigger-between) |
| 82 | `6ac59c4` | 2026-06-30 | feat: audit logging for chain-of-custody (spec) |
| 83 | `311ad6d` | 2026-06-30 | Merge: audit logging (chain-of-custody) |
| 84 | `bbae1e4` | 2026-06-30 | docs: record RuleAlgorithm precision pass + audit logging (102 tests) |
| 85 | `c170dda` | 2026-06-30 | feat: model selection — choose the active classifier version (Settings) |
| 86 | `c7ccd42` | 2026-06-30 | Merge: model selection (active classifier version) |
| 87 | `0c0eca6` | 2026-06-30 | docs: record model selection — entire brief complete (107 tests) |
| 88 | `17fc19a` | 2026-07-02 | design: investigation-console refresh — full component vocabulary (impeccable) |
| 89 | `a3c2a92` | 2026-07-02 | Merge: investigation-console design refresh |
| 90 | `729f854` | 2026-07-02 | docs: record design-console refresh in handoff |
| 91 | `3af5478` | 2026-07-03 | design: professional pass v2 — global case context, working workflows (impeccable) |
| 92 | `ece878c` | 2026-07-03 | Merge: design v2 — global case context + professional pass |
| 93 | `d515d25` | 2026-07-04 | fix(graph): normalize layout + clamp zoom so the knowledge graph is legible |
| 94 | `34490f7` | 2026-07-04 | fix(engine): exclude dates as actors + enforce object-type consistency |
| 95 | `b45d9ba` | 2026-07-04 | fix(reports): theme the markdown-preview tables to the dark console |
| 96 | `ae5c98a` | 2026-07-04 | Merge: fix graph legibility + engine correctness + report preview |
| 97 | `397d1af` | 2026-07-04 | docs: record graph + engine correctness fixes in handoff |
| 98 | `7697f54` | 2026-07-04 | fix(graph): drag nodes individually, pan only on empty canvas |
| 99 | `33ba121` | 2026-07-04 | feat: remove evidence and delete cases |
| 100 | `3695ff6` | 2026-07-04 | feat(motion): fix graph zoom direction + add fluid UI animations |
| 101 | `a3ed299` | 2026-07-04 | Merge: delete evidence/cases + zoom fix + UI motion |
| 102 | `613ccaa` | 2026-07-04 | design: re-skin to "Obsidian Monolith" (Technical Brutalism) per uploaded ref |
| 103 | `2da7db9` | 2026-07-04 | docs: comprehensive handoff — through Obsidian Monolith redesign |
| 104 | `2eaef60` | 2026-07-05 | docs: spec for fluid force-directed graph (Obsidian-style) |
| 105 | `cb40d17` | 2026-07-05 | docs: implementation plan for fluid force-directed graph |
| 106 | `c6c5433` | 2026-07-05 | feat(graph): pure-numpy ForceSimulation core |
| 107 | `79e0458` | 2026-07-05 | feat(graph): pin/unpin/reheat/run_until_settled on ForceSimulation |
| 108 | `ac3193e` | 2026-07-05 | feat(graph): sim-driven canvas with batched edge layer + frame timer |
| 109 | `f119c5b` | 2026-07-05 | feat(graph): show orphan entities as nodes |
| 110 | `88dc185` | 2026-07-05 | feat(graph): hover focus — enlarge, highlight neighbors, dim rest |
| 111 | `6537407` | 2026-07-05 | feat(graph): drag a node to flow the web (pin + reheat) |
| 112 | `2d5fb4a` | 2026-07-05 | docs: handoff addendum for fluid graph |
| 113 | `6add436` | 2026-07-05 | Merge slice-graph-fluid: Obsidian-style fluid knowledge graph |
| 114 | `73d4c34` | 2026-07-05 | fix(graph): incident-only highlights, clickable edges, centered layout |
| 115 | `2b5613f` | 2026-07-05 | docs: handoff note for graph polish |
| 116 | `8470b57` | 2026-07-05 | Merge slice-graph-polish: highlight scope, clickable edges, centered graph |
| 117 | `f54926c` | 2026-07-05 | fix(engine): merge reversed duplicates of symmetric relationships |
| 118 | `97998cd` | 2026-07-05 | feat(graph): always-on node labels; layout and view stay where the user left them |
| 119 | `c5ef58d` | 2026-07-05 | docs: spec for Case Conclusion (prime suspect determination) |
| 120 | `67f8802` | 2026-07-05 | docs: harden conclusion spec — direct-evidence gate, word-boundary matching, ground-truth validation battery |
| 121 | `51000eb` | 2026-07-05 | docs: implementation plan for case conclusion |
| 122 | `b924b97` | 2026-07-06 | feat(conclusion): data model, word-boundary name matcher, term scanner |
| 123 | `6aa7b80` | 2026-07-06 | feat(conclusion): ConclusionEngine — five cited signals + floor/margin/gate decision rule |
| 124 | `38717f5` | 2026-07-06 | test(conclusion): ground-truth validation battery — 7 known-verdict scenarios |
| 125 | `bd53b58` | 2026-07-06 | feat(conclusion): ConcludeCase use-case, Services wiring, audit trail |
| 126 | `4f5f353` | 2026-07-06 | feat(reports): case conclusion section first in all five formats |
| 127 | `d334e61` | 2026-07-06 | feat(ui): CONCLUSION module — verdict panel, reasoning chain, persons of interest |
| 128 | `0e2cf7b` | 2026-07-06 | docs: handoff addendum for case conclusion |
| 129 | `f8239ac` | 2026-07-06 | Merge slice-conclusion: case conclusion — prime suspect determination |
| 130 | `f6af471` | 2026-07-08 | docs: spec — progressive-disclosure polish + classifier accuracy uplift |
| 131 | `0ef41c8` | 2026-07-08 | docs: implementation plan — polish + classifier accuracy uplift |
| 132 | `ac46cb2` | 2026-07-08 | feat(labels): single humanize map for all user-facing terms |
| 133 | `de93109` | 2026-07-08 | feat(ui): plain-English relation/signal/algorithm names everywhere |
| 134 | `f8c4392` | 2026-07-09 | feat(reports): plain-English text, Monolith HTML export, styled preview |
| 135 | `05be11e` | 2026-07-09 | feat(conclusion): clean verdict by default, SHOW DETAILS reveals the analysis |
| 136 | `cd3f834` | 2026-07-09 | feat(ui): Models lives inside Settings, hidden until wanted |
| 137 | `e9c8502` | 2026-07-10 | feat(ml): entity-masked word+char TF-IDF features (fit on train only) |
| 138 | `5a9b318` | 2026-07-10 | feat(ml): validation-driven model selection over masked TF-IDF features |
| 139 | `ba6db8b` | 2026-07-10 | feat(ml): retrained relation classifier — macro F1 0.8626 (was 0.8078) |
| 140 | `29e1dec` | 2026-07-10 | Merge slice-polish-accuracy: progressive disclosure + classifier uplift (F1 0.8078->0.8626) |
| 141 | `973374c` | 2026-07-11 | feat(reports): plain-English reports for non-technical readers + safe app close + larger Models panel |
| 142 | `eb4e2ed` | 2026-07-11 | test(reports): lock shared plain-English prose helpers (covers PDF path) |
| 143 | `72876c8` | 2026-07-11 | docs: handoff note for report readability round |
| 144 | `3782846` | 2026-07-11 | Merge slice-report-readability: plain-English reports + safe close + Models panel |
| 145 | `a0559aa` | 2026-07-20 | docs: AI/human study guide — architecture map and reading order |
| 146 | `5d0e121` | 2026-07-20 | docs: model card for the trained relation classifier |
| 147 | `d40b889` | 2026-07-20 | docs: point study guide at bundled model + training data |
| 148 | `e7b5116` | 2026-07-20 | docs: README — setup, the three models used, run/test/troubleshoot |