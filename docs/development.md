# Check and render

```sh
uv sync --locked
uv run --locked playwright install chromium
bun run lint
bun test
bun run smoke
bun run film
```

Set `CHROME` to an existing Chromium executable to skip the browser install.
Use `bun run format` to run Oxfmt and Ruff. [Tests](../tests/) cover geometry,
motion and baking. The [smoke check](../tools/smoke.py) operates the browser,
imports both GLBs into Blender and writes the editable scenes in `dist/`.
The sequence includes sand and a camera. The browser adds rocks, haze and
moving shadows. Use [formero.py](../tools/formero.py) in Blender's Text Editor
to import a saved profile as quads.

[Film capture](../tools/film.py) uses FFmpeg on PATH for a silent 720p MP4.
Use `bun run film --proof` to inspect frames at half-second intervals or
`bun run film --flyby` for the eight-second loop.

## Render in Blender

Run `bun run smoke` first to export the current animation. Then run
`bun run cinema 26 118 355 376` to save `dist/cinema.blend` and render
four frames in Cycles. The editable scene has 432 frames. Use the camera
view to check the descent between frames 300 and 383.

`bun run cinema --film` renders all nine shots to `dist/crosswind-cycles.mp4`.
`bun run cinema --impact` renders those 84 frames and encodes
`dist/impact.mp4` with FFmpeg. Preview renders default to half resolution
and eight samples. Use `--percent 100 --samples 16` for the saved scene's
quality settings.

The carrier lands on a level dry lake. Its lowest vertex sets the height
during the roll. Keep the landing area clear of rocks. The contact test
checks the footprint and the live and baked heights every half frame.

## Finish the hero shot

[hero.py](../tools/hero.py) builds a four-second pass of the Kestrel through a
canyon of scanned rock, with shells landing behind it. It renders only the
frames you name. Download the scans and bake the simulations once, then render:

```sh
python tools/shot/assets.py
blender -b --factory-startup --python tools/effects.py -- wake
blender -b --factory-startup --python tools/effects.py -- burst
blender -b --factory-startup --python tools/hero.py -- 54 66 --steps
```

[effects.py](../tools/effects.py) simulates the dust behind the jets (`wake`) and
a shell's fireball (`burst`), and leaves them as VDB files in `dist/effects/`. `--look 4 9 16` also renders those frames of it
alone, and `--keep` does so without baking. The dust follows the flight path:
bake `wake` again after you change it.

A shell strike is built from parts, each tested alone before it joins the others:

- [burst.py](../tools/shot/burst.py) is the fire. Jets of fuel lumps leave the crater at
  uneven speeds, burn and turn to soot. The emitter gives the burst its shape, so
  change the lumps before the shading. All strikes play one bake, turned and
  scaled. Blender caps the lift of heat (`beta`) at 5, so the bake raises gravity
  to make the fire climb. The first frames shine far brighter, as the flash.
- [grit.py](../tools/shot/grit.py) is the sand and clods, as separate grains. Smoke
  alone has no grain, and grains wider than a hand look like balls. They leave in
  lumps and each slows at its own rate, or they would draw matching streaks.
- [spray.py](../tools/shot/spray.py) is the hanging dirt and the dust on the
  ground.
- [slipstream.py](../tools/shot/slipstream.py) is the hole and the curls that the
  aircraft leaves in a fire it passes closely. It bends the finished bake, so the
  flight can change without a new one.
- [blast.py](../tools/shot/blast.py) joins them, throws the large rocks and adds
  the light. One lamp lights only the smoke, since the flames barely do.

Only the fire is simulated, so you can move, resize or retime a strike freely.

[world.py](../tools/shot/world.py) gives the ground its relief as geometry. A bump
map casts no shadow, and the ground looks smooth under a low sun. It welds each
rock scan before it weathers it, since an open texture seam shows as a crack.

`hero.py` calls `bake` before each frame, which stores the dirt and dust as voxels. A
shader that computed the same noise at every step of every ray took most of the
render time. The voxels are coarser in small renders, so judge the edges of smoke
at full size.

[flight.py](../tools/shot/flight.py) simulates the flight from what the pilot
does. The ailerons start a roll and an opposite input stops it, the bank pulls
the aircraft sideways, and the path bends last. The shell at `NEAR_MISS` throws
the right wing up and starts the hard turn. One thrust curve sets the speed, the
throttle, the nozzles, the exhaust of [plume.py](../tools/shot/plume.py) and the
dust.
[camerawork.py](../tools/shot/camerawork.py) aims the camera late, as a person
would, and shakes it when the sound of a strike arrives. Its `SHOTS` place the
lens where an operator could stand: `pass` is low in the wash, and `bank` pans
from the right bank through a longer lens. Choose one with `--shot`. All shots
see the same flight, so they need no new bake.

`--draft` renders grey shapes without smoke, to judge movement and framing in
seconds a frame:

```sh
blender -b --factory-startup --python tools/hero.py -- 0 8 16 24 --shot bank --draft
```

Each frame leaves a multilayer EXR and a finished PNG in `dist/hero/`, in a
folder named after its shot. The EXR keeps the sun, the sky, the flames, the
light the flames throw, the fire and the light of the blasts apart, with masks
for distance, objects and hot air.
[comp.py](../tools/shot/comp.py) denoises each light, sets its exposure and tint, colors the fire by its brightness, adds them, and applies the layers of `STACK`
in order. Every layer is one node group: mute it in Blender to see the frame
without it. `--steps` writes one still per layer. `--finish` applies the layers
again to frames you already rendered, in about a minute, so set the light and
the grade in [look.py](../tools/shot/look.py) this way.

`hero.py` is for trying things out. [Make a round](rounds.md) renders the whole
shot for review and keeps a record of what made each frame.

The film Kestrel is a denser aircraft than the web model, with the same outline
and joint names. [craft.py](../tools/shot/craft.py) describes each part as a
curved surface, and [surface.py](../tools/shot/surface.py) dresses it with
plates, rivets and machinery. [finishes.py](../tools/shot/finishes.py) paints
the wear.

[assets.py](../tools/shot/assets.py) lists the scans, which come from
[Poly Haven](https://polyhaven.com/license) under CC0. The pilot's hand starts
from Blender's human base meshes, also CC0. Each file is checked against its
checksum and stored in `dist/assets/`.

## Pose the rigs

[rig.py](../tools/rig.py) builds two rigs, plays them, and writes a `.blend`
and a GLB of each to `dist/rig/`. `bun run rig` then plays the GLBs in three.js
and fails when any part is a millimetre away from its place in Blender:

```sh
blender -b --factory-startup --python tools/rig.py -- kestrel arm --stills
bun run rig
```

The Kestrel has one bone, `Controls`, whose custom properties work the gear,
doors, flaps, sweep, canopy, fans and throttle. `yaw`, `pitch` and `bank` turn
the nozzles, the fins and the flaps the way the stick would. A part states its motion where
[craft.py](../tools/shot/craft.py) or [gear.py](../tools/shot/gear.py) makes its
joint, as an expression of those controls. [rig.py](../tools/shot/rig.py) turns
the joints into bones. Every bone lies along its hinge or slide, so it turns
about its own Y axis. Rods that must stay connected use IK.

The arm in [hand.py](../tools/shot/hand.py) follows the stick. Pose the `Stick`
and `Trigger` bones: the wrist, fingers and thumb hold their places on the grip
by IK. `rig.py` stops when a limb or a rod loses contact.

A GLB carries baked motion, not the controls. It also carries plain colours,
because glTF has no equivalent of the painted wear.
