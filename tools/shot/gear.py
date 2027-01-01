"""Landing gear: bays with doors, and legs that fold, slide, steer and roll."""

from dataclasses import dataclass

import numpy as np
from shot.rig import joint, linkage
from shot.surface import Shell

# The doors clear the way before the leg moves.
DOORS = "95 * smoothstep(0, 0.4, gear)"
FOLD = "90 * (1 - smoothstep(0.35, 1, gear))"


@dataclass
class Leg:
    """One leg. `fold` is 1 when it stows rearward and -1 when forward."""

    name: str
    pivot: tuple
    length: float
    radius: float
    fold: int
    steers: bool = False

    def down(self, distance, x=0.0, y=0.0):
        return np.array(self.pivot) + (x, y, -distance)


def doors(random, parent, finishes, surface, bay, name, mirror=False):
    """Close a (u0, u1, half width in v) bay with a pair of doors."""
    start, end, width = bay
    flip = np.array((-1 if mirror else 1, 1, 1))
    for side in (1, -1):
        edge = np.array(side * width)
        first = surface(np.array(start), edge) * flip
        last = surface(np.array(end), edge) * flip
        outward = side * flip[0]

        hinge = joint(
            f"Door {name}{side}", first, parent, last - first, f"{-outward} * {DOORS}"
        )
        shell = Shell(random)
        area = (start, end, *sorted((0.0, side * width)))
        shell.plate(surface, area, "slate", depth=0.035, mirror=mirror)
        shell.rivets(surface, area, "slate", 0, mirror)
        shell.build(f"Door plate {name}{side}", hinge, finishes)


def wheel(shell, hub, radius):
    """A ribbed tyre on a bolted hub, turning about X."""
    half = radius * 0.34
    shoulder = [(-1, 0.62), (-1.06, 0.74), (-0.98, 0.9), (-0.72, 0.985)]
    ribs = [
        (at + step, height)
        for at in (-0.45, 0.0, 0.45)
        for step, height in ((-0.08, 1.0), (-0.05, 0.955), (0.05, 0.955), (0.08, 1.0))
    ]
    tyre = shoulder + ribs + [(-at, height) for at, height in reversed(shoulder)]
    shell.turned(
        [(at * half, height * radius) for at, height in tyre], hub, (1, 0, 0), "rubber"
    )

    rim = [(-0.8, 0), (-0.8, 0.2), (-0.55, 0.24), (-0.5, 0.5), (-0.9, 0.56)]
    rim += [(-0.95, 0.64), (0.95, 0.64)]
    rim += [(-at, height) for at, height in reversed(rim[:5])]
    shell.turned(
        [(at * half, height * radius) for at, height in rim], hub, (1, 0, 0), "steel"
    )
    for index in range(8):
        angle = index * np.pi / 4
        spot = hub + radius * 0.37 * np.array([0, np.cos(angle), np.sin(angle)])
        bolt = [(-0.62, 0), (-0.62, 0.05), (0.62, 0.05), (0.62, 0)]
        shell.turned(
            [(at * half, height * radius) for at, height in bolt],
            spot,
            (1, 0, 0),
            "structure",
            8,
        )


def cylinder(shell, leg):
    """The fixed upper half of the leg, with its trunnion, light and hoses."""
    bore = leg.radius * 0.24
    low = leg.length * 0.6
    shell.turned(
        [(-0.22, 0), (-0.22, 0.05), (0.22, 0.05), (0.22, 0)],
        leg.down(0),
        (1, 0, 0),
        "steel",
        20,
    )
    barrel = [(-0.07, 0), (-0.07, 1.25), (0.1, 1.25), (0.13, 1), (low - 0.1, 1)]
    barrel += [(low - 0.09, 1.2), (low, 1.2), (low, 0.6)]
    shell.turned(
        [(at, size * bore) for at, size in barrel], leg.down(0), (0, 0, -1), "slate"
    )

    lamp = leg.down(low * 0.5, 0, -bore - 0.05)
    shell.turned(
        [(-0.05, 0), (-0.05, 0.05), (0.05, 0.065), (0.05, 0.055)],
        lamp,
        (0, -1, 0),
        "structure",
        20,
    )
    shell.turned([(0.035, 0.056), (0.04, 0)], lamp, (0, -1, 0), "lamp", 20)
    for side in (-1, 1):
        hose = [
            leg.down(at * low, side * bore * wide, bore * 0.7)
            for at, wide in ((0.02, 1.2), (0.35, 1.0), (0.7, 1.25), (1.02, 1.0))
        ]
        shell.pipe(hose, 0.009, "structure")


def piston(shell, leg):
    """The chromed lower half and the axle it carries."""
    bore = leg.radius * 0.16
    foot = leg.length
    shell.turned(
        [(leg.length * 0.42, 0), (leg.length * 0.42, bore), (foot, bore)],
        leg.down(0),
        (0, 0, -1),
        "chrome",
        24,
    )
    beside = leg.radius * 0.62
    shell.turned(
        [(foot - 0.08, 0), (foot - 0.08, 0.06), (foot + 0.06, 0.06), (foot + 0.06, 0)],
        leg.down(0),
        (0, 0, -1),
        "slate",
        20,
    )
    shell.turned(
        [(-0.06, 0), (-0.06, 0.036), (beside * 1.35, 0.036), (beside * 1.35, 0)],
        leg.down(foot),
        (1, 0, 0),
        "steel",
        20,
    )


def rods(random, finishes, name, points, links, radius):
    """Dress both rods of a linkage and mark the elbow with a pin."""
    for end, (link, path) in enumerate(
        zip(links, ((points[0], points[1]), (points[1], points[2])), strict=True)
    ):
        shell = Shell(random)
        for x in (-radius * 1.6, radius * 1.6):
            shell.pipe([np.array(point) + (x, 0, 0) for point in path], radius, "steel")
        for point in path:
            pin = [(-2.9, 0), (-2.9, 1.5), (2.9, 1.5), (2.9, 0)]
            shell.turned(
                [(at * radius, size * radius) for at, size in pin],
                np.array(point),
                (1, 0, 0),
                "structure",
                12,
            )
        shell.build(f"{name} rod {end}", link, finishes)


def leg(random, parent, finishes, spec):
    """Build one leg, deployed. The rig folds it."""
    swing = joint(
        f"Leg {spec.name}",
        spec.pivot,
        parent,
        (0.3, 0, 0),
        f"{spec.fold} * {FOLD}",
    )
    shell = Shell(random)
    cylinder(shell, spec)
    shell.build(f"Cylinder {spec.name}", swing, finishes)

    strut = joint(
        f"Strut {spec.name}",
        spec.down(spec.length * 0.6),
        swing,
        (0, 0, -0.3),
        "-35 * steer" if spec.steers else "",
        "-0.13 * compress",
    )
    shell = Shell(random)
    piston(shell, spec)
    shell.build(f"Piston {spec.name}", strut, finishes)

    hub = spec.down(spec.length, 0 if spec.steers else spec.radius * 0.62)
    axle = joint(f"Wheel {spec.name}", hub, strut, (0.3, 0, 0), "360 * roll")
    shell = Shell(random)
    wheel(shell, hub, spec.radius)
    shell.build(f"Tyre {spec.name}", axle, finishes)

    bore = spec.radius * 0.24
    brace = (
        spec.down(0.02, 0, spec.fold * 0.7),
        spec.down(0.27, 0, spec.fold * 0.36),
        spec.down(spec.length * 0.45, 0, spec.fold * bore),
    )
    name = f"Brace {spec.name}"
    rods(random, finishes, name, brace, linkage(name, brace, parent, swing), 0.024)

    # The scissor stops the piston from turning inside the cylinder.
    if spec.steers:
        return
    back = -spec.fold
    scissor = (
        spec.down(spec.length * 0.56, 0, back * bore),
        spec.down(spec.length * 0.76, 0, back * (bore + 0.17)),
        spec.down(spec.length * 0.95, 0, back * 0.06),
    )
    name = f"Scissor {spec.name}"
    rods(random, finishes, name, scissor, linkage(name, scissor, swing, strut), 0.013)
