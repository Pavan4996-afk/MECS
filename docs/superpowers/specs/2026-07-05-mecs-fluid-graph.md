# MECS — Fluid Force-Directed Graph (Obsidian-style)

_Spec date: 2026-07-05_

## 1. Goal

Make the Knowledge Graph canvas feel like Obsidian's graph view: a **continuous
force-directed simulation** that is fluid and "buttery smooth." Nodes repel, edges act
as springs, the whole web flows when touched, and it settles to a calm state when left
alone. Hovering a node enlarges it and highlights its relationships while dimming the
rest. Dragging a node makes the connected web flow and follow.

**Non-goals / constraints (locked):**
- The **project output does not change** — same entities, relationships, inspector, and
  discover flow. This is purely a graph-canvas motion + interaction upgrade.
- **QtWebEngine stays banned** (it crashed the app on macOS). The physics is built
  natively in `QGraphicsView`, driven by a timer — no web/d3 engine, no `QWebEngineView`.
- Scale is MECS case scale (tens to low-hundreds of nodes), not Obsidian's thousands.

## 2. Decisions (from brainstorming)

- **Node set:** ALL entities of the case are nodes, including unconnected "orphans."
  Orphans have no spring pulling them inward, so repulsion + weak gravity naturally push
  them into a **separate outer band** at the periphery (the "orphans appear separately"
  look). The graph reads full and techy without changing what the project produces.
- **Resting behavior:** *settle, then react.* The simulation runs with d3-style **alpha
  decay** — energy bleeds to ~0 and the graph calms to near-still. Any interaction
  (drag, new data) **reheats** it. When settled, the frame timer **stops → 0 idle CPU**.
- **Hover:** enlarge the hovered node + highlight its edges and neighbors, dim everything
  else. Hover does **not** disturb the layout (no reheat).
- **Drag:** pin the node under the cursor and reheat; the connected web flows and follows,
  then settles on release.

## 3. Architecture

### 3.1 `mecs/ui/graph_physics.py` — `ForceSimulation` (pure numpy, NO Qt import)

A self-contained, unit-testable force simulation. Holds state as numpy arrays; knows
nothing about Qt or rendering.

**State**
- `pos`: `(N, 2)` float array of node positions.
- `vel`: `(N, 2)` float array of node velocities.
- `edges`: list of `(i, j)` index pairs (springs). Duplicate/parallel edges collapse to
  one spring; self-loops (`i == j`) are ignored.
- `pinned`: dict `{index: (x, y)}` of nodes held fixed (for dragging).
- `alpha`: float energy in `[0, 1]`; `alpha_min`, `alpha_decay`, `alpha_target`.

**Parameters** (tunable constants, chosen for case scale):
- `repulsion` (charge strength), `spring_length` (rest length), `spring_strength`,
  `gravity` (pull to origin), `damping` (velocity multiplier per tick), `max_velocity`
  (clamp so a reheat never explodes).

**Methods**
- `__init__(n, edges, *, seed)` — seed positions on a deterministic ring/disc + jitter
  (uses a seeded `numpy.random.Generator` so tests and headless renders are
  reproducible). `alpha = 1.0`.
- `tick() -> bool` — advance one step; returns `True` while still "hot"
  (`alpha > alpha_min`). Steps:
  1. **Repulsion:** vectorized N×N pairwise inverse-distance push (`O(N²)`, numpy). A
     small epsilon avoids divide-by-zero on coincident nodes.
  2. **Springs:** for each edge, pull endpoints toward `spring_length`.
  3. **Gravity:** pull every node toward the origin by `gravity`.
  4. Integrate (d3-style): `vel = (vel + force * alpha) * damping`, clamp to
     `max_velocity`, then `pos += vel`. Alpha scales the force once, so as alpha decays
     the per-frame displacement shrinks and the graph settles.
  5. Re-apply pinned positions (pinned nodes get `pos = pin`, `vel = 0`).
  6. `alpha += (alpha_target - alpha) * alpha_decay` (decays toward `alpha_target≈0`).
- `reheat(value=0.5)` — set `alpha = max(alpha, value)` so interaction re-energizes it.
- `pin(index, x, y)` / `unpin(index)` — hold / release a node (drag).
- `run_until_settled(max_iterations)` — loop `tick()` to convergence; used for the
  headless/offscreen path (no timer) so positions are deterministic.
- `positions() -> list[tuple[float, float]]` — current positions for the renderer.

**Why its own module:** pure numpy means it is testable with no Qt event loop, keeps
`graph_view.py` focused on rendering, and is small enough to reason about whole.

### 3.2 `mecs/ui/graph_view.py` — canvas changes

**Frame loop.** `GraphCanvas` owns a `ForceSimulation` and a `QTimer` (~16ms). Each hot
frame: `sim.tick()` → copy `sim.positions()` onto the `_NodeItem`s → trigger the edge
layer repaint. When `tick()` returns `False` (settled), **stop the timer** (0 idle CPU).
Reheat + restart the timer on: new data loaded, and node drag.

**Batched edge layer (perf).** Today each edge is its own `QGraphicsLineItem`; repainting
hundreds per frame is the smoothness killer. Replace them with a single `_EdgeLayer`
`QGraphicsItem` whose `boundingRect()` covers the scene and whose `paint()` draws **all**
edges in one pass (grouped by pen where possible), reading endpoints from the live node
positions. Highlighted edges (hover / list-selection) draw white and on top. Edge text
labels are drawn only for small graphs or for highlighted edges (unchanged budget logic).
Nodes stay as individual `_NodeItem`s because they need hit-testing, hover, and drag.

**Hover.** `_NodeItem.hoverEnterEvent` smoothly grows the node radius and asks the canvas
to enter a "focus" state for that node: incident edges + 1-hop neighbor nodes render at
full strength (neighbors keep their type color, edges go white); all other nodes/edges
drop to a dim opacity. `hoverLeaveEvent` restores. Implemented by the canvas setting an
opacity/paint flag per node + telling the edge layer which node is focused; no layout
change, no reheat.

**Drag.** On mouse press over a node, pin it and `reheat()`; while dragging, update its
pin to the cursor scene position each move so the web follows; on release, `unpin()` and
let it settle. (Replaces today's `ItemIsMovable` single-node move.)

**Zoom / pan** (pinch, wheel, hand-drag on empty canvas) are kept as-is and coexist with
the running sim.

**Selection from the list.** `GraphCanvas.highlight(subject, obj)` keeps working: it
enters focus state on those two nodes + their edge (same visual path as hover focus).

### 3.3 Node set change (orphans)

`GraphView.load_relationships` currently derives node names only from relationship
subjects/objects. It will instead pass **all entities** for the investigation (unique
by text) plus the relationships. `GraphCanvas.set_relationships` gains the full entity
list so orphan entities become nodes with no springs. Empty state (no entities at all)
is unchanged.

## 4. Rendering / theme

No theme change. Nodes keep entity-type colors (`entity_types.TYPE_COLORS`), the one
justified data-color exception; edges keep the grayscale confidence ramp; highlight is
white; background is the dot grid. The look stays Obsidian Monolith — the reference's
*motion and interaction* is what we adopt, executed in the existing visual system.

## 5. Headless / test safety

- `motion_enabled()` is `False` under `QT_QPA_PLATFORM=offscreen` (the gate). In that
  mode the canvas **does not start the timer**; it calls `sim.run_until_settled()` once
  and places nodes at the converged positions. Renders and existing regression tests
  (`tests/test_graph_view.py`: bounded layout, legible zoom) stay deterministic + green.
- Teardown: stop + drop the timer in `hideEvent` and at the start of
  `set_relationships` (before `scene.clear()`), and guard `sip.isdeleted(node)` in the
  frame callback — this file has had use-after-free segfaults from animations touching
  deleted `QGraphicsItem`s; the same discipline applies to the frame timer.
- Performance guard: if a case yields an extreme node count, cap the live simulation
  (run to convergence once, then freeze — no per-frame ticking) rather than drop frames.

## 6. Tests

**New — `tests/test_graph_physics.py` (pure, no Qt):**
- Two connected nodes converge toward `spring_length` (distance stabilizes).
- Two disconnected nodes repel apart (distance increases from a close start).
- A pinned node stays at its pin across many ticks; its neighbor still moves.
- `alpha` decays monotonically toward `alpha_target`; `tick()` eventually returns `False`.
- `reheat()` raises `alpha`; seeded init is deterministic (same seed → same positions).
- `run_until_settled` returns a bounded layout (finite, centered-ish extent).

**Updated — `tests/test_graph_view.py` (offscreen):**
- Bounded layout + legible zoom assertions still pass via the settled (no-timer) path.
- Orphan entities (no relationships) appear as nodes.
- Hover focus: focusing a node dims non-neighbors / keeps neighbors at full strength
  (assert via the paint-state flags, not pixels).
- Drag pins the node in the sim; release unpins.

**Gate:** `./scripts/check.sh` (ruff + mypy + offscreen pytest) stays green; expected new
count ≈ 113 + (physics + view tests).

## 7. Out of scope

Fully-monochrome graph, brand rename, dashboard stat panel, live model hot-swap. Not part
of this change.
