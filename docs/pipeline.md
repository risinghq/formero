# From a brief to a finished frame

```sh
python tools/shot/assets.py
blender -b --factory-startup --python tools/styles.py -- street --style cel
blender -b --factory-startup --python tools/styles.py -- kestrel --percent 25
```

The first render draws a fruit stall as a cartoon. The second renders the
Kestrel in all six styles. Each frame leaves a finished PNG and a multilayer EXR
in `dist/styles/<subject>/<style>/`. `--frames 0 2 4` names the frames, and
`--finish` applies the compositor layers again without a render.

A subject knows nothing about styles, and a style never names a subject. So a
new subject gets every style, and a new style works on every subject.

## Choose a style

| Style      | Lens   | Aperture  | Scale | Key light     | New pose every |
| ---------- | ------ | --------- | ----- | ------------- | -------------- |
| photoreal  | 40 mm  | f/4       | life  | the photo sky | frame          |
| cel        | 50 mm  | all sharp | life  | hard sun      | 2 frames       |
| painterly  | 45 mm  | all sharp | life  | low warm sun  | 2 frames       |
| low-poly   | 110 mm | all sharp | life  | soft sun      | frame          |
| claymation | 60 mm  | f/9       | 1:20  | wide soft box | 2 frames       |
| diorama    | 85 mm  | f/5.6     | 1:35  | small lamp    | frame          |

The scale divides the f-number, because a lens close to a model blurs far more
than one across a street. That blur is what makes the diorama look small.

## Work in this order

Each step is cheap to change until the next one starts. Split a step until each
part can be judged alone.

1. **Brief.** Say who holds the camera, where they stand and what they see. A
   place no person or vehicle could reach makes a frame look computed.
2. **Reference.** Collect photographs of each part: the ground, the subject, the
   light and the effects. Measure the hue, saturation and contrast of the ground
   in them, and hold the render to that range.
3. **Breakdown.** List the parts: subject, set, light, motion, effects, lens and
   finish. Give each its own module and its own test render.
4. **Previs.** Judge movement and framing in grey, with
   `tools/hero.py -- 0 8 16 24 --draft`. Every turn needs a visible cause.
5. **Look stills.** Render three or four frames at 25%. Fix the light first, then
   materials, then wear and dirt.
6. **Effects.** Split each effect into layers, such as fire, soot, clods, sand and
   dust. Get the source right first, since it sets the shape. Then bake or render
   each layer alone, and add them one at a time. Give a blast some fuel that skims
   the ground, or it opens as a ball. Shape dust with noise that changes with
   height, or its edge hangs like a curtain.
7. **Finish.** Set the compositor layers with `--finish`. Mute each layer once,
   and drop it if you cannot see the difference. Grade fire for contrast: dark
   folds, orange flame and a small bright core.
8. **Review.** Show the frames beside the photographs to someone who has not seen
   them. Then render at full size. [Make a round](rounds.md) describes the
   commands for a film shot.

## Add a subject

Write a module like [street.py](../tools/shot/street.py) with a `build()` that
returns a root object, and add it to `SUBJECTS` in
[styles.py](../tools/styles.py). Model in metres, facing -Y. Give each material a
plain `diffuse_color`, `roughness` and `metallic`. Custom properties tell the
styles more:

- `scan` on a material names the photographed surface it is made of.
- `glow` on a material is the strength of the light it gives off.
- `foliage` on an object marks a ball that some styles turn into leaves.
- `ground` on the root is the height of the floor, when it is not the lowest
  point.

## Add a style

Add a `Style` to `STYLES` in [style.py](../tools/shot/style.py). It names a
surface function and a shape function from [dress.py](../tools/shot/dress.py), a
lens, a key light, a sky, a floor and the compositor layers of
[comp.py](../tools/shot/comp.py). [table.py](../tools/shot/table.py) frames the
subject for the lens and lights it. Render `street` and `kestrel`: one is closed
blocks and the other is open plates with many materials on one mesh.
