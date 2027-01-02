"""Curved surfaces, and the plates, rivets and blocks that dress them.

A surface is a function of (u, v), both 0 to 1, that returns points in metres.
Hulls, wings and fan blades share the same dressing because of that.
"""

import math

import bpy
import numpy as np

STEP = 1e-3


def smooth(table, u):
    """Interpolate station rows with a cubic. Column 0 is the position."""
    table = np.asarray(table, dtype=float)
    where, values = table[:, 0], table[:, 1:]
    slopes = np.gradient(values, where, axis=0)

    at = where[0] + (where[-1] - where[0]) * np.asarray(u, dtype=float)
    row = np.clip(np.searchsorted(where, at) - 1, 0, len(where) - 2)
    width = where[row + 1] - where[row]
    t = ((at - where[row]) / width)[..., None]
    width = width[..., None]
    curve = (
        (2 * t**3 - 3 * t**2 + 1) * values[row]
        + (t**3 - 2 * t**2 + t) * width * slopes[row]
        + (3 * t**2 - 2 * t**3) * values[row + 1]
        + (t**3 - t**2) * width * slopes[row + 1]
    )
    return at, curve


def body(stations, center=0.0):
    """A hull along Y. Rows give y, width, height, middle z and squareness.

    v runs from the belly (0) up the +X side to the spine (0.5) and back.
    """

    def surface(u, v):
        y, row = smooth(stations, u)
        angle = 2 * math.pi * np.asarray(v) - math.pi / 2
        bend = 2 / row[..., 3]
        across = np.sign(np.cos(angle)) * np.abs(np.cos(angle)) ** bend
        up = np.sign(np.sin(angle)) * np.abs(np.sin(angle)) ** bend
        x = center + row[..., 0] / 2 * across
        return np.stack([x, y, row[..., 2] + row[..., 1] / 2 * up], axis=-1)

    return surface


def airfoil(stations):
    """A wing along X. Rows give x, leading y, trailing y, z and thickness.

    v runs from the trailing edge under the wing to the nose (0.5) and back.
    """

    def surface(u, v):
        x, row = smooth(stations, u)
        v = np.asarray(v)
        chord = (1 + np.cos(2 * math.pi * v)) / 2
        half = 1.45 * np.sqrt(chord) * (1 - chord) + 0.16 * chord
        side = np.where(v < 0.5, -1, 1)
        y = row[..., 0] + (row[..., 1] - row[..., 0]) * chord
        z = row[..., 2] + side * half * row[..., 3]
        return np.stack([x, y, z], axis=-1)

    return surface


def normals(surface, u, v):
    low_u, high_u = np.clip(u - STEP, 0, 1), np.clip(u + STEP, 0, 1)
    along = surface(high_u, v) - surface(low_u, v)
    around = surface(u, v + STEP) - surface(u, v - STEP)
    normal = np.cross(along, around)
    size = np.linalg.norm(normal, axis=-1, keepdims=True)
    return normal / np.maximum(size, 1e-12)


def measure(surface, area):
    """Length and width of a (u0, u1, v0, v1) area in metres."""
    u0, u1, v0, v1 = area
    line = np.linspace(0, 1, 9)
    middle = np.full(9, 0.5)
    along = surface(u0 + (u1 - u0) * line, v0 + (v1 - v0) * middle)
    around = surface(u0 + (u1 - u0) * middle, v0 + (v1 - v0) * line)
    return tuple(
        float(np.linalg.norm(np.diff(path, axis=0), axis=1).sum())
        for path in (along, around)
    )


def divide(random, surface, area, largest, smallest):
    """Split an area into plates of uneven size, never thinner than a hand."""
    long, wide = measure(surface, area)
    size = max(long, wide)
    if size < smallest * 1.6 or (size < largest and random.random() < 0.42):
        return [area]

    u0, u1, v0, v1 = area
    cut = random.uniform(0.32, 0.68)
    if long >= wide:
        middle = u0 + (u1 - u0) * cut
        halves = ((u0, middle, v0, v1), (middle, u1, v0, v1))
    else:
        middle = v0 + (v1 - v0) * cut
        halves = ((u0, u1, v0, middle), (u0, u1, middle, v1))
    return [
        plate
        for half in halves
        for plate in divide(random, surface, half, largest, smallest)
    ]


def swapped(chance):
    """The shade of a plate. Most match, and a few came from another aircraft."""
    return 0.25 + 4 * chance if chance < 0.08 else 0.76 + 0.24 * chance


class Shell:
    """Collect plates and parts for one moving piece, then make one mesh."""

    def __init__(self, random):
        self.random = random
        self.points = []
        self.faces = []
        self.finishes = []
        self.tones = []
        self.names = []
        self.count = 0

    def add(self, points, faces, finish, tone=None, mirror=False):
        points = np.asarray(points, dtype=float).reshape(-1, 3)
        if mirror:
            points = points * (-1, 1, 1)
            faces = [tuple(reversed(face)) for face in faces]
        if finish not in self.names:
            self.names.append(finish)

        tone = swapped(self.random.random()) if tone is None else tone
        self.points.append(points)
        self.faces += [tuple(self.count + index for index in face) for face in faces]
        self.finishes += [self.names.index(finish)] * len(faces)
        self.tones += [tone] * len(faces)
        self.count += len(points)

    def plate(
        self, surface, area, finish, gap=0.005, lift=0.0, depth=0.03, mirror=False
    ):
        """Lay a curved plate with folded edges, `lift` above the surface."""
        u0, u1, v0, v1 = area
        long, wide = measure(surface, area)
        if min(long, wide) <= gap * 2:
            return
        edge_u = (u1 - u0) * gap / long / 2
        edge_v = (v1 - v0) * gap / wide / 2
        rows = min(48, max(2, math.ceil(long / 0.07) + 1))
        columns = min(64, max(2, math.ceil(wide / 0.045) + 1))
        u, v = np.meshgrid(
            np.linspace(u0 + edge_u, u1 - edge_u, rows),
            np.linspace(v0 + edge_v, v1 - edge_v, columns),
            indexing="ij",
        )
        base = surface(u, v)
        normal = normals(surface, u, v)
        top = (base + normal * lift).reshape(-1, 3)
        faces = [
            (
                row * columns + column,
                (row + 1) * columns + column,
                (row + 1) * columns + column + 1,
                row * columns + column + 1,
            )
            for row in range(rows - 1)
            for column in range(columns - 1)
        ]

        rim = (
            [column for column in range(columns)]
            + [row * columns + columns - 1 for row in range(1, rows)]
            + [(rows - 1) * columns + column for column in range(columns - 2, -1, -1)]
            + [row * columns for row in range(rows - 2, 0, -1)]
        )
        fold = top[rim] - normal.reshape(-1, 3)[rim] * depth
        start = len(top)
        for index, corner in enumerate(rim):
            after = (index + 1) % len(rim)
            faces.append((corner, rim[after], start + after, start + index))
        self.add(np.concatenate([top, fold]), faces, finish, mirror=mirror)

    def rivets(self, surface, area, finish, lift, mirror=False, pitch=0.11, inset=0.03):
        """Set a row of flush heads just inside the edge of the last plate.

        They share its coat of paint. Bare heads glint like beads in the sun.
        """
        u0, u1, v0, v1 = area
        long, wide = measure(surface, area)
        if min(long, wide) < inset * 5:
            return
        along = np.linspace(0, 1, max(2, round(long / pitch)))
        around = np.linspace(0, 1, max(2, round(wide / pitch)))
        spots = [(t, side) for t in along for side in (0, 1)]
        spots += [(side, t) for t in around[1:-1] for side in (0, 1)]

        spots = np.array(spots)
        margin = np.array([inset / long, inset / wide])
        spots = margin + spots * (1 - 2 * margin)
        u = u0 + (u1 - u0) * spots[:, 0]
        v = v0 + (v1 - v0) * spots[:, 1]
        centers = surface(u, v)
        up = normals(surface, u, v)
        side = np.cross(up, (0.31, 0.2, 0.93))
        side /= np.linalg.norm(side, axis=1, keepdims=True)
        other = np.cross(up, side)

        tone = self.tones[-1]
        for center, normal, x, y in zip(centers, up, side, other, strict=True):
            ring = [
                center
                + normal * (lift + 0.001)
                + 0.0075 * (math.cos(angle) * x + math.sin(angle) * y)
                for angle in np.arange(6) * math.pi / 3
            ]
            self.add(ring, [(0, 1, 2, 3, 4, 5)], finish, tone, mirror)

    def block(self, surface, u, v, size, finish, lift=0.0, mirror=False):
        """Bolt a tapered box on the surface: length, width and height."""
        at = np.array([u, v])
        origin = surface(at[0], at[1])
        up = normals(surface, at[0], at[1])
        along = surface(min(1, u + STEP), v) - surface(max(0, u - STEP), v)
        along /= np.linalg.norm(along)
        across = np.cross(up, along)
        corners = []
        for level, taper in ((-0.02, 1.0), (size[2], 0.86)):
            for a, b in ((-1, -1), (1, -1), (1, 1), (-1, 1)):
                corners.append(
                    origin
                    + up * (lift + level)
                    + along * a * size[0] / 2 * taper
                    + across * b * size[1] / 2 * taper
                )
        faces = [(4, 5, 6, 7)]
        faces += [(i, (i + 1) % 4, 4 + (i + 1) % 4, 4 + i) for i in range(4)]
        self.add(corners, faces, finish, mirror=mirror)

    def clutter(self, surface, area, count, tallest, mirror=False):
        """Fill an opening with the machinery under the armour."""
        u0, u1, v0, v1 = area
        long, wide = measure(surface, area)
        for _ in range(count):
            size = (
                long * self.random.uniform(0.06, 0.4),
                wide * self.random.uniform(0.06, 0.3),
                tallest * self.random.uniform(0.25, 1),
            )
            self.block(
                surface,
                self.random.uniform(u0 + 0.1 * (u1 - u0), u1 - 0.1 * (u1 - u0)),
                self.random.uniform(v0 + 0.1 * (v1 - v0), v1 - 0.1 * (v1 - v0)),
                size,
                self.random.choice(("structure", "structure", "steel")),
                -0.05,
                mirror,
            )

    def pipe(self, path, radius, finish, mirror=False):
        """Run a round pipe through points."""
        path = np.asarray(path, dtype=float)
        table = np.column_stack([np.arange(len(path)), path])
        _, path = smooth(table, np.linspace(0, 1, (len(path) - 1) * 8 + 1))
        ways = np.gradient(path, axis=0)
        ways /= np.linalg.norm(ways, axis=1, keepdims=True)
        side = np.cross(ways, (0.13, 0.21, 0.97))
        side /= np.linalg.norm(side, axis=1, keepdims=True)
        other = np.cross(side, ways)
        angles = np.arange(8) * math.pi / 4
        rings = (
            path[:, None]
            + radius * np.cos(angles)[None, :, None] * side[:, None]
            + radius * np.sin(angles)[None, :, None] * other[:, None]
        )
        faces = [
            (
                row * 8 + column,
                row * 8 + 8 + column,
                row * 8 + 8 + (column + 1) % 8,
                row * 8 + (column + 1) % 8,
            )
            for row in range(len(path) - 1)
            for column in range(8)
        ]
        self.add(rings, faces, finish, mirror=mirror)

    def turned(self, profile, origin, axis, finish, segments=40):
        """Spin a profile of (along, radius) points about an axis."""
        axis = np.asarray(axis, dtype=float)
        side = np.cross(axis, np.roll(np.abs(axis), 1))
        side /= np.linalg.norm(side)
        other = np.cross(side, axis)
        angles = np.arange(segments) * 2 * math.pi / segments
        spokes = np.cos(angles)[:, None] * side + np.sin(angles)[:, None] * other
        rings = [origin + along * axis + radius * spokes for along, radius in profile]

        faces = [
            (
                row * segments + column,
                (row + 1) * segments + column,
                (row + 1) * segments + (column + 1) % segments,
                row * segments + (column + 1) % segments,
            )
            for row in range(len(profile) - 1)
            for column in range(segments)
        ]
        self.add(rings, faces, finish)

    def cap(self, surface, u, lift, finish, facing, mirror=False):
        """Close the end of a hull."""
        v = np.linspace(0, 1, 48, endpoint=False)
        at = np.full(48, u)
        ring = surface(at, v) + normals(surface, at, v) * lift
        order = tuple(range(48))
        face = order if facing < 0 else tuple(reversed(order))
        self.add(ring, [face], finish, mirror=mirror)

    def build(self, name, joint, finishes):
        """Make the mesh and hang it from its joint."""
        item = self.make(name, finishes, np.array(joint["at"]))
        item.parent = joint
        return item

    def make(self, name, finishes, origin=(0, 0, 0)):
        mesh = bpy.data.meshes.new(name)
        mesh.from_pydata(np.concatenate(self.points) - origin, [], self.faces)
        for finish in self.names:
            mesh.materials.append(finishes[finish])
        mesh.polygons.foreach_set("material_index", self.finishes)
        tone = mesh.attributes.new("tone", "FLOAT", "FACE")
        tone.data.foreach_set("value", self.tones)
        mesh.shade_smooth()
        mesh.set_sharp_from_angle(angle=math.radians(32))

        item = bpy.data.objects.new(name, mesh)
        bpy.context.scene.collection.objects.link(item)
        return item
