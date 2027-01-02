"""How each shot is graded. A change here needs a new finish, not a new render."""

from shot.comp import Look

CROSSWIND = Look(
    subject="Kestrel",
    fog=0.07,
    printed=-0.6,
    exposure={"fire": 0.6, "flash": -3, "burner": -1.5, "sky": 0.6},
    tint={"sky": (1, 0.99, 0.95, 1)},
    flame=(
        (-5, (1.4, 0.09, 0.003, 1)),
        (-1.5, (1.4, 0.34, 0.013, 1)),
        (0.7, (2, 0.85, 0.05, 1)),
        (2.2, (7, 5.2, 1.3, 1)),
    ),
    fog_color=(0.72, 0.7, 0.68, 1),
)
