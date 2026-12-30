"""The Kestrel's flight past the lens, worked out from its own accelerations.

The pilot jinks right, then breaks hard left as the shells catch up. The path
is the sum of those two pushes, and the bank is what each push needs, so the
aircraft leans into a turn before it moves.
"""

from math import exp

import numpy as np
from mathutils import Quaternion, Vector, noise

FPS = 24
FRAMES = 96
EYE = Vector((3.2, 0, 0.62))

SPEED = 33
START, PASS = -8.5, -3.5
PASS_TIME = 3.25
WEIGHT = 9.8
LEAD = 0.1
STEP = 1 / 96
TIMES = np.arange(-1, 6, STEP)


def push(second):
    """Sideways acceleration in m/s², toward +X."""
    jink = 6 * np.exp(-(((second - 1.45) / 0.5) ** 2))
    turn = 11 * np.exp(-(((second - 2.95) / 0.5) ** 2))
    return jink - turn


def sideways():
    """X over time, aimed to start and to pass the lens where the shot needs."""
    drift = np.cumsum(np.cumsum(push(TIMES))) * STEP**2
    first, last = np.interp((0, PASS_TIME), TIMES, drift)
    pace = (PASS - START - (last - first)) / PASS_TIME
    return drift - first + pace * TIMES + START


PATH = sideways()


def route(second):
    ahead = 118 - SPEED * second
    rise = 3.9 + 0.03 * ahead
    return Vector((np.interp(second, TIMES, PATH), EYE.y + ahead, rise))


def ease(start, end, second):
    step = min(1.0, max(0.0, (second - start) / (end - start)))
    return step * step * (3 - 2 * step)


def sway(second, rate, seed):
    """Smooth noise between about -1 and 1, one lane per seed."""
    return 2 * noise.noise(Vector((second * rate, seed * 7.3, 0.5)))


def rough(second, shocks):
    """How hard the air shakes the aircraft: always a little, more after a hit."""
    hits = sum(exp(-(second - hit) / 0.3) for hit in shocks if second > hit)
    return 0.35 + 1.6 * hits


def attitude(second, shocks):
    """Nose along the path, wings square to the pull the pilot feels."""
    heading = route(second + STEP) - route(second - STEP)
    pull = Vector((push(second + LEAD), 0, WEIGHT))
    level = heading.to_track_quat("-Y", "Z")
    up = level.inverted() @ pull
    bank = Quaternion((0, 1, 0), np.arctan2(up.x, up.z))

    shake = 0.012 * rough(second, shocks)
    axes = ((1, 0, 0), (0, 1, 0), (0, 0, 1))
    buffet = Quaternion()
    for seed, (axis, size) in enumerate(zip(axes, (0.7, 1.6, 0.5), strict=True)):
        buffet @= Quaternion(axis, shake * size * sway(second, 7, seed))
    return level @ bank @ buffet


def fly(root, controls, shocks):
    """Key the aircraft, its fans, its burners and its wings."""
    root.rotation_mode = "QUATERNION"
    for frame in range(-1, FRAMES + 2):
        second = frame / FPS
        bob = 0.05 * rough(second, shocks) * sway(second, 4, 9)
        root.location = route(second) + Vector((0, 0, bob))
        root.rotation_quaternion = attitude(second, shocks)
        root.keyframe_insert("location", frame=frame)
        root.keyframe_insert("rotation_quaternion", frame=frame)

        surge = ease(2.0, 2.5, second)
        # Faster than this, the shutter smears the blades into a plain disc.
        controls["spin"] = second * 1.6
        controls["throttle"] = 0.55 + 0.45 * surge
        controls["sweep"] = 0.45 * ease(2.2, 3.4, second)
        for name in ("spin", "throttle", "sweep"):
            controls.keyframe_insert(f'["{name}"]', frame=frame)
