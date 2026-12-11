from pathlib import Path

import mecs.app as app_mod
from mecs.domain.entities import Entity
from mecs.infrastructure.db import Base, create_db_engine, make_session_factory
from mecs.infrastructure.repositories import SqlAlchemyEntityRepository
from mecs.ui.graph_view import GraphCanvas, GraphView


class FakeEmbedder:
    def encode(self, texts: list[str]) -> list[list[float]]:
        return [[0.0, 0.0, 0.0] for _ in texts]


def test_graph_canvas_zoom_stays_legible(qtbot):
    from mecs.domain.entities import Relationship, RelationshipEvidence

    canvas = GraphCanvas()
    qtbot.addWidget(canvas)
    canvas.resize(1000, 700)
    rels = [
        Relationship(
            None, 1, f"P{i}", "contacted", f"P{(i + 1) % 30}", 0.7,
            [RelationshipEvidence("rule", 0.8, "x")],
        )
        for i in range(30)
    ]
    canvas.set_relationships(rels, {})
    zoom = canvas.transform().m11()
    assert canvas._MIN_FIT_SCALE - 0.01 <= zoom <= canvas._MAX_FIT_SCALE + 0.01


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


def _canvas_with_full_triangle(qtbot):
    """A-B, B-C and A-C are all connected; D is an orphan."""
    from mecs.domain.entities import Relationship, RelationshipEvidence

    canvas = GraphCanvas()
    qtbot.addWidget(canvas)
    canvas.resize(900, 700)
    rels = [
        Relationship(None, 1, "A", "contacted", "B", 0.7,
                     [RelationshipEvidence("rule", 0.8, "x")]),
        Relationship(None, 1, "B", "contacted", "C", 0.7,
                     [RelationshipEvidence("rule", 0.8, "x")]),
        Relationship(None, 1, "A", "contacted", "C", 0.7,
                     [RelationshipEvidence("rule", 0.8, "x")]),
    ]
    labels = {"A": "PERSON", "B": "PERSON", "C": "PERSON", "D": "ORG"}
    canvas.set_relationships(rels, labels)
    return canvas


def _edge_between(canvas, a, b):
    for edge in canvas._edges:
        if {edge.src.name, edge.dst.name} == {a, b}:
            return edge
    raise AssertionError(f"no edge between {a} and {b}")


def test_hover_highlights_only_incident_edges(qtbot):
    """Regression: hovering a node must light ONLY its own relations.

    The old rule highlighted any edge whose two endpoints were in the focus set,
    so hovering a hub lit the edges between its neighbors too — on a dense
    case the entire map lit up.
    """
    canvas = _canvas_with_full_triangle(qtbot)
    canvas._enter_focus("B")
    assert canvas._edge_highlighted(_edge_between(canvas, "A", "B"))
    assert canvas._edge_highlighted(_edge_between(canvas, "B", "C"))
    # A-C connects two of B's neighbors but is NOT one of B's relations.
    assert not canvas._edge_highlighted(_edge_between(canvas, "A", "C"))
    canvas._exit_focus()
    assert not canvas._edge_highlighted(_edge_between(canvas, "A", "B"))


def test_pair_highlight_lights_only_that_edge(qtbot):
    canvas = _canvas_with_full_triangle(qtbot)
    canvas.highlight("A", "B")
    assert canvas._edge_highlighted(_edge_between(canvas, "A", "B"))
    assert not canvas._edge_highlighted(_edge_between(canvas, "B", "C"))
    assert not canvas._edge_highlighted(_edge_between(canvas, "A", "C"))
    # Both endpoint nodes emphasized, everything else dimmed.
    assert canvas._nodes["A"].opacity() == 1.0
    assert canvas._nodes["B"].opacity() == 1.0
    assert canvas._nodes["C"].opacity() < 1.0


def test_click_on_edge_selects_pair(qtbot):
    from PyQt6.QtCore import QPointF, Qt
    from PyQt6.QtGui import QMouseEvent

    canvas = _canvas_with_triangle(qtbot)
    canvas.show()
    qtbot.waitExposed(canvas)
    edge = _edge_between(canvas, "A", "B")
    mid_scene = (edge.src.pos() + edge.dst.pos()) / 2
    view_pt = canvas.mapFromScene(mid_scene)

    clicked: list[tuple[str, str]] = []
    canvas.edge_clicked.connect(lambda s, o: clicked.append((s, o)))
    event = QMouseEvent(
        QMouseEvent.Type.MouseButtonPress, QPointF(view_pt),
        Qt.MouseButton.LeftButton, Qt.MouseButton.LeftButton,
        Qt.KeyboardModifier.NoModifier,
    )
    canvas.mousePressEvent(event)
    assert clicked == [("A", "B")]
    assert canvas._drag_name is None  # an edge click is not a node drag


def test_every_node_shows_its_name(qtbot):
    """Every node carries its own always-visible name label — no anonymous
    dots (labels used to be reserved for hubs and hover)."""
    canvas = _canvas_with_triangle(qtbot)
    for name, node in canvas._nodes.items():
        assert node._label_anchor.isVisible(), f"node {name} has no visible label"


def test_view_position_persists_across_tab_switches(qtbot):
    """Leaving and reopening the Graph tab must NOT reset the user's pan/zoom
    — only the FIRST show after new data fits the view."""
    canvas = _canvas_with_triangle(qtbot)
    canvas.show()
    qtbot.waitExposed(canvas)
    # The user pans somewhere deliberate…
    canvas.centerOn(400.0, 300.0)
    before = canvas.mapToScene(canvas.viewport().rect().center())
    # …switches to another tab and back.
    canvas.hide()
    canvas.show()
    after = canvas.mapToScene(canvas.viewport().rect().center())
    assert abs(after.x() - before.x()) < 2.0
    assert abs(after.y() - before.y()) < 2.0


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
    # The node STAYS pinned where the user dropped it — the layout they
    # arranged must not spring back (the web settles around it instead).
    assert canvas._index["A"] in canvas._sim.pinned
    dropped = canvas.mapToScene(target)
    for _ in range(80):
        canvas._sim.tick()
    held = canvas._sim.pos[canvas._index["A"]]
    assert abs(float(held[0]) - dropped.x()) < 1e-6
    assert abs(float(held[1]) - dropped.y()) < 1e-6


def test_graph_view_discovers_and_inspects(tmp_path: Path, qtbot):
    engine = create_db_engine(f"sqlite:///{tmp_path / 't.sqlite'}")
    Base.metadata.create_all(engine)
    session = make_session_factory(engine)()
    entity_repo = SqlAlchemyEntityRepository(session)
    services = app_mod._services_on_session(session, embedder=FakeEmbedder())

    view = GraphView(services)
    qtbot.addWidget(view)

    inv = services.create_investigation("Case 1")
    text = "Reyes, a director at Vantage Holdings, signed the deal."
    f = tmp_path / "memo.txt"
    f.write_text(text, encoding="utf-8")
    ev = services.import_evidence(inv.id, f)
    entity_repo.add_many(
        [
            Entity(None, inv.id, ev.id, "Reyes", "PERSON",
                   text.index("Reyes"), text.index("Reyes") + 5),
            Entity(None, inv.id, ev.id, "Vantage Holdings", "ORG",
                   text.index("Vantage"), text.index("Vantage") + 16),
        ]
    )

    view.discover_for(inv.id)
    view.load_relationships(inv.id)
    assert view.relationship_list.count() >= 1

    view.relationship_list.setCurrentRow(0)
    assert "CONFIDENCE" in view.inspector.toPlainText().upper()


def test_relationship_list_and_inspector_use_plain_english(tmp_path, qtbot):
    from mecs.domain.entities import Relationship, RelationshipEvidence
    from mecs.ui.graph_view import _inspector_html

    rel = Relationship(
        None, 1, "Reyes", "transacted_with", "Arden LLC", 0.8,
        [RelationshipEvidence("cooccurrence", 0.8, "seen together")],
    )
    html_text = _inspector_html(rel)
    assert "Transacted with" in html_text
    assert "transacted_with" not in html_text
    assert "COMBINED CONFIDENCE" in html_text and "COMBINED_CONFIDENCE" not in html_text
    assert "CO-OCCURRENCE" in html_text  # algorithm line humanized (upper)
