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
    # Same gravity for the springless pair so the comparison isolates the
    # spring force (orphan_gravity would otherwise pull the free pair inward).
    free = ForceSimulation(2, [], orphan_gravity=0.02)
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


def test_orphans_stay_near_the_cluster():
    """Orphans (no springs) must ring the cluster, not fly to the horizon —
    a huge bounding box makes the view zoom out and off-center."""
    count = 8  # nodes 0..5 connected in a ring; 6 and 7 are orphans
    edges = [(i, (i + 1) % 6) for i in range(6)]
    contained = ForceSimulation(count, edges)
    loose = ForceSimulation(count, edges, orphan_gravity=0.02)  # old behavior
    contained.run_until_settled()
    loose.run_until_settled()

    def orphan_radius(sim):
        # Distance from the CONNECTED cluster's centroid — gravity anchors
        # to it, so that is where the orphan ring forms.
        cx = sum(sim.pos[i, 0] for i in range(6)) / 6
        cy = sum(sim.pos[i, 1] for i in range(6)) / 6
        return max(
            math.hypot(sim.pos[i, 0] - cx, sim.pos[i, 1] - cy) for i in (6, 7)
        )

    assert orphan_radius(contained) < orphan_radius(loose) * 0.7
    assert orphan_radius(contained) < 600.0


def test_connected_cluster_sits_near_frame_center():
    """The view frames the full bounding box, so the connected cluster must
    sit near the bbox center — orphans launched off one side used to drag
    the frame and shove the cluster into a corner ("graph at the bottom")."""
    edges = [(i, (i + 1) % 13) for i in range(13)] + [(0, 5), (2, 9), (4, 11)]
    sim = ForceSimulation(17, edges)  # 13 connected + 4 orphans at the end
    sim.run_until_settled()
    pos = sim.positions()
    connected = pos[:13]
    cx = sum(p[0] for p in connected) / len(connected)
    cy = sum(p[1] for p in connected) / len(connected)
    xs = [p[0] for p in pos]
    ys = [p[1] for p in pos]
    bx, by = (min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2
    half_diag = math.hypot(max(xs) - min(xs), max(ys) - min(ys)) / 2
    assert math.hypot(cx - bx, cy - by) < 0.3 * half_diag
