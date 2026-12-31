"""A camera with a person behind it: it aims late, breathes, and gets shaken."""

from collections.abc import Callable
from dataclasses import dataclass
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
    speed = flight.velocity(-1.0)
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


def stand(aim):
    """The lens low in the wash, where the aircraft flies past it."""
    return EYE + Vector((0, 0, world.height(EYE.x, EYE.y)))


def lead(aim):
    """The lens on a camera aircraft that flies ahead and looks back.

    It keeps its distance from the aim point, which lags the Kestrel, so the
    Kestrel closes in when it speeds up and slides across the frame in a turn.
    """
    return aim + Vector((4.2, -13, -1.3))


@dataclass(frozen=True)
class Shot:
    """Where the lens stands, its length in millimetres, and the frames to use.

    Outside those frames the lens sees past the ends of the dressed canyon.
    `flagged` shades the ground at a lens that stands still.
    """

    place: Callable
    length: float
    frames: range
    flagged: bool = False


SHOTS = {
    "pass": Shot(stand, 38, range(FRAMES), flagged=True),
    "lead": Shot(lead, 32, range(12, 70)),
}


def lens(scene, root, length):
    data = bpy.data.cameras.new("Director")
    data.lens = length
    data.clip_end = 2000
    data.dof.use_dof = True
    data.dof.aperture_fstop = 2.0
    data.dof.focus_object = root
    eye = bpy.data.objects.new("Director", data)
    eye.rotation_mode = "QUATERNION"
    scene.collection.objects.link(eye)
    scene.camera = eye
    return eye


def operate(scene, root, strikes, shot):
    eye = lens(scene, root, shot.length)

    for frame, aim in follow().items():
        second = frame / FPS
        eye.location = shot.place(aim)
        turn = (aim - eye.location).to_track_quat("-Z", "Y")
        shake = jolt(second, eye.location, strikes)
        angles = [
            radians(0.35 * sway(second, 1.1, seed) + shake * sway(second, 9, seed + 4))
            for seed in range(3)
        ]
        eye.rotation_quaternion = turn @ Euler(angles).to_quaternion()
        eye.keyframe_insert("location", frame=frame)
        eye.keyframe_insert("rotation_quaternion", frame=frame)
