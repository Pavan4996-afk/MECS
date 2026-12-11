# Fluid Force-Directed Graph Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Turn the Knowledge Graph canvas into a continuous, Obsidian-style force-directed simulation that is fluid and buttery-smooth, with hover-to-enlarge/highlight and drag-to-flow, without changing what the project produces.

**Architecture:** A pure-numpy `ForceSimulation` (repulsion + springs + gravity + damping + d3-style alpha decay) lives in a new module with no Qt import. `GraphCanvas` drives it with a ~60fps `QTimer` that stops when the graph settles; all edges are painted in a single batched item for smoothness; hover enters a focus state; drag pins a node so the web follows.

**Tech Stack:** Python 3.12, PyQt6 6.11 (`QGraphicsView`/`QGraphicsItem`/`QTimer`/`QVariantAnimation`), numpy 2.5 (already a dependency), pytest + pytest-qt (offscreen).

## Global Constraints

- **Project output does not change** — same entities, relationships, inspector text, and discover flow. Graph-canvas motion/interaction only.
- **QtWebEngine stays banned.** No `QWebEngineView`, no web/d3 engine. Physics is native in `QGraphicsView`.
- **Gate must stay green:** `./scripts/check.sh` = `ruff` + `mypy` + `QT_QPA_PLATFORM=offscreen pytest`. Run from `~/dev/Entity-Linker` with `.venv` active.
- **Headless safety:** `mecs.ui.widgets.motion_enabled()` is `False` under offscreen; in that mode do NOT start the frame timer — run the sim to convergence once and place nodes. Renders/tests stay deterministic.
- **Teardown discipline:** stop + drop the timer in `hideEvent` and at the start of `set_relationships` (before `scene.clear()`); this file has had use-after-free segfaults from animations touching deleted `QGraphicsItem`s.
- Keep the Obsidian Monolith theme + entity-type node colors (`mecs.ui.entity_types`). No new colors.
- **Physics constants (use verbatim):** `repulsion=1600.0`, `spring_length=90.0`, `spring_strength=0.08`, `gravity=0.02`, `damping=0.82`, `max_velocity=120.0`, `alpha_decay=0.045`, `alpha_min=0.02`, `alpha_target=0.0`, `seed=7`.
- Commit style: end messages with `Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>`. Work on branch `slice-graph-fluid` off `main`.

## File Structure

- Create `mecs/ui/graph_physics.py` — `ForceSimulation` (pure numpy, no Qt). One responsibility: run the force model.
- Create `tests/test_graph_physics.py` — unit tests for `ForceSimulation`.
- Modify `mecs/ui/graph_view.py` — replace the static layout with sim-driven rendering: batched `_EdgeLayer`, frame timer, hover focus, drag pinning, orphan nodes. Delete the now-dead `_force_layout`, `_normalize_positions`, `_resolve_overlaps`, `_settle` machinery.
- Modify `tests/test_graph_view.py` — update imports and assertions to the new sim path; add orphan/hover/drag tests.

---

### Task 0: Branch

- [ ] **Step 1: Create the working branch**

Run:
```bash
cd ~/dev/Entity-Linker && source .venv/bin/activate
git checkout -b slice-graph-fluid
```
Expected: `Switched to a new branch 'slice-graph-fluid'`.

---

### Task 1: `ForceSimulation` — core model (init, tick, positions)

**Files:**
- Create: `mecs/ui/graph_physics.py`
- Test: `tests/test_graph_physics.py`

**Interfaces:**
- Consumes: nothing (pure numpy).
- Produces:
  - `class ForceSimulation`
  - `__init__(self, n: int, edges: list[tuple[int, int]], *, seed: int = 7, repulsion=1600.0, spring_length=90.0, spring_strength=0.08, gravity=0.02, damping=0.82, max_velocity=120.0, alpha_decay=0.045, alpha_min=0.02, alpha_target=0.0)`
  - attributes: `pos: np.ndarray` shape `(n, 2)`, `vel: np.ndarray` shape `(n, 2)`, `alpha: float`, `n: int`
  - `tick(self) -> bool` — advance one step; returns `True` while `alpha > alpha_min`
  - `positions(self) -> list[tuple[float, float]]`

- [ ] **Step 1: Write the failing tests**

Create `tests/test_graph_physics.py`:
```python
import math

from mecs.ui.graph_physics import ForceSimulation


def _dist(sim, i, j):
    return math.hypot(
        sim.pos[i, 0] - sim.pos[j, 0], sim.pos[i, 1] - sim.pos[j, 1]
    )


def test_seed_is_deterministic():
    a = ForceSimulation(10, [(0, 1), (1, 2)])
    b = ForceSimulation(10, [(0, 1), (1, 2)])
    assert a.positions() == b.positions()


def test_alpha_decays_and_tick_eventually_stops():
    sim = ForceSimulation(6, [(0, 1), (2, 3)])
    first = sim.alpha
    for _ in range(5):
        sim.tick()
    assert sim.alpha < first  # monotonic cool-down
    hot = True
    for _ in range(600):
        hot = sim.tick()
        if not hot:
            break
    assert hot is False  # settles in finite time


def test_connected_pair_stabilizes():
    sim = ForceSimulation(2, [(0, 1)])
    sim.pos[0] = [-250.0, 0.0]
    sim.pos[1] = [250.0, 0.0]
    for _ in range(400):
        sim.tick()
    d_late = _dist(sim, 0, 1)
    for _ in range(40):
        sim.tick()
    d_later = _dist(sim, 0, 1)
    assert abs(d_late - d_later) < 5.0  # converged to a stable distance
    assert 0.0 < d_later < 1000.0       # bounded


def test_edge_pulls_closer_than_no_edge():
    connected = ForceSimulation(2, [(0, 1)])
    free = ForceSimulation(2, [])
    for sim in (connected, free):
        sim.pos[0] = [-250.0, 0.0]
        sim.pos[1] = [250.0, 0.0]
        for _ in range(500):
            sim.tick()
    assert _dist(connected, 0, 1) < _dist(free, 0, 1)


def test_positions_bounded_for_many_nodes():
    count = 90
    edges = [(i, (i + 1) % count) for i in range(count)]
    sim = ForceSimulation(count, edges)
    for _ in range(600):
        if not sim.tick():
            break
    extent = max(max(abs(x), abs(y)) for x, y in sim.positions())
    assert extent < 4000.0
```

- [ ] **Step 2: Run the tests to verify they fail**

Run: `QT_QPA_PLATFORM=offscreen pytest tests/test_graph_physics.py -q`
Expected: FAIL — `ModuleNotFoundError: No module named 'mecs.ui.graph_physics'`.

- [ ] **Step 3: Implement the module**

Create `mecs/ui/graph_physics.py`:
```python
from __future__ import annotations

import numpy as np


class ForceSimulation:
    """Continuous force-directed layout (pure numpy, no Qt).

    Nodes repel each other, edges act as springs pulling endpoints toward
    ``spring_length``, a weak gravity keeps the cloud centred, and a global
    ``alpha`` (energy) decays toward ``alpha_target`` so the graph settles.
    Unconnected ("orphan") nodes have no spring, so repulsion + gravity push
    them into an outer band — they read as separate at the periphery.
    """

    def __init__(
        self,
        n: int,
        edges: list[tuple[int, int]],
        *,
        seed: int = 7,
        repulsion: float = 1600.0,
        spring_length: float = 90.0,
        spring_strength: float = 0.08,
        gravity: float = 0.02,
        damping: float = 0.82,
        max_velocity: float = 120.0,
        alpha_decay: float = 0.045,
        alpha_min: float = 0.02,
        alpha_target: float = 0.0,
    ) -> None:
        self.n = n
        self.repulsion = repulsion
        self.spring_length = spring_length
        self.spring_strength = spring_strength
        self.gravity = gravity
        self.damping = damping
        self.max_velocity = max_velocity
        self.alpha_decay = alpha_decay
        self.alpha_min = alpha_min
        self.alpha_target = alpha_target
        self.alpha = 1.0

        seen: set[tuple[int, int]] = set()
        clean: list[tuple[int, int]] = []
        for i, j in edges:
            if i == j:
                continue
            key = (i, j) if i < j else (j, i)
            if key in seen:
                continue
            seen.add(key)
            clean.append((i, j))
        self.edges = clean
        self._ei = np.array([e[0] for e in clean], dtype=np.int64)
        self._ej = np.array([e[1] for e in clean], dtype=np.int64)

        rng = np.random.default_rng(seed)
        self.pos = np.zeros((n, 2), dtype=np.float64)
        if n:
            radius = max(30.0, 30.0 * float(np.sqrt(n)))
            angles = np.linspace(0.0, 2.0 * np.pi, n, endpoint=False)
            self.pos[:, 0] = radius * np.cos(angles) + rng.uniform(-8.0, 8.0, n)
            self.pos[:, 1] = radius * np.sin(angles) + rng.uniform(-8.0, 8.0, n)
        self.vel = np.zeros((n, 2), dtype=np.float64)
        self.pinned: dict[int, tuple[float, float]] = {}

    def _compute_forces(self) -> np.ndarray:
        force = np.zeros((self.n, 2), dtype=np.float64)
        if self.n == 0:
            return force
        # Repulsion: every node pushes every other away (1/dist falloff).
        diff = self.pos[:, None, :] - self.pos[None, :, :]  # (n, n, 2)
        dist2 = np.sum(diff * diff, axis=2) + 1e-6
        inv = self.repulsion / dist2
        np.fill_diagonal(inv, 0.0)
        force += np.einsum("ij,ijk->ik", inv, diff)
        # Springs: pull each edge's endpoints toward spring_length.
        if self._ei.size:
            d = self.pos[self._ei] - self.pos[self._ej]
            dist = np.sqrt(np.sum(d * d, axis=1)) + 1e-6
            disp = (self.spring_strength * (dist - self.spring_length) / dist)[:, None]
            fe = disp * d
            np.add.at(force, self._ei, -fe)
            np.add.at(force, self._ej, fe)
        # Gravity: gentle pull toward the origin.
        force += -self.gravity * self.pos
        return force

    def tick(self) -> bool:
        if self.n:
            force = self._compute_forces()
            self.vel = (self.vel + force * self.alpha) * self.damping
            speed = np.sqrt(np.sum(self.vel * self.vel, axis=1))
            fast = speed > self.max_velocity
            if np.any(fast):
                self.vel[fast] *= (self.max_velocity / speed[fast])[:, None]
            self.pos += self.vel
            for idx, (x, y) in self.pinned.items():
                self.pos[idx] = (x, y)
                self.vel[idx] = (0.0, 0.0)
        self.alpha += (self.alpha_target - self.alpha) * self.alpha_decay
        return self.alpha > self.alpha_min

    def positions(self) -> list[tuple[float, float]]:
        return [(float(x), float(y)) for x, y in self.pos]
```

- [ ] **Step 4: Run the tests to verify they pass**

Run: `QT_QPA_PLATFORM=offscreen pytest tests/test_graph_physics.py -q`
Expected: PASS (5 tests).

- [ ] **Step 5: Commit**

```bash
git add mecs/ui/graph_physics.py tests/test_graph_physics.py
git commit -m "feat(graph): pure-numpy ForceSimulation core

Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>"
```

---

### Task 2: `ForceSimulation` — interaction (pin, unpin, reheat, run_until_settled)

**Files:**
- Modify: `mecs/ui/graph_physics.py`
- Test: `tests/test_graph_physics.py`

**Interfaces:**
- Consumes: `ForceSimulation` from Task 1.
- Produces:
  - `reheat(self, value: float = 0.5) -> None`
  - `pin(self, index: int, x: float, y: float) -> None`
  - `unpin(self, index: int) -> None`
  - `run_until_settled(self, max_iterations: int = 600) -> int` — ticks to convergence, returns iterations run

- [ ] **Step 1: Write the failing tests**

Append to `tests/test_graph_physics.py`:
```python
def test_reheat_raises_alpha():
    sim = ForceSimulation(4, [(0, 1)])
    for _ in range(200):
        sim.tick()
    assert sim.alpha <= sim.alpha_min
    sim.reheat(0.6)
    assert sim.alpha >= 0.6


def test_pin_holds_node_and_neighbor_still_moves():
    sim = ForceSimulation(2, [(0, 1)])
    sim.pos[0] = [0.0, 0.0]
    sim.pos[1] = [300.0, 0.0]
    sim.pin(0, 0.0, 0.0)
    before_neighbor = tuple(sim.pos[1])
    for _ in range(50):
        sim.tick()
    assert tuple(sim.pos[0]) == (0.0, 0.0)          # pinned node fixed
    assert tuple(sim.pos[1]) != before_neighbor      # neighbor reacts
    sim.unpin(0)
    for _ in range(50):
        sim.tick()
    assert tuple(sim.pos[0]) != (0.0, 0.0)           # released node free again


def test_run_until_settled_returns_bounded_layout():
    count = 40
    edges = [(i, (i + 1) % count) for i in range(count)]
    sim = ForceSimulation(count, edges)
    iters = sim.run_until_settled()
    assert 0 < iters <= 600
    extent = max(max(abs(x), abs(y)) for x, y in sim.positions())
    assert extent < 4000.0
```

- [ ] **Step 2: Run the tests to verify they fail**

Run: `QT_QPA_PLATFORM=offscreen pytest tests/test_graph_physics.py -q`
Expected: FAIL — `AttributeError: 'ForceSimulation' object has no attribute 'reheat'`.

- [ ] **Step 3: Implement the methods**

Add these methods to `ForceSimulation` (in `mecs/ui/graph_physics.py`, after `positions`):
```python
    def reheat(self, value: float = 0.5) -> None:
        self.alpha = max(self.alpha, value)

    def pin(self, index: int, x: float, y: float) -> None:
        self.pinned[index] = (x, y)
        self.pos[index] = (x, y)
        self.vel[index] = (0.0, 0.0)

    def unpin(self, index: int) -> None:
        self.pinned.pop(index, None)

    def run_until_settled(self, max_iterations: int = 600) -> int:
        iterations = 0
        while iterations < max_iterations:
            iterations += 1
            if not self.tick():
                break
        return iterations
```

- [ ] **Step 4: Run the tests to verify they pass**

Run: `QT_QPA_PLATFORM=offscreen pytest tests/test_graph_physics.py -q`
Expected: PASS (8 tests).

- [ ] **Step 5: Commit**

```bash
git add mecs/ui/graph_physics.py tests/test_graph_physics.py
git commit -m "feat(graph): pin/unpin/reheat/run_until_settled on ForceSimulation

Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>"
```

---

### Task 3: Sim-driven canvas — batched edge layer + frame timer

Replace the static layout with the live simulation. This is one coherent rendering engine (an edge layer without a frame loop, or a frame loop without batched edges, would be throwaway), so it lands as one task with its own test cycle.

**Files:**
- Modify: `mecs/ui/graph_view.py`
- Modify: `tests/test_graph_view.py`

**Interfaces:**
- Consumes: `ForceSimulation` (Tasks 1–2).
- Produces (on `GraphCanvas`): attributes `_sim: ForceSimulation | None`, `_index: dict[str, int]`, `_edge_layer: _EdgeLayer | None`, `_focus: set[str] | None`, `_timer: QTimer`, `_drag_name: str | None`; methods `_start_timer()`, `_stop_timer()`, `_on_frame()`, `_apply_positions()`. `set_relationships(relationships, entity_labels=None)` keeps its signature. New item `class _EdgeLayer(QGraphicsItem)`.

- [ ] **Step 1: Update imports and add the batched edge layer**

In `mecs/ui/graph_view.py`, update the Qt imports to add `QPointF` and `QTimer`, and drop `QVariantAnimation` usage only where the settle machinery is removed (keep it for zoom). Set the imports to:
```python
from PyQt6 import sip
from PyQt6.QtCore import (
    QEasingCurve,
    QPointF,
    QRectF,
    Qt,
    QThread,
    QTimer,
    QVariantAnimation,
)
from PyQt6.QtGui import (
    QBrush,
    QColor,
    QFont,
    QNativeGestureEvent,
    QPainter,
    QPen,
)
from PyQt6.QtWidgets import (
    QGraphicsEllipseItem,
    QGraphicsItem,
    QGraphicsRectItem,
    QGraphicsScene,
    QGraphicsSimpleTextItem,
    QGraphicsView,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)
```
(Note `QGraphicsLineItem` is removed — the edge layer draws all lines.)

Add `from mecs.ui.graph_physics import ForceSimulation` to the mecs imports.

Delete the functions `_resolve_overlaps`, `_normalize_positions`, and `_force_layout` entirely (the sim replaces them). Keep `_label_font`, `_edge_color`, `_node_radius`.

- [ ] **Step 2: Rewrite `_Edge` to hold no line item (labels only)**

Replace the whole `class _Edge` with:
```python
class _Edge:
    """Edge model: endpoints + a constant-size label. Lines are painted in bulk
    by ``_EdgeLayer``; only the (few) labels are real scene items."""

    def __init__(
        self,
        scene: QGraphicsScene,
        src: _NodeItem,
        dst: _NodeItem,
        label: str,
        confidence: float,
        show_label: bool,
    ) -> None:
        self.src = src
        self.dst = dst
        self.key = (src.name, dst.name)
        self.confidence = confidence
        self.width = 1.0 + 2.0 * confidence
        self.color = _edge_color(confidence)
        self._show_label_default = show_label
        self.anchor = QGraphicsRectItem(0.0, 0.0, 0.0, 0.0)
        self.anchor.setPen(QPen(Qt.PenStyle.NoPen))
        self.anchor.setFlag(QGraphicsItem.GraphicsItemFlag.ItemIgnoresTransformations)
        self.label = QGraphicsSimpleTextItem(label, self.anchor)
        self.label.setBrush(QBrush(_EDGE_LABEL))
        self.label.setFont(_label_font(9))
        rect = self.label.boundingRect()
        self.label.setPos(-rect.width() / 2, -rect.height() - 3)
        self.label.setVisible(show_label)
        scene.addItem(self.anchor)
        src.edges.append(self)
        dst.edges.append(self)
        self.adjust()

    def adjust(self) -> None:
        p1 = self.src.pos()
        p2 = self.dst.pos()
        self.anchor.setPos((p1.x() + p2.x()) / 2, (p1.y() + p2.y()) / 2)
```

- [ ] **Step 3: Simplify `_NodeItem` (sim positions it; no self-move)**

Replace the `_NodeItem` flags/itemChange so it is positioned only by the frame loop. In `_NodeItem.__init__`, replace the two `setFlag(... ItemIsMovable)` / `ItemSendsScenePositionChanges` lines and remove the `itemChange` method. The flags block becomes just:
```python
        self.setAcceptHoverEvents(True)
        self.setZValue(1)
        self._canvas: GraphCanvas | None = None
```
Delete the entire `def itemChange(self, change, value):` method (edges are repositioned by the frame loop, not per-node).

- [ ] **Step 4: Add the `_EdgeLayer` item (place it just above `class GraphCanvas`)**

```python
_EDGE_DIM = 0.12


class _EdgeLayer(QGraphicsItem):
    """Paints every edge line in a single pass — far smoother than one
    QGraphicsLineItem per edge when the whole graph is moving each frame."""

    _BOUNDS = QRectF(-100000.0, -100000.0, 200000.0, 200000.0)

    def __init__(self, canvas: GraphCanvas) -> None:
        super().__init__()
        self._canvas = canvas
        self.setZValue(-1)

    def boundingRect(self) -> QRectF:  # noqa: N802
        return self._BOUNDS

    def paint(self, painter: QPainter | None, option: object, widget: object = None) -> None:
        if painter is None:
            return
        focus = self._canvas._focus
        for edge in self._canvas._edges:
            p1 = edge.src.pos()
            p2 = edge.dst.pos()
            highlighted = focus is not None and (
                edge.src.name in focus and edge.dst.name in focus
            )
            if focus is None:
                painter.setOpacity(1.0)
                painter.setPen(QPen(edge.color, edge.width))
            elif highlighted:
                painter.setOpacity(1.0)
                painter.setPen(QPen(_ACCENT, edge.width + 0.5))
            else:
                painter.setOpacity(_EDGE_DIM)
                painter.setPen(QPen(edge.color, edge.width))
            painter.drawLine(QPointF(p1), QPointF(p2))
        painter.setOpacity(1.0)
```

- [ ] **Step 5: Rewrite `GraphCanvas.__init__` and add the timer/frame plumbing**

Replace `GraphCanvas.__init__` body's state block and add methods. New `__init__`:
```python
    def __init__(self) -> None:
        super().__init__()
        self._scene = QGraphicsScene()
        self.setScene(self._scene)
        self.setRenderHint(QPainter.RenderHint.Antialiasing)
        self.setRenderHint(QPainter.RenderHint.TextAntialiasing)
        self.setBackgroundBrush(QBrush(_BG))
        self.setDragMode(QGraphicsView.DragMode.NoDrag)
        self.setFrameShape(QGraphicsView.Shape.NoFrame)
        self.setTransformationAnchor(QGraphicsView.ViewportAnchor.AnchorUnderMouse)
        self.setViewportUpdateMode(
            QGraphicsView.ViewportUpdateMode.BoundingRectViewportUpdate
        )
        self._edges: list[_Edge] = []
        self._nodes: dict[str, _NodeItem] = {}
        self._index: dict[str, int] = {}
        self._sim: ForceSimulation | None = None
        self._edge_layer: _EdgeLayer | None = None
        self._focus: set[str] | None = None
        self._drag_name: str | None = None
        self._zoom_anim: QVariantAnimation | None = None
        self._zoom_prev: float = 1.0
        self._timer = QTimer(self)
        self._timer.setInterval(16)
        self._timer.timeout.connect(self._on_frame)
```

Add these methods to `GraphCanvas` (near the top, after `__init__`):
```python
    def _start_timer(self) -> None:
        if not self._timer.isActive():
            self._timer.start()

    def _stop_timer(self) -> None:
        if self._timer.isActive():
            self._timer.stop()

    def _apply_positions(self) -> None:
        if self._sim is None:
            return
        pos = self._sim.pos
        for name, idx in self._index.items():
            node = self._nodes.get(name)
            if node is not None and not sip.isdeleted(node):
                node.setPos(float(pos[idx, 0]), float(pos[idx, 1]))
        for edge in self._edges:
            edge.adjust()
        if self._edge_layer is not None and not sip.isdeleted(self._edge_layer):
            self._edge_layer.update()

    def _on_frame(self) -> None:
        if self._sim is None:
            self._stop_timer()
            return
        hot = self._sim.tick()
        self._apply_positions()
        if not hot and self._drag_name is None:
            self._stop_timer()
```

- [ ] **Step 6: Rewrite `set_relationships` to build the sim and either animate or settle**

Replace the whole `set_relationships` method with:
```python
    def set_relationships(
        self,
        relationships: list[Relationship],
        entity_labels: dict[str, str] | None = None,
    ) -> None:
        self._stop_timer()
        self._scene.clear()
        self._edges = []
        self._nodes = {}
        self._index = {}
        self._edge_layer = None
        self._focus = None
        self._drag_name = None
        labels = entity_labels or {}
        names: list[str] = []
        for rel in relationships:
            for name in (rel.subject, rel.object):
                if name not in names:
                    names.append(name)
        if not names:
            self._sim = None
            self._show_empty_state()
            return
        count = len(names)
        self._index = {name: i for i, name in enumerate(names)}
        pairs: list[tuple[int, int]] = []
        degree: dict[str, int] = dict.fromkeys(names, 0)
        for rel in relationships:
            if (
                rel.subject != rel.object
                and rel.subject in self._index
                and rel.object in self._index
            ):
                pairs.append((self._index[rel.subject], self._index[rel.object]))
                degree[rel.subject] += 1
                degree[rel.object] += 1
        types = [type_for(labels.get(name)) for name in names]

        # Settled layout up front so the view frames the final graph even while
        # nodes fly in; a fresh sim then animates from the seed ring to it.
        preview = ForceSimulation(count, pairs)
        preview.run_until_settled()
        final = preview.pos

        if motion_enabled():
            self._sim = ForceSimulation(count, pairs)
        else:
            self._sim = preview

        self._edge_layer = _EdgeLayer(self)
        self._scene.addItem(self._edge_layer)

        show_edge_labels = len(relationships) <= self._LABEL_BUDGET
        ranked = sorted(names, key=lambda n: degree[n], reverse=True)
        hub_cut = max(1, min(8, count))
        hubs = {n for n in ranked[:hub_cut] if degree[n] >= 2}

        for i, name in enumerate(names):
            node = _NodeItem(name, types[i], degree[name])
            node._canvas = self
            node.setPos(float(self._sim.pos[i, 0]), float(self._sim.pos[i, 1]))
            node.set_label_pinned(name in hubs)
            self._scene.addItem(node)
            self._nodes[name] = node
        for rel in relationships:
            src = self._nodes.get(rel.subject)
            dst = self._nodes.get(rel.object)
            if src is not None and dst is not None and src is not dst:
                self._edges.append(
                    _Edge(self._scene, src, dst, rel.relation, rel.confidence, show_edge_labels)
                )

        margin = 90.0
        xs = final[:, 0]
        ys = final[:, 1]
        rect = QRectF(
            float(xs.min()) - margin,
            float(ys.min()) - margin,
            float(xs.max() - xs.min()) + 2 * margin,
            float(ys.max() - ys.min()) + 2 * margin,
        )
        self._scene.setSceneRect(rect)
        self._fit_with_clamp(rect)

        if motion_enabled():
            self._start_timer()
        else:
            self._apply_positions()
```

- [ ] **Step 7: Replace `_settle` and `hideEvent` with timer-aware versions**

Delete the entire `_settle` method. Replace `hideEvent` with:
```python
    def hideEvent(self, event):  # noqa: N802
        self._stop_timer()
        if self._zoom_anim is not None:
            self._zoom_anim.stop()
            self._zoom_anim = None
        super().hideEvent(event)
```
Also remove the now-unused `_settle_anim` references (the `__init__` no longer defines it; ensure no method mentions `self._settle_anim`).

- [ ] **Step 8: Update `tests/test_graph_view.py` imports and the bounded/zoom tests**

Change the import line:
```python
from mecs.ui.graph_view import GraphCanvas, GraphView
```
Delete `test_force_layout_is_bounded_regardless_of_node_count` (it referenced the removed `_force_layout`; equivalent coverage now lives in `test_graph_physics.py`). Keep `test_graph_canvas_zoom_stays_legible` as-is; add a settled-layout + no-timer test after it:
```python
def test_graph_canvas_settles_without_timer_headless(qtbot):
    from mecs.domain.entities import Relationship, RelationshipEvidence

    canvas = GraphCanvas()
    qtbot.addWidget(canvas)
    canvas.resize(1000, 700)
    rels = [
        Relationship(
            None, 1, f"P{i}", "contacted", f"P{(i + 1) % 20}", 0.7,
            [RelationshipEvidence("rule", 0.8, "x")],
        )
        for i in range(20)
    ]
    canvas.set_relationships(rels, {})
    # motion_enabled() is False under offscreen: no live timer, nodes placed.
    assert canvas._timer.isActive() is False
    assert canvas._sim is not None
    extent = max(
        max(abs(n.pos().x()), abs(n.pos().y())) for n in canvas._nodes.values()
    )
    assert extent < 4000.0
```

- [ ] **Step 9: Run the gate**

Run:
```bash
ruff check mecs tests && mypy mecs && QT_QPA_PLATFORM=offscreen pytest tests/test_graph_view.py tests/test_graph_physics.py -q
```
Expected: ruff clean, mypy clean, all listed tests PASS.

- [ ] **Step 10: Commit**

```bash
git add mecs/ui/graph_view.py tests/test_graph_view.py
git commit -m "feat(graph): sim-driven canvas with batched edge layer + frame timer

Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>"
```

---

### Task 4: Orphan entities as nodes

**Files:**
- Modify: `mecs/ui/graph_view.py`
- Modify: `tests/test_graph_view.py`

**Interfaces:**
- Consumes: `set_relationships` (Task 3). Node set = relationship endpoints ∪ all keys of `entity_labels`.
- Produces: unchanged signatures; `GraphView.load_relationships` already passes `self._entity_labels(id)` (all entities), so orphans appear once the canvas unions the label keys.

- [ ] **Step 1: Write the failing test**

Add to `tests/test_graph_view.py`:
```python
def test_orphan_entities_appear_as_nodes(qtbot):
    from mecs.domain.entities import Relationship, RelationshipEvidence

    canvas = GraphCanvas()
    qtbot.addWidget(canvas)
    canvas.resize(900, 700)
    rels = [
        Relationship(
            None, 1, "Reyes", "contacted", "Vantage", 0.7,
            [RelationshipEvidence("rule", 0.8, "x")],
        )
    ]
    labels = {"Reyes": "PERSON", "Vantage": "ORG", "Lonely Ltd": "ORG"}
    canvas.set_relationships(rels, labels)
    assert "Lonely Ltd" in canvas._nodes  # orphan with no relationship still shows
    assert len(canvas._nodes) == 3
```

- [ ] **Step 2: Run the test to verify it fails**

Run: `QT_QPA_PLATFORM=offscreen pytest tests/test_graph_view.py::test_orphan_entities_appear_as_nodes -q`
Expected: FAIL — `assert 'Lonely Ltd' in canvas._nodes` (only 2 nodes built from relationships).

- [ ] **Step 3: Union the entity-label keys into the node set**

In `set_relationships` (in `mecs/ui/graph_view.py`), immediately after the loop that fills `names` from relationship endpoints, add the orphan pass:
```python
        for name in labels:
            if name not in names:
                names.append(name)
```
(Insert it right before the `if not names:` check.)

- [ ] **Step 4: Run the test to verify it passes**

Run: `QT_QPA_PLATFORM=offscreen pytest tests/test_graph_view.py::test_orphan_entities_appear_as_nodes -q`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add mecs/ui/graph_view.py tests/test_graph_view.py
git commit -m "feat(graph): show orphan entities as nodes

Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>"
```

---

### Task 5: Hover focus — enlarge + highlight neighbors + dim the rest (and list selection reuse)

**Files:**
- Modify: `mecs/ui/graph_view.py`
- Modify: `tests/test_graph_view.py`

**Interfaces:**
- Consumes: `_EdgeLayer`, `_focus`, `_nodes`, `_edges` (Task 3).
- Produces (on `GraphCanvas`): `_enter_focus(name: str)`, `_exit_focus()`; reworked `highlight(subject, obj)`. On `_NodeItem`: `set_enlarged(on: bool)`; hover handlers call the canvas.

- [ ] **Step 1: Write the failing tests**

Add to `tests/test_graph_view.py`:
```python
def _canvas_with_triangle(qtbot):
    from mecs.domain.entities import Relationship, RelationshipEvidence

    canvas = GraphCanvas()
    qtbot.addWidget(canvas)
    canvas.resize(900, 700)
    rels = [
        Relationship(None, 1, "A", "contacted", "B", 0.7,
                     [RelationshipEvidence("rule", 0.8, "x")]),
        Relationship(None, 1, "B", "contacted", "C", 0.7,
                     [RelationshipEvidence("rule", 0.8, "x")]),
    ]
    labels = {"A": "PERSON", "B": "PERSON", "C": "PERSON", "D": "ORG"}
    canvas.set_relationships(rels, labels)
    return canvas


def test_enter_focus_dims_non_neighbors(qtbot):
    canvas = _canvas_with_triangle(qtbot)
    canvas._enter_focus("A")
    assert canvas._focus == {"A", "B"}                 # A + its neighbor
    assert canvas._nodes["A"].opacity() == 1.0
    assert canvas._nodes["B"].opacity() == 1.0
    assert canvas._nodes["C"].opacity() < 1.0          # non-neighbor dimmed
    assert canvas._nodes["D"].opacity() < 1.0          # orphan dimmed
    canvas._exit_focus()
    assert canvas._focus is None
    assert canvas._nodes["C"].opacity() == 1.0         # restored


def test_highlight_from_list_focuses_pair(qtbot):
    canvas = _canvas_with_triangle(qtbot)
    canvas.highlight("A", "B")
    assert canvas._focus == {"A", "B"}
    assert canvas._nodes["C"].opacity() < 1.0
```

- [ ] **Step 2: Run the tests to verify they fail**

Run: `QT_QPA_PLATFORM=offscreen pytest tests/test_graph_view.py::test_enter_focus_dims_non_neighbors tests/test_graph_view.py::test_highlight_from_list_focuses_pair -q`
Expected: FAIL — `AttributeError: 'GraphCanvas' object has no attribute '_enter_focus'`.

- [ ] **Step 3: Add `set_enlarged` to `_NodeItem` and wire hover to the canvas**

In `_NodeItem`, add the enlarge method (after `set_selected`):
```python
    def set_enlarged(self, on: bool) -> None:
        r = self.radius * (1.6 if on else 1.0)
        self.setRect(-r, -r, 2 * r, 2 * r)
        self._label_anchor.setPos(0.0, r + 2)
        if on:
            self.setZValue(4)
        elif self._label_pinned:
            self.setZValue(1)
        else:
            self.setZValue(1)
```
Replace the two hover handlers so they also drive canvas focus:
```python
    def hoverEnterEvent(self, event):  # noqa: N802
        self._label_anchor.setVisible(True)
        self._label_anchor.setZValue(50)
        if self._canvas is not None:
            self._canvas._enter_focus(self.name)
        super().hoverEnterEvent(event)

    def hoverLeaveEvent(self, event):  # noqa: N802
        self._label_anchor.setVisible(self._label_pinned)
        if self._canvas is not None:
            self._canvas._exit_focus()
        super().hoverLeaveEvent(event)
```

- [ ] **Step 4: Add focus methods and rework `highlight` on `GraphCanvas`**

Add to `GraphCanvas` (near `_apply_positions`):
```python
    def _neighbors_of(self, name: str) -> set[str]:
        focus = {name}
        for edge in self._edges:
            if edge.src.name == name:
                focus.add(edge.dst.name)
            elif edge.dst.name == name:
                focus.add(edge.src.name)
        return focus

    def _enter_focus(self, name: str) -> None:
        focus = self._neighbors_of(name)
        self._focus = focus
        for node_name, node in self._nodes.items():
            in_focus = node_name in focus
            node.setOpacity(1.0 if in_focus else _EDGE_DIM)
            node.set_enlarged(node_name == name)
        if self._edge_layer is not None:
            self._edge_layer.update()

    def _exit_focus(self) -> None:
        self._focus = None
        for node in self._nodes.values():
            node.setOpacity(1.0)
            node.set_enlarged(False)
        if self._edge_layer is not None:
            self._edge_layer.update()
```
Replace the existing `highlight` method with:
```python
    def highlight(self, subject: str, obj: str) -> None:
        """Emphasize the two endpoint nodes + their edge; dim the rest."""
        focus = {subject, obj}
        self._focus = focus
        for name, node in self._nodes.items():
            in_focus = name in focus
            node.setOpacity(1.0 if in_focus else _EDGE_DIM)
            node.set_selected(in_focus)
        if self._edge_layer is not None:
            self._edge_layer.update()
```

- [ ] **Step 5: Run the tests to verify they pass**

Run: `QT_QPA_PLATFORM=offscreen pytest tests/test_graph_view.py -q`
Expected: PASS (all graph-view tests, including the two new focus tests).

- [ ] **Step 6: Commit**

```bash
git add mecs/ui/graph_view.py tests/test_graph_view.py
git commit -m "feat(graph): hover focus — enlarge, highlight neighbors, dim rest

Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>"
```

---

### Task 6: Drag a node — pin, reheat, the web follows

**Files:**
- Modify: `mecs/ui/graph_view.py`
- Modify: `tests/test_graph_view.py`

**Interfaces:**
- Consumes: `_sim.pin/unpin/reheat` (Task 2), frame timer (Task 3).
- Produces (on `GraphCanvas`): reworked `mousePressEvent`, new `mouseMoveEvent`, `mouseReleaseEvent`; helper `_node_name_under(view_pos) -> str | None`.

- [ ] **Step 1: Write the failing test**

Add to `tests/test_graph_view.py`:
```python
def test_drag_pins_node_in_sim(qtbot):
    from PyQt6.QtCore import QPoint, QPointF, Qt
    from PyQt6.QtGui import QMouseEvent

    canvas = _canvas_with_triangle(qtbot)
    canvas.show()
    qtbot.waitExposed(canvas)
    node = canvas._nodes["A"]
    view_pt = canvas.mapFromScene(node.pos())

    def _evt(kind, pt):
        return QMouseEvent(
            kind, QPointF(pt), Qt.MouseButton.LeftButton,
            Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier,
        )

    canvas.mousePressEvent(_evt(QMouseEvent.Type.MouseButtonPress, view_pt))
    assert canvas._drag_name == "A"
    assert canvas._index["A"] in canvas._sim.pinned

    target = view_pt + QPoint(40, 25)
    canvas.mouseMoveEvent(_evt(QMouseEvent.Type.MouseMove, target))
    assert canvas._index["A"] in canvas._sim.pinned  # still pinned while dragging

    canvas.mouseReleaseEvent(_evt(QMouseEvent.Type.MouseButtonRelease, target))
    assert canvas._drag_name is None
    assert canvas._index["A"] not in canvas._sim.pinned  # released
```

- [ ] **Step 2: Run the test to verify it fails**

Run: `QT_QPA_PLATFORM=offscreen pytest tests/test_graph_view.py::test_drag_pins_node_in_sim -q`
Expected: FAIL — `assert canvas._drag_name == "A"` (press doesn't set a drag).

- [ ] **Step 3: Replace the mouse handlers on `GraphCanvas`**

Replace `_node_under` and `mousePressEvent` with the following (and add move/release):
```python
    def _node_name_under(self, view_pos) -> str | None:
        item = self.itemAt(view_pos)
        while item is not None:
            if isinstance(item, _NodeItem):
                return item.name
            item = item.parentItem()
        return None

    def mousePressEvent(self, event):  # noqa: N802
        name = None if event is None else self._node_name_under(event.pos())
        if name is not None and self._sim is not None:
            self.setDragMode(QGraphicsView.DragMode.NoDrag)
            self._drag_name = name
            scene_pt = self.mapToScene(event.pos())
            self._sim.pin(self._index[name], scene_pt.x(), scene_pt.y())
            self._sim.reheat(0.6)
            self._start_timer()
        else:
            self.setDragMode(QGraphicsView.DragMode.ScrollHandDrag)
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):  # noqa: N802
        if self._drag_name is not None and self._sim is not None and event is not None:
            scene_pt = self.mapToScene(event.pos())
            self._sim.pin(self._index[self._drag_name], scene_pt.x(), scene_pt.y())
            self._sim.reheat(0.5)
            self._start_timer()
            self._apply_positions()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):  # noqa: N802
        if self._drag_name is not None and self._sim is not None:
            self._sim.unpin(self._index[self._drag_name])
            self._drag_name = None
            self._sim.reheat(0.3)
            self._start_timer()
        super().mouseReleaseEvent(event)
```

- [ ] **Step 4: Run the test to verify it passes**

Run: `QT_QPA_PLATFORM=offscreen pytest tests/test_graph_view.py::test_drag_pins_node_in_sim -q`
Expected: PASS.

- [ ] **Step 5: Run the full gate**

Run: `./scripts/check.sh`
Expected: ruff clean, mypy clean, `pytest` all PASS (≈113 prior + new physics/view tests).

- [ ] **Step 6: Commit**

```bash
git add mecs/ui/graph_view.py tests/test_graph_view.py
git commit -m "feat(graph): drag a node to flow the web (pin + reheat)

Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>"
```

---

### Task 7: Live verification + docs/handoff update

**Files:**
- Modify: `HANDOFF.md`
- (Evidence) `docs/previews/graph-fluid.png` (optional screenshot if the live app is driven)

- [ ] **Step 1: Launch the app and exercise the graph**

Run (in its own step, not chained with a kill):
```bash
cd ~/dev/Entity-Linker && source .venv/bin/activate && python -m mecs
```
Select the "Demo — Operation Driftwood" case, open the Graph tab, and confirm: nodes flow into place then settle; hovering a node enlarges it, highlights its edges/neighbors, and dims the rest; dragging a node makes the connected web follow fluidly; orphan entities sit at the periphery. (If driving via computer-use, capture `docs/previews/graph-fluid.png`.)

- [ ] **Step 2: Update the handoff**

Add a dated addendum to `HANDOFF.md` summarizing: fluid force-directed graph (native numpy `ForceSimulation`, settle-then-react, batched edge layer, hover focus, drag-to-flow, orphans as nodes); spec + plan paths; gate green with new test count. Note the design decision that QtWebEngine remains banned and this is native.

- [ ] **Step 3: Commit**

```bash
git add HANDOFF.md docs/previews/graph-fluid.png 2>/dev/null; git add HANDOFF.md
git commit -m "docs: handoff addendum for fluid graph

Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>"
```

- [ ] **Step 4: Merge to main (per project convention, when the gate is green)**

Run:
```bash
./scripts/check.sh && git checkout main && git merge --no-ff slice-graph-fluid -m "Merge slice-graph-fluid: Obsidian-style fluid knowledge graph"
```
Expected: gate green, fast-forward-free merge commit created.

---

## Self-Review

**Spec coverage:**
- Continuous physics (repulsion/springs/gravity/damping/alpha) → Task 1. ✓
- Settle-then-react + reheat + pin + run_until_settled → Task 2. ✓
- Frame timer stops when settled; batched edge layer; headless no-timer path → Task 3. ✓
- Orphans as nodes at periphery → Task 4 (node union; periphery is emergent from no-spring repulsion, per spec §3.1). ✓
- Hover enlarge + neighbor highlight + dim rest; list-selection reuse → Task 5. ✓
- Drag pins node + web follows → Task 6. ✓
- Theme unchanged, QtWebEngine banned, teardown safety, offscreen determinism → Global Constraints + Tasks 3/6. ✓
- Project output (relationships list, inspector, discover flow) untouched → no task modifies them; `GraphView.load_relationships`/`_on_relationship_selected` unchanged except `highlight` visual. ✓
- Tests: physics unit tests + view tests (settle/orphan/hover/drag) → Tasks 1–6. ✓

**Placeholder scan:** No TBD/TODO; every code step shows full content. ✓

**Type consistency:** `ForceSimulation.pos` (np.ndarray) read in `_apply_positions`/`set_relationships`; `_index: dict[str,int]`; `_focus: set[str]|None` used consistently in `_EdgeLayer.paint`, `_enter_focus`, `highlight`; `_EDGE_DIM` defined once (Task 3) and reused (Task 5); `_edge.color`/`_edge.width` (renamed from `_color`/`_width`) used in `_EdgeLayer`. `set_enlarged`/`set_selected`/`_start_timer`/`_stop_timer` names match across tasks. ✓
