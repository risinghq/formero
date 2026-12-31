"""Styles: each one is a full set of choices, from the lens to the finish.

A style says what a subject is made of, how large it pretends to be, how it is
lit and filmed, and which compositor layers finish it. It never names a subject,
so any subject can take any style. `tools/styles.py` renders them.
"""

from collections.abc import Callable
from dataclasses import dataclass

from shot import comp, dress


@dataclass(frozen=True)
class Light:
    """The key light. Angles are in degrees, and `turn` counts from the lens.

    `width` is how wide the lamp looks from the subject: half a degree is the
    sun, and 30 is a large soft box close to a table.
    """

    turn: float
    rise: float
    width: float
    strength: float
    color: tuple = (1, 1, 1)


@dataclass(frozen=True)
class Lens:
    """`shrink` is how many times smaller than life the subject pretends to be.

    `room` is the space round the subject: under one crops into it.

    A real lens blurs a model more than the thing it copies, so the blur grows
    with `shrink` and tells the eye the size.
    """

    length: float
    stop: float
    shrink: float = 1
    turn: float = -24
    rise: float = 10
    room: float = 0.9


@dataclass(frozen=True)
class Style:
    """`hold` keeps each pose for that many frames, as an animator would."""

    surface: Callable
    shape: Callable
    lens: Lens
    key: Light
    sky: tuple
    fill: float
    look: comp.Look
    floor: tuple | None = None
    photo_sky: str = ""
    view: str = "AgX"
    hold: int = 1
    shutter: float = 0.5


def look(stack, **settings):
    return comp.Look(stack=stack, **settings)


FILMED = (
    comp.light_wrap,
    comp.highlights,
    comp.halation,
    comp.lens,
    comp.vignette,
    comp.sharpening,
    comp.grain,
)
TABLE = (comp.highlights, comp.lens, comp.vignette, comp.sharpening, comp.grain)

STYLES = {
    # A person with a camera across the road.
    "photoreal": Style(
        dress.real_surface,
        dress.real_shape,
        Lens(40, 4, rise=6, room=0.6),
        Light(-60, 38, 0.5, 0),
        sky=(1, 1, 1),
        fill=1.0,
        photo_sky="german_town_street",
        look=look(FILMED, grain=0.03, vignette=0.25),
    ),
    # A drawing: two tones for each colour, and ink on the edges.
    "cel": Style(
        dress.cel_surface,
        dress.same_shape,
        Lens(50, 64),
        Light(-52, 40, 0.5, 4),
        sky=(0.42, 0.7, 0.92),
        fill=0.35,
        floor=(0.72, 0.8, 0.74),
        view="Standard",
        hold=2,
        shutter=0,
        look=look((comp.cells, comp.ink)),
    ),
    # Oil on canvas: the brush follows the forms and the edges are lost.
    "painterly": Style(
        dress.painted_surface,
        dress.painted_shape,
        Lens(45, 32),
        Light(-65, 26, 3, 4.4, (1, 0.76, 0.5)),
        sky=(0.42, 0.5, 0.68),
        fill=0.7,
        floor=(0.5, 0.42, 0.33),
        view="Standard",
        hold=2,
        shutter=0,
        look=look((comp.brush, comp.canvas)),
    ),
    # A toy world from above through a long lens, which flattens it.
    "low-poly": Style(
        dress.flat_surface,
        dress.low_shape,
        Lens(110, 64, turn=-38, rise=28),
        Light(-70, 45, 6, 3.2, (1, 0.93, 0.82)),
        sky=(0.62, 0.74, 0.9),
        fill=0.75,
        floor=(0.52, 0.7, 0.78),
        view="Standard",
        shutter=0,
        look=look(()),
    ),
    # Plasticine on a table, moved by hand twelve times a second.
    "claymation": Style(
        dress.clay_surface,
        dress.clay_shape,
        Lens(60, 9, shrink=20, rise=13),
        Light(-55, 48, 22, 3.6, (1, 0.9, 0.76)),
        sky=(0.6, 0.7, 0.85),
        fill=0.42,
        floor=(0.62, 0.4, 0.16),
        hold=2,
        shutter=0,
        look=look(TABLE, grain=0.02, vignette=0.4),
    ),
    # A 1:35 model under a lamp, seen through a macro lens.
    "diorama": Style(
        dress.model_surface,
        dress.model_shape,
        Lens(85, 5.6, shrink=35, turn=-34, rise=24),
        Light(-75, 42, 9, 7.5, (1, 0.84, 0.66)),
        sky=(0.5, 0.6, 0.8),
        fill=0.3,
        floor=(0.09, 0.07, 0.055),
        look=look(TABLE, grain=0.02, vignette=0.5),
    ),
}
