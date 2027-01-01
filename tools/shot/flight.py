"""The Kestrel's flight past the lens, simulated from what the pilot does.

The pilot holds a gentle right turn. A shell bursts under the right wing, throws
it up, and the pilot goes with the roll into a hard left turn. Nothing moves
without its cause: the ailerons start a roll and an opposite input stops it, the
bank pulls the aircraft sideways, and the path bends last.
"""

from math import exp

import numpy as np
from mathutils import Quaternion, Vector, noise

FPS = 24
FRAMES = 96
EYE = Vector((3.2, 0, 0.62))

START, PASS = -8.5, -3.5
AWAY, NEAR = 118, 10.75
PASS_TIME = 3.25
WEIGHT = 9.8
STEP = 1 / 96
TIMES = np.arange(-1.5, 6, STEP)

# The two turns the pilot asks for, as banks in degrees toward +X.
RIGHT, LEFT = 15, -46
# The sideways pull of the hard turn, which counts as full control.
HARDEST = WEIGHT * np.tan(np.radians(-LEFT))

# The frame of the shell that starts the hard turn. Its blast adds a roll in
# radians a second and a sideways speed in m/s, spread over SHOCK seconds.
NEAR_MISS = 47
KICK, SHOVE, SHOCK = -0.8, -1.3, 0.09

# Full aileron rolls at ROLL_RATE radians a second once the airframe has caught
# up. The others are how long each part takes to follow, in seconds.
ROLL_RATE, ROLL_LAG, SERVO, PULL_LAG = 2.6, 0.22, 0.07, 0.12

# How long before a push the fins and the nose show it, in seconds.
STICK, NOSE = 0.2, 0.14

# When the pilot starts to climb away, just before the pass.
CLIMB = 3.1

# The engines hold speed at IDLE. Thrust above it adds BOOST m/s² per unit.
IDLE, BOOST, SPOOL = 0.42, 17, 0.13


def rise(start, end):
    """A smooth step from 0 to 1 at every time."""
    step = np.clip((TIMES - start) / (end - start), 0, 1)
    return step * step * (3 - 2 * step)


def fly_by_hand():
    """The bank, the ailerons, the pull of the wings and the shove of the blast."""
    burst = NEAR_MISS / FPS
    right = np.radians(RIGHT) * rise(-0.2, 0.7)
    wanted = right + np.radians(LEFT - RIGHT) * rise(burst, burst + 0.8)

    bank = roll = aileron = pull = 0.0
    states = []
    for second, target in zip(TIMES, wanted, strict=True):
        asked = np.clip(5 * (target - bank) - 0.75 * roll, -1, 1)
        aileron += (asked - aileron) * STEP / SERVO
        hit = exp(-(second - burst) / SHOCK) / SHOCK if second > burst else 0
        roll += ((aileron * ROLL_RATE - roll) / ROLL_LAG + KICK * hit) * STEP
        bank += roll * STEP
        pull += (WEIGHT * np.tan(bank) - pull) * STEP / PULL_LAG
        states.append((bank, aileron, pull, SHOVE * hit))
    return np.array(states).T


BANK, AILERON, PULL, BLAST = fly_by_hand()


def push(second):
    """Sideways acceleration from the wings in m/s², toward +X."""
    return np.interp(second, TIMES, PULL)


def spool():
    """Thrust over time, 0 to 1. It lags the throttle, as a turbine does."""
    escape = np.clip((TIMES - 2.2) / 0.3, 0, 1)
    wanted = np.maximum(0.3 + 0.7 * np.abs(push(TIMES + STICK)) / HARDEST, escape)
    thrusts = np.empty_like(wanted)
    level = wanted[0]
    for index, target in enumerate(wanted):
        level += (target - level) * STEP / SPOOL
        thrusts[index] = level
    return thrusts


def aimed(drift, first, last):
    """Add the steady pace that makes a drift start and pass where it should."""
    begin, end = np.interp((0, PASS_TIME), TIMES, drift)
    pace = (last - first - (end - begin)) / PASS_TIME
    return drift - begin + pace * TIMES + first


def travel(acceleration):
    return np.cumsum(np.cumsum(acceleration)) * STEP**2


THRUST = spool()
SIDE = aimed(travel(PULL + BLAST), START, PASS)
AHEAD = aimed(-travel(BOOST * (THRUST - IDLE)), AWAY, NEAR)


def thrust(second):
    return float(np.interp(second, TIMES, THRUST))


def route(second):
    ahead = float(np.interp(second, TIMES, AHEAD))
    # The pilot climbs out of the turn, before the low wing meets the ground.
    climb = 4.5 * max(0, second - CLIMB) ** 2
    rise = 3.9 + 0.03 * ahead + climb
    return Vector((np.interp(second, TIMES, SIDE), EYE.y + ahead, rise))


def velocity(second):
    return (route(second + STEP) - route(second - STEP)) / (2 * STEP)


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
    """Nose swung into the coming push, wings at the bank the controls gave."""
    heading = velocity(second)
    swing = 0.13 * push(second + NOSE) / HARDEST
    heading += Vector((swing * heading.length, 0, 0))
    level = heading.to_track_quat("-Y", "Z")
    bank = Quaternion((0, 1, 0), np.interp(second, TIMES, BANK))

    shake = 0.012 * rough(second, shocks)
    axes = ((1, 0, 0), (0, 1, 0), (0, 0, 1))
    buffet = Quaternion()
    for seed, (axis, size) in enumerate(zip(axes, (0.7, 1.6, 0.5), strict=True)):
        buffet @= Quaternion(axis, shake * size * sway(second, 7, seed))
    return level @ bank @ buffet


def stick(second, shocks):
    """What the pilot does with the controls, ahead of each move."""
    yaw = float(push(second + STICK)) / HARDEST
    # The pilot also fights the bumps, so the surfaces are never still.
    fight = [0.12 * rough(second, shocks) * sway(second, 5, 21 + n) for n in range(3)]
    return {
        "yaw": yaw + fight[0],
        "pitch": abs(yaw) + fight[1],
        "bank": float(np.interp(second, TIMES, AILERON)) + fight[2],
        "throttle": thrust(second),
    }


def fly(root, controls, shocks):
    """Key the aircraft, its controls, its fans and its wings."""
    root.rotation_mode = "QUATERNION"
    for frame in range(-1, FRAMES + 2):
        second = frame / FPS
        bob = 0.05 * rough(second, shocks) * sway(second, 4, 9)
        root.location = route(second) + Vector((0, 0, bob))
        root.rotation_quaternion = attitude(second, shocks)
        root.keyframe_insert("location", frame=frame)
        root.keyframe_insert("rotation_quaternion", frame=frame)

        moves = stick(second, shocks)
        # A blade sweeps most of the gap to the next while the shutter is open.
        # Slower looks still, and faster smears the fan into a plain disc.
        moves["spin"] = second * 2.8
        moves["sweep"] = 0.45 * ease(2.2, 3.4, second)
        for name, value in moves.items():
            controls[name] = value
            controls.keyframe_insert(f'["{name}"]', frame=frame)
