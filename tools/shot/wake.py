"""Dust that the Kestrel's jets lift off the wash as it flies over."""

from pathlib import Path

from mathutils import Vector
from shot import blast, flight, world

CACHE = Path("dist/effects/wake")
SIZE = Vector((26, 124, 10))
VOXEL = 0.3
CENTER = Vector((-5.5, 60, 0))
LENGTH = flight.FRAMES + 1
BEHIND = 0.24


def simulate(random, voxel):
    """Drag one ragged source along the ground below each engine."""
    for side in (-1, 1):
        jet = blast.emitter(
            f"Jet wash {side}",
            1.0,
            (0, 0, 0),
            "SMOKE",
            temperature=0.05,
            use_initial_velocity=True,
            velocity_factor=0,
            velocity_coord=(side * 2.5, 5, 2.5),
            velocity_random=2,
        )
        jet.scale = (1.5, 2.4, 0.45)
        flow = jet.modifiers[0].flow_settings
        for frame in range(1, LENGTH + 1):
            # The simulation's first frame is the shot's frame 0.
            spot = flight.route((frame - 1) / flight.FPS - BEHIND)
            spot.x += side * 1.7
            spot.z = world.height(spot.x, spot.y) + 0.1
            jet.location = spot - CENTER
            jet.keyframe_insert("location", frame=frame)
            flow.density = random.uniform(0.1, 0.9)
            flow.keyframe_insert("density", frame=frame)

    box, air = blast.domain(SIZE, voxel, LENGTH, CACHE)
    air.vorticity = 0.35
    air.beta = 1.2
    air.noise_strength = 1.6
    air.use_dissolve_smoke = True
    air.dissolve_speed = 80
    blast.bake(box)


def show(first):
    material = blast.smoke("Jet wash", blast.DUST, 0.7, SIZE, torn=2.0)
    return blast.cloud("Jet wash", CACHE, material, SIZE, first, LENGTH)
