"""The Kestrel's run through the canyon, with shells landing behind it."""

from random import Random

from mathutils import Vector
from shot import blast, camerawork, craft, flight, passes, wake, world
from shot.flight import EYE, FPS, FRAMES


def aircraft(scene):
    """Build the Kestrel, with its flames and lamps in their own light.

    What the flames throw on the scene is a second light, so the finish can
    balance the two. The hot air shines in a third, which is only a mask.
    """
    root, controls = craft.kestrel(jets=True)
    for item in root.children_recursive:
        if item.type not in ("MESH", "LIGHT"):
            continue

        light = "engine"
        if item.name.startswith("Haze"):
            light = "haze"
        elif item.name.startswith("Jet light"):
            light = "burner"
        passes.use_light(scene, item, light)
    return root, controls


def strike(frame, x, y, size, turn, fuel):
    """Aim one shell at the ground below (x, y)."""
    place = Vector((x, y, world.height(x, y)))
    return blast.Strike(frame, place, size, turn, fuel)


def effects(scene, strikes):
    """Play the shells and the dust that the aircraft drags along the wash."""
    random = Random(3)
    rocks = world.load("namaqualand_rocks_01", 0.75)
    for hit in strikes:
        blast.strike(random, scene, hit, rocks)
    wake.show(0).location = wake.CENTER


def build(scene, shot, smoke=True):
    # The shells walk up the wash behind the aircraft and just miss it.
    strikes = [
        strike(8, -4, 118, 2.0, 1.1, 0.7),
        strike(20, -3, 102, 2.4, 0.0, 0.9),
        strike(34, 10, 72, 2.2, 2.1, 0.45),
        strike(flight.NEAR_MISS, 1.5, 54, 2.0, 4.0, 1.0),
        strike(70, -20, 24, 2.2, 5.2, 0.85),
    ]
    hits = [hit.frame / FPS for hit in strikes]

    path = [flight.route(frame / FPS) for frame in range(0, FRAMES, 2)]
    # A shell leaves no rock standing where it lands.
    open_ground = path + [hit.place for hit in strikes]
    world.desert(scene, EYE, open_ground, shot.flagged)
    root, controls = aircraft(scene)
    flight.fly(root, controls, hits)
    camerawork.operate(scene, root, strikes, shot)
    if smoke:
        effects(scene, strikes)
        blast.spare(root)
    passes.enable_passes(scene, 4, 420)
