"""Shell strikes: thrown rock, and the light the fire gives.

`strike` plays one strike in a shot. `spray` holds its fire, dirt and dust.
"""

from dataclasses import dataclass
from math import cos, exp, pi, sin

import bpy
from mathutils import Vector
from shot import burst, grit, slipstream, spray
from shot.flight import EYE, FPS
from shot.passes import use_light
from shot.world import height

# How long a thrown rock is followed, in frames.
LENGTH = 78
# The fire's share of its size in its first frames. The bake starts nearly grown.
SWELL = (0.6, 0.84, 0.95, 1)
GRAVITY = Vector((0, 0, -9.8))
DUST = (0.66, 0.56, 0.46, 1)
WET_EARTH = (0.33, 0.265, 0.205, 1)


@dataclass
class Strike:
    frame: int
    place: Vector
    size: float = 1.0
    turn: float = 0.0
    # The share of a full fireball. A shell that digs in throws mostly dirt.
    fuel: float = 1.0


def flash(scene, strike):
    """The fire's own light on the ground, the rocks and the aircraft."""
    light = bpy.data.lights.new("Blast light", "POINT")
    light.color = (1, 0.52, 0.2)
    light.shadow_soft_size = 1.6 * strike.size
    lamp = bpy.data.objects.new("Blast light", light)
    # Smoke swallows a lamp at the fire's heart. This one stands above the dust,
    # on the side of the fire that the lens sees.
    ahead = (Vector(EYE) - strike.place).to_2d().normalized() * 5 * strike.size
    lamp.location = strike.place + Vector((*ahead, 6 * strike.size))
    lamp.visible_camera = False
    # It would light the smoke as a white dome. Cycles ignores the light's own
    # `volume_factor`.
    lamp.visible_volume_scatter = False
    scene.collection.objects.link(lamp)
    use_light(scene, lamp, "flash")

    for frame in range(-1, 29):
        light.energy = (
            0
            if frame in (-1, 28)
            else 1e5 * strike.size**2 * strike.fuel * exp(-frame / 9)
        )
        light.keyframe_insert("energy", frame=strike.frame + frame)


def glow(scene, strike):
    """The fire's light on the smoke around it, and on nothing else.

    Cycles finds a burning volume only by chance, so its own light barely shows.
    """
    light = bpy.data.lights.new("Glow", "POINT")
    light.color = (1, 0.45, 0.14)
    light.shadow_soft_size = 2.5 * strike.size
    lamp = bpy.data.objects.new("Glow", light)
    ahead = (Vector(EYE) - strike.place).to_2d().normalized() * 6 * strike.size
    lamp.location = strike.place + Vector((*ahead, 7 * strike.size))
    lamp.visible_camera = lamp.visible_diffuse = lamp.visible_glossy = False
    scene.collection.objects.link(lamp)
    use_light(scene, lamp, "fire")

    for frame in range(-1, 31):
        lit = frame not in (-1, 30)
        power = 4e3 * strike.size**2 * strike.fuel * exp(-frame / 11)
        light.energy = power if lit else 0
        light.keyframe_insert("energy", frame=strike.frame + frame)


def spare(root):
    """Keep the blast lamps off the aircraft that flies ahead of the fire.

    A lamp stands on the lens's side of its fire, so it would light the nose of
    an aircraft that has the fire at its back.
    """
    spared = bpy.data.collections.new("Spared by blasts")
    for item in root.children_recursive:
        if item.type == "MESH":
            spared.objects.link(item)
    for link in spared.collection_objects:
        link.light_linking.link_state = "EXCLUDE"

    for item in bpy.data.objects:
        if item.type == "LIGHT" and item.name.startswith("Blast light"):
            item.light_linking.receiver_collection = spared


def fling(random, scene, strike, rocks, count):
    """Throw rocks out of the crater. Each falls, spins, and stays where it lands.

    Most land close, and the rest follow a few rays, as round a real crater.
    """
    rays = [random.uniform(0, 2 * pi) for _ in range(7)]
    for _ in range(count):
        rock = bpy.data.objects.new("Thrown rock", random.choice(rocks))
        scene.collection.objects.link(rock)
        rock.scale = [(0.05 + 0.65 * random.random() ** 3) * strike.size] * 3
        turn = random.gauss(random.choice(rays), 0.16)
        lean = random.uniform(0.1, 1.1)
        speed = Vector((cos(turn) * lean, sin(turn) * lean, 1)).normalized()
        speed *= (5 + 21 * random.random() ** 2.2) * strike.size**0.5
        spin = Vector([random.uniform(-14, 14) for _ in range(3)])

        rock.hide_render = True
        rock.keyframe_insert("hide_render", frame=strike.frame - 1)
        rock.hide_render = False
        rock.keyframe_insert("hide_render", frame=strike.frame)
        for frame in range(LENGTH):
            time = frame / FPS
            spot = strike.place + speed * time + GRAVITY * time**2 / 2
            floor = height(spot.x, spot.y)
            rock.location = (spot.x, spot.y, max(spot.z, floor))
            rock.rotation_euler = spin * time
            rock.keyframe_insert("location", frame=strike.frame + frame)
            rock.keyframe_insert("rotation_euler", frame=strike.frame + frame)
            if frame and spot.z <= floor:
                break


def swell(fire, first):
    """Let the fire burst out to the size it has."""
    grown = fire.scale.copy()
    for frame, share in enumerate(SWELL):
        fire.scale = grown * share
        fire.keyframe_insert("scale", frame=first + frame)


def strike(random, scene, hit, rocks):
    """Play one strike: fire, dirt, light and thrown rock."""
    fire = burst.show(hit.frame)
    fire.location = hit.place
    fire.rotation_euler.z = hit.turn
    fire.scale = [0.8 * hit.size * (0.5 + 0.5 * hit.fuel)] * 3
    slipstream.cut(scene, fire, hit, burst.LENGTH - burst.SKIP)
    swell(fire, hit.frame)
    spray.throw(scene, hit, WET_EARTH, DUST)
    grit.throw(scene, hit)
    flash(scene, hit)
    glow(scene, hit)
    fling(random, scene, hit, rocks, 200)
