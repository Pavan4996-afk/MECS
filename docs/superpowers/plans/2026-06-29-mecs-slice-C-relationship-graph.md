# MECS Slice C — Relationship Engine + Knowledge Graph Plan

> REQUIRED SUB-SKILL: superpowers:executing-plans.

**Goal:** Discover relationships between entities via 4 explainable algorithms + an aggregator, persist them, and render an interactive dark knowledge graph with a "why this edge exists" inspector.

**Architecture:** `mecs/ml/` holds the engine (algorithms 1–4 + aggregator). Algorithms are pure (no torch/spaCy): they take `(text, entities)`; the embedding one takes an injected `Embedder` port (concrete `SentenceTransformerEmbedder` in infrastructure, faked in tests). Graph inference uses NetworkX. Relationships persist via a repo + Alembic `0004`. UI: `GraphView` = investigations + "Discover" button, an interactive `vis-network` graph (QtWebEngine, JS bundled offline at `mecs/ui/assets/vis-network.min.js`), and a relationships list whose selection shows the evidence trail.

**Tech:** sentence-transformers (`all-MiniLM-L6-v2`, cached), NetworkX, vis-network, PyQt6-WebEngine. All pinned.

## Global Constraints
Same as prior slices. Root `/Users/eswarn/dev/Entity-Linker`; `source .venv/bin/activate`; gate = `ruff check .` + `mypy mecs` + `QT_QPA_PLATFORM=offscreen pytest`.

## Tasks

1. **Domain** — `mecs/domain/entities.py`: `RelationshipEvidence(algorithm,confidence,detail)`, `RelationshipCandidate(subject,relation,object,confidence,algorithm,evidence)`, `Relationship(id,investigation_id,subject,relation,object,confidence,evidence:list[RelationshipEvidence])`. Test construction. Commit.

2. **Ports** — `mecs/application/ports.py`: `Embedder.encode(texts)->list[list[float]]`; `RelationshipAlgorithm` (`name:str`, `find(text,entities)->list[RelationshipCandidate]`); `RelationshipRepository` (`replace_for_investigation(id, rels)->list[Relationship]`, `list_for_investigation(id)->list[Relationship]`). (No standalone test; covered by consumers.)

3. **Algorithms** — `mecs/ml/sentences.py` (`split_sentences(text)->list[(text,start,end)]`, `entities_in(sent_span, entities)`). `mecs/ml/algorithms.py`: `RuleAlgorithm` (trigger patterns between same-sentence entity pairs → relation; evidence=sentence+trigger; conf 0.8), `CooccurrenceAlgorithm` (PMI over sentence co-occurrence → `co_occurs_with`; conf=sigmoid(pmi)), `EmbeddingAlgorithm(embedder, prototypes)` (encode pair sentence, cosine vs per-relation prototype sentences; > threshold → candidate), `GraphInferenceAlgorithm` (NetworkX shared-neighbor → `associated_with` with "linked via X"). Tests: rule finds employed_by in "Reyes, a director at Vantage Holdings"; cooccurrence finds a pair; embedding with a **fake deterministic embedder** picks the right relation; graph infers via shared neighbor. Commit.

4. **Aggregator + engine** — `mecs/ml/aggregator.py`: `Aggregator.aggregate(candidates, investigation_id)->list[Relationship]` (group by (subject.lower,relation,object.lower); conf = 1−∏(1−cᵢ); evidence = per-algorithm `RelationshipEvidence`; ranked desc). `mecs/ml/engine.py`: `RelationshipEngine(text_algorithms, graph_algorithm, aggregator).discover(docs:list[(text,entities)], investigation_id)->list[Relationship]`. Tests: aggregator merges duplicates + combines confidence; engine end-to-end on a small doc. Commit.

5. **Persistence** — `RelationshipModel` (+ evidence JSON) in models; `SqlAlchemyRelationshipRepository` (replace_for_investigation deletes+inserts; (de)serializes evidence JSON) in repositories; Alembic `0004_relationships`. Tests: round-trip incl. evidence list. Commit.

6. **Embedder + use-cases** — `mecs/infrastructure/embeddings.py`: `SentenceTransformerEmbedder(model="all-MiniLM-L6-v2")` (lazy load). `mecs/application/use_cases.py`: `DiscoverRelationships(evidence_repo, entity_repo, relationship_repo, engine)` (gather docs, `engine.discover`, `repo.replace_for_investigation`), `ListRelationships(relationship_repo)`. Tests: real-embedder smoke (encode dim 384); discover end-to-end with fake embedder + sqlite. Commit.

7. **Graph HTML** — `mecs/ui/graph_html.py`: `build_graph_html(relationships, assets_dir)->str` → vis-network HTML (dark theme; nodes = distinct entities colored by simple type guess; edges labelled with relation, width∝confidence, hover title = confidence + top evidence; `<script src="vis-network.min.js">` relative to baseUrl). Test: HTML contains node + edge data + the relation labels. Commit.

8. **GraphView + wiring** — `mecs/ui/graph_view.py`: left investigations + "Discover relationships" button; center `QWebEngineView` (loads `build_graph_html` via `setHtml(html, baseUrl=file://assets/)`); right relationships list (`subject → relation → object`, conf) + inspector `QTextEdit` showing the evidence trail on selection. `Services` gains `discover_relationships`, `list_relationships`; composition root wires the engine (with `SentenceTransformerEmbedder`); `MainWindow` adds the "Graph" page. Tests (headless): discover populates `relationship_list`; selecting a row fills inspector with algorithm names. Screenshot `docs/previews/sliceC-graph.png`. Commit. Then merge to `main`.

## Notes
- Keep algorithms torch/spaCy-free for fast tests; inject `Embedder`.
- QtWebEngine offscreen: verify `QWebEngineView` constructs headless; if a test proves flaky, keep web-view out of asserts and test data + `build_graph_html` only.
