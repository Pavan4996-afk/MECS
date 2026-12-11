from __future__ import annotations

from typing import Any

import numpy as np


class ForceSimulation:
    """Continuous force-directed layout (pure numpy, no Qt).

    Nodes repel each other, edges act as springs pulling endpoints toward
    ``spring_length``, a weak gravity keeps the cloud centred, and a global
    ``alpha`` (energy) decays toward ``alpha_target`` so the graph settles.
    Unconnected ("orphan") nodes have no spring; they get a stronger gravity
    (``orphan_gravity``) so repulsion parks them in a tight ring just outside
    the cluster instead of drifting into the far distance — the graph's
    bounding box stays compact enough to frame and center.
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
        orphan_gravity: float = 0.16,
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
        self.orphan_gravity = orphan_gravity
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
        self._ei: Any = np.array([e[0] for e in clean], dtype=np.int64)
        self._ej: Any = np.array([e[1] for e in clean], dtype=np.int64)

        degree = np.zeros(n, dtype=np.int64)
        for i, j in clean:
            degree[i] += 1
            degree[j] += 1
        self._gravity: Any = np.where(degree == 0, orphan_gravity, gravity)
        self._connected: Any = degree > 0

        rng = np.random.default_rng(seed)
        self.pos: Any = np.zeros((n, 2), dtype=np.float64)
        if n:
            radius = max(30.0, 30.0 * float(np.sqrt(n)))
            angles: Any = np.linspace(0.0, 2.0 * np.pi, n, endpoint=False)
            # Shuffle the seed angles (deterministically): orphans arrive
            # grouped at the end of the node list, and consecutive seed
            # angles would launch them off one side as a bloc — dragging the
            # connected cluster into the opposite corner of the frame.
            rng.shuffle(angles)
            self.pos[:, 0] = radius * np.cos(angles) + rng.uniform(-8.0, 8.0, n)
            self.pos[:, 1] = radius * np.sin(angles) + rng.uniform(-8.0, 8.0, n)
        self.vel: Any = np.zeros((n, 2), dtype=np.float64)
        self.pinned: dict[int, tuple[float, float]] = {}

    def _compute_forces(self) -> Any:
        force: Any = np.zeros((self.n, 2), dtype=np.float64)
        if self.n == 0:
            return force
        # Repulsion: every node pushes every other away (1/dist falloff).
        diff: Any = self.pos[:, None, :] - self.pos[None, :, :]  # (n, n, 2)
        dist2: Any = np.sum(diff * diff, axis=2) + 1e-6
        inv: Any = self.repulsion / dist2
        np.fill_diagonal(inv, 0.0)
        force += np.einsum("ij,ijk->ik", inv, diff)
        # Springs: pull each edge's endpoints toward spring_length.
        if self._ei.size > 0:
            d: Any = self.pos[self._ei] - self.pos[self._ej]
            dist: Any = np.sqrt(np.sum(d * d, axis=1)) + 1e-6
            disp: Any = (self.spring_strength * (dist - self.spring_length) / dist)[:, None]
            fe: Any = disp * d
            np.add.at(force, self._ei, -fe)
            np.add.at(force, self._ej, fe)
        # Gravity: gentle pull toward the CONNECTED cluster's centroid, not a
        # fixed origin — the cluster drifts before alpha decays, and anchoring
        # gravity to the origin left orphans ringing an empty spot while the
        # cluster sat off to one side. Orphans get stronger gravity so they
        # ring the cluster tightly instead of flying far away.
        if bool(self._connected.any()):
            center: Any = self.pos[self._connected].mean(axis=0)
        else:
            center = self.pos.mean(axis=0)
        force += -self._gravity[:, None] * (self.pos - center)
        return force

    def tick(self) -> bool:
        if self.n:
            force: Any = self._compute_forces()
            self.vel = (self.vel + force * self.alpha) * self.damping
            speed: Any = np.sqrt(np.sum(self.vel * self.vel, axis=1))
            fast: Any = speed > self.max_velocity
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
