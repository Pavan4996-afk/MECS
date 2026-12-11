from __future__ import annotations

import html
import math

from PyQt6 import sip
from PyQt6.QtCore import (
    QEasingCurve,
    QPointF,
    QRectF,
    Qt,
    QThread,
    QTimer,
    QVariantAnimation,
    pyqtSignal,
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

from mecs.application.labels import humanize, humanize_upper
from mecs.application.services import Services
from mecs.domain.entities import Relationship
from mecs.ui.entity_types import TYPE_COLORS, type_for
from mecs.ui.graph_physics import ForceSimulation
from mecs.ui.widgets import heading, mark_primary, motion_enabled
from mecs.ui.worker import Worker

# Fit margins in scene units. Names print centred under each node, so leave
# more room left/right than above/below or long names clip at the edge.
_MARGIN_X, _MARGIN_Y = 160.0, 90.0
_STANDALONE_LABELS = frozenset({"PERSON", "ORG", "GPE", "LOC", "FAC", "NORP"})
_BG = QColor("#000000")
_GRID_DOT = QColor("#141414")
_NODE_FILL = QColor("#0a0a0a")
_INK = QColor("#e2e8f0")
_INK_MUTED = QColor("#666666")
_EDGE = QColor("#262626")
_EDGE_LABEL = QColor("#666666")
_ACCENT = QColor("#ffffff")

# Categorical entity palette (never hue-alone: every node carries its name label,
# and the legend pairs each color with its type name).
_TYPE_COLORS: dict[str, QColor] = {name: QColor(hex_) for name, hex_ in TYPE_COLORS.items()}


def _label_font(point_size: int) -> QFont:
    font = QFont()
    font.setFamilies(["SF Pro Text", "Helvetica Neue", "Segoe UI", "Arial"])
    font.setPointSize(point_size)
    return font


def _edge_color(confidence: float) -> QColor:
    """Achromatic confidence ramp: near-black for weak, bright silver for strong."""
    t = max(0.0, min(1.0, confidence))
    v = int(34 + (150 - 34) * t)
    return QColor(v, v, v)


def _node_radius(entity_type: str, degree: int) -> float:
    base = 6.0 if entity_type == "date" else 9.0
    return base + min(2.2 * math.sqrt(max(degree, 1)), 8.0)


def _dist_point_segment(
    px: float, py: float, x1: float, y1: float, x2: float, y2: float
) -> float:
    """Distance from point (px, py) to the segment (x1, y1)-(x2, y2)."""
    dx, dy = x2 - x1, y2 - y1
    length2 = dx * dx + dy * dy
    if length2 <= 1e-12:
        return math.hypot(px - x1, py - y1)
    t = max(0.0, min(1.0, ((px - x1) * dx + (py - y1) * dy) / length2))
    return math.hypot(px - (x1 + t * dx), py - (y1 + t * dy))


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


class _NodeItem(QGraphicsEllipseItem):
    def __init__(self, name: str, entity_type: str = "other", degree: int = 1) -> None:
        self.radius = _node_radius(entity_type, degree)
        super().__init__(-self.radius, -self.radius, 2 * self.radius, 2 * self.radius)
        self.name = name
        self.entity_type = entity_type
        self.edges: list[_Edge] = []
        self._color = _TYPE_COLORS.get(entity_type, _TYPE_COLORS["other"])
        self.setBrush(QBrush(_NODE_FILL))
        self.setPen(QPen(self._color, 2))
        self.setAcceptHoverEvents(True)
        self.setZValue(1)
        self._canvas: GraphCanvas | None = None

        # Label kept at constant screen size (ignores view zoom) and hidden by
        # default; revealed for hubs, on hover, and on selection so dense graphs
        # stay legible instead of collapsing into a wall of overlapping text.
        self._label_anchor = QGraphicsRectItem(0.0, 0.0, 0.0, 0.0, self)
        self._label_anchor.setPen(QPen(Qt.PenStyle.NoPen))
        self._label_anchor.setPos(0.0, self.radius + 2)
        self._label_anchor.setFlag(
            QGraphicsItem.GraphicsItemFlag.ItemIgnoresTransformations
        )
        self._label = QGraphicsSimpleTextItem(name, self._label_anchor)
        self._label.setBrush(QBrush(_INK_MUTED if entity_type == "date" else _INK))
        self._label.setFont(_label_font(10))
        rect = self._label.boundingRect()
        self._label.setPos(-rect.width() / 2, 2.0)
        self._label_pinned = False
        self._label_anchor.setVisible(False)

    def set_label_pinned(self, pinned: bool) -> None:
        self._label_pinned = pinned
        self._label_anchor.setVisible(pinned)

    def set_selected(self, on: bool) -> None:
        pen = QPen(_ACCENT if on else self._color, 3 if on else 2)
        self.setPen(pen)
        self.setZValue(3 if on else 1)
        self._label_anchor.setVisible(on or self._label_pinned)
        if on:
            self._label.setBrush(QBrush(QColor("#dbe9ff")))
        else:
            self._label.setBrush(
                QBrush(_INK_MUTED if self.entity_type == "date" else _INK)
            )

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
            highlighted = self._canvas._edge_highlighted(edge)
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


class GraphCanvas(QGraphicsView):
    """Native knowledge-graph canvas: dot-grid ground, typed nodes, quiet edges."""

    edge_clicked = pyqtSignal(str, str)  # (subject, object) of the clicked edge

    _LABEL_BUDGET = 14  # show edge labels only while the graph is small enough to read
    _MIN_FIT_SCALE = 0.30  # never zoom out past this — nodes must stay visible
    _MAX_FIT_SCALE = 1.30  # small graphs shouldn't blow up to fill the canvas
    _EDGE_HIT_PX = 8.0  # device-pixel tolerance for clicking an edge line

    def __init__(self) -> None:
        super().__init__()
        self._scene = QGraphicsScene()
        self.setScene(self._scene)
        self.setRenderHint(QPainter.RenderHint.Antialiasing)
        self.setRenderHint(QPainter.RenderHint.TextAntialiasing)
        self.setBackgroundBrush(QBrush(_BG))
        self.setDragMode(QGraphicsView.DragMode.NoDrag)
        self.setFrameShape(QGraphicsView.Shape.NoFrame)
        # Pan by dragging and zoom with the wheel; scrollbars only add clutter.
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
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
        self._focus_center: str | None = None
        self._focus_pair: tuple[str, str] | None = None
        self._drag_name: str | None = None
        self._needs_fit = False
        self._fit_rect: QRectF | None = None
        self._zoom_anim: QVariantAnimation | None = None
        self._zoom_prev: float = 1.0
        self._timer = QTimer(self)
        self._timer.setInterval(16)
        self._timer.timeout.connect(self._on_frame)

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
        self._grow_scene_rect()
        if not hot and self._drag_name is None:
            self._stop_timer()

    def _nodes_rect(self) -> QRectF | None:
        alive = [n for n in self._nodes.values() if not sip.isdeleted(n)]
        if not alive:
            return None
        xs = [n.pos().x() for n in alive]
        ys = [n.pos().y() for n in alive]
        return QRectF(
            min(xs) - _MARGIN_X,
            min(ys) - _MARGIN_Y,
            (max(xs) - min(xs)) + 2 * _MARGIN_X,
            (max(ys) - min(ys)) + 2 * _MARGIN_Y,
        )

    def _grow_scene_rect(self) -> None:
        """Grow (never shrink) the scene so dragged nodes stay reachable by
        panning — the view itself is never moved for the user."""
        nodes_rect = self._nodes_rect()
        if nodes_rect is None:
            return
        rect = self._scene.sceneRect()
        if not rect.contains(nodes_rect):
            self._scene.setSceneRect(rect.united(nodes_rect))

    def _neighbors_of(self, name: str) -> set[str]:
        focus = {name}
        for edge in self._edges:
            if edge.src.name == name:
                focus.add(edge.dst.name)
            elif edge.dst.name == name:
                focus.add(edge.src.name)
        return focus

    def _edge_highlighted(self, edge: _Edge) -> bool:
        """Only a node's OWN relations light up — never the edges that merely
        run between its neighbors (on a dense case those lit the whole map)."""
        if self._focus_center is not None:
            return (
                edge.src.name == self._focus_center
                or edge.dst.name == self._focus_center
            )
        if self._focus_pair is not None:
            return {edge.src.name, edge.dst.name} == set(self._focus_pair)
        return False

    def _enter_focus(self, name: str) -> None:
        focus = self._neighbors_of(name)
        self._focus = focus
        self._focus_center = name
        self._focus_pair = None
        for node_name, node in self._nodes.items():
            in_focus = node_name in focus
            node.setOpacity(1.0 if in_focus else _EDGE_DIM)
            node.set_enlarged(node_name == name)
        if self._edge_layer is not None:
            self._edge_layer.update()

    def _exit_focus(self) -> None:
        self._focus = None
        self._focus_center = None
        self._focus_pair = None
        for node in self._nodes.values():
            node.setOpacity(1.0)
            node.set_enlarged(False)
            node.set_selected(False)
        if self._edge_layer is not None:
            self._edge_layer.update()

    def _node_name_under(self, view_pos) -> str | None:
        item = self.itemAt(view_pos)
        while item is not None:
            if isinstance(item, _NodeItem):
                return item.name
            item = item.parentItem()
        return None

    def _edge_at(self, view_pos) -> _Edge | None:
        """The edge whose line passes within the click tolerance, if any."""
        if not self._edges:
            return None
        scene_pt = self.mapToScene(view_pos)
        scale = self.transform().m11()
        tolerance = self._EDGE_HIT_PX / max(scale, 0.05)
        best: _Edge | None = None
        best_dist = tolerance
        for edge in self._edges:
            p1 = edge.src.pos()
            p2 = edge.dst.pos()
            dist = _dist_point_segment(
                scene_pt.x(), scene_pt.y(), p1.x(), p1.y(), p2.x(), p2.y()
            )
            if dist <= best_dist:
                best, best_dist = edge, dist
        return best

    def mousePressEvent(self, event):  # noqa: N802
        name = None if event is None else self._node_name_under(event.pos())
        if name is not None and self._sim is not None:
            self.setDragMode(QGraphicsView.DragMode.NoDrag)
            self._drag_name = name
            scene_pt = self.mapToScene(event.pos())
            self._sim.pin(self._index[name], scene_pt.x(), scene_pt.y())
            self._sim.reheat(0.6)
            self._start_timer()
            super().mousePressEvent(event)
            return
        edge = None if event is None else self._edge_at(event.pos())
        if edge is not None:
            # Clicking a line selects that relationship: the edge lights up,
            # its two endpoint nodes highlight, and the signal lets the view
            # surface the evidence behind it.
            self.setDragMode(QGraphicsView.DragMode.NoDrag)
            self.highlight(edge.src.name, edge.dst.name)
            self.edge_clicked.emit(edge.src.name, edge.dst.name)
            return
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
            # The node STAYS pinned where the user dropped it — the shape they
            # arranged is theirs to keep. The web settles around the new spot.
            self._drag_name = None
            self._sim.reheat(0.3)
            self._start_timer()
        super().mouseReleaseEvent(event)

    def _fit_with_clamp(self, rect: QRectF) -> None:
        """Fit the scene, but keep the zoom within a legible range."""
        self.fitInView(rect, Qt.AspectRatioMode.KeepAspectRatio)
        scale = self.transform().m11()
        if scale <= 0:
            return
        if scale < self._MIN_FIT_SCALE:
            factor = self._MIN_FIT_SCALE / scale
        elif scale > self._MAX_FIT_SCALE:
            factor = self._MAX_FIT_SCALE / scale
        else:
            return
        self.scale(factor, factor)
        self.centerOn(rect.center())

    def drawBackground(self, painter: QPainter | None, rect: QRectF) -> None:  # noqa: N802
        super().drawBackground(painter, rect)
        if painter is None:
            return
        step = 28
        painter.setPen(QPen(_GRID_DOT, 1.4))
        x = int(rect.left()) - int(rect.left()) % step
        while x < rect.right():
            y = int(rect.top()) - int(rect.top()) % step
            while y < rect.bottom():
                painter.drawPoint(x, y)
                y += step
            x += step

    def _show_empty_state(self) -> None:
        message = QGraphicsSimpleTextItem(
            "No relationships yet — Discover relationships builds the graph."
        )
        message.setBrush(QBrush(_INK_MUTED))
        message.setFont(_label_font(11))
        rect = message.boundingRect()
        message.setPos(-rect.width() / 2, -rect.height() / 2)
        self._scene.addItem(message)
        self._scene.setSceneRect(QRectF(-320, -160, 640, 320))
        self.resetTransform()
        self.centerOn(0, 0)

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
        self._focus_center = None
        self._focus_pair = None
        self._drag_name = None
        labels = entity_labels or {}
        names: list[str] = []
        for rel in relationships:
            for name in (rel.subject, rel.object):
                if name not in names:
                    names.append(name)
        # Unconnected people, organisations and places still show; unconnected
        # dates, amounts and counts are clutter (they live on the Timeline).
        for name, label in labels.items():
            if name not in names and label in _STANDALONE_LABELS:
                names.append(name)
        if not names:
            self._sim = None
            self._fit_rect = None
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

        for i, name in enumerate(names):
            node = _NodeItem(name, types[i], degree[name])
            node._canvas = self
            node.setPos(float(self._sim.pos[i, 0]), float(self._sim.pos[i, 1]))
            # Every node carries its own always-visible name — no anonymous dots.
            node.set_label_pinned(True)
            self._scene.addItem(node)
            self._nodes[name] = node
        labelled: set[frozenset[str]] = set()
        for rel in relationships:
            src = self._nodes.get(rel.subject)
            dst = self._nodes.get(rel.object)
            if src is not None and dst is not None and src is not dst:
                # Two links between the same pair share one line: label only the
                # first (strongest) so the labels don't print on top of each other.
                pair = frozenset((rel.subject, rel.object))
                self._edges.append(
                    _Edge(
                        self._scene, src, dst, humanize(rel.relation),
                        rel.confidence, show_edge_labels and pair not in labelled,
                    )
                )
                labelled.add(pair)

        xs = final[:, 0]
        ys = final[:, 1]
        rect = QRectF(
            float(xs.min()) - _MARGIN_X,
            float(ys.min()) - _MARGIN_Y,
            float(xs.max() - xs.min()) + 2 * _MARGIN_X,
            float(ys.max() - ys.min()) + 2 * _MARGIN_Y,
        )
        self._fit_rect = rect  # the settled layout, for a deferred fit
        # Generous scene margin: the user can pan freely and park dragged
        # nodes wherever they like without the view snapping back.
        self._scene.setSceneRect(rect.adjusted(-400, -400, 400, 400))
        self._fit_with_clamp(rect)
        # If the tab is hidden right now the viewport size is meaningless —
        # defer the one real fit to the next showEvent.
        self._needs_fit = not self.isVisible()

        if motion_enabled():
            self._start_timer()
        else:
            self._apply_positions()

    def showEvent(self, event):  # noqa: N802
        super().showEvent(event)
        # Fit ONCE per data load (the load may have happened while the tab was
        # hidden, when the viewport had no meaningful size). After that the
        # pan/zoom belongs to the user — switching tabs never resets it.
        if not self._needs_fit:
            return
        # Frame the settled layout, not the nodes' mid-animation positions.
        rect = self._fit_rect or self._nodes_rect()
        if rect is not None:
            self._scene.setSceneRect(rect.adjusted(-400, -400, 400, 400))
            self._fit_with_clamp(rect)
            self._needs_fit = False

    def hideEvent(self, event):  # noqa: N802
        self._stop_timer()
        if self._zoom_anim is not None:
            self._zoom_anim.stop()
            self._zoom_anim = None
        super().hideEvent(event)

    def highlight(self, subject: str, obj: str) -> None:
        """Emphasize the two endpoint nodes + their edge; dim the rest."""
        focus = {subject, obj}
        self._focus = focus
        self._focus_center = None
        self._focus_pair = (subject, obj)
        for name, node in self._nodes.items():
            in_focus = name in focus
            node.setOpacity(1.0 if in_focus else _EDGE_DIM)
            node.set_selected(in_focus)
        if self._edge_layer is not None:
            self._edge_layer.update()

    # ---- zoom (trackpad pinch + wheel), correct direction, smooth ---------- #
    _MIN_ZOOM = 0.20
    _MAX_ZOOM = 4.0

    def _apply_zoom(self, factor: float) -> None:
        """Scale by ``factor`` about the cursor, clamped to a sane range."""
        current = self.transform().m11()
        target = current * factor
        if target < self._MIN_ZOOM:
            factor = self._MIN_ZOOM / current
        elif target > self._MAX_ZOOM:
            factor = self._MAX_ZOOM / current
        if abs(factor - 1.0) > 1e-4:
            self.scale(factor, factor)

    def event(self, event):  # noqa: N802
        # macOS trackpad pinch arrives as a native zoom gesture, not a wheel
        # event. value() > 0 means pinch-open = zoom IN (fixes the previously
        # inverted/unhandled pinch that zoomed the wrong way).
        if isinstance(event, QNativeGestureEvent):
            if event.gestureType() == Qt.NativeGestureType.ZoomNativeGesture:
                self._apply_zoom(1.0 + event.value())
                return True
        return super().event(event)

    def wheelEvent(self, event):  # noqa: N802
        # Mouse wheel / two-finger scroll → smooth stepped zoom. Respect the
        # OS natural-scroll setting so the direction always matches intent:
        # scroll up / away = zoom in.
        delta = event.angleDelta().y()
        if event.inverted():
            delta = -delta
        if delta == 0:
            return
        self._smooth_zoom(1.18 if delta > 0 else 1 / 1.18)

    def _smooth_zoom(self, factor: float) -> None:
        """Animate a single zoom step for fluidity (≈130ms, ease-out)."""
        if not motion_enabled():
            self._apply_zoom(factor)
            return
        if self._zoom_anim is not None:
            self._zoom_anim.stop()
        self._zoom_prev = 1.0
        anim = QVariantAnimation(self)
        anim.setStartValue(1.0)
        anim.setEndValue(factor)
        anim.setDuration(130)
        anim.setEasingCurve(QEasingCurve.Type.OutQuart)
        anim.valueChanged.connect(self._on_zoom_tick)
        anim.finished.connect(lambda: setattr(self, "_zoom_anim", None))
        self._zoom_anim = anim
        anim.start(QVariantAnimation.DeletionPolicy.DeleteWhenStopped)

    def _on_zoom_tick(self, value: float) -> None:
        if self._zoom_prev:
            self._apply_zoom(value / self._zoom_prev)
        self._zoom_prev = value


def _legend_row() -> QWidget:
    row = QWidget()
    row.setObjectName("legend")
    layout = QHBoxLayout(row)
    layout.setContentsMargins(2, 4, 2, 0)
    layout.setSpacing(14)
    for type_name in ("person", "organization", "place", "money", "event", "date"):
        color = _TYPE_COLORS[type_name].name()
        dot = QLabel(f'<span style="color:{color}">●</span> {type_name}')
        dot.setProperty("role", "legend")
        layout.addWidget(dot)
    layout.addStretch(1)
    return row


def _inspector_html(rel: Relationship) -> str:
    subject = html.escape(rel.subject)
    relation = html.escape(humanize(rel.relation))
    obj = html.escape(rel.object)
    parts = [
        f'<p style="margin:0;"><span style="color:#ffffff; font-weight:700;">{subject}</span>'
        f' <span style="color:#888888;">&gt; {relation} &gt;</span>'
        f' <span style="color:#ffffff; font-weight:700;">{obj}</span></p>',
        f'<p style="margin:8px 0 0 0; color:#666666; letter-spacing:1px;">COMBINED CONFIDENCE'
        f' <span style="color:#e2e8f0;">{rel.confidence:.2f}</span></p>',
    ]
    for ev in rel.evidence:
        parts.append(
            f'<p style="margin:14px 0 0 0;">'
            f'<span style="color:#e2e8f0; font-weight:600; letter-spacing:1px;">'
            f"{html.escape(humanize_upper(ev.algorithm))}</span>"
            f' <span style="color:#666666;">{ev.confidence:.2f}</span><br/>'
            f'<span style="color:#a3a3a3;">{html.escape(ev.detail)}</span></p>'
        )
    return "".join(parts)


class GraphView(QWidget):
    def __init__(self, services: Services) -> None:
        super().__init__()
        self._services = services
        self._relationships: list[Relationship] = []
        self._current_investigation_id: int | None = None
        self._thread: QThread | None = None
        self._worker: Worker | None = None

        self.discover_btn = mark_primary(QPushButton("DISCOVER RELATIONSHIPS"))
        self.discover_btn.setEnabled(False)
        self.discover_btn.clicked.connect(self._on_discover)

        self.canvas = GraphCanvas()
        self.canvas.edge_clicked.connect(self._on_edge_clicked)

        center_header = QHBoxLayout()
        center_header.addWidget(heading("Knowledge graph"))
        center_header.addStretch(1)
        center_header.addWidget(self.discover_btn)

        center = QVBoxLayout()
        center.setSpacing(6)
        center.addLayout(center_header)
        center.addWidget(self.canvas, stretch=1)
        center.addWidget(_legend_row())
        center_box = QWidget()
        center_box.setLayout(center)

        self.relationship_list = QListWidget()
        self.relationship_list.setWordWrap(True)  # whole relationship, no "…"
        self.relationship_list.setHorizontalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAlwaysOff
        )
        self.relationship_list.currentRowChanged.connect(self._on_relationship_selected)
        self.inspector = QTextEdit()
        self.inspector.setReadOnly(True)
        self.inspector.setObjectName("inspector")
        self.inspector.setPlaceholderText(
            "Select a relationship to see why."
        )

        self.rel_heading = heading("Relationships")

        right = QVBoxLayout()
        right.setSpacing(10)
        right.addWidget(self.rel_heading)
        right.addWidget(self.relationship_list, stretch=1)
        right.addWidget(heading("Why this edge exists"))
        right.addWidget(self.inspector, stretch=1)
        right_box = QWidget()
        right_box.setLayout(right)
        right_box.setFixedWidth(360)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(18, 16, 18, 16)
        layout.setSpacing(16)
        layout.addWidget(center_box, stretch=1)
        layout.addWidget(right_box)

    def set_investigation(self, investigation_id: int | None) -> None:
        if investigation_id is None:
            self._current_investigation_id = None
            self._relationships = []
            self.relationship_list.clear()
            self.inspector.clear()
            self.discover_btn.setEnabled(False)
            self.canvas.set_relationships([])
            return
        self.load_relationships(investigation_id)

    def discover_for(self, investigation_id: int) -> None:
        self._services.discover_relationships(investigation_id)

    def _entity_labels(self, investigation_id: int) -> dict[str, str]:
        return {
            entity.text: entity.label
            for entity in self._services.list_entities(investigation_id)
        }

    def load_relationships(self, investigation_id: int) -> None:
        self._current_investigation_id = investigation_id
        if self._thread is None:
            self.discover_btn.setEnabled(True)
        self._relationships = self._services.list_relationships(investigation_id)
        count = len(self._relationships)
        self.rel_heading.setText(f"RELATIONSHIPS · {count}" if count else "RELATIONSHIPS")
        self.relationship_list.clear()
        for rel in self._relationships:
            text = f"{rel.subject} → {humanize(rel.relation)} → {rel.object}"
            item = QListWidgetItem(text)
            item.setToolTip(f"{text}\nconfidence {rel.confidence:.2f}")
            self.relationship_list.addItem(item)
        self.inspector.clear()
        self.canvas.set_relationships(
            self._relationships, self._entity_labels(investigation_id)
        )

    def _on_discover(self) -> None:
        """Run the engine on a worker thread so the console stays responsive."""
        investigation_id = self._current_investigation_id
        if investigation_id is None or self._thread is not None:
            return
        docs = self._services.discover_relationships.gather_docs(investigation_id)
        self.discover_btn.setEnabled(False)
        self.discover_btn.setText("ANALYZING EVIDENCE…")
        self._thread = QThread()
        self._worker = Worker(
            lambda: self._services.discover_relationships.compute(docs, investigation_id)
        )
        self._worker.moveToThread(self._thread)
        self._thread.started.connect(self._worker.run)
        self._worker.finished.connect(self._on_discover_finished)
        self._worker.failed.connect(self._on_discover_failed)
        self._thread.start()

    def _cleanup_thread(self) -> None:
        if self._thread is not None:
            self._thread.quit()
            self._thread.wait()
            self._thread = None
        self._worker = None
        self.discover_btn.setText("DISCOVER RELATIONSHIPS")
        self.discover_btn.setEnabled(self._current_investigation_id is not None)

    def _on_discover_finished(self, relationships: object) -> None:
        investigation_id = self._current_investigation_id
        self._cleanup_thread()
        if investigation_id is not None and isinstance(relationships, list):
            self._services.discover_relationships.persist(investigation_id, relationships)
            self.load_relationships(investigation_id)

    def _on_discover_failed(self, message: str) -> None:
        self._cleanup_thread()
        self.inspector.setPlainText(f"Discovery failed: {message}")

    def _on_relationship_selected(self, row: int) -> None:
        if 0 <= row < len(self._relationships):
            rel = self._relationships[row]
            self.canvas.highlight(rel.subject, rel.object)
            self.inspector.setHtml(_inspector_html(rel))

    def _on_edge_clicked(self, subject: str, obj: str) -> None:
        """Clicking a line in the graph selects that relationship in the list,
        which surfaces the evidence behind the edge in the inspector."""
        for row, rel in enumerate(self._relationships):
            if {rel.subject, rel.object} == {subject, obj}:
                self.relationship_list.setCurrentRow(row)
                return
