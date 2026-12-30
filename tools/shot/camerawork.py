"""A camera with a person behind it: it aims late, breathes, and gets shaken."""

from math import exp, radians

import bpy
from mathutils import Euler, Vector
from shot import flight, world
from shot.flight import EYE, FPS, FRAMES, sway

SOUND = 343
STIFFNESS = 13
STEPS = 8


def follow():
    """The aim point for each frame: a spring that chases the aircraft.

    The operator leads the target enough to hold it in a steady pan, so the
    frame slips only when the aircraft turns or rushes past.
    """
    lead = 2 / STIFFNESS
    step = 1 / FPS / STEPS
    aim = flight.route(-1.0)
    speed = Vector((0, -flight.SPEED, 0))
    aims = {}
    for tick in range(-FPS * STEPS, (FRAMES + 2) * STEPS):
        if tick % STEPS == 0:
            aims[tick // STEPS] = aim.copy()
        gap = flight.route(tick * step + lead) - aim
        speed += (STIFFNESS**2 * gap - 2 * STIFFNESS * speed) * step
        aim = aim + speed * step
    return aims


def jolt(second, place, strikes):
    """Shake in degrees: the hand, each blast as it is heard, and the pass."""
    size = 0.0
    for strike in strikes:
        distance = (strike.place - place).length
        heard = second - strike.frame / FPS - distance / SOUND
        if heard > 0:
            size += 30 / distance * exp(-heard / 0.28)
    distance = (flight.route(second) - place).length
    return size + 5 / max(distance, 5)


def operate(scene, root, strikes):
    data = bpy.data.cameras.new("Director")
    data.lens = 38
    data.clip_end = 2000
    data.dof.use_dof = True
    data.dof.aperture_fstop = 2.0
    data.dof.focus_object = root
    eye = bpy.data.objects.new("Director", data)
    eye.location = EYE + Vector((0, 0, world.height(EYE.x, EYE.y)))
    scene.collection.objects.link(eye)
    scene.camera = eye

    aims = follow()
    for frame in range(-1, FRAMES + 2):
        second = frame / FPS
        turn = (aims[frame] - eye.location).to_track_quat("-Z", "Y")
        shake = jolt(second, eye.location, strikes)
        angles = [
            radians(0.35 * sway(second, 1.1, seed) + shake * sway(second, 9, seed + 4))
            for seed in range(3)
        ]
        eye.rotation_mode = "QUATERNION"
        eye.rotation_quaternion = turn @ Euler(angles).to_quaternion()
        eye.keyframe_insert("rotation_quaternion", frame=frame)
