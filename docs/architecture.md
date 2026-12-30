# From controls to a GLB

[Workshop](../src/editor/workshop.ts) reads paint, span and sweep from the
[editor](../src/editor/editor.html). [Kestrel](../src/models/kestrel.ts)
shapes its hulls and plates with `@risinghq/ui/space` and places them at
[named joints](../src/models/parts.ts). Its clip turns the joints in local
space and plays only on the model it was made with, not on a clone.

[Crosswind](../src/scene/crosswind.ts) moves that assembly and the
[carrier](../src/models/carrier.ts) in metres with Y up. Each sample sets
the entire pose at the requested second so scrubbing works in either direction.

For export the workshop builds a fresh model and plays the joint clip while
[the timeline](../src/scene/timeline.ts) samples the scene at 24 fps.
Give each moving object a unique name. The baker skips unnamed objects and
constant transforms. The GLB includes the director camera and terrain.
The browser adds rocks, haze and moving shadows.
